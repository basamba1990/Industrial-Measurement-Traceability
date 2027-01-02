from __future__ import annotations

import copy
import json
import unittest

from fastapi.testclient import TestClient

from industrial_measurement_traceability.storage.memory_repository import MemoryIMTRepository
from industrial_measurement_traceability.supabase_api import (
    StaticTokenVerifier,
    SupabaseImportService,
    create_supabase_app,
)


SCHEMA_V1 = {
    "contract_version": "imt-scientific-dataset.v1",
    "schema_id": "mil.field-trial",
    "version": "1.0.0",
    "discipline_id": "agronomy",
    "title": "Essai agronomique sur le mil",
    "allow_extra_fields": False,
    "variables": [
        {"key": "observed_at", "label": "Date d’observation", "value_type": "datetime", "required": True},
        {"key": "yield", "label": "Rendement", "value_type": "number", "required": True,
         "unit": "kg/ha", "minimum": 0, "maximum": 2.0},
    ],
}

SPEC_DECLARED_UNIT = {
    "version": "imt-csv-import.v1",
    "columns": [
        {"source": "date", "target": "observed_at", "value_type": "string"},
        {"source": "yield_kg_ha", "target": "yield", "value_type": "number",
         "unit": "kg/ha", "unit_policy": "declared_only"},
    ],
    "timestamp": {"column": "date"},
    "delimiter": ",",
}
CSV_VALID = "date,yield_kg_ha\n2026-01-01T00:00:00Z,1.4\n"


