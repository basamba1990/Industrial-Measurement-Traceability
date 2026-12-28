from __future__ import annotations

import json
import unittest

from fastapi.testclient import TestClient

from industrial_measurement_traceability.storage.memory_repository import (
    MemoryIMTRepository,
)
from industrial_measurement_traceability.supabase_api import (
    StaticTokenVerifier,
    SupabaseImportService,
    create_supabase_app,
)

SPEC = {
    "version": "imt-csv-import.v1",
    "columns": [
        {"source": "sensor", "target": "source_id"},
        {"source": "reading", "target": "pressure", "value_type": "number", "unit": "bar"},
        {"source": "observed_at", "target": "observed_at"},
    ],
    "timestamp": {"column": "observed_at"},
    "delimiter": ",",
    "encoding": "utf-8",
    "allow_extra_columns": False,
}

CSV_TEXT = (
    "sensor,reading,observed_at\n"
    "sensor-a,1.5,2026-01-01T00:00:00Z\n"
    "sensor-a,2.5,2026-01-01T01:00:00Z\n"
)


def build_client():
    repository = MemoryIMTRepository()
    org_a = repository.create_organization("Org A")
    org_b = repository.create_organization("Org B")
    user_a = "11111111-1111-1111-1111-111111111111"
    user_b = "22222222-2222-2222-2222-222222222222"
    user_viewer = "33333333-3333-3333-3333-333333333333"
    repository.add_profile(user_a, org_a["id"], role="owner")
    repository.add_profile(user_b, org_b["id"], role="owner")
    repository.add_profile(user_viewer, org_a["id"], role="viewer")
    service = SupabaseImportService(
        repository, StaticTokenVerifier({"token-a": user_a, "token-b": user_b, "token-viewer": user_viewer})
    )
    client = TestClient(create_supabase_app(service), raise_server_exceptions=False)
    return client, org_a["id"], org_b["id"]


def import_as(client, token, org_id=None, idem=None):
    headers = {"Authorization": f"Bearer {token}"}
    if org_id:
        headers["X-Organization-Id"] = org_id
    if idem:
        headers["Idempotency-Key"] = idem
    return client.post(
        "/api/v1/imports",
        headers=headers,
        json={"csv": CSV_TEXT, "filename": "synthetic.csv", "spec": SPEC},
    )


