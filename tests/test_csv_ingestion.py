from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from industrial_measurement_traceability.csv_ingestion import *
from industrial_measurement_traceability.csv_ingestion.service import CsvIngestionService, CsvImportError
from industrial_measurement_traceability.core.service import verify_event_chain


def basic_spec(**kw):
    cols = (
        ColumnSpec("sensor", "source_id"),
        ColumnSpec("reading", "pressure", value_type="number", unit="bar"),
        ColumnSpec("observed_at", "observed_at"),
    )
    return CsvImportSpec(CONTRACT_VERSION, cols, TimestampSpec("observed_at"), **kw)


def comparison_spec(**kw):
    kw.setdefault("reference_column", "pressure")
    kw.setdefault("tolerance", 0.1)
    kw.setdefault("reference_unit", "bar")
    kw.setdefault("tolerance_unit", "bar")
    return basic_spec(**kw)


class CsvP0Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.csv = self.root / "synthetic.csv"
        self.csv.write_text(
            "sensor,reading,unit,observed_at\ns-1,2.5,bar,2026-12-22T12:00:00Z\n", encoding="utf-8"
        )
        self.spec = CsvImportSpec(
            CONTRACT_VERSION,
            (
                ColumnSpec("sensor", "source_id"),
                ColumnSpec("reading", "pressure", value_type="number", unit="bar"),
                ColumnSpec("unit", "unit"),
                ColumnSpec("observed_at", "observed_at"),
            ),
            TimestampSpec("observed_at"),
        )

    def tearDown(self):
        self.tmp.cleanup()

    # -- nominal ------------------------------------------------------
    def test_nominal_mapping_normalization_receipt(self):
        r = CsvIngestionService().import_file(self.csv, self.spec)
        self.assertEqual(r.status, "PASS")
        self.assertEqual(r.row_count, 1)
        self.assertEqual(r.accepted_count, 1)
        self.assertEqual(r.rejected_count, 0)
        self.assertEqual(r.records[0]["raw"]["reading"], "2.5")
        self.assertEqual(r.records[0]["normalized"]["pressure__normalized"], 250000.0)
        self.assertTrue(r.receipt.verify())

    def test_empty_file(self):
        p = self.root / "empty.csv"
        p.write_text("", encoding="utf-8")
        r = CsvIngestionService().import_file(p, basic_spec())
        self.assertEqual(r.status, "FAIL")
        self.assertIn("CSV_EMPTY", {a.code for a in r.anomalies})
        self.assertEqual(r.row_count, 0)

    # -- Lot 1 : compteurs et traitement par ligne ---------------------
    def test_invalid_row_does_not_reject_valid_rows(self):
        p = self.root / "mixed.csv"
        p.write_text(
            "sensor,reading,observed_at\n"
            "s-1,2.5,2026-12-22T12:00:00Z\n"
            "s-2,abc,2026-12-22T12:00:00Z\n"
            "s-3,3.0,2026-12-22T12:00:00Z\n",
            encoding="utf-8",
        )
        r = CsvIngestionService().import_file(p, basic_spec())
        self.assertEqual(r.row_count, 3)
        self.assertEqual(r.accepted_count, 2)
        self.assertEqual(r.rejected_count, 1)
        self.assertEqual(r.status, "FAIL")  # one FAIL anomaly -> global FAIL
        self.assertEqual([rec["row"] for rec in r.records], [2, 4])

    def test_short_and_long_rows_rejected_individually(self):
        p = self.root / "lengths.csv"
        p.write_text(
            "sensor,reading,observed_at\n"
            "s-1,2.5\n"
            "s-2,3.0,2026-12-22T12:00:00Z,extra\n"
            "s-3,4.0,2026-12-22T12:00:00Z\n",
            encoding="utf-8",
        )
        r = CsvIngestionService().import_file(p, basic_spec())
        codes = {a.code for a in r.anomalies}
        self.assertIn("ROW_TOO_SHORT", codes)
        self.assertIn("ROW_TOO_LONG", codes)
        self.assertEqual((r.row_count, r.accepted_count, r.rejected_count), (3, 1, 2))

    def test_structural_errors_reject_whole_file(self):
        p = self.root / "bad.csv"
        p.write_text("a,a,\n1,2\n1,2,3,4\n", encoding="utf-8")
        s = CsvImportSpec(CONTRACT_VERSION, (ColumnSpec("a", "x"),), TimestampSpec("a"))
        r = CsvIngestionService().import_file(p, s)
        codes = {a.code for a in r.anomalies}
        self.assertIn("HEADER_DUPLICATE", codes)
        self.assertIn("HEADER_EMPTY", codes)
        self.assertEqual(r.accepted_count, 0)
        self.assertEqual(r.status, "FAIL")

    def test_blank_lines_are_ignored_not_counted(self):
        p = self.root / "blank.csv"
        p.write_text(
            "sensor,reading,observed_at\n"
            "s-1,2.5,2026-12-22T12:00:00Z\n"
            "\n"
            "s-2,3.0,2026-12-22T12:00:00Z\n",
            encoding="utf-8",
        )
        r = CsvIngestionService().import_file(p, basic_spec())
        self.assertEqual(r.status, "PASS")
        self.assertEqual((r.row_count, r.accepted_count, r.rejected_count), (2, 2, 0))

    def test_missing_columns_reject_file(self):
        p = self.root / "miss.csv"
        p.write_text("sensor,observed_at\ns-1,2026-12-22T12:00:00Z\n", encoding="utf-8")
        r = CsvIngestionService().import_file(p, basic_spec())
        self.assertIn("SPEC_COLUMN_MISSING", {a.code for a in r.anomalies})
        self.assertEqual(r.status, "FAIL")
        self.assertEqual(r.accepted_count, 0)

    # -- types et temps -------------------------------------------------
    def test_types_and_strict_time(self):
        p = self.root / "types.csv"
        p.write_text("v,t\nnope,2026-12-22T12:00:00\n", encoding="utf-8")
        s = CsvImportSpec(
            CONTRACT_VERSION,
            (
                ColumnSpec("v", "pressure", value_type="number", unit="bar"),
                ColumnSpec("t", "observed_at"),
            ),
            TimestampSpec("t"),
        )
        codes = {a.code for a in CsvIngestionService().import_file(p, s).anomalies}
        self.assertIn("TYPE_INVALID", codes)
        self.assertIn("TIMESTAMP_INVALID", codes)

    def test_historical_naive_is_preserved(self):
        p = self.root / "hist.csv"
        p.write_text("t\n2020-01-02T03:04:05\n", encoding="utf-8")
        s = CsvImportSpec(
            CONTRACT_VERSION, (ColumnSpec("t", "observed_at"),), TimestampSpec("t", historical_naive=True)
        )
        r = CsvIngestionService().import_file(p, s)
        self.assertEqual(r.status, "PASS")
        self.assertEqual(r.records[0]["normalized"]["observed_at"], "2020-01-02T03:04:05")

    def test_historical_date_only_is_rejected(self):
        p = self.root / "date.csv"
        p.write_text("t\n2020-01-02\n", encoding="utf-8")
        s = CsvImportSpec(
            CONTRACT_VERSION, (ColumnSpec("t", "observed_at"),), TimestampSpec("t", historical_naive=True)
        )
        r = CsvIngestionService().import_file(p, s)
        self.assertEqual(r.status, "FAIL")
        self.assertIn("TIMESTAMP_INVALID", {a.code for a in r.anomalies})

    def test_non_finite_numbers_are_rejected_with_dedicated_anomaly(self):
        p = self.root / "nonfinite.csv"
        p.write_text(
            "reading,observed_at\nNaN,2026-12-22T12:00:00Z\ninf,2026-12-22T12:00:00Z\n-infinity,2026-12-22T12:00:00Z\n",
            encoding="utf-8",
        )
        s = CsvImportSpec(
            CONTRACT_VERSION,
            (
                ColumnSpec("reading", "pressure", value_type="number"),
                ColumnSpec("observed_at", "observed_at"),
            ),
            TimestampSpec("observed_at"),
        )
        r = CsvIngestionService().import_file(p, s)
        self.assertEqual(r.status, "FAIL")
        self.assertEqual(sum(a.code == "NON_FINITE_NUMBER" for a in r.anomalies), 3)
        self.assertEqual(r.rejected_count, 3)

    def test_numeric_underscore_is_rejected(self):
        p = self.root / "und.csv"
        p.write_text("sensor,reading,observed_at\ns-1,1_000,2026-12-22T12:00:00Z\n", encoding="utf-8")
        r = CsvIngestionService().import_file(p, basic_spec())
        self.assertIn("TYPE_INVALID", {a.code for a in r.anomalies})

    def test_integer_rejects_decimal_literal(self):
        p = self.root / "int.csv"
        p.write_text("v,t\n2.5,2026-12-22T12:00:00Z\n", encoding="utf-8")
        s = CsvImportSpec(
            CONTRACT_VERSION,
            (ColumnSpec("v", "pressure", value_type="integer"), ColumnSpec("t", "observed_at")),
            TimestampSpec("t"),
        )
        r = CsvIngestionService().import_file(p, s)
        self.assertIn("TYPE_INVALID", {a.code for a in r.anomalies})

    def test_optional_empty_numeric_field_is_absent_not_invalid(self):
        p = self.root / "opt.csv"
        p.write_text("reading,observed_at\n,2026-12-22T12:00:00Z\n", encoding="utf-8")
        s = CsvImportSpec(
            CONTRACT_VERSION,
            (
                ColumnSpec("reading", "pressure", required=False, value_type="number", unit="bar"),
                ColumnSpec("observed_at", "observed_at"),
            ),
            TimestampSpec("observed_at"),
        )
        r = CsvIngestionService().import_file(p, s)
        self.assertEqual(r.status, "PASS")
        self.assertNotIn("pressure", r.records[0]["normalized"])

    # -- Lot 2 : comparaison en unités explicites ----------------------
    def test_spec_requires_complete_comparison(self):
        with self.assertRaises(CsvImportError):
            CsvIngestionService().validate_spec(basic_spec(reference_column="pressure"))
        with self.assertRaises(CsvImportError):
            CsvIngestionService().validate_spec(basic_spec(reference_column="pressure", tolerance=0.1))
        with self.assertRaises(CsvImportError):
            CsvIngestionService().validate_spec(
                basic_spec(reference_column="pressure", tolerance=0.1, reference_unit="bar")
            )

    def test_spec_rejects_unknown_reference_column_and_units(self):
        with self.assertRaises(CsvImportError):
            CsvIngestionService().validate_spec(comparison_spec(reference_column="nope"))
        with self.assertRaises(CsvImportError):
            CsvIngestionService().validate_spec(comparison_spec(reference_unit="psi"))
        with self.assertRaises(CsvImportError):
            CsvIngestionService().validate_spec(comparison_spec(tolerance_unit="psi"))
        with self.assertRaises(CsvImportError):
            CsvIngestionService().validate_spec(comparison_spec(tolerance=-1.0))

    def test_missing_reference_is_not_simulated(self):
        p = self.root / "missing-reference.csv"
        p.write_text("reading,observed_at\n2.5,2026-12-22T12:00:00Z\n", encoding="utf-8")
        s = CsvImportSpec(
            CONTRACT_VERSION,
            (
                ColumnSpec("reading", "pressure", value_type="number", unit="bar"),
                ColumnSpec("observed_at", "observed_at"),
            ),
            TimestampSpec("observed_at"),
            reference_column="pressure",
            tolerance=0.1,
            reference_unit="bar",
            tolerance_unit="bar",
        )
        r = CsvIngestionService().import_file(p, s)
        self.assertEqual(r.status, "PASS")
        self.assertTrue(any(a.code == "REFERENCE_MISSING" and a.status == "NOT_APPLICABLE" for a in r.anomalies))
        self.assertNotIn("comparison", r.records[0])
        self.assertEqual(r.comparison_not_applicable_count, 0)

    def test_comparison_reference_in_source_unit_passes(self):
        p = self.root / "reference.csv"
        p.write_text(
            "reading,reference_pressure,observed_at\n2.5,2.55,2026-12-22T12:00:00Z\n", encoding="utf-8"
        )
        s = CsvImportSpec(
            CONTRACT_VERSION,
            (
                ColumnSpec("reading", "pressure", value_type="number", unit="bar"),
                ColumnSpec("observed_at", "observed_at"),
            ),
            TimestampSpec("observed_at"),
            reference_column="pressure",
            tolerance=0.1,
            reference_unit="bar",
            tolerance_unit="bar",
        )
        r = CsvIngestionService().import_file(p, s)
        self.assertEqual(r.records[0]["comparison"]["status"], "PASS")
        self.assertAlmostEqual(r.records[0]["comparison"]["difference"], 5000.0)  # 0.05 bar in Pa
        self.assertEqual(r.records[0]["comparison"]["unit"], "Pa")
        self.assertEqual(r.status, "PASS")

    def test_comparison_reference_in_normalized_unit_passes(self):
        # Reference expressed in Pa (the normalized unit) must compare equal
        # to a 2.5 bar reading. This is the D3 regression test.
        p = self.root / "reference-pa.csv"
        p.write_text(
            "reading,reference_pressure,observed_at\n2.5,250000,2026-12-22T12:00:00Z\n", encoding="utf-8"
        )
        s = CsvImportSpec(
            CONTRACT_VERSION,
            (
                ColumnSpec("reading", "pressure", value_type="number", unit="bar"),
                ColumnSpec("observed_at", "observed_at"),
            ),
            TimestampSpec("observed_at"),
            reference_column="pressure",
            tolerance=0.1,
            reference_unit="Pa",
            tolerance_unit="Pa",
        )
        r = CsvIngestionService().import_file(p, s)
        self.assertEqual(r.records[0]["comparison"]["status"], "PASS")
        self.assertAlmostEqual(r.records[0]["comparison"]["difference"], 0.0)
        self.assertEqual(r.status, "PASS")

    def test_comparison_below_equal_above_tolerance(self):
        cases = [
            ("below", "2.55", "PASS"),
            ("equal", "2.6", "PASS"),  # |2.5-2.6| = 0.1 bar == tolerance
            ("above", "2.7", "FAIL"),
        ]
        for name, ref, expected in cases:
            with self.subTest(case=name):
                p = self.root / f"ref-{name}.csv"
                p.write_text(
                    f"reading,reference_pressure,observed_at\n2.5,{ref},2026-12-22T12:00:00Z\n",
                    encoding="utf-8",
                )
                s = CsvImportSpec(
                    CONTRACT_VERSION,
                    (
                        ColumnSpec("reading", "pressure", value_type="number", unit="bar"),
                        ColumnSpec("observed_at", "observed_at"),
                    ),
                    TimestampSpec("observed_at"),
                    reference_column="pressure",
                    tolerance=0.1,
                    reference_unit="bar",
                    tolerance_unit="bar",
                )
                r = CsvIngestionService().import_file(p, s)
                self.assertEqual(r.records[0]["comparison"]["status"], expected)
                if expected == "FAIL":
                    # D4 regression: a FAIL comparison must fail the import.
                    self.assertEqual(r.status, "FAIL")
                    self.assertEqual(r.comparison_fail_count, 1)
                else:
                    self.assertEqual(r.status, "PASS")
                    self.assertEqual(r.comparison_pass_count, 1)

    def test_comparison_invalid_reference_value_is_not_applicable(self):
        p = self.root / "ref-invalid.csv"
        p.write_text(
            "reading,reference_pressure,observed_at\n2.5,not-a-number,2026-12-22T12:00:00Z\n",
            encoding="utf-8",
        )
        s = CsvImportSpec(
            CONTRACT_VERSION,
            (
                ColumnSpec("reading", "pressure", value_type="number", unit="bar"),
                ColumnSpec("observed_at", "observed_at"),
            ),
            TimestampSpec("observed_at"),
            reference_column="pressure",
            tolerance=0.1,
            reference_unit="bar",
            tolerance_unit="bar",
        )
        r = CsvIngestionService().import_file(p, s)
        self.assertEqual(r.records[0]["comparison"]["status"], "NOT_APPLICABLE")
        self.assertEqual(r.comparison_not_applicable_count, 1)
        self.assertEqual(r.status, "PASS")  # NOT_APPLICABLE never fails globally

    def test_comparison_temperature_offset_conversion(self):
        # degC -> K offset must be applied to measured, reference and tolerance.
        p = self.root / "temp.csv"
        p.write_text("reading,reference_temperature,t\n20.0,293.15,2026-12-22T12:00:00Z\n", encoding="utf-8")
        s = CsvImportSpec(
            CONTRACT_VERSION,
            (
                ColumnSpec("reading", "temperature", value_type="number", unit="degC"),
                ColumnSpec("t", "observed_at"),
            ),
            TimestampSpec("t"),
            reference_column="temperature",
            tolerance=0.5,
            reference_unit="K",
            tolerance_unit="K",
        )
        r = CsvIngestionService().import_file(p, s)
        self.assertEqual(r.records[0]["comparison"]["status"], "PASS")
        self.assertAlmostEqual(r.records[0]["comparison"]["difference"], 0.0, places=6)

    def test_reference_column_recognized_without_allow_extra(self):
        p = self.root / "ref-noextra.csv"
        p.write_text(
            "sensor,reading,reference_pressure,observed_at\ns-1,2.5,2.55,2026-12-22T12:00:00Z\n",
            encoding="utf-8",
        )
        r = CsvIngestionService().import_file(p, comparison_spec())
        self.assertEqual(r.status, "PASS")
        self.assertEqual(r.records[0]["comparison"]["status"], "PASS")

    # -- Lot 3 : intégrité du rapport -----------------------------------
    def test_report_digest_and_independent_verification(self):
        svc = CsvIngestionService()
        r = svc.import_file(self.csv, self.spec)
        self.assertIsNotNone(r.report_sha256)
        self.assertEqual(r.receipt.report_sha256, r.report_sha256)
        # The digest is embedded in the completion event.
        completion = r.receipt.event_chain[-1]["payload"]
        self.assertEqual(completion["report_sha256"], r.report_sha256)
        self.assertTrue(r.receipt.verify())
        verdict = svc.verify_report(svc.json_report(r))
        self.assertTrue(verdict["valid"], verdict)

    def test_report_tampering_is_detected(self):
        svc = CsvIngestionService()
        r = svc.import_file(self.csv, self.spec)
        body = json.loads(svc.json_report(r))
        mutations = [
            ("status", lambda b: b.__setitem__("status", "HACKED")),
            ("record value", lambda b: b["records"][0]["normalized"].__setitem__("pressure", 999.0)),
            ("accepted_count", lambda b: b.__setitem__("accepted_count", 42)),
            ("anomaly added", lambda b: b["anomalies"].append({"code": "X", "status": "FAIL", "row": None, "column": None, "detail": ""})),
            ("comparison count", lambda b: b.__setitem__("comparison_fail_count", 7)),
        ]
        for name, mutate in mutations:
            with self.subTest(mutation=name):
                tampered = json.loads(json.dumps(body))
                mutate(tampered)
                verdict = svc.verify_report(json.dumps(tampered))
                self.assertFalse(verdict["valid"], f"{name} not detected: {verdict}")

    def test_verify_report_rejects_garbage(self):
        svc = CsvIngestionService()
        self.assertFalse(svc.verify_report("not json")["valid"])
        self.assertFalse(svc.verify_report("{}")["valid"])

    def test_write_reports_is_atomic_on_failure(self):
        svc = CsvIngestionService()
        r = svc.import_file(self.csv, self.spec)
        existing_md = self.root / "exists.md"
        existing_md.write_text("old", encoding="utf-8")
        new_json = self.root / "new.json"
        with self.assertRaises(CsvImportError):
            svc.write_reports(r, new_json, existing_md)
        self.assertFalse(new_json.exists(), "JSON must not be left behind on failure")
        self.assertEqual(existing_md.read_text(encoding="utf-8"), "old")

    def test_reproducible_reports_and_no_overwrite(self):
        svc = CsvIngestionService()
        a = svc.import_file(self.csv, self.spec)
        b = svc.import_file(self.csv, self.spec)
        # Reports are identical once the per-run trace_id and the derived
        # digest (which covers trace_id) are normalized away.
        def normalized(result):
            body = json.loads(svc.json_report(result))
            body["receipt"]["trace_id"] = "TRACE"
            body["report_sha256"] = "DIGEST"
            return body

        self.assertEqual(normalized(a), normalized(b))
        self.assertNotEqual(a.receipt.trace_id, b.receipt.trace_id)
        svc.write_reports(a, self.root / "a.json", self.root / "a.md")
        with self.assertRaises(CsvImportError):
            svc.write_reports(a, self.root / "a.json", self.root / "b.md")

    def test_falsified_receipt_chain_is_detected(self):
        r = CsvIngestionService().import_file(self.csv, self.spec)
        events = json.loads(json.dumps(list(r.receipt.event_chain)))
        events[1]["payload"]["status"] = "HACKED"
        self.assertFalse(verify_event_chain(events))
        self.assertTrue(verify_event_chain(list(r.receipt.event_chain)))

    # -- Lot 4 : parsing, flux, limites ----------------------------------
    def test_utf8_bom_is_accepted_and_flagged(self):
        p = self.root / "bom.csv"
        p.write_bytes(b"\xef\xbb\xbfsensor,reading,observed_at\ns-1,2.5,2026-12-22T12:00:00Z\n")
        r = CsvIngestionService().import_file(p, basic_spec())
        self.assertEqual(r.status, "PASS")
        self.assertTrue(r.metadata.get("bom_stripped"))
        self.assertTrue(CsvIngestionService.verify_report(CsvIngestionService.json_report(r))["valid"])

    def test_headers_are_stripped_before_matching(self):
        p = self.root / "spaces.csv"
        p.write_text("sensor, reading ,observed_at\ns-1,2.5,2026-12-22T12:00:00Z\n", encoding="utf-8")
        r = CsvIngestionService().import_file(p, basic_spec())
        self.assertEqual(r.status, "PASS")
        self.assertEqual(r.records[0]["raw"]["reading"], "2.5")

    def test_duplicate_header_after_stripping_is_rejected(self):
        p = self.root / "dup2.csv"
        p.write_text("sensor,sensor ,observed_at\ns-1,x,2026-12-22T12:00:00Z\n", encoding="utf-8")
        r = CsvIngestionService().import_file(p, basic_spec())
        self.assertIn("HEADER_DUPLICATE", {a.code for a in r.anomalies})
        self.assertEqual(r.status, "FAIL")

    def test_max_bytes_limit(self):
        p = self.root / "big.csv"
        p.write_text("sensor,reading,observed_at\ns-1,2.5,2026-12-22T12:00:00Z\n", encoding="utf-8")
        r = CsvIngestionService().import_file(p, basic_spec(max_bytes=10))
        self.assertEqual(r.status, "FAIL")
        self.assertIn("FILE_TOO_LARGE", {a.code for a in r.anomalies})
        self.assertEqual(r.accepted_count, 0)

    def test_max_rows_limit_rejects_excess_rows_only(self):
        p = self.root / "many.csv"
        rows = "".join(f"s-{i},2.5,2026-12-22T12:00:00Z\n" for i in range(5))
        p.write_text("sensor,reading,observed_at\n" + rows, encoding="utf-8")
        r = CsvIngestionService().import_file(p, basic_spec(max_rows=3))
        self.assertEqual(r.status, "FAIL")
        self.assertEqual((r.row_count, r.accepted_count, r.rejected_count), (5, 3, 2))

    def test_large_file_is_processed(self):
        p = self.root / "large.csv"
        with p.open("w", encoding="utf-8") as fh:
            fh.write("sensor,reading,observed_at\n")
            for i in range(20000):
                fh.write(f"s-{i},2.5,2026-12-22T12:00:00Z\n")
        r = CsvIngestionService().import_file(p, basic_spec())
        self.assertEqual(r.status, "PASS")
        self.assertEqual(r.row_count, 20000)
        # Source digest matches an independent computation.
        expected = hashlib.sha256(p.read_bytes()).hexdigest()
        self.assertEqual(r.source_sha256_initial, expected)

    def test_symlink_input_is_rejected(self):
        target = self.root / "real.csv"
        target.write_text("sensor,reading,observed_at\ns-1,2.5,2026-12-22T12:00:00Z\n", encoding="utf-8")
        link = self.root / "link.csv"
        link.symlink_to(target)
        with self.assertRaises(CsvImportError):
            CsvIngestionService().import_file(link, basic_spec())

    def test_source_changed_during_read_is_inconclusive(self):
        p = self.root / "mut.csv"
        p.write_text("sensor,reading,observed_at\ns-1,2.5,2026-12-22T12:00:00Z\n", encoding="utf-8")
        real_open = Path.open
        state = {"opens": 0}

        class MutatingFile:
            def __init__(self, fh):
                self._fh = fh
                self._extra_pending = True

            def read(self, size=-1):
                data = self._fh.read(size)
                if data:
                    return data
                if self._extra_pending:
                    self._extra_pending = False
                    return b"\nmutated-after-eof"
                return b""

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return self._fh.__exit__(*exc)

        def patched_open(self, *args, **kwargs):
            fh = real_open(self, *args, **kwargs)
            mode = args[0] if args else kwargs.get("mode", "")
            if self.name == "mut.csv" and "b" in mode:
                state["opens"] += 1
                # Mutate only the second (final-digest) read.
                if state["opens"] == 2:
                    return MutatingFile(fh)
            return fh

        Path.open = patched_open
        try:
            r = CsvIngestionService().import_file(p, basic_spec())
        finally:
            Path.open = real_open
        self.assertIn("SOURCE_CHANGED_DURING_READ", {a.code for a in r.anomalies})
        self.assertEqual(r.status, "INCONCLUSIVE")


if __name__ == "__main__":
    unittest.main()
