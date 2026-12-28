"""FastAPI routes for the Monitoring & Evaluation module.

Authorization mirrors the imports surface exactly: the bearer token is
verified, the organization is resolved server-side from ``imt.profiles``
and every repository call is scoped by that organization. Rows belonging
to another organization are indistinguishable from missing rows (404).
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from .service import MonitoringService


def build_monitoring_router(service: MonitoringService, auth_context, require_write=None) -> APIRouter:
    """Build the router; auth_context returns (user_id, organization_id)."""
    router = APIRouter(prefix="/api/v1/monitoring", tags=["monitoring"])

    def _ctx(authorization: str | None, requested_org: str | None, *, write: bool = False) -> str:
        user_id, organization_id = auth_context(authorization, requested_org)
        if write and require_write is not None:
            require_write(user_id, organization_id)
        return organization_id

    @router.get("/overview")
    async def overview(
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
        project_id: str | None = None, region: str | None = None, period: str | None = None,
    ) -> dict[str, Any]:
        return service.overview(_ctx(authorization, x_organization_id), project_id, region, period)

    @router.get("/projects")
    async def list_projects(
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        organization_id = _ctx(authorization, x_organization_id)
        items = service.list_projects(organization_id)
        return {"organization_id": organization_id, "projects": items, "count": len(items)}

    @router.post("/projects", status_code=201)
    async def create_project(
        request: Request,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        organization_id = _ctx(authorization, x_organization_id, write=True)
        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail={"error": "invalid_project"})
        try:
            return service.create_project(organization_id, payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail={"error": "invalid_project"}) from exc

    @router.get("/projects/{project_id}")
    async def get_project(
        project_id: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        organization_id = _ctx(authorization, x_organization_id)
        project = service.get_project(organization_id, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail={"error": "monitoring_project_not_found"})
        return project

    @router.get("/indicators")
    async def list_indicators(
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
        project_id: str | None = None, region: str | None = None, period: str | None = None,
    ) -> dict[str, Any]:
        organization_id = _ctx(authorization, x_organization_id)
        summaries = service.indicator_summaries(organization_id, period)
        if project_id: summaries = [i for i in summaries if i.get("project_id") == project_id]
        if period: summaries = [i for i in summaries if i.get("period") == period]
        if region:
            projects = {p["id"] for p in service.list_projects(organization_id) if p.get("region") == region}
            summaries = [i for i in summaries if i.get("project_id") in projects]
        return {
            "organization_id": organization_id,
            "indicators": summaries,
            "count": len(summaries),
        }

    @router.post("/indicators", status_code=201)
    async def create_indicator(
        request: Request,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        organization_id = _ctx(authorization, x_organization_id, write=True)
        payload = await request.json()
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail={"error": "invalid_indicator"})
        try:
            return service.create_indicator(organization_id, payload)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail={"error": "monitoring_project_not_found"}) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail={"error": "invalid_indicator"}) from exc

    @router.get("/observations")
    async def list_observations(
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
        indicator_id: str | None = None, period: str | None = None, region: str | None = None,
    ) -> dict[str, Any]:
        organization_id = _ctx(authorization, x_organization_id)
        items = service.list_observations(organization_id, indicator_id, period, region)
        return {"organization_id": organization_id, "observations": items, "count": len(items)}

    @router.post("/observations", status_code=201)
    async def create_observation(request: Request, authorization: str | None = Header(default=None), x_organization_id: str | None = Header(default=None, alias="X-Organization-Id")) -> dict[str, Any]:
        payload = await request.json()
        try: return service.create_observation(_ctx(authorization, x_organization_id, write=True), payload)
        except KeyError as exc: raise HTTPException(status_code=404, detail={"error": "monitoring_indicator_not_found"}) from exc
        except ValueError as exc: raise HTTPException(status_code=422, detail={"error": "invalid_observation"}) from exc

    @router.get("/data-sources")
    async def list_data_sources(
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        organization_id = _ctx(authorization, x_organization_id)
        items = service.list_data_sources(organization_id)
        return {"organization_id": organization_id, "data_sources": items, "count": len(items)}

    @router.post("/data-sources", status_code=201)
    async def create_data_source(request: Request, authorization: str | None = Header(default=None), x_organization_id: str | None = Header(default=None, alias="X-Organization-Id")) -> dict[str, Any]:
        try: return service.create_data_source(_ctx(authorization, x_organization_id, write=True), await request.json())
        except ValueError as exc: raise HTTPException(status_code=422, detail={"error": "invalid_data_source"}) from exc

    @router.get("/quality")
    async def quality(
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
        project_id: str | None = None, region: str | None = None, period: str | None = None,
    ) -> dict[str, Any]:
        return service.quality_report(_ctx(authorization, x_organization_id), project_id, region, period)

    @router.post("/demo/seed")
    async def seed_demo(
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> dict[str, Any]:
        return service.seed_demo(_ctx(authorization, x_organization_id, write=True))

    @router.get("/export/{kind}.csv")
    async def export_csv(
        kind: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> Response:
        organization_id = _ctx(authorization, x_organization_id)
        try:
            filename, content = service.export_csv(organization_id, kind)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail={"error": "monitoring_export_not_found"}) from exc
        return Response(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @router.get("/export/{kind}.xlsx")
    async def export_xlsx(
        kind: str,
        authorization: str | None = Header(default=None),
        x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    ) -> Response:
        organization_id = _ctx(authorization, x_organization_id)
        try:
            filename, content = service.export_xlsx(organization_id, kind)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail={"error": "monitoring_export_not_found"}) from exc
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return router


__all__ = ["build_monitoring_router", "JSONResponse"]
