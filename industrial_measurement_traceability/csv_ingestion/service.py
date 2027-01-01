from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import tempfile
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO, TextIO

from industrial_measurement_traceability.core.service import UNIT_NORMALIZERS, InMemoryAppendOnlyEventStore
from industrial_measurement_traceability.core.contract_v1 import canonical_v1_bytes
from industrial_measurement_traceability.scientific_data.configuration import ScientificDatasetSchema
from .contracts import Anomaly, CsvImportSpec, ImportReceipt, ImportResult, CONTRACT_VERSION


class CsvImportError(ValueError):
    pass


class _NonFiniteNumber(ValueError):
    pass


def _unit_entry(quantity: str, unit: str) -> tuple[str, Any, str] | None:
    return UNIT_NORMALIZERS.get((quantity, unit))


def _convert(value: float, quantity: str, from_unit: str, to_unit: str) -> float:
    """Convert *value* between two units of the same quantity.

    Conversions go through the normalized unit declared in
    UNIT_NORMALIZERS. The inverse transform is derived only for the
    identity/scale/offset transforms registered there; anything else
    raises CsvImportError instead of inventing a conversion.
    """
    src = _unit_entry(quantity, from_unit)
    dst = _unit_entry(quantity, to_unit)
    if src is None or dst is None:
        raise CsvImportError(f"unsupported unit conversion {from_unit!r} -> {to_unit!r} for {quantity!r}")
    if src[0] != dst[0]:
        raise CsvImportError(f"incompatible units {from_unit!r} and {to_unit!r} for {quantity!r}")
    normalized = src[1](float(value))
    if from_unit == to_unit:
        return float(value)
    # Invert dst transform numerically is unsafe in general; the registry
    # only contains identity, scale and temperature-offset transforms.
    # Recover the scale/offset by probing the transform at 0 and 1.
    f0 = dst[1](0.0)
    f1 = dst[1](1.0)
    scale = f1 - f0
    if scale == 0 or not math.isfinite(scale):
        raise CsvImportError(f"non-invertible transform for {to_unit!r}")
    return (normalized - f0) / scale


