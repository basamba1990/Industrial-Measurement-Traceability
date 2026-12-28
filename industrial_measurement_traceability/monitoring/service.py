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
import math
import zipfile
from xml.sax.saxutils import escape
from datetime import date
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


def _xlsx_bytes(rows: list[dict[str, Any]], columns: list[str]) -> bytes:
    """Build a dependency-free, single-sheet XLSX using inline string cells."""
    def cell(value: Any, ref: str) -> str:
        text = "" if value is None else str(value)
        return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(text)}</t></is></c>'

    def column_name(index: int) -> str:
        result = ""
        while index:
            index, remainder = divmod(index - 1, 26)
            result = chr(65 + remainder) + result
        return result

    sheet_rows = []
    for row_number, values in enumerate([columns, *[[r.get(c, "") for c in columns] for r in rows]], 1):
        cells = "".join(cell(value, f"{column_name(i)}{row_number}") for i, value in enumerate(values, 1))
        sheet_rows.append(f'<row r="{row_number}">{cells}</row>')
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             '<sheetData>' + "".join(sheet_rows) + '</sheetData></worksheet>')
    files = {
        "[Content_Types].xml": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '</Types>'),
        "_rels/.rels": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>'),
        "xl/workbook.xml": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="IMT" sheetId="1" r:id="rId1"/></sheets></workbook>'),
        "xl/_rels/workbook.xml.rels": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '</Relationships>'),
        "xl/worksheets/sheet1.xml": sheet,
    }
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return output.getvalue()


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
        status = str(payload.get("status") or "planned")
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
        row["manager"] = payload.get("manager")
        for field in ("start_date", "end_date"):
            if row[field] is not None:
                try:
                    row[field] = date.fromisoformat(str(row[field])).isoformat()
                except ValueError as exc:
                    raise ValueError("invalid project date") from exc
        if row["start_date"] and row["end_date"] and row["end_date"] < row["start_date"]:
            raise ValueError("end_date precedes start_date")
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
            "category": payload.get("category"),
            "periodicity": payload.get("periodicity"),
            "method": payload.get("method"),
            "direction": payload.get("direction", "higher"),
            "is_demo": False,
        }
        if not row["name"]:
            raise ValueError("indicator name is required")
        source_id = row["data_source_id"]
        if source_id is not None and self._owned(organization_id, "data_sources", str(source_id)) is None:
            raise KeyError("data source not found in organization")
        if row["direction"] == "higher_is_better":
            row["direction"] = "higher"
        if row["direction"] not in ("higher", "lower_is_better"):
            raise ValueError("invalid indicator direction")
        for field in ("target_value", "actual_value"):
            if row[field] is not None:
                try:
                    row[field] = float(row[field])
                    if not math.isfinite(row[field]):
                        raise ValueError("invalid indicator value")
                except (TypeError, ValueError, OverflowError) as exc:
                    raise ValueError("invalid indicator value") from exc
        return self.repository.add_monitoring_rows(organization_id, "indicators", [row])[0]

    def indicator_summaries(self, organization_id: str, period: str | None = None) -> list[dict[str, Any]]:
        data = self._dataset(organization_id)
        summaries = []
        for indicator in data["indicators"]:
            own_observations = [o for o in data["observations"] if o.get("indicator_id") == indicator.get("id")]
            if period:
                observations_in_period = [o for o in own_observations if o.get("period") == period]
                if not observations_in_period and indicator.get("period") != period:
                    continue
                if observations_in_period:
                    own_observations = observations_in_period
            summaries.append(summarize_indicator(indicator, own_observations))
        return summaries

    # -- observations / sources ---------------------------------------------
    def list_observations(
        self, organization_id: str, indicator_id: str | None = None,
        period: str | None = None, region: str | None = None,
    ) -> list[dict[str, Any]]:
        rows = self._list(organization_id, "observations")
        if indicator_id:
            rows = [row for row in rows if row.get("indicator_id") == indicator_id]
        if period:
            rows = [row for row in rows if row.get("period") == period]
        if region:
            rows = [row for row in rows if row.get("region") == region]
        return rows

    def list_data_sources(self, organization_id: str) -> list[dict[str, Any]]:
        return self._list(organization_id, "data_sources")

    def create_data_source(self, organization_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise ValueError("source name required")
        row = {"id": str(uuid.uuid4()), "name": name, "method": payload.get("method"),
               "description": payload.get("description"), "is_demo": False}
        return self.repository.add_monitoring_rows(organization_id, "data_sources", [row])[0]

    def create_observation(self, organization_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        indicator_id = str(payload.get("indicator_id") or "")
        if not indicator_id or self._owned(organization_id, "indicators", indicator_id) is None:
            raise KeyError("indicator not found")
        value = payload.get("value")
        if value is not None:
            try:
                value = float(value)
                if not math.isfinite(value):
                    raise ValueError("observation value must be finite")
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("invalid observation value") from exc
        source_id = payload.get("source_id")
        if source_id is not None and self._owned(organization_id, "data_sources", str(source_id)) is None:
            raise KeyError("data source not found in organization")
        period = payload.get("period")
        if period is not None and (not isinstance(period, str) or not period.strip()):
            raise ValueError("invalid period")
        row = {"id": str(uuid.uuid4()), "indicator_id": indicator_id, "period": period,
               "region": payload.get("region"), "value": value, "source_id": payload.get("source_id"),
               "notes": payload.get("notes"), "is_demo": False}
        return self.repository.add_monitoring_rows(organization_id, "observations", [row])[0]

    # -- analysis -------------------------------------------------------------
    def overview(self, organization_id: str, project_id: str | None = None, region: str | None = None, period: str | None = None) -> dict[str, Any]:
        data = self._dataset(organization_id)
        if project_id:
            data["projects"] = [p for p in data["projects"] if p.get("id") == project_id]
        if region:
            data["projects"] = [p for p in data["projects"] if p.get("region") == region]
        project_ids = {p.get("id") for p in data["projects"]}
        observation_indicator_ids = {
            o.get("indicator_id") for o in data["observations"]
            if not period or o.get("period") == period
        }
        data["indicators"] = [
            i for i in data["indicators"]
            if i.get("project_id") in project_ids
            and (not period or i.get("period") == period or i.get("id") in observation_indicator_ids)
        ]
        indicator_ids = {i.get("id") for i in data["indicators"]}
        data["observations"] = [o for o in data["observations"] if o.get("indicator_id") in indicator_ids and (not period or o.get("period") == period)]
        source_ids = {
            source_id for item in data["indicators"] for source_id in (item.get("data_source_id"),)
            if source_id
        }
        source_ids.update(o.get("source_id") for o in data["observations"] if o.get("source_id"))
        data["data_sources"] = [source for source in data["data_sources"] if source.get("id") in source_ids]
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

    def quality_report(self, organization_id: str, project_id: str | None = None, region: str | None = None, period: str | None = None) -> dict[str, Any]:
        data = self._dataset(organization_id)
        if project_id or region:
            projects = [p for p in data["projects"] if (not project_id or p.get("id") == project_id) and (not region or p.get("region") == region)]
            ids = {p.get("id") for p in projects}
            data["indicators"] = [i for i in data["indicators"] if i.get("project_id") in ids]
        if period:
            observed_ids = {o.get("indicator_id") for o in data["observations"] if o.get("period") == period}
            data["indicators"] = [
                i for i in data["indicators"]
                if i.get("period") == period or i.get("id") in observed_ids
            ]
            ids = {i.get("id") for i in data["indicators"]}
            data["observations"] = [o for o in data["observations"] if o.get("indicator_id") in ids and o.get("period") == period]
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
        # IDs in the template are valid UUIDs; namespace them by organization so
        # seeding the same fixture in two organizations cannot collide globally.
        namespace = uuid.UUID(str(organization_id))
        id_map = {
            row["id"]: str(uuid.uuid5(namespace, row["id"]))
            for kind in ("projects", "data_sources", "indicators", "observations")
            for row in dataset[kind]
        }
        references = {
            "indicators": ("project_id", "data_source_id"),
            "observations": ("indicator_id", "source_id"),
        }
        for kind, rows in dataset.items():
            for row in rows:
                if row.get("id") in id_map:
                    row["id"] = id_map[row["id"]]
                for field in references.get(kind, ()):
                    if row.get(field) in id_map:
                        row[field] = id_map[row[field]]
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
            columns = ["id", "code", "entity_type", "entity_id", "detail", "severity", "status",
                       "project_id", "indicator_id", "period", "region", "observation_ids", "is_demo"]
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

    def export_xlsx(self, organization_id: str, kind: str) -> tuple[str, bytes]:
        filename, csv_content = self.export_csv(organization_id, kind)
        # Export the same scoped, enriched rows as CSV, preserving one source of truth.
        rows = self._list(organization_id, kind)
        columns = next(csv.reader(io.StringIO(csv_content.decode("utf-8"))), [])
        if kind == "indicators":
            summaries = {s["indicator_id"]: s for s in self.indicator_summaries(organization_id)}
            rows = [{**row, "achievement_rate": summaries.get(row.get("id"), {}).get("achievement_rate"),
                     "gap": summaries.get(row.get("id"), {}).get("gap")} for row in rows]
        return filename[:-4] + ".xlsx", _xlsx_bytes(rows, columns)