class ScientificSchemaApiTests(unittest.TestCase):
    def setUp(self):
        self.repo = MemoryIMTRepository()
        self.org_a = self.repo.create_organization("Org A")["id"]
        self.org_b = self.repo.create_organization("Org B")["id"]
        self.user_a = "11111111-1111-1111-1111-111111111111"
        self.user_b = "22222222-2222-2222-2222-222222222222"
        self.viewer = "33333333-3333-3333-3333-333333333333"
        self.repo.add_profile(self.user_a, self.org_a, "owner")
        self.repo.add_profile(self.user_b, self.org_b, "owner")
        self.repo.add_profile(self.viewer, self.org_a, "viewer")
        self.project_a = self.repo.add_monitoring_rows(
            self.org_a, "projects", [{"name": "Mil - essai 2026", "status": "active"}]
        )[0]["id"]
        self.project_b = self.repo.add_monitoring_rows(
            self.org_b, "projects", [{"name": "Projet privé Org B", "status": "active"}]
        )[0]["id"]
        verifier = StaticTokenVerifier({"token-a": self.user_a, "token-b": self.user_b, "token-viewer": self.viewer})
        service = SupabaseImportService(self.repo, verifier)
        self.client = TestClient(create_supabase_app(service), raise_server_exceptions=False)

    def headers(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def create_schema(self, token: str = "token-a", project_id: str | None = None, schema=SCHEMA_V1):
        return self.client.post(
            "/api/v1/scientific-schemas",
            headers=self.headers(token),
            json={"project_id": project_id or self.project_a, "schema": schema},
        )

    def test_schema_versions_are_tenant_project_scoped_and_immutable(self):
        created = self.create_schema()
        self.assertEqual(created.status_code, 201, created.text)
        schema_id = created.json()["scientific_schema_id"]
        self.assertEqual(len(created.json()["schema_sha256"]), 64)
        self.assertEqual(self.client.get(
            f"/api/v1/scientific-schemas?project_id={self.project_a}", headers=self.headers("token-a")
        ).json()["count"], 1)
        duplicate = self.create_schema()
        self.assertEqual(duplicate.status_code, 409)

        # Another organization cannot see, link to, or create under Org A's project.
        denied_list = self.client.get(
            f"/api/v1/scientific-schemas?project_id={self.project_a}", headers=self.headers("token-b")
        )
        self.assertEqual(denied_list.status_code, 404)
        denied_create = self.create_schema("token-b", self.project_a)
        self.assertEqual(denied_create.status_code, 404)

        # Viewer is read-only: list works; registration is denied.
        viewer_list = self.client.get(
            f"/api/v1/scientific-schemas?project_id={self.project_a}", headers=self.headers("token-viewer")
        )
        self.assertEqual(viewer_list.status_code, 200)
        self.assertEqual(self.create_schema("token-viewer").status_code, 403)

        stored = self.repo.get_scientific_schema(self.org_a, schema_id)
        stored["schema_json"]["title"] = "Tampering in repository fixture"
        # Persisted schema response remains a deep-copied immutable snapshot.
        self.assertNotEqual(self.repo.get_scientific_schema(self.org_a, schema_id)["schema_json"]["title"],
                            "Tampering in repository fixture")

    def test_linked_import_applies_schema_and_retains_unconverted_unit(self):
        schema = self.create_schema().json()
        imported = self.client.post(
            "/api/v1/imports",
            headers=self.headers("token-a"),
            json={
                "csv": CSV_VALID,
                "filename": "mil.csv",
                "spec": SPEC_DECLARED_UNIT,
                "project_id": self.project_a,
                "scientific_schema_id": schema["scientific_schema_id"],
            },
        )
        self.assertEqual(imported.status_code, 201, imported.text)
        body = imported.json()
        self.assertEqual(body["scientific_schema"]["version"], "1.0.0")
        self.assertEqual(body["scientific_schema"]["schema_sha256"], schema["schema_sha256"])
        detail = self.client.get(f"/api/v1/imports/{body['import_id']}", headers=self.headers("token-a")).json()
        self.assertEqual(detail["scientific_project_id"], self.project_a)
        self.assertEqual(detail["scientific_schema_id"], schema["scientific_schema_id"])
        record = self.client.get(f"/api/v1/imports/{body['import_id']}/records", headers=self.headers("token-a")).json()["records"][0]
        self.assertEqual(record["normalized"]["yield__declared_unit"], "kg/ha")
        self.assertEqual(record["normalized"]["yield__unit_conversion"], "NOT_PERFORMED")
        self.assertNotIn("yield__normalized", record["normalized"])

        receipt = self.client.get(f"/api/v1/imports/{body['import_id']}/receipt", headers=self.headers("token-a")).json()
        self.assertEqual(receipt["receipt"]["scientific_schema"]["schema_sha256"], schema["schema_sha256"])
        verification = self.client.post(f"/api/v1/imports/{body['import_id']}/verify", headers=self.headers("token-a")).json()
        self.assertEqual(verification["status"], "VERIFIED")
        self.assertTrue(verification["receipt_hash_valid"])
        self.assertTrue(verification["schema_reference_valid"])

        # Row-level value limits are technical validation only and are recorded as anomalies.
        invalid = self.client.post(
            "/api/v1/imports",
            headers=self.headers("token-a"),
            json={"csv": CSV_VALID.replace(",1.4", ",2.4"), "filename": "mil-invalid.csv",
                  "spec": SPEC_DECLARED_UNIT, "project_id": self.project_a,
                  "scientific_schema_id": schema["scientific_schema_id"]},
        )
        self.assertEqual(invalid.status_code, 201, invalid.text)
        self.assertEqual(invalid.json()["accepted_count"], 0)
        anomalies = self.client.get(f"/api/v1/imports/{invalid.json()['import_id']}/anomalies",
                                    headers=self.headers("token-a")).json()["anomalies"]
        self.assertIn("SCIENTIFIC_SCHEMA_VALUE_ABOVE_MAXIMUM", [item["code"] for item in anomalies])

    def test_cross_tenant_schema_import_and_partial_link_are_rejected(self):
        schema = self.create_schema().json()
        body = {"csv": CSV_VALID, "filename": "mil.csv", "spec": SPEC_DECLARED_UNIT,
                "project_id": self.project_a, "scientific_schema_id": schema["scientific_schema_id"]}
        foreign = self.client.post("/api/v1/imports", headers=self.headers("token-b"), json=body)
        self.assertEqual(foreign.status_code, 404)
        partial = self.client.post(
            "/api/v1/imports", headers=self.headers("token-a"),
            json={"csv": CSV_VALID, "filename": "legacy.csv", "spec": SPEC_DECLARED_UNIT,
                  "project_id": self.project_a},
        )
        self.assertEqual(partial.status_code, 422)

    def test_existing_conversion_mode_remains_default(self):
        response = self.client.post(
            "/api/v1/imports", headers=self.headers("token-a"),
            json={"csv": "sensor,reading,observed_at\ns1,1.5,2026-01-01T00:00:00Z\n",
                  "filename": "legacy.csv", "spec": {
                      "version": "imt-csv-import.v1",
                      "columns": [
                          {"source": "sensor", "target": "source_id"},
                          {"source": "reading", "target": "pressure", "value_type": "number", "unit": "bar"},
                          {"source": "observed_at", "target": "observed_at"},
                      ], "timestamp": {"column": "observed_at"}, "delimiter": ","}},
        )
        self.assertEqual(response.status_code, 201, response.text)
        rows = self.client.get(f"/api/v1/imports/{response.json()['import_id']}/records",
                               headers=self.headers("token-a")).json()["records"]
        normalized = rows[0]["normalized"]
        self.assertIn("pressure__normalized", normalized)
        self.assertNotIn("pressure__declared_unit", normalized)

    def test_partial_link_schema_without_project_is_rejected(self):
        schema = self.create_schema().json()
        response = self.client.post(
            "/api/v1/imports", headers=self.headers("token-a"),
            json={"csv": CSV_VALID, "filename": "partial.csv", "spec": SPEC_DECLARED_UNIT,
                  "scientific_schema_id": schema["scientific_schema_id"]},
        )
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(response.json()["detail"]["error"], "scientific_link_required")
        self.assertEqual(
            self.client.get("/api/v1/imports", headers=self.headers("token-a")).json()["count"], 0)

    def test_multipart_import_with_scientific_schema_link(self):
        schema = self.create_schema().json()
        response = self.client.post(
            "/api/v1/imports", headers=self.headers("token-a"),
            data={"spec": json.dumps(SPEC_DECLARED_UNIT),
                  "project_id": self.project_a,
                  "scientific_schema_id": schema["scientific_schema_id"]},
            files={"file": ("mil.csv", CSV_VALID.encode("utf-8"), "text/csv")},
        )
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["scientific_schema"]["version"], "1.0.0")
        self.assertEqual(body["scientific_schema"]["schema_sha256"], schema["schema_sha256"])
        self.assertEqual(body["accepted_count"], 1)
        detail = self.client.get(
            f"/api/v1/imports/{body['import_id']}", headers=self.headers("token-a")).json()
        self.assertEqual(detail["scientific_project_id"], self.project_a)
        self.assertEqual(detail["scientific_schema_id"], schema["scientific_schema_id"])
        self.assertEqual(detail["scientific_schema_version"], "1.0.0")
        self.assertEqual(detail["scientific_schema_sha256"], schema["schema_sha256"])

    def test_corrupted_stored_schema_returns_409_integrity_error(self):
        schema = self.create_schema().json()
        row_id = schema["scientific_schema_id"]
        stored = self.repo.scientific_dataset_schemas[row_id]
        original = copy.deepcopy(stored["schema_json"])
        stored["schema_json"] = dict(original, title="Tampered after registration")
        try:
            response = self.client.post(
                "/api/v1/imports", headers=self.headers("token-a"),
                json={"csv": CSV_VALID, "filename": "mil.csv", "spec": SPEC_DECLARED_UNIT,
                      "project_id": self.project_a, "scientific_schema_id": row_id},
            )
        finally:
            stored["schema_json"] = original
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()["detail"]["error"], "scientific_schema_integrity_error")
        self.assertEqual(
            self.client.get("/api/v1/imports", headers=self.headers("token-a")).json()["count"], 0)

    def test_idempotency_key_reuse_with_different_schema_conflicts(self):
        schema_v1 = self.create_schema().json()
        schema_v2_payload = dict(SCHEMA_V1, version="2.0.0", title="Essai mil v2")
        schema_v2 = self.create_schema(schema=schema_v2_payload).json()
        headers = {**self.headers("token-a"), "Idempotency-Key": "mil-import-key-001"}
        first = self.client.post(
            "/api/v1/imports", headers=headers,
            json={"csv": CSV_VALID, "filename": "mil.csv", "spec": SPEC_DECLARED_UNIT,
                  "project_id": self.project_a,
                  "scientific_schema_id": schema_v1["scientific_schema_id"]},
        )
        self.assertEqual(first.status_code, 201, first.text)
        replay_same = self.client.post(
            "/api/v1/imports", headers=headers,
            json={"csv": CSV_VALID, "filename": "mil.csv", "spec": SPEC_DECLARED_UNIT,
                  "project_id": self.project_a,
                  "scientific_schema_id": schema_v1["scientific_schema_id"]},
        )
        self.assertEqual(replay_same.status_code, 201, replay_same.text)
        self.assertEqual(replay_same.json()["import_id"], first.json()["import_id"])
        conflict = self.client.post(
            "/api/v1/imports", headers=headers,
            json={"csv": CSV_VALID, "filename": "mil.csv", "spec": SPEC_DECLARED_UNIT,
                  "project_id": self.project_a,
                  "scientific_schema_id": schema_v2["scientific_schema_id"]},
        )
        self.assertEqual(conflict.status_code, 409, conflict.text)
        self.assertEqual(conflict.json()["detail"]["error"],
                         "idempotency_key_reused_with_different_content")
        self.assertEqual(
            self.client.get("/api/v1/imports", headers=self.headers("token-a")).json()["count"], 1)

    def test_schema_version_2_coexists_with_version_1(self):
        v1 = self.create_schema().json()
        v2_payload = dict(SCHEMA_V1, version="2.0.0", title="Essai agronomique sur le mil (v2)")
        v2 = self.create_schema(schema=v2_payload)
        self.assertEqual(v2.status_code, 201, v2.text)
        v2_body = v2.json()
        self.assertEqual(v2_body["version"], "2.0.0")
        self.assertEqual(v2_body["schema_id"], "mil.field-trial")
        self.assertNotEqual(v2_body["scientific_schema_id"], v1["scientific_schema_id"])
        self.assertNotEqual(v2_body["schema_sha256"], v1["schema_sha256"])
        listing = self.client.get(
            f"/api/v1/scientific-schemas?project_id={self.project_a}",
            headers=self.headers("token-a")).json()
        self.assertEqual(listing["count"], 2)
        versions = {item["version"]: item["scientific_schema_id"] for item in listing["schemas"]}
        self.assertEqual(versions["1.0.0"], v1["scientific_schema_id"])
        self.assertEqual(versions["2.0.0"], v2_body["scientific_schema_id"])
        stored_v1 = self.repo.get_scientific_schema(self.org_a, v1["scientific_schema_id"])
        self.assertEqual(stored_v1["version"], "1.0.0")
        self.assertEqual(stored_v1["schema_json"]["title"], "Essai agronomique sur le mil")


if __name__ == "__main__":
    unittest.main()
