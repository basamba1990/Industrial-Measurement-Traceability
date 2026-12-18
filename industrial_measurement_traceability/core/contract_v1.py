"""IMT validation helpers for the versioned IMT–QHP trace envelope."""
from __future__ import annotations

import math
import hashlib
import json
import re
from decimal import Decimal
from datetime import datetime, timezone
from typing import Any

CONTRACT_VERSION = "lame-trace-envelope.v1"
CANONICALIZATION = "lame-json-utf8-sortkeys.v1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_ID = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


class ContractValidationError(ValueError):
    """Raised when an envelope fails the v1 contract or its digest checks."""


def _number_text(value: int | float) -> str:
    if isinstance(value, int) and not isinstance(value, bool):
        if abs(value) > 9007199254740991:
            raise ValueError("integer is outside the interoperable JavaScript safe-integer range")
        return str(value)
    if not math.isfinite(value):
        raise ValueError("non-finite values are not allowed in contract data")
    if value.is_integer() and abs(value) > 9007199254740991:
        raise ValueError("integer-valued number is outside the interoperable JavaScript safe-integer range")
    if value == 0:
        return "0"
    text = format(Decimal(repr(value)), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _canonical_text(value: Any) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            return _canonical_text({"$non_finite_number": repr(value)})
        return _number_text(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(_canonical_text(item) for item in value) + "]"
    if isinstance(value, dict):
        if any(not isinstance(key, str) or not key.isascii() for key in value):
            raise TypeError("Contract canonical JSON object keys must be ASCII strings")
        return "{" + ",".join(
            _canonical_text(key) + ":" + _canonical_text(value[key]) for key in sorted(value)
        ) + "}"
    raise TypeError(f"Unsupported contract JSON value: {type(value).__name__}")


def canonical_v1_bytes(value: Any) -> bytes:
    return _canonical_text(value).encode("utf-8")


def sha256_v1_hex(value: Any) -> str:
    return hashlib.sha256(canonical_v1_bytes(value)).hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ContractValidationError(message)


def _timestamp(value: Any, field: str) -> None:
    _require(isinstance(value, str) and bool(value), f"{field} is required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ContractValidationError(f"{field} must be ISO-8601") from exc
    _require(parsed.tzinfo is not None, f"{field} must include a timezone")


def validate_envelope(envelope: Any) -> dict[str, Any]:
    """Validate required structure, provenance availability and scoped hashes."""
    _require(isinstance(envelope, dict), "envelope must be an object")
    required = {"contract_version", "canonicalization", "trace_id", "provenance", "measurement",
                "validation", "transmission", "model_execution", "integrity"}
    _require(set(envelope) == required, "envelope has missing or unknown top-level fields")
    _require(envelope["contract_version"] == CONTRACT_VERSION, "unsupported contract_version")
    _require(envelope["canonicalization"] == CANONICALIZATION, "unsupported canonicalization")
    _require(bool(_ID.fullmatch(str(envelope["trace_id"]))), "invalid trace_id")

    provenance = envelope["provenance"]
    _require(isinstance(provenance, dict) and set(provenance) == {"kind", "reference", "instrumentation", "calibration", "uncertainty"}, "provenance fields are invalid")
    _require(provenance.get("kind") in {"synthetic", "historical", "experimental"}, "invalid provenance kind")
    for key in ("instrumentation", "calibration", "uncertainty"):
        item = provenance.get(key)
        _require(isinstance(item, dict) and set(item) == {"status", "reason"}, f"{key} availability is required")
        _require(item["status"] in {"available", "unavailable"} and isinstance(item["reason"], str) and item["reason"].strip(), f"invalid {key} availability")

    measurement = envelope["measurement"]
    mkeys = {"measurement_id", "source_id", "quantity", "value", "unit", "observed_at", "received_at", "source_metadata", "data_sha256"}
    _require(isinstance(measurement, dict) and set(measurement) == mkeys, "measurement has missing or unknown fields")
    for key in ("measurement_id", "source_id"):
        _require(isinstance(measurement[key], str) and bool(_ID.fullmatch(measurement[key])), f"invalid {key}")
    _require(measurement["quantity"] == "temperature", "v1 demo quantity must be temperature")
    value = measurement["value"]
    _require(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value)), "measurement value must be finite")
    _require(measurement["unit"] in {"K", "degC"}, "unsupported temperature unit")
    _timestamp(measurement["observed_at"], "observed_at")
    _timestamp(measurement["received_at"], "received_at")
    observed = datetime.fromisoformat(measurement["observed_at"].replace("Z", "+00:00"))
    received = datetime.fromisoformat(measurement["received_at"].replace("Z", "+00:00"))
    _require(received.astimezone(timezone.utc) >= observed.astimezone(timezone.utc), "received_at precedes observed_at")
    _require(isinstance(measurement["source_metadata"], dict), "source_metadata must be an object")
    measurement_body = {k: v for k, v in measurement.items() if k != "data_sha256"}
    _require(_is_digest(measurement["data_sha256"]) and sha256_v1_hex(measurement_body) == measurement["data_sha256"], "measurement data digest mismatch")

    validation = envelope["validation"]
    _require(isinstance(validation, dict) and set(validation) == {"status", "checks"} and validation.get("status") == "PASS" and isinstance(validation.get("checks"), list), "validation must be PASS with a checks list")
    _require(bool(validation["checks"]) and all(isinstance(x, str) and x for x in validation["checks"]), "validation checks must be non-empty strings")

    tx = envelope["transmission"]
    _require(isinstance(tx, dict) and set(tx) == {"transmission_id", "target", "exact_qhp_input", "input_sha256"}, "transmission fields are invalid")
    _require(isinstance(tx["transmission_id"], str) and bool(_ID.fullmatch(tx["transmission_id"])), "invalid transmission_id")
    _require(tx["target"] == "QHP" and isinstance(tx["exact_qhp_input"], dict), "invalid QHP transmission")
    _require(tx["exact_qhp_input"].get("trace_id") == envelope["trace_id"], "transmitted trace_id mismatch")
    _require(tx["exact_qhp_input"].get("measurement_id") == measurement["measurement_id"], "transmitted measurement_id mismatch")
    _require(tx["exact_qhp_input"].get("source_id") == measurement["source_id"], "transmitted source_id mismatch")
    _require(tx["exact_qhp_input"].get("quantity") == "temperature", "transmitted quantity mismatch")
    expected_value = float(measurement["value"]) + 273.15 if measurement["unit"] == "degC" else float(measurement["value"])
    _require(tx["exact_qhp_input"].get("unit") == "K" and tx["exact_qhp_input"].get("value") == expected_value, "transmitted temperature must be the normalized value in K")
    _require(_is_digest(tx["input_sha256"]) and sha256_v1_hex(tx["exact_qhp_input"]) == tx["input_sha256"], "transmitted input digest mismatch")

    run = envelope["model_execution"]
    _require(isinstance(run, dict) and set(run) == {"model_id", "model_version", "execution_id", "consumed_input_sha256", "result", "result_sha256"}, "model_execution fields are invalid")
    for key in ("model_id", "model_version", "execution_id"):
        _require(isinstance(run[key], str) and bool(run[key]), f"{key} is required")
    _require(run["execution_id"] == tx["exact_qhp_input"].get("run_id", run["execution_id"]), "execution_id does not match transmitted run_id")
    _require(run["consumed_input_sha256"] == tx["input_sha256"], "QHP consumed a different input digest")
    _require(isinstance(run["result"], dict) and _is_digest(run["result_sha256"]) and sha256_v1_hex(run["result"]) == run["result_sha256"], "result digest mismatch")
    _require(run["result"].get("execution_id") == run["execution_id"], "QHP result execution_id mismatch")
    integrity = envelope["integrity"]
    _require(integrity == {"hash_algorithm": "SHA-256", "hash_scope": "canonical UTF-8 JSON bytes of each named object before its digest field is added"}, "integrity description is invalid")
    # Ensure all values are serializable using the same canonical implementation.
    canonical_v1_bytes(envelope)
    return envelope


def _is_digest(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256.fullmatch(value))
