"""Tests for the Monitoring & Evaluation module.

Covers pure calculations, quality detection, API authorization and
organization isolation, using the same in-memory repository pattern as
``test_supabase_p1.py``. No production data is touched.
"""
from __future__ import annotations

import unittest
import io
import zipfile

from fastapi.testclient import TestClient

from industrial_measurement_traceability.monitoring.core import (
    achievement_band,
    achievement_rate,
    descriptive_stats,
    detect_quality_issues,
    gap,
    summarize_indicator,
)
from industrial_measurement_traceability.monitoring.demo_data import build_demo_dataset
from industrial_measurement_traceability.storage.memory_repository import MemoryIMTRepository
from industrial_measurement_traceability.supabase_api import (
    StaticTokenVerifier,
    SupabaseImportService,
    create_supabase_app,
)


def build_client():
    repository = MemoryIMTRepository()
    org_a = repository.create_organization("Org A")
    org_b = repository.create_organization("Org B")
    user_a = "11111111-1111-1111-1111-111111111111"
    user_b = "22222222-2222-2222-2222-222222222222"
    repository.add_profile(user_a, org_a["id"], role="owner")
    repository.add_profile(user_b, org_b["id"], role="owner")
    service = SupabaseImportService(
        repository, StaticTokenVerifier({"token-a": user_a, "token-b": user_b})
    )
    client = TestClient(create_supabase_app(service), raise_server_exceptions=False)
    return client, org_a["id"], org_b["id"]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class MonitoringCoreTests(unittest.TestCase):
    def test_achievement_rate_and_gap(self):
        self.assertEqual(achievement_rate(100, 80), 80.0)
        self.assertEqual(achievement_rate(0, 5), None)
        self.assertEqual(achievement_rate(None, 5), None)
        self.assertEqual(gap(100, 80), -20)
        self.assertEqual(gap(None, 80), None)

    def test_directional_ratio_and_invalid_numbers(self):
        base = {"id": "i", "target_value": 10, "actual_value": 5, "direction": "lower_is_better"}
        self.assertEqual(summarize_indicator(base, [])["achievement_rate"], 200.0)
        self.assertEqual(summarize_indicator(base, [])["direction"], "lower_is_better")
        base["actual_value"] = 0
        self.assertIsNone(summarize_indicator(base, [])["achievement_rate"])
        base.update(target_value=0, actual_value=2)
        self.assertIsNone(summarize_indicator(base, [])["achievement_rate"])

    def test_achievement_bands(self):
        self.assertEqual(achievement_band(None), "unknown")
        self.assertEqual(achievement_band(105), "reached")
        self.assertEqual(achievement_band(80), "on_track")
        self.assertEqual(achievement_band(60), "at_risk")
        self.assertEqual(achievement_band(20), "critical")

    def test_descriptive_stats_empty_and_series(self):
        self.assertEqual(descriptive_stats([])["count"], 0)
        stats = descriptive_stats([10.0, 20.0, 30.0])
        self.assertEqual(stats["count"], 3)
        self.assertEqual(stats["mean"], 20.0)
        self.assertEqual(stats["median"], 20.0)

    def test_quality_detection_on_demo_dataset(self):
        dataset = build_demo_dataset()
        issues = detect_quality_issues(
            dataset["indicators"], dataset["observations"], dataset["data_sources"]
        )
        codes = {issue["code"] for issue in issues}
        self.assertIn("missing_value", codes)
        self.assertIn("duplicate_observation", codes)
        self.assertIn("achievement_over_100", codes)
        self.assertIn("negative_value", codes)
        self.assertIn("missing_source", codes)


