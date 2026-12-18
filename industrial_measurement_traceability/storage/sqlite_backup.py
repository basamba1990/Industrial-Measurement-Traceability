"""Verified SQLite backup/restore helpers using the online backup API.

Restore is intentionally guarded by an explicit test_only=True opt-in. The
manifest is an integrity aid, not a signature or protection against an actor
who can replace both the backup and its manifest.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MANIFEST_VERSION = 1


class BackupValidationError(ValueError):
    """Backup, manifest, digest, schema version, or database is invalid."""


def _schema_version(connection: sqlite3.Connection) -> int:
    try:
        row = connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
        return int(row[0] or 0)
    except sqlite3.Error:
        return int(connection.execute("PRAGMA user_version").fetchone()[0])


def _integrity_check(connection: sqlite3.Connection) -> None:
    rows = connection.execute("PRAGMA integrity_check").fetchall()
    if rows != [("ok",)]:
        raise BackupValidationError("SQLite integrity_check failed.")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _secure_directory(directory: Path) -> None:
    existed = directory.exists()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not existed:
        os.chmod(directory, 0o700)


def create_sqlite_backup(connection: sqlite3.Connection, backup_path: str | os.PathLike[str]) -> dict[str, Any]:
    """Create a consistent backup, including committed WAL content, and manifest."""
    output = Path(backup_path).absolute()
    manifest_path = Path(str(output) + ".manifest.json")
    if output.exists() or manifest_path.exists():
        raise FileExistsError("Backup destination already exists; choose a new path.")
    _secure_directory(output.parent)
    fd, temp_name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    os.close(fd)
    temp_db = Path(temp_name)
    temp_manifest = Path(str(temp_db) + ".manifest")
    try:
        destination = sqlite3.connect(str(temp_db))
        try:
            connection.backup(destination)
            _integrity_check(destination)
            schema_version = _schema_version(destination)
        finally:
            destination.close()
        os.chmod(temp_db, 0o600)
        manifest = {
            "manifest_version": MANIFEST_VERSION,
            "created_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "schema_version": schema_version,
            "backup_file": output.name,
            "sha256": _sha256_file(temp_db),
        }
        with temp_manifest.open("x", encoding="utf-8") as stream:
            json.dump(manifest, stream, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_manifest, 0o600)
        with temp_db.open("rb") as stream:
            os.fsync(stream.fileno())
        os.replace(temp_db, output)
        os.replace(temp_manifest, manifest_path)
        dir_fd = os.open(output.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
        return manifest
    except BaseException:
        temp_db.unlink(missing_ok=True)
        temp_manifest.unlink(missing_ok=True)
        raise


def _read_validated_backup(backup: Path) -> tuple[dict[str, Any], int]:
    manifest_path = Path(str(backup) + ".manifest.json")
    if not backup.is_file() or not manifest_path.is_file():
        raise BackupValidationError("Backup file or versioned manifest is missing.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise BackupValidationError("Backup manifest is unreadable or invalid.") from exc
    if (not isinstance(manifest, dict) or manifest.get("manifest_version") != MANIFEST_VERSION
            or manifest.get("backup_file") != backup.name
            or not isinstance(manifest.get("sha256"), str)
            or len(manifest["sha256"]) != 64
            or not isinstance(manifest.get("schema_version"), int)):
        raise BackupValidationError("Backup manifest version or fields are invalid.")
    actual_hash = _sha256_file(backup)
    if not hmac.compare_digest(actual_hash, manifest["sha256"]):
        raise BackupValidationError("Backup SHA-256 does not match its manifest.")
    try:
        check_db = sqlite3.connect(str(backup))
        try:
            _integrity_check(check_db)
            schema_version = _schema_version(check_db)
        finally:
            check_db.close()
    except sqlite3.Error as exc:
        raise BackupValidationError("Backup is not a readable SQLite database.") from exc
    if schema_version != manifest["schema_version"]:
        raise BackupValidationError("Backup schema version does not match its manifest.")
    return manifest, schema_version


def restore_sqlite_backup(backup_path: str | os.PathLike[str],
                          target_path: str | os.PathLike[str], *,
                          test_only: bool = False) -> dict[str, Any]:
    """Verify fully, then atomically replace a closed test database.

    Call only with synthetic/test data and after closing every connection to the
    target. Existing WAL/SHM sidecars are treated as evidence of an open or
    uncheckpointed database and cause a safe refusal rather than a partial swap.
    """
    if test_only is not True:
        raise PermissionError("Restore is disabled unless explicitly marked test_only=True for synthetic data.")
    backup, target = Path(backup_path).absolute(), Path(target_path).absolute()
    if backup == target:
        raise ValueError("Backup and restore target must be different files.")
    manifest, schema_version = _read_validated_backup(backup)
    if Path(str(target) + "-wal").exists() or Path(str(target) + "-shm").exists():
        raise RuntimeError("Restore refused while SQLite WAL/SHM sidecars exist; close and checkpoint the test database first.")
    _secure_directory(target.parent)
    fd, stage_name = tempfile.mkstemp(prefix=f".{target.name}.restore-", suffix=".tmp", dir=target.parent)
    os.close(fd)
    stage = Path(stage_name)
    try:
        shutil.copyfile(backup, stage)
        staged_db = sqlite3.connect(str(stage))
        try:
            _integrity_check(staged_db)
            if _schema_version(staged_db) != schema_version:
                raise BackupValidationError("Staged restore schema version changed unexpectedly.")
        finally:
            staged_db.close()
        os.chmod(stage, 0o600)
        with stage.open("rb") as stream:
            os.fsync(stream.fileno())
        os.replace(stage, target)
        dir_fd = os.open(target.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
        return {"restored": True, "target": str(target), "schema_version": schema_version,
                "sha256": manifest["sha256"], "integrity_check": "ok"}
    finally:
        stage.unlink(missing_ok=True)
