"""Monitoring & Evaluation service layer (organization-scoped).

The service receives an already server-resolved ``organization_id`` (the
FastAPI layer resolves it from ``imt.profiles`` exactly like the imports
surface) and never trusts an organization identifier coming from the
client. Demo data is seeded per organization with ``is_demo`` markers so
synthetic rows can never be confused with real project data.
"""
from __future__ import annotations

import csv
import io
import uuid
from typing import Any

from ..monitoring.core import (
    PROJECT_STATUSES,
    detect_quality_issues,
    project_overview,
    regional_comparison,
    summarize_indicator,
)
from ..monitoring.demo_data import build_demo_dataset

_COLLECTIONS = ("projects", "indicators", "observations", "data_sources", "quality_issues")


def _csv_bytes(rows: list[dict[str, Any]], columns: list[str]) -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({col: row.get(col, "") for col in columns})
    return buffer.getvalue().encode("utf-8")


class MonitoringService:
    """Business operations for research-project monitoring & evaluation."""

    def __init__(self, repository: Any) -> None:
        self.repository = repository

    # -- internal helpers ---------------------------------------------------
    def _list(self, organization_id: str, kind: str) -> list[dict[str, Any]]:
        return self.repository.list_monitoring_rows(organization_id, kind)

    def _owned(self, organization_id: str, kind: str, row_id: str) -> dict[str, Any] | None:
        return self.repository.get_monitoring_row(organization_id, kind, row_id)

    def _dataset(self, organization_id: str) -> dict[str, list[dict[str, Any]]]:
        return {kind: self._list(organization_id, kind) for kind in _COLLECTIONS}

    # -- projects ------------------------------------------------------------
    def list_projects(self, organization_id: str) -> list[dict[str, Any]]:
        return self._list(organization_id, "projects")

    def get_project(self, organization_id: str, project_id: str) -> dict[str, Any] | None:
        return self._owned(organization_id, "projects", project_id)

    def create_project(self, organization_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        status = str(payload.get("status") or "draft")
        if status not in PROJECT_STATUSES:
            raise ValueError(f"invalid project status: {status}")
        row = {
            "id": str(uuid.uuid4()),
            "code": str(payload.get("code") or "").strip() or None,
            "name": str(payload.get("name") or "").strip(),
            "description": payload.get("description"),
            "region": payload.get("region"),
            "start_date": payload.get("start_date"),
            "end_date": payload.get("end_date"),
            "status": status,
            "is_demo": False,
        }
        if not row["name"]:
            raise ValueError("project name is required")
        return self.repository.add_monitoring_rows(organization_id, "projects", [row])[0]

    # -- indicators ----------------------------------------------------------
    def list_indicators(self, organization_id: str) -> list[dict[str, Any]]:
        return self._list(organization_id, "indicators")

    def create_indicator(self, organization_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        project_id = payload.get("project_id")
        if project_id is not None and self._owned(organization_id, "projects", str(project_id)) is None:
            raise KeyError("project not found in organization")
        row = {
            "id": str(uuid.uuid4()),
            "project_id": str(project_id) if project_id else None,
            "name": str(payload.get("name") or "").strip(),
            "description": payload.get("description"),
            "unit": payload.get("unit"),
            "target_value": payload.get("target_value"),
            "actual_value": payload.get("actual_value"),
            "period": payload.get("period"),
            "data_source_id": payload.get("data_source_id"),
            "is_demo": False,
        }
        if not row["name"]:
            raise ValueError("indicator name is required")
        return self.repository.add_monitoring_rows(organization_id, "indicators", [row])[0]

    def indicator_summaries(self, organization_id: str) -> list[dict[str, Any]]:
        data = self._dataset(organization_id)
        return [
            summarize_indicator(
                indicator,
                [o for o in data["observations"] if o.get("indicator_id") == indicator.get("id")],
            )
            for indicator in data["indicators"]
        ]

    # -- observations / sources ---------------------------------------------
    def list_observations(self, organization_id: str) -> list[dict[str, Any]]:
        return self._list(organization_id, "observations")

    def list_data_sources(self, organization_id: str) -> list[dict[str, Any]]:
        return self._list(organization_id, "data_sources")

    # -- analysis -------------------------------------------------------------
    def overview(self, organization_id: str) -> dict[str, Any]:
        data = self._dataset(organization_id)
        projects = [
            project_overview(p, data["indicators"], data["observations"])
            for p in data["projects"]
        ]
        rates = [
            s["achievement_rate"]
            for p in projects
            for s in p["summaries"]
            if s["achievement_rate"] is not None
        ]
        return {
            "organization_id": organization_id,
            "project_count": len(data["projects"]),
            "indicator_count": len(data["indicators"]),
            "observation_count": len(data["observations"]),
            "data_source_count": len(data["data_sources"]),
            "mean_achievement_rate": round(sum(rates) / len(rates), 2) if rates else None,
            "projects": projects,
            "regional_comparison": regional_comparison(
                data["projects"], data["indicators"], data["observations"]
            ),
        }

    def quality_report(self, organization_id: str) -> dict[str, Any]:
        data = self._dataset(organization_id)
        detected = detect_quality_issues(
            data["indicators"], data["observations"], data["data_sources"]
        )
        return {
            "organization_id": organization_id,
            "issue_count": len(detected),
            "issues": detected,
            "stored_issue_count": len(data["quality_issues"]),
        }

    # -- demo -----------------------------------------------------------------
    def seed_demo(self, organization_id: str) -> dict[str, Any]:
        """Seed synthetic demo rows for this organization (idempotent)."""
        existing = self._list(organization_id, "projects")
        if any(p.get("is_demo") for p in existing):
            return {"organization_id": organization_id, "seeded": False, "reason": "demo_already_seeded"}
        dataset = build_demo_dataset()
        counts: dict[str, int] = {}
        for kind in ("projects", "data_sources", "indicators", "observations"):
            rows = []
            for row in dataset[kind]:
                scoped = dict(row)
                scoped["is_demo"] = True
                rows.append(scoped)
            stored = self.repository.add_monitoring_rows(organization_id, kind, rows)
            counts[kind] = len(stored)
        issues = detect_quality_issues(dataset["indicators"], dataset["observations"], dataset["data_sources"])
        issue_rows = []
        for issue in issues:
            scoped = dict(issue)
            scoped["id"] = str(uuid.uuid4())
            scoped["is_demo"] = True
            issue_rows.append(scoped)
        if issue_rows:
            self.repository.add_monitoring_rows(organization_id, "quality_issues", issue_rows)
        counts["quality_issues"] = len(issue_rows)
        return {"organization_id": organization_id, "seeded": True, "counts": counts}

    # -- exports ----------------------------------------------------------------
    def export_csv(self, organization_id: str, kind: str) -> tuple[str, bytes]:
        if kind == "projects":
            columns = ["id", "code", "name", "description", "region", "start_date", "end_date", "status", "is_demo"]
        elif kind == "indicators":
            columns = ["id", "project_id", "name", "description", "unit", "target_value", "actual_value", "period", "data_source_id", "is_demo"]
        elif kind == "observations":
            columns = ["id", "indicator_id", "period", "region", "value", "source_id", "notes", "is_demo"]
        elif kind == "data_sources":
            columns = ["id", "name", "method", "description", "is_demo"]
        elif kind == "quality_issues":
            columns = ["id", "code", "entity_type", "entity_id", "detail", "severity", "status", "is_demo"]
        else:
            raise KeyError(f"unknown monitoring collection: {kind}")
        rows = self._list(organization_id, kind)
        if kind == "indicators":
            summaries = {s["indicator_id"]: s for s in self.indicator_summaries(organization_id)}
            enriched = []
            for row in rows:
                merged = dict(row)
                summary = summaries.get(row.get("id"), {})
                merged["achievement_rate"] = summary.get("achievement_rate")
                merged["gap"] = summary.get("gap")
                enriched.append(merged)
            columns = columns + ["achievement_rate", "gap"]
            rows = enriched
        return f"monitoring_{kind}.csv", _csv_bytes(rows, columns)