class MonitoringApiTests(unittest.TestCase):
    def setUp(self):
        self.client, self.org_a, self.org_b = build_client()

    def test_requires_authentication(self):
        response = self.client.get("/api/v1/monitoring/projects")
        self.assertEqual(response.status_code, 401)

    def test_seed_demo_and_overview(self):
        seeded = self.client.post("/api/v1/monitoring/demo/seed", headers=auth("token-a"))
        self.assertEqual(seeded.status_code, 200, seeded.text)
        self.assertTrue(seeded.json()["seeded"])
        for endpoint, key in (("projects", "projects"), ("indicators", "indicators"), ("observations", "observations"), ("data-sources", "data_sources")):
            rows = self.client.get(f"/api/v1/monitoring/{endpoint}", headers=auth("token-a")).json()[key]
            self.assertTrue(rows)
            self.assertTrue(all(row.get("is_demo") is True for row in rows))

        overview = self.client.get("/api/v1/monitoring/overview", headers=auth("token-a"))
        self.assertEqual(overview.status_code, 200, overview.text)
        body = overview.json()
        self.assertEqual(body["project_count"], 1)
        self.assertEqual(body["indicator_count"], 4)
        self.assertIsNotNone(body["mean_achievement_rate"])
        self.assertEqual(len(body["regional_comparison"]), 1)
        self.assertEqual(self.client.get("/api/v1/monitoring/projects", headers=auth("token-a")).json()["projects"][0]["code"], "DEMO-RIZ-001")

        again = self.client.post("/api/v1/monitoring/demo/seed", headers=auth("token-a"))
        self.assertFalse(again.json()["seeded"])

    def test_isolation_between_organizations(self):
        self.client.post("/api/v1/monitoring/demo/seed", headers=auth("token-a"))
        projects_b = self.client.get("/api/v1/monitoring/projects", headers=auth("token-b"))
        self.assertEqual(projects_b.status_code, 200)
        self.assertEqual(projects_b.json()["count"], 0)

        seed_b = self.client.post("/api/v1/monitoring/demo/seed", headers=auth("token-b"))
        self.assertTrue(seed_b.json()["seeded"])
        project_a = self.client.get("/api/v1/monitoring/projects", headers=auth("token-a")).json()["projects"][0]
        project_b = self.client.get("/api/v1/monitoring/projects", headers=auth("token-b")).json()["projects"][0]
        self.assertNotEqual(project_a["id"], project_b["id"])
        indicator_b = self.client.get("/api/v1/monitoring/indicators", headers=auth("token-b")).json()["indicators"][0]
        self.assertEqual(indicator_b["project_id"], project_b["id"])

        # A project created by org A is invisible (404) to org B.
        created = self.client.post(
            "/api/v1/monitoring/projects",
            headers=auth("token-a"),
            json={"code": "P-A", "name": "Projet A", "status": "active"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        project_id = created.json()["id"]
        as_b = self.client.get(f"/api/v1/monitoring/projects/{project_id}", headers=auth("token-b"))
        self.assertEqual(as_b.status_code, 404)

    def test_create_project_and_indicator(self):
        project = self.client.post(
            "/api/v1/monitoring/projects",
            headers=auth("token-a"),
            json={"code": "P-1", "name": "Projet test", "region": "Nord", "status": "active"},
        )
        self.assertEqual(project.status_code, 201, project.text)
        indicator = self.client.post(
            "/api/v1/monitoring/indicators",
            headers=auth("token-a"),
            json={
                "project_id": project.json()["id"],
                "name": "Indicateur test",
                "unit": "%",
                "target_value": 100,
                "actual_value": 50,
                "period": "2026-S1",
            },
        )
        self.assertEqual(indicator.status_code, 201, indicator.text)

        summaries = self.client.get("/api/v1/monitoring/indicators", headers=auth("token-a"))
        self.assertEqual(summaries.json()["count"], 1)
        self.assertEqual(summaries.json()["indicators"][0]["achievement_rate"], 50.0)

    def test_indicator_with_foreign_project_rejected(self):
        self.client.post("/api/v1/monitoring/demo/seed", headers=auth("token-a"))
        projects = self.client.get("/api/v1/monitoring/projects", headers=auth("token-a")).json()
        foreign_project_id = projects["projects"][0]["id"]
        response = self.client.post(
            "/api/v1/monitoring/indicators",
            headers=auth("token-b"),
            json={"project_id": foreign_project_id, "name": "X"},
        )
        self.assertEqual(response.status_code, 404)

    def test_observation_source_creation_negative_and_invalid_values(self):
        p = self.client.post("/api/v1/monitoring/projects", headers=auth("token-a"), json={"name":"P"}).json()
        i = self.client.post("/api/v1/monitoring/indicators", headers=auth("token-a"), json={"project_id":p["id"],"name":"I"}).json()
        src = self.client.post("/api/v1/monitoring/data-sources", headers=auth("token-a"), json={"name":"S","method":"survey"}).json()
        obs = self.client.post("/api/v1/monitoring/observations", headers=auth("token-a"), json={"indicator_id":i["id"],"value":-2,"source_id":src["id"],"period":"2026"})
        self.assertEqual(obs.status_code, 201, obs.text)
        self.assertEqual(obs.json()["value"], -2.0)
        for value in ("NaN", "Infinity", "-Infinity", "abc"):
            r = self.client.post("/api/v1/monitoring/observations", headers=auth("token-a"), json={"indicator_id":i["id"],"value":value})
            self.assertEqual(r.status_code, 422, r.text)

    def test_persisted_observations_drive_summaries_and_period_filters(self):
        project = self.client.post("/api/v1/monitoring/projects", headers=auth("token-a"), json={"name": "P", "region": "Nord"}).json()
        indicator = self.client.post("/api/v1/monitoring/indicators", headers=auth("token-a"), json={
            "project_id": project["id"], "name": "I", "target_value": 10, "period": "2026-S2",
        }).json()
        observation = self.client.post("/api/v1/monitoring/observations", headers=auth("token-a"), json={
            "indicator_id": indicator["id"], "period": "2026-S1", "region": "Nord", "value": 5,
        })
        self.assertEqual(observation.status_code, 201, observation.text)
        summary = self.client.get("/api/v1/monitoring/indicators?period=2026-S1", headers=auth("token-a")).json()
        self.assertEqual(summary["count"], 1)
        self.assertEqual(summary["indicators"][0]["actual_value"], 5.0)
        self.assertEqual(summary["indicators"][0]["achievement_rate"], 50.0)
        overview = self.client.get(f"/api/v1/monitoring/overview?project_id={project['id']}&region=Nord&period=2026-S1", headers=auth("token-a")).json()
        self.assertEqual(overview["project_count"], 1)
        self.assertEqual(overview["indicator_count"], 1)
        self.assertEqual(overview["observation_count"], 1)
        observations = self.client.get("/api/v1/monitoring/observations?period=2026-S1&region=Nord", headers=auth("token-a")).json()
        self.assertEqual(observations["count"], 1)

    def test_lower_is_better_uses_direction_in_dashboard(self):
        project = self.client.post("/api/v1/monitoring/projects", headers=auth("token-a"), json={"name": "P"}).json()
        created = self.client.post("/api/v1/monitoring/indicators", headers=auth("token-a"), json={
            "project_id": project["id"], "name": "Délai", "target_value": 10,
            "actual_value": 5, "direction": "lower_is_better",
        }).json()
        summary = self.client.get("/api/v1/monitoring/indicators", headers=auth("token-a")).json()
        indicator = summary["indicators"][0]
        self.assertEqual(created["direction"], "lower_is_better")
        self.assertEqual(indicator["direction"], "lower_is_better")
        self.assertEqual(indicator["achievement_rate"], 200.0)

    def test_cross_organization_source_references_rejected(self):
        foreign = self.client.post("/api/v1/monitoring/data-sources", headers=auth("token-b"), json={"name":"B"}).json()
        p = self.client.post("/api/v1/monitoring/projects", headers=auth("token-a"), json={"name":"P"}).json()
        ind = self.client.post("/api/v1/monitoring/indicators", headers=auth("token-a"), json={"project_id":p["id"],"name":"I","data_source_id":foreign["id"]})
        self.assertEqual(ind.status_code, 404)
        ind_id = self.client.post("/api/v1/monitoring/indicators", headers=auth("token-a"), json={"project_id":p["id"],"name":"I"}).json()["id"]
        obs = self.client.post("/api/v1/monitoring/observations", headers=auth("token-a"), json={"indicator_id":ind_id,"source_id":foreign["id"],"value":1})
        self.assertEqual(obs.status_code, 404)

    def test_quality_endpoint_reports_demo_anomalies(self):
        self.client.post("/api/v1/monitoring/demo/seed", headers=auth("token-a"))
        quality = self.client.get("/api/v1/monitoring/quality", headers=auth("token-a"))
        self.assertEqual(quality.status_code, 200, quality.text)
        codes = {issue["code"] for issue in quality.json()["issues"]}
        self.assertIn("missing_value", codes)
        self.assertIn("duplicate_observation", codes)

    def test_csv_export(self):
        self.client.post("/api/v1/monitoring/demo/seed", headers=auth("token-a"))
        export = self.client.get("/api/v1/monitoring/export/indicators.csv", headers=auth("token-a"))
        self.assertEqual(export.status_code, 200)
        self.assertIn("achievement_rate", export.text)
        self.assertIn("True", export.text)  # demo rows are flagged is_demo

        projects_export = self.client.get(
            "/api/v1/monitoring/export/projects.csv", headers=auth("token-a")
        )
        self.assertIn("DEMO-RIZ-001", projects_export.text)
        export_b = self.client.get("/api/v1/monitoring/export/projects.csv", headers=auth("token-b"))
        self.assertNotIn("DEMO-RIZ-001", export_b.text)

    def test_xlsx_export_is_valid_and_organization_scoped(self):
        self.client.post("/api/v1/monitoring/demo/seed", headers=auth("token-a"))
        response = self.client.get("/api/v1/monitoring/export/projects.xlsx", headers=auth("token-a"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("spreadsheetml.sheet", response.headers["content-type"])
        with zipfile.ZipFile(io.BytesIO(response.content)) as workbook:
            self.assertIn("xl/worksheets/sheet1.xml", workbook.namelist())
            sheet = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
            self.assertIn("DEMO-RIZ-001", sheet)
        response_b = self.client.get("/api/v1/monitoring/export/projects.xlsx", headers=auth("token-b"))
        with zipfile.ZipFile(io.BytesIO(response_b.content)) as workbook:
            sheet_b = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
            self.assertNotIn("DEMO-RIZ-001", sheet_b)

    def test_unknown_export_kind_is_404(self):
        response = self.client.get("/api/v1/monitoring/export/nope.csv", headers=auth("token-a"))
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
