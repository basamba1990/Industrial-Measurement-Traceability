"""MetroPT-3 adapter tests.

The fixture tests below are synthetic and are never reported as dataset tests.
Set METROPT3_CSV, METROPT3_ARCHIVE and METROPT3_RECEIPT_JSON to enable the
separate tests against the downloaded UCI artifact and the persisted receipt.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from scripts.metropt3_demo import (
    EXPECTED_COLUMNS,
    _parse_datetime,
    _weighted_median,
    audit_csv,
    create_demo_receipt,
    sha256_file,
)
from industrial_measurement_traceability.core.service import verify_event_chain


class SyntheticCsvFixtureTests(unittest.TestCase):
    def write_csv(self, rows: list[dict[str, str]], columns: list[str] | None = None) -> Path:
        self.tmp = tempfile.TemporaryDirectory()
        path = Path(self.tmp.name) / "fixture.csv"
        fields = columns or ["", "timestamp", *sorted(EXPECTED_COLUMNS - {"", "timestamp"})]
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        self.addCleanup(self.tmp.cleanup)
        return path

    def row(self, when: str, oil: str = "55.25", ordinal: str = "0") -> dict[str, str]:
        result = {name: "1.0" for name in EXPECTED_COLUMNS}
        result[""] = ordinal
        result["timestamp"] = when
        result["Oil_temperature"] = oil
        return result

    def test_schema_and_numeric_types_are_counted(self) -> None:
        path = self.write_csv([self.row("2020-02-01 00:00:00"), self.row("2020-02-01 00:00:10", ordinal="10")])
        audit = audit_csv(path)
        self.assertTrue(audit["schema_valid"])
        self.assertEqual(set(audit["columns"]), EXPECTED_COLUMNS)
        self.assertEqual(audit["row_count"], 2)
        self.assertEqual(audit["numeric_count_by_column"]["Oil_temperature"], 2)

    def test_deterministic_selection_preserves_raw_value_and_naive_time(self) -> None:
        path = self.write_csv([self.row("2020-02-01 00:00:00", "55.2500")])
        first = audit_csv(path)["first_valid_oil_temperature_sample"]
        second = audit_csv(path)["first_valid_oil_temperature_sample"]
        self.assertEqual(first, second)
        self.assertEqual(first["csv_line_number"], 2)
        self.assertEqual(first["oil_temperature_raw"], "55.2500")
        self.assertFalse(first["timestamp_has_timezone"])
        self.assertEqual(first["timestamp_raw"], "2020-02-01 00:00:00")

    def test_duplicate_zero_and_non_monotonic_intervals_are_distinct(self) -> None:
        rows = [
            self.row("2020-02-01 00:00:00", ordinal="0"),
            self.row("2020-02-01 00:00:00", ordinal="10"),
            self.row("2020-02-01 00:00:20", ordinal="20"),
            self.row("2020-02-01 00:00:10", ordinal="30"),
        ]
        audit = audit_csv(self.write_csv(rows))
        self.assertEqual(audit["timestamp_duplicate_count"], 1)
        self.assertEqual(audit["timestamp_zero_interval_count"], 1)
        self.assertEqual(audit["timestamp_non_monotonic_count"], 1)

    def test_missing_and_non_numeric_values_are_counted(self) -> None:
        rows = [
            self.row("2020-02-01 00:00:00", ""),
            self.row("2020-02-01 00:00:10", "not-a-number"),
        ]
        audit = audit_csv(self.write_csv(rows))
        self.assertEqual(audit["missing_values_by_column"]["Oil_temperature"], 1)
        self.assertEqual(audit["invalid_numeric_by_column"]["Oil_temperature"], 1)
        self.assertIsNone(audit["first_valid_oil_temperature_sample"])

    def test_incomplete_schema_is_rejected(self) -> None:
        columns = [name for name in EXPECTED_COLUMNS if name != "TP2"]
        path = self.write_csv([self.row("2020-02-01 00:00:00")], columns=columns)
        audit = audit_csv(path)
        self.assertFalse(audit["schema_valid"])
        self.assertIn("TP2", audit["missing_expected_columns"])

    def test_csv_rows_with_extra_fields_are_detected(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        path = Path(self.tmp.name) / "wide.csv"
        columns = ["", "timestamp", *sorted(EXPECTED_COLUMNS - {"", "timestamp"})]
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(columns)
            row = self.row("2020-02-01 00:00:00")
            writer.writerow([row[name] for name in columns] + ["unexpected"])
        self.addCleanup(self.tmp.cleanup)
        audit = audit_csv(path)
        self.assertEqual(audit["extra_field_row_count"], 1)

    def test_timestamp_parser_does_not_infer_timezone(self) -> None:
        parsed = _parse_datetime("2020-02-01 00:00:00")
        self.assertIsNotNone(parsed)
        self.assertIsNone(parsed.tzinfo)
        self.assertIsNone(_parse_datetime(None))  # type: ignore[arg-type]

    def test_weighted_median_uses_both_central_observations(self) -> None:
        self.assertEqual(_weighted_median(Counter({1: 1, 3: 1})), 2)
        self.assertEqual(_weighted_median(Counter({1: 1, 2: 1, 9: 1, 10: 1})), 5.5)

    def test_sha256_helper_matches_standard_library(self) -> None:
        path = self.write_csv([self.row("2020-02-01 00:00:00")])
        expected = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(sha256_file(path), expected)


@unittest.skipUnless(os.environ.get("METROPT3_CSV") and os.environ.get("METROPT3_ARCHIVE"),
                     "set METROPT3_CSV and METROPT3_ARCHIVE for true-dataset integration tests")
class RealMetroPT3ArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.csv_path = Path(os.environ["METROPT3_CSV"])
        cls.archive_path = Path(os.environ["METROPT3_ARCHIVE"])
        cls.audit = audit_csv(cls.csv_path)

    def test_real_dataset_schema_sample_and_hash(self) -> None:
        self.assertTrue(self.audit["schema_valid"])
        self.assertEqual(self.audit["row_count"], 1_516_948)
        self.assertEqual(set(self.audit["columns"]), EXPECTED_COLUMNS)
        sample = self.audit["first_valid_oil_temperature_sample"]
        self.assertEqual(sample["csv_line_number"], 2)
        self.assertEqual(sample["timestamp_raw"], "2020-02-01 00:00:00")
        self.assertEqual(sample["oil_temperature_raw"], "53.60000000000001")
        self.assertFalse(sample["timestamp_has_timezone"])
        self.assertEqual(self.audit["csv_sha256"], sha256_file(self.csv_path))

    def test_real_selection_is_reproducible(self) -> None:
        second = audit_csv(self.csv_path)["first_valid_oil_temperature_sample"]
        self.assertEqual(second, self.audit["first_valid_oil_temperature_sample"])

    def test_real_measurement_produces_a_verified_historical_trace_receipt(self) -> None:
        sample = self.audit["first_valid_oil_temperature_sample"]
        provenance = {
            "archive_sha256": sha256_file(self.archive_path),
            "csv_path": str(self.csv_path),
            "csv_sha256": self.audit["csv_sha256"],
        }
        demo = create_demo_receipt(sample, provenance, self.audit)
        self.assertEqual(demo["demo_attempt_status"], "VERIFIED_SOFTWARE_TRACE")
        self.assertIsNone(demo["receive_error"])
        self.assertTrue(demo["runner_invoked"])
        self.assertEqual(demo["runner_invocation_count"], 1)
        receipt = demo["trace_receipt"]
        self.assertEqual(receipt["status"], "VERIFIED_SOFTWARE_TRACE")
        self.assertEqual(receipt["runner_id"], demo["runner_id"])
        self.assertEqual(receipt["model_version"], demo["runner_version"])
        self.assertIsNotNone(receipt["run_id"])
        self.assertEqual(receipt["input_sha256"], receipt["consumed_input_sha256"])
        self.assertTrue(receipt["runner_id_consistent"])
        self.assertEqual(receipt["temporal_limits"]["freshness"]["status"], "NOT_APPLICABLE")
        self.assertEqual(receipt["temporal_limits"]["dataset_interval_audit"]["large_gap_count"], 351)
        self.assertEqual(receipt["temporal_limits"]["dataset_interval_audit"]["timestamp_duplicate_count"], 0)
        self.assertEqual(receipt["temporal_limits"]["dataset_interval_audit"]["timestamp_non_monotonic_count"], 0)
        self.assertTrue(receipt["event_chain_valid"])
        self.assertTrue(verify_event_chain(list(receipt["evidence_events"])))
        self.assertEqual(receipt["measurement_received"]["observed_at"], sample["timestamp_raw"])
        self.assertEqual(receipt["measurement_received"]["source_metadata"]["raw_value"], sample["oil_temperature_raw"])
        self.assertEqual(receipt["measurement_received"]["source_metadata"]["raw_unit_symbol"], "°C")
        metadata = receipt["measurement_received"]["source_metadata"]
        self.assertIsNone(metadata["timestamp_timezone"])
        self.assertEqual(metadata["timestamp_timezone_status"], "unknown_not_documented")
        self.assertFalse(metadata["timestamp_is_absolute_instant"])
        self.assertEqual(metadata["timestamp_interpretation_status"],
                         "uninterpreted_civil_time_not_an_absolute_instant")
        self.assertEqual(metadata["source_sequence"], 1)
        self.assertIsNone(metadata["relative_interval_seconds"])
        self.assertEqual(receipt["transmitted_input"]["temporal_context"]["raw_timestamp"],
                         "2020-02-01 00:00:00")
        event_types = [event["event_type"] for event in receipt["evidence_events"]]
        for kind in ("measurement_received", "measurement_validated", "model_input_transmitted",
                     "model_input_consumed", "model_output_recorded"):
            self.assertIn(kind, event_types)

    def test_persisted_real_receipt_reloads_and_verifies(self) -> None:
        receipt_path = os.environ.get("METROPT3_RECEIPT_JSON")
        if not receipt_path:
            self.skipTest("set METROPT3_RECEIPT_JSON to verify the persisted run receipt")
        payload = json.loads(Path(receipt_path).read_text(encoding="utf-8"))
        receipt = payload["trace_receipt"]
        self.assertEqual(payload["demo_attempt_status"], "VERIFIED_SOFTWARE_TRACE")
        self.assertTrue(payload["receipt_event_chain_reverified"])
        self.assertTrue(verify_event_chain(receipt["evidence_events"]))


if __name__ == "__main__":
    unittest.main()
