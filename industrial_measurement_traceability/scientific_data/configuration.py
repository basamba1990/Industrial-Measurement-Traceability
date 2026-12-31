"""Discipline-neutral, versioned scientific dataset configuration contracts.

This module validates schema definitions and observation values only. It does
not perform scientific, statistical, unit-conversion, persistence, or access
control operations.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Mapping


CONTRACT_VERSION = "imt-scientific-dataset.v1"
VALUE_TYPES = frozenset({"string", "number", "integer", "boolean", "category", "date", "datetime"})
_IDENTIFIER = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
_VARIABLE_KEY = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_INTEGER_TEXT = re.compile(r"^[+-]?\d+$")
_MAX_VARIABLES = 500
_MAX_CHOICES = 500


def _non_empty_text(value: Any, name: str, *, limit: int = 200) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{name} must be a non-empty string of at most {limit} characters")
    return value


def _identifier(value: Any, name: str) -> str:
    value = _non_empty_text(value, name, limit=128)
    if not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"{name} must be a lowercase identifier")
    return value


def _finite_bound(value: Any, name: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{name} must be a finite number or None")
    return float(value)


@dataclass(frozen=True)
class VariableDefinition:
    """One configurable variable; ``unit`` is descriptive and never converted."""

    key: str
    label: str
    value_type: str
    required: bool = False
    unit: str | None = None
    allowed_values: tuple[str, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    method_id: str | None = None
    method_version: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not _VARIABLE_KEY.fullmatch(self.key):
            raise ValueError("key must be a lowercase snake_case identifier")
        _non_empty_text(self.label, "label")
        if self.value_type not in VALUE_TYPES:
            raise ValueError("unsupported value_type")
        if not isinstance(self.required, bool):
            raise ValueError("required must be a boolean")
        if self.unit is not None:
            _non_empty_text(self.unit, "unit", limit=80)
        if not isinstance(self.allowed_values, tuple) or len(self.allowed_values) > _MAX_CHOICES:
            raise ValueError("allowed_values must be a tuple with at most 500 values")
        if any(not isinstance(choice, str) or not choice.strip() for choice in self.allowed_values):
            raise ValueError("allowed_values must contain non-empty strings")
        if len(set(self.allowed_values)) != len(self.allowed_values):
            raise ValueError("allowed_values must be unique")
        if self.value_type == "category" and not self.allowed_values:
            raise ValueError("category variables must declare allowed_values")
        if self.value_type != "category" and self.allowed_values:
            raise ValueError("allowed_values are only supported for category variables")
        if self.value_type not in {"number", "integer"} and (self.minimum is not None or self.maximum is not None):
            raise ValueError("minimum and maximum are only supported for numeric variables")
        minimum = _finite_bound(self.minimum, "minimum")
        maximum = _finite_bound(self.maximum, "maximum")
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValueError("minimum must not exceed maximum")
        if self.unit is not None and self.value_type not in {"number", "integer"}:
            raise ValueError("unit is only supported for numeric variables")
        if (self.method_id is None) != (self.method_version is None):
            raise ValueError("method_id and method_version must be supplied together")
        if self.method_id is not None:
            _identifier(self.method_id, "method_id")
            _non_empty_text(self.method_version, "method_version", limit=80)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "VariableDefinition":
        if not isinstance(value, Mapping):
            raise ValueError("variable definition must be an object")
        allowed = {
            "key", "label", "value_type", "required", "unit", "allowed_values",
            "minimum", "maximum", "method_id", "method_version",
        }
        if set(value) - allowed:
            raise ValueError("variable definition contains unsupported fields")
        choices = value.get("allowed_values", ())
        if not isinstance(choices, (list, tuple)):
            raise ValueError("allowed_values must be a list")
        return cls(
            key=value.get("key"),
            label=value.get("label"),
            value_type=value.get("value_type"),
            required=value.get("required", False),
            unit=value.get("unit"),
            allowed_values=tuple(choices),
            minimum=value.get("minimum"),
            maximum=value.get("maximum"),
            method_id=value.get("method_id"),
            method_version=value.get("method_version"),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "key": self.key,
            "label": self.label,
            "value_type": self.value_type,
            "required": self.required,
        }
        optional = {
            "unit": self.unit,
            "allowed_values": list(self.allowed_values) if self.allowed_values else None,
            "minimum": self.minimum,
            "maximum": self.maximum,
            "method_id": self.method_id,
            "method_version": self.method_version,
        }
        result.update({key: val for key, val in optional.items() if val is not None})
        return result


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    variable: str | None
    message: str


@dataclass(frozen=True)
class ObservationValidation:
    """Outcome of technical schema validation, never a scientific verdict."""

    valid: bool
    values: dict[str, Any]
    issues: tuple[ValidationIssue, ...]
    unmapped_fields: dict[str, Any] = field(default_factory=dict)
    scope: str = "TECHNICAL_SCHEMA_ONLY"


@dataclass(frozen=True)
class ScientificDatasetSchema:
    """Versioned variables for one dataset; ``discipline_id`` is open-ended."""

    schema_id: str
    version: str
    discipline_id: str
    title: str
    variables: tuple[VariableDefinition, ...]
    allow_extra_fields: bool = False
    contract_version: str = CONTRACT_VERSION

    def __post_init__(self) -> None:
        _identifier(self.schema_id, "schema_id")
        _identifier(self.discipline_id, "discipline_id")
        if not isinstance(self.version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", self.version):
            raise ValueError("version must use semantic version format MAJOR.MINOR.PATCH")
        _non_empty_text(self.title, "title")
        if self.contract_version != CONTRACT_VERSION:
            raise ValueError("unsupported contract_version")
        if not isinstance(self.variables, tuple) or not self.variables or len(self.variables) > _MAX_VARIABLES:
            raise ValueError("variables must contain between 1 and 500 definitions")
        if any(not isinstance(item, VariableDefinition) for item in self.variables):
            raise ValueError("variables must contain VariableDefinition values")
        keys = [item.key for item in self.variables]
        if len(keys) != len(set(keys)):
            raise ValueError("variable keys must be unique")
        if not isinstance(self.allow_extra_fields, bool):
            raise ValueError("allow_extra_fields must be a boolean")

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ScientificDatasetSchema":
        if not isinstance(value, Mapping):
            raise ValueError("dataset schema must be an object")
        allowed = {
            "contract_version", "schema_id", "version", "discipline_id", "title",
            "variables", "allow_extra_fields",
        }
        if set(value) - allowed:
            raise ValueError("dataset schema contains unsupported fields")
        variables = value.get("variables")
        if not isinstance(variables, (list, tuple)):
            raise ValueError("variables must be a list")
        return cls(
            schema_id=value.get("schema_id"),
            version=value.get("version"),
            discipline_id=value.get("discipline_id"),
            title=value.get("title"),
            variables=tuple(VariableDefinition.from_dict(item) for item in variables),
            allow_extra_fields=value.get("allow_extra_fields", False),
            contract_version=value.get("contract_version", CONTRACT_VERSION),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract_version": self.contract_version,
            "schema_id": self.schema_id,
            "version": self.version,
            "discipline_id": self.discipline_id,
            "title": self.title,
            "allow_extra_fields": self.allow_extra_fields,
            "variables": [variable.to_dict() for variable in self.variables],
        }

    def validate_observation(self, record: Mapping[str, Any]) -> ObservationValidation:
        """Parse declared fields and report schema errors without judging science."""
        issues: list[ValidationIssue] = []
        values: dict[str, Any] = {}
        unmapped_fields: dict[str, Any] = {}
        if not isinstance(record, Mapping):
            issue = ValidationIssue("INVALID_RECORD", None, "Observation must be an object")
            return ObservationValidation(False, values, (issue,))

        definitions = {item.key: item for item in self.variables}
        for key in record:
            if key not in definitions:
                if self.allow_extra_fields:
                    unmapped_fields[str(key)] = record[key]
                else:
                    issues.append(ValidationIssue("UNKNOWN_FIELD", str(key), "Field is not declared by this schema"))

        for definition in self.variables:
            if definition.key not in record:
                if definition.required:
                    issues.append(ValidationIssue("REQUIRED_VALUE_MISSING", definition.key, "Required value is missing"))
                continue
            raw = record[definition.key]
            if raw is None or (isinstance(raw, str) and not raw.strip()):
                if definition.required:
                    issues.append(ValidationIssue("REQUIRED_VALUE_MISSING", definition.key, "Required value is empty"))
                continue
            try:
                parsed = _parse_value(raw, definition)
            except (TypeError, ValueError, OverflowError):
                issues.append(ValidationIssue("TYPE_INVALID", definition.key, "Value does not match the declared type or choices"))
                continue
            if definition.minimum is not None and parsed < definition.minimum:
                issues.append(ValidationIssue("VALUE_BELOW_MINIMUM", definition.key, "Value is below the declared minimum"))
                continue
            if definition.maximum is not None and parsed > definition.maximum:
                issues.append(ValidationIssue("VALUE_ABOVE_MAXIMUM", definition.key, "Value is above the declared maximum"))
                continue
            values[definition.key] = parsed

        return ObservationValidation(not issues, values, tuple(issues), unmapped_fields)


def _parse_value(value: Any, definition: VariableDefinition) -> Any:
    value_type = definition.value_type
    if value_type == "string":
        if not isinstance(value, str):
            raise TypeError("string required")
        return value
    if value_type == "category":
        if not isinstance(value, str) or value not in definition.allowed_values:
            raise ValueError("declared category required")
        return value
    if value_type == "boolean":
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.lower() in {"true", "false"}:
            return value.lower() == "true"
        raise ValueError("boolean required")
    if value_type == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise TypeError("number required")
        if isinstance(value, str) and "_" in value:
            raise ValueError("invalid numeric literal")
        parsed = float(value)
        if not math.isfinite(parsed):
            raise ValueError("finite number required")
        return parsed
    if value_type == "integer":
        if isinstance(value, bool):
            raise TypeError("integer required")
        if isinstance(value, int):
            return value
        if isinstance(value, str) and _INTEGER_TEXT.fullmatch(value):
            return int(value)
        raise ValueError("integer literal required")
    if value_type == "date":
        if isinstance(value, datetime):
            raise TypeError("date without time required")
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            return date.fromisoformat(value)
        raise TypeError("ISO date required")
    if value_type == "datetime":
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else None
        if parsed is None or parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("timezone-aware datetime required")
        return parsed
    raise ValueError("unsupported value type")
