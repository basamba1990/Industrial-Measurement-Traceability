from __future__ import annotations

import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone

from industrial_measurement_traceability.core.errors import (
    DelayedMeasurement, DuplicateMeasurement, InvalidMeasurement,
    MissingMeasurement, ModelEvidenceMismatch, ModelExecutionFailed,
    StaleMeasurement,
)
from industrial_measurement_traceability.core.service import (
    InMemoryAppendOnlyEventStore, MeasurementTraceService, verify_event_chain,
)
from industrial_measurement_traceability.integrity.canonical import canonical_bytes, sha256_bytes
from industrial_measurement_traceability.models.contracts import ModelResult


class FixedClock:
    def __init__(self):
        self.value = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
    def __call__(self):
        return self.value


class SyntheticRunner:
    model_version = "synthetic-model-v1"
    def __init__(self, failure=None, mismatch=False):
        self.failure = failure
        self.mismatch = mismatch
        self.last_input = None
    def run(self, run_id, canonical_input, parameters):
        self.last_input = bytes(canonical_input)
        if self.failure:
            raise self.failure
        decoded = json.loads(canonical_input)
        digest = sha256_bytes(canonical_input)
        if self.mismatch:
            digest = "0" * 64
        return ModelResult(
            run_id=run_id if not self.mismatch else "other-run",
            model_version=self.model_version,
            output={"predicted_pressure_pa": decoded["value"] * 1.01},
            consumed_input_sha256=digest,
            parameters=parameters,
        )


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.clock = FixedClock()
        self.store = InMemoryAppendOnlyEventStore()
        self.runner = SyntheticRunner()
        self.service = MeasurementTraceService(self.store, self.runner, self.clock)
        self.owner = "synthetic-owner"

    def measurement(self, **changes):
        value = {
            "source_id": "synthetic-sensor-01",
            "measurement_id": "synthetic-reading-001",
            "quantity": "pressure", "value": 2.0, "unit": "bar",
            "observed_at": self.clock().isoformat(),
            "source_metadata": {"synthetic_fixture": "pressure-v1"},
            "synthetic": True,
        }
        value.update(changes)
        return value

    def accepted(self):
        return self.service.receive(self.measurement(), self.owner)

    def test_01_valid_measurement_preserves_raw_and_normalized(self):
        result = self.accepted()
        self.assertEqual(result["status"], "ACCEPTED")
        self.assertEqual(result["original_value"], 2.0)
        self.assertEqual(result["transformation"]["normalized_value"], 200000.0)

    def test_02_duplicate_measurement(self):
        self.accepted()
        with self.assertRaises(DuplicateMeasurement):
            self.service.receive(self.measurement(), self.owner)

    def test_03_non_numeric_or_invalid_value(self):
        with self.assertRaises(InvalidMeasurement):
            self.service.receive(self.measurement(value="bad"), self.owner)
        with self.assertRaises(InvalidMeasurement):
            self.service.receive(self.measurement(value=float("nan")), self.owner)

    def test_04_unsupported_unit(self):
        with self.assertRaises(InvalidMeasurement):
            self.service.receive(self.measurement(unit="psi"), self.owner)

    def test_05_missing_measurement(self):
        item = self.measurement()
        del item["measurement_id"]
        with self.assertRaises(InvalidMeasurement):
            self.service.receive(item, self.owner)
        with self.assertRaises(MissingMeasurement):
            self.service.receipt("unknown", self.owner)

    def test_06_stale_and_delayed_measurements(self):
        with self.assertRaises(StaleMeasurement):
            self.service.receive(self.measurement(observed_at=(self.clock() - timedelta(seconds=301)).isoformat()), self.owner)
        with self.assertRaises(DelayedMeasurement):
            self.service.receive(self.measurement(measurement_id="late", observed_at=(self.clock() - timedelta(seconds=61)).isoformat()), self.owner)

    def test_07_modified_event_is_detected(self):
        record = self.accepted()
        trace_id = record["trace_id"]
        self.store._events[trace_id][0]["payload"]["measurement"]["value"] = 999
        self.assertFalse(verify_event_chain(self.store._events[trace_id]))
        self.assertFalse(self.service.receipt(trace_id, self.owner).event_chain_valid)

    def test_08_broken_event_chain_is_detected(self):
        record = self.accepted()
        events = self.store._events[record["trace_id"]]
        events[-1]["previous_event_hash"] = "broken"
        self.assertFalse(verify_event_chain(events))

    def test_09_successful_model_execution_and_receipt(self):
        accepted = self.accepted()
        receipt = self.service.execute(accepted["trace_id"], self.owner, "synthetic-model-v1", {"case": "synthetic"})
        self.assertEqual(receipt.status, "VERIFIED_SOFTWARE_TRACE")
        self.assertEqual(receipt.verification_classification, "PARTIALLY_IMPLEMENTED")
        self.assertTrue(receipt.event_chain_valid)
        self.assertEqual(receipt.input_sha256, receipt.consumed_input_sha256)
        self.assertTrue(receipt.evidence_events)

    def test_10_model_execution_failure(self):
        accepted = self.accepted()
        self.runner.failure = RuntimeError("synthetic failure")
        with self.assertRaises(ModelExecutionFailed):
            self.service.execute(accepted["trace_id"], self.owner, "synthetic-model-v1")
        receipt = self.service.receipt(accepted["trace_id"], self.owner)
        self.assertEqual(receipt.status, "INCONCLUSIVE")

    def test_11_declared_and_consumed_inputs_mismatch(self):
        accepted = self.accepted()
        self.runner.mismatch = True
        with self.assertRaises(ModelEvidenceMismatch):
            self.service.execute(accepted["trace_id"], self.owner, "synthetic-model-v1")

    def test_12_receipt_replays_and_verifies(self):
        accepted = self.accepted()
        first = self.service.execute(accepted["trace_id"], self.owner, "synthetic-model-v1")
        replay = self.service.receipt(accepted["trace_id"], self.owner)
        self.assertEqual(first.trace_id, replay.trace_id)
        self.assertEqual(first.output_sha256, replay.output_sha256)
        self.assertEqual(first.status, replay.status)

    def test_canonicalization_is_deterministic_and_sha256_is_stable(self):
        left = canonical_bytes({"b": 2, "a": "é"})
        right = canonical_bytes({"a": "é", "b": 2})
        self.assertEqual(left, right)
        self.assertEqual(sha256_bytes(left), hashlib.sha256(right).hexdigest())

    def test_cross_owner_cannot_read_receipt(self):
        accepted = self.accepted()
        with self.assertRaises(MissingMeasurement):
            self.service.receipt(accepted["trace_id"], "other-owner")


if __name__ == "__main__":
    unittest.main(verbosity=2)
