from __future__ import annotations

import hashlib
import json
import math
import unittest
from pathlib import Path

from industrial_measurement_traceability.core.contract_v1 import (
    CANONICALIZATION,
    CONTRACT_VERSION,
    ContractValidationError,
    canonical_v1_bytes,
    sha256_v1_hex,
    validate_envelope,
)

ROOT = Path(__file__).resolve().parents[1]


class IMTContractV1Tests(unittest.TestCase):
    def test_python_canonicalization_matches_versioned_vectors(self):
        data = json.loads((ROOT / "contracts" / "lame-trace-envelope.v1.vectors.json").read_text(encoding="utf-8"))
        self.assertEqual(data["canonicalization"], CANONICALIZATION)
        for vector in data["cases"]:
            if "special_value" in vector:
                number = {"nan": math.nan, "inf": math.inf, "-inf": -math.inf}[vector["special_value"]]
                value = {"value": number}
            else:
                value = vector["value"]
            raw = canonical_v1_bytes(value)
            self.assertEqual(raw.decode("utf-8"), vector["expected_canonical_utf8"])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), vector["expected_sha256"])

    def test_canonicalizer_rejects_unsafe_integer_values(self):
        with self.assertRaises(ValueError):
            canonical_v1_bytes({"value": 9007199254740992})

    def test_envelope_validation_accepts_valid_fixture_and_rejects_tampering(self):
        measurement = {
            "measurement_id": "measurement-synthetic-0001",
            "source_id": "source-synthetic-0001",
            "quantity": "temperature",
            "value": 25.0,
            "unit": "degC",
            "observed_at": "2026-12-17T22:29:58Z",
            "received_at": "2026-12-17T22:30:00Z",
            "source_metadata": {"origin": "synthetic_test_fixture"},
        }
        raw_input = {
            "trace_id": "trace-synthetic-0001",
            "measurement_id": measurement["measurement_id"],
            "source_id": measurement["source_id"],
            "quantity": "temperature",
            "value": 298.15,
            "unit": "K",
        }
        result = {"execution_id": "exec-synthetic-0001", "density_kg_m3": 0.0822, "unit": "kg/m3"}
        envelope = {
            "contract_version": CONTRACT_VERSION,
            "canonicalization": CANONICALIZATION,
            "trace_id": "trace-synthetic-0001",
            "provenance": {
                "kind": "synthetic",
                "reference": "synthetic unit-test fixture; not an experimental result",
                "instrumentation": {"status": "unavailable", "reason": "no instrument used"},
                "calibration": {"status": "unavailable", "reason": "not supplied"},
                "uncertainty": {"status": "unavailable", "reason": "not supplied"},
            },
            "measurement": {**measurement, "data_sha256": sha256_v1_hex(measurement)},
            "validation": {"status": "PASS", "checks": ["synthetic_fixture", "finite_value", "unit_contract"]},
            "transmission": {
                "transmission_id": "tx:trace-synthetic-0001",
                "target": "QHP",
                "exact_qhp_input": raw_input,
                "input_sha256": sha256_v1_hex(raw_input),
            },
            "model_execution": {
                "model_id": "QHP-PVT-PhysicsEngine-H2-Density",
                "model_version": "pvt-density-synthetic-v1",
                "execution_id": "exec-synthetic-0001",
                "consumed_input_sha256": sha256_v1_hex(raw_input),
                "result": result,
                "result_sha256": sha256_v1_hex(result),
            },
            "integrity": {
                "hash_algorithm": "SHA-256",
                "hash_scope": "canonical UTF-8 JSON bytes of each named object before its digest field is added",
            },
        }
        self.assertEqual(validate_envelope(envelope), envelope)
        changed = json.loads(json.dumps(envelope))
        changed["measurement"]["value"] = 26.0
        with self.assertRaises(ContractValidationError):
            validate_envelope(changed)
        missing = json.loads(json.dumps(envelope))
        del missing["provenance"]["calibration"]
        with self.assertRaises(ContractValidationError):
            validate_envelope(missing)

    def test_schema_contract_version_is_present(self):
        schema = json.loads((ROOT / "contracts" / "lame-trace-envelope.v1.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["contract_version"]["const"], CONTRACT_VERSION)


def envelope() -> dict:
        measurement = {
            "measurement_id": "measurement-synthetic-0001",
            "source_id": "source-synthetic-0001",
            "quantity": "temperature",
            "value": 25.0,
            "unit": "degC",
            "observed_at": "2026-12-17T22:29:58Z",
            "received_at": "2026-12-17T22:30:00Z",
            "source_metadata": {"origin": "synthetic_fixture"},
        }
        measurement["data_sha256"] = sha256_v1_hex(measurement)
        exact_qhp_input = {
            "trace_id": "trace-synthetic-0001",
            "measurement_id": measurement["measurement_id"],
            "source_id": measurement["source_id"],
            "quantity": "temperature",
            "value": 298.15,
            "unit": "K",
        }
        output = {"execution_id": "exec-synthetic-0001", "density_kg_m3": 0.0822, "unit": "kg/m3"}
        return {
            "contract_version": "lame-trace-envelope.v1",
            "canonicalization": "lame-json-utf8-sortkeys.v1",
            "trace_id": "trace-synthetic-0001",
            "provenance": {
                "kind": "synthetic",
                "reference": "unit test synthetic fixture",
                "instrumentation": {"status": "unavailable", "reason": "no instrument used"},
                "calibration": {"status": "unavailable", "reason": "not supplied"},
                "uncertainty": {"status": "unavailable", "reason": "not supplied"},
            },
            "measurement": measurement,
            "validation": {"status": "PASS", "checks": ["synthetic_fixture", "finite_value", "unit_contract"]},
            "transmission": {
                "transmission_id": "tx:trace-synthetic-0001",
                "target": "QHP",
                "exact_qhp_input": exact_qhp_input,
                "input_sha256": sha256_v1_hex(exact_qhp_input),
            },
            "model_execution": {
                "model_id": "QHP-PVT-PhysicsEngine-H2-Density",
                "model_version": "pvt-density-synthetic-v1",
                "execution_id": "exec-synthetic-0001",
                "consumed_input_sha256": sha256_v1_hex(exact_qhp_input),
                "result": output,
                "result_sha256": sha256_v1_hex(output),
            },
            "integrity": {
                "hash_algorithm": "SHA-256",
                "hash_scope": "canonical UTF-8 JSON bytes of each named object before its digest field is added",
            },
        }

def test_validate_envelope_and_detect_tampering_or_missing_provenance(self):
        envelope = self.envelope()
        self.assertIs(validate_envelope(envelope), envelope)

        changed = json.loads(json.dumps(envelope))
        changed["measurement"]["value"] = 26.0
        with self.assertRaises(ContractValidationError):
            validate_envelope(changed)

        missing = json.loads(json.dumps(envelope))
        del missing["provenance"]["calibration"]
        with self.assertRaises(ContractValidationError):
            validate_envelope(missing)

        bad_unit = json.loads(json.dumps(envelope))
        bad_unit["measurement"]["unit"] = "fahrenheit"
        with self.assertRaises(ContractValidationError):
            validate_envelope(bad_unit)

def test_invalid_timezone_or_nonfinite_measurement_is_rejected(self):
        no_timezone = self.envelope()
        no_timezone["measurement"]["observed_at"] = "2026-12-17T22:29:58"
        no_timezone["measurement"]["data_sha256"] = sha256_v1_hex(
            {key: value for key, value in no_timezone["measurement"].items() if key != "data_sha256"}
        )
        with self.assertRaises(ContractValidationError):
            validate_envelope(no_timezone)

        nonfinite = self.envelope()
        nonfinite["measurement"]["value"] = math.inf
        with self.assertRaises((ContractValidationError, ValueError)):
            validate_envelope(nonfinite)

def test_contract_schema_and_vectors_are_present(self):
        schema = json.loads((ROOT / "contracts" / "lame-trace-envelope.v1.schema.json").read_text(encoding="utf-8"))
        vectors = json.loads((ROOT / "contracts" / "lame-trace-envelope.v1.vectors.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["$id"], "urn:lame:schemas:lame-trace-envelope:v1")
        self.assertGreaterEqual(len(vectors["cases"]), 1)

if __name__ == "__main__":
    unittest.main()
