from __future__ import annotations
import csv, json, tempfile, unittest
from pathlib import Path
from industrial_measurement_traceability.csv_ingestion import *
from industrial_measurement_traceability.csv_ingestion.service import CsvIngestionService, CsvImportError

class CsvP0Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name); self.csv = self.root/'synthetic.csv'
        self.csv.write_text('sensor,reading,unit,observed_at\ns-1,2.5,bar,2026-12-22T12:00:00Z\n', encoding='utf-8')
        self.spec = CsvImportSpec(CONTRACT_VERSION, (ColumnSpec('sensor','source_id'), ColumnSpec('reading','pressure','number' == 'number', 'number','bar'), ColumnSpec('unit','unit'), ColumnSpec('observed_at','observed_at')), TimestampSpec('observed_at'))
    def tearDown(self): self.tmp.cleanup()
    def test_nominal_mapping_normalization_receipt(self):
        r = CsvIngestionService().import_file(self.csv, self.spec)
        self.assertEqual(r.status, 'PASS'); self.assertEqual(r.records[0]['raw']['reading'], '2.5'); self.assertEqual(r.records[0]['normalized']['pressure__normalized'], 250000.0); self.assertTrue(r.receipt.verify())
    def test_structural_duplicate_empty_short_long(self):
        p = self.root/'bad.csv'; p.write_text('a,a,\n1,2\n1,2,3,4\n', encoding='utf-8')
        s = CsvImportSpec(CONTRACT_VERSION, (ColumnSpec('a','x'),), TimestampSpec('a'))
        r = CsvIngestionService().import_file(p,s); codes={a.code for a in r.anomalies}; self.assertIn('HEADER_DUPLICATE', codes); self.assertIn('HEADER_EMPTY', codes); self.assertIn('ROW_TOO_SHORT', codes); self.assertIn('ROW_TOO_LONG', codes)
    def test_types_and_strict_time(self):
        p=self.root/'types.csv'; p.write_text('v,t\nnope,2026-12-22T12:00:00\n',encoding='utf-8')
        s=CsvImportSpec(CONTRACT_VERSION,(ColumnSpec('v','pressure','number' == 'number','number','bar'),ColumnSpec('t','observed_at')),TimestampSpec('t'))
        codes={a.code for a in CsvIngestionService().import_file(p,s).anomalies}; self.assertIn('TYPE_INVALID',codes); self.assertIn('TIMESTAMP_INVALID',codes)
    def test_historical_naive_is_preserved(self):
        p=self.root/'hist.csv'; p.write_text('t\n2020-01-02T03:04:05\n',encoding='utf-8')
        s=CsvImportSpec(CONTRACT_VERSION,(ColumnSpec('t','observed_at'),),TimestampSpec('t',historical_naive=True))
        r=CsvIngestionService().import_file(p,s); self.assertEqual(r.status,'PASS'); self.assertEqual(r.records[0]['normalized']['observed_at'],'2020-01-02T03:04:05')
    def test_reproducible_reports_and_no_overwrite(self):
        svc=CsvIngestionService(); a=svc.import_file(self.csv,self.spec); b=svc.import_file(self.csv,self.spec)
        self.assertEqual(svc.json_report(a).replace(a.receipt.trace_id,'TRACE').replace(b.receipt.trace_id,'TRACE'), svc.json_report(b).replace(a.receipt.trace_id,'TRACE').replace(b.receipt.trace_id,'TRACE'))
        svc.write_reports(a,self.root/'a.json',self.root/'a.md')
        with self.assertRaises(CsvImportError): svc.write_reports(a,self.root/'a.json',self.root/'b.md')
    def test_spec_requires_complete_comparison(self):
        with self.assertRaises(CsvImportError): CsvIngestionService().validate_spec(CsvImportSpec(CONTRACT_VERSION,self.spec.columns,self.spec.timestamp,reference_column='x'))

    def test_extra_columns_are_rejected_or_preserved_explicitly(self):
        p = self.root/'extra.csv'; p.write_text('sensor,reading,unit,observed_at,operator_note\ns-1,2.5,bar,2026-12-22T12:00:00Z,calibration\n', encoding='utf-8')
        rejected = CsvIngestionService().import_file(p, self.spec)
        self.assertEqual(rejected.status, 'FAIL')
        self.assertTrue(any(a.code == 'EXTRA_COLUMN' and a.status == 'FAIL' for a in rejected.anomalies))
        allowed_spec = CsvImportSpec(CONTRACT_VERSION, self.spec.columns, self.spec.timestamp, allow_extra_columns=True)
        allowed = CsvIngestionService().import_file(p, allowed_spec)
        self.assertEqual(allowed.status, 'PASS')
        self.assertEqual(allowed.records[0]['raw']['operator_note'], 'calibration')

    def test_non_finite_numbers_are_rejected_with_dedicated_anomaly(self):
        p = self.root/'nonfinite.csv'; p.write_text('reading,observed_at\nNaN,2026-12-22T12:00:00Z\ninf,2026-12-22T12:00:00Z\n-infinity,2026-12-22T12:00:00Z\n', encoding='utf-8')
        s = CsvImportSpec(CONTRACT_VERSION, (ColumnSpec('reading','pressure',value_type='number'), ColumnSpec('observed_at','observed_at')), TimestampSpec('observed_at'))
        r = CsvIngestionService().import_file(p, s)
        self.assertEqual(r.status, 'FAIL')
        self.assertEqual(sum(a.code == 'NON_FINITE_NUMBER' for a in r.anomalies), 3)

    def test_missing_reference_is_not_simulated(self):
        p = self.root/'missing-reference.csv'; p.write_text('reading,observed_at\n2.5,2026-12-22T12:00:00Z\n', encoding='utf-8')
        s = CsvImportSpec(CONTRACT_VERSION, (ColumnSpec('reading','pressure',value_type='number'), ColumnSpec('observed_at','observed_at')), TimestampSpec('observed_at'), reference_column='pressure', tolerance=0.1)
        r = CsvIngestionService().import_file(p, s)
        self.assertEqual(r.status, 'PASS')
        self.assertTrue(any(a.code == 'REFERENCE_MISSING' and a.status == 'NOT_APPLICABLE' for a in r.anomalies))
        self.assertNotIn('comparison', r.records[0])

    def test_present_reference_is_compared(self):
        p = self.root/'reference.csv'; p.write_text('reading,reference_pressure,observed_at\n2.5,2.55,2026-12-22T12:00:00Z\n', encoding='utf-8')
        s = CsvImportSpec(CONTRACT_VERSION, (ColumnSpec('reading','pressure',value_type='number'), ColumnSpec('observed_at','observed_at')), TimestampSpec('observed_at'), reference_column='pressure', tolerance=0.1, allow_extra_columns=True)
        r = CsvIngestionService().import_file(p, s)
        self.assertEqual(r.records[0]['comparison']['status'], 'PASS')
        self.assertAlmostEqual(r.records[0]['comparison']['difference'], 0.05)

if __name__ == '__main__': unittest.main()
