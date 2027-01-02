"""In-memory IMT P1 repository used for local tests and offline checks.

Rows are plain dictionaries keyed by organization. Every read/write is
scoped by ``organization_id`` resolved server-side from the authenticated
profile; a caller can never address another organization's rows because
the organization is forced by the API layer, never taken from client
input. This mirrors the SQL schema in
``supabase/migrations/20261223000001_imt_foundation.sql`` (RLS enforced
server-side by the database when the PostgreSQL repository is used).
"""
from __future__ import annotations

import copy
import threading
import uuid
from datetime import datetime, timezone
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class MemoryIMTRepository:
    """Organization-scoped in-memory store for imports and evidence."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.organizations: dict[str, dict[str, Any]] = {}
        self.profiles: list[dict[str, Any]] = []
        self.imports: dict[str, dict[str, Any]] = {}
        self.records: dict[str, list[dict[str, Any]]] = {}
        self.anomalies: dict[str, list[dict[str, Any]]] = {}
        self.trace_events: dict[str, list[dict[str, Any]]] = {}
        self.trace_receipts: dict[str, dict[str, Any]] = {}
        self.idempotency: dict[tuple[str, str], dict[str, Any]] = {}
        # Monitoring & Evaluation module (separate business domain).
        self.monitoring_projects: dict[str, dict[str, Any]] = {}
        self.monitoring_indicators: dict[str, dict[str, Any]] = {}
        self.monitoring_observations: dict[str, dict[str, Any]] = {}
        self.monitoring_data_sources: dict[str, dict[str, Any]] = {}
        self.monitoring_quality_issues: dict[str, dict[str, Any]] = {}
        self.scientific_dataset_schemas: dict[str, dict[str, Any]] = {}
        self.protocols: dict[str, dict[str, Any]] = {}
        self.experiments: dict[str, dict[str, Any]] = {}

    # -- organizations / profiles (provisioned by backend only) ----------
    def create_organization(self, name: str) -> dict[str, Any]:
        with self._lock:
            org = {"id": str(uuid.uuid4()), "name": name, "created_at": _now()}
            self.organizations[org["id"]] = org
            return copy.deepcopy(org)

    def add_profile(self, user_id: str, organization_id: str, role: str = "member") -> dict[str, Any]:
        with self._lock:
            if organization_id not in self.organizations:
                raise KeyError("unknown organization")
            profile = {
                "id": str(uuid.uuid4()),
                "user_id": str(user_id),
                "organization_id": organization_id,
                "role": role,
                "is_active": True,
                "created_at": _now(),
            }
            self.profiles.append(profile)
            return copy.deepcopy(profile)

    def profile_for_user(self, user_id: str) -> dict[str, Any] | None:
        with self._lock:
            for profile in self.profiles:
                if profile["user_id"] == str(user_id) and profile["is_active"]:
                    return copy.deepcopy(profile)
            return None

    def profile_for_user_organization(self, user_id: str, organization_id: str) -> dict[str, Any] | None:
        with self._lock:
            for profile in self.profiles:
                if (profile["user_id"] == str(user_id)
                        and profile["organization_id"] == str(organization_id)
                        and profile["is_active"]):
                    return copy.deepcopy(profile)
            return None

    def organizations_for_user(self, user_id: str) -> list[str]:
        with self._lock:
            return [
                p["organization_id"]
                for p in self.profiles
                if p["user_id"] == str(user_id) and p["is_active"]
            ]

    def is_member(self, user_id: str, organization_id: str) -> bool:
        return organization_id in self.organizations_for_user(user_id)

    # -- imports ----------------------------------------------------------
    def create_import(self, row: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            stored = copy.deepcopy(row)
            stored.setdefault("id", str(uuid.uuid4()))
            stored.setdefault("created_at", _now())
            self.imports[stored["id"]] = stored
            self.records.setdefault(stored["id"], [])
            self.anomalies.setdefault(stored["id"], [])
            self.trace_events.setdefault(stored["id"], [])
            return copy.deepcopy(stored)

    def get_import(self, organization_id: str, import_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.imports.get(import_id)
            if row is None or row["organization_id"] != organization_id:
                return None
            return copy.deepcopy(row)

    def list_imports(self, organization_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = [
                copy.deepcopy(r)
                for r in self.imports.values()
                if r["organization_id"] == organization_id
            ]
            return sorted(rows, key=lambda r: r["created_at"], reverse=True)

    def update_import(self, organization_id: str, import_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            row = self.imports.get(import_id)
            if row is None or row["organization_id"] != organization_id:
                return None
            row.update(copy.deepcopy(fields))
            row["updated_at"] = _now()
            return copy.deepcopy(row)

    # -- child rows --------------------------------------------------------
    def _scoped_import(self, organization_id: str, import_id: str) -> dict[str, Any]:
        row = self.imports.get(import_id)
        if row is None or row["organization_id"] != organization_id:
            raise KeyError("import not found in organization")
        return row

    def add_records(self, organization_id: str, import_id: str, records: list[dict[str, Any]]) -> None:
        with self._lock:
            self._scoped_import(organization_id, import_id)
            for record in records:
                row = copy.deepcopy(record)
                row.setdefault("id", str(uuid.uuid4()))
                row["import_id"] = import_id
                row["organization_id"] = organization_id
                self.records.setdefault(import_id, []).append(row)

    def list_records(self, organization_id: str, import_id: str) -> list[dict[str, Any]]:
        with self._lock:
            self._scoped_import(organization_id, import_id)
            return copy.deepcopy(
                sorted(self.records.get(import_id, []), key=lambda r: r.get("row_number", 0))
            )

    def add_anomalies(self, organization_id: str, import_id: str, anomalies: list[dict[str, Any]]) -> None:
        with self._lock:
            self._scoped_import(organization_id, import_id)
            for anomaly in anomalies:
                row = copy.deepcopy(anomaly)
                row.setdefault("id", str(uuid.uuid4()))
                row["import_id"] = import_id
                row["organization_id"] = organization_id
                self.anomalies.setdefault(import_id, []).append(row)

    def list_anomalies(self, organization_id: str, import_id: str) -> list[dict[str, Any]]:
        with self._lock:
            self._scoped_import(organization_id, import_id)
            return copy.deepcopy(self.anomalies.get(import_id, []))

    def add_trace_events(self, organization_id: str, import_id: str, events: list[dict[str, Any]]) -> None:
        with self._lock:
            self._scoped_import(organization_id, import_id)
            for event in events:
                row = copy.deepcopy(event)
                row.setdefault("id", str(uuid.uuid4()))
                row["import_id"] = import_id
                row["organization_id"] = organization_id
                self.trace_events.setdefault(import_id, []).append(row)

    def list_trace_events(self, organization_id: str, import_id: str) -> list[dict[str, Any]]:
        with self._lock:
            self._scoped_import(organization_id, import_id)
            return copy.deepcopy(
                sorted(self.trace_events.get(import_id, []), key=lambda e: e.get("sequence", 0))
            )

    def put_receipt(self, organization_id: str, import_id: str, receipt: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._scoped_import(organization_id, import_id)
            row = copy.deepcopy(receipt)
            row.setdefault("id", str(uuid.uuid4()))
            row["import_id"] = import_id
            row["organization_id"] = organization_id
            self.trace_receipts[import_id] = row
            return copy.deepcopy(row)

    def get_receipt(self, organization_id: str, import_id: str) -> dict[str, Any] | None:
        with self._lock:
            self._scoped_import(organization_id, import_id)
            row = self.trace_receipts.get(import_id)
            return copy.deepcopy(row) if row else None

    # -- idempotency (per organization) ------------------------------------
    def get_idempotency(self, organization_id: str, key: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.idempotency.get((organization_id, key))
            return copy.deepcopy(row) if row else None

    def claim_idempotency(self, organization_id: str, key: str, content_hash: str) -> tuple[bool, dict[str, Any]]:
        with self._lock:
            existing = self.idempotency.get((organization_id, key))
            if existing is not None:
                return False, copy.deepcopy(existing)
            row = {
                "organization_id": organization_id,
                "idempotency_key": key,
                "content_hash": content_hash,
                "status": "PROCESSING",
                "import_id": None,
                "response_json": None,
                "created_at": _now(),
            }
            self.idempotency[(organization_id, key)] = row
            return True, copy.deepcopy(row)

    def complete_idempotency(
        self, organization_id: str, key: str, import_id: str, response: dict[str, Any]
    ) -> None:
        with self._lock:
            row = self.idempotency.get((organization_id, key))
            if row is None:
                raise KeyError("idempotency record not found")
            row["status"] = "COMPLETED"
            row["import_id"] = import_id
            row["response_json"] = copy.deepcopy(response)

    # -- monitoring & evaluation (organization-scoped) ----------------------
    def _monitoring_store(self, kind: str) -> dict[str, dict[str, Any]]:
        stores = {
            "projects": self.monitoring_projects,
            "indicators": self.monitoring_indicators,
            "observations": self.monitoring_observations,
            "data_sources": self.monitoring_data_sources,
            "quality_issues": self.monitoring_quality_issues,
        }
        if kind not in stores:
            raise KeyError(f"unknown monitoring collection: {kind}")
        return stores[kind]

    def add_monitoring_rows(
        self, organization_id: str, kind: str, rows: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        store = self._monitoring_store(kind)
        stored_rows: list[dict[str, Any]] = []
        with self._lock:
            for row in rows:
                stored = copy.deepcopy(row)
                stored.setdefault("id", str(uuid.uuid4()))
                stored["organization_id"] = organization_id
                stored.setdefault("created_at", _now())
                store[stored["id"]] = stored
                stored_rows.append(copy.deepcopy(stored))
            return stored_rows

    def list_monitoring_rows(
        self, organization_id: str, kind: str
    ) -> list[dict[str, Any]]:
        store = self._monitoring_store(kind)
        with self._lock:
            rows = [
                copy.deepcopy(r)
                for r in store.values()
                if r["organization_id"] == organization_id
            ]
            return sorted(rows, key=lambda r: r.get("created_at", ""))

    def get_monitoring_row(
        self, organization_id: str, kind: str, row_id: str
    ) -> dict[str, Any] | None:
        store = self._monitoring_store(kind)
        with self._lock:
            row = store.get(row_id)
            if row is None or row["organization_id"] != organization_id:
                return None
            return copy.deepcopy(row)

    def update_monitoring_row(
        self, organization_id: str, kind: str, row_id: str, fields: dict[str, Any]
    ) -> dict[str, Any] | None:
        store = self._monitoring_store(kind)
        with self._lock:
            row = store.get(row_id)
            if row is None or row["organization_id"] != organization_id:
                return None
            row.update(copy.deepcopy(fields))
            row["updated_at"] = _now()
            return copy.deepcopy(row)

    # -- immutable scientific dataset schemas -------------------------------
    def create_scientific_schema(self, row: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            project = self.get_monitoring_row(row["organization_id"], "projects", row["project_id"])
            if project is None:
                raise KeyError("research project not found in organization")
            for existing in self.scientific_dataset_schemas.values():
                if all(existing.get(key) == row.get(key) for key in (
                    "organization_id", "project_id", "schema_id", "version"
                )):
                    raise ValueError("scientific schema version already exists")
            stored = copy.deepcopy(row)
            stored.setdefault("id", str(uuid.uuid4()))
            stored.setdefault("created_at", _now())
            self.scientific_dataset_schemas[stored["id"]] = stored
            return copy.deepcopy(stored)

    def get_scientific_schema(self, organization_id: str, schema_row_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.scientific_dataset_schemas.get(schema_row_id)
            if row is None or row.get("organization_id") != organization_id:
                return None
            return copy.deepcopy(row)

    def list_scientific_schemas(
        self, organization_id: str, project_id: str
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = [
                copy.deepcopy(row)
                for row in self.scientific_dataset_schemas.values()
                if row.get("organization_id") == organization_id
                and row.get("project_id") == project_id
            ]
            return sorted(rows, key=lambda row: (row.get("schema_id", ""), row.get("version", "")))

    # -- immutable protocols ---------------------------------------------------
    def create_protocol(self, row: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            project = self.get_monitoring_row(row["organization_id"], "projects", row["project_id"])
            if project is None:
                raise KeyError("research project not found in organization")
            for existing in self.protocols.values():
                if all(existing.get(key) == row.get(key) for key in (
                    "organization_id", "project_id", "code", "version"
                )):
                    raise ValueError("protocol version already exists")
            stored = copy.deepcopy(row)
            stored.setdefault("id", str(uuid.uuid4()))
            stored.setdefault("created_at", _now())
            stored.setdefault("status", "draft")
            self.protocols[stored["id"]] = stored
            return copy.deepcopy(stored)

    def get_protocol(self, organization_id: str, protocol_row_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.protocols.get(protocol_row_id)
            if row is None or row.get("organization_id") != organization_id:
                return None
            return copy.deepcopy(row)

    def list_protocols(
        self, organization_id: str, project_id: str
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = [
                copy.deepcopy(row)
                for row in self.protocols.values()
                if row.get("organization_id") == organization_id
                and row.get("project_id") == project_id
            ]
            return sorted(rows, key=lambda row: (row.get("code", ""), row.get("version", "")))

    # -- experiments ------------------------------------------------------------
    def create_experiment(self, row: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            project = self.get_monitoring_row(row["organization_id"], "projects", row["project_id"])
            if project is None:
                raise KeyError("research project not found in organization")
            protocol = self.protocols.get(row["protocol_id"])
            if (
                protocol is None
                or protocol.get("organization_id") != row["organization_id"]
                or str(protocol.get("project_id")) != str(row["project_id"])
                or str(protocol.get("version")) != str(row["protocol_version"])
            ):
                raise ValueError("experiment protocol does not match its project/version")
            schema_fields = (
                row.get("scientific_schema_id"),
                row.get("scientific_schema_version"),
                row.get("scientific_schema_sha256"),
            )
            if any(field is None for field in schema_fields) and any(
                field is not None for field in schema_fields
            ):
                raise ValueError("experiment scientific link must be complete or absent")
            if schema_fields[0] is not None:
                schema = self.scientific_dataset_schemas.get(schema_fields[0])
                if (
                    schema is None
                    or schema.get("organization_id") != row["organization_id"]
                    or str(schema.get("project_id")) != str(row["project_id"])
                    or str(schema.get("version")) != str(schema_fields[1])
                    or str(schema.get("schema_sha256", "")).strip() != str(schema_fields[2]).strip()
                ):
                    raise ValueError("experiment scientific schema does not match its project/version")
            for existing in self.experiments.values():
                if all(existing.get(key) == row.get(key) for key in (
                    "organization_id", "project_id", "code"
                )):
                    raise ValueError("experiment code already exists in project")
            stored = copy.deepcopy(row)
            stored.setdefault("id", str(uuid.uuid4()))
            stored.setdefault("created_at", _now())
            stored.setdefault("status", "planned")
            self.experiments[stored["id"]] = stored
            return copy.deepcopy(stored)

    def get_experiment(self, organization_id: str, experiment_row_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.experiments.get(experiment_row_id)
            if row is None or row.get("organization_id") != organization_id:
                return None
            return copy.deepcopy(row)

    def list_experiments(
        self, organization_id: str, project_id: str
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = [
                copy.deepcopy(row)
                for row in self.experiments.values()
                if row.get("organization_id") == organization_id
                and row.get("project_id") == project_id
            ]
            return sorted(rows, key=lambda row: (row.get("code", ""), row.get("created_at", "")))