class CsvIngestionService:
    """Supervised local CSV ingestion.

    Semantics (see docs/CSV_INGESTION_P0.md):
    - Structural file errors (empty file, invalid encoding, empty or
      duplicate headers, missing spec columns, unexpected extra columns
      when not allowed) reject the whole file: no record is produced.
    - Row-level errors (short/long rows, missing required values, type
      errors, non-finite numbers, invalid timestamps) reject only that
      row; valid rows of the same file are still accepted.
    - row_count counts data rows read (header and blank lines excluded);
      rejected_count = row_count - accepted_count.
    - Global status: FAIL if any FAIL anomaly or any FAIL comparison;
      else INCONCLUSIVE if any INCONCLUSIVE anomaly; else PASS.
      NOT_APPLICABLE anomalies/comparisons never change the global status.
    """

    # ------------------------------------------------------------------
    # Spec validation
    # ------------------------------------------------------------------
    def validate_spec(self, spec: CsvImportSpec) -> None:
        if spec.version != CONTRACT_VERSION:
            raise CsvImportError("unsupported import spec version")
        if len(spec.delimiter) != 1 or spec.delimiter in "\r\n":
            raise CsvImportError("delimiter must be one character")
        if not spec.columns or len({c.source for c in spec.columns}) != len(spec.columns):
            raise CsvImportError("duplicate source column in spec")
        if len({c.target for c in spec.columns}) != len(spec.columns):
            raise CsvImportError("duplicate target column in spec")
        if spec.timestamp.column not in {c.source for c in spec.columns}:
            raise CsvImportError("timestamp column must be mapped")
        comparison_fields = (spec.reference_column, spec.tolerance, spec.reference_unit, spec.tolerance_unit)
        if any(f is not None for f in comparison_fields) and not all(f is not None for f in comparison_fields):
            raise CsvImportError(
                "reference_column, tolerance, reference_unit and tolerance_unit must be supplied together"
            )
        if spec.tolerance is not None and (
            isinstance(spec.tolerance, bool)
            or not isinstance(spec.tolerance, (int, float))
            or not math.isfinite(float(spec.tolerance))
            or float(spec.tolerance) < 0
        ):
            raise CsvImportError("tolerance must be finite and non-negative")
        if spec.reference_column is not None:
            targets = {c.target: c for c in spec.columns}
            if spec.reference_column not in targets:
                raise CsvImportError("reference_column must be a mapped target column")
            ref_col = targets[spec.reference_column]
            if ref_col.value_type not in {"number", "integer"}:
                raise CsvImportError("reference_column must be numeric")
            if ref_col.unit_policy != "normalize":
                raise CsvImportError("reference comparisons require unit_policy='normalize'")
            if ref_col.unit is None:
                raise CsvImportError("reference_column must declare a unit")
            if _unit_entry(spec.reference_column, spec.reference_unit) is None:  # type: ignore[arg-type]
                raise CsvImportError(f"reference_unit {spec.reference_unit!r} is not supported for {spec.reference_column!r}")
            if _unit_entry(spec.reference_column, spec.tolerance_unit) is None:  # type: ignore[arg-type]
                raise CsvImportError(f"tolerance_unit {spec.tolerance_unit!r} is not supported for {spec.reference_column!r}")
        for limit_name, limit in (("max_bytes", spec.max_bytes), ("max_rows", spec.max_rows)):
            if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0):
                raise CsvImportError(f"{limit_name} must be a positive integer or None")
        types = {"string", "number", "integer", "boolean"}
        for col in spec.columns:
            if col.value_type not in types:
                raise CsvImportError(f"unsupported value type for {col.source}")
            if col.unit_policy not in {"normalize", "declared_only"}:
                raise CsvImportError(f"unsupported unit_policy for {col.source}")
            if col.unit_policy == "declared_only" and (
                col.unit is None or col.value_type not in {"number", "integer"}
            ):
                raise CsvImportError("declared_only requires an explicit unit on a numeric column")
            if col.unit is not None and col.unit_policy == "normalize" and not any(
                q == col.target and u == col.unit for (q, u) in UNIT_NORMALIZERS
            ):
                raise CsvImportError(f"unit is not explicit/supported for quantity {col.target!r}")

    @staticmethod
    def validate_schema_binding(spec: CsvImportSpec, schema: ScientificDatasetSchema) -> None:
        """Check the explicit CSV mapping against the selected immutable schema."""
        definitions = {variable.key: variable for variable in schema.variables}
        columns = {column.target: column for column in spec.columns}
        if not schema.allow_extra_fields and set(columns) - set(definitions):
            raise CsvImportError("CSV mapping contains fields not declared by the scientific schema")
        compatible_types = {
            "string": {"string"},
            "category": {"string"},
            "date": {"string"},
            "datetime": {"string"},
            "number": {"number", "integer"},
            "integer": {"integer"},
            "boolean": {"boolean"},
        }
        for variable in schema.variables:
            column = columns.get(variable.key)
            if column is None:
                if variable.required:
                    raise CsvImportError(f"required scientific field {variable.key!r} is not mapped")
                continue
            if column.value_type not in compatible_types[variable.value_type]:
                raise CsvImportError(f"CSV type is incompatible with scientific field {variable.key!r}")
            if column.unit != variable.unit:
                raise CsvImportError(f"CSV unit must exactly match the declared unit for {variable.key!r}")

    # ------------------------------------------------------------------
    # Path safety
    # ------------------------------------------------------------------
    @staticmethod
    def _safe_input(path: str | os.PathLike[str]) -> Path:
        p = Path(path)
        if not p.is_file() or p.is_symlink() or any(part.is_symlink() for part in p.parents):
            raise CsvImportError("CSV path must be an existing regular non-symlink file")
        return p

    @staticmethod
    def _check_output(path: str | os.PathLike[str]) -> Path:
        p = Path(path)
        if p.exists() or p.is_symlink():
            raise CsvImportError("report output must not overwrite an existing path")
        if any(part.is_symlink() for part in p.parents):
            raise CsvImportError("report parent must not be a symlink")
        return p

    @staticmethod
    def _safe_output(path: str | os.PathLike[str]) -> Path:
        p = CsvIngestionService._check_output(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    # ------------------------------------------------------------------
    # Streaming read with incremental digest and size limit
    # ------------------------------------------------------------------
    @staticmethod
    def _read_stream(
        p: Path, spec: CsvImportSpec
    ) -> tuple[bytes, str, str, bool]:
        """Read the file once, incrementally.

        Returns (raw_bytes, sha256_hex, decode_error_detail, too_large).
        The digest is computed incrementally; raw_bytes is kept only for
        the decode step of this local prototype (documented limit).
        """
        hasher = hashlib.sha256()
        chunks: list[bytes] = []
        total = 0
        too_large = False
        with p.open("rb") as fh:
            while True:
                chunk = fh.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                hasher.update(chunk)
                if spec.max_bytes is not None and total > spec.max_bytes:
                    too_large = True
                    break
                chunks.append(chunk)
        return b"".join(chunks), hasher.hexdigest(), "", too_large

    @staticmethod
    def _final_digest(p: Path) -> str:
        hasher = hashlib.sha256()
        with p.open("rb") as fh:
            while chunk := fh.read(1024 * 1024):
                hasher.update(chunk)
        return hasher.hexdigest()

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------
    def import_file(
        self,
        path: str | os.PathLike[str],
        spec: CsvImportSpec,
        *,
        owner_id: str = "synthetic-csv-owner",
        dataset_schema: ScientificDatasetSchema | None = None,
    ) -> ImportResult:
        self.validate_spec(spec)
        if dataset_schema is not None:
            self.validate_schema_binding(spec, dataset_schema)
        p = self._safe_input(path)
        raw, h0, _, too_large = self._read_stream(p, spec)
        anomalies: list[Anomaly] = []
        records: list[dict[str, Any]] = []
        total_rows = 0
        rejected_rows = 0

        if too_large:
            anomalies.append(Anomaly("FILE_TOO_LARGE", "FAIL", detail=f"max_bytes={spec.max_bytes} exceeded"))
            return self._finish(p, h0, h0, records, anomalies, spec, owner_id, total_rows, rejected_rows)

        try:
            text = raw.decode(spec.encoding)
        except UnicodeDecodeError:
            h1 = self._final_digest(p)
            anomalies.append(Anomaly("ENCODING_INVALID", "FAIL", detail="CSV encoding is invalid"))
            return self._finish(p, h0, h1, records, anomalies, spec, owner_id, 0, 0)

        # BOM handling: strip a leading U+FEFF produced by utf-8-sig style
        # files decoded as utf-8, and document it in metadata.
        bom_stripped = text.startswith("\ufeff")
        if bom_stripped:
            text = text.lstrip("\ufeff")

        if not text.splitlines():
            return self._finish(p, h0, h0, [], [Anomaly("CSV_EMPTY", "FAIL")], spec, owner_id, 0, 0, bom_stripped=bom_stripped)

        try:
            matrix = list(csv.reader(io.StringIO(text), delimiter=spec.delimiter))
        except csv.Error:
            anomalies.append(Anomaly("CSV_PARSE_ERROR", "FAIL"))
            matrix = []

        headers = matrix[0] if matrix else []
        structural = False
        if not headers:
            anomalies.append(Anomaly("HEADER_EMPTY", "FAIL"))
            structural = True
        if any(not h.strip() for h in headers):
            anomalies.append(Anomaly("HEADER_EMPTY", "FAIL"))
            structural = True
        # Header rule (explicit): headers are compared after stripping
        # surrounding whitespace; duplicates are detected on stripped names.
        stripped_headers = [h.strip() for h in headers]
        if len(set(stripped_headers)) != len(stripped_headers):
            anomalies.append(Anomaly("HEADER_DUPLICATE", "FAIL"))
            structural = True
        wanted = {col.source: col for col in spec.columns}
        if any(col.source not in stripped_headers for col in spec.columns):
            anomalies.append(Anomaly("SPEC_COLUMN_MISSING", "FAIL"))
            structural = True
        # The reference column is expected when a comparison is requested.
        reference_source = f"reference_{spec.reference_column}" if spec.reference_column else None
        unexpected = [
            h for h in stripped_headers
            if h not in wanted and h != reference_source
        ]
        if unexpected and not spec.allow_extra_columns:
            anomalies.extend(Anomaly("EXTRA_COLUMN", "FAIL", column=h) for h in unexpected)
            structural = True

        if not structural:
            total_rows, rejected_rows = self._process_rows(
                matrix, headers, stripped_headers, spec, wanted, records, anomalies
            )
            if dataset_schema is not None:
                schema_valid_records: list[dict[str, Any]] = []
                for record in records:
                    validation = dataset_schema.validate_observation(record["mapped"])
                    if validation.valid:
                        schema_valid_records.append(record)
                        continue
                    for issue in validation.issues:
                        anomalies.append(Anomaly(
                            f"SCIENTIFIC_SCHEMA_{issue.code}", "FAIL", int(record["row"]),
                            issue.variable, issue.message,
                        ))
                records[:] = schema_valid_records
        else:
            # Structural errors prevent reliable interpretation: count data
            # rows for transparency but accept none.
            total_rows = sum(1 for row in matrix[1:] if row)
            rejected_rows = total_rows

        h1 = self._final_digest(p)
        if h0 != h1:
            anomalies.append(Anomaly("SOURCE_CHANGED_DURING_READ", "INCONCLUSIVE"))

        comp_pass, comp_fail, comp_na = self._apply_comparison(records, stripped_headers, spec, anomalies)
        return self._finish(
            p, h0, h1, records, anomalies, spec, owner_id, total_rows, rejected_rows,
            bom_stripped=bom_stripped,
            comparison_counts=(comp_pass, comp_fail, comp_na),
        )

    def _process_rows(
        self,
        matrix: list[list[str]],
        headers: list[str],
        stripped_headers: list[str],
        spec: CsvImportSpec,
        wanted: dict[str, ColumnSpec],
        records: list[dict[str, Any]],
        anomalies: list[Anomaly],
    ) -> tuple[int, int]:
        total = 0
        rejected = 0
        for row_no, values in enumerate(matrix[1:], 2):
            if not values or all(v == "" for v in values):
                # Blank lines are ignored entirely (not counted, not rejected).
                continue
            total += 1
            if spec.max_rows is not None and total > spec.max_rows:
                anomalies.append(Anomaly("FILE_TOO_LARGE", "FAIL", row_no, detail=f"max_rows={spec.max_rows} exceeded"))
                rejected += 1
                continue
            if len(values) < len(headers):
                anomalies.append(Anomaly("ROW_TOO_SHORT", "FAIL", row_no))
                rejected += 1
                continue
            if len(values) > len(headers):
                anomalies.append(Anomaly("ROW_TOO_LONG", "FAIL", row_no))
                rejected += 1
                continue

            raw = {stripped_headers[i]: values[i] for i in range(len(headers))}
            mapped: dict[str, Any] = {}
            normalized: dict[str, Any] = {}
            row_bad = False
            for source, col in wanted.items():
                value = raw.get(source, "")
                if value == "" and col.required:
                    anomalies.append(Anomaly("REQUIRED_VALUE_MISSING", "FAIL", row_no, source))
                    row_bad = True
                    continue
                if value == "" and not col.required:
                    # Optional empty field: absent, not a type error.
                    continue
                mapped[col.target] = value
                try:
                    parsed = self._parse(value, col.value_type)
                except _NonFiniteNumber:
                    anomalies.append(Anomaly("NON_FINITE_NUMBER", "FAIL", row_no, source))
                    row_bad = True
                    continue
                except ValueError:
                    anomalies.append(Anomaly("TYPE_INVALID", "FAIL", row_no, source))
                    row_bad = True
                    continue
                normalized[col.target] = parsed
                if col.unit is not None and col.value_type in {"number", "integer"} and col.unit_policy == "declared_only":
                    normalized[f"{col.target}__declared_unit"] = col.unit
                    normalized[f"{col.target}__unit_conversion"] = "NOT_PERFORMED"
                elif col.unit is not None and col.value_type in {"number", "integer"}:
                    unit_name, transform, transform_id = UNIT_NORMALIZERS[(col.target, col.unit)]
                    normalized[f"{col.target}__normalized"] = transform(float(parsed))
                    normalized[f"{col.target}__unit"] = unit_name
                    normalized[f"{col.target}__transform"] = transform_id
            try:
                timestamp_target = next(c.target for c in spec.columns if c.source == spec.timestamp.column)
                normalized["observed_at"] = self._timestamp(
                    mapped.get(timestamp_target), spec.timestamp.historical_naive
                )
            except ValueError as exc:
                anomalies.append(Anomaly("TIMESTAMP_INVALID", "FAIL", row_no, spec.timestamp.column, str(exc)))
                row_bad = True
            if row_bad:
                rejected += 1
                continue
            records.append({"row": row_no, "raw": raw, "mapped": mapped, "normalized": normalized})
        return total, rejected

    # ------------------------------------------------------------------
    # Comparison in a common unit (Lot 2)
    # ------------------------------------------------------------------
    @staticmethod
    def _apply_comparison(
        records: list[dict[str, Any]],
        stripped_headers: list[str],
        spec: CsvImportSpec,
        anomalies: list[Anomaly],
    ) -> tuple[int, int, int]:
        """Compare in the normalized unit of reference_column.

        measured  -> normalized unit via the column transform
        reference -> converted from reference_unit to the normalized unit
        tolerance -> converted from tolerance_unit to the normalized unit
        Returns (pass_count, fail_count, not_applicable_count).
        """
        if spec.reference_column is None:
            anomalies.append(Anomaly("COMPARISON", "NOT_APPLICABLE", detail="No reference+tolerance supplied"))
            return 0, 0, 0
        # validate_spec guarantees all four fields; keep a defensive guard.
        if spec.tolerance is None or spec.reference_unit is None or spec.tolerance_unit is None:
            anomalies.append(Anomaly("REFERENCE_MISSING", "NOT_APPLICABLE", detail="Complete comparison definition is required"))
            return 0, 0, len(records)
        reference_source = f"reference_{spec.reference_column}"
        if reference_source not in stripped_headers:
            anomalies.append(
                Anomaly("REFERENCE_MISSING", "NOT_APPLICABLE", column=reference_source, detail="Reference column is absent from CSV")
            )
            # No per-record comparison is produced; the file-level
            # NOT_APPLICABLE anomaly carries the information. Report
            # zero per-record NOT_APPLICABLE comparisons.
            return 0, 0, 0

        quantity = spec.reference_column
        norm_entry = _unit_entry(quantity, spec.reference_unit)
        assert norm_entry is not None
        normalized_unit = norm_entry[0]
        try:
            tolerance_common = _convert(float(spec.tolerance), quantity, spec.tolerance_unit, normalized_unit)
        except CsvImportError:
            anomalies.append(Anomaly("REFERENCE_MISSING", "NOT_APPLICABLE", detail="Tolerance unit is not convertible"))
            return 0, 0, len(records)

        n_pass = n_fail = n_na = 0
        for rec in records:
            try:
                actual_norm = float(rec["normalized"][f"{quantity}__normalized"])
                reference_raw = float(rec["raw"][reference_source])
                if not math.isfinite(actual_norm) or not math.isfinite(reference_raw):
                    raise ValueError
                reference_common = _convert(reference_raw, quantity, spec.reference_unit, normalized_unit)
            except (KeyError, TypeError, ValueError, CsvImportError):
                rec["comparison"] = {"status": "NOT_APPLICABLE", "reason": "reference value unavailable"}
                n_na += 1
                continue
            difference = abs(actual_norm - reference_common)
            status = "PASS" if difference <= tolerance_common else "FAIL"
            rec["comparison"] = {
                "status": status,
                "difference": difference,
                "unit": normalized_unit,
                "tolerance": tolerance_common,
                "measured_normalized": actual_norm,
                "reference_converted": reference_common,
            }
            if status == "PASS":
                n_pass += 1
            else:
                n_fail += 1
        return n_pass, n_fail, n_na

    # ------------------------------------------------------------------
    # Parsing helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _parse(value: str, value_type: str) -> Any:
        if value_type == "string":
            return value
        if value_type in {"number", "integer"}:
            # Reject Python-specific numeric literals (underscores) that
            # float()/int() would otherwise accept silently.
            if "_" in value:
                raise ValueError("numeric literal contains underscore")
            numeric = float(value)
            if not math.isfinite(numeric):
                raise _NonFiniteNumber
            if value_type == "number":
                return numeric
            # Strict integer: no decimal point, no exponent.
            text = value.strip()
            if any(c in text for c in ".eE"):
                raise ValueError("integer value is not an integer literal")
            return int(text)
        if value_type == "boolean":
            if value.lower() not in {"true", "false"}:
                raise ValueError
            return value.lower() == "true"
        raise ValueError

    @staticmethod
    def _timestamp(value: Any, historical: bool) -> str:
        if not isinstance(value, str) or not value or value.strip() != value:
            raise ValueError("timestamp must be a strict non-empty string")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("invalid ISO-8601 timestamp") from exc
        if parsed.tzinfo is None and not historical:
            raise ValueError("timestamp timezone is required")
        if historical and parsed.tzinfo is not None:
            raise ValueError("historical timestamp must remain naive")
        if historical and ("T" not in value and " " not in value):
            raise ValueError("historical timestamp must contain a date and a time")
        return value

    # ------------------------------------------------------------------
    # Finish: counts, status aggregation, receipt, report digest
    # ------------------------------------------------------------------
    def _finish(
        self,
        p: Path,
        h0: str,
        h1: str,
        records: list[dict[str, Any]],
        anomalies: list[Anomaly],
        spec: CsvImportSpec,
        owner_id: str,
        total_rows: int,
        rejected_rows: int,
        *,
        bom_stripped: bool = False,
        comparison_counts: tuple[int, int, int] = (0, 0, 0),
    ) -> ImportResult:
        comp_pass, comp_fail, comp_na = comparison_counts
        failed = any(a.status == "FAIL" for a in anomalies) or comp_fail > 0
        inconclusive = any(a.status == "INCONCLUSIVE" for a in anomalies)
        status = "FAIL" if failed else "INCONCLUSIVE" if inconclusive else "PASS"
        accepted = len(records)
        rejected = total_rows - accepted
        trace_id = f"csv:{uuid.uuid4()}"
        store = InMemoryAppendOnlyEventStore()
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        # Report digest over the canonical report body (without the digest
        # field itself). Computed before the receipt is built so it can be
        # embedded in the completion event.
        report_body = self._report_body(
            contract_version=CONTRACT_VERSION,
            status=status,
            h0=h0,
            h1=h1,
            total_rows=total_rows,
            accepted=accepted,
            rejected=rejected,
            records=records,
            anomalies=anomalies,
            trace_id=trace_id,
            comparison_counts=comparison_counts,
            bom_stripped=bom_stripped,
        )
        report_sha256 = hashlib.sha256(canonical_v1_bytes(report_body)).hexdigest()

        payload = {
            "source_sha256_initial": h0,
            "source_sha256_final": h1,
            "row_count": total_rows,
            "accepted_count": accepted,
            "rejected_count": rejected,
            "status": status,
            "contract_version": CONTRACT_VERSION,
            "report_sha256": report_sha256,
            "comparison_pass_count": comp_pass,
            "comparison_fail_count": comp_fail,
            "comparison_not_applicable_count": comp_na,
        }
        store.append(trace_id, owner_id, "csv_import_started", {"source_name": p.name, "source_size": p.stat().st_size, "contract_version": CONTRACT_VERSION}, now)
        store.append(trace_id, owner_id, "csv_import_completed", payload, now)
        events = tuple(store.events(trace_id, owner_id))
        receipt = ImportReceipt(
            trace_id, CONTRACT_VERSION, status, h0, h1, events, tuple(anomalies),
            report_sha256=report_sha256, row_count=total_rows,
            accepted_count=accepted, rejected_count=rejected,
        )
        return ImportResult(
            CONTRACT_VERSION, status, str(p), h0, h1, total_rows, accepted,
            tuple(records), tuple(anomalies), receipt,
            rejected_count=rejected,
            comparison_pass_count=comp_pass,
            comparison_fail_count=comp_fail,
            comparison_not_applicable_count=comp_na,
            report_sha256=report_sha256,
            metadata={"bom_stripped": bom_stripped} if bom_stripped else {},
        )

    @staticmethod
    def _report_body(
        *,
        contract_version: str,
        status: str,
        h0: str,
        h1: str,
        total_rows: int,
        accepted: int,
        rejected: int,
        records: list[dict[str, Any]] | tuple[dict[str, Any], ...],
        anomalies: list[Anomaly] | tuple[Anomaly, ...],
        trace_id: str,
        comparison_counts: tuple[int, int, int],
        bom_stripped: bool = False,
    ) -> dict[str, Any]:
        comp_pass, comp_fail, comp_na = comparison_counts
        return {
            "contract_version": contract_version,
            "status": status,
            "source_sha256_initial": h0,
            "source_sha256_final": h1,
            "row_count": total_rows,
            "accepted_count": accepted,
            "rejected_count": rejected,
            "comparison_pass_count": comp_pass,
            "comparison_fail_count": comp_fail,
            "comparison_not_applicable_count": comp_na,
            "bom_stripped": bom_stripped,
            "records": list(records),
            "anomalies": [asdict(a) for a in anomalies],
            "receipt": {"trace_id": trace_id, "status": status},
        }

    # ------------------------------------------------------------------
    # Reports: generation, atomic write, independent verification
    # ------------------------------------------------------------------
    @staticmethod
    def json_report(result: ImportResult) -> str:
        body = CsvIngestionService._report_body(
            contract_version=result.contract_version,
            status=result.status,
            h0=result.source_sha256_initial,
            h1=result.source_sha256_final,
            total_rows=result.row_count,
            accepted=result.accepted_count,
            rejected=result.rejected_count,
            records=result.records,
            anomalies=result.anomalies,
            trace_id=result.receipt.trace_id,
            comparison_counts=(
                result.comparison_pass_count,
                result.comparison_fail_count,
                result.comparison_not_applicable_count,
            ),
            bom_stripped=bool(result.metadata.get("bom_stripped", False)),
        )
        body["receipt"]["verifiable"] = result.receipt.verify()
        body["report_sha256"] = result.report_sha256
        return canonical_v1_bytes(body).decode("utf-8")

    @staticmethod
    def markdown_report(result: ImportResult) -> str:
        lines = [
            f"# CSV import report ({result.contract_version})",
            "",
            f"- Status: `{result.status}`",
            f"- Rows: `{result.row_count}` (accepted `{result.accepted_count}`, rejected `{result.rejected_count}`)",
            f"- Comparisons: PASS `{result.comparison_pass_count}`, FAIL `{result.comparison_fail_count}`, NOT_APPLICABLE `{result.comparison_not_applicable_count}`",
            f"- SHA-256 initial: `{result.source_sha256_initial}`",
            f"- SHA-256 final: `{result.source_sha256_final}`",
            f"- Report SHA-256: `{result.report_sha256}`",
            f"- Receipt: `{result.receipt.trace_id}` (verifiable: `{result.receipt.verify()}`)",
            "",
            "## Anomalies",
        ]
        lines += [f"- `{a.status}` `{a.code}`" + (f" row {a.row}" if a.row else "") + (f": {a.detail}" if a.detail else "") for a in result.anomalies] or ["- None"]
        return "\n".join(lines) + "\n"

    @staticmethod
    def verify_report(report_json: str | bytes) -> dict[str, Any]:
        """Independent verification of a generated JSON report.

        Recomputes the report digest from the report content and compares
        it with the published report_sha256. Also cross-checks internal
        consistency (counts vs records, comparison counts, receipt status).
        This verifies integrity (SHA-256), not authenticity: anyone can
        recompute a digest. Authenticity would require a signature.
        Returns a dict with boolean checks and an overall ``valid`` flag.
        Never raises on malformed input.
        """
        checks: dict[str, bool] = {}
        try:
            text = report_json.decode("utf-8") if isinstance(report_json, (bytes, bytearray)) else report_json
            body = json.loads(text)
        except Exception:
            return {"valid": False, "checks": {"parse": False}}
        checks["parse"] = isinstance(body, dict)
        if not checks["parse"]:
            return {"valid": False, "checks": checks}

        published = body.get("report_sha256")
        checks["report_sha256_present"] = isinstance(published, str) and len(published) == 64
        # Rebuild the digest body exactly as generated (receipt without
        # the 'verifiable' helper flag, which is derived at render time).
        try:
            receipt_in = body.get("receipt", {}) if isinstance(body.get("receipt"), dict) else {}
            digest_body = {
                "contract_version": body.get("contract_version"),
                "status": body.get("status"),
                "source_sha256_initial": body.get("source_sha256_initial"),
                "source_sha256_final": body.get("source_sha256_final"),
                "row_count": body.get("row_count"),
                "accepted_count": body.get("accepted_count"),
                "rejected_count": body.get("rejected_count"),
                "comparison_pass_count": body.get("comparison_pass_count"),
                "comparison_fail_count": body.get("comparison_fail_count"),
                "comparison_not_applicable_count": body.get("comparison_not_applicable_count"),
                "bom_stripped": body.get("bom_stripped", False),
                "records": body.get("records"),
                "anomalies": body.get("anomalies"),
                "receipt": {"trace_id": receipt_in.get("trace_id"), "status": receipt_in.get("status")},
            }
            recomputed = hashlib.sha256(canonical_v1_bytes(digest_body)).hexdigest()
            checks["report_sha256_matches"] = recomputed == published
        except Exception:
            checks["report_sha256_matches"] = False

        records = body.get("records") if isinstance(body.get("records"), list) else []
        checks["accepted_count_matches_records"] = body.get("accepted_count") == len(records)
        checks["rejected_count_consistent"] = (
            isinstance(body.get("row_count"), int)
            and isinstance(body.get("accepted_count"), int)
            and isinstance(body.get("rejected_count"), int)
            and body.get("row_count") - body.get("accepted_count") == body.get("rejected_count")
        )
        comp = [r.get("comparison", {}).get("status") for r in records if isinstance(r, dict) and isinstance(r.get("comparison"), dict)]
        checks["comparison_counts_match"] = (
            body.get("comparison_pass_count", 0) == comp.count("PASS")
            and body.get("comparison_fail_count", 0) == comp.count("FAIL")
            and body.get("comparison_not_applicable_count", 0) == comp.count("NOT_APPLICABLE")
        )
        anomalies = body.get("anomalies") if isinstance(body.get("anomalies"), list) else []
        has_fail_anomaly = any(isinstance(a, dict) and a.get("status") == "FAIL" for a in anomalies)
        has_inconclusive = any(isinstance(a, dict) and a.get("status") == "INCONCLUSIVE" for a in anomalies)
        expected_status = "FAIL" if (has_fail_anomaly or body.get("comparison_fail_count", 0) > 0) else "INCONCLUSIVE" if has_inconclusive else "PASS"
        checks["status_consistent"] = body.get("status") == expected_status
        checks["source_hashes_consistent"] = body.get("source_sha256_initial") == body.get("source_sha256_final") or expected_status in {"INCONCLUSIVE", "FAIL"}
        checks["valid"] = all(checks.values())
        return {"valid": checks["valid"], "checks": checks, "recomputed_report_sha256": recomputed if checks.get("report_sha256_matches") is not None else None}

    def write_reports(self, result, json_path, markdown_path) -> None:
        """Write both reports atomically as a pair.

        Both targets are validated first; content is written to temporary
        files in the same directories and then renamed. If any step fails,
        no report file is left behind (best effort cleanup).
        """
        json_target = self._check_output(json_path)
        md_target = self._check_output(markdown_path)
        json_target.parent.mkdir(parents=True, exist_ok=True)
        md_target.parent.mkdir(parents=True, exist_ok=True)
        json_text = self.json_report(result)
        md_text = self.markdown_report(result)

        tmp_json: Path | None = None
        tmp_md: Path | None = None
        placed: list[Path] = []
        try:
            fd, name = tempfile.mkstemp(dir=str(json_target.parent), prefix=json_target.name + ".", suffix=".tmp")
            tmp_json = Path(name)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json_text)
            fd, name = tempfile.mkstemp(dir=str(md_target.parent), prefix=md_target.name + ".", suffix=".tmp")
            tmp_md = Path(name)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(md_text)
            # Re-check targets immediately before placement.
            self._check_output(json_target)
            self._check_output(md_target)
            os.replace(tmp_json, json_target)
            placed.append(json_target)
            tmp_json = None
            os.replace(tmp_md, md_target)
            placed.append(md_target)
            tmp_md = None
        except BaseException:
            for p in placed:
                try:
                    p.unlink()
                except OSError:
                    pass
            for t in (tmp_json, tmp_md):
                if t is not None:
                    try:
                        t.unlink()
                    except OSError:
                        pass
            raise
