from __future__ import annotations

import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone

from industrial_measurement_traceability.core.errors import (
    DelayedMeasurement, DuplicateMeasurement, InvalidMeasurement,
    EventChainInvalid, MissingMeasurement, ModelEvidenceMismatch, ModelExecutionFailed,
    StaleMeasurement,
)
from industrial_measurement_traceability.core.service import (
    InMemoryAppendOnlyEventStore, MeasurementTraceService, verify_event_chain,
)
from industrial_measurement_traceability.integrity.canonical import canonical_bytes, sha256_bytes, sha256_hex
from industrial_measurement_traceability.models.contracts import ModelResult


class FixedClock:
    def __init__(self):
        self.value = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
    def __call__(self):
        return self.value


class SyntheticRunner:
    model_version = "synthetic-model-v1"
    def __init__(self, failure=None, mismatch=False, bad_output_digest=False):
        self.failure = failure
        self.mismatch = mismatch
        self.bad_output_digest = bad_output_digest
        self.last_input = None
    def run(self, run_id, canonical_input, parameters):
        self.last_input = bytes(canonical_input)
        if self.failure:
            raise self.failure
        decoded = json.loads(canonical_input)
        digest = sha256_bytes(canonical_input)
        if self.mismatch:
            digest = "0" * 64
        result = ModelResult(
            run_id=run_id if not self.mismatch else "other-run",
            model_version=self.model_version,
            output={"predicted_pressure_pa": decoded["value"] * 1.01},
            consumed_input_sha256=digest,
            parameters=parameters,
        )
        if self.bad_output_digest:
            return ModelResult(result.run_id, result.model_version, result.output,
                               result.consumed_input_sha256, result.parameters)
        return result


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

    def test_08b_tampered_chain_blocks_execution_before_runner(self):
        accepted = self.accepted()
        self.store._events[accepted["trace_id"]][0]["payload"]["measurement"]["value"] = 999
        with self.assertRaises(EventChainInvalid):
            self.service.execute(accepted["trace_id"], self.owner, "synthetic-model-v1")
        self.assertEqual(self.runner.last_input, None)

    def test_08c_returned_nested_event_mutation_does_not_change_store(self):
        accepted = self.accepted()
        returned = self.store.events(accepted["trace_id"], self.owner)
        returned[0]["payload"]["measurement"]["value"] = 777
        stored = self.store.events(accepted["trace_id"], self.owner)
        self.assertEqual(stored[0]["payload"]["measurement"]["value"], 2.0)

    def test_08d_missing_field_and_reordering_are_invalid(self):
        accepted = self.accepted()
        events = self.store.events(accepted["trace_id"], self.owner)
        del events[0]["event_hash"]
        self.assertFalse(verify_event_chain(events))
        reordered = self.store.events(accepted["trace_id"], self.owner)
        reordered[0], reordered[1] = reordered[1], reordered[0]
        self.assertFalse(verify_event_chain(reordered))
        extended = self.store.events(accepted["trace_id"], self.owner)
        extended[0]["unhashed_extension"] = "injected"
        self.assertFalse(verify_event_chain(extended))

    def test_08e_malformed_and_ambiguous_json_are_rejected(self):
        for malformed in ([], [{}], [{"sequence": "0"}], [{"payload": {1: "x"}}]):
            self.assertFalse(verify_event_chain(malformed))
        with self.assertRaises(TypeError):
            canonical_bytes({1: "integer-key"})

    def test_09_successful_model_execution_and_receipt(self):
        accepted = self.accepted()
        receipt = self.service.execute(accepted["trace_id"], self.owner, "synthetic-model-v1", {"case": "synthetic"})
        self.assertEqual(receipt.status, "VERIFIED_SOFTWARE_TRACE")
        self.assertEqual(receipt.verification_classification, "PARTIALLY_IMPLEMENTED")
        self.assertTrue(receipt.event_chain_valid)
        self.assertEqual(receipt.input_sha256, receipt.consumed_input_sha256)
        self.assertTrue(receipt.evidence_events)
        self.assertIsNotNone(receipt.measurement_received)
        self.assertIsNotNone(receipt.measurement_validated)
        self.assertIsNotNone(receipt.transmitted_input)
        self.assertIsNotNone(receipt.consumed_input)
        self.assertIsNotNone(receipt.recorded_output)
        self.assertTrue(receipt.run_id_consistent)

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

    def test_11b_model_version_change_is_blocked(self):
        accepted = self.accepted()
        self.runner.model_version = "synthetic-model-v2"
        with self.assertRaises(ModelEvidenceMismatch):
            self.service.execute(accepted["trace_id"], self.owner, "synthetic-model-v1")

    def test_11c_output_evidence_mismatch_is_inconclusive(self):
        accepted = self.accepted()
        self.runner.mismatch = True
        with self.assertRaises(ModelEvidenceMismatch):
            self.service.execute(accepted["trace_id"], self.owner, "synthetic-model-v1")
        receipt = self.service.receipt(accepted["trace_id"], self.owner)
        self.assertEqual(receipt.status, "INCONCLUSIVE")
        self.assertIn("model_evidence_mismatch", receipt.inconclusive_reasons)

    def test_11d_output_digest_tampering_is_inconclusive(self):
        accepted = self.accepted()
        self.service.execute(accepted["trace_id"], self.owner, "synthetic-model-v1")
        events = self.store._events[accepted["trace_id"]]
        output_event = next(event for event in events if event["event_type"] == "model_output_recorded")
        output_event["payload"]["output"]["predicted_pressure_pa"] = 999999
        previous = None
        for index, event in enumerate(events):
            event["sequence"] = index
            event["previous_event_hash"] = previous
            body = {key: event[key] for key in (
                "event_id", "trace_id", "owner_id", "sequence", "event_type",
                "payload", "occurred_at", "previous_event_hash")}
            event["event_hash"] = sha256_hex(body)
            previous = event["event_hash"]
        receipt = self.service.receipt(accepted["trace_id"], self.owner)
        self.assertEqual(receipt.status, "INCONCLUSIVE")
        self.assertIn("output_digest_inconsistent", receipt.inconclusive_reasons)

    def test_11e_malformed_output_is_reported_as_inconclusive(self):
        accepted = self.accepted()
        self.service.execute(accepted["trace_id"], self.owner, "synthetic-model-v1")
        events = self.store._events[accepted["trace_id"]]
        output_event = next(event for event in events if event["event_type"] == "model_output_recorded")
        output_event["payload"]["output"] = {1: "non-canonical"}
        receipt = self.service.receipt(accepted["trace_id"], self.owner)
        self.assertEqual(receipt.status, "INCONCLUSIVE")
        self.assertFalse(receipt.event_chain_valid)
        self.assertIn("output_digest_inconsistent", receipt.inconclusive_reasons)

    def test_11f_unhashable_run_ids_are_reported_as_inconclusive(self):
        accepted = self.accepted()
        self.service.execute(accepted["trace_id"], self.owner, "synthetic-model-v1")
        events = self.store._events[accepted["trace_id"]]
        for event in events:
            if event["event_type"] in {
                "model_input_transmitted", "model_input_consumed", "model_output_recorded",
            }:
                event["payload"]["run_id"] = {"malformed": "run-id"}
        previous = None
        for index, event in enumerate(events):
            event["sequence"] = index
            event["previous_event_hash"] = previous
            body = {key: event[key] for key in (
                "event_id", "trace_id", "owner_id", "sequence", "event_type",
                "payload", "occurred_at", "previous_event_hash")}
            event["event_hash"] = sha256_hex(body)
            previous = event["event_hash"]
        self.assertTrue(verify_event_chain(events))
        receipt = self.service.receipt(accepted["trace_id"], self.owner)
        self.assertEqual(receipt.status, "INCONCLUSIVE")
        self.assertTrue(receipt.event_chain_valid)
        self.assertFalse(receipt.run_id_consistent)
        self.assertIn("run_id_inconsistent", receipt.inconclusive_reasons)

    def test_11g_verified_run_is_not_marked_inconclusive_by_later_block(self):
        accepted = self.accepted()
        self.service.execute(accepted["trace_id"], self.owner, "synthetic-model-v1")
        with self.assertRaises(ModelEvidenceMismatch):
            self.service.execute(accepted["trace_id"], self.owner, "synthetic-model-v2")
        receipt = self.service.receipt(accepted["trace_id"], self.owner)
        self.assertEqual(receipt.status, "VERIFIED_SOFTWARE_TRACE")
        self.assertNotIn("execution_blocked", receipt.inconclusive_reasons)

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

    def test_cross_owner_duplicate_does_not_disclose_existing_trace_id(self):
        self.accepted()
        with self.assertRaises(DuplicateMeasurement):
            self.service.receive(self.measurement(), "other-owner")
        other_trace = next(trace for trace, owner in self.store._owners.items() if owner == "other-owner")
        rejected = self.store.events(other_trace, "other-owner")[-1]["payload"]
        self.assertNotIn("duplicate_of_trace_id", rejected)

    def test_timestamp_with_explicit_utc_is_accepted_and_raw_value_preserved(self):
        raw = "2026-12-11T12:00:00Z"
        accepted = self.service.receive(self.measurement(observed_at=raw), self.owner)
        receipt = self.service.receipt(accepted["trace_id"], self.owner)
        self.assertEqual(receipt.measurement_received["observed_at"], raw)
        self.assertEqual(receipt.measurement_validated["observed_at"], "2026-12-11T12:00:00+00:00")

    def test_timestamp_with_explicit_offset_is_normalized_to_utc_and_raw_value_preserved(self):
        raw = "2026-12-11T14:00:00+02:00"
        accepted = self.service.receive(self.measurement(observed_at=raw), self.owner)
        receipt = self.service.receipt(accepted["trace_id"], self.owner)
        self.assertEqual(receipt.measurement_received["observed_at"], raw)
        self.assertEqual(receipt.measurement_validated["observed_at"], "2026-12-11T12:00:00+00:00")

    def test_timestamp_without_timezone_is_rejected_and_runner_is_not_called(self):
        raw = "2020-02-01 00:00:00"
        with self.assertRaisesRegex(InvalidMeasurement, "must include a timezone"):
            self.service.receive(self.measurement(observed_at=raw), self.owner)
        trace_id = next(iter(self.store._events))
        receipt = self.service.receipt(trace_id, self.owner)
        self.assertEqual(receipt.status, "REJECTED")
        self.assertEqual(receipt.measurement_received["observed_at"], raw)
        self.assertIsNone(receipt.measurement_validated)
        self.assertTrue(receipt.event_chain_valid)
        self.assertIsNone(self.runner.last_input)

    def test_invalid_timestamp_is_rejected_and_runner_is_not_called(self):
        with self.assertRaisesRegex(InvalidMeasurement, "not valid ISO-8601"):
            self.service.receive(self.measurement(observed_at="not-a-timestamp"), self.owner)
        trace_id = next(iter(self.store._events))
        receipt = self.service.receipt(trace_id, self.owner)
        self.assertEqual(receipt.status, "REJECTED")
        self.assertEqual(receipt.measurement_received["observed_at"], "not-a-timestamp")
        self.assertTrue(receipt.event_chain_valid)
        self.assertIsNone(self.runner.last_input)


if __name__ == "__main__":
    unittest.main(verbosity=2)
