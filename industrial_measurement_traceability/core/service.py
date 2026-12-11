from __future__ import annotations

import copy
import math
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from industrial_measurement_traceability.integrity.canonical import canonical_bytes, sha256_bytes, sha256_hex
from industrial_measurement_traceability.interfaces.contracts import EventStore, ModelRunner
from industrial_measurement_traceability.models.contracts import TraceReceipt
from .errors import (
    DelayedMeasurement, DuplicateMeasurement, EventChainInvalid,
    InvalidMeasurement, MissingMeasurement, ModelEvidenceMismatch,
    ModelExecutionFailed, RunnerUnavailable, StaleMeasurement, TraceError,
)

UNIT_NORMALIZERS: dict[tuple[str, str], tuple[str, Callable[[float], float], str]] = {
    ("pressure", "Pa"): ("Pa", lambda x: x, "identity"),
    ("pressure", "kPa"): ("Pa", lambda x: x * 1000.0, "kPa_to_Pa_v1"),
    ("pressure", "bar"): ("Pa", lambda x: x * 100000.0, "bar_to_Pa_v1"),
    ("temperature", "K"): ("K", lambda x: x, "identity"),
    ("temperature", "degC"): ("K", lambda x: x + 273.15, "degC_to_K_v1"),
    ("mass_flow", "kg/s"): ("kg/s", lambda x: x, "identity"),
    ("velocity", "m/s"): ("m/s", lambda x: x, "identity"),
}


