"""IMT P1 FastAPI surface for CSV imports backed by Supabase/PostgreSQL.

Security model (enforced here, mirrored by RLS in PostgreSQL):
- Every route requires a Supabase Auth JWT (``Authorization: Bearer ...``).
  The JWT is verified through an injected verifier; in production this
  calls Supabase Auth (``GET /auth/v1/user``) with the anon key, or
  validates the ES256 signature against the project JWKS. The
  ``service_role`` key is never accepted from, nor sent to, the client.
- The organization is resolved server-side from ``imt.profiles`` for the
  authenticated ``auth.uid()``. ``organization_id`` supplied by the client
  is ignored for authorization (a client-supplied value that contradicts
  the server-side profile is rejected, never trusted). ``user_metadata``
  is never used for authorization.
- The frontend never writes directly to the ``imt`` tables: all reads and
  writes go through this backend, which scopes every query by the
  server-resolved organization.
- SHA-256 digests are integrity checks only: they are not signatures and
  do not make evidence immutable.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import re
import tempfile
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from .core.contract_v1 import sha256_v1_hex
from .csv_ingestion.contracts import ColumnSpec, CsvImportSpec, TimestampSpec
from .csv_ingestion.service import CsvImportError, CsvIngestionService
from .millet_demo.excel_io import ExcelImportError, inspect_workbook, sheet_to_csv_bytes
from .monitoring.routes import build_monitoring_router
from .monitoring.service import MonitoringService
from .scientific_data.configuration import ScientificDatasetSchema
from .storage.memory_repository import MemoryIMTRepository
from .onboarding import MemoryOnboardingStore, OnboardingService, build_onboarding_router

_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_MAX_UPLOAD_BYTES = 25 * 1024 * 1024
_EXCEL_MAGIC = b"PK\x03\x04"
_NAIVE_DT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _normalize_excel_timestamp_csv(csv_bytes: bytes, timestamp_column: str,
                                   date_only_columns: tuple[str, ...] = ()) -> bytes:
    """Normalise les dates Excel selon le type déclaré dans le spec.

    Conversions documentées, limitées aux colonnes concernées :
    - colonne horodatage du spec : ``YYYY-MM-DDTHH:MM:SS`` -> ``...Z`` et
      ``YYYY-MM-DD`` -> ``...T00:00:00Z`` (le pipeline exige un fuseau) ;
    - colonnes ``date`` du schéma : un datetime Excel à minuit est ramené à
      ``YYYY-MM-DD`` (le schéma date refuse l'heure).
    Aucune autre cellule n'est modifiée ; le .xlsx source n'est jamais altéré.
    """
    import csv as _csv
    import io as _io

    text = csv_bytes.decode("utf-8")
    reader = _csv.reader(_io.StringIO(text))
    rows = list(reader)
    if not rows:
        return csv_bytes
    headers = rows[0]
    idx = headers.index(timestamp_column) if timestamp_column in headers else None
    date_idx = [headers.index(c) for c in date_only_columns if c in headers]
    for row in rows[1:]:
        if idx is not None and idx < len(row):
            value = row[idx].strip()
            if _NAIVE_DT_RE.match(value):
                row[idx] = value + "Z"
            elif _DATE_ONLY_RE.match(value):
                row[idx] = value + "T00:00:00Z"
        for j in date_idx:
            if j < len(row):
                value = row[j].strip()
                if _NAIVE_DT_RE.match(value) and value.endswith("T00:00:00"):
                    row[j] = value[:10]
    buf = _io.StringIO()
    writer = _csv.writer(buf, lineterminator="\n")
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


class TokenVerifier(Protocol):
    """Resolve a Supabase Auth access token to an auth user id."""

    def verify(self, token: str) -> str | None:
        ...


class StaticTokenVerifier:
    """Test/local verifier mapping exact tokens to user ids.

    Production deployments inject a verifier backed by Supabase Auth
    (JWKS signature validation or ``GET {SUPABASE_URL}/auth/v1/user``).
    """

    def __init__(self, tokens: dict[str, str]) -> None:
        self._tokens = dict(tokens)

    def verify(self, token: str) -> str | None:
        if not isinstance(token, str) or not token:
            return None
        for known, user_id in self._tokens.items():
            if hmac.compare_digest(token, known):
                return user_id
        return None


class SupabaseTokenVerifier:
    """Production verifier: validate the user JWT against Supabase Auth.

    Calls ``GET {supabase_url}/auth/v1/user`` with the project anon/
    publishable key and the caller's access token. Only a token that
    Supabase itself resolves to a user id is accepted; ``service_role``
    tokens presented by a client are rejected (role != authenticated).
    The anon key here is the public publishable key, never service_role.
    """

    def __init__(self, supabase_url: str, anon_key: str, *, timeout: float = 10.0) -> None:
        if not supabase_url or not anon_key:
            raise ValueError("supabase_url and anon_key are required for JWT verification")
        self.supabase_url = supabase_url.rstrip("/")
        self.anon_key = anon_key
        self.timeout = timeout

    def verify(self, token: str) -> str | None:
        if not isinstance(token, str) or not token:
            return None
        import urllib.error
        import urllib.request

        request = urllib.request.Request(
            f"{self.supabase_url}/auth/v1/user",
            headers={
                "apikey": self.anon_key,
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                if response.status != 200:
                    return None
                payload = json.loads(response.read(1_000_000))
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            return None
        if not isinstance(payload, dict):
            return None
        user_id = payload.get("id")
        # service_role callers must never be treated as end users.
        if payload.get("role") not in (None, "authenticated"):
            return None
        return str(user_id) if user_id else None

    def verified_email_for_token(self, token: str) -> str | None:
        """Return only an Auth-confirmed address from the supplied bearer token."""
        if not isinstance(token, str) or not token:
            return None
        import urllib.error
        import urllib.request
        request = urllib.request.Request(
            f"{self.supabase_url}/auth/v1/user",
            headers={"apikey": self.anon_key, "Authorization": f"Bearer {token}", "Accept": "application/json"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                if response.status != 200:
                    return None
                payload = json.loads(response.read(1_000_000))
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            return None
        if not isinstance(payload, dict) or payload.get("role") not in (None, "authenticated"):
            return None
        email = payload.get("email")
        if not email or not (payload.get("email_confirmed_at") or payload.get("confirmed_at")):
            return None
        return str(email).strip().casefold()


def make_storage_uploader(
    supabase_url: str, service_role_key: str, *, bucket: str = "imt-imports", timeout: float = 30.0
):
    """Server-side uploader pushing source CSVs to the private bucket.

    Uses the service_role key **only** on the server. Object path:
    ``<organization_id>/<import_id>/<filename>`` — the same convention
    enforced by the Storage RLS policies.
    """
    if not supabase_url or not service_role_key:
        raise ValueError("supabase_url and service_role_key are required (server-side only)")
    base = supabase_url.rstrip("/")

    def upload(organization_id: str, import_id: str, filename: str, content: bytes) -> str:
        import urllib.error
        import urllib.request

        safe_name = Path(filename).name or "import.csv"
        path = f"{organization_id}/{import_id}/{safe_name}"
        request = urllib.request.Request(
            f"{base}/storage/v1/object/{bucket}/{path}",
            data=content,
            headers={
                "apikey": service_role_key,
                "Authorization": f"Bearer {service_role_key}",
                "Content-Type": "text/csv",
                "x-upsert": "true",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if response.status not in (200, 201):
                    raise RuntimeError(f"storage upload HTTP {response.status}")
                response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError("storage upload failed") from exc
        return path

    return upload


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def spec_from_json(raw: dict[str, Any]) -> CsvImportSpec:
    """Build a CsvImportSpec from a JSON mapping (client-supplied spec)."""
    if not isinstance(raw, dict):
        raise CsvImportError("spec must be an object")
    columns_raw = raw.get("columns")
    if not isinstance(columns_raw, list) or not columns_raw:
        raise CsvImportError("spec.columns must be a non-empty array")
    columns = tuple(
        ColumnSpec(
            source=str(c["source"]),
            target=str(c["target"]),
            required=bool(c.get("required", True)),
            value_type=str(c.get("value_type", "string")),
            unit=c.get("unit"),
            unit_policy=str(c.get("unit_policy", "normalize")),
        )
        for c in columns_raw
    )
    ts = raw.get("timestamp") or {}
    return CsvImportSpec(
        version=str(raw.get("version", "imt-csv-import.v1")),
        columns=columns,
        timestamp=TimestampSpec(
            column=str(ts.get("column", "")),
            historical_naive=bool(ts.get("historical_naive", False)),
            output_format=str(ts.get("output_format", "preserve")),
        ),
        delimiter=str(raw.get("delimiter", ",")),
        encoding=str(raw.get("encoding", "utf-8")),
        reference_column=raw.get("reference_column"),
        tolerance=raw.get("tolerance"),
        allow_extra_columns=bool(raw.get("allow_extra_columns", False)),
        reference_unit=raw.get("reference_unit"),
        tolerance_unit=raw.get("tolerance_unit"),
        max_bytes=raw.get("max_bytes"),
        max_rows=raw.get("max_rows"),
    )


class ScientificSchemaIntegrityError(ValueError):
    """Stored scientific schema is unreadable or its digest does not match."""


class SupabaseImportService:
    """Orchestrates P0 CSV ingestion and persists evidence per organization."""

    def __init__(
        self,
        repository: MemoryIMTRepository,
        verifier: TokenVerifier,
        *,
        storage_uploader: Any | None = None,
    ) -> None:
        self.repository = repository
        self.verifier = verifier
        self.csv_service = CsvIngestionService()
        # Optional callable (organization_id, import_id, filename, bytes)
        # -> storage path, used in production to push the source file to
        # the private `imt-imports` bucket via the service_role key
        # (server-side only). None disables the upload (local/tests).
        self.storage_uploader = storage_uploader

    # Compteurs mémoire du démonstrateur mil (non persistés en base :
    # honnêtement limités à la durée de vie du processus de démo).
    _demo_analysis_counts: dict[str, int] = {}
    _demo_quality_counts: dict[str, int] = {}

    def create_scientific_schema(
        self, *, user_id: str, organization_id: str, project_id: str, payload: Any
    ) -> dict[str, Any]:
        project = self.repository.get_monitoring_row(organization_id, "projects", project_id)
        if project is None:
            raise HTTPException(status_code=404, detail={"error": "monitoring_project_not_found"})
        try:
            schema = ScientificDatasetSchema.from_dict(payload)
            schema_json = schema.to_dict()
            if len(json.dumps(schema_json, ensure_ascii=False, sort_keys=True).encode("utf-8")) > 1_000_000:
                raise ValueError("scientific schema exceeds the persisted contract size limit")
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail={"error": "invalid_scientific_schema"}) from exc
        row = {
            "organization_id": organization_id,
            "project_id": project_id,
            "schema_id": schema.schema_id,
            "version": schema.version,
            "discipline_id": schema.discipline_id,
            "title": schema.title,
            "contract_version": schema.contract_version,
            "schema_sha256": sha256_v1_hex(schema_json),
            "schema_json": schema_json,
            "created_by": user_id,
            "created_at": _now(),
        }
        try:
            stored = self.repository.create_scientific_schema(row)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail={"error": "scientific_schema_version_exists"}) from exc
        return self._scientific_schema_response(stored)

    @staticmethod
    def _scientific_schema_response(row: dict[str, Any]) -> dict[str, Any]:
        schema_json = row.get("schema_json")
        if isinstance(schema_json, str):
            schema_json = json.loads(schema_json)
        created_at = row.get("created_at")
        if hasattr(created_at, "isoformat"):
            created_at = created_at.isoformat().replace("+00:00", "Z")
        return {
            "scientific_schema_id": str(row["id"]),
            "organization_id": str(row["organization_id"]),
            "project_id": str(row["project_id"]),
            "schema_id": row["schema_id"],
            "version": row["version"],
            "discipline_id": row["discipline_id"],
            "title": row["title"],
            "contract_version": row["contract_version"],
            "schema_sha256": str(row["schema_sha256"]).strip(),
            "schema": schema_json,
            "created_at": created_at,
        }

    def list_scientific_schemas(self, organization_id: str, project_id: str) -> list[dict[str, Any]]:
        project = self.repository.get_monitoring_row(organization_id, "projects", project_id)
        if project is None:
            raise HTTPException(status_code=404, detail={"error": "monitoring_project_not_found"})
        return [
            self._scientific_schema_response(row)
            for row in self.repository.list_scientific_schemas(organization_id, project_id)
        ]

    # -- protocols / experiments -------------------------------------------------
    _PROTOCOL_CODE_RE = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
    _VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
    _PROTOCOL_STATUSES = {"draft", "active", "suspended", "completed", "closed"}
    _EXPERIMENT_STATUSES = {"planned", "running", "completed", "suspended", "cancelled"}

    @staticmethod
    def _iso(value: Any) -> Any:
        if hasattr(value, "isoformat"):
            return value.isoformat().replace("+00:00", "Z")
        return value

    @staticmethod
    def _protocol_response(row: dict[str, Any]) -> dict[str, Any]:
        protocol_json = row.get("protocol_json")
        if isinstance(protocol_json, str):
            protocol_json = json.loads(protocol_json)
        return {
            "protocol_id": str(row["id"]),
            "organization_id": str(row["organization_id"]),
            "project_id": str(row["project_id"]),
            "code": row["code"],
            "version": row["version"],
            "title": row["title"],
            "description": row.get("description"),
            "contract_version": row["contract_version"],
            "protocol_sha256": str(row["protocol_sha256"]).strip(),
            "status": row.get("status", "draft"),
            "protocol": protocol_json,
            "created_at": SupabaseImportService._iso(row.get("created_at")),
        }

    @staticmethod
    def _experiment_response(row: dict[str, Any]) -> dict[str, Any]:
        sha = row.get("scientific_schema_sha256")
        return {
            "experiment_id": str(row["id"]),
            "organization_id": str(row["organization_id"]),
            "project_id": str(row["project_id"]),
            "protocol_id": str(row["protocol_id"]),
            "protocol_version": row["protocol_version"],
            "scientific_schema_id": str(row["scientific_schema_id"]) if row.get("scientific_schema_id") else None,
            "scientific_schema_version": row.get("scientific_schema_version"),
            "scientific_schema_sha256": str(sha).strip() if sha else None,
            "code": row["code"],
            "title": row["title"],
            "status": row.get("status", "planned"),
            "started_on": SupabaseImportService._iso(row.get("started_on")),
            "ended_on": SupabaseImportService._iso(row.get("ended_on")),
            "created_at": SupabaseImportService._iso(row.get("created_at")),
        }

    def create_protocol(self, *, user_id: str, organization_id: str, project_id: str, payload: Any) -> dict[str, Any]:
        project = self.repository.get_monitoring_row(organization_id, "projects", project_id)
        if project is None:
            raise HTTPException(status_code=404, detail={"error": "monitoring_project_not_found"})
        def _invalid() -> HTTPException:
            return HTTPException(status_code=422, detail={"error": "invalid_protocol"})
        if not isinstance(payload, dict):
            raise _invalid()
        code = payload.get("code")
        version = payload.get("version")
        title = payload.get("title")
        description = payload.get("description")
        protocol_json = payload.get("protocol")
        status = payload.get("status", "draft")
        contract_version = payload.get("contract_version", "imt-protocol.v1")
        if not isinstance(code, str) or not self._PROTOCOL_CODE_RE.fullmatch(code):
            raise _invalid()
        if not isinstance(version, str) or not self._VERSION_RE.fullmatch(version):
            raise _invalid()
        if not isinstance(title, str) or not (1 <= len(title.strip()) <= 200):
            raise _invalid()
        if description is not None and (not isinstance(description, str) or len(description) > 2000):
            raise _invalid()
        if contract_version != "imt-protocol.v1":
            raise _invalid()
        if status not in self._PROTOCOL_STATUSES:
            raise _invalid()
        if not isinstance(protocol_json, dict):
            raise _invalid()
        if len(json.dumps(protocol_json, ensure_ascii=False, sort_keys=True).encode("utf-8")) > 1_000_000:
            raise _invalid()
        row = {
            "organization_id": organization_id,
            "project_id": project_id,
            "code": code,
            "version": version,
            "title": title,
            "description": description,
            "contract_version": contract_version,
            "protocol_sha256": sha256_v1_hex(protocol_json),
            "protocol_json": protocol_json,
            "status": status,
            "created_by": user_id,
            "created_at": _now(),
        }
        try:
            stored = self.repository.create_protocol(row)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail={"error": "protocol_version_exists"}) from exc
        return self._protocol_response(stored)

    def get_protocol(self, organization_id: str, protocol_id: str) -> dict[str, Any]:
        row = self.repository.get_protocol(organization_id, protocol_id)
        if row is None:
            raise HTTPException(status_code=404, detail={"error": "protocol_not_found"})
        return self._protocol_response(row)

    def list_protocols(self, organization_id: str, project_id: str) -> list[dict[str, Any]]:
        project = self.repository.get_monitoring_row(organization_id, "projects", project_id)
        if project is None:
            raise HTTPException(status_code=404, detail={"error": "monitoring_project_not_found"})
        return [self._protocol_response(row) for row in self.repository.list_protocols(organization_id, project_id)]

    def create_experiment(self, *, user_id: str, organization_id: str, payload: Any) -> dict[str, Any]:
        def _invalid(code: str = "invalid_experiment") -> HTTPException:
            return HTTPException(status_code=422, detail={"error": code})
        if not isinstance(payload, dict):
            raise _invalid()
        project_id = payload.get("project_id")
        protocol_id = payload.get("protocol_id")
        code = payload.get("code")
        title = payload.get("title")
        if not all(isinstance(v, str) and v for v in (project_id, protocol_id)):
            raise _invalid()
        if not isinstance(code, str) or not (1 <= len(code.strip()) <= 64):
            raise _invalid()
        if not isinstance(title, str) or not (1 <= len(title.strip()) <= 200):
            raise _invalid()
        status = payload.get("status", "planned")
        if status not in self._EXPERIMENT_STATUSES:
            raise _invalid()
        started_on = payload.get("started_on")
        ended_on = payload.get("ended_on")
        for value in (started_on, ended_on):
            if value is not None:
                if not isinstance(value, str):
                    raise _invalid()
                try:
                    datetime.strptime(value, "%Y-%m-%d")
                except ValueError as exc:
                    raise _invalid() from exc
        if started_on and ended_on and ended_on < started_on:
            raise _invalid()
        project = self.repository.get_monitoring_row(organization_id, "projects", project_id)
        if project is None:
            raise HTTPException(status_code=404, detail={"error": "monitoring_project_not_found"})
        protocol_row = self.repository.get_protocol(organization_id, protocol_id)
        if protocol_row is None:
            raise HTTPException(status_code=404, detail={"error": "protocol_not_found"})
        if str(protocol_row.get("project_id")) != str(project_id):
            raise _invalid("experiment_protocol_mismatch")
        protocol_version = str(protocol_row["version"])
        if payload.get("protocol_version") is not None and str(payload["protocol_version"]) != protocol_version:
            raise _invalid("experiment_protocol_mismatch")
        schema_id = payload.get("scientific_schema_id")
        schema_row = None
        schema_version = None
        schema_sha = None
        if schema_id is not None:
            if not isinstance(schema_id, str) or not schema_id:
                raise _invalid()
            schema_row = self.repository.get_scientific_schema(organization_id, schema_id)
            if schema_row is None:
                raise HTTPException(status_code=404, detail={"error": "scientific_schema_not_found"})
            if str(schema_row.get("project_id")) != str(project_id):
                raise _invalid("experiment_schema_mismatch")
            schema_version = str(schema_row["version"])
            schema_sha = str(schema_row["schema_sha256"]).strip()
            if payload.get("scientific_schema_version") is not None and str(payload["scientific_schema_version"]) != schema_version:
                raise _invalid("experiment_schema_mismatch")
            if payload.get("scientific_schema_sha256") is not None and str(payload["scientific_schema_sha256"]).strip() != schema_sha:
                raise _invalid("experiment_schema_mismatch")
        row = {
            "organization_id": organization_id,
            "project_id": project_id,
            "protocol_id": protocol_id,
            "protocol_version": protocol_version,
            "scientific_schema_id": str(schema_row["id"]) if schema_row else None,
            "scientific_schema_version": schema_version,
            "scientific_schema_sha256": schema_sha,
            "code": code,
            "title": title,
            "status": status,
            "started_on": started_on,
            "ended_on": ended_on,
            "created_by": user_id,
            "created_at": _now(),
        }
        try:
            stored = self.repository.create_experiment(row)
        except ValueError as exc:
            message = str(exc)
            if "already exists" in message:
                raise HTTPException(status_code=409, detail={"error": "experiment_code_exists"}) from exc
            raise _invalid("experiment_protocol_mismatch") from exc
        return self._experiment_response(stored)

    def get_experiment(self, organization_id: str, experiment_id: str) -> dict[str, Any]:
        row = self.repository.get_experiment(organization_id, experiment_id)
        if row is None:
            raise HTTPException(status_code=404, detail={"error": "experiment_not_found"})
        return self._experiment_response(row)

    def list_experiments(self, organization_id: str, project_id: str) -> list[dict[str, Any]]:
        project = self.repository.get_monitoring_row(organization_id, "projects", project_id)
        if project is None:
            raise HTTPException(status_code=404, detail={"error": "monitoring_project_not_found"})
        return [self._experiment_response(row) for row in self.repository.list_experiments(organization_id, project_id)]

    # -- authentication / authorization ------------------------------------
    def authenticate(self, authorization: str | None) -> str:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail={"error": "unauthorized"})
        user_id = self.verifier.verify(authorization.removeprefix("Bearer ").strip())
        if not user_id:
            raise HTTPException(status_code=401, detail={"error": "unauthorized"})
        return user_id

    def resolve_organization(self, user_id: str, requested: str | None) -> str:
        """Server-side organization resolution; never trusts the client."""
        organizations = self.repository.organizations_for_user(user_id)
        if not organizations:
            raise HTTPException(status_code=403, detail={"error": "no_organization_membership"})
        if requested is not None:
            if requested not in organizations:
                raise HTTPException(status_code=403, detail={"error": "organization_not_authorized"})
            return requested
        if len(organizations) != 1:
            raise HTTPException(status_code=400, detail={"error": "organization_id_required"})
        return organizations[0]

    def require_write(self, user_id: str, organization_id: str) -> None:
        """Require an active tenant profile with a role allowed to mutate data."""
        lookup = getattr(self.repository, "profile_for_user_organization", None)
        profile = lookup(user_id, organization_id) if callable(lookup) else None
        if not profile:
            raise HTTPException(status_code=403, detail={"error": "organization_not_authorized"})
        role = profile.get("role")
        if role not in {"owner", "admin", "member", "viewer"}:
            raise HTTPException(status_code=403, detail={"error": "invalid_organization_role"})
        if role == "viewer":
            raise HTTPException(status_code=403, detail={"error": "insufficient_permissions"})

    def _owned_import(self, organization_id: str, import_id: str) -> dict[str, Any]:
        row = self.repository.get_import(organization_id, import_id)
        if row is None:
            # Indistinguishable from "does not exist": no cross-org leakage.
            raise HTTPException(status_code=404, detail={"error": "import_not_found"})
        return row

    # -- import --------------------------------------------------------------
    def create_import(
        self,
        *,
        user_id: str,
        organization_id: str,
        filename: str,
        content: bytes,
        spec: CsvImportSpec,
        idempotency_key: str | None,
        project_id: str | None = None,
        scientific_schema_id: str | None = None,
        experiment_id: str | None = None,
        protocol_id: str | None = None,
        excel_sheet: str | None = None,
    ) -> dict[str, Any]:
        if len(content) > _MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail={"error": "file_too_large"})
        is_excel = content[:4] == _EXCEL_MAGIC or filename.lower().endswith(".xlsx")
        if is_excel and not excel_sheet:
            raise HTTPException(status_code=400, detail={"error": "excel_sheet_required"})
        pipeline_content = content
        excel_metadata: dict[str, Any] = {}
        converted_excel: bytes | None = None
        if is_excel:
            try:
                converted_excel = sheet_to_csv_bytes(content, excel_sheet or "")
            except ExcelImportError as exc:
                message = str(exc)
                code = "excel_sheet_not_found" if "not found" in message else "invalid_excel_file"
                raise HTTPException(status_code=422, detail={"error": code, "detail": message[:300]}) from exc
            excel_metadata = {
                "source_format": "xlsx",
                "excel_sheet": excel_sheet,
                "source_file_sha256": hashlib.sha256(content).hexdigest(),
                "source_filename": filename,
                "transformations": [
                    "Feuille Excel convertie en CSV texte (dates ISO, nombres décimaux, vides conservés) puis pipeline CSV existant.",
                    "Colonne horodatage du spec : fuseau UTC explicite ajouté aux valeurs Excel sans fuseau (Z), aucune autre cellule modifiée.",
                    "Colonnes de type date du schéma : datetime Excel à minuit ramené à YYYY-MM-DD.",
                ],
            }
        if (project_id is None) != (scientific_schema_id is None):
            raise HTTPException(status_code=422, detail={"error": "scientific_link_required"})
        if (experiment_id is None) != (protocol_id is None):
            raise HTTPException(status_code=422, detail={"error": "experiment_link_required"})
        schema_row = None
        dataset_schema = None
        scientific_reference = None
        if scientific_schema_id is not None and project_id is not None:
            schema_row = self.repository.get_scientific_schema(organization_id, scientific_schema_id)
            if schema_row is None or str(schema_row.get("project_id")) != str(project_id):
                raise HTTPException(status_code=404, detail={"error": "scientific_schema_not_found"})
            stored_schema = schema_row.get("schema_json")
            if isinstance(stored_schema, str):
                try:
                    stored_schema = json.loads(stored_schema)
                except json.JSONDecodeError as exc:
                    raise HTTPException(status_code=409, detail={"error": "scientific_schema_integrity_error"}) from exc
            try:
                dataset_schema = ScientificDatasetSchema.from_dict(stored_schema)
                expected_hash = sha256_v1_hex(dataset_schema.to_dict())
                if not hmac.compare_digest(expected_hash, str(schema_row.get("schema_sha256", "")).strip()):
                    raise ScientificSchemaIntegrityError("stored schema hash mismatch")
            except ScientificSchemaIntegrityError as exc:
                raise HTTPException(status_code=409, detail={"error": "scientific_schema_integrity_error"}) from exc
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=409, detail={"error": "scientific_schema_integrity_error"}) from exc
            try:
                self.csv_service.validate_spec(spec)
                self.csv_service.validate_schema_binding(spec, dataset_schema)
            except (TypeError, ValueError, CsvImportError) as exc:
                raise HTTPException(status_code=422, detail={"error": "scientific_schema_mapping_invalid"}) from exc
            scientific_reference = {
                "project_id": str(project_id),
                "scientific_schema_id": str(schema_row["id"]),
                "schema_id": dataset_schema.schema_id,
                "version": dataset_schema.version,
                "schema_sha256": str(schema_row["schema_sha256"]).strip(),
                "contract_version": dataset_schema.contract_version,
            }
        experiment_reference = None
        protocol_reference = None
        if experiment_id is not None and protocol_id is not None:
            if project_id is None or scientific_schema_id is None:
                raise HTTPException(status_code=422, detail={"error": "scientific_link_required"})
            experiment_row = self.repository.get_experiment(organization_id, experiment_id)
            if experiment_row is None:
                raise HTTPException(status_code=404, detail={"error": "experiment_not_found"})
            if str(experiment_row.get("protocol_id")) != str(protocol_id):
                raise HTTPException(status_code=422, detail={"error": "experiment_protocol_mismatch"})
            if str(experiment_row.get("project_id")) != str(project_id):
                raise HTTPException(status_code=422, detail={"error": "experiment_protocol_mismatch"})
            protocol_row = self.repository.get_protocol(organization_id, protocol_id)
            if protocol_row is None or str(protocol_row.get("project_id")) != str(project_id):
                raise HTTPException(status_code=404, detail={"error": "protocol_not_found"})
            if experiment_row.get("scientific_schema_id") is not None:
                if (
                    str(experiment_row.get("scientific_schema_id")) != str(scientific_schema_id)
                    or str(experiment_row.get("scientific_schema_version")) != str(scientific_reference["version"])
                    or str(experiment_row.get("scientific_schema_sha256", "")).strip() != scientific_reference["schema_sha256"]
                ):
                    raise HTTPException(status_code=422, detail={"error": "experiment_schema_mismatch"})
            protocol_reference = {
                "protocol_id": str(protocol_row["id"]),
                "code": protocol_row["code"],
                "version": str(protocol_row["version"]),
                "protocol_sha256": str(protocol_row["protocol_sha256"]).strip(),
                "contract_version": protocol_row["contract_version"],
            }
            experiment_reference = {
                "experiment_id": str(experiment_row["id"]),
                "code": experiment_row["code"],
                "project_id": str(experiment_row["project_id"]),
                "protocol_id": str(experiment_row["protocol_id"]),
                "protocol_version": str(experiment_row["protocol_version"]),
                "scientific_schema_id": str(experiment_row["scientific_schema_id"]) if experiment_row.get("scientific_schema_id") else None,
                "scientific_schema_version": experiment_row.get("scientific_schema_version"),
                "scientific_schema_sha256": str(experiment_row["scientific_schema_sha256"]).strip() if experiment_row.get("scientific_schema_sha256") else None,
            }
        if converted_excel is not None:
            _date_cols: tuple[str, ...] = ()
            if dataset_schema is not None:
                _date_cols = tuple(
                    v.key for v in dataset_schema.variables if v.value_type == "date"
                )
            pipeline_content = _normalize_excel_timestamp_csv(converted_excel, spec.timestamp.column, _date_cols)
        request_digest = content
        if is_excel:
            request_digest += b"\x00excel\x00" + str(excel_sheet).encode("utf-8")
        if scientific_reference is not None:
            request_digest += b"\x00" + str(project_id).encode() + b"\x00" + str(scientific_schema_id).encode()
        if experiment_reference is not None:
            request_digest += (
                b"\x00" + str(experiment_id).encode()
                + b"\x00" + str(protocol_id).encode()
                + b"\x00" + str(protocol_reference["version"]).encode()
                + b"\x00" + protocol_reference["protocol_sha256"].encode()
            )
        content_hash = hashlib.sha256(request_digest).hexdigest()

        if idempotency_key is not None:
            if not _IDEMPOTENCY_RE.fullmatch(idempotency_key):
                raise HTTPException(status_code=400, detail={"error": "invalid_idempotency_key"})
            claimed, existing = self.repository.claim_idempotency(
                organization_id, idempotency_key, content_hash
            )
            if not claimed:
                if not hmac.compare_digest(existing["content_hash"], content_hash):
                    raise HTTPException(
                        status_code=409,
                        detail={"error": "idempotency_key_reused_with_different_content"},
                    )
                if existing["status"] == "COMPLETED" and existing.get("response_json"):
                    return existing["response_json"]
                raise HTTPException(status_code=409, detail={"error": "import_in_progress"})

        import_id = str(uuid.uuid4())
        trace_id = f"csv:{uuid.uuid4()}"
        import_row: dict[str, Any] = {
            "id": import_id,
            "organization_id": organization_id,
            "created_by": user_id,
            "trace_id": trace_id,
            "status": "PROCESSING",
            "result_status": None,
            "contract_version": spec.version,
            "source_filename": filename,
            "source_sha256_initial": None,
            "source_sha256_final": None,
            "source_size_bytes": len(content),
            "row_count": None,
            "accepted_count": None,
            "rejected_count": None,
            "comparison_pass_count": None,
            "comparison_fail_count": None,
            "comparison_not_applicable_count": None,
            "report_sha256": None,
            "storage_path": None,
            "spec_json": asdict(spec),
            "metadata": dict(excel_metadata),
            "scientific_project_id": scientific_reference["project_id"] if scientific_reference else None,
            "scientific_schema_id": scientific_reference["scientific_schema_id"] if scientific_reference else None,
            "scientific_schema_version": scientific_reference["version"] if scientific_reference else None,
            "scientific_schema_sha256": scientific_reference["schema_sha256"] if scientific_reference else None,
            "experiment_id": str(experiment_id) if experiment_id else None,
            "protocol_id": str(protocol_id) if protocol_id else None,
            "created_at": _now(),
            "updated_at": _now(),
            "completed_at": None,
        }
        self.repository.create_import(import_row)

        storage_path: str | None = None
        if self.storage_uploader is not None:
            safe_name = Path(filename).name or "import.csv"
            storage_path = self.storage_uploader(
                organization_id, import_id, safe_name, content
            )
            self.repository.update_import(
                organization_id, import_id, {"storage_path": storage_path}
            )

        try:
            with tempfile.TemporaryDirectory(prefix="imt-import-") as tmp:
                csv_path = Path(tmp) / "source.csv"
                csv_path.write_bytes(pipeline_content)
                result = self.csv_service.import_file(
                    csv_path, spec, owner_id=organization_id, dataset_schema=dataset_schema
                )
        except CsvImportError as exc:
            self.repository.update_import(
                organization_id,
                import_id,
                {"status": "FAILED", "completed_at": _now(), "metadata": {**excel_metadata, "error": str(exc)[:200]}},
            )
            raise HTTPException(status_code=422, detail={"error": "invalid_import_spec"}) from exc

        report_json_text = self.csv_service.json_report(result)
        report_json = json.loads(report_json_text)
        now = _now()
        self.repository.update_import(
            organization_id,
            import_id,
            {
                "trace_id": result.receipt.trace_id,
                "status": "COMPLETED",
                "result_status": result.status,
                "source_sha256_initial": result.source_sha256_initial,
                "source_sha256_final": result.source_sha256_final,
                "row_count": result.row_count,
                "accepted_count": result.accepted_count,
                "rejected_count": result.rejected_count,
                "comparison_pass_count": result.comparison_pass_count,
                "comparison_fail_count": result.comparison_fail_count,
                "comparison_not_applicable_count": result.comparison_not_applicable_count,
                "report_sha256": result.report_sha256,
                "metadata": {**excel_metadata, **dict(result.metadata), **({"source_file_sha256": excel_metadata["source_file_sha256"], "excel_sheet": excel_metadata["excel_sheet"], "source_format": "xlsx"} if excel_metadata else {})},
                "completed_at": now,
            },
        )
        self.repository.add_records(
            organization_id,
            import_id,
            [
                {
                    "row_number": int(record["row"]),
                    "raw_json": record.get("raw", {}),
                    "mapped_json": record.get("mapped", {}),
                    "normalized_json": record.get("normalized", {}),
                    "comparison_json": record.get("comparison"),
                }
                for record in result.records
            ],
        )
        self.repository.add_anomalies(
            organization_id,
            import_id,
            [
                {
                    "code": a.code,
                    "status": a.status,
                    "row_number": a.row,
                    "column_name": a.column,
                    "detail": a.detail,
                    "payload_json": {},
                }
                for a in result.anomalies
            ],
        )
        self.repository.add_trace_events(
            organization_id,
            import_id,
            [
                {
                    "event_id": event["event_id"],
                    "owner_id": event["owner_id"],
                    "trace_id": event["trace_id"],
                    "sequence": int(event["sequence"]),
                    "event_type": event["event_type"],
                    "payload_json": event["payload"],
                    "occurred_at": event["occurred_at"],
                    "previous_event_hash": event.get("previous_event_hash"),
                    "event_hash": event["event_hash"],
                }
                for event in result.receipt.event_chain
            ],
        )
        receipt_hash_payload = {
            "trace_id": result.receipt.trace_id,
            "status": result.status,
            "report_sha256": result.report_sha256,
            "source_sha256_initial": result.source_sha256_initial,
        }
        if scientific_reference is not None:
            receipt_hash_payload["scientific_schema"] = scientific_reference
        if experiment_reference is not None:
            receipt_hash_payload["experiment"] = experiment_reference
            receipt_hash_payload["protocol"] = protocol_reference
        if excel_metadata:
            receipt_hash_payload["excel_source"] = {
                "source_format": "xlsx",
                "excel_sheet": excel_metadata["excel_sheet"],
                "source_file_sha256": excel_metadata["source_file_sha256"],
            }
        receipt_hash = sha256_v1_hex(receipt_hash_payload)
        head_hash = (
            result.receipt.event_chain[-1]["event_hash"]
            if result.receipt.event_chain
            else None
        )
        self.repository.put_receipt(
            organization_id,
            import_id,
            {
                "trace_id": result.receipt.trace_id,
                "status": result.status,
                "receipt_json": {
                    "trace_id": result.receipt.trace_id,
                    "contract_version": result.contract_version,
                    "status": result.status,
                    "source_sha256_initial": result.source_sha256_initial,
                    "source_sha256_final": result.source_sha256_final,
                    "report_sha256": result.report_sha256,
                    "row_count": result.row_count,
                    "accepted_count": result.accepted_count,
                    "rejected_count": result.rejected_count,
                    **({"scientific_schema": scientific_reference} if scientific_reference else {}),
                    **({"experiment": experiment_reference, "protocol": protocol_reference} if experiment_reference else {}),
                    **({"excel_source": {"source_format": "xlsx", "excel_sheet": excel_metadata["excel_sheet"], "source_file_sha256": excel_metadata["source_file_sha256"], "source_filename": filename}} if excel_metadata else {}),
                },
                "report_json": report_json,
                "receipt_hash": receipt_hash,
                "event_head_hash": head_hash,
                "verifiable": bool(result.receipt.verify()),
            },
        )

        response = {
            "import_id": import_id,
            "organization_id": organization_id,
            "trace_id": result.receipt.trace_id,
            "status": "COMPLETED",
            "result_status": result.status,
            "contract_version": result.contract_version,
            "source_sha256_initial": result.source_sha256_initial,
            "source_sha256_final": result.source_sha256_final,
            "report_sha256": result.report_sha256,
            "row_count": result.row_count,
            "accepted_count": result.accepted_count,
            "rejected_count": result.rejected_count,
            "comparison_pass_count": result.comparison_pass_count,
            "comparison_fail_count": result.comparison_fail_count,
            "comparison_not_applicable_count": result.comparison_not_applicable_count,
            "storage_path": storage_path,
            "scientific_schema": scientific_reference,
            "experiment": experiment_reference,
            "protocol": protocol_reference,
            "excel_source": ({"source_format": "xlsx", "excel_sheet": excel_metadata["excel_sheet"], "source_file_sha256": excel_metadata["source_file_sha256"]} if excel_metadata else None),
            "created_at": now,
        }
        if idempotency_key is not None:
            self.repository.complete_idempotency(
                organization_id, idempotency_key, import_id, response
            )
        return response

    # -- reads -----------------------------------------------------------------
    def list_imports(self, organization_id: str) -> list[dict[str, Any]]:
        return [
            {
                "import_id": row["id"],
                "trace_id": row["trace_id"],
                "status": row["status"],
                "result_status": row.get("result_status"),
                "source_filename": row.get("source_filename"),
                "source_sha256_initial": row.get("source_sha256_initial"),
                "report_sha256": row.get("report_sha256"),
                "row_count": row.get("row_count"),
                "accepted_count": row.get("accepted_count"),
                "rejected_count": row.get("rejected_count"),
                "created_at": row["created_at"],
                "completed_at": row.get("completed_at"),
                "scientific_project_id": row.get("scientific_project_id"),
                "scientific_schema_id": row.get("scientific_schema_id"),
                "scientific_schema_version": row.get("scientific_schema_version"),
                "scientific_schema_sha256": str(row.get("scientific_schema_sha256")).strip() if row.get("scientific_schema_sha256") else None,
                "experiment_id": str(row["experiment_id"]) if row.get("experiment_id") else None,
                "protocol_id": str(row["protocol_id"]) if row.get("protocol_id") else None,
            }
            for row in self.repository.list_imports(organization_id)
        ]

    def get_import(self, organization_id: str, import_id: str) -> dict[str, Any]:
        row = self._owned_import(organization_id, import_id)
        return {
            "import_id": row["id"],
            "organization_id": row["organization_id"],
            "created_by": row["created_by"],
            "trace_id": row["trace_id"],
            "status": row["status"],
            "result_status": row.get("result_status"),
            "contract_version": row["contract_version"],
            "source_filename": row.get("source_filename"),
            "source_sha256_initial": row.get("source_sha256_initial"),
            "source_sha256_final": row.get("source_sha256_final"),
            "source_size_bytes": row.get("source_size_bytes"),
            "row_count": row.get("row_count"),
            "accepted_count": row.get("accepted_count"),
            "rejected_count": row.get("rejected_count"),
            "comparison_pass_count": row.get("comparison_pass_count"),
            "comparison_fail_count": row.get("comparison_fail_count"),
            "comparison_not_applicable_count": row.get("comparison_not_applicable_count"),
            "report_sha256": row.get("report_sha256"),
            "storage_path": row.get("storage_path"),
            "spec_json": row.get("spec_json"),
            "metadata": row.get("metadata"),
            "created_at": row["created_at"],
            "updated_at": row.get("updated_at"),
            "completed_at": row.get("completed_at"),
            "scientific_project_id": row.get("scientific_project_id"),
            "scientific_schema_id": row.get("scientific_schema_id"),
            "scientific_schema_version": row.get("scientific_schema_version"),
            "scientific_schema_sha256": str(row.get("scientific_schema_sha256")).strip() if row.get("scientific_schema_sha256") else None,
            "experiment_id": str(row["experiment_id"]) if row.get("experiment_id") else None,
            "protocol_id": str(row["protocol_id"]) if row.get("protocol_id") else None,
        }

    def list_records(self, organization_id: str, import_id: str) -> list[dict[str, Any]]:
        self._owned_import(organization_id, import_id)
        return [
            {
                "row_number": r["row_number"],
                "raw": r.get("raw_json"),
                "mapped": r.get("mapped_json"),
                "normalized": r.get("normalized_json"),
                "comparison": r.get("comparison_json"),
            }
            for r in self.repository.list_records(organization_id, import_id)
        ]

    def list_anomalies(self, organization_id: str, import_id: str) -> list[dict[str, Any]]:
        self._owned_import(organization_id, import_id)
        return [
            {
                "code": a["code"],
                "status": a["status"],
                "row": a.get("row_number"),
                "column": a.get("column_name"),
                "detail": a.get("detail", ""),
            }
            for a in self.repository.list_anomalies(organization_id, import_id)
        ]

    def get_report(self, organization_id: str, import_id: str) -> dict[str, Any]:
        self._owned_import(organization_id, import_id)
        receipt = self.repository.get_receipt(organization_id, import_id)
        if receipt is None or receipt.get("report_json") is None:
            raise HTTPException(status_code=404, detail={"error": "report_not_found"})
        return receipt["report_json"]

    def get_receipt(self, organization_id: str, import_id: str) -> dict[str, Any]:
        self._owned_import(organization_id, import_id)
        receipt = self.repository.get_receipt(organization_id, import_id)
        if receipt is None:
            raise HTTPException(status_code=404, detail={"error": "receipt_not_found"})
        return {
            "import_id": import_id,
            "trace_id": receipt["trace_id"],
            "status": receipt["status"],
            "receipt": receipt["receipt_json"],
            "receipt_sha256": receipt["receipt_hash"],
            "event_head_hash": receipt.get("event_head_hash"),
            "verifiable": receipt.get("verifiable", False),
            "integrity_note": (
                "SHA-256 digests prove integrity of the stored content only; "
                "they are not signatures and do not guarantee immutability."
            ),
        }

    def verify_import(self, organization_id: str, import_id: str) -> dict[str, Any]:
        row = self._owned_import(organization_id, import_id)
        receipt = self.repository.get_receipt(organization_id, import_id)
        stored_events = self.repository.list_trace_events(organization_id, import_id)
        # Project stored rows to the exact kernel event shape expected by
        # verify_event_chain (extra persistence columns must be dropped,
        # and the original event_id/owner_id must be preserved verbatim
        # because they are covered by the event hash).
        events = [
            {
                "event_id": e.get("event_id") or e.get("id"),
                "trace_id": e["trace_id"],
                "owner_id": e.get("owner_id") or organization_id,
                "sequence": int(e["sequence"]),
                "event_type": e["event_type"],
                "payload": e.get("payload", e.get("payload_json")),
                "occurred_at": (
                    e["occurred_at"].isoformat().replace("+00:00", "Z")
                    if hasattr(e.get("occurred_at"), "isoformat")
                    else e.get("occurred_at")
                ),
                "previous_event_hash": e.get("previous_event_hash"),
                "event_hash": e["event_hash"],
            }
            for e in stored_events
        ]
        chain_ok = False
        if events:
            from .core.service import verify_event_chain

            chain_ok = verify_event_chain(events)
        report_valid: bool | None = None
        if receipt is not None and receipt.get("report_json") is not None:
            report_valid = bool(
                CsvIngestionService.verify_report(
                    json.dumps(receipt["report_json"], ensure_ascii=False, sort_keys=True)
                ).get("valid")
            )
        hashes_consistent = (
            row.get("source_sha256_initial") is not None
            and row.get("source_sha256_initial") == row.get("source_sha256_final")
        )
        schema_reference_valid = True
        if row.get("scientific_schema_id") is not None:
            schema = self.repository.get_scientific_schema(organization_id, str(row["scientific_schema_id"]))
            schema_reference_valid = bool(
                schema
                and str(schema.get("project_id")) == str(row.get("scientific_project_id"))
                and str(schema.get("version")) == str(row.get("scientific_schema_version"))
                and str(schema.get("schema_sha256", "")).strip() == str(row.get("scientific_schema_sha256", "")).strip()
            )
        protocol_reference_valid = True
        experiment_reference_valid = True
        if row.get("experiment_id") is not None or row.get("protocol_id") is not None:
            experiment_reference_valid = bool(
                row.get("experiment_id") and row.get("protocol_id")
            )
            experiment = None
            if row.get("experiment_id"):
                experiment = self.repository.get_experiment(organization_id, str(row["experiment_id"]))
            experiment_reference_valid = bool(
                experiment_reference_valid
                and experiment
                and str(experiment.get("protocol_id")) == str(row.get("protocol_id"))
                and str(experiment.get("project_id")) == str(row.get("scientific_project_id"))
            )
            if experiment and experiment.get("scientific_schema_id") is not None:
                experiment_reference_valid = bool(
                    experiment_reference_valid
                    and str(experiment.get("scientific_schema_id")) == str(row.get("scientific_schema_id"))
                    and str(experiment.get("scientific_schema_version")) == str(row.get("scientific_schema_version"))
                    and str(experiment.get("scientific_schema_sha256", "")).strip() == str(row.get("scientific_schema_sha256", "")).strip()
                )
            protocol = None
            if row.get("protocol_id"):
                protocol = self.repository.get_protocol(organization_id, str(row["protocol_id"]))
            protocol_reference_valid = bool(
                protocol
                and experiment
                and str(protocol.get("id")) == str(experiment.get("protocol_id"))
                and str(protocol.get("version")) == str(experiment.get("protocol_version"))
                and str(protocol.get("project_id")) == str(row.get("scientific_project_id"))
            )
        receipt_hash_valid = False
        if receipt is not None and receipt.get("receipt_json") is not None:
            receipt_payload = {
                "trace_id": row["trace_id"],
                "status": row.get("result_status"),
                "report_sha256": row.get("report_sha256"),
                "source_sha256_initial": row.get("source_sha256_initial"),
            }
            if row.get("scientific_schema_id") is not None:
                receipt_payload["scientific_schema"] = receipt["receipt_json"].get("scientific_schema")
            if row.get("experiment_id") is not None:
                receipt_payload["experiment"] = receipt["receipt_json"].get("experiment")
                receipt_payload["protocol"] = receipt["receipt_json"].get("protocol")
            _excel_src = receipt["receipt_json"].get("excel_source")
            if _excel_src:
                receipt_payload["excel_source"] = {
                    "source_format": _excel_src.get("source_format"),
                    "excel_sheet": _excel_src.get("excel_sheet"),
                    "source_file_sha256": _excel_src.get("source_file_sha256"),
                }
            receipt_hash_valid = sha256_v1_hex(receipt_payload) == str(receipt.get("receipt_hash", "")).strip()
        valid = bool(
            receipt is not None
            and chain_ok
            and hashes_consistent
            and report_valid is True
            and receipt.get("verifiable", False)
            and receipt_hash_valid
            and schema_reference_valid
            and protocol_reference_valid
            and experiment_reference_valid
        )
        return {
            "import_id": import_id,
            "trace_id": row["trace_id"],
            "status": "VERIFIED" if valid else "INCONCLUSIVE",
            "verification_classification": "PARTIALLY_IMPLEMENTED" if valid else "INCONCLUSIVE",
            "event_chain_valid": chain_ok,
            "report_valid": report_valid,
            "source_hashes_consistent": hashes_consistent,
            "receipt_verifiable": bool(receipt and receipt.get("verifiable", False)),
            "receipt_hash_valid": receipt_hash_valid,
            "schema_reference_valid": schema_reference_valid,
            "protocol_reference_valid": protocol_reference_valid,
            "experiment_reference_valid": experiment_reference_valid,
            "event_count": len(events),
            "integrity_note": (
                "SHA-256 verification proves internal consistency only; it is "
                "not a cryptographic signature or an external anchor."
            ),
        }

    # -- millet demo (données synthétiques fictives) ---------------------------
    def _demo_records(self, organization_id: str, import_id: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        row = self._owned_import(organization_id, import_id)
        records = [
            {"row_number": r["row_number"], "normalized": r.get("normalized_json") or {}}
            for r in self.repository.list_records(organization_id, import_id)
        ]
        return row, records

    def demo_quality(self, organization_id: str, import_id: str) -> dict[str, Any]:
        from .millet_demo.quality import quality_report

        _row, records = self._demo_records(organization_id, import_id)
        key = f"{organization_id}:{import_id}"
        type(self)._demo_quality_counts[key] = type(self)._demo_quality_counts.get(key, 0) + 1
        return quality_report(records, import_id=import_id)

    def demo_analysis(self, organization_id: str, import_id: str) -> dict[str, Any]:
        from .millet_demo.statistics import analyze

        row, records = self._demo_records(organization_id, import_id)
        key = f"{organization_id}:{import_id}"
        type(self)._demo_analysis_counts[key] = type(self)._demo_analysis_counts.get(key, 0) + 1
        source_sha = None
        metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
        if metadata and metadata.get("source_file_sha256"):
            source_sha = metadata["source_file_sha256"]
        else:
            source_sha = row.get("source_sha256_initial")
        return analyze(records, import_id=import_id, source_sha256=source_sha,
                       schema_version=row.get("scientific_schema_version"))

    def demo_indicators(self, organization_id: str, project_id: str) -> dict[str, Any]:
        from .millet_demo.monitoring_demo import demo_indicators

        project = self.repository.get_monitoring_row(organization_id, "projects", project_id)
        if project is None:
            raise HTTPException(status_code=404, detail={"error": "monitoring_project_not_found"})
        all_imports = self.repository.list_imports(organization_id)
        imports = [r for r in all_imports if str(r.get("scientific_project_id")) == str(project_id)]
        records_by_import: dict[str, list[dict[str, Any]]] = {}
        anomalies_by_import: dict[str, list[dict[str, Any]]] = {}
        analyses_executed = 0
        quality_executed = 0
        for imp in imports:
            iid = str(imp["id"])
            records_by_import[iid] = [
                {"row_number": r["row_number"], "normalized": r.get("normalized_json") or {}}
                for r in self.repository.list_records(organization_id, iid)
            ]
            anomalies_by_import[iid] = self.repository.list_anomalies(organization_id, iid)
            analyses_executed += type(self)._demo_analysis_counts.get(f"{organization_id}:{iid}", 0)
            quality_executed += type(self)._demo_quality_counts.get(f"{organization_id}:{iid}", 0)
        return demo_indicators(
            imports=imports, records_by_import=records_by_import,
            anomalies_by_import=anomalies_by_import,
            analyses_executed=analyses_executed, quality_checks_executed=quality_executed,
            project={"id": str(project["id"]), "code": project.get("code"), "name": project.get("name"),
                     "is_demo": project.get("is_demo", False)},
        )

    def demo_report_pdf(self, organization_id: str, import_id: str) -> tuple[bytes, dict[str, Any]]:
        from .millet_demo.report_pdf import build_report_pdf

        row, records = self._demo_records(organization_id, import_id)
        project = {}
        if row.get("scientific_project_id"):
            found = self.repository.get_monitoring_row(organization_id, "projects", str(row["scientific_project_id"]))
            if found:
                project = {"id": str(found["id"]), "code": found.get("code"), "name": found.get("name"),
                           "description": found.get("description")}
        protocol = None
        if row.get("protocol_id"):
            found_p = self.repository.get_protocol(organization_id, str(row["protocol_id"]))
            if found_p:
                protocol = {"id": str(found_p["id"]), "code": found_p.get("code"), "version": found_p.get("version"),
                            "protocol_sha256": found_p.get("protocol_sha256"),
                            "protocol": found_p.get("protocol_json") if isinstance(found_p.get("protocol_json"), dict) else {}}
        experiment = None
        if row.get("experiment_id"):
            found_e = self.repository.get_experiment(organization_id, str(row["experiment_id"]))
            if found_e:
                experiment = {"id": str(found_e["id"]), "code": found_e.get("code"), "title": found_e.get("title"),
                              "protocol_id": found_e.get("protocol_id"), "protocol_version": found_e.get("protocol_version"),
                              "status": found_e.get("status")}
        schema = None
        if row.get("scientific_schema_id"):
            found_s = self.repository.get_scientific_schema(organization_id, str(row["scientific_schema_id"]))
            if found_s:
                schema = {"id": str(found_s["id"]), "schema_id": found_s.get("schema_id"),
                          "version": found_s.get("version"), "schema_sha256": found_s.get("schema_sha256")}
        from .millet_demo.quality import quality_report
        from .millet_demo.statistics import analyze

        quality = quality_report(records, import_id=import_id)
        metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
        source_sha = metadata.get("source_file_sha256") or row.get("source_sha256_initial")
        analysis = analyze(records, import_id=import_id, source_sha256=source_sha,
                           schema_version=row.get("scientific_schema_version"))
        indicators = None
        if row.get("scientific_project_id"):
            try:
                indicators = self.demo_indicators(organization_id, str(row["scientific_project_id"]))
            except HTTPException:
                indicators = None
        return build_report_pdf(project=project, protocol=protocol, experiment=experiment,
                                schema=schema, import_row=row, quality=quality,
                                analysis=analysis, indicators=indicators)


def create_supabase_app(
    service: SupabaseImportService | None = None,
    *,
    repository: MemoryIMTRepository | None = None,
    verifier: TokenVerifier | None = None,
    onboarding_service: Any | None = None,
) -> FastAPI:
    """Build the P1 imports API. Inject a PostgreSQL repository/verifier in prod."""
    if service is None:
        service = SupabaseImportService(
            repository or MemoryIMTRepository(),
            verifier or StaticTokenVerifier({}),
        )
    api = FastAPI(title="Industrial Measurement Traceability — P1 Imports API")
    api.state.imt_import_service = service

    # Durable onboarding is mounted only when explicitly injected. The memory
    # implementation remains available for local/test use, never as a silent
    # fallback for a PostgreSQL-backed API.
    if onboarding_service is None and isinstance(service.repository, MemoryIMTRepository):
        onboarding_service = OnboardingService(MemoryOnboardingStore())
    if onboarding_service is not None:
        api.state.imt_onboarding_service = onboarding_service
        api.include_router(build_onboarding_router(onboarding_service, None, service.verifier))

    def _context(
        authorization: str | None, requested_org: str | None
    ) -> tuple[str, str]:
        user_id = service.authenticate(authorization)
        organization_id = service.resolve_organization(user_id, requested_org)
        return user_id, organization_id

    # Monitoring & Evaluation module: same authentication and
    # server-side organization resolution as the imports surface.
    monitoring_service = MonitoringService(service.repository)
    api.state.imt_monitoring_service = monitoring_service
    api.include_router(build_monitoring_router(monitoring_service, _context, service.require_write))

    @api.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "imt-p1-imports"}

    @api.get("/ready")
    async def ready() -> dict[str, str]:
        """Readiness probe: return 503 if the configured database is down."""
        check = getattr(service.repository, "ping", None)
        if callable(check):
            try:
                check()
            except Exception as exc:
                # Keep connection strings and database error details out of
                # public health responses and provider access logs.
                raise HTTPException(
                    status_code=503, detail={"error": "database_unavailable"}
                ) from exc
        return {"status": "ready", "service": "imt-p1-imports"}

    @api.get("/api/v1/scientific-schemas")
    async def list_scientific_schemas(
        project_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        _, organization_id = _context(authorization, x_organization_id)
        schemas = service.list_scientific_schemas(organization_id, project_id)
        return {"organization_id": organization_id, "schemas": schemas, "count": len(schemas)}

    @api.post("/api/v1/scientific-schemas")
    async def create_scientific_schema(
        request: Request,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> JSONResponse:
        user_id, organization_id = _context(authorization, x_organization_id)
        service.require_write(user_id, organization_id)
        try:
            body = json.loads(await request.body())
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise HTTPException(status_code=400, detail={"error": "invalid_json"}) from exc
        if not isinstance(body, dict) or not isinstance(body.get("project_id"), str):
            raise HTTPException(status_code=422, detail={"error": "invalid_request"})
        created = service.create_scientific_schema(
            user_id=user_id,
            organization_id=organization_id,
            project_id=body["project_id"],
            payload=body.get("schema"),
        )
        return JSONResponse(created, status_code=201)

    @api.post("/api/v1/protocols")
    async def create_protocol(
        request: Request,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> JSONResponse:
        user_id, organization_id = _context(authorization, x_organization_id)
        service.require_write(user_id, organization_id)
        try:
            body = json.loads(await request.body())
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise HTTPException(status_code=400, detail={"error": "invalid_json"}) from exc
        if not isinstance(body, dict) or not isinstance(body.get("project_id"), str):
            raise HTTPException(status_code=422, detail={"error": "invalid_request"})
        created = service.create_protocol(
            user_id=user_id,
            organization_id=organization_id,
            project_id=body["project_id"],
            payload=body.get("protocol_payload", body),
        )
        return JSONResponse(created, status_code=201)

    @api.get("/api/v1/protocols")
    async def list_protocols(
        project_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        _, organization_id = _context(authorization, x_organization_id)
        items = service.list_protocols(organization_id, project_id)
        return {"organization_id": organization_id, "protocols": items, "count": len(items)}

    @api.get("/api/v1/protocols/{protocol_id}")
    async def get_protocol(
        protocol_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        _, organization_id = _context(authorization, x_organization_id)
        return service.get_protocol(organization_id, protocol_id)

    @api.post("/api/v1/experiments")
    async def create_experiment(
        request: Request,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> JSONResponse:
        user_id, organization_id = _context(authorization, x_organization_id)
        service.require_write(user_id, organization_id)
        try:
            body = json.loads(await request.body())
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise HTTPException(status_code=400, detail={"error": "invalid_json"}) from exc
        if not isinstance(body, dict):
            raise HTTPException(status_code=422, detail={"error": "invalid_request"})
        created = service.create_experiment(
            user_id=user_id, organization_id=organization_id, payload=body
        )
        return JSONResponse(created, status_code=201)

    @api.get("/api/v1/experiments")
    async def list_experiments(
        project_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        _, organization_id = _context(authorization, x_organization_id)
        items = service.list_experiments(organization_id, project_id)
        return {"organization_id": organization_id, "experiments": items, "count": len(items)}

    @api.get("/api/v1/experiments/{experiment_id}")
    async def get_experiment(
        experiment_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        _, organization_id = _context(authorization, x_organization_id)
        return service.get_experiment(organization_id, experiment_id)

    @api.post("/api/v1/imports")
    async def create_import(
        request: Request,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
        file: UploadFile | None = File(default=None),
        spec: str | None = Form(default=None),
        project_id: str | None = Form(default=None),
        scientific_schema_id: str | None = Form(default=None),
        experiment_id: str | None = Form(default=None),
        protocol_id: str | None = Form(default=None),
        excel_sheet: str | None = Form(default=None),
    ) -> JSONResponse:
        user_id, organization_id = _context(authorization, x_organization_id)
        service.require_write(user_id, organization_id)
        content_type = request.headers.get("content-type", "")
        linked_project_id: str | None = project_id
        linked_schema_id: str | None = scientific_schema_id
        linked_experiment_id: str | None = experiment_id
        linked_protocol_id: str | None = protocol_id
        linked_excel_sheet: str | None = excel_sheet
        if file is not None:
            content = await file.read()
            filename = file.filename or "import.csv"
            if spec is None:
                raise HTTPException(status_code=400, detail={"error": "spec_required"})
            try:
                spec_obj = spec_from_json(json.loads(spec))
            except (json.JSONDecodeError, KeyError, TypeError, CsvImportError) as exc:
                raise HTTPException(status_code=422, detail={"error": "invalid_import_spec"}) from exc
        elif "application/json" in content_type:
            try:
                body = json.loads(await request.body())
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise HTTPException(status_code=400, detail={"error": "invalid_json"}) from exc
            if not isinstance(body, dict):
                raise HTTPException(status_code=422, detail={"error": "invalid_request"})
            csv_text = body.get("csv")
            if not isinstance(csv_text, str):
                raise HTTPException(status_code=400, detail={"error": "csv_required"})
            content = csv_text.encode("utf-8")
            filename = str(body.get("filename") or "import.csv")
            linked_project_id = body.get("project_id")
            linked_schema_id = body.get("scientific_schema_id")
            linked_experiment_id = body.get("experiment_id")
            linked_protocol_id = body.get("protocol_id")
            linked_excel_sheet = body.get("excel_sheet") or linked_excel_sheet
            try:
                spec_obj = spec_from_json(body.get("spec") or {})
            except (KeyError, TypeError, CsvImportError) as exc:
                raise HTTPException(status_code=422, detail={"error": "invalid_import_spec"}) from exc
        else:
            raise HTTPException(status_code=400, detail={"error": "csv_file_required"})
        result = service.create_import(
            user_id=user_id,
            organization_id=organization_id,
            filename=filename,
            content=content,
            spec=spec_obj,
            idempotency_key=idempotency_key,
            project_id=linked_project_id,
            scientific_schema_id=linked_schema_id,
            experiment_id=linked_experiment_id,
            protocol_id=linked_protocol_id,
            excel_sheet=linked_excel_sheet,
        )
        return JSONResponse(result, status_code=201)

    @api.post("/api/v1/imports/inspect")
    async def inspect_excel(
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
        file: UploadFile = File(...),
    ) -> dict[str, Any]:
        # Aperçu en lecture seule : aucun import n'est persisté ici.
        _context(authorization, x_organization_id)
        content = await file.read()
        if len(content) > _MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail={"error": "file_too_large"})
        if content[:4] != _EXCEL_MAGIC:
            raise HTTPException(status_code=422, detail={"error": "invalid_excel_file"})
        try:
            return inspect_workbook(content)
        except ExcelImportError as exc:
            raise HTTPException(status_code=422, detail={"error": "invalid_excel_file", "detail": str(exc)[:300]}) from exc

    @api.get("/api/v1/millet-demo/workbook")
    async def millet_demo_workbook(
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> Response:
        _context(authorization, x_organization_id)
        from .millet_demo.generate_dataset import generate_dataset

        dataset = generate_dataset()
        return Response(
            dataset["xlsx_bytes"],
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="ISRA-DEMO-MIL-001_donnees.xlsx"'},
        )

    @api.post("/api/v1/millet-demo/seed")
    async def millet_demo_seed(
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> JSONResponse:
        # Amorçage d'une organisation de test explicite uniquement : l'utilisateur
        # doit déjà être membre (owner/admin/member) de l'organisation résolue.
        # Aucun contournement d'onboarding ni création arbitraire d'owner.
        user_id, organization_id = _context(authorization, x_organization_id)
        service.require_write(user_id, organization_id)
        from .millet_demo.seed import seed_millet_demo

        return JSONResponse(seed_millet_demo(service, user_id=user_id, organization_id=organization_id), status_code=201)

    @api.get("/api/v1/imports")
    async def list_imports(
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        _, organization_id = _context(authorization, x_organization_id)
        items = service.list_imports(organization_id)
        return {"organization_id": organization_id, "imports": items, "count": len(items)}

    @api.get("/api/v1/imports/{import_id}")
    async def get_import(
        import_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        _, organization_id = _context(authorization, x_organization_id)
        return service.get_import(organization_id, import_id)

    @api.get("/api/v1/imports/{import_id}/records")
    async def get_records(
        import_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        _, organization_id = _context(authorization, x_organization_id)
        records = service.list_records(organization_id, import_id)
        return {"import_id": import_id, "records": records, "count": len(records)}

    @api.get("/api/v1/imports/{import_id}/anomalies")
    async def get_anomalies(
        import_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        _, organization_id = _context(authorization, x_organization_id)
        anomalies = service.list_anomalies(organization_id, import_id)
        return {"import_id": import_id, "anomalies": anomalies, "count": len(anomalies)}

    @api.get("/api/v1/imports/{import_id}/report")
    async def get_report(
        import_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        _, organization_id = _context(authorization, x_organization_id)
        return service.get_report(organization_id, import_id)

    @api.get("/api/v1/imports/{import_id}/receipt")
    async def get_receipt(
        import_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        _, organization_id = _context(authorization, x_organization_id)
        return service.get_receipt(organization_id, import_id)

    @api.post("/api/v1/imports/{import_id}/verify")
    async def verify_import(
        import_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        user_id, organization_id = _context(authorization, x_organization_id)
        service.require_write(user_id, organization_id)
        return service.verify_import(organization_id, import_id)

    @api.get("/api/v1/imports/{import_id}/quality")
    async def get_demo_quality(
        import_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        _, organization_id = _context(authorization, x_organization_id)
        return service.demo_quality(organization_id, import_id)

    @api.post("/api/v1/imports/{import_id}/analysis")
    async def run_demo_analysis(
        import_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        user_id, organization_id = _context(authorization, x_organization_id)
        service.require_write(user_id, organization_id)
        return service.demo_analysis(organization_id, import_id)

    @api.get("/api/v1/millet-demo/projects/{project_id}/indicators")
    async def get_demo_indicators(
        project_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        _, organization_id = _context(authorization, x_organization_id)
        return service.demo_indicators(organization_id, project_id)

    @api.post("/api/v1/imports/{import_id}/report-pdf")
    async def get_demo_report_pdf(
        import_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> Response:
        user_id, organization_id = _context(authorization, x_organization_id)
        service.require_write(user_id, organization_id)
        pdf_bytes, metadata = service.demo_report_pdf(organization_id, import_id)
        return Response(
            pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="IMT_mil_{import_id}_rapport.pdf"',
                "X-Report-SHA256": metadata["report_sha256"],
            },
        )

    return api