class SupabaseP1IsolationTests(unittest.TestCase):
    def setUp(self):
        self.client, self.org_a, self.org_b = build_client()

    def test_create_and_read_own_import(self):
        created = import_as(self.client, "token-a")
        self.assertEqual(created.status_code, 201, created.text)
        body = created.json()
        self.assertEqual(body["status"], "COMPLETED")
        self.assertEqual(body["organization_id"], self.org_a)
        self.assertEqual(body["accepted_count"], 2)
        self.assertEqual(body["row_count"], 2)
        self.assertEqual(len(body["source_sha256_initial"]), 64)

        headers = {"Authorization": "Bearer token-a"}
        detail = self.client.get(f"/api/v1/imports/{body['import_id']}", headers=headers)
        self.assertEqual(detail.status_code, 200)
        records = self.client.get(
            f"/api/v1/imports/{body['import_id']}/records", headers=headers
        )
        self.assertEqual(records.status_code, 200)
        self.assertEqual(records.json()["count"], 2)
        report = self.client.get(
            f"/api/v1/imports/{body['import_id']}/report", headers=headers
        )
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report.json()["accepted_count"], 2)
        receipt = self.client.get(
            f"/api/v1/imports/{body['import_id']}/receipt", headers=headers
        )
        self.assertEqual(receipt.status_code, 200)
        self.assertTrue(receipt.json()["verifiable"])
        verified = self.client.post(
            f"/api/v1/imports/{body['import_id']}/verify", headers=headers
        )
        self.assertEqual(verified.status_code, 200)
        self.assertEqual(verified.json()["status"], "VERIFIED")
        self.assertTrue(verified.json()["event_chain_valid"])

    def test_org_b_cannot_read_org_a_import(self):
        created = import_as(self.client, "token-a")
        import_id = created.json()["import_id"]
        headers_b = {"Authorization": "Bearer token-b"}
        for suffix in ("", "/records", "/anomalies", "/report", "/receipt"):
            resp = self.client.get(f"/api/v1/imports/{import_id}{suffix}", headers=headers_b)
            self.assertEqual(resp.status_code, 404, f"{suffix} -> {resp.status_code}")
        verify = self.client.post(f"/api/v1/imports/{import_id}/verify", headers=headers_b)
        self.assertEqual(verify.status_code, 404)
        listing = self.client.get("/api/v1/imports", headers=headers_b)
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()["count"], 0)

    def test_client_supplied_other_org_is_rejected(self):
        # User A claims to act for Org B: server-side profile wins -> 403.
        resp = import_as(self.client, "token-a", org_id=self.org_b)
        self.assertEqual(resp.status_code, 403)
        # User B explicitly naming Org A is likewise rejected.
        resp_b = self.client.get(
            "/api/v1/imports",
            headers={
                "Authorization": "Bearer token-b",
                "X-Organization-Id": self.org_a,
            },
        )
        self.assertEqual(resp_b.status_code, 403)

    def test_missing_or_invalid_token_is_401(self):
        self.assertEqual(self.client.get("/api/v1/imports").status_code, 401)
        bad = self.client.get(
            "/api/v1/imports", headers={"Authorization": "Bearer nope"}
        )
        self.assertEqual(bad.status_code, 401)
        self.assertEqual(
            self.client.post("/api/v1/imports", json={"csv": CSV_TEXT}).status_code, 401
        )

    def test_idempotent_replay_same_content(self):
        first = import_as(self.client, "token-a", idem="key-1")
        second = import_as(self.client, "token-a", idem="key-1")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(first.json()["import_id"], second.json()["import_id"])

    def test_idempotency_key_reuse_with_different_content_conflicts(self):
        first = import_as(self.client, "token-a", idem="key-2")
        self.assertEqual(first.status_code, 201)
        headers = {"Authorization": "Bearer token-a", "Idempotency-Key": "key-2"}
        conflict = self.client.post(
            "/api/v1/imports",
            headers=headers,
            json={
                "csv": CSV_TEXT.replace("1.5", "9.9"),
                "filename": "synthetic.csv",
                "spec": SPEC,
            },
        )
        self.assertEqual(conflict.status_code, 409)

    def test_same_idempotency_key_in_other_org_is_independent(self):
        resp_a = import_as(self.client, "token-a", idem="shared-key")
        resp_b = import_as(self.client, "token-b", idem="shared-key")
        self.assertEqual(resp_a.status_code, 201)
        self.assertEqual(resp_b.status_code, 201)
        self.assertNotEqual(resp_a.json()["import_id"], resp_b.json()["import_id"])
        self.assertEqual(resp_a.json()["organization_id"], self.org_a)
        self.assertEqual(resp_b.json()["organization_id"], self.org_b)

    def test_unknown_import_is_404(self):
        headers = {"Authorization": "Bearer token-a"}
        resp = self.client.get("/api/v1/imports/does-not-exist", headers=headers)
        self.assertEqual(resp.status_code, 404)

    def test_report_json_is_independently_verifiable(self):
        created = import_as(self.client, "token-a")
        import_id = created.json()["import_id"]
        headers = {"Authorization": "Bearer token-a"}
        report = self.client.get(f"/api/v1/imports/{import_id}/report", headers=headers)
        from industrial_measurement_traceability.csv_ingestion.service import (
            CsvIngestionService,
        )

        verdict = CsvIngestionService.verify_report(
            json.dumps(report.json(), ensure_ascii=False, sort_keys=True)
        )
        self.assertTrue(verdict["valid"], verdict)


    def test_viewer_can_read_but_cannot_mutate_imports_or_monitoring(self):
        headers = {"Authorization": "Bearer token-viewer"}
        self.assertEqual(self.client.get("/api/v1/imports", headers=headers).status_code, 200)
        denied_import = import_as(self.client, "token-viewer")
        self.assertEqual(denied_import.status_code, 403)
        self.assertEqual(denied_import.json()["detail"]["error"], "insufficient_permissions")
        owner_import = import_as(self.client, "token-a")
        import_id = owner_import.json()["import_id"]
        denied_verify = self.client.post(f"/api/v1/imports/{import_id}/verify", headers=headers)
        self.assertEqual(denied_verify.status_code, 403)

        read_projects = self.client.get("/api/v1/monitoring/projects", headers=headers)
        self.assertEqual(read_projects.status_code, 200)
        denied_project = self.client.post(
            "/api/v1/monitoring/projects", headers=headers, json={"name": "should-not-exist"}
        )
        self.assertEqual(denied_project.status_code, 403)
        self.assertEqual(denied_project.json()["detail"]["error"], "insufficient_permissions")



