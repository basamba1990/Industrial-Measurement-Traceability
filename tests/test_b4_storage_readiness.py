from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from industrial_measurement_traceability.core.contract_v1 import sha256_v1_hex
from industrial_measurement_traceability.http_api import IMTService, SQLiteStore
from industrial_measurement_traceability.storage.postgres import (
    PostgresDBAPIAdapter, PostgresTargetNotValidated,
)
from industrial_measurement_traceability.storage.sqlite_backup import (
    BackupValidationError, create_sqlite_backup, restore_sqlite_backup,
)


class SyntheticQHP:
    def __init__(self):
        self.calls = 0

    def execute(self, envelope):
        self.calls += 1
        model_input = envelope["transmission"]["exact_qhp_input"]
        execution_id = f"synthetic-exec-{self.calls}"
        return {"execution_id": execution_id, "model_id": "QHP-PVT", "model_version": "test-v1",
                "consumed_input_sha256": sha256_v1_hex(model_input),
                "result": {"execution_id": execution_id, "density_kg_m3": 0.08}}


def synthetic_measurement(index: int) -> dict:
    observed = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return {
        "measurement": {"measurement_id": f"synthetic-measurement-{index}",
                        "source_id": "synthetic-source-b4", "quantity": "temperature",
                        "value": 20.0 + index, "unit": "degC", "observed_at": observed,
                        "source_metadata": {"fixture": "synthetic", "index": index}},
        "provenance": {"kind": "synthetic", "reference": "B4 automated test",
                       "instrumentation": {"status": "unavailable", "reason": "test"},
                       "calibration": {"status": "unavailable", "reason": "test"},
                       "uncertainty": {"status": "unavailable", "reason": "test"}},
    }