def parse_time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise InvalidMeasurement(f"{field} must be an ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise InvalidMeasurement(f"{field} is not valid ISO-8601.") from exc
    if parsed.tzinfo is None:
        raise InvalidMeasurement(f"{field} must include a timezone.")
    return parsed.astimezone(timezone.utc)


class InMemoryAppendOnlyEventStore:
    """Synthetic/test store; it is not immutable production persistence."""

    def __init__(self) -> None:
        self._events: dict[str, list[dict[str, Any]]] = {}
        self._owners: dict[str, str] = {}

    def append(self, trace_id: str, owner_id: str, event_type: str,
               payload: dict[str, Any], occurred_at: str) -> dict[str, Any]:
        if trace_id in self._owners and self._owners[trace_id] != owner_id:
            raise PermissionError("Trace owner mismatch.")
        self._owners[trace_id] = owner_id
        previous = self._events.setdefault(trace_id, [])
        body = {
            "event_id": str(uuid.uuid4()), "trace_id": trace_id,
            "owner_id": owner_id, "sequence": len(previous),
            "event_type": event_type, "payload": copy.deepcopy(payload),
            "occurred_at": occurred_at,
            "previous_event_hash": previous[-1]["event_hash"] if previous else None,
        }
        event = {**body, "event_hash": sha256_hex(body)}
        previous.append(copy.deepcopy(event))
        return copy.deepcopy(event)

    def events(self, trace_id: str, owner_id: str) -> list[dict[str, Any]]:
        if self._owners.get(trace_id) != owner_id:
            return []
        return copy.deepcopy(self._events.get(trace_id, []))

    def find_measurement(self, source_id: str, measurement_id: str) -> bool:
        """Global uniqueness is reported as a boolean; no other owner trace ID is disclosed."""
        return any(
            event.get("event_type") == "quality_checks_passed"
            and isinstance(event.get("payload"), dict)
            and event["payload"].get("source_id") == source_id
            and event["payload"].get("measurement_id") == measurement_id
            for events in self._events.values() for event in events
        )


def verify_event_chain(events: list[dict[str, Any]]) -> bool:
    """Return False for every malformed, empty, reordered, or tampered chain."""
    if not isinstance(events, list) or not events:
        return False
    previous_hash = None
    required = {
        "event_id", "trace_id", "owner_id", "sequence", "event_type",
        "payload", "occurred_at", "previous_event_hash", "event_hash",
    }
    try:
        for index, event in enumerate(events):
            if not isinstance(event, dict) or set(event) != required:
                return False
            if not all(isinstance(event[key], str) and event[key] for key in
                       ("event_id", "trace_id", "owner_id", "event_type", "occurred_at", "event_hash")):
                return False
            if not isinstance(event["sequence"], int) or isinstance(event["sequence"], bool):
                return False
            if not isinstance(event["payload"], dict):
                return False
            if event["previous_event_hash"] is not None and not isinstance(event["previous_event_hash"], str):
                return False
            if len(event["event_hash"]) != 64 or any(c not in "0123456789abcdef" for c in event["event_hash"]):
                return False
            body = {key: event[key] for key in required if key != "event_hash"}
            if event["sequence"] != index or event["previous_event_hash"] != previous_hash:
                return False
            if sha256_hex(body) != event["event_hash"]:
                return False
            previous_hash = event["event_hash"]
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
        return False
    return True


def _digest_matches(value: Any, digest: Any) -> bool:
    if not isinstance(digest, str):
        return False
    try:
        return sha256_hex(value) == digest
    except (TypeError, ValueError, OverflowError, RecursionError):
        return False


class MeasurementTraceService:
    """Core orchestration. Durable storage and model execution are injected."""

    def __init__(self, store: EventStore, runner: ModelRunner | None,
                 clock: Callable[[], datetime] | None = None,
                 max_age_seconds: float = 300.0,
                 max_delivery_delay_seconds: float = 60.0) -> None:
        self.store = store
        self.runner = runner
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.max_age_seconds = max_age_seconds
        self.max_delivery_delay_seconds = max_delivery_delay_seconds

    def _event(self, trace_id: str, owner_id: str, kind: str,
               payload: dict[str, Any]) -> dict[str, Any]:
        return self.store.append(trace_id, owner_id, kind, payload,
                                 self.clock().astimezone(timezone.utc).isoformat())

    def receive(self, measurement: dict[str, Any], owner_id: str) -> dict[str, Any]:
        trace_id = str(uuid.uuid4())
        received_at = self.clock().astimezone(timezone.utc)
        original = copy.deepcopy(measurement) if isinstance(measurement, dict) else {"raw": measurement}
        self._event(trace_id, owner_id, "measurement_received", {
            "measurement": original, "received_at": received_at.isoformat(),
            "synthetic": bool(original.get("synthetic", False)),
        })
        try:
            accepted = self._validate(original, received_at)
            if self.store.find_measurement(accepted["source_id"], accepted["measurement_id"]):
                self._event(trace_id, owner_id, "measurement_rejected", {
                    "reason_code": DuplicateMeasurement.code,
                })
                raise DuplicateMeasurement("Duplicate source_id and measurement_id.")
            self._event(trace_id, owner_id, "quality_checks_passed", accepted)
            self._event(trace_id, owner_id, "measurement_normalized", accepted["transformation"])
            return {"trace_id": trace_id, "status": "ACCEPTED", **accepted}
        except TraceError as exc:
            if not any(e.get("event_type") == "measurement_rejected" for e in self.store.events(trace_id, owner_id)):
                self._event(trace_id, owner_id, "measurement_rejected", {
                    "reason_code": exc.code, "reason": str(exc),
                })
            raise

    def _validate(self, value: dict[str, Any], received_at: datetime) -> dict[str, Any]:
        required = ("source_id", "measurement_id", "quantity", "value", "unit", "observed_at")
        missing = [key for key in required if key not in value or value[key] in (None, "")]
        if missing:
            raise InvalidMeasurement("Missing required fields: " + ", ".join(missing))
        if not all(isinstance(value[key], str) and value[key].strip()
                   for key in ("source_id", "measurement_id", "quantity", "unit")):
            raise InvalidMeasurement("Identifiers, quantity and unit must be non-empty strings.")
        if isinstance(value["value"], bool) or not isinstance(value["value"], (int, float)):
            raise InvalidMeasurement("value must be numeric.")
        if not math.isfinite(float(value["value"])):
            raise InvalidMeasurement("value must be finite.")
        if "source_metadata" in value and not isinstance(value["source_metadata"], dict):
            raise InvalidMeasurement("source_metadata must be a JSON object.")
        observed_at = parse_time(value["observed_at"], "observed_at")
        if observed_at > received_at:
            raise InvalidMeasurement("observed_at cannot be in the future.")
        age = (received_at - observed_at).total_seconds()
        if age > self.max_age_seconds:
            raise StaleMeasurement(f"Measurement age exceeds {self.max_age_seconds:.3f}s.")
        if age > self.max_delivery_delay_seconds:
            raise DelayedMeasurement(f"Delivery delay exceeds {self.max_delivery_delay_seconds:.3f}s.")
        normalizer = UNIT_NORMALIZERS.get((value["quantity"], value["unit"]))
        if normalizer is None:
            raise InvalidMeasurement(f"Unsupported unit {value['unit']!r} for quantity {value['quantity']!r}.")
        normalized_unit, transform, transform_id = normalizer
        return {
            "measurement_id": value["measurement_id"], "source_id": value["source_id"],
            "quantity": value["quantity"], "original_value": value["value"],
            "original_unit": value["unit"], "observed_at": observed_at.isoformat(),
            "received_at": received_at.isoformat(), "source_metadata": copy.deepcopy(value.get("source_metadata", {})),
            "synthetic": bool(value.get("synthetic", False)),
            "quality": {"status": "PASS", "checks": ["required_fields", "finite_value", "timezone", "freshness", "unit_contract"]},
            "transformation": {"id": transform_id, "normalized_value": transform(float(value["value"])), "normalized_unit": normalized_unit},
        }

    def execute(self, trace_id: str, owner_id: str, expected_model_version: str,
                parameters: dict[str, Any] | None = None) -> TraceReceipt:
        events = self.store.events(trace_id, owner_id)
        if not events:
            raise MissingMeasurement("No measurement trace exists for this owner.")
        if not verify_event_chain(events):
            raise EventChainInvalid("Event chain is invalid; model execution is blocked.")
        accepted = next((e["payload"] for e in reversed(events)
                         if e.get("event_type") == "quality_checks_passed"), None)
        if accepted is None:
            raise MissingMeasurement("No accepted measurement is linked to this trace.")
        if not self.runner:
            self._event(trace_id, owner_id, "execution_blocked", {"reason_code": RunnerUnavailable.code})
            raise RunnerUnavailable("No model runner is registered.")
        if self.runner.model_version != expected_model_version:
            self._event(trace_id, owner_id, "execution_blocked", {"reason_code": ModelEvidenceMismatch.code})
            raise ModelEvidenceMismatch("Registered model version does not match requested version.")
        run_id = str(uuid.uuid4())
        model_input = {
            "trace_id": trace_id, "measurement_id": accepted["measurement_id"],
            "source_id": accepted["source_id"], "quantity": accepted["quantity"],
            "value": accepted["transformation"]["normalized_value"],
            "unit": accepted["transformation"]["normalized_unit"],
            "model_version": self.runner.model_version, "parameters": parameters or {},
        }
        input_bytes = canonical_bytes(model_input)
        input_digest = sha256_bytes(input_bytes)
        self._event(trace_id, owner_id, "model_input_transmitted", {
            "run_id": run_id, "model_version": self.runner.model_version,
            "input": model_input, "input_sha256": input_digest,
        })
        try:
            result = self.runner.run(run_id, input_bytes, parameters or {})
        except Exception as exc:
            self._event(trace_id, owner_id, "model_execution_failed", {
                "run_id": run_id, "error_type": type(exc).__name__,
            })
            raise ModelExecutionFailed("Model runner execution failed.") from exc
        if (result.run_id != run_id or result.model_version != self.runner.model_version
                or result.consumed_input_sha256 != input_digest):
            self._event(trace_id, owner_id, "model_evidence_mismatch", {"run_id": run_id})
            raise ModelEvidenceMismatch("Declared and consumed model evidence do not match.")
        self._event(trace_id, owner_id, "model_input_consumed", {
            "run_id": run_id, "model_version": result.model_version,
            "consumed_input_sha256": result.consumed_input_sha256,
        })
        output = copy.deepcopy(result.output)
        self._event(trace_id, owner_id, "model_output_recorded", {
            "run_id": run_id, "model_version": result.model_version,
            "input_sha256": input_digest, "output": output,
            "output_sha256": sha256_hex(output), "parameters": copy.deepcopy(result.parameters),
        })
        return self.receipt(trace_id, owner_id)

    def receipt(self, trace_id: str, owner_id: str) -> TraceReceipt:
        events = self.store.events(trace_id, owner_id)
        if not events:
            raise MissingMeasurement("No measurement trace exists for this owner.")
        valid = verify_event_chain(events)
        by_type: dict[str, list[dict[str, Any]]] = {}
        for event in events:
            kind, payload = event.get("event_type"), event.get("payload")
            if isinstance(kind, str) and isinstance(payload, dict):
                by_type.setdefault(kind, []).append(payload)
        received = by_type.get("measurement_received", [{}])[0]
        accepted = by_type.get("quality_checks_passed", [{}])[0]
        rejected = tuple(by_type.get("measurement_rejected", []))
        transmitted = by_type.get("model_input_transmitted", [])
        consumed = by_type.get("model_input_consumed", [])
        outputs = by_type.get("model_output_recorded", [])
        t = transmitted[-1] if transmitted else None
        c = consumed[-1] if consumed else None
        o = outputs[-1] if outputs else None
        run_ids = [x.get("run_id") for x in (t, c, o) if x is not None]
        run_id_consistent = (
            len(run_ids) == 3 and all(isinstance(run_id, str) and run_id for run_id in run_ids)
            and len(set(run_ids)) == 1
        )
        status = "INCONCLUSIVE"
        if rejected:
            status = "REJECTED"
        elif accepted and t and c and o and valid:
            if (run_id_consistent and t.get("model_version") == c.get("model_version") == o.get("model_version")
                    and t.get("input_sha256") == c.get("consumed_input_sha256") == o.get("input_sha256")
                    and _digest_matches(o.get("output"), o.get("output_sha256"))):
                status = "VERIFIED_SOFTWARE_TRACE"
        expected = ("measurement_received", "quality_checks_passed", "model_input_transmitted",
                    "model_input_consumed", "model_output_recorded")
        missing = [kind for kind in expected if not by_type.get(kind)]
        reasons: list[str] = []
        if not valid:
            missing.append("event_chain_integrity")
            reasons.append("event_chain_integrity_invalid")
        reasons.extend(f"missing_{kind}" for kind in missing if kind != "event_chain_integrity")
        if status != "VERIFIED_SOFTWARE_TRACE":
            if by_type.get("model_execution_failed"):
                reasons.append("model_execution_failed")
            if by_type.get("model_evidence_mismatch"):
                reasons.append("model_evidence_mismatch")
            if by_type.get("execution_blocked"):
                reasons.append("execution_blocked")
        if t and c and o and not run_id_consistent:
            reasons.append("run_id_inconsistent")
        if t and c and t.get("input_sha256") != c.get("consumed_input_sha256"):
            reasons.append("input_digest_inconsistent")
        if o and not _digest_matches(o.get("output"), o.get("output_sha256")):
            reasons.append("output_digest_inconsistent")
        return TraceReceipt(
            trace_id=trace_id, status=status,
            verification_classification="PARTIALLY_IMPLEMENTED" if status == "VERIFIED_SOFTWARE_TRACE" else "INCONCLUSIVE",
            measurement=accepted or received.get("measurement", {}),
            measurement_received=received.get("measurement"),
            measurement_validated=accepted or None,
            measurement_rejected=rejected, transmitted_input=t.get("input") if t else None,
            consumed_input=c, recorded_output=o, run_id_consistent=run_id_consistent,
            model_version=c.get("model_version") if c else None,
            run_id=o.get("run_id") if o else None, output=o.get("output") if o else None,
            input_sha256=t.get("input_sha256") if t else None,
            consumed_input_sha256=c.get("consumed_input_sha256") if c else None,
            output_sha256=o.get("output_sha256") if o else None,
            event_chain_valid=valid, evidence_events=tuple(copy.deepcopy(events)),
            missing_evidence=tuple(dict.fromkeys(missing)),
            inconclusive_reasons=tuple(dict.fromkeys(reasons)),
        )
