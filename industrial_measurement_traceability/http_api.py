"""Independent IMT HTTP API for the B2 IMT -> QHP flow.

SQLite stores raw and normalized measurement data separately, a durable event
chain, execution/request state, receipts, and idempotency records. SHA-256
hashes provide consistency checks only; they are not signatures or an external
anti-rewrite anchor.
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading
import urllib.error
import urllib.request
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator, Protocol

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from .core.contract_v1 import ContractValidationError, sha256_v1_hex, validate_envelope
from .interfaces.contracts import IMTStorage


class TraceIdConflictError(Exception):
    """Raised when a trace ID is already owned by another idempotency key."""


class QHPClient(Protocol):
    def execute(self, envelope: dict[str, Any]) -> dict[str, Any]: ...


class HTTPQHPClient:
    def __init__(self, url: str, api_key: str, timeout: float = 10.0) -> None:
        self.url, self.api_key, self.timeout = url.rstrip("/"), api_key, timeout

    def _request(self, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        data = None if body is None else json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        request = urllib.request.Request(
            f"{self.url}{path}", data=data, method="GET" if body is None else "POST",
            headers={"Content-Type": "application/json", "X-API-Key": self.api_key},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                if response.status not in (200, 201):
                    raise RuntimeError(f"QHP returned HTTP {response.status}")
                result = json.loads(response.read(2_000_000))
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise RuntimeError("QHP request failed") from exc
        if not isinstance(result, dict):
            raise RuntimeError("QHP response is not an object")
        return result

    def execute(self, envelope: dict[str, Any]) -> dict[str, Any]:
        result = self._request("/v1/trace/execute", envelope)
        return result["model_execution"] if isinstance(result.get("model_execution"), dict) else result

    # Optional recovery hooks: callers must treat absent/negative/ambiguous
    # status as inconclusive and must never infer success from a timeout.
    def get_execution(self, execution_id: str) -> dict[str, Any]:
        return self._request(f"/v1/trace/executions/{execution_id}")

    def get_execution_by_trace(self, trace_id: str) -> dict[str, Any]:
        return self._request(f"/v1/trace/traces/{trace_id}/execution")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SQLiteStore(IMTStorage):
    """Versioned SQLite repository; old B2 ``traces`` files are migrated in place."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=30, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        if path != ":memory:":
            # Restrict the database before WAL sidecars are created.
            os.chmod(path, 0o600)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute("PRAGMA busy_timeout = 30000")
        if path != ":memory:":
            self.db.execute("PRAGMA journal_mode = WAL")
            self.db.execute("PRAGMA synchronous = FULL")
        self._lock = threading.RLock()
        self.migrate()

    @contextmanager
    def transaction(self, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self.db.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
            try:
                yield self.db
                self.db.execute("COMMIT")
            except BaseException:
                if self.db.in_transaction:
                    self.db.execute("ROLLBACK")
                raise

    def migrate(self) -> None:
        with self.transaction(immediate=True) as db:
            db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
            applied = {r[0] for r in db.execute("SELECT version FROM schema_migrations")}
            if 1 not in applied:
                statements = (
                    "CREATE TABLE IF NOT EXISTS execution_requests (request_id TEXT PRIMARY KEY, trace_id TEXT NOT NULL UNIQUE, idempotency_key TEXT NOT NULL UNIQUE, content_hash TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('PENDING','PROCESSING','COMPLETED','FAILED','INCONCLUSIVE')), request_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)",
                    "CREATE TABLE IF NOT EXISTS measurements (trace_id TEXT PRIMARY KEY REFERENCES execution_requests(trace_id) ON DELETE RESTRICT, source_id TEXT, measurement_id TEXT, raw_json TEXT NOT NULL, normalized_json TEXT, created_at TEXT NOT NULL)",
                    "CREATE TABLE IF NOT EXISTS trace_events (event_id TEXT PRIMARY KEY, trace_id TEXT NOT NULL REFERENCES execution_requests(trace_id) ON DELETE RESTRICT, sequence INTEGER NOT NULL, event_type TEXT NOT NULL, payload_json TEXT NOT NULL, occurred_at TEXT NOT NULL, previous_event_hash TEXT, event_hash TEXT NOT NULL, UNIQUE(trace_id, sequence))",
                    "CREATE TABLE IF NOT EXISTS executions (execution_id TEXT PRIMARY KEY, trace_id TEXT NOT NULL REFERENCES execution_requests(trace_id) ON DELETE RESTRICT, status TEXT NOT NULL CHECK(status IN ('PENDING','PROCESSING','COMPLETED','FAILED','INCONCLUSIVE')), payload_json TEXT NOT NULL, created_at TEXT NOT NULL)",
                    "CREATE TABLE IF NOT EXISTS receipts (receipt_id TEXT PRIMARY KEY, trace_id TEXT NOT NULL REFERENCES execution_requests(trace_id) ON DELETE RESTRICT, execution_id TEXT REFERENCES executions(execution_id) ON DELETE RESTRICT, status TEXT NOT NULL CHECK(status IN ('COMPLETED','INCONCLUSIVE')), payload_json TEXT NOT NULL, receipt_hash TEXT NOT NULL, event_head_hash TEXT, created_at TEXT NOT NULL)",
                    "CREATE TABLE IF NOT EXISTS idempotency_records (idempotency_key TEXT PRIMARY KEY, content_hash TEXT NOT NULL, request_id TEXT NOT NULL UNIQUE, status TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, FOREIGN KEY(request_id) REFERENCES execution_requests(request_id))",
                    "CREATE INDEX IF NOT EXISTS idx_measurements_source_measurement ON measurements(source_id, measurement_id)",
                    "CREATE INDEX IF NOT EXISTS idx_events_trace_sequence ON trace_events(trace_id, sequence)",
                    "CREATE INDEX IF NOT EXISTS idx_executions_trace ON executions(trace_id)",
                    "CREATE INDEX IF NOT EXISTS idx_receipts_trace ON receipts(trace_id)",
                    "CREATE INDEX IF NOT EXISTS idx_receipts_execution ON receipts(execution_id)",
                )
                for statement in statements:
                    db.execute(statement)
                db.execute("INSERT INTO schema_migrations VALUES (1, ?)", (_now(),))
                applied.add(1)
            if 2 not in applied:
                # B2 used one denormalized row per key. Preserve it for audit,
                # and copy every recoverable field to the normalized tables.
                old = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='traces'").fetchone()
                if old:
                    cols = {r[1] for r in db.execute("PRAGMA table_info(traces)")}
                    needed = {"idem", "content_hash", "trace_id", "status", "execution_id", "receipt_id", "payload", "updated_at"}
                    if needed.issubset(cols):
                        rows = db.execute("SELECT idem, content_hash, trace_id, status, execution_id, receipt_id, payload, updated_at FROM traces").fetchall()
                        for row in rows:
                            self._migrate_b2_row(db, row)
                db.execute("INSERT INTO schema_migrations VALUES (2, ?)", (_now(),))

    @staticmethod
    def _migrate_b2_row(db: sqlite3.Connection, row: sqlite3.Row) -> None:
        key, digest, trace_id, status = row["idem"], row["content_hash"], row["trace_id"], row["status"]
        payload_text = row["payload"]
        try:
            payload = json.loads(payload_text)
        except (TypeError, json.JSONDecodeError):
            payload = {"trace_id": trace_id, "status": status, "legacy_payload": payload_text}
        now = row["updated_at"] or _now()
        request_id = "legacy:" + str(key)
        db.execute("INSERT OR IGNORE INTO execution_requests VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (request_id, trace_id, key, digest, status, _json(payload), now, now))
        db.execute("INSERT OR IGNORE INTO idempotency_records VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (key, digest, request_id, status, _json(payload), now, now))
        execution_id, receipt_id = row["execution_id"], row["receipt_id"]
        if execution_id:
            db.execute("INSERT OR IGNORE INTO executions VALUES (?, ?, ?, ?, ?)",
                       (execution_id, trace_id, status, _json(payload.get("receipt", {})), now))
        receipt = payload.get("receipt")
        if receipt_id and receipt is not None:
            db.execute("INSERT OR IGNORE INTO receipts VALUES (?, ?, ?, ?, ?, ?, NULL, ?)",
                       (receipt_id, trace_id, execution_id, status, _json(receipt), sha256_v1_hex(receipt), now))

    def close(self) -> None:
        with self._lock:
            self.db.close()

    def get(self, idem: str) -> sqlite3.Row | None:
        with self._lock:
            return self.db.execute("""SELECT i.idempotency_key AS idem, i.content_hash, i.status,
                r.trace_id, e.execution_id, rc.receipt_id, i.payload_json AS payload
                FROM idempotency_records i JOIN execution_requests r ON r.request_id=i.request_id
                LEFT JOIN executions e ON e.trace_id=r.trace_id
                LEFT JOIN receipts rc ON rc.trace_id=r.trace_id
                WHERE i.idempotency_key=? LIMIT 1""", (idem,)).fetchone()

    def request_envelope(self, idem: str) -> dict[str, Any] | None:
        row = self.db.execute("SELECT request_json FROM execution_requests WHERE idempotency_key=? LIMIT 1", (idem,)).fetchone()
        return json.loads(row[0]) if row else None

    @staticmethod
    def decode(row: sqlite3.Row) -> dict[str, Any]:
        if "payload" in row.keys():
            return json.loads(row["payload"])
        return json.loads(row["payload_json"])

    def claim(self, idem: str, content_hash: str, trace_id: str, request_envelope: dict[str, Any], raw_payload: dict[str, Any], normalized: dict[str, Any]) -> tuple[bool, sqlite3.Row]:
        now, request_id = _now(), str(uuid.uuid4())
        with self.transaction(immediate=True) as db:
            row = self.get(idem)
            if row:
                return False, row
            trace_owner = db.execute(
                "SELECT idempotency_key FROM execution_requests WHERE trace_id=? LIMIT 1",
                (trace_id,),
            ).fetchone()
            if trace_owner:
                raise TraceIdConflictError(trace_id)
            db.execute("INSERT INTO execution_requests VALUES (?, ?, ?, ?, 'PROCESSING', ?, ?, ?)",
                       (request_id, trace_id, idem, content_hash, _json(request_envelope), now, now))
            db.execute("INSERT INTO idempotency_records VALUES (?, ?, ?, 'PROCESSING', ?, ?, ?)",
                       (idem, content_hash, request_id, _json({"trace_id": trace_id, "status": "PROCESSING"}), now, now))
            m = request_envelope["measurement"]
            db.execute("INSERT INTO measurements VALUES (?, ?, ?, ?, ?, ?)",
                       (trace_id, m.get("source_id"), m.get("measurement_id"), _json(raw_payload), _json(normalized), now))
            self.append_event(db, trace_id, "request_claimed", {"idempotency_key": idem, "content_hash": content_hash, "measurement": m, "raw_payload": raw_payload})
            row = self.get(idem)
            return True, row

    @staticmethod
    def append_event(db: sqlite3.Connection, trace_id: str, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        previous = db.execute("SELECT sequence, event_hash FROM trace_events WHERE trace_id=? ORDER BY sequence DESC LIMIT 1", (trace_id,)).fetchone()
        sequence = previous["sequence"] + 1 if previous else 0
        prev_hash = previous["event_hash"] if previous else None
        body = {"event_id": str(uuid.uuid4()), "trace_id": trace_id, "sequence": sequence,
                "event_type": event_type, "payload": copy.deepcopy(payload), "occurred_at": _now(),
                "previous_event_hash": prev_hash}
        digest = sha256_v1_hex(body)
        db.execute("INSERT INTO trace_events VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (body["event_id"], trace_id, sequence, event_type, _json(payload), body["occurred_at"], prev_hash, digest))
        return {**body, "event_hash": digest}

    def add_event(self, trace_id: str, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self.transaction(immediate=True) as db:
            return self.append_event(db, trace_id, event_type, payload)

    def update_request(self, idem: str, status: str, result: dict[str, Any], execution_id: str | None = None, receipt_id: str | None = None) -> None:
        now = _now()
        with self.transaction(immediate=True) as db:
            row = db.execute("SELECT request_id, trace_id FROM execution_requests WHERE idempotency_key=?", (idem,)).fetchone()
            if not row:
                raise KeyError(idem)
            db.execute("UPDATE execution_requests SET status=?, updated_at=? WHERE request_id=?", (status, now, row["request_id"]))
            db.execute("UPDATE idempotency_records SET status=?, payload_json=?, updated_at=? WHERE idempotency_key=?",
                       (status, _json(result), now, idem))
            if execution_id:
                db.execute("INSERT INTO executions VALUES (?, ?, ?, ?, ?) ON CONFLICT(execution_id) DO UPDATE SET status=excluded.status, payload_json=excluded.payload_json",
                           (execution_id, row["trace_id"], status, _json(result.get("receipt", {})), now))
            if receipt_id and result.get("receipt") is not None:
                head = db.execute("SELECT event_hash FROM trace_events WHERE trace_id=? ORDER BY sequence DESC LIMIT 1", (row["trace_id"],)).fetchone()
                receipt = result["receipt"]
                db.execute("INSERT INTO receipts VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                           (receipt_id, row["trace_id"], execution_id, status, _json(receipt), sha256_v1_hex(receipt), head[0] if head else None, now))

    def persist_completed(self, idem: str, result: dict[str, Any], raw_payload: dict[str, Any], execution_id: str, receipt_id: str) -> None:
        now = _now()
        trace_id = result["trace_id"]
        with self.transaction(immediate=True) as db:
            self.append_event(db, trace_id, "qhp_execution_completed", {"execution_id": execution_id, "receipt_id": receipt_id, "receipt_sha256": sha256_v1_hex(result["receipt"])})
            head = db.execute("SELECT event_hash FROM trace_events WHERE trace_id=? ORDER BY sequence DESC LIMIT 1", (trace_id,)).fetchone()[0]
            db.execute("UPDATE execution_requests SET status='COMPLETED', updated_at=? WHERE idempotency_key=?", (now, idem))
            db.execute("UPDATE idempotency_records SET status='COMPLETED', payload_json=?, updated_at=? WHERE idempotency_key=?", (_json(result), now, idem))
            db.execute("INSERT INTO executions VALUES (?, ?, 'COMPLETED', ?, ?)", (execution_id, trace_id, _json(result["receipt"]["model_execution"]), now))
            db.execute("INSERT INTO receipts VALUES (?, ?, ?, 'COMPLETED', ?, ?, ?, ?)", (receipt_id, trace_id, execution_id, _json(result["receipt"]), sha256_v1_hex(result["receipt"]), head, now))

    def events(self, trace_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.db.execute("SELECT event_id, trace_id, sequence, event_type, payload_json, occurred_at, previous_event_hash, event_hash FROM trace_events WHERE trace_id=? ORDER BY sequence", (trace_id,)).fetchall()
        return [{"event_id": r["event_id"], "trace_id": r["trace_id"], "sequence": r["sequence"],
                 "event_type": r["event_type"], "payload": json.loads(r["payload_json"]),
                 "occurred_at": r["occurred_at"], "previous_event_hash": r["previous_event_hash"], "event_hash": r["event_hash"]} for r in rows]

    def measurement(self, trace_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.db.execute("SELECT trace_id, source_id, measurement_id, raw_json, normalized_json, created_at FROM measurements WHERE trace_id=? OR measurement_id=? ORDER BY CASE WHEN trace_id=? THEN 0 ELSE 1 END LIMIT 1", (trace_id, trace_id, trace_id)).fetchone()
        if not row: return None
        return {"trace_id": row["trace_id"], "source_id": row["source_id"], "measurement_id": row["measurement_id"], "raw": json.loads(row["raw_json"]), "normalized": json.loads(row["normalized_json"]) if row["normalized_json"] else None, "created_at": row["created_at"]}

    def execution(self, execution_id: str) -> dict[str, Any] | None:
        row = self.db.execute("SELECT execution_id, trace_id, status, payload_json, created_at FROM executions WHERE execution_id=? LIMIT 1", (execution_id,)).fetchone()
        if row is None:
            return None
        return {"execution_id": row["execution_id"], "trace_id": row["trace_id"],
                "status": row["status"], "execution": json.loads(row["payload_json"]),
                "created_at": row["created_at"]}

    def receipt_row(self, receipt_id: str) -> sqlite3.Row | None:
        with self._lock:
            return self.db.execute("SELECT receipt_id, trace_id, execution_id, status, payload_json, receipt_hash, event_head_hash, created_at FROM receipts WHERE receipt_id=? LIMIT 1", (receipt_id,)).fetchone()

    def verify_receipt(self, receipt_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.receipt_row(receipt_id)
            if not row: return None
            receipt = json.loads(row["payload_json"])
            events = self.events(row["trace_id"])
            valid_chain = _verify_stored_events(events)
            receipt_hash_valid = hmac.compare_digest(sha256_v1_hex(receipt), row["receipt_hash"])
            head_valid = bool(events and events[-1]["event_hash"] == row["event_head_hash"])
            try:
                validate_envelope(receipt)
                envelope_valid = True
            except (ContractValidationError, ValueError, TypeError, KeyError):
                envelope_valid = False
            valid = valid_chain and receipt_hash_valid and head_valid and envelope_valid
            return {"receipt_id": receipt_id, "trace_id": row["trace_id"],
                    "status": "VERIFIED_SOFTWARE_TRACE" if valid else "INCONCLUSIVE",
                    "verification_classification": "PARTIALLY_IMPLEMENTED" if valid else "INCONCLUSIVE",
                    "integrity_valid": valid, "event_chain_valid": valid_chain,
                    "receipt_hash_valid": receipt_hash_valid, "event_head_valid": head_valid,
                    "envelope_valid": envelope_valid, "event_count": len(events), "receipt_sha256": sha256_v1_hex(receipt)}


class LazySQLiteStore:
    """Defer the default on-disk database open until an ASGI request uses it."""

    def __init__(self, path_factory: Any) -> None:
        self._path_factory = path_factory
        self._store: SQLiteStore | None = None
        self._lock = threading.Lock()

    def _get_store(self) -> SQLiteStore:
        if self._store is None:
            with self._lock:
                if self._store is None:
                    self._store = SQLiteStore(self._path_factory())
        return self._store

    def __getattr__(self, operation: str) -> Any:
        return getattr(self._get_store(), operation)


def _verify_stored_events(events: list[dict[str, Any]]) -> bool:
    if not events: return False
    previous = None
    try:
        for index, event in enumerate(events):
            if event["sequence"] != index or event["previous_event_hash"] != previous:
                return False
            body = {key: event[key] for key in ("event_id", "trace_id", "sequence", "event_type", "payload", "occurred_at", "previous_event_hash")}
            if sha256_v1_hex(body) != event["event_hash"]: return False
            previous = event["event_hash"]
    except (KeyError, TypeError, ValueError, RecursionError):
        return False
    return True


class IMTService:
    def __init__(self, qhp: QHPClient, store: IMTStorage, api_key: str) -> None:
        self.qhp, self.store, self.api_key = qhp, store, api_key

    def _authenticate(self, supplied: str | None) -> None:
        if (not isinstance(supplied, str) or not supplied or not self.api_key
                or not hmac.compare_digest(supplied, self.api_key)):
            raise HTTPException(status_code=401, detail={"error": "unauthorized"})

    def submit(self, payload: dict[str, Any], idempotency_key: str) -> dict[str, Any]:
        if (not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 128
                or not re.fullmatch(r"[A-Za-z0-9._:-]+", idempotency_key)):
            raise HTTPException(status_code=400, detail={"error": "invalid_idempotency_key"})
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail={"error": "invalid_request"})
        content_hash = sha256_v1_hex(payload)
        existing = self.store.get(idempotency_key)
        if existing:
            return self._replay(existing, content_hash, idempotency_key)
        trace_id = str(payload.get("trace_id") or f"trace:{uuid.uuid4()}")
        try:
            request_envelope = self._request_envelope(payload, trace_id)
            self._validate_request(request_envelope)
        except (ContractValidationError, ValueError, TypeError, KeyError) as exc:
            # Do not reflect request content or implementation details in HTTP errors.
            raise HTTPException(status_code=422, detail={"error": "invalid_request"}) from exc
        normalized = request_envelope["transmission"]["exact_qhp_input"]
        try:
            owner, row = self.store.claim(idempotency_key, content_hash, trace_id, request_envelope, payload, normalized)
        except TraceIdConflictError as exc:
            raise HTTPException(status_code=409, detail={"error": "trace_id_already_claimed"}) from exc
        if not hmac.compare_digest(row["content_hash"], content_hash):
            raise HTTPException(status_code=409, detail={"error": "idempotency_key_reused_with_different_content"})
        if not owner:
            return self._replay(row, content_hash, idempotency_key)
        try:
            response = self.qhp.execute(request_envelope)
            final = self._final_envelope(request_envelope, response)
            validate_envelope(final)
        except Exception as exc:
            invalid_response = isinstance(exc, (ContractValidationError, ValueError, TypeError, KeyError))
            durable_status = "INCONCLUSIVE"
            error = "qhp_response_invalid" if invalid_response else "qhp_unavailable"
            durable_result = {"trace_id": trace_id, "status": durable_status, "error": error}
            self.store.add_event(trace_id, "qhp_execution_outcome_unknown", {"status": durable_status, "error": error})
            self.store.update_request(idempotency_key, durable_status, durable_result)
            # Keep the B2 synchronous transport-failure response unchanged;
            # the durable row remains INCONCLUSIVE for safe later resolution.
            if not invalid_response:
                return {"trace_id": trace_id, "status": "FAILED", "error": error}
            return durable_result
        receipt_id = f"receipt:{uuid.uuid4()}"
        result = {"trace_id": trace_id, "status": "COMPLETED", "execution_id": final["model_execution"]["execution_id"],
                  "receipt_id": receipt_id, "normalized_value": final["transmission"]["exact_qhp_input"]["value"], "unit": "K", "receipt": final}
        self.store.persist_completed(idempotency_key, result, payload, result["execution_id"], receipt_id)
        return result

    def _replay(self, row: sqlite3.Row, content_hash: str, idempotency_key: str) -> dict[str, Any]:
        if not hmac.compare_digest(row["content_hash"], content_hash):
            raise HTTPException(status_code=409, detail={"error": "idempotency_key_reused_with_different_content"})
        result = self.store.decode(row)
        if row["status"] == "COMPLETED": return result
        if row["status"] in {"PROCESSING", "INCONCLUSIVE"}:
            recovered = self._recover(row)
            if recovered is not None:
                return self._complete_recovered(row, recovered)
            return {"trace_id": row["trace_id"], "status": "INCONCLUSIVE", "error": "qhp_outcome_unknown_no_safe_retry"}
        return result

    def _recover(self, row: sqlite3.Row) -> dict[str, Any] | None:
        for name, value in (("get_execution", row["execution_id"]), ("get_execution_by_trace", row["trace_id"])):
            method = getattr(self.qhp, name, None)
            if not callable(method) or not value: continue
            try:
                result = method(value)
                if isinstance(result, dict) and isinstance(result.get("model_execution"), dict): result = result["model_execution"]
                if isinstance(result, dict) and all(k in result for k in ("execution_id", "model_id", "model_version", "consumed_input_sha256", "result")):
                    return result
            except Exception:
                continue
        return None

    def _complete_recovered(self, row: sqlite3.Row, response: dict[str, Any]) -> dict[str, Any]:
        request = self.store.request_envelope(row["idem"])
        if request is None:
            return {"trace_id": row["trace_id"], "status": "INCONCLUSIVE", "error": "qhp_recovery_request_missing"}
        try:
            final = self._final_envelope(request, response)
            validate_envelope(final)
        except (ContractValidationError, ValueError, TypeError, KeyError):
            return {"trace_id": row["trace_id"], "status": "INCONCLUSIVE", "error": "qhp_recovery_response_invalid"}
        receipt_id = f"receipt:{uuid.uuid4()}"
        result = {"trace_id": row["trace_id"], "status": "COMPLETED", "execution_id": final["model_execution"]["execution_id"],
                  "receipt_id": receipt_id, "normalized_value": final["transmission"]["exact_qhp_input"]["value"], "unit": "K", "receipt": final}
        self.store.persist_completed(row["idem"], result, {}, result["execution_id"], receipt_id)
        return result

    @staticmethod
    def _request_envelope(payload: dict[str, Any], trace_id: str) -> dict[str, Any]:
        measurement = copy.deepcopy(payload.get("measurement", payload))
        if not isinstance(measurement, dict): raise ValueError("measurement must be an object")
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        measurement.setdefault("received_at", now)
        body = {k: v for k, v in measurement.items() if k != "data_sha256"}
        measurement["data_sha256"] = sha256_v1_hex(body)
        value = float(measurement["value"])
        normalized = value + 273.15 if measurement.get("unit") == "degC" else value
        qhp_input = {"trace_id": trace_id, "measurement_id": measurement["measurement_id"], "source_id": measurement["source_id"],
                     "quantity": measurement["quantity"], "value": normalized, "unit": "K",
                     "parameters": {"fluid_type": "H2", "pressure_pa": 101325.0}}
        return {"contract_version": "lame-trace-envelope.v1", "canonicalization": "lame-json-utf8-sortkeys.v1",
                "trace_id": trace_id, "provenance": payload.get("provenance", {"kind": "synthetic", "reference": "IMT HTTP input",
                "instrumentation": {"status": "unavailable", "reason": "not supplied"}, "calibration": {"status": "unavailable", "reason": "not supplied"}, "uncertainty": {"status": "unavailable", "reason": "not supplied"}}),
                "measurement": measurement, "validation": {"status": "PASS", "checks": ["structure", "integrity", "provenance", "unit_conversion"]},
                "transmission": {"transmission_id": f"tx:{trace_id}", "target": "QHP", "exact_qhp_input": qhp_input, "input_sha256": sha256_v1_hex(qhp_input)},
                "model_execution": {"model_id": "pending", "model_version": "pending", "execution_id": f"pending:{trace_id}",
                                    "consumed_input_sha256": sha256_v1_hex(qhp_input), "result": {"execution_id": f"pending:{trace_id}", "status": "pending"},
                                    "result_sha256": sha256_v1_hex({"execution_id": f"pending:{trace_id}", "status": "pending"})},
                "integrity": {"hash_algorithm": "SHA-256", "hash_scope": "canonical UTF-8 JSON bytes of each named object before its digest field is added"}}

    @staticmethod
    def _validate_request(envelope: dict[str, Any]) -> None:
        m = envelope["measurement"]
        required = ("measurement_id", "source_id", "quantity", "value", "unit", "observed_at", "received_at", "source_metadata", "data_sha256")
        if set(m) != set(required): raise ValueError("measurement fields are invalid")
        probe = copy.deepcopy(envelope); probe["model_execution"] = {**probe["model_execution"], "result_sha256": sha256_v1_hex(probe["model_execution"]["result"])}
        validate_envelope(probe)

    @staticmethod
    def _final_envelope(request: dict[str, Any], response: dict[str, Any]) -> dict[str, Any]:
        required = ("execution_id", "model_id", "model_version", "consumed_input_sha256", "result")
        if any(k not in response for k in required) or not isinstance(response["result"], dict): raise ValueError("incomplete QHP response")
        final = copy.deepcopy(request)
        final["model_execution"] = {"model_id": response["model_id"], "model_version": response["model_version"], "execution_id": response["execution_id"],
            "consumed_input_sha256": response["consumed_input_sha256"], "result": response["result"], "result_sha256": sha256_v1_hex(response["result"])}
        return final


def create_app(qhp_client: QHPClient | None = None, db_path: str | None = None,
               storage: IMTStorage | None = None) -> FastAPI:
    api_key = os.getenv("IMT_API_KEY", "")
    qhp = qhp_client or HTTPQHPClient(os.getenv("QHP_URL", "http://127.0.0.1:8001"), os.getenv("QHP_API_KEY", ""))
    store = storage or SQLiteStore(db_path or os.getenv("IMT_DB_PATH", "imt.sqlite3"))
    service = IMTService(qhp, store, api_key)
    api = FastAPI(title="Industrial Measurement Traceability HTTP API")
    api.state.imt_service = service

    @api.get("/health")
    async def health() -> dict[str, str]: return {"status": "ok", "service": "imt"}

    @api.post("/api/v1/measurements")
    async def submit(request: Request, x_api_key: str | None = Header(default=None), idempotency_key: str | None = Header(default=None)) -> JSONResponse:
        service._authenticate(x_api_key)
        if (not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 128
                or not re.fullmatch(r"[A-Za-z0-9._:-]+", idempotency_key)):
            raise HTTPException(400, detail={"error": "invalid_idempotency_key"})
        try:
            raw_body = await request.body()
            if len(raw_body) > 1_000_000:
                raise HTTPException(413, detail={"error": "request_too_large"})
            body = json.loads(raw_body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise HTTPException(400, detail={"error": "invalid_json"}) from None
        if not isinstance(body, dict): raise HTTPException(422, detail={"error": "invalid_request"})
        return JSONResponse(service.submit(body, idempotency_key))

    @api.get("/api/v1/measurements/{measurement_id}")
    async def measurement(measurement_id: str, x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
        service._authenticate(x_api_key)
        record = store.measurement(measurement_id)
        if record is None: raise HTTPException(404, "measurement not found")
        return record

    @api.get("/api/v1/executions/{execution_id}")
    async def execution(execution_id: str, x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
        service._authenticate(x_api_key)
        record = store.execution(execution_id)
        if record is None: raise HTTPException(404, detail={"error": "not_found"})
        return record

    @api.get("/api/v1/receipts/{receipt_id}")
    async def receipt(receipt_id: str, x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
        service._authenticate(x_api_key)
        row = store.receipt_row(receipt_id)
        if not row: raise HTTPException(404, "receipt not found")
        return {"receipt_id": receipt_id, "status": row["status"], "receipt": json.loads(row["payload_json"]), "receipt_sha256": sha256_v1_hex(json.loads(row["payload_json"]))}

    @api.get("/api/v1/receipts/{receipt_id}/verify")
    async def verify(receipt_id: str, x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
        service._authenticate(x_api_key)
        result = store.verify_receipt(receipt_id)
        if result is None: raise HTTPException(404, "receipt not found")
        return result

    return api


app = create_app(storage=LazySQLiteStore(lambda: os.getenv("IMT_DB_PATH", "imt.sqlite3")))
