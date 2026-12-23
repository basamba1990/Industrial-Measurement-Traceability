from __future__ import annotations

import argparse
import json
from pathlib import Path

from .contracts import ColumnSpec, CsvImportSpec, TimestampSpec, CONTRACT_VERSION
from .service import CsvIngestionService


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="imt-csv-import")
    ap.add_argument("csv_path")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--json-report")
    ap.add_argument("--markdown-report")
    ns = ap.parse_args(argv)
    raw = json.loads(Path(ns.spec).read_text(encoding="utf-8"))
    spec = CsvImportSpec(
        version=raw.get("version", CONTRACT_VERSION),
        columns=tuple(ColumnSpec(**c) for c in raw["columns"]),
        timestamp=TimestampSpec(**raw["timestamp"]),
        delimiter=raw.get("delimiter", ","),
        encoding=raw.get("encoding", "utf-8"),
        reference_column=raw.get("reference_column"),
        tolerance=raw.get("tolerance"),
        allow_extra_columns=raw.get("allow_extra_columns", False),
        reference_unit=raw.get("reference_unit"),
        tolerance_unit=raw.get("tolerance_unit"),
        max_bytes=raw.get("max_bytes"),
        max_rows=raw.get("max_rows"),
    )
    result = CsvIngestionService().import_file(ns.csv_path, spec)
    if ns.json_report and ns.markdown_report:
        CsvIngestionService().write_reports(result, ns.json_report, ns.markdown_report)
    elif ns.json_report or ns.markdown_report:
        ap.error("--json-report and --markdown-report must be supplied together")
    print(CsvIngestionService.json_report(result))
    return 0 if result.status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
