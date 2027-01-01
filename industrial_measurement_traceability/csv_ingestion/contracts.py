from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CONTRACT_VERSION = "imt-csv-import.v1"
STATUS_VALUES = frozenset({"PASS", "FAIL", "INCONCLUSIVE", "NOT_APPLICABLE"})

# Global aggregation rule (documented in docs/CSV_INGESTION_P0.md):
#   FAIL         if any FAIL anomaly exists, or any per-record comparison is FAIL
#   INCONCLUSIVE else if any INCONCLUSIVE anomaly exists
#   PASS         otherwise
# NOT_APPLICABLE never changes the global status by itself.


@dataclass(frozen=True)
class ColumnSpec:
    source: str
    target: str
    required: bool = True
    value_type: str = "string"
    unit: str | None = None
    # "normalize" preserves the current UNIT_NORMALIZERS behavior. The
    # opt-in "declared_only" mode records the stated unit without conversion.
    unit_policy: str = "normalize"


@dataclass(frozen=True)
class TimestampSpec:
    column: str
    historical_naive: bool = False
    output_format: str = "preserve"


@dataclass(frozen=True)
class CsvImportSpec:
    version: str
    columns: tuple[ColumnSpec, ...]
    timestamp: TimestampSpec
    delimiter: str = ","
    encoding: str = "utf-8"
    reference_column: str | None = None
    tolerance: float | None = None
    allow_extra_columns: bool = False
    # Explicit comparison units (Lot 2). When a comparison is requested,
    # reference_column, tolerance, reference_unit and tolerance_unit must
    # all be supplied together; no unit is ever invented. The measured
    # value is converted to the normalized unit of reference_column, the
    # reference value is converted from reference_unit to that same unit,
    # and tolerance is converted from tolerance_unit to that same unit.
    reference_unit: str | None = None
    tolerance_unit: str | None = None
    # Resource limits (Lot 4). None means no explicit limit.
    max_bytes: int | None = None
    max_rows: int | None = None


@dataclass(frozen=True)
class Anomaly:
    code: str
    status: str
    row: int | None = None
    column: str | None = None
    detail: str = ""

    def __post_init__(self) -> None:
        if self.status not in STATUS_VALUES:
            raise ValueError("unsupported anomaly status")


@dataclass(frozen=True)
class ImportReceipt:
    """Import TraceReceipt: the evidence chain is independently verifiable.

    verify() checks the hash chain and source-hash consistency only. It
    does not authenticate the author (SHA-256 is not a signature) and it
    does not make the evidence immutable; see docs/CSV_INGESTION_P0.md.
    """

    trace_id: str
    contract_version: str
    status: str
    source_sha256_initial: str
    source_sha256_final: str
    event_chain: tuple[dict[str, Any], ...]
    anomalies: tuple[Anomaly, ...] = ()
    report_sha256: str | None = None
    row_count: int | None = None
    accepted_count: int | None = None
    rejected_count: int | None = None

    def verify(self) -> bool:
        from industrial_measurement_traceability.core.service import verify_event_chain

        return verify_event_chain(list(self.event_chain)) and self.source_sha256_initial == self.source_sha256_final

    @property
    def trace_receipt(self):
        """Return the existing kernel TraceReceipt shape for API consumers."""
        from industrial_measurement_traceability.models.contracts import TraceReceipt

        return TraceReceipt(
            trace_id=self.trace_id,
            status=self.status,
            verification_classification="PARTIALLY_IMPLEMENTED" if self.verify() else "INCONCLUSIVE",
            measurement={
                "source_sha256_initial": self.source_sha256_initial,
                "source_sha256_final": self.source_sha256_final,
                "contract_version": self.contract_version,
                "report_sha256": self.report_sha256,
                "row_count": self.row_count,
                "accepted_count": self.accepted_count,
                "rejected_count": self.rejected_count,
            },
            measurement_received=None,
            measurement_validated=None,
            measurement_rejected=(),
            transmitted_input=None,
            consumed_input=None,
            recorded_output=None,
            run_id_consistent=False,
            model_version=None,
            run_id=None,
            output=None,
            input_sha256=None,
            consumed_input_sha256=None,
            output_sha256=None,
            event_chain_valid=self.verify(),
            evidence_events=self.event_chain,
            missing_evidence=(),
            inconclusive_reasons=(),
        )


@dataclass(frozen=True)
class ImportResult:
    contract_version: str
    status: str
    source_path: str
    source_sha256_initial: str
    source_sha256_final: str
    # row_count = data rows read (header excluded, blank lines excluded).
    # accepted_count = rows kept in records. rejected_count = row_count - accepted_count.
    row_count: int
    accepted_count: int
    records: tuple[dict[str, Any], ...]
    anomalies: tuple[Anomaly, ...]
    receipt: ImportReceipt
    report_json: str | None = None
    report_markdown: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    rejected_count: int = 0
    comparison_pass_count: int = 0
    comparison_fail_count: int = 0
    comparison_not_applicable_count: int = 0
    report_sha256: str | None = None
