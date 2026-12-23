from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CONTRACT_VERSION = "imt-csv-import.v1"
STATUS_VALUES = frozenset({"PASS", "FAIL", "INCONCLUSIVE", "NOT_APPLICABLE"})

@dataclass(frozen=True)
class ColumnSpec:
    source: str
    target: str
    required: bool = True
    value_type: str = "string"
    unit: str | None = None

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
    """Import TraceReceipt: the evidence chain is independently verifiable."""
    trace_id: str
    contract_version: str
    status: str
    source_sha256_initial: str
    source_sha256_final: str
    event_chain: tuple[dict[str, Any], ...]
    anomalies: tuple[Anomaly, ...] = ()
    def verify(self) -> bool:
        from industrial_measurement_traceability.core.service import verify_event_chain
        return verify_event_chain(list(self.event_chain)) and self.source_sha256_initial == self.source_sha256_final

    @property
    def trace_receipt(self):
        """Return the existing kernel TraceReceipt shape for API consumers."""
        from industrial_measurement_traceability.models.contracts import TraceReceipt
        return TraceReceipt(
            trace_id=self.trace_id, status=self.status,
            verification_classification="PARTIALLY_IMPLEMENTED" if self.verify() else "INCONCLUSIVE",
            measurement={"source_sha256_initial": self.source_sha256_initial,
                         "source_sha256_final": self.source_sha256_final,
                         "contract_version": self.contract_version},
            measurement_received=None, measurement_validated=None,
            measurement_rejected=(), transmitted_input=None, consumed_input=None,
            recorded_output=None, run_id_consistent=False, model_version=None,
            run_id=None, output=None, input_sha256=None, consumed_input_sha256=None,
            output_sha256=None, event_chain_valid=self.verify(),
            evidence_events=self.event_chain,
            missing_evidence=(), inconclusive_reasons=(),
        )

@dataclass(frozen=True)
class ImportResult:
    contract_version: str
    status: str
    source_path: str
    source_sha256_initial: str
    source_sha256_final: str
    row_count: int
    accepted_count: int
    records: tuple[dict[str, Any], ...]
    anomalies: tuple[Anomaly, ...]
    receipt: ImportReceipt
    report_json: str | None = None
    report_markdown: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
