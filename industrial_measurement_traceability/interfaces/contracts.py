from __future__ import annotations

from typing import Any, Protocol

from industrial_measurement_traceability.models.contracts import ModelResult


class EventStore(Protocol):
    def append(self, trace_id: str, owner_id: str, event_type: str,
               payload: dict[str, Any], occurred_at: str) -> dict[str, Any]: ...

    def events(self, trace_id: str, owner_id: str) -> list[dict[str, Any]]: ...

    def find_measurement(self, source_id: str, measurement_id: str) -> str | None: ...


class ModelRunner(Protocol):
    model_version: str

    def run(self, run_id: str, canonical_input: bytes,
            parameters: dict[str, Any]) -> ModelResult: ...
