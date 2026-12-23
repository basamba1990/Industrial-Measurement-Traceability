from __future__ import annotations

import csv, hashlib, io, json, math, os, uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from industrial_measurement_traceability.core.service import UNIT_NORMALIZERS, InMemoryAppendOnlyEventStore
from industrial_measurement_traceability.core.contract_v1 import canonical_v1_bytes
from .contracts import Anomaly, CsvImportSpec, ImportReceipt, ImportResult, CONTRACT_VERSION


class CsvImportError(ValueError):
    pass


class _NonFiniteNumber(ValueError):
    pass


class CsvIngestionService:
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
        if (spec.reference_column is None) != (spec.tolerance is None):
            raise CsvImportError("reference and tolerance must be supplied together")
        if spec.tolerance is not None and (
            isinstance(spec.tolerance, bool)
            or not math.isfinite(spec.tolerance)
            or spec.tolerance < 0
        ):
            raise CsvImportError("tolerance must be finite and non-negative")
        types = {"string", "number", "integer", "boolean"}
        for col in spec.columns:
            if col.value_type not in types:
                raise CsvImportError(f"unsupported value type for {col.source}")
            if col.unit is not None and not any(
                q == col.target and u == col.unit for (q, u) in UNIT_NORMALIZERS
            ):
                raise CsvImportError(f"unit is not explicit/supported for quantity {col.target!r}")

    @staticmethod
    def _safe_input(path: str | os.PathLike[str]) -> Path:
        p = Path(path)
        if not p.is_file() or p.is_symlink() or any(part.is_symlink() for part in p.parents):
            raise CsvImportError("CSV path must be an existing regular non-symlink file")
        return p

    @staticmethod
    def _safe_output(path: str | os.PathLike[str]) -> Path:
        p = Path(path)
        if p.exists() or p.is_symlink():
            raise CsvImportError("report output must not overwrite an existing path")
        if any(part.is_symlink() for part in p.parents):
            raise CsvImportError("report parent must not be a symlink")
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    @staticmethod
    def _digest(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def import_file(
        self,
        path: str | os.PathLike[str],
        spec: CsvImportSpec,
        *,
        owner_id: str = "synthetic-csv-owner",
    ) -> ImportResult:
        self.validate_spec(spec)
        p = self._safe_input(path)
        initial = p.read_bytes()
        h0 = self._digest(initial)
        anomalies: list[Anomaly] = []
        records: list[dict[str, Any]] = []
        try:
            text = initial.decode(spec.encoding)
        except UnicodeDecodeError:
            h1 = self._digest(p.read_bytes())
            return self._finish(
                p, h0, h1, [], [Anomaly("ENCODING_INVALID", "FAIL", detail="CSV encoding is invalid")], spec, owner_id
            )
        if not text.splitlines():
            return self._finish(p, h0, h0, [], [Anomaly("CSV_EMPTY", "FAIL")], spec, owner_id)
        try:
            matrix = list(csv.reader(io.StringIO(text), delimiter=spec.delimiter))
        except csv.Error:
            matrix = []
            anomalies.append(Anomaly("CSV_PARSE_ERROR", "FAIL"))
        headers = matrix[0] if matrix else []
        if not headers:
            anomalies.append(Anomaly("HEADER_EMPTY", "FAIL"))
        if any(not h.strip() for h in headers):
            anomalies.append(Anomaly("HEADER_EMPTY", "FAIL"))
        if len(set(headers)) != len(headers):
            anomalies.append(Anomaly("HEADER_DUPLICATE", "FAIL"))
        wanted = {col.source: col for col in spec.columns}
        if any(col.source not in headers for col in spec.columns):
            anomalies.append(Anomaly("SPEC_COLUMN_MISSING", "FAIL"))
        unexpected = [header for header in headers if header not in wanted]
        if unexpected and not spec.allow_extra_columns:
            anomalies.extend(Anomaly("EXTRA_COLUMN", "FAIL", column=header) for header in unexpected)

        for row_no, values in enumerate(matrix[1:], 2):
            if len(values) < len(headers):
                anomalies.append(Anomaly("ROW_TOO_SHORT", "FAIL", row_no))
            elif len(values) > len(headers):
                anomalies.append(Anomaly("ROW_TOO_LONG", "FAIL", row_no))
        if not any(a.status == "FAIL" for a in anomalies):
            for row_no, values in enumerate(matrix[1:], 2):
                raw = dict(zip(headers, values))
                mapped: dict[str, Any] = {}
                normalized: dict[str, Any] = {}
                row_bad = False
                for source, col in wanted.items():
                    value = raw.get(source, "")
                    if value == "" and col.required:
                        anomalies.append(Anomaly("REQUIRED_VALUE_MISSING", "FAIL", row_no, source))
                        row_bad = True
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
                    if col.unit is not None and col.value_type in {"number", "integer"}:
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
                if not row_bad:
                    # raw deliberately contains every CSV column, including allowed extras.
                    records.append({"row": row_no, "raw": raw, "mapped": mapped, "normalized": normalized})

        h1 = self._digest(p.read_bytes())
        if h0 != h1:
            anomalies.append(Anomaly("SOURCE_CHANGED_DURING_READ", "INCONCLUSIVE"))
        self._apply_comparison(records, headers, spec, anomalies)
        return self._finish(p, h0, h1, records, anomalies, spec, owner_id)

    @staticmethod
    def _apply_comparison(
        records: list[dict[str, Any]], headers: list[str], spec: CsvImportSpec, anomalies: list[Anomaly]
    ) -> None:
        if spec.reference_column is None:
            anomalies.append(Anomaly("COMPARISON", "NOT_APPLICABLE", detail="No reference+tolerance supplied"))
            return
        if spec.tolerance is None or not math.isfinite(spec.tolerance):
            anomalies.append(Anomaly("REFERENCE_MISSING", "NOT_APPLICABLE", detail="Complete tolerance is required"))
            return
        reference_source = f"reference_{spec.reference_column}"
        if reference_source not in headers:
            anomalies.append(
                Anomaly("REFERENCE_MISSING", "NOT_APPLICABLE", column=reference_source, detail="Reference column is absent from CSV")
            )
            return
        for rec in records:
            try:
                actual = float(rec["normalized"][spec.reference_column])
                reference = float(rec["raw"][reference_source])
                if not math.isfinite(actual) or not math.isfinite(reference):
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                rec["comparison"] = {"status": "NOT_APPLICABLE", "reason": "reference value unavailable"}
                continue
            difference = abs(actual - reference)
            rec["comparison"] = {
                "status": "PASS" if difference <= spec.tolerance else "FAIL",
                "difference": difference,
            }

    @staticmethod
    def _parse(value: str, value_type: str) -> Any:
        if value_type == "string":
            return value
        if value_type in {"number", "integer"}:
            numeric = float(value)
            if not math.isfinite(numeric):
                raise _NonFiniteNumber
            return numeric if value_type == "number" else int(value)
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
        return value

    def _finish(self, p, h0, h1, records, anomalies, spec, owner_id) -> ImportResult:
        failed = any(a.status == "FAIL" for a in anomalies)
        inconclusive = any(a.status == "INCONCLUSIVE" for a in anomalies)
        status = "FAIL" if failed else "INCONCLUSIVE" if inconclusive else "PASS"
        trace_id = f"csv:{uuid.uuid4()}"
        store = InMemoryAppendOnlyEventStore()
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        payload = {"source_sha256_initial": h0, "source_sha256_final": h1, "row_count": len(records), "accepted_count": len(records), "status": status, "contract_version": CONTRACT_VERSION}
        store.append(trace_id, owner_id, "csv_import_started", {"source_name": p.name, "source_size": p.stat().st_size, "contract_version": CONTRACT_VERSION}, now)
        store.append(trace_id, owner_id, "csv_import_completed", payload, now)
        events = tuple(store.events(trace_id, owner_id))
        receipt = ImportReceipt(trace_id, CONTRACT_VERSION, status, h0, h1, events, tuple(anomalies))
        return ImportResult(CONTRACT_VERSION, status, str(p), h0, h1, len(records), len(records), tuple(records), tuple(anomalies), receipt)

    @staticmethod
    def json_report(result: ImportResult) -> str:
        body = {"contract_version": result.contract_version, "status": result.status, "source_sha256_initial": result.source_sha256_initial, "source_sha256_final": result.source_sha256_final, "row_count": result.row_count, "accepted_count": result.accepted_count, "records": result.records, "anomalies": [asdict(a) for a in result.anomalies], "receipt": {"trace_id": result.receipt.trace_id, "status": result.receipt.status, "verifiable": result.receipt.verify()}}
        return canonical_v1_bytes(body).decode("utf-8")

    @staticmethod
    def markdown_report(result: ImportResult) -> str:
        lines = [f"# CSV import report ({result.contract_version})", "", f"- Status: `{result.status}`", f"- Rows: `{result.row_count}` (accepted `{result.accepted_count}`)", f"- SHA-256 initial: `{result.source_sha256_initial}`", f"- SHA-256 final: `{result.source_sha256_final}`", f"- Receipt: `{result.receipt.trace_id}` (verifiable: `{result.receipt.verify()}`)", "", "## Anomalies"]
        lines += [f"- `{a.status}` `{a.code}`" + (f" row {a.row}" if a.row else "") + (f": {a.detail}" if a.detail else "") for a in result.anomalies] or ["- None"]
        return "\n".join(lines) + "\n"

    def write_reports(self, result, json_path, markdown_path) -> None:
        self._safe_output(json_path).write_text(self.json_report(result), encoding="utf-8")
        self._safe_output(markdown_path).write_text(self.markdown_report(result), encoding="utf-8")
