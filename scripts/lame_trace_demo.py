#!/usr/bin/env python3
"""Run the local, synthetic IMT -> QHP -> IMT B1 demonstration.

No network, Supabase, industrial data, calibration certificate, or uncertainty
claim is involved. Event storage is the existing in-memory test store.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from typing import Any

REPO = Path(__file__).resolve().parents[1]
QHP_API = REPO.parent / "qhp" / "apps" / "api"
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(QHP_API))

from industrial_measurement_traceability.core.contract_v1 import canonical_v1_bytes, sha256_v1_hex, validate_envelope
from industrial_measurement_traceability.core.service import InMemoryAppendOnlyEventStore, MeasurementTraceService
from industrial_measurement_traceability.integrity.canonical import canonical_bytes as event_receipt_bytes
from industrial_measurement_traceability.models.contracts import ModelResult
from lame_trace_contract import SyntheticPVTTemperatureRunner, validate_v1_envelope


class IMTRunnerAdapter:
    """Adapt the QHP runner result to IMT's established runner protocol."""
    def __init__(self) -> None:
        self._runner = SyntheticPVTTemperatureRunner()
        self.model_version = self._runner.model_version
        self.runner_id = self._runner.runner_id

    def run(self, run_id: str, canonical_input: bytes, parameters: dict[str, Any]) -> ModelResult:
        qhp_result = self._runner.run(canonical_input, execution_id=run_id)
        if qhp_result.execution_id != run_id:
            raise ValueError("QHP returned a different execution_id")
        return ModelResult(run_id, qhp_result.model_version, qhp_result.output,
                           qhp_result.consumed_input_sha256, copy.deepcopy(parameters))


def build_demo() -> tuple[dict[str, Any], dict[str, Any]]:
    fixed_now = datetime(2026, 12, 17, 22, 30, 0, tzinfo=timezone.utc)
    clock = lambda: fixed_now
    store = InMemoryAppendOnlyEventStore()
    service = MeasurementTraceService(store, IMTRunnerAdapter(), clock=clock)
    synthetic_measurement = {
        "measurement_id": "measurement-synthetic-temperature-0001",
        "source_id": "source-synthetic-temperature-0001",
        "quantity": "temperature",
        "value": 25.0,
        "unit": "degC",
        "observed_at": "2026-12-17T22:29:58Z",
        "source_metadata": {"origin": "synthetic_fixture", "purpose": "local B1 demonstration"},
        "synthetic": True,
    }

    # Stable UUIDs make event IDs, run IDs and the receipt hash repeatable.
    uuid_values = iter(range(1, 100))
    stable_uuid = lambda: uuid.UUID(int=next(uuid_values))
    with patch.object(uuid, "uuid4", side_effect=stable_uuid):
        accepted = service.receive(synthetic_measurement, owner_id="local-b1-demo")
        if accepted["status"] != "ACCEPTED" or accepted["quality"]["status"] != "PASS":
            raise RuntimeError("IMT did not accept the synthetic measurement")
        record = service.execute(
            accepted["trace_id"], "local-b1-demo", expected_model_version="pvt-density-synthetic-v1",
            parameters={"fluid_type": "H2", "pressure_pa": 101325},
        )
        if record.status != "VERIFIED_SOFTWARE_TRACE":
            raise RuntimeError(f"IMT software trace status is {record.status}")

        measurement_data = {
            "measurement_id": accepted["measurement_id"], "source_id": accepted["source_id"],
            "quantity": accepted["quantity"], "value": accepted["original_value"],
            "unit": accepted["original_unit"], "observed_at": accepted["observed_at"],
            "received_at": accepted["received_at"], "source_metadata": accepted["source_metadata"],
        }
        transmitted_input = copy.deepcopy(record.transmitted_input)
        result = copy.deepcopy(record.output)
        envelope: dict[str, Any] = {
            "contract_version": "lame-trace-envelope.v1",
            "canonicalization": "lame-json-utf8-sortkeys.v1",
            "trace_id": accepted["trace_id"],
            "provenance": {
                "kind": "synthetic",
                "reference": "local synthetic B1 fixture; no physical acquisition",
                "instrumentation": {"status": "unavailable", "reason": "synthetic value; no instrument used"},
                "calibration": {"status": "unavailable", "reason": "no calibration information supplied"},
                "uncertainty": {"status": "unavailable", "reason": "no uncertainty information supplied"},
            },
            "measurement": {**measurement_data, "data_sha256": sha256_v1_hex(measurement_data)},
            "validation": {"status": "PASS", "checks": list(accepted["quality"]["checks"])},
            "transmission": {
                "transmission_id": f"tx:{accepted['trace_id']}", "target": "QHP",
                "exact_qhp_input": transmitted_input, "input_sha256": sha256_v1_hex(transmitted_input),
            },
            "model_execution": {
                "model_id": "QHP-PVT-PhysicsEngine-H2-Density",
                "model_version": record.model_version,
                "execution_id": record.run_id,
                "consumed_input_sha256": record.consumed_input_sha256,
                "result": result, "result_sha256": sha256_v1_hex(result),
            },
            "integrity": {
                "hash_algorithm": "SHA-256",
                "hash_scope": "canonical UTF-8 JSON bytes of each named object before its digest field is added",
            },
        }
        validate_envelope(envelope)
        validate_v1_envelope(envelope)
        envelope_digest = sha256_v1_hex(envelope)
        store.append(accepted["trace_id"], "local-b1-demo", "contract_envelope_finalized",
                     {"contract_version": envelope["contract_version"], "envelope_sha256": envelope_digest},
                     fixed_now.isoformat())
        final_record = asdict(service.receipt(accepted["trace_id"], "local-b1-demo"))
        if not final_record["event_chain_valid"] or final_record["status"] != "VERIFIED_SOFTWARE_TRACE":
            raise RuntimeError("IMT final evidence chain is invalid")
        receipt_body = {
            "receipt_version": "lame-trace-receipt.v1",
            "envelope": envelope,
            "envelope_sha256": envelope_digest,
            "software_trace": final_record,
            "claims": {
                "scope": "local synthetic deterministic software execution",
                "independent_model_execution_proof": False,
                "instrumentation_available": False,
                "calibration_available": False,
                "uncertainty_available": False,
                "physical_acquisition": False,
                "pccv": "not invoked",
                "storage": "in-memory test store; not durable production persistence",
            },
        }
        receipt = {**receipt_body, "receipt_sha256": sha256_v1_hex(receipt_body)}
        return receipt, final_record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REPO.parent / "artifacts" / "lame-trace-receipt.synthetic.json")
    args = parser.parse_args()
    receipt, _ = build_demo()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Preserve Python int/float spellings inside the legacy IMT event evidence;
    # the envelope and receipt digests themselves use the v1 canonicalizer.
    args.output.write_bytes(event_receipt_bytes(receipt) + b"\n")
    print(json.dumps({"status": receipt["software_trace"]["status"],
                      "trace_id": receipt["envelope"]["trace_id"],
                      "run_id": receipt["envelope"]["model_execution"]["execution_id"],
                      "density_kg_m3": receipt["envelope"]["model_execution"]["result"]["density_kg_m3"],
                      "receipt_sha256": receipt["receipt_sha256"], "output": str(args.output)}, indent=2))


if __name__ == "__main__":
    main()
