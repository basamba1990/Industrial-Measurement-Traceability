from __future__ import annotations

from typing import Any, Protocol

from industrial_measurement_traceability.models.contracts import ModelResult


class EventStore(Protocol):
    def append(self, trace_id: str, owner_id: str, event_type: str,
               payload: dict[str, Any], occurred_at: str) -> dict[str, Any]: ...

    def events(self, trace_id: str, owner_id: str) -> list[dict[str, Any]]: ...

    def find_measurement(self, source_id: str, measurement_id: str) -> bool: ...


class MeasurementRepository(Protocol):
    def measurement(self, trace_id: str) -> dict[str, Any] | None: ...


class TraceEventRepository(Protocol):
    def events(self, trace_id: str) -> list[dict[str, Any]]: ...
    def add_event(self, trace_id: str, event_type: str,
                  payload: dict[str, Any]) -> dict[str, Any]: ...


class ExecutionRepository(Protocol):
    def execution(self, execution_id: str) -> dict[str, Any] | None: ...


class ReceiptRepository(Protocol):
    def receipt_row(self, receipt_id: str) -> Any | None: ...
    def verify_receipt(self, receipt_id: str) -> dict[str, Any] | None: ...


class IdempotencyRepository(Protocol):
    def get(self, idempotency_key: str) -> Any | None: ...
    def claim(self, idempotency_key: str, content_hash: str, trace_id: str,
              request_envelope: dict[str, Any], raw_payload: dict[str, Any],
              normalized: dict[str, Any]) -> tuple[bool, Any]: ...
    def update_request(self, idempotency_key: str, status: str,
                       result: dict[str, Any], execution_id: str | None = None,
                       receipt_id: str | None = None) -> None: ...
    def request_envelope(self, idempotency_key: str) -> dict[str, Any] | None: ...
    def decode(self, row: Any) -> dict[str, Any]: ...
    def persist_completed(self, idempotency_key: str, result: dict[str, Any],
                          raw_payload: dict[str, Any], execution_id: str,
                          receipt_id: str) -> None: ...


class IMTStorage(MeasurementRepository, TraceEventRepository, ExecutionRepository,
                 ReceiptRepository, IdempotencyRepository, Protocol):
    """Complete storage contract consumed by the HTTP orchestration service."""

    def add_event(self, trace_id: str, event_type: str,
                  payload: dict[str, Any]) -> dict[str, Any]: ...


class ModelRunner(Protocol):
    model_version: str

    def run(self, run_id: str, canonical_input: bytes,
            parameters: dict[str, Any]) -> ModelResult: ...