class SupabaseRepositoryEventIdTests(unittest.TestCase):
    """Regression: kernel event_id must survive a PostgreSQL round-trip.

    imt.trace_events has no event_id column; the repository stores the
    kernel id inside payload_json under a reserved key and restores it
    verbatim on read, otherwise verify_event_chain fails after storage.
    """

    def test_event_id_preserved_through_payload_round_trip(self):
        from industrial_measurement_traceability.storage.supabase_repository import (
            SupabaseIMTRepository,
        )

        repo = SupabaseIMTRepository.__new__(SupabaseIMTRepository)
        captured: dict[str, object] = {}

        class FakeCursor:
            description = []

            def execute(self, sql, params=None):
                captured["sql"] = sql
                captured["params"] = params

            def executemany(self, sql, rows):
                captured["rows"] = list(rows)

            def fetchone(self):
                return (1,)

            def fetchall(self):
                return []

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        class FakeConnection:
            def cursor(self):
                return FakeCursor()

            def commit(self):
                pass

            def rollback(self):
                pass

            def close(self):
                pass

        repo._connect = lambda: FakeConnection()  # type: ignore[method-assign]
        events = [
            {
                "event_id": "evt-kernel-42",
                "trace_id": "csv:test",
                "sequence": 0,
                "event_type": "IMPORT_RECEIVED",
                "payload_json": {"filename": "synthetic.csv"},
                "occurred_at": "2026-01-01T00:00:00Z",
                "previous_event_hash": None,
                "event_hash": "a" * 64,
            }
        ]
        repo.add_trace_events("11111111-1111-4111-8111-111111111111", "import-1", events)
        stored_payload = json.loads(captured["rows"][0][5])
        self.assertEqual(stored_payload["__imt_event_id"], "evt-kernel-42")
        self.assertEqual(stored_payload["filename"], "synthetic.csv")


class SupabaseTokenVerifierTests(unittest.TestCase):
    def test_requires_url_and_key(self):
        from industrial_measurement_traceability.supabase_api import (
            SupabaseTokenVerifier,
        )

        with self.assertRaises(ValueError):
            SupabaseTokenVerifier("", "anon-key")
        with self.assertRaises(ValueError):
            SupabaseTokenVerifier("https://example.supabase.co", "")

    def test_empty_token_rejected_without_network(self):
        from industrial_measurement_traceability.supabase_api import (
            SupabaseTokenVerifier,
        )

        verifier = SupabaseTokenVerifier(
            "https://ugiklcufbucfrjwdvzof.supabase.co", "anon-key"
        )
        self.assertIsNone(verifier.verify(""))
        self.assertIsNone(verifier.verify(None))  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
