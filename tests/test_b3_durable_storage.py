from __future__ import annotations

import json
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
from datetime import datetime, timezone
from pathlib import Path

from industrial_measurement_traceability.core.contract_v1 import sha256_v1_hex
from industrial_measurement_traceability.http_api import IMTService, SQLiteStore


class FakeQHP:
    def __init__(self, block: threading.Event | None = None, started: threading.Event | None = None):
        self.calls = 0
        self.block, self.started = block, started

    def execute(self, envelope):
        self.calls += 1
        if self.started:
            self.started.set()
        if self.block:
            self.block.wait(5)
        qhp_input = envelope["transmission"]["exact_qhp_input"]
        return {"execution_id": "exec-b3", "model_id": "QHP-PVT", "model_version": "pvt-v1",
                "consumed_input_sha256": sha256_v1_hex(qhp_input),
                "result": {"execution_id": "exec-b3", "density_kg_m3": 0.0822, "unit": "kg/m3"}}


def measurement():
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return {"measurement": {"measurement_id": "b3-reading", "source_id": "b3-sensor", "quantity": "temperature",
            "value": 25.0, "unit": "degC", "observed_at": now, "source_metadata": {"origin": "b3-test"}},
            "provenance": {"kind": "synthetic", "reference": "B3 test", "instrumentation": {"status": "unavailable", "reason": "test"},
            "calibration": {"status": "unavailable", "reason": "test"}, "uncertainty": {"status": "unavailable", "reason": "test"}}}


class DurableStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp.name) / "imt.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def test_fresh_migrations_are_versioned_and_idempotent(self):
        store = SQLiteStore(self.db_path)
        self.assertEqual([r[0] for r in store.db.execute("SELECT version FROM schema_migrations ORDER BY version")], [1, 2])
        expected = {"measurements", "trace_events", "executions", "execution_requests", "receipts", "idempotency_records"}
        actual = {r[0] for r in store.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue(expected.issubset(actual))
        store.close()
        store = SQLiteStore(self.db_path)
        self.assertEqual([r[0] for r in store.db.execute("SELECT version FROM schema_migrations ORDER BY version")], [1, 2])
        store.close()

    def test_normalized_tables_enforce_foreign_keys(self):
        store = SQLiteStore(self.db_path)
        expected = {"measurements", "trace_events", "executions", "receipts", "idempotency_records"}
        actual = {table for table in expected if list(store.db.execute(f"PRAGMA foreign_key_list({table})"))}
        self.assertEqual(actual, expected)
        self.assertEqual(store.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        store.close()

    def test_migrates_old_b2_traces_table_and_replays_completed_payload(self):
        old_payload = {"trace_id": "legacy-trace", "status": "COMPLETED", "execution_id": "legacy-exec",
                       "receipt_id": "legacy-receipt", "normalized_value": 298.15, "unit": "K", "receipt": {"old": "receipt"}}
        db = sqlite3.connect(self.db_path)
        db.execute("CREATE TABLE traces (idem TEXT PRIMARY KEY, content_hash TEXT NOT NULL, trace_id TEXT NOT NULL, status TEXT NOT NULL, execution_id TEXT, receipt_id TEXT, payload TEXT NOT NULL, updated_at TEXT NOT NULL)")
        db.execute("INSERT INTO traces VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   ("legacy-key", sha256_v1_hex({"a": 1}), "legacy-trace", "COMPLETED", "legacy-exec", "legacy-receipt", json.dumps(old_payload), "2026-12-18T00:00:00+00:00"))
        db.commit(); db.close()
        store = SQLiteStore(self.db_path)
        self.assertEqual(store.decode(store.get("legacy-key")), old_payload)
        self.assertEqual(store.db.execute("SELECT COUNT(*) FROM executions WHERE execution_id='legacy-exec'").fetchone()[0], 1)
        self.assertEqual(store.db.execute("SELECT COUNT(*) FROM receipts WHERE receipt_id='legacy-receipt'").fetchone()[0], 1)
        store.close()
        reopened = SQLiteStore(self.db_path)
        self.assertEqual(store_row_payload(reopened, "legacy-key"), old_payload)
        reopened.close()

    def test_completed_replay_survives_close_and_reopen_and_persists_separate_raw_normalized(self):
        qhp = FakeQHP()
        store = SQLiteStore(self.db_path)
        body = measurement()
        result = IMTService(qhp, store, "secret").submit(body, "durable-key")
        trace_id, receipt_id, execution_id = result["trace_id"], result["receipt_id"], result["execution_id"]
        store.close()
        reopened = SQLiteStore(self.db_path)
        replay = IMTService(qhp, reopened, "secret").submit(body, "durable-key")
        self.assertEqual(result, replay)
        self.assertEqual(qhp.calls, 1)
        persisted = reopened.measurement(trace_id)
        self.assertEqual(persisted["raw"]["measurement"]["unit"], "degC")
        self.assertEqual(persisted["normalized"]["unit"], "K")
        self.assertEqual(len(reopened.events(trace_id)), 2)
        self.assertEqual(reopened.db.execute("SELECT execution_id FROM executions WHERE execution_id=? LIMIT 1", (execution_id,)).fetchone()[0], execution_id)
        self.assertIsNotNone(reopened.receipt_row(receipt_id))
        reopened.close()

    def test_content_conflict_is_409_without_second_qhp_call(self):
        from fastapi import HTTPException
        qhp, store = FakeQHP(), SQLiteStore(self.db_path)
        service = IMTService(qhp, store, "secret")
        service.submit(measurement(), "same-key")
        changed = measurement(); changed["measurement"]["value"] = 26.0
        with self.assertRaises(HTTPException) as caught:
            service.submit(changed, "same-key")
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(qhp.calls, 1)
        store.close()

    def test_duplicate_trace_id_with_new_idempotency_key_returns_409_without_mutation(self):
        from fastapi.testclient import TestClient
        from industrial_measurement_traceability.http_api import create_app

        qhp = FakeQHP()
        with patch.dict("os.environ", {"IMT_API_KEY": "secret"}):
            api = create_app(qhp, self.db_path)
        client = TestClient(api, raise_server_exceptions=False)
        headers = {"X-API-Key": "secret", "Idempotency-Key": "trace-owner"}
        first_body = measurement()
        first_body["trace_id"] = "shared-trace"
        first = client.post("/api/v1/measurements", json=first_body, headers=headers)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["status"], "COMPLETED")

        second_body = measurement()
        second_body["trace_id"] = "shared-trace"
        second_body["measurement"]["measurement_id"] = "different-reading"
        second_body["measurement"]["value"] = 26.0
        conflict_headers = {**headers, "Idempotency-Key": "different-owner"}
        second = client.post("/api/v1/measurements", json=second_body, headers=conflict_headers)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.json()["detail"], {"error": "trace_id_already_claimed"})
        store = api.state.imt_service.store
        self.assertEqual(qhp.calls, 1)
        self.assertEqual(store.db.execute("SELECT COUNT(*) FROM execution_requests").fetchone()[0], 1)
        self.assertEqual(store.db.execute("SELECT COUNT(*) FROM trace_events WHERE trace_id='shared-trace'").fetchone()[0], 2)
        self.assertEqual(store.db.execute("SELECT COUNT(*) FROM receipts WHERE trace_id='shared-trace'").fetchone()[0], 1)
        self.assertEqual(store.verify_receipt(first.json()["receipt_id"])["status"], "VERIFIED_SOFTWARE_TRACE")
        store.close()

    def test_shared_store_serializes_full_transaction_across_threads(self):
        store = SQLiteStore(self.db_path)
        store.db.execute("CREATE TABLE transaction_lock_probe (value TEXT NOT NULL)")
        first_inside, release_first = threading.Event(), threading.Event()
        second_attempting, second_done = threading.Event(), threading.Event()
        reader_attempting, reader_done = threading.Event(), threading.Event()
        reader_result = {}
        outcomes = []

        def first_writer():
            try:
                with store.transaction(immediate=True) as db:
                    db.execute("INSERT INTO transaction_lock_probe VALUES ('first')")
                    first_inside.set()
                    if not release_first.wait(3):
                        raise TimeoutError("first transaction release timed out")
                outcomes.append("first committed")
            except Exception as exc:
                outcomes.append(f"first failed: {exc!r}")

        def second_writer():
            try:
                second_attempting.set()
                with store.transaction(immediate=True) as db:
                    db.execute("INSERT INTO transaction_lock_probe VALUES ('second')")
                outcomes.append("second committed")
            except Exception as exc:
                outcomes.append(f"second failed: {exc!r}")
            finally:
                second_done.set()

        def concurrent_reader():
            reader_attempting.set()
            reader_result["row"] = store.get("not-present")
            reader_done.set()

        first_thread = threading.Thread(target=first_writer)
        second_thread = threading.Thread(target=second_writer)
        reader_thread = threading.Thread(target=concurrent_reader)
        first_thread.start()
        self.assertTrue(first_inside.wait(2), "first transaction did not start")
        second_thread.start()
        self.assertTrue(second_attempting.wait(2), "second transaction did not attempt to start")
        reader_thread.start()
        self.assertTrue(reader_attempting.wait(2), "concurrent read did not attempt to start")
        self.assertFalse(second_done.wait(0.1), "second transaction must wait for the first transaction")
        self.assertFalse(reader_done.wait(0.1), "concurrent read must wait for the first transaction")
        release_first.set()
        first_thread.join(5)
        second_thread.join(5)
        reader_thread.join(5)
        self.assertFalse(first_thread.is_alive())
        self.assertFalse(second_thread.is_alive())
        self.assertFalse(reader_thread.is_alive())
        self.assertEqual(outcomes, ["first committed", "second committed"])
        self.assertIsNone(reader_result["row"])
        rows = [row[0] for row in store.db.execute("SELECT value FROM transaction_lock_probe ORDER BY value")]
        self.assertEqual(rows, ["first", "second"])
        store.close()

    def test_transactional_claim_prevents_concurrent_duplicate_qhp_call(self):
        release, started = threading.Event(), threading.Event()
        path = self.db_path
        store_a, store_b = SQLiteStore(path), SQLiteStore(path)
        qhp_a, qhp_b = FakeQHP(release, started), FakeQHP()
        service_a, service_b = IMTService(qhp_a, store_a, "secret"), IMTService(qhp_b, store_b, "secret")
        body = measurement()
        outcome = {}
        thread = threading.Thread(target=lambda: outcome.setdefault("first", service_a.submit(body, "racing-key")))
        thread.start()
        self.assertTrue(started.wait(3), "first QHP request did not start")
        second = service_b.submit(body, "racing-key")
        self.assertEqual(second["status"], "INCONCLUSIVE")
        self.assertEqual(qhp_b.calls, 0)
        release.set(); thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(outcome["first"]["status"], "COMPLETED")
        self.assertEqual(qhp_a.calls + qhp_b.calls, 1)
        store_a.close(); store_b.close()

    def test_unknown_processing_recovery_never_reexecutes_and_accepts_valid_qhp_status(self):
        seed = SQLiteStore(self.db_path)
        body = measurement()
        from industrial_measurement_traceability.http_api import IMTService
        envelope = IMTService._request_envelope(body, "recovery-trace")
        IMTService._validate_request(envelope)
        normalized = envelope["transmission"]["exact_qhp_input"]
        _, row = seed.claim("recovery-key", sha256_v1_hex(body), "recovery-trace", envelope, body, normalized)
        seed.close()

        class RecoveryQHP:
            def __init__(self): self.execute_calls = 0; self.lookup_calls = 0
            def execute(self, envelope): self.execute_calls += 1; raise AssertionError("must not resubmit")
            def get_execution_by_trace(self, trace_id):
                self.lookup_calls += 1
                qhp_input = envelope["transmission"]["exact_qhp_input"]
                return {"execution_id": "recovered-exec", "model_id": "QHP-PVT", "model_version": "pvt-v1",
                        "consumed_input_sha256": sha256_v1_hex(qhp_input), "result": {"execution_id": "recovered-exec", "density_kg_m3": 0.08}}
        qhp, reopened = RecoveryQHP(), SQLiteStore(self.db_path)
        recovered = IMTService(qhp, reopened, "secret").submit(body, "recovery-key")
        self.assertEqual(recovered["status"], "COMPLETED")
        self.assertEqual(qhp.execute_calls, 0)
        self.assertEqual(qhp.lookup_calls, 1)
        reopened.close()

    def test_unknown_processing_without_status_api_stays_inconclusive_and_does_not_retry(self):
        store = SQLiteStore(self.db_path)
        body = measurement(); envelope = IMTService._request_envelope(body, "uncertain-trace")
        IMTService._validate_request(envelope)
        store.claim("uncertain-key", sha256_v1_hex(body), "uncertain-trace", envelope, body, envelope["transmission"]["exact_qhp_input"])
        store.close()
        qhp, reopened = FakeQHP(), SQLiteStore(self.db_path)
        answer = IMTService(qhp, reopened, "secret").submit(body, "uncertain-key")
        self.assertEqual(answer["status"], "INCONCLUSIVE")
        self.assertEqual(qhp.calls, 0)
        reopened.close()

    def test_transport_failure_is_durably_inconclusive_for_safe_replay(self):
        class FailingQHP(FakeQHP):
            def execute(self, envelope):
                self.calls += 1
                raise OSError("connection lost after request")
        qhp, store = FailingQHP(), SQLiteStore(self.db_path)
        body = measurement()
        service = IMTService(qhp, store, "secret")
        first = service.submit(body, "ambiguous-transport")
        self.assertEqual(first["status"], "FAILED")  # B2 immediate response contract
        self.assertEqual(store.get("ambiguous-transport")["status"], "INCONCLUSIVE")
        replay = service.submit(body, "ambiguous-transport")
        self.assertEqual(replay["status"], "INCONCLUSIVE")
        self.assertEqual(qhp.calls, 1)
        store.close()

    def test_receipt_verification_detects_payload_tampering_and_missing_event(self):
        store = SQLiteStore(self.db_path)
        result = IMTService(FakeQHP(), store, "secret").submit(measurement(), "verify-key")
        receipt_id, trace_id = result["receipt_id"], result["trace_id"]
        verified = store.verify_receipt(receipt_id)
        self.assertEqual(verified["status"], "VERIFIED_SOFTWARE_TRACE")
        store.db.execute("UPDATE trace_events SET payload_json='{}' WHERE trace_id=? AND sequence=0", (trace_id,))
        self.assertEqual(store.verify_receipt(receipt_id)["status"], "INCONCLUSIVE")
        store.db.execute("UPDATE trace_events SET payload_json=? WHERE trace_id=? AND sequence=0", (json.dumps(store.events(trace_id)[0]["payload"]), trace_id))
        store.db.execute("DELETE FROM trace_events WHERE trace_id=? AND sequence=0", (trace_id,))
        verification = store.verify_receipt(receipt_id)
        self.assertEqual(verification["status"], "INCONCLUSIVE")
        self.assertFalse(verification["event_chain_valid"])
        # Restore the event stream and prove that the persisted receipt digest
        # independently detects a receipt payload modification.
        store.db.execute("DELETE FROM trace_events WHERE trace_id=?", (trace_id,))
        store.append_event(store.db, trace_id, "request_claimed", {"test": "restore-for-receipt-tamper"})
        store.append_event(store.db, trace_id, "qhp_execution_completed", {"test": "restore"})
        store.db.execute("UPDATE receipts SET payload_json='{}' WHERE receipt_id=?", (receipt_id,))
        self.assertFalse(store.verify_receipt(receipt_id)["receipt_hash_valid"])
        store.close()

    def test_http_consultation_and_receipt_verification_routes(self):
        from fastapi.testclient import TestClient
        from industrial_measurement_traceability.http_api import create_app
        with patch.dict("os.environ", {"IMT_API_KEY": "secret"}):
            api = create_app(FakeQHP(), self.db_path)
        client = TestClient(api)
        result = IMTService(FakeQHP(), api.state.imt_service.store, "secret").submit(measurement(), "http-key")
        headers = {"X-API-Key": "secret"}
        measurement_id = result["receipt"]["measurement"]["measurement_id"]
        self.assertEqual(client.get(f"/api/v1/measurements/{measurement_id}", headers=headers).status_code, 200)
        self.assertEqual(client.get(f"/api/v1/measurements/{result['trace_id']}", headers=headers).status_code, 200)
        self.assertEqual(client.get(f"/api/v1/executions/{result['execution_id']}", headers=headers).status_code, 200)
        self.assertEqual(client.get(f"/api/v1/receipts/{result['receipt_id']}", headers=headers).status_code, 200)
        verified = client.get(f"/api/v1/receipts/{result['receipt_id']}/verify", headers=headers)
        self.assertEqual(verified.status_code, 200)
        self.assertEqual(verified.json()["status"], "VERIFIED_SOFTWARE_TRACE")
        self.assertEqual(client.get(f"/api/v1/measurements/{result['trace_id']}").status_code, 401)
        api.state.imt_service.store.close()


def store_row_payload(store: SQLiteStore, idem: str):
    return store.decode(store.get(idem))


if __name__ == "__main__":
    unittest.main(verbosity=2)
