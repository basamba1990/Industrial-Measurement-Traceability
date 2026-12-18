from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from industrial_measurement_traceability.http_api import IMTService, SQLiteStore
from industrial_measurement_traceability.core.contract_v1 import sha256_v1_hex


class FakeQHP:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.calls = response, error, 0

    def execute(self, envelope):
        self.calls += 1
        if self.error:
            raise self.error
        inp = envelope["transmission"]["exact_qhp_input"]
        return self.response or {
            "execution_id": "exec-test-1", "model_id": "QHP-PVT",
            "model_version": "pvt-test-v1",
            "consumed_input_sha256": sha256_v1_hex(inp),
            "result": {"execution_id": "exec-test-1", "density_kg_m3": 0.0822, "unit": "kg/m3"},
        }


def measurement():
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return {"measurement": {"measurement_id": "m-http-1", "source_id": "sensor-1", "quantity": "temperature",
            "value": 25.0, "unit": "degC", "observed_at": now, "source_metadata": {"origin": "test"}},
            "provenance": {"kind": "synthetic", "reference": "unit test", "instrumentation": {"status": "unavailable", "reason": "test"},
            "calibration": {"status": "unavailable", "reason": "test"}, "uncertainty": {"status": "unavailable", "reason": "test"}}}


class HTTPApiServiceTests(unittest.TestCase):
    def service(self, qhp):
        self.tmp = tempfile.TemporaryDirectory()
        return IMTService(qhp, SQLiteStore(str(Path(self.tmp.name) / "imt.db")), "imt-secret")

    def test_conversion_http_payload_and_verified_receipt(self):
        qhp = FakeQHP()
        result = self.service(qhp).submit(measurement(), "idem-1")
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(result["normalized_value"], 298.15)
        self.assertEqual(qhp.calls, 1)
        self.assertEqual(result["receipt"]["transmission"]["exact_qhp_input"]["unit"], "K")
        self.assertEqual(result["receipt"]["model_execution"]["consumed_input_sha256"], result["receipt"]["transmission"]["input_sha256"])

    def test_same_idempotency_key_replays_and_changed_content_is_conflict(self):
        qhp = FakeQHP(); service = self.service(qhp)
        first = service.submit(measurement(), "idem-stable")
        second = service.submit(measurement(), "idem-stable")
        self.assertEqual(first, second); self.assertEqual(qhp.calls, 1)
        changed = measurement(); changed["measurement"]["value"] = 26.0
        with self.assertRaisesRegex(Exception, "different_content"):
            service.submit(changed, "idem-stable")

    def test_network_failure_is_failed_and_malformed_response_inconclusive(self):
        failed = self.service(FakeQHP(error=OSError("offline"))).submit(measurement(), "idem-fail")
        self.assertEqual(failed["status"], "FAILED")
        malformed = self.service(FakeQHP(response={"execution_id": "only-id"})).submit(measurement(), "idem-bad")
        self.assertEqual(malformed["status"], "INCONCLUSIVE")

    def test_invalid_unit_is_rejected_before_qhp(self):
        qhp = FakeQHP(); service = self.service(qhp)
        body = measurement(); body["measurement"]["unit"] = "fahrenheit"
        with self.assertRaises(Exception): service.submit(body, "idem-unit")
        self.assertEqual(qhp.calls, 0)

    def test_authentication_rejects_wrong_key(self):
        from fastapi import HTTPException
        service = self.service(FakeQHP())
        with self.assertRaises(HTTPException) as context:
            service._authenticate("wrong-secret")
        self.assertEqual(context.exception.status_code, 401)
        service._authenticate("imt-secret")


if __name__ == "__main__":
    unittest.main()
