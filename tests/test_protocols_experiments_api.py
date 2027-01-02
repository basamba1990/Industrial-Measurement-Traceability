from __future__ import annotations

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

PROTOCOL_PAYLOAD = {
    "code": "mil.field-trial",
    "version": "1.0.0",
    "title": "Protocole essai mil",
    "protocol": {
        "steps": [{"step": "prepare"}, {"step": "sow"}, {"step": "harvest"}],
        "notes": "forme libre bornée, conformité structurelle uniquement",
    },
}


class ProtocolsExperimentsApiTests(unittest.TestCase):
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

    def create_protocol(self, token: str = "token-a", project_id: str | None = None, payload=PROTOCOL_PAYLOAD):
        return self.client.post(
            "/api/v1/protocols",
            headers=self.headers(token),
            json={"project_id": project_id or self.project_a, **payload},
        )

    def create_experiment(self, token: str = "token-a", **overrides):
        body = {
            "project_id": self.project_a,
            "code": "exp-2026-01",
            "title": "Expérimentation 1",
        }
        body.update(overrides)
        return self.client.post("/api/v1/experiments", headers=self.headers(token), json=body)

    def test_protocol_creation_versioning_duplicate_and_immutability_snapshot(self):
        created = self.create_protocol()
        self.assertEqual(created.status_code, 201, created.text)
        body = created.json()
        self.assertEqual(body["code"], "mil.field-trial")
        self.assertEqual(body["version"], "1.0.0")
        self.assertEqual(body["status"], "draft")
        self.assertEqual(body["contract_version"], "imt-protocol.v1")
        self.assertEqual(len(body["protocol_sha256"]), 64)
        duplicate = self.create_protocol()
        self.assertEqual(duplicate.status_code, 409, duplicate.text)
        self.assertEqual(duplicate.json()["detail"]["error"], "protocol_version_exists")
        v2 = self.create_protocol(payload={**PROTOCOL_PAYLOAD, "version": "2.0.0", "title": "Protocole v2"})
        self.assertEqual(v2.status_code, 201, v2.text)
        listing = self.client.get(
            f"/api/v1/protocols?project_id={self.project_a}", headers=self.headers("token-a"))
        self.assertEqual(listing.status_code, 200, listing.text)
        self.assertEqual(listing.json()["count"], 2)
        one = self.client.get(f"/api/v1/protocols/{body['protocol_id']}", headers=self.headers("token-a"))
        self.assertEqual(one.status_code, 200, one.text)
        self.assertEqual(one.json()["protocol_id"], body["protocol_id"])
        stored = self.repo.get_protocol(self.org_a, body["protocol_id"])
        stored["protocol_json"]["steps"][0]["step"] = "tampered"
        reread = self.repo.get_protocol(self.org_a, body["protocol_id"])
        self.assertEqual(reread["protocol_json"]["steps"][0]["step"], "prepare")
        invalid = self.create_protocol(payload={**PROTOCOL_PAYLOAD, "version": "3.0.0", "code": "Bad Code!"})
        self.assertEqual(invalid.status_code, 422, invalid.text)
        self.assertEqual(invalid.json()["detail"]["error"], "invalid_protocol")

    def test_protocol_cross_tenant_and_viewer_rules(self):
        created = self.create_protocol().json()
        denied_get = self.client.get(f"/api/v1/protocols/{created['protocol_id']}", headers=self.headers("token-b"))
        self.assertEqual(denied_get.status_code, 404, denied_get.text)
        denied_list = self.client.get(
            f"/api/v1/protocols?project_id={self.project_a}", headers=self.headers("token-b"))
        self.assertEqual(denied_list.status_code, 404, denied_list.text)
        denied_create = self.create_protocol("token-b", self.project_a)
        self.assertEqual(denied_create.status_code, 404, denied_create.text)
        viewer_get = self.client.get(f"/api/v1/protocols/{created['protocol_id']}", headers=self.headers("token-viewer"))
        self.assertEqual(viewer_get.status_code, 200, viewer_get.text)
        viewer_create = self.create_protocol("token-viewer", payload={**PROTOCOL_PAYLOAD, "version": "9.0.0"})
        self.assertEqual(viewer_create.status_code, 403, viewer_create.text)

    def test_experiment_coherence_project_protocol_schema(self):
        schema = self.create_schema().json()
        protocol = self.create_protocol().json()
        schema_b = self.create_schema("token-b", self.project_b).json()
        protocol_b = self.create_protocol("token-b", self.project_b).json()
        ok = self.create_experiment(
            protocol_id=protocol["protocol_id"], scientific_schema_id=schema["scientific_schema_id"])
        self.assertEqual(ok.status_code, 201, ok.text)
        exp = ok.json()
        self.assertEqual(exp["protocol_version"], "1.0.0")
        self.assertEqual(exp["status"], "planned")
        self.assertEqual(exp["scientific_schema_version"], "1.0.0")
        self.assertEqual(exp["scientific_schema_sha256"], schema["schema_sha256"])
        duplicate = self.create_experiment(protocol_id=protocol["protocol_id"])
        self.assertEqual(duplicate.status_code, 409, duplicate.text)
        self.assertEqual(duplicate.json()["detail"]["error"], "experiment_code_exists")
        wrong_project_protocol = self.create_experiment(
            protocol_id=protocol_b["protocol_id"], code="exp-foreign")
        self.assertEqual(wrong_project_protocol.status_code, 404, wrong_project_protocol.text)
        wrong_project_schema = self.create_experiment(
            protocol_id=protocol["protocol_id"], scientific_schema_id=schema_b["scientific_schema_id"],
            code="exp-schema-foreign")
        self.assertEqual(wrong_project_schema.status_code, 404, wrong_project_schema.text)
        wrong_version = self.create_experiment(
            protocol_id=protocol["protocol_id"], protocol_version="2.0.0", code="exp-version")
        self.assertEqual(wrong_version.status_code, 422, wrong_version.text)
        self.assertEqual(wrong_version.json()["detail"]["error"], "experiment_protocol_mismatch")
        listing = self.client.get(
            f"/api/v1/experiments?project_id={self.project_a}", headers=self.headers("token-a"))
        self.assertEqual(listing.json()["count"], 1)
        one = self.client.get(f"/api/v1/experiments/{exp['experiment_id']}", headers=self.headers("token-a"))
        self.assertEqual(one.status_code, 200, one.text)
        foreign = self.client.get(f"/api/v1/experiments/{exp['experiment_id']}", headers=self.headers("token-b"))
        self.assertEqual(foreign.status_code, 404, foreign.text)
        viewer_create = self.create_experiment("token-viewer", protocol_id=protocol["protocol_id"], code="exp-viewer")
        self.assertEqual(viewer_create.status_code, 403, viewer_create.text)

    def test_linked_import_full_chain_receipt_and_verify(self):
        schema = self.create_schema().json()
        protocol = self.create_protocol().json()
        experiment = self.create_experiment(
            protocol_id=protocol["protocol_id"],
            scientific_schema_id=schema["scientific_schema_id"]).json()
        imported = self.client.post(
            "/api/v1/imports", headers=self.headers("token-a"),
            json={
                "csv": CSV_VALID, "filename": "mil.csv", "spec": SPEC_DECLARED_UNIT,
                "project_id": self.project_a,
                "scientific_schema_id": schema["scientific_schema_id"],
                "experiment_id": experiment["experiment_id"],
                "protocol_id": protocol["protocol_id"],
            })
        self.assertEqual(imported.status_code, 201, imported.text)
        body = imported.json()
        self.assertEqual(body["experiment"]["experiment_id"], experiment["experiment_id"])
        self.assertEqual(body["experiment"]["protocol_version"], "1.0.0")
        self.assertEqual(body["protocol"]["code"], "mil.field-trial")
        self.assertEqual(body["protocol"]["protocol_sha256"], protocol["protocol_sha256"])
        detail = self.client.get(f"/api/v1/imports/{body['import_id']}", headers=self.headers("token-a")).json()
        self.assertEqual(detail["experiment_id"], experiment["experiment_id"])
        self.assertEqual(detail["protocol_id"], protocol["protocol_id"])
        receipt = self.client.get(f"/api/v1/imports/{body['import_id']}/receipt", headers=self.headers("token-a")).json()
        self.assertEqual(receipt["receipt"]["experiment"]["code"], "exp-2026-01")
        self.assertEqual(receipt["receipt"]["protocol"]["version"], "1.0.0")
        verification = self.client.post(f"/api/v1/imports/{body['import_id']}/verify", headers=self.headers("token-a"))
        self.assertEqual(verification.status_code, 200, verification.text)
        v = verification.json()
        self.assertEqual(v["status"], "VERIFIED")
        self.assertTrue(v["protocol_reference_valid"])
        self.assertTrue(v["experiment_reference_valid"])
        self.assertTrue(v["schema_reference_valid"])
        self.assertTrue(v["receipt_hash_valid"])

    def test_linked_import_mismatches_partial_and_historical(self):
        schema = self.create_schema().json()
        protocol = self.create_protocol().json()
        experiment = self.create_experiment(
            protocol_id=protocol["protocol_id"],
            scientific_schema_id=schema["scientific_schema_id"]).json()
        experiment2 = self.create_experiment(
            protocol_id=protocol["protocol_id"], code="exp-2026-02",
            scientific_schema_id=schema["scientific_schema_id"]).json()
        base = {
            "csv": CSV_VALID, "filename": "mil.csv", "spec": SPEC_DECLARED_UNIT,
            "project_id": self.project_a,
            "scientific_schema_id": schema["scientific_schema_id"],
        }
        partial = self.client.post("/api/v1/imports", headers=self.headers("token-a"),
                                   json={**base, "experiment_id": experiment["experiment_id"]})
        self.assertEqual(partial.status_code, 422, partial.text)
        self.assertEqual(partial.json()["detail"]["error"], "experiment_link_required")
        wrong_protocol = self.client.post("/api/v1/imports", headers=self.headers("token-a"),
                                          json={**base, "experiment_id": experiment["experiment_id"],
                                                "protocol_id": experiment2["experiment_id"]})
        self.assertIn(wrong_protocol.status_code, (404, 422), wrong_protocol.text)
        foreign_experiment = self.client.post(
            "/api/v1/imports", headers=self.headers("token-b"),
            json={**base, "experiment_id": experiment["experiment_id"], "protocol_id": protocol["protocol_id"]})
        self.assertEqual(foreign_experiment.status_code, 404, foreign_experiment.text)
        historical = self.client.post(
            "/api/v1/imports", headers=self.headers("token-a"),
            json={"csv": "sensor,reading,observed_at\ns1,1.5,2026-01-01T00:00:00Z\n",
                  "filename": "legacy.csv", "spec": {
                      "version": "imt-csv-import.v1",
                      "columns": [
                          {"source": "sensor", "target": "source_id"},
                          {"source": "reading", "target": "pressure", "value_type": "number", "unit": "bar"},
                          {"source": "observed_at", "target": "observed_at"},
                      ], "timestamp": {"column": "observed_at"}, "delimiter": ","}})
        self.assertEqual(historical.status_code, 201, historical.text)
        self.assertIsNone(historical.json()["experiment"])
        self.assertIsNone(historical.json()["protocol"])
        verification = self.client.post(
            f"/api/v1/imports/{historical.json()['import_id']}/verify", headers=self.headers("token-a")).json()
        self.assertTrue(verification["protocol_reference_valid"])
        self.assertTrue(verification["experiment_reference_valid"])

    def test_linked_import_idempotency_conflict_on_other_experiment(self):
        schema = self.create_schema().json()
        protocol = self.create_protocol().json()
        exp1 = self.create_experiment(
            protocol_id=protocol["protocol_id"],
            scientific_schema_id=schema["scientific_schema_id"]).json()
        exp2 = self.create_experiment(
            protocol_id=protocol["protocol_id"], code="exp-2026-02",
            scientific_schema_id=schema["scientific_schema_id"]).json()
        headers = {**self.headers("token-a"), "Idempotency-Key": "linked-import-key-001"}
        def payload(exp):
            return {"csv": CSV_VALID, "filename": "mil.csv", "spec": SPEC_DECLARED_UNIT,
                    "project_id": self.project_a,
                    "scientific_schema_id": schema["scientific_schema_id"],
                    "experiment_id": exp["experiment_id"], "protocol_id": protocol["protocol_id"]}
        first = self.client.post("/api/v1/imports", headers=headers, json=payload(exp1))
        self.assertEqual(first.status_code, 201, first.text)
        replay = self.client.post("/api/v1/imports", headers=headers, json=payload(exp1))
        self.assertEqual(replay.status_code, 201, replay.text)
        self.assertEqual(replay.json()["import_id"], first.json()["import_id"])
        conflict = self.client.post("/api/v1/imports", headers=headers, json=payload(exp2))
        self.assertEqual(conflict.status_code, 409, conflict.text)
        self.assertEqual(conflict.json()["detail"]["error"], "idempotency_key_reused_with_different_content")
        self.assertEqual(self.client.get("/api/v1/imports", headers=self.headers("token-a")).json()["count"], 1)

    def test_multipart_linked_import(self):
        schema = self.create_schema().json()
        protocol = self.create_protocol().json()
        experiment = self.create_experiment(
            protocol_id=protocol["protocol_id"],
            scientific_schema_id=schema["scientific_schema_id"]).json()
        response = self.client.post(
            "/api/v1/imports", headers=self.headers("token-a"),
            data={"spec": json.dumps(SPEC_DECLARED_UNIT), "project_id": self.project_a,
                  "scientific_schema_id": schema["scientific_schema_id"],
                  "experiment_id": experiment["experiment_id"],
                  "protocol_id": protocol["protocol_id"]},
            files={"file": ("mil.csv", CSV_VALID.encode("utf-8"), "text/csv")})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["experiment"]["experiment_id"], experiment["experiment_id"])
        self.assertEqual(response.json()["accepted_count"], 1)


if __name__ == "__main__":
    unittest.main()
