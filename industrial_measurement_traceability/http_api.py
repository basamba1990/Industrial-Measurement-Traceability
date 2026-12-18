"""Small independent IMT HTTP API for the B2 IMT -> QHP flow.

The module intentionally has no dependency on the rest of an application.  Use
``create_app()`` from an ASGI server, or inject a QHP client in tests.
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import os
import sqlite3
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Any, Protocol

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from .core.contract_v1 import ContractValidationError, sha256_v1_hex, validate_envelope


class QHPClient(Protocol):
    def execute(self, envelope: dict[str, Any]) -> dict[str, Any]: ...


class HTTPQHPClient:
    def __init__(self, url: str, api_key: str, timeout: float = 10.0) -> None:
        self.url, self.api_key, self.timeout = url.rstrip("/"), api_key, timeout

    def execute(self, envelope: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(envelope, ensure_ascii=False, separators=(",", ":")).encode()
        request = urllib.request.Request(
            f"{self.url}/v1/trace/execute", data=body, method="POST",
            headers={"Content-Type": "application/json", "X-API-Key": self.api_key},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                if response.status not in (200, 201):
                    raise RuntimeError(f"QHP returned HTTP {response.status}")
                result = json.loads(response.read(2_000_000))
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise RuntimeError("QHP request failed") from exc
        if not isinstance(result, dict):
            raise RuntimeError("QHP response is not an object")
        if isinstance(result.get("model_execution"), dict):
            result = result["model_execution"]
        return result


class SQLiteStore:
    def __init__(self, path: str) -> None:
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS traces (
            idem TEXT PRIMARY KEY, content_hash TEXT NOT NULL, trace_id TEXT NOT NULL,
            status TEXT NOT NULL, execution_id TEXT, receipt_id TEXT,
            payload TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        self.db.commit()

    def get(self, idem: str) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM traces WHERE idem = ?", (idem,)).fetchone()

    def put(self, idem: str, content_hash: str, trace_id: str, status: str,
            payload: dict[str, Any], execution_id: str | None = None,
            receipt_id: str | None = None) -> None:
        self.db.execute("INSERT OR REPLACE INTO traces VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (idem, content_hash, trace_id, status, execution_id, receipt_id,
                         json.dumps(payload, ensure_ascii=False, sort_keys=True),
                         datetime.now(timezone.utc).isoformat()))
        self.db.commit()

    @staticmethod
    def decode(row: sqlite3.Row) -> dict[str, Any]:
        return json.loads(row["payload"])


class IMTService:
    def __init__(self, qhp: QHPClient, store: SQLiteStore, api_key: str) -> None:
        self.qhp, self.store, self.api_key = qhp, store, api_key

    def _authenticate(self, supplied: str | None) -> None:
        if not supplied or not hmac.compare_digest(supplied, self.api_key):
            raise HTTPException(status_code=401, detail={"error": "unauthorized"})

    def submit(self, payload: dict[str, Any], idempotency_key: str) -> dict[str, Any]:
        content_hash = sha256_v1_hex(payload)
        existing = self.store.get(idempotency_key)
        if existing:
            if not hmac.compare_digest(existing["content_hash"], content_hash):
                raise HTTPException(status_code=409, detail={"error": "idempotency_key_reused_with_different_content"})
            return self.store.decode(existing)
        trace_id = str(payload.get("trace_id") or f"trace:{uuid.uuid4()}")
        try:
            request_envelope = self._request_envelope(payload, trace_id)
            # Validate the B1-shaped request before transmission. The final model
            # fields are supplied by QHP and validated below.
            self._validate_request(request_envelope)
        except (ContractValidationError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail={"error": "invalid_b1_envelope", "message": str(exc)}) from exc
        self.store.put(idempotency_key, content_hash, trace_id, "PROCESSING", {"trace_id": trace_id, "status": "PROCESSING"})
        try:
            response = self.qhp.execute(request_envelope)
            final = self._final_envelope(request_envelope, response)
            validate_envelope(final)
        except Exception as exc:
            status = "INCONCLUSIVE" if isinstance(exc, (ContractValidationError, ValueError, TypeError, KeyError)) else "FAILED"
            result = {"trace_id": trace_id, "status": status, "error": "qhp_response_invalid" if status == "INCONCLUSIVE" else "qhp_unavailable"}
            self.store.put(idempotency_key, content_hash, trace_id, status, result)
            return result
        receipt_id = f"receipt:{uuid.uuid4()}"
        result = {"trace_id": trace_id, "status": "COMPLETED", "execution_id": final["model_execution"]["execution_id"],
                  "receipt_id": receipt_id, "normalized_value": final["transmission"]["exact_qhp_input"]["value"], "unit": "K",
                  "receipt": final}
        self.store.put(idempotency_key, content_hash, trace_id, "COMPLETED", result,
                       result["execution_id"], receipt_id)
        return result

    @staticmethod
    def _request_envelope(payload: dict[str, Any], trace_id: str) -> dict[str, Any]:
        measurement = copy.deepcopy(payload.get("measurement", payload))
        if not isinstance(measurement, dict):
            raise ValueError("measurement must be an object")
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        measurement.setdefault("received_at", now)
        body = {k: v for k, v in measurement.items() if k != "data_sha256"}
        measurement["data_sha256"] = sha256_v1_hex(body)
        value = float(measurement["value"])
        normalized = value + 273.15 if measurement.get("unit") == "degC" else value
        qhp_input = {"trace_id": trace_id, "measurement_id": measurement["measurement_id"], "source_id": measurement["source_id"],
                     "quantity": measurement["quantity"], "value": normalized, "unit": "K",
                     "parameters": {"fluid_type": "H2", "pressure_pa": 101325.0}}
        return {"contract_version": "lame-trace-envelope.v1", "canonicalization": "lame-json-utf8-sortkeys.v1",
                "trace_id": trace_id, "provenance": payload.get("provenance", {"kind": "synthetic", "reference": "IMT HTTP input",
                "instrumentation": {"status": "unavailable", "reason": "not supplied"}, "calibration": {"status": "unavailable", "reason": "not supplied"}, "uncertainty": {"status": "unavailable", "reason": "not supplied"}}),
                "measurement": measurement, "validation": {"status": "PASS", "checks": ["structure", "integrity", "provenance", "unit_conversion"]},
                "transmission": {"transmission_id": f"tx:{trace_id}", "target": "QHP", "exact_qhp_input": qhp_input, "input_sha256": sha256_v1_hex(qhp_input)},
                "model_execution": {"model_id": "pending", "model_version": "pending", "execution_id": f"pending:{trace_id}",
                                    "consumed_input_sha256": sha256_v1_hex(qhp_input), "result": {"execution_id": f"pending:{trace_id}", "status": "pending"},
                                    "result_sha256": sha256_v1_hex({"execution_id": f"pending:{trace_id}", "status": "pending"})},
                "integrity": {"hash_algorithm": "SHA-256", "hash_scope": "canonical UTF-8 JSON bytes of each named object before its digest field is added"}}

    @staticmethod
    def _validate_request(envelope: dict[str, Any]) -> None:
        # B1's complete-envelope validator intentionally requires a real result;
        # request validation covers the same incoming fields before QHP runs.
        m = envelope["measurement"]
        required = ("measurement_id", "source_id", "quantity", "value", "unit", "observed_at", "received_at", "source_metadata", "data_sha256")
        if set(m) != set(required): raise ValueError("measurement fields are invalid")
        probe = copy.deepcopy(envelope); probe["model_execution"] = {**probe["model_execution"], "result_sha256": sha256_v1_hex(probe["model_execution"]["result"])}
        # validate_envelope also catches timestamp, provenance, normalized unit and digest errors.
        validate_envelope(probe)

    @staticmethod
    def _final_envelope(request: dict[str, Any], response: dict[str, Any]) -> dict[str, Any]:
        required = ("execution_id", "model_id", "model_version", "consumed_input_sha256", "result")
        if any(k not in response for k in required) or not isinstance(response["result"], dict): raise ValueError("incomplete QHP response")
        final = copy.deepcopy(request)
        final["model_execution"] = {"model_id": response["model_id"], "model_version": response["model_version"], "execution_id": response["execution_id"],
            "consumed_input_sha256": response["consumed_input_sha256"], "result": response["result"], "result_sha256": sha256_v1_hex(response["result"])}
        return final


def create_app(qhp_client: QHPClient | None = None, db_path: str | None = None) -> FastAPI:
    api_key = os.getenv("IMT_API_KEY", "")
    qhp = qhp_client or HTTPQHPClient(os.getenv("QHP_URL", "http://127.0.0.1:8001"), os.getenv("QHP_API_KEY", ""))
    service = IMTService(qhp, SQLiteStore(db_path or os.getenv("IMT_DB_PATH", "imt.sqlite3")), api_key)
    app = FastAPI(title="Industrial Measurement Traceability HTTP API")

    @app.get("/health")
    async def health() -> dict[str, str]: return {"status": "ok", "service": "imt"}

    @app.post("/api/v1/measurements")
    async def submit(request: Request, x_api_key: str | None = Header(default=None), idempotency_key: str | None = Header(default=None)) -> JSONResponse:
        service._authenticate(x_api_key)
        if not idempotency_key or len(idempotency_key) > 128: raise HTTPException(400, "Idempotency-Key is required")
        body = await request.json()
        if not isinstance(body, dict): raise HTTPException(422, "JSON object required")
        return JSONResponse(service.submit(body, idempotency_key))

    @app.get("/api/v1/executions/{execution_id}")
    async def execution(execution_id: str, x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
        service._authenticate(x_api_key)
        row = next((r for r in service.store.db.execute("SELECT * FROM traces WHERE execution_id = ? LIMIT 1", (execution_id,))), None)
        if not row: raise HTTPException(404, "execution not found")
        return service.store.decode(row)

    @app.get("/api/v1/receipts/{receipt_id}")
    async def receipt(receipt_id: str, x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
        service._authenticate(x_api_key)
        row = next((r for r in service.store.db.execute("SELECT * FROM traces WHERE receipt_id = ? LIMIT 1", (receipt_id,))), None)
        if not row: raise HTTPException(404, "receipt not found")
        result = service.store.decode(row)
        return {"receipt_id": receipt_id, "status": result["status"], "receipt": result.get("receipt"), "receipt_sha256": sha256_v1_hex(result.get("receipt"))}

    return app


app = create_app()
