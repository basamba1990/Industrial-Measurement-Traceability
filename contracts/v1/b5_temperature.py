"""B5 temperature POC contract and reusable validation helpers.

This module is deliberately transport/storage agnostic. It validates caller-supplied
measurements and provenance; it does not acquire physical data, invent LAME data,
or claim experimental evidence for synthetic fixtures.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

CONTRACT_VERSION = "imt-b5-temperature.v1"
PROVENANCE_VERSION = "imt-provenance.v1"
_CANONICALIZATION = "json-utf8-sortkeys.v1"
_ID = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_ALLOWED_UNITS = {"K", "degC"}
_ALLOWED_KINDS = {"synthetic", "experimental"}


class TemperatureValidationError(ValueError):
    """Raised when a B5 temperature contract is invalid."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256_hex(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _utc(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise TemperatureValidationError(f"{field} must be an ISO-8601 timestamp with timezone")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise TemperatureValidationError(f"{field} is not valid ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise TemperatureValidationError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _text(value: Any, field: str, max_length: int = 512) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > max_length:
        raise TemperatureValidationError(f"{field} must be a non-empty string")
    return value


def _status_record(value: Any, field: str) -> dict[str, str]:
    if not isinstance(value, Mapping):
        raise TemperatureValidationError(f"{field} must be an object")
    if set(value) != {"status", "reference"}:
        raise TemperatureValidationError(f"{field} must contain status and reference")
    status = value["status"]
    if status not in {"available", "unavailable"}:
        raise TemperatureValidationError(f"{field}.status is invalid")
    return {"status": status, "reference": _text(value["reference"], f"{field}.reference")}


@dataclass(frozen=True)
class Provenance:
    """Evidence declaration; synthetic and experimental are never conflated."""

    kind: str
    reference: str
    instrument: Mapping[str, Any]
    certificate: Mapping[str, Any]
    uncertainty: Mapping[str, Any]
    conditions: Mapping[str, Any]
    method: str

    def as_dict(self) -> dict[str, Any]:
        if self.kind not in _ALLOWED_KINDS:
            raise TemperatureValidationError("provenance.kind must be synthetic or experimental")
        if self.kind == "experimental" and self.reference.lower().startswith("synthetic"):
            raise TemperatureValidationError("experimental provenance cannot be labelled synthetic")
        if self.kind == "synthetic" and not self.reference.strip():
            raise TemperatureValidationError("synthetic provenance requires an explicit reference")
        return {
            "provenance_version": PROVENANCE_VERSION,
            "kind": self.kind,
            "reference": _text(self.reference, "provenance.reference", 2048),
            "instrument": _status_record(self.instrument, "provenance.instrument"),
            "certificate": _status_record(self.certificate, "provenance.certificate"),
            "uncertainty": _status_record(self.uncertainty, "provenance.uncertainty"),
            "conditions": dict(self.conditions),
            "method": _text(self.method, "provenance.method", 2048),
        }


def validate_temperature_measurement(measurement: Mapping[str, Any], provenance: Provenance | Mapping[str, Any]) -> dict[str, Any]:
    """Validate and normalize one caller-provided temperature measurement.

    The returned object is suitable for hashing and replay. No physical or LAME
    dataset is generated: the input must contain the complete measurement record.
    """
    if not isinstance(measurement, Mapping):
        raise TemperatureValidationError("measurement must be an object")
    required = {"measurement_id", "source_id", "value", "unit", "observed_at", "received_at", "metadata"}
    if set(measurement) != required:
        raise TemperatureValidationError("measurement fields are invalid")
    for field in ("measurement_id", "source_id"):
        if not isinstance(measurement[field], str) or not _ID.fullmatch(measurement[field]):
            raise TemperatureValidationError(f"invalid {field}")
    value = measurement["value"]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise TemperatureValidationError("temperature value must be finite")
    unit = measurement["unit"]
    if unit not in _ALLOWED_UNITS:
        raise TemperatureValidationError("temperature unit must be K or degC")
    observed_at, received_at = _utc(measurement["observed_at"], "observed_at"), _utc(measurement["received_at"], "received_at")
    if received_at < observed_at:
        raise TemperatureValidationError("received_at precedes observed_at")
    if not isinstance(measurement["metadata"], Mapping):
        raise TemperatureValidationError("measurement.metadata must be an object")
    if not isinstance(provenance, Provenance):
        try:
            provenance = Provenance(**dict(provenance))
        except (TypeError, ValueError) as exc:
            raise TemperatureValidationError("provenance fields are invalid") from exc
    normalized_k = float(value) if unit == "K" else float(value) + 273.15
    if not math.isfinite(normalized_k) or normalized_k <= 0:
        raise TemperatureValidationError("normalized temperature must be finite and above absolute zero")
    prov = provenance.as_dict()
    canonical_measurement = {
        "measurement_id": measurement["measurement_id"],
        "source_id": measurement["source_id"],
        "value": value,
        "unit": unit,
        "observed_at": observed_at,
        "received_at": received_at,
        "metadata": dict(measurement["metadata"]),
    }
    return {
        "contract_version": CONTRACT_VERSION,
        "measurement": canonical_measurement,
        "normalized": {"value": normalized_k, "unit": "K"},
        "provenance": prov,
        "provenance_sha256": sha256_hex(prov),
        "measurement_sha256": sha256_hex(canonical_measurement),
    }


def idempotency_fingerprint(validated: Mapping[str, Any]) -> str:
    """Return the stable replay key for an already validated record."""
    if validated.get("contract_version") != CONTRACT_VERSION:
        raise TemperatureValidationError("unsupported contract version")
    return sha256_hex({"contract_version": CONTRACT_VERSION, "measurement": validated["measurement"], "provenance": validated["provenance"]})