class B4SQLiteReadinessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db_path = self.root / "imt-test.sqlite3"
        self.backup_path = self.root / "backup" / "imt-test.sqlite3"

    def tearDown(self):
        self.temp.cleanup()

    def test_multi_trace_backup_delete_restore_integrity_and_idempotence(self):
        qhp = SyntheticQHP()
        store = SQLiteStore(str(self.db_path))
        service = IMTService(qhp, store, "test-secret-not-production")
        payloads = [synthetic_measurement(i) for i in range(1, 4)]
        results = [service.submit(payload, f"synthetic-key-{i}") for i, payload in enumerate(payloads, start=1)]
        self.assertEqual(qhp.calls, 3)
        for result in results:
            self.assertEqual(store.verify_receipt(result["receipt_id"])["status"], "VERIFIED_SOFTWARE_TRACE")
            self.assertGreaterEqual(len(store.events(result["trace_id"])), 2)
        manifest = create_sqlite_backup(store.db, self.backup_path)
        self.assertEqual(manifest["manifest_version"], 1)
        self.assertEqual(manifest["schema_version"], 2)
        self.assertEqual(os.stat(self.backup_path).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(Path(str(self.backup_path) + ".manifest.json")).st_mode & 0o777, 0o600)
        store.close()

        # Controlled deletion/restoration is limited to this temporary test DB.
        self.db_path.unlink()
        restored = restore_sqlite_backup(self.backup_path, self.db_path, test_only=True)
        self.assertEqual(restored["integrity_check"], "ok")
        reopened = SQLiteStore(str(self.db_path))
        self.assertEqual(reopened.db.execute("SELECT COUNT(*) FROM measurements").fetchone()[0], 3)
        self.assertEqual(reopened.db.execute("SELECT COUNT(*) FROM executions").fetchone()[0], 3)
        self.assertEqual(reopened.db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], 3)
        self.assertEqual(reopened.db.execute("SELECT COUNT(*) FROM trace_events").fetchone()[0], 6)
        for result in results:
            checked = reopened.verify_receipt(result["receipt_id"])
            self.assertEqual(checked["status"], "VERIFIED_SOFTWARE_TRACE")
            self.assertEqual(checked["receipt_sha256"], reopened.receipt_row(result["receipt_id"])["receipt_hash"])
        replay = IMTService(qhp, reopened, "test-secret-not-production").submit(
            payloads[0], "synthetic-key-1")
        self.assertEqual(replay, results[0])
        self.assertEqual(qhp.calls, 3, "completed idempotency replay must not call QHP again")

        recovery_payload = synthetic_measurement(4)
        recovery_trace = "synthetic-recovery-trace-b4"
        recovery_envelope = IMTService._request_envelope(recovery_payload, recovery_trace)
        IMTService._validate_request(recovery_envelope)
        reopened.claim("synthetic-recovery-key-b4", sha256_v1_hex(recovery_payload),
                       recovery_trace, recovery_envelope, recovery_payload,
                       recovery_envelope["transmission"]["exact_qhp_input"])
        reopened.close()

        class RecoveryOnlyQHP:
            def __init__(self): self.execute_calls = 0; self.lookup_calls = 0
            def execute(self, envelope):
                self.execute_calls += 1
                raise AssertionError("recovery must not resubmit execution")
            def get_execution_by_trace(self, trace_id):
                self.lookup_calls += 1
                qhp_input = recovery_envelope["transmission"]["exact_qhp_input"]
                return {"execution_id": "synthetic-recovered-execution-b4", "model_id": "QHP-PVT",
                        "model_version": "test-v1", "consumed_input_sha256": sha256_v1_hex(qhp_input),
                        "result": {"execution_id": "synthetic-recovered-execution-b4", "density_kg_m3": 0.08}}

        recovery_qhp = RecoveryOnlyQHP()
        recovered_store = SQLiteStore(str(self.db_path))
        recovered = IMTService(recovery_qhp, recovered_store, "test-secret-not-production").submit(
            recovery_payload, "synthetic-recovery-key-b4")
        self.assertEqual(recovered["status"], "COMPLETED")
        self.assertEqual(recovery_qhp.execute_calls, 0)
        self.assertEqual(recovery_qhp.lookup_calls, 1)
        self.assertEqual(recovered_store.verify_receipt(recovered["receipt_id"])["status"],
                         "VERIFIED_SOFTWARE_TRACE")
        recovered_store.close()

    def test_restore_requires_test_flag_and_rejects_truncated_or_invalid_backups(self):
        store = SQLiteStore(str(self.db_path))
        store.close()
        writer = sqlite3.connect(str(self.db_path))
        backup = create_sqlite_backup(writer, self.backup_path)
        writer.close()
        target = self.root / "restore.sqlite3"
        with self.assertRaises(PermissionError):
            restore_sqlite_backup(self.backup_path, target)

        truncated = self.root / "backup" / "truncated.sqlite3"
        truncated.write_bytes(self.backup_path.read_bytes()[:64])
        Path(str(truncated) + ".manifest.json").write_text(
            json.dumps({**backup, "backup_file": truncated.name}), encoding="utf-8")
        with self.assertRaises(BackupValidationError):
            restore_sqlite_backup(truncated, target, test_only=True)

        invalid = self.root / "backup" / "invalid.sqlite3"
        invalid.write_bytes(b"not sqlite")
        Path(str(invalid) + ".manifest.json").write_text("{invalid", encoding="utf-8")
        with self.assertRaises(BackupValidationError):
            restore_sqlite_backup(invalid, target, test_only=True)
        self.assertFalse(target.exists(), "failed validation must not create or swap target")

    def test_postgres_boundary_fails_before_connecting_without_validation(self):
        calls = []
        def factory():
            calls.append("connect")
            raise AssertionError("must not connect")
        with self.assertRaises(PostgresTargetNotValidated) as caught:
            PostgresDBAPIAdapter(factory, target_schema="imt_phase5")
        self.assertIn("not formally validated", str(caught.exception))
        self.assertEqual(calls, [])

    def test_postgres_dbapi_transaction_rolls_back_on_error(self):
        class FakeConnection:
            def __init__(self): self.commits = 0; self.rollbacks = 0; self.closed = False
            def commit(self): self.commits += 1
            def rollback(self): self.rollbacks += 1
            def close(self): self.closed = True
        connection = FakeConnection()
        bindings = {name: object() for name in PostgresDBAPIAdapter.REPOSITORIES}
        adapter = PostgresDBAPIAdapter(lambda: connection, target_schema="local_test_schema",
                                       target_schema_validated=True, repositories=bindings)
        with self.assertRaisesRegex(RuntimeError, "rollback-test"):
            with adapter.transaction():
                raise RuntimeError("rollback-test")
        self.assertEqual((connection.commits, connection.rollbacks, connection.closed), (0, 1, True))
        self.assertIs(adapter.repository("receipts"), bindings["receipts"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
