"""PostgreSQL (Supabase) repository for the IMT P1 ``imt`` schema.

This module implements the same organization-scoped operations as
:class:`~...memory_repository.MemoryIMTRepository`, with parameterized
SQL against the schema created by
``supabase/migrations/20261223000001_imt_foundation.sql``.

Connection discipline:
- The backend connects with a dedicated server-only PostgreSQL runtime role
  (``IMT_SUPABASE_DB_URL`` / ``DATABASE_URL``), granted only the table
  privileges needed by this repository. The deployment guide recommends
  ``BYPASSRLS`` for this trusted backend role while leaving RLS enabled for
  authenticated client access; it is never sent to the frontend or committed.
- Every query is explicitly scoped by the server-resolved
  ``organization_id`` (defense in depth). The Supabase ``service_role`` API
  key is separate and used only server-side for the private Storage upload.
- ``psycopg`` is imported lazily so local P0 tests keep working without
  the driver installed. Install with ``pip install "psycopg[binary]"``.
"""
from __future__ import annotations

import copy
import json
import os
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict) and "isoformat" in dir(value):
        return value.isoformat()
    return value


class SupabaseIMTRepository:
    """Organization-scoped PostgreSQL repository over the ``imt`` schema."""

    def __init__(self, database_url: str | None = None, *, schema: str = "imt") -> None:
        self.database_url = (
            database_url
            or os.getenv("IMT_SUPABASE_DB_URL")
            or os.getenv("DATABASE_URL")
            or ""
        )
        if not self.database_url:
            raise ValueError(
                "Supabase database URL is required (IMT_SUPABASE_DB_URL env, server-side only)."
            )
        if schema != "imt":
            raise ValueError("schema must be the validated 'imt' schema")
        self.schema = schema

    def _connect(self) -> Any:
        try:
            import psycopg  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover - driver absent locally
            raise RuntimeError(
                "psycopg is not installed; run: pip install \"psycopg[binary]\""
            ) from exc
        # Supabase pooler (transaction mode, port 6543) multiplexes physical
        # connections: server-side prepared statements do not survive across
        # transactions and raise DuplicatePreparedStatement. Force the
        # simple/extended-without-prepare path so the repository works both
        # through the pooler and on a direct (session) connection.
        return psycopg.connect(self.database_url, prepare_threshold=None)

    def ping(self) -> None:
        """Raise when PostgreSQL is not reachable; used by the readiness probe."""
        with self._cursor() as cur:
            cur.execute("SELECT 1")
            if cur.fetchone() != (1,):
                raise RuntimeError("PostgreSQL readiness check failed")

    @contextmanager
    def _cursor(self) -> Iterator[Any]:
        connection = self._connect()
        try:
            with connection.cursor() as cursor:
                yield cursor
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _rows(cursor: Any) -> list[dict[str, Any]]:
        columns = [d.name for d in cursor.description] if cursor.description else []
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    # -- organizations / profiles -------------------------------------------
    def organizations_for_user(self, user_id: str) -> list[str]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT organization_id FROM imt.profiles "
                "WHERE user_id = %s AND is_active = true",
                (user_id,),
            )
            return [str(r["organization_id"]) for r in self._rows(cur)]

    def profile_for_user_organization(
        self, user_id: str, organization_id: str
    ) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                "SELECT id, user_id, organization_id, role, is_active, created_at "
                "FROM imt.profiles WHERE user_id = %s AND organization_id = %s "
                "AND is_active = true LIMIT 1",
                (user_id, organization_id),
            )
            rows = self._rows(cur)
            return rows[0] if rows else None

    def profile_for_user(self, user_id: str) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                "SELECT id, user_id, organization_id, role, is_active, created_at "
                "FROM imt.profiles WHERE user_id = %s AND is_active = true LIMIT 1",
                (user_id,),
            )
            rows = self._rows(cur)
            return rows[0] if rows else None

    def is_member(self, user_id: str, organization_id: str) -> bool:
        return organization_id in self.organizations_for_user(user_id)

    # -- imports --------------------------------------------------------------
    def create_import(self, row: dict[str, Any]) -> dict[str, Any]:
        stored = copy.deepcopy(row)
        stored.setdefault("id", str(uuid.uuid4()))
        stored.setdefault("created_at", _now())
        columns = [
            "id", "organization_id", "created_by", "trace_id", "status",
            "result_status", "contract_version", "source_filename",
            "source_sha256_initial", "source_sha256_final", "source_size_bytes",
            "row_count", "accepted_count", "rejected_count",
            "comparison_pass_count", "comparison_fail_count",
            "comparison_not_applicable_count", "report_sha256", "storage_path",
            "spec_json", "metadata", "created_at", "completed_at",
            "scientific_project_id", "scientific_schema_id",
            "scientific_schema_version", "scientific_schema_sha256",
            "experiment_id", "protocol_id",
        ]
        placeholders = ", ".join(["%s"] * len(columns))
        values = []
        for col in columns:
            value = stored.get(col)
            if col in {"spec_json", "metadata"}:
                value = json.dumps(value or {})
            values.append(value)
        with self._cursor() as cur:
            cur.execute(
                f"INSERT INTO imt.imports ({', '.join(columns)}) VALUES ({placeholders})",
                values,
            )
        return stored

    def get_import(self, organization_id: str, import_id: str) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM imt.imports WHERE organization_id = %s AND id = %s LIMIT 1",
                (organization_id, import_id),
            )
            rows = self._rows(cur)
            return rows[0] if rows else None

    def list_imports(self, organization_id: str) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM imt.imports WHERE organization_id = %s "
                "ORDER BY created_at DESC",
                (organization_id,),
            )
            return self._rows(cur)

    def update_import(
        self, organization_id: str, import_id: str, fields: dict[str, Any]
    ) -> dict[str, Any] | None:
        if not fields:
            return self.get_import(organization_id, import_id)
        allowed = {
            "trace_id", "status", "result_status", "source_sha256_initial",
            "source_sha256_final", "row_count", "accepted_count", "rejected_count",
            "comparison_pass_count", "comparison_fail_count",
            "comparison_not_applicable_count", "report_sha256", "storage_path",
            "metadata", "completed_at",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_import(organization_id, import_id)
        assignments, values = [], []
        for key, value in updates.items():
            if key == "metadata":
                value = json.dumps(value or {})
            assignments.append(f"{key} = %s")
            values.append(value)
        values.extend([organization_id, import_id])
        with self._cursor() as cur:
            cur.execute(
                f"UPDATE imt.imports SET {', '.join(assignments)} "
                "WHERE organization_id = %s AND id = %s",
                values,
            )
        return self.get_import(organization_id, import_id)

    # -- child rows -------------------------------------------------------------
    def _assert_import(self, cur: Any, organization_id: str, import_id: str) -> None:
        cur.execute(
            "SELECT 1 FROM imt.imports WHERE organization_id = %s AND id = %s LIMIT 1",
            (organization_id, import_id),
        )
        if not cur.fetchone():
            raise KeyError("import not found in organization")

    def add_records(self, organization_id: str, import_id: str, records: list[dict[str, Any]]) -> None:
        if not records:
            return
        with self._cursor() as cur:
            self._assert_import(cur, organization_id, import_id)
            cur.executemany(
                "INSERT INTO imt.import_records "
                "(import_id, organization_id, row_number, raw_json, mapped_json, normalized_json, comparison_json) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                [
                    (
                        import_id, organization_id, int(r["row_number"]),
                        json.dumps(r.get("raw_json") or {}),
                        json.dumps(r.get("mapped_json") or {}),
                        json.dumps(r.get("normalized_json") or {}),
                        json.dumps(r["comparison_json"]) if r.get("comparison_json") is not None else None,
                    )
                    for r in records
                ],
            )

    def list_records(self, organization_id: str, import_id: str) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            self._assert_import(cur, organization_id, import_id)
            cur.execute(
                "SELECT * FROM imt.import_records WHERE organization_id = %s AND import_id = %s "
                "ORDER BY row_number",
                (organization_id, import_id),
            )
            return self._rows(cur)

    def add_anomalies(self, organization_id: str, import_id: str, anomalies: list[dict[str, Any]]) -> None:
        if not anomalies:
            return
        with self._cursor() as cur:
            self._assert_import(cur, organization_id, import_id)
            cur.executemany(
                "INSERT INTO imt.anomalies "
                "(import_id, organization_id, code, status, row_number, column_name, detail, payload_json) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (
                        import_id, organization_id, a["code"], a["status"],
                        a.get("row_number"), a.get("column_name"), a.get("detail", ""),
                        json.dumps(a.get("payload_json") or {}),
                    )
                    for a in anomalies
                ],
            )

    def list_anomalies(self, organization_id: str, import_id: str) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            self._assert_import(cur, organization_id, import_id)
            cur.execute(
                "SELECT * FROM imt.anomalies WHERE organization_id = %s AND import_id = %s "
                "ORDER BY row_number NULLS FIRST, created_at",
                (organization_id, import_id),
            )
            return self._rows(cur)

    def add_trace_events(self, organization_id: str, import_id: str, events: list[dict[str, Any]]) -> None:
        if not events:
            return
        with self._cursor() as cur:
            self._assert_import(cur, organization_id, import_id)
            def _payload(event: dict[str, Any]) -> str:
                # The kernel event_id is covered by event_hash but has no
                # dedicated column in imt.trace_events; preserve it verbatim
                # inside payload_json (reserved key) so chain verification
                # after a round-trip through PostgreSQL stays exact.
                payload = dict(event.get("payload_json") or event.get("payload") or {})
                kernel_id = event.get("event_id")
                if kernel_id and "__imt_event_id" not in payload:
                    payload["__imt_event_id"] = str(kernel_id)
                return json.dumps(payload)

            cur.executemany(
                "INSERT INTO imt.trace_events "
                "(import_id, organization_id, trace_id, sequence, event_type, payload_json, occurred_at, previous_event_hash, event_hash) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (
                        import_id, organization_id, e["trace_id"], int(e["sequence"]),
                        e["event_type"], _payload(e),
                        e["occurred_at"], e.get("previous_event_hash"), e["event_hash"],
                    )
                    for e in events
                ],
            )

    def list_trace_events(self, organization_id: str, import_id: str) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            self._assert_import(cur, organization_id, import_id)
            cur.execute(
                "SELECT trace_id, sequence, event_type, payload_json, occurred_at, "
                "previous_event_hash, event_hash FROM imt.trace_events "
                "WHERE organization_id = %s AND import_id = %s ORDER BY sequence",
                (organization_id, import_id),
            )
            rows = self._rows(cur)
            # Align with the P0 kernel event shape for verify_event_chain.
            return [
                {
                    "event_id": (
                        str((r.get("payload_json") or {}).get("__imt_event_id"))
                        if (r.get("payload_json") or {}).get("__imt_event_id")
                        else str(r.get("id") or uuid.uuid4())
                    ),
                    "trace_id": r["trace_id"],
                    "owner_id": organization_id,
                    "sequence": r["sequence"],
                    "event_type": r["event_type"],
                    "payload": {
                        k: v
                        for k, v in (r.get("payload_json") or {}).items()
                        if k != "__imt_event_id"
                    },
                    "occurred_at": (
                        r["occurred_at"].isoformat().replace("+00:00", "Z")
                        if hasattr(r["occurred_at"], "isoformat")
                        else str(r["occurred_at"])
                    ),
                    "previous_event_hash": r.get("previous_event_hash"),
                    "event_hash": r["event_hash"],
                }
                for r in rows
            ]

    def put_receipt(self, organization_id: str, import_id: str, receipt: dict[str, Any]) -> dict[str, Any]:
        with self._cursor() as cur:
            self._assert_import(cur, organization_id, import_id)
            cur.execute(
                "INSERT INTO imt.trace_receipts "
                "(import_id, organization_id, trace_id, status, receipt_json, report_json, receipt_hash, event_head_hash, verifiable) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (import_id) DO UPDATE SET "
                "receipt_json = EXCLUDED.receipt_json, report_json = EXCLUDED.report_json, "
                "receipt_hash = EXCLUDED.receipt_hash, event_head_hash = EXCLUDED.event_head_hash, "
                "verifiable = EXCLUDED.verifiable",
                (
                    import_id, organization_id, receipt["trace_id"], receipt["status"],
                    json.dumps(receipt["receipt_json"]),
                    json.dumps(receipt["report_json"]) if receipt.get("report_json") is not None else None,
                    receipt["receipt_hash"], receipt.get("event_head_hash"),
                    bool(receipt.get("verifiable", False)),
                ),
            )
        return receipt

    def get_receipt(self, organization_id: str, import_id: str) -> dict[str, Any] | None:
        with self._cursor() as cur:
            self._assert_import(cur, organization_id, import_id)
            cur.execute(
                "SELECT * FROM imt.trace_receipts WHERE organization_id = %s AND import_id = %s LIMIT 1",
                (organization_id, import_id),
            )
            rows = self._rows(cur)
            return rows[0] if rows else None

    # -- idempotency --------------------------------------------------------------
    def get_idempotency(self, organization_id: str, key: str) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM imt.idempotency_records "
                "WHERE organization_id = %s AND idempotency_key = %s LIMIT 1",
                (organization_id, key),
            )
            rows = self._rows(cur)
            return rows[0] if rows else None

    def claim_idempotency(self, organization_id: str, key: str, content_hash: str) -> tuple[bool, dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "INSERT INTO imt.idempotency_records (organization_id, idempotency_key, content_hash, status) "
                "VALUES (%s, %s, %s, 'PROCESSING') "
                "ON CONFLICT (organization_id, idempotency_key) DO NOTHING "
                "RETURNING organization_id, idempotency_key, content_hash, status, import_id, response_json",
                (organization_id, key, content_hash),
            )
            inserted = cur.fetchone()
            if inserted:
                columns = [d.name for d in cur.description]
                return True, dict(zip(columns, inserted))
        existing = self.get_idempotency(organization_id, key)
        assert existing is not None
        return False, existing

    def complete_idempotency(
        self, organization_id: str, key: str, import_id: str, response: dict[str, Any]
    ) -> None:
        with self._cursor() as cur:
            cur.execute(
                "UPDATE imt.idempotency_records SET status = 'COMPLETED', import_id = %s, response_json = %s "
                "WHERE organization_id = %s AND idempotency_key = %s",
                (import_id, json.dumps(response), organization_id, key),
            )

    # -- monitoring & evaluation (organization-scoped) ----------------------
    _MONITORING_TABLES = {
        "projects": ("imt.monitoring_projects", [
            "id", "organization_id", "code", "name", "description", "region",
            "start_date", "end_date", "status", "manager", "is_demo",
        ]),
        "indicators": ("imt.monitoring_indicators", [
            "id", "organization_id", "project_id", "name", "description", "unit",
            "target_value", "actual_value", "period", "data_source_id", "category",
            "periodicity", "method", "direction", "is_demo",
        ]),
        "observations": ("imt.monitoring_observations", [
            "id", "organization_id", "indicator_id", "period", "region",
            "value", "source_id", "notes", "is_demo",
        ]),
        "data_sources": ("imt.monitoring_data_sources", [
            "id", "organization_id", "name", "method", "description", "is_demo",
        ]),
        "quality_issues": ("imt.monitoring_quality_issues", [
            "id", "organization_id", "code", "entity_type", "entity_id",
            "detail", "severity", "status", "project_id", "indicator_id",
            "period", "region", "observation_ids", "is_demo",
        ]),
    }

    def _monitoring_table(self, kind: str) -> tuple[str, list[str]]:
        if kind not in self._MONITORING_TABLES:
            raise KeyError(f"unknown monitoring collection: {kind}")
        return self._MONITORING_TABLES[kind]

    def add_monitoring_rows(
        self, organization_id: str, kind: str, rows: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        table, columns = self._monitoring_table(kind)
        if not rows:
            return []
        placeholders = ", ".join(["%s"] * len(columns))
        stored_rows: list[dict[str, Any]] = []
        with self._cursor() as cur:
            for row in rows:
                stored = copy.deepcopy(row)
                stored.setdefault("id", str(uuid.uuid4()))
                stored["organization_id"] = organization_id
                cur.execute(
                    f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})",
                    [stored.get(col) for col in columns],
                )
                stored_rows.append(stored)
        return stored_rows

    def list_monitoring_rows(
        self, organization_id: str, kind: str
    ) -> list[dict[str, Any]]:
        table, _ = self._monitoring_table(kind)
        with self._cursor() as cur:
            cur.execute(
                f"SELECT * FROM {table} WHERE organization_id = %s ORDER BY created_at",
                (organization_id,),
            )
            return self._rows(cur)

    def get_monitoring_row(
        self, organization_id: str, kind: str, row_id: str
    ) -> dict[str, Any] | None:
        table, _ = self._monitoring_table(kind)
        with self._cursor() as cur:
            cur.execute(
                f"SELECT * FROM {table} WHERE organization_id = %s AND id = %s LIMIT 1",
                (organization_id, row_id),
            )
            rows = self._rows(cur)
            return rows[0] if rows else None

    def update_monitoring_row(
        self, organization_id: str, kind: str, row_id: str, fields: dict[str, Any]
    ) -> dict[str, Any] | None:
        table, columns = self._monitoring_table(kind)
        updates = {k: v for k, v in fields.items() if k in columns and k not in {"id", "organization_id"}}
        if not updates:
            return self.get_monitoring_row(organization_id, kind, row_id)
        assignments = [f"{key} = %s" for key in updates]
        values = list(updates.values()) + [organization_id, row_id]
        with self._cursor() as cur:
            cur.execute(
                f"UPDATE {table} SET {', '.join(assignments)} "
                "WHERE organization_id = %s AND id = %s",
                values,
            )
        return self.get_monitoring_row(organization_id, kind, row_id)

    # -- immutable scientific dataset schemas -------------------------------
    def create_scientific_schema(self, row: dict[str, Any]) -> dict[str, Any]:
        stored = copy.deepcopy(row)
        stored.setdefault("id", str(uuid.uuid4()))
        stored.setdefault("created_at", _now())
        columns = [
            "id", "organization_id", "project_id", "schema_id", "version",
            "discipline_id", "title", "contract_version", "schema_sha256",
            "schema_json", "created_by", "created_at",
        ]
        values = [
            json.dumps(stored["schema_json"]) if key == "schema_json" else stored.get(key)
            for key in columns
        ]
        placeholders = ", ".join(["%s"] * len(columns))
        try:
            with self._cursor() as cur:
                cur.execute(
                    f"INSERT INTO imt.scientific_dataset_schemas ({', '.join(columns)}) "
                    f"VALUES ({placeholders})",
                    values,
                )
        except Exception as exc:
            if getattr(exc, "sqlstate", None) == "23505":
                raise ValueError("scientific schema version already exists") from exc
            raise
        return stored

    def get_scientific_schema(
        self, organization_id: str, schema_row_id: str
    ) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM imt.scientific_dataset_schemas "
                "WHERE organization_id = %s AND id = %s LIMIT 1",
                (organization_id, schema_row_id),
            )
            rows = self._rows(cur)
            return rows[0] if rows else None

    def list_scientific_schemas(
        self, organization_id: str, project_id: str
    ) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM imt.scientific_dataset_schemas "
                "WHERE organization_id = %s AND project_id = %s "
                "ORDER BY schema_id, version",
                (organization_id, project_id),
            )
            return self._rows(cur)

    # -- immutable protocols ----------------------------------------------------
    def create_protocol(self, row: dict[str, Any]) -> dict[str, Any]:
        stored = copy.deepcopy(row)
        stored.setdefault("id", str(uuid.uuid4()))
        stored.setdefault("created_at", _now())
        stored.setdefault("status", "draft")
        columns = [
            "id", "organization_id", "project_id", "code", "version", "title",
            "description", "contract_version", "protocol_sha256", "protocol_json",
            "status", "created_by", "created_at",
        ]
        values = [
            json.dumps(stored["protocol_json"]) if key == "protocol_json" else stored.get(key)
            for key in columns
        ]
        placeholders = ", ".join(["%s"] * len(columns))
        try:
            with self._cursor() as cur:
                cur.execute(
                    f"INSERT INTO imt.protocols ({', '.join(columns)}) "
                    f"VALUES ({placeholders})",
                    values,
                )
        except Exception as exc:
            if getattr(exc, "sqlstate", None) == "23505":
                raise ValueError("protocol version already exists") from exc
            raise
        return stored

    def get_protocol(self, organization_id: str, protocol_row_id: str) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM imt.protocols "
                "WHERE organization_id = %s AND id = %s LIMIT 1",
                (organization_id, protocol_row_id),
            )
            rows = self._rows(cur)
            return rows[0] if rows else None

    def list_protocols(
        self, organization_id: str, project_id: str
    ) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM imt.protocols "
                "WHERE organization_id = %s AND project_id = %s "
                "ORDER BY code, version",
                (organization_id, project_id),
            )
            return self._rows(cur)

    # -- experiments --------------------------------------------------------------
    def create_experiment(self, row: dict[str, Any]) -> dict[str, Any]:
        stored = copy.deepcopy(row)
        stored.setdefault("id", str(uuid.uuid4()))
        stored.setdefault("created_at", _now())
        stored.setdefault("status", "planned")
        columns = [
            "id", "organization_id", "project_id", "protocol_id", "protocol_version",
            "scientific_schema_id", "scientific_schema_version",
            "scientific_schema_sha256", "code", "title", "status",
            "started_on", "ended_on", "created_by", "created_at",
        ]
        placeholders = ", ".join(["%s"] * len(columns))
        values = [stored.get(key) for key in columns]
        try:
            with self._cursor() as cur:
                cur.execute(
                    f"INSERT INTO imt.experiments ({', '.join(columns)}) "
                    f"VALUES ({placeholders})",
                    values,
                )
        except Exception as exc:
            if getattr(exc, "sqlstate", None) == "23505":
                raise ValueError("experiment code already exists in project") from exc
            if getattr(exc, "sqlstate", None) in {"23503", "23514"}:
                raise ValueError("experiment protocol/schema does not match its project") from exc
            raise
        return stored

    def get_experiment(self, organization_id: str, experiment_row_id: str) -> dict[str, Any] | None:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM imt.experiments "
                "WHERE organization_id = %s AND id = %s LIMIT 1",
                (organization_id, experiment_row_id),
            )
            rows = self._rows(cur)
            return rows[0] if rows else None

    def list_experiments(
        self, organization_id: str, project_id: str
    ) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute(
                "SELECT * FROM imt.experiments "
                "WHERE organization_id = %s AND project_id = %s "
                "ORDER BY code, created_at",
                (organization_id, project_id),
            )
            return self._rows(cur)
