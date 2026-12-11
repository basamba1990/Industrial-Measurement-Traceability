from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ModelResult:
    run_id: str
    model_version: str
    output: dict[str, Any]
    consumed_input_sha256: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class TraceReceipt:
    trace_id: str
    status: str
    verification_classification: str
    measurement: dict[str, Any]
    model_version: str | None
    run_id: str | None
    output: dict[str, Any] | None
    input_sha256: str | None
    consumed_input_sha256: str | None
    output_sha256: str | None
    event_chain_valid: bool
    evidence_events: tuple[dict[str, Any], ...]
    missing_evidence: tuple[str, ...]
