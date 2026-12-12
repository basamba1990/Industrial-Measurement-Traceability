from __future__ import annotations

import json
import unittest
from datetime import datetime, timedelta, timezone

from industrial_measurement_traceability.core.errors import (
    DelayedMeasurement,
    InvalidMeasurement,
    StaleMeasurement,
)
from industrial_measurement_traceability.core.service import (
    InMemoryAppendOnlyEventStore,
    MeasurementTraceService,
    verify_event_chain,
)
from industrial_measurement_traceability.integrity.canonical import canonical_bytes, sha256_bytes
from industrial_measurement_traceability.models.contracts import ModelResult


class FixedClock:
    def __call__(self) -> datetime:
        return datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


class RecordingDeterministicRunner:
    runner_id = "tests.recording_deterministic_runner"
    model_version = "historical-replay-test-runner-v1"

    def __init__(self) -> None:
        self.invocation_count = 0
        self.last_input: bytes | None = None

    def run(self, run_id: str, canonical_input: bytes, parameters: dict) -> ModelResult:
        self.invocation_count += 1
        self.last_input = bytes(canonical_input)
        decoded = json.loads(canonical_input)
        return ModelResult(
            run_id=run_id,
            model_version=self.model_version,
            output={"operation": "identity_trace_harness", "value": decoded["value"]},
            consumed_input_sha256=sha256_bytes(canonical_input),
            parameters=parameters,
        )


class HistoricalReplayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FixedClock()
        self.store = InMemoryAppendOnlyEventStore()
        self.runner = RecordingDeterministicRunner()
        self.service = MeasurementTraceService(self.store, self.runner, self.clock)
        self.owner = "historical-test-owner"

    def measurement(self, **changes) -> dict:
        raw = "2020-02-01 00:00:00"
        metadata = {
            "execution_mode": "historical_replay",
            "raw_timestamp": raw,
            "timestamp_timezone": None,
            "timestamp_timezone_status": "unknown_not_documented",
            "timestamp_interpretation_status": "uninterpreted_civil_time_not_an_absolute_instant",
            "timestamp_is_absolute_instant": False,
            "source_sequence": 1,
            "relative_interval_seconds": None,
            "relative_interval_status": "no_predecessor",
            "large_gap_threshold_seconds": 20.0,
            "temporal_limits": {
                "mode": "historical_replay",
                "freshness": {"status": "NOT_APPLICABLE", "reason": "source_timezone_unknown"},
                "delivery_delay": {"status": "NOT_APPLICABLE", "reason": "source_timezone_unknown"},
                "future_timestamp": {"status": "NOT_APPLICABLE", "reason": "source_timezone_unknown"},
                "source_order": {"status": "VALIDATED", "basis": "one_based_csv_record_sequence"},
                "relative_interval_status": "no_predecessor",
                "large_gap_threshold_seconds": 20.0,
            },
        }
        value = {
            "source_id": "test-historical-source",
            "measurement_id": "test-historical-row-1",
            "quantity": "temperature",
            "value": 53.60000000000001,
            "unit": "degC",
            "observed_at": raw,
            "source_metadata": metadata,
            "synthetic": False,
        }
        value.update(changes)
        return value

    def set_interval(self, measurement: dict, sequence: int, seconds: float | None,
                     status: str) -> dict:
        metadata = measurement["source_metadata"]
        metadata["source_sequence"] = sequence
        metadata["relative_interval_seconds"] = seconds
        metadata["relative_interval_status"] = status
        metadata["temporal_limits"]["relative_interval_status"] = status
        measurement["measurement_id"] = f"test-historical-row-{sequence}"
        return measurement

    def test_normal_mode_rejects_naive_timestamp(self) -> None:
        with self.assertRaisesRegex(InvalidMeasurement, "timezone"):
            self.service.receive(self.measurement(), self.owner)
        self.assertEqual(self.runner.invocation_count, 0)

    def test_normal_mode_keeps_freshness_delay_and_future_checks(self) -> None:
        with self.assertRaises(StaleMeasurement):
            self.service.receive(self.measurement(observed_at=(self.clock() - timedelta(seconds=301)).isoformat()), self.owner)
        with self.assertRaises(DelayedMeasurement):
            self.service.receive(self.measurement(observed_at=(self.clock() - timedelta(seconds=61)).isoformat()), self.owner)
        with self.assertRaises(InvalidMeasurement):
            self.service.receive(self.measurement(measurement_id="future", observed_at=(self.clock() + timedelta(seconds=1)).isoformat()), self.owner)
        self.assertEqual(self.runner.invocation_count, 0)

    def test_historical_mode_accepts_naive_source_timestamp_without_clock_comparison(self) -> None:
        accepted = self.service.receive_historical(self.measurement(), self.owner)
        self.assertEqual(accepted["status"], "ACCEPTED")
        self.assertEqual(accepted["observed_at"], "2020-02-01 00:00:00")
        self.assertEqual(accepted["quality"]["freshness"], "NOT_APPLICABLE")
        self.assertEqual(accepted["quality"]["delivery_delay"], "NOT_APPLICABLE")
        self.assertEqual(accepted["quality"]["future_timestamp"], "NOT_APPLICABLE")

    def test_exact_raw_timestamp_is_preserved_in_accepted_measurement(self) -> None:
        raw = "2020-02-01 00:00:00"
        accepted = self.service.receive_historical(self.measurement(observed_at=raw), self.owner)
        self.assertEqual(accepted["raw_timestamp"], raw)
        self.assertEqual(accepted["source_metadata"]["raw_timestamp"], raw)

    def test_historical_mode_never_assigns_timezone_or_claims_absolute_instant(self) -> None:
        accepted = self.service.receive_historical(self.measurement(), self.owner)
        self.assertIsNone(accepted["timestamp_timezone"])
        self.assertEqual(accepted["timestamp_timezone_status"], "unknown_not_documented")
        self.assertFalse(accepted["timestamp_is_absolute_instant"])
        self.assertEqual(accepted["timestamp_interpretation_status"],
                         "uninterpreted_civil_time_not_an_absolute_instant")

    def test_received_at_is_separate_aware_utc_instant(self) -> None:
        accepted = self.service.receive_historical(self.measurement(), self.owner)
        received_at = datetime.fromisoformat(accepted["received_at"])
        self.assertIsNotNone(received_at.tzinfo)
        self.assertEqual(received_at.utcoffset(), timedelta(0))
        self.assertNotEqual(accepted["received_at"], accepted["observed_at"])

    def test_relative_interval_is_preserved(self) -> None:
        item = self.set_interval(self.measurement(), 2, 10.0, "valid")
        accepted = self.service.receive_historical(item, self.owner)
        self.assertEqual(accepted["source_sequence"], 2)
        self.assertEqual(accepted["relative_interval_seconds"], 10.0)
        self.assertEqual(accepted["relative_interval_status"], "valid")

    def test_first_record_has_explicit_no_predecessor_interval(self) -> None:
        accepted = self.service.receive_historical(self.measurement(), self.owner)
        self.assertEqual(accepted["source_sequence"], 1)
        self.assertIsNone(accepted["relative_interval_seconds"])
        self.assertEqual(accepted["relative_interval_status"], "no_predecessor")

    def test_duplicate_timestamp_is_rejected(self) -> None:
        item = self.set_interval(self.measurement(), 2, 0.0, "duplicate")
        with self.assertRaisesRegex(InvalidMeasurement, "duplicate"):
            self.service.receive_historical(item, self.owner)

    def test_non_monotonic_timestamp_is_rejected(self) -> None:
        item = self.set_interval(self.measurement(), 2, -10.0, "non_monotonic")
        with self.assertRaisesRegex(InvalidMeasurement, "non_monotonic"):
            self.service.receive_historical(item, self.owner)

    def test_large_gap_is_retained_and_marked_not_removed(self) -> None:
        item = self.set_interval(self.measurement(), 2, 30.0, "large_gap")
        accepted = self.service.receive_historical(item, self.owner)
        self.assertEqual(accepted["relative_interval_seconds"], 30.0)
        self.assertEqual(accepted["relative_interval_status"], "large_gap")

    def test_invalid_timestamp_is_rejected(self) -> None:
        with self.assertRaisesRegex(InvalidMeasurement, "valid ISO civil"):
            self.service.receive_historical(self.measurement(observed_at="2020-99-99 00:00:00"), self.owner)
        with self.assertRaisesRegex(InvalidMeasurement, "both a date and a time"):
            self.service.receive_historical(self.measurement(observed_at="2020-02-01"), self.owner)

    def test_aware_timestamp_is_rejected_in_unknown_timezone_path(self) -> None:
        with self.assertRaisesRegex(InvalidMeasurement, "timezone-naive"):
            self.service.receive_historical(self.measurement(observed_at="2020-02-01T00:00:00Z"), self.owner)

    def test_unknown_timezone_metadata_is_mandatory(self) -> None:
        item = self.measurement()
        item["source_metadata"]["timestamp_timezone"] = "UTC"
        with self.assertRaisesRegex(InvalidMeasurement, "timestamp_timezone"):
            self.service.receive_historical(item, self.owner)

    def test_raw_timestamp_must_match_observed_at_exactly(self) -> None:
        item = self.measurement()
        item["source_metadata"]["raw_timestamp"] = "2020-02-01T00:00:00"
        with self.assertRaisesRegex(InvalidMeasurement, "exactly match"):
            self.service.receive_historical(item, self.owner)

    def test_temporal_checks_must_be_explicitly_not_applicable(self) -> None:
        item = self.measurement()
        item["source_metadata"]["temporal_limits"]["freshness"]["status"] = "PASS"
        with self.assertRaisesRegex(InvalidMeasurement, "freshness"):
            self.service.receive_historical(item, self.owner)

    def test_runner_is_invoked_only_after_successful_historical_validation(self) -> None:
        with self.assertRaises(InvalidMeasurement):
            self.service.receive_historical(self.measurement(observed_at="bad"), self.owner)
        self.assertEqual(self.runner.invocation_count, 0)
        accepted = self.service.receive_historical(self.measurement(), self.owner)
        receipt = self.service.execute(accepted["trace_id"], self.owner, self.runner.model_version)
        self.assertEqual(receipt.status, "VERIFIED_SOFTWARE_TRACE")
        self.assertEqual(self.runner.invocation_count, 1)

    def test_runner_receives_non_absolute_temporal_context(self) -> None:
        accepted = self.service.receive_historical(self.measurement(), self.owner)
        receipt = self.service.execute(accepted["trace_id"], self.owner, self.runner.model_version)
        context = receipt.transmitted_input["temporal_context"]
        self.assertEqual(context["raw_timestamp"], "2020-02-01 00:00:00")
        self.assertIsNone(context["timestamp_timezone"])
        self.assertFalse(context["timestamp_is_absolute_instant"])
        self.assertEqual(context["source_sequence"], 1)

    def test_transmitted_and_consumed_input_hashes_match_exact_canonical_input(self) -> None:
        accepted = self.service.receive_historical(self.measurement(), self.owner)
        receipt = self.service.execute(accepted["trace_id"], self.owner, self.runner.model_version)
        self.assertEqual(self.runner.last_input, canonical_bytes(receipt.transmitted_input))
        expected = sha256_bytes(self.runner.last_input)
        self.assertEqual(receipt.input_sha256, expected)
        self.assertEqual(receipt.consumed_input_sha256, expected)
        self.assertEqual(receipt.consumed_input["transmitted_input_sha256"], expected)

    def test_full_receipt_records_runner_run_hashes_limits_and_verified_chain(self) -> None:
        accepted = self.service.receive_historical(self.measurement(), self.owner)
        receipt = self.service.execute(accepted["trace_id"], self.owner, self.runner.model_version)
        replayed = self.service.receipt(accepted["trace_id"], self.owner)
        self.assertEqual(replayed.status, "VERIFIED_SOFTWARE_TRACE")
        self.assertEqual(replayed.runner_id, self.runner.runner_id)
        self.assertEqual(replayed.model_version, self.runner.model_version)
        self.assertTrue(replayed.runner_id_consistent)
        self.assertTrue(replayed.run_id_consistent)
        self.assertTrue(replayed.event_chain_valid)
        self.assertTrue(verify_event_chain(list(replayed.evidence_events)))
        self.assertEqual(replayed.run_id, receipt.run_id)
        self.assertEqual(replayed.temporal_limits["freshness"]["status"], "NOT_APPLICABLE")
        event_types = [event["event_type"] for event in replayed.evidence_events]
        for expected in ("measurement_received", "measurement_validated", "model_input_transmitted",
                         "model_input_consumed", "model_output_recorded"):
            self.assertIn(expected, event_types)


if __name__ == "__main__":
    unittest.main(verbosity=2)
