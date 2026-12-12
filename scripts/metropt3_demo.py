#!/usr/bin/env python3
"""Audit and trace one deterministic record from the official MetroPT-3 archive.

This tool never assigns a timezone to a naive source timestamp. It records the
raw timestamp, and the core service may reject it if no timezone is present.
The runner is a deterministic trace demonstration, not a predictive model.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import heapq
import json
import math
import shutil
import zipfile
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from industrial_measurement_traceability.core.errors import TraceError
from industrial_measurement_traceability.core.service import (
    InMemoryAppendOnlyEventStore,
    MeasurementTraceService,
    verify_event_chain,
)
from industrial_measurement_traceability.integrity.canonical import sha256_bytes
from industrial_measurement_traceability.models.contracts import ModelResult

EXPECTED_COLUMNS = {
    "", "timestamp", "TP2", "TP3", "H1", "DV_pressure", "Reservoirs",
    "Oil_temperature", "Motor_current", "COMP", "DV_eletric", "Towers",
    "MPG", "LPS", "Pressure_switch", "Oil_level", "Caudal_impulses",
}
EXPECTED_ARCHIVE_SHA256 = "aab991a970e58210de853bb8078ce0e63abb4d9412fdc5c79792dae3d8e1721a"
EXPECTED_CSV_SHA256 = "db30ccb4ea402e3c8bf2c99db06e288d4f2a772f6928f9dbe26a920d69793e24"
DESCRIPTION_SUFFIXES = {".pdf"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def extract_official_archive(archive: Path, workdir: Path) -> tuple[Path, list[Path]]:
    """Verify ZIP CRCs and extract the CSV plus description PDF to a work copy."""
    workdir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        bad_member = zf.testzip()
        if bad_member:
            raise ValueError(f"ZIP CRC failure in {bad_member}")
        csv_members = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if len(csv_members) != 1:
            raise ValueError(f"Expected exactly one CSV member; found {csv_members}")
        members = csv_members + [n for n in zf.namelist() if Path(n).suffix.lower() in DESCRIPTION_SUFFIXES]
        extracted: list[Path] = []
        for name in members:
            pure = PurePosixPath(name)
            if pure.is_absolute() or ".." in pure.parts:
                raise ValueError(f"Unsafe ZIP member path: {name}")
            target = workdir.joinpath(*pure.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(name) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
            extracted.append(target)
    csv_path = workdir.joinpath(*PurePosixPath(csv_members[0]).parts)
    return csv_path, extracted


def _parse_datetime(raw: str) -> datetime | None:
    if not isinstance(raw, str):
        return None
    try:
        return datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _nearest_rank_quantile(counts: Counter[int], q: float) -> int | None:
    total = sum(counts.values())
    if not total:
        return None
    rank = max(0, min(total - 1, math.ceil(q * total) - 1))
    seen = 0
    for value, count in sorted(counts.items()):
        seen += count
        if seen > rank:
            return value
    return None


def _weighted_median(counts: Counter[int]) -> float | None:
    """Return the conventional median, averaging both central observations."""
    total = sum(counts.values())
    if not total:
        return None
    targets = {(total - 1) // 2, total // 2}
    values: list[int] = []
    seen = 0
    for value, count in sorted(counts.items()):
        next_seen = seen + count
        for target in sorted(targets):
            if seen <= target < next_seen:
                values.append(value)
        seen = next_seen
        if len(values) == len(targets):
            break
    return sum(values) / len(values) if values else None


def audit_csv(csv_path: Path) -> dict[str, Any]:
    """Stream the CSV and summarize schema, missingness, numeric fields and time."""
    row_count = 0
    missing: Counter[str] = Counter()
    invalid_numeric: Counter[str] = Counter()
    numeric_count: Counter[str] = Counter()
    minima: dict[str, float] = {}
    maxima: dict[str, float] = {}
    interval_counts: Counter[int] = Counter()
    seen_timestamps: set[str] = set()
    duplicate_timestamps = 0
    invalid_timestamps = 0
    extra_field_rows = 0
    short_field_rows = 0
    naive_timestamps = 0
    aware_timestamps = 0
    incomparable_timestamps = 0
    non_monotonic = 0
    zero_intervals = 0
    timestamp_first: str | None = None
    timestamp_last: str | None = None
    previous_dt: datetime | None = None
    previous_row_number: int | None = None
    previous_timestamp_raw: str | None = None
    gaps_heap: list[tuple[int, int, int, str, str]] = []
    sample: dict[str, Any] | None = None

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        columns = reader.fieldnames or []
        if not columns:
            raise ValueError("CSV has no header row")
        duplicate_header_names = len(columns) - len(set(columns))
        numeric_columns = [name for name in columns if name != "timestamp"]
        for line_number, row in enumerate(reader, start=2):
            row_count += 1
            if None in row:
                extra_field_rows += 1
            if any(row.get(name) is None for name in columns):
                short_field_rows += 1
            for name in columns:
                value = row.get(name)
                if value is None or not value.strip():
                    missing[name] += 1
                    continue
                if name in numeric_columns:
                    try:
                        number = float(value)
                        if not math.isfinite(number):
                            invalid_numeric[name] += 1
                            continue
                        numeric_count[name] += 1
                        minima[name] = min(minima.get(name, number), number)
                        maxima[name] = max(maxima.get(name, number), number)
                    except ValueError:
                        invalid_numeric[name] += 1

            raw_timestamp = row.get("timestamp", "")
            dt = _parse_datetime(raw_timestamp)
            if not dt:
                invalid_timestamps += 1
                continue
            if timestamp_first is None:
                timestamp_first = raw_timestamp
            timestamp_last = raw_timestamp
            if dt.tzinfo is None:
                naive_timestamps += 1
                normalized_key = "naive:" + dt.isoformat()
            else:
                aware_timestamps += 1
                normalized_key = "aware:" + dt.astimezone(timezone.utc).isoformat()
            if normalized_key in seen_timestamps:
                duplicate_timestamps += 1
            else:
                seen_timestamps.add(normalized_key)

            if previous_dt is not None:
                try:
                    delta_us = int((dt - previous_dt).total_seconds() * 1_000_000)
                except TypeError:
                    incomparable_timestamps += 1
                else:
                    if delta_us < 0:
                        non_monotonic += 1
                    elif delta_us == 0:
                        zero_intervals += 1
                    else:
                        interval_counts[delta_us] += 1
                        item = (delta_us, line_number, int(previous_row_number),
                                str(previous_timestamp_raw), raw_timestamp)
                        if len(gaps_heap) < 10:
                            heapq.heappush(gaps_heap, item)
                        elif item > gaps_heap[0]:
                            heapq.heapreplace(gaps_heap, item)
            if sample is None:
                try:
                    oil = float(row.get("Oil_temperature", ""))
                except (TypeError, ValueError):
                    oil = math.nan
                if math.isfinite(oil) and raw_timestamp:
                    relative_interval_seconds = None
                    relative_interval_status = "no_predecessor"
                    if previous_dt is not None:
                        try:
                            relative_interval_seconds = (dt - previous_dt).total_seconds()
                        except TypeError:
                            relative_interval_status = "unavailable"
                            relative_interval_seconds = None
                        else:
                            if relative_interval_seconds < 0:
                                relative_interval_status = "non_monotonic"
                            elif relative_interval_seconds == 0:
                                relative_interval_status = "duplicate"
                            else:
                                relative_interval_status = "valid"
                    sample = {
                        "csv_line_number": line_number,
                        "source_sequence": row_count,
                        "first_unlabelled_field_raw": row.get(""),
                        "timestamp_raw": raw_timestamp,
                        "timestamp_has_timezone": dt.tzinfo is not None,
                        "relative_interval_seconds": relative_interval_seconds,
                        "relative_interval_status": relative_interval_status,
                        "oil_temperature_raw": row.get("Oil_temperature"),
                        "oil_temperature_numeric": oil,
                    }
            previous_dt = dt
            previous_row_number = line_number
            previous_timestamp_raw = raw_timestamp

    median_us = _weighted_median(interval_counts)
    p90_us = _nearest_rank_quantile(interval_counts, 0.9)
    p99_us = _nearest_rank_quantile(interval_counts, 0.99)
    large_gap_threshold_seconds = (2 * median_us / 1_000_000) if median_us else None
    if sample is not None:
        sample["large_gap_threshold_seconds"] = large_gap_threshold_seconds
        interval = sample["relative_interval_seconds"]
        if (sample["relative_interval_status"] == "valid" and interval is not None
                and large_gap_threshold_seconds is not None and interval > large_gap_threshold_seconds):
            sample["relative_interval_status"] = "large_gap"
    large_gap_count = 0
    if median_us:
        large_gap_count = sum(count for interval, count in interval_counts.items() if interval > 2 * median_us)
    interval_distribution = [
        {"interval_seconds": us / 1_000_000, "count": count,
         "frequency_hz": 1_000_000 / us}
        for us, count in sorted(interval_counts.items())
    ]
    interval_top = sorted(interval_distribution, key=lambda item: (-item["count"], item["interval_seconds"]))[:20]
    largest_gaps = [
        {"interval_seconds": us / 1_000_000, "current_csv_line": line,
         "previous_csv_line": prev_line, "previous_timestamp": prev_ts,
         "current_timestamp": ts}
        for us, line, prev_line, prev_ts, ts in sorted(gaps_heap, reverse=True)
    ]
    return {
        "csv_path": str(csv_path),
        "csv_sha256": sha256_file(csv_path),
        "csv_size_bytes": csv_path.stat().st_size,
        "columns": columns,
        "expected_columns": sorted(EXPECTED_COLUMNS),
        "missing_expected_columns": sorted(EXPECTED_COLUMNS - set(columns)),
        "unexpected_columns": sorted(set(columns) - EXPECTED_COLUMNS),
        "duplicate_header_name_count": duplicate_header_names,
        "schema_valid": not (EXPECTED_COLUMNS - set(columns))
                         and not (set(columns) - EXPECTED_COLUMNS)
                         and duplicate_header_names == 0,
        "row_count": row_count,
        "extra_field_row_count": extra_field_rows,
        "short_field_row_count": short_field_rows,
        "missing_values_by_column": {name: missing[name] for name in columns},
        "invalid_numeric_by_column": {name: invalid_numeric[name] for name in columns if name != "timestamp"},
        "numeric_count_by_column": {name: numeric_count[name] for name in columns if name != "timestamp"},
        "numeric_min_by_column": minima,
        "numeric_max_by_column": maxima,
        "timestamp_first_raw": timestamp_first,
        "timestamp_last_raw": timestamp_last,
        "timestamp_parse_invalid_count": invalid_timestamps,
        "timestamp_timezone_aware_count": aware_timestamps,
        "timestamp_timezone_naive_count": naive_timestamps,
        "timestamp_duplicate_count": duplicate_timestamps,
        "timestamp_non_monotonic_count": non_monotonic,
        "timestamp_zero_interval_count": zero_intervals,
        "timestamp_incomparable_count": incomparable_timestamps,
        "positive_interval_count": sum(interval_counts.values()),
        "interval_median_method": "arithmetic mean of the two central sorted positive intervals when count is even",
        "interval_percentile_method": "nearest rank, rank=ceil(q*n), one-based",
        "interval_median_seconds": median_us / 1_000_000 if median_us is not None else None,
        "interval_p90_seconds": p90_us / 1_000_000 if p90_us is not None else None,
        "interval_p99_seconds": p99_us / 1_000_000 if p99_us is not None else None,
        "median_frequency_hz": 1_000_000 / median_us if median_us else None,
        "interval_frequency_distribution": interval_distribution,
        "interval_frequency_top20": interval_top,
        "large_gap_rule": "positive interval > 2x exact median positive interval",
        "large_gap_threshold_seconds": large_gap_threshold_seconds,
        "large_gap_count": large_gap_count,
        "largest_positive_gaps": largest_gaps,
        "first_valid_oil_temperature_sample": sample,
    }


class RecordingStore:
    """EventStore wrapper that keeps the trace ID when receive raises."""
    def __init__(self) -> None:
        self.inner = InMemoryAppendOnlyEventStore()
        self.last_trace_id: str | None = None

    def append(self, trace_id: str, owner_id: str, event_type: str, payload: dict[str, Any], occurred_at: str):
        self.last_trace_id = trace_id
        return self.inner.append(trace_id, owner_id, event_type, payload, occurred_at)

    def events(self, trace_id: str, owner_id: str):
        return self.inner.events(trace_id, owner_id)

    def find_measurement(self, source_id: str, measurement_id: str) -> bool:
        return self.inner.find_measurement(source_id, measurement_id)


class DeterministicTraceRunner:
    """Identity-style trace harness; it is deliberately not a predictive model."""
    runner_id = "industrial_measurement_traceability.metropt3_deterministic_trace_runner"
    model_version = "metropt3-deterministic-trace-harness-v1"

    def __init__(self) -> None:
        self.invocation_count = 0

    def run(self, run_id: str, canonical_input: bytes, parameters: dict[str, Any]) -> ModelResult:
        self.invocation_count += 1
        decoded = json.loads(canonical_input)
        return ModelResult(
            run_id=run_id,
            model_version=self.model_version,
            output={"operation": "identity_trace_harness", "normalized_value": decoded["value"],
                    "normalized_unit": decoded["unit"]},
            consumed_input_sha256=sha256_bytes(canonical_input),
            parameters=parameters,
        )


def create_demo_receipt(sample: dict[str, Any], provenance: dict[str, Any],
                        temporal_audit: dict[str, Any] | None = None) -> dict[str, Any]:
    store = RecordingStore()
    runner = DeterministicTraceRunner()
    now = datetime.now(timezone.utc)
    observed = str(sample["timestamp_raw"])
    audit = temporal_audit or {}
    sequence_is_ordered = not any(audit.get(key, 0) for key in (
        "timestamp_parse_invalid_count", "timestamp_duplicate_count",
        "timestamp_non_monotonic_count", "timestamp_incomparable_count",
    ))
    temporal_limits = {
        "mode": "historical_replay",
        "freshness": {"status": "NOT_APPLICABLE", "reason": "source_timezone_unknown"},
        "delivery_delay": {"status": "NOT_APPLICABLE", "reason": "source_timezone_unknown"},
        "future_timestamp": {"status": "NOT_APPLICABLE", "reason": "source_timezone_unknown"},
        "source_order": {
            "status": "VALIDATED" if sequence_is_ordered else "ANOMALIES_RECORDED",
            "basis": "one_based_csv_record_sequence",
        },
        "relative_interval_status": sample["relative_interval_status"],
        "large_gap_threshold_seconds": sample["large_gap_threshold_seconds"],
        "dataset_interval_audit": {
            key: audit.get(key) for key in (
                "timestamp_parse_invalid_count", "timestamp_duplicate_count",
                "timestamp_non_monotonic_count", "timestamp_zero_interval_count",
                "timestamp_incomparable_count", "positive_interval_count",
                "interval_median_seconds", "large_gap_count",
            )
        },
    }
    service = MeasurementTraceService(
        store, runner, clock=lambda: now,
    )
    measurement_id = f"metropt3:{provenance['archive_sha256'][:16]}:csv-line-{sample['csv_line_number']}"
    measurement = {
        "source_id": "UCI-MetroPT3-AirCompressor",
        "measurement_id": measurement_id,
        "quantity": "temperature",
        "value": sample["oil_temperature_numeric"],
        "unit": "degC",
        "observed_at": observed,
        "source_metadata": {
            "dataset": "UCI MetroPT-3, DOI 10.24432/C5VW3R",
            "signal_name": "Oil_temperature",
            "raw_value": sample["oil_temperature_raw"],
            "raw_unit_symbol": "°C",
            "service_unit_label": "degC",
            "archive_sha256": provenance["archive_sha256"],
            "csv_filename": Path(provenance["csv_path"]).name,
            "csv_sha256": provenance["csv_sha256"],
            "csv_line_number": sample["csv_line_number"],
            "first_unlabelled_field_raw": sample["first_unlabelled_field_raw"],
            "raw_timestamp": observed,
            "timestamp_timezone": None,
            "timestamp_timezone_status": "unknown_not_documented",
            "timestamp_interpretation_status": "uninterpreted_civil_time_not_an_absolute_instant",
            "timestamp_is_absolute_instant": False,
            "execution_mode": "historical_replay",
            "source_sequence": sample["source_sequence"],
            "relative_interval_seconds": sample["relative_interval_seconds"],
            "relative_interval_status": sample["relative_interval_status"],
            "large_gap_threshold_seconds": sample["large_gap_threshold_seconds"],
            "temporal_limits": temporal_limits,
        },
        "synthetic": False,
    }
    received: dict[str, Any] | None = None
    failure: dict[str, str] | None = None
    try:
        received = service.receive_historical(measurement, owner_id="metropt3-public-demo")
    except TraceError as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    trace_id = received["trace_id"] if received else store.last_trace_id
    if not trace_id:
        raise RuntimeError("No trace ID was recorded by the EventStore")
    if received and failure is None:
        try:
            service.execute(trace_id, "metropt3-public-demo", runner.model_version, {
                "mode": "historical_replay",
                "not_a_predictive_model": True,
            })
        except TraceError as exc:
            failure = {"type": type(exc).__name__, "message": str(exc)}
    receipt = service.receipt(trace_id, "metropt3-public-demo")
    receipt_dict = asdict(receipt)
    return {
        "demo_attempt_status": receipt.status,
        "receive_error": failure,
        "receive_accepted": bool(received),
        "runner_invoked": runner.invocation_count > 0,
        "runner_invocation_count": runner.invocation_count,
        "runner_id": runner.runner_id,
        "runner_version": runner.model_version,
        "selected_measurement": measurement,
        "trace_receipt": receipt_dict,
        "receipt_event_chain_reverified": verify_event_chain(list(receipt.evidence_events)),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, required=True, help="Original downloaded UCI ZIP")
    parser.add_argument("--workdir", type=Path, required=True, help="Separate extraction directory")
    parser.add_argument("--output", type=Path, required=True, help="Directory for audit and receipt JSON")
    parser.add_argument("--expected-archive-sha256", default=EXPECTED_ARCHIVE_SHA256)
    parser.add_argument("--expected-csv-sha256", default=EXPECTED_CSV_SHA256)
    args = parser.parse_args()
    archive = args.archive.resolve()
    workdir = args.workdir.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    archive_sha = sha256_file(archive)
    if archive_sha != args.expected_archive_sha256:
        raise ValueError(f"Archive SHA-256 mismatch: expected {args.expected_archive_sha256}, got {archive_sha}")
    csv_path, extracted = extract_official_archive(archive, workdir)
    extracted_csv_sha = sha256_file(csv_path)
    if extracted_csv_sha != args.expected_csv_sha256:
        raise ValueError(f"CSV SHA-256 mismatch: expected {args.expected_csv_sha256}, got {extracted_csv_sha}")
    audit = audit_csv(csv_path)
    provenance = {
        "archive_path": str(archive),
        "archive_sha256": archive_sha,
        "archive_size_bytes": archive.stat().st_size,
        "archive_source_manifest_path": str(archive.parent / "PROVENANCE.txt"),
        "csv_path": str(csv_path),
        "csv_sha256": audit["csv_sha256"],
        "csv_size_bytes": audit["csv_size_bytes"],
        "extracted_files": [str(path) for path in extracted],
        "uci_url": "https://archive.ics.uci.edu/static/public/791/metropt+3+dataset.zip",
        "doi": "10.24432/C5VW3R",
        "license": "CC BY 4.0",
        "archive_access_started_at_utc": None,
        "audit_completed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    manifest_path = archive.parent / "PROVENANCE.txt"
    if manifest_path.is_file():
        manifest = {}
        for line in manifest_path.read_text(encoding="utf-8").splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                manifest[key] = value
        provenance["archive_access_started_at_utc"] = manifest.get("ACCESS_UTC")
        provenance["uci_url"] = manifest.get("URL", provenance["uci_url"])
    audit["provenance"] = provenance
    sample = audit["first_valid_oil_temperature_sample"]
    demo = create_demo_receipt(sample, provenance, audit) if sample and audit["schema_valid"] else None
    (output / "metropt3_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "metropt3_trace_receipt.json").write_text(json.dumps(demo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "archive_sha256": archive_sha,
        "archive_size_bytes": archive.stat().st_size,
        "csv_sha256": audit["csv_sha256"],
        "row_count": audit["row_count"],
        "columns": audit["columns"],
        "missing_values_total": sum(audit["missing_values_by_column"].values()),
        "timestamp_timezone_aware_count": audit["timestamp_timezone_aware_count"],
        "timestamp_timezone_naive_count": audit["timestamp_timezone_naive_count"],
        "interval_median_seconds": audit["interval_median_seconds"],
        "median_frequency_hz": audit["median_frequency_hz"],
        "demo_attempt_status": (demo["demo_attempt_status"] if demo else
                                "SCHEMA_REJECTED" if not audit["schema_valid"] else "NO_VALID_SAMPLE"),
        "receipt_event_chain_reverified": demo["receipt_event_chain_reverified"] if demo else False,
        "output_dir": str(output),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
