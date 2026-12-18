from __future__ import annotations

import hashlib
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "apps" / "api"
sys.path.insert(0, str(API))
from lame_trace_contract import SyntheticPVTTemperatureRunner, canonical_bytes, sha256_hex, validate_v1_envelope


class QHPLameTraceContractTests(unittest.TestCase):
    def setUp(self):
        self.vectors_path = ROOT / "contracts" / "lame-trace-envelope.v1.vectors.json"

    def test_shared_python_vectors(self):
        data = json.loads(self.vectors_path.read_text(encoding="utf-8"))
        for vector in data["cases"]:
            if "special_value" in vector:
                n = {"nan": math.nan, "inf": math.inf, "-inf": -math.inf}[vector["special_value"]]
                value = {"value": n}
            else:
                value = vector["value"]
            raw = canonical_bytes(value)
            self.assertEqual(raw.decode("utf-8"), vector["expected_canonical_utf8"])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), vector["expected_sha256"])

    def test_canonicalizer_rejects_unsafe_integer_values(self):
        with self.assertRaises(ValueError):
            canonical_bytes({"value": 9007199254740992})

    def envelope(self):
        m = {
            "measurement_id": "measurement-synthetic-0001", "source_id": "source-synthetic-0001",
            "quantity": "temperature", "value": 25.0, "unit": "degC",
            "observed_at": "2026-12-17T22:29:58Z", "received_at": "2026-12-17T22:30:00Z",
            "source_metadata": {"origin": "synthetic_fixture"},
        }
        raw_input = {"trace_id": "trace-synthetic-0001", "measurement_id": m["measurement_id"],
                     "source_id": m["source_id"], "quantity": "temperature", "value": 298.15, "unit": "K"}
        output = {"execution_id": "exec-synthetic-0001", "density_kg_m3": 0.0822, "unit": "kg/m3"}
        return {
            "contract_version": "lame-trace-envelope.v1", "canonicalization": "lame-json-utf8-sortkeys.v1",
            "trace_id": "trace-synthetic-0001",
            "provenance": {
                "kind": "synthetic", "reference": "unit test synthetic fixture",
                "instrumentation": {"status": "unavailable", "reason": "no instrument used"},
                "calibration": {"status": "unavailable", "reason": "not supplied"},
                "uncertainty": {"status": "unavailable", "reason": "not supplied"},
            },
            "measurement": {**m, "data_sha256": sha256_hex(m)},
            "validation": {"status": "PASS", "checks": ["synthetic_fixture", "finite_value", "unit_contract"]},
            "transmission": {"transmission_id": "tx:trace-synthetic-0001", "target": "QHP",
                             "exact_qhp_input": raw_input, "input_sha256": sha256_hex(raw_input)},
            "model_execution": {"model_id": "QHP-PVT-PhysicsEngine-H2-Density", "model_version": "pvt-density-synthetic-v1",
                                 "execution_id": "exec-synthetic-0001", "consumed_input_sha256": sha256_hex(raw_input),
                                 "result": output, "result_sha256": sha256_hex(output)},
            "integrity": {"hash_algorithm": "SHA-256", "hash_scope": "canonical UTF-8 JSON bytes of each named object before its digest field is added"},
        }

    def test_validate_envelope_and_detect_tampering_or_missing_provenance(self):
        env = self.envelope()
        validate_v1_envelope(env)
        changed = json.loads(json.dumps(env))
        changed["measurement"]["value"] = 26.0
        with self.assertRaises(ValueError):
            validate_v1_envelope(changed)
        missing = json.loads(json.dumps(env))
        del missing["provenance"]["calibration"]
        with self.assertRaises(ValueError):
            validate_v1_envelope(missing)
        bad_unit = json.loads(json.dumps(env))
        bad_unit["measurement"]["unit"] = "fahrenheit"
        with self.assertRaises(ValueError):
            validate_v1_envelope(bad_unit)

    def test_qhp_runner_consumes_exact_canonical_input_and_returns_finite_result(self):
        payload = {"quantity": "temperature", "value": 298.15, "unit": "K",
                   "parameters": {"fluid_type": "H2", "pressure_pa": 101325}}
        raw = canonical_bytes(payload)
        runner = SyntheticPVTTemperatureRunner()
        result = runner.run(raw, execution_id="exec-qhp-test-0001")
        self.assertEqual(result.consumed_input_sha256, hashlib.sha256(raw).hexdigest())
        self.assertEqual(result.model_version, runner.model_version)
        self.assertEqual(result.execution_id, "exec-qhp-test-0001")
        self.assertEqual(result.output["execution_id"], result.execution_id)
        self.assertGreater(result.output["density_kg_m3"], 0)
        self.assertTrue(math.isfinite(result.output["density_kg_m3"]))
        self.assertIn("rho = P / (Z * R * T)", result.output["equation"])

    def test_qhp_runner_rejects_non_kelvin_and_missing_configuration(self):
        runner = SyntheticPVTTemperatureRunner()
        with self.assertRaises(ValueError):
            runner.run(canonical_bytes({"quantity": "temperature", "value": 25, "unit": "degC", "parameters": {"fluid_type": "H2", "pressure_pa": 101325}}), execution_id="exec-test")
        with self.assertRaises(ValueError):
            runner.run(canonical_bytes({"quantity": "temperature", "value": 298.15, "unit": "K", "parameters": {}}), execution_id="exec-test")

    def test_schema_and_vectors_match_imt_repository(self):
        imt = ROOT.parent / "imt"
        for name in ("lame-trace-envelope.v1.schema.json", "lame-trace-envelope.v1.vectors.json"):
            self.assertEqual((ROOT / "contracts" / name).read_bytes(), (imt / "contracts" / name).read_bytes())
            self.assertEqual((ROOT / "contracts" / name).read_bytes(), (ROOT.parent.parent / "shared-contract" / name).read_bytes())


if __name__ == "__main__":
    unittest.main()
