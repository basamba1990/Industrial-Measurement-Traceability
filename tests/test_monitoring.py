"""Tests for the Monitoring & Evaluation module.

Covers pure calculations, quality detection, API authorization and
organization isolation, using the same in-memory repository pattern as
``test_supabase_p1.py``. No production data is touched.
"""
from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from industrial_measurement_traceability.monitoring.core import (
    achievement_band,
    achievement_rate,
    descriptive_stats,
    detect_quality_issues,
    gap,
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

        overview = self.client.get("/api/v1/monitoring/overview", headers=auth("token-a"))
        self.assertEqual(overview.status_code, 200, overview.text)
        body = overview.json()
        self.assertEqual(body["project_count"], 3)
        self.assertEqual(body["indicator_count"], 6)
        self.assertIsNotNone(body["mean_achievement_rate"])
        self.assertEqual(len(body["regional_comparison"]), 3)

        again = self.client.post("/api/v1/monitoring/demo/seed", headers=auth("token-a"))
        self.assertFalse(again.json()["seeded"])

    def test_isolation_between_organizations(self):
        self.client.post("/api/v1/monitoring/demo/seed", headers=auth("token-a"))
        projects_b = self.client.get("/api/v1/monitoring/projects", headers=auth("token-b"))
        self.assertEqual(projects_b.status_code, 200)
        self.assertEqual(projects_b.json()["count"], 0)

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
        self.assertIn("DEMO-AGRO-01", projects_export.text)

    def test_unknown_export_kind_is_404(self):
        response = self.client.get("/api/v1/monitoring/export/nope.csv", headers=auth("token-a"))
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
