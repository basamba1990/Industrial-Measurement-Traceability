"""Amorçage (seed) du démonstrateur mil pour un environnement de test explicite.

Utilise uniquement les services/repositories existants (projet monitoring,
protocole immuable, schéma scientifique, expérimentation). Aucun
contournement d'onboarding ni de membership réel : l'appelant fournit une
organisation de test déjà autorisée (par exemple le repository mémoire des
tests ou une organisation de démonstration explicitement créée pour un
environnement local). La fonction est idempotente : les doublons de version
sont détectés et les lignes existantes réutilisées.
"""
from __future__ import annotations

import copy
from typing import Any

from .definitions import (
    EXPERIMENT_CODE, EXPERIMENT_TITLE, PROJECT_CODE, PROJECT_DESCRIPTION,
    PROJECT_END_DATE, PROJECT_RESPONSIBLE, PROJECT_SITE, PROJECT_START_DATE,
    PROJECT_TITLE, PROTOCOL_CODE, PROTOCOL_JSON, PROTOCOL_TITLE,
    PROTOCOL_VERSION, SCHEMA_ID, SCHEMA_VERSION, SCIENTIFIC_SCHEMA_PAYLOAD,
    SYNTHETIC_NOTICE,
)


def _find_by_code(rows: list[dict[str, Any]], code: str) -> dict[str, Any] | None:
    for row in rows:
        if row.get("code") == code:
            return row
    return None


def seed_millet_demo(service: Any, *, user_id: str, organization_id: str) -> dict[str, Any]:
    """Crée (ou réutilise) projet + protocole + schéma + expérimentation démo."""
    repo = service.repository

    # 1. Projet monitoring (réutilisé si le code existe déjà dans l'organisation).
    projects = repo.list_monitoring_rows(organization_id, "projects") if hasattr(repo, "list_monitoring_rows") else []
    project_row = _find_by_code(list(projects), PROJECT_CODE)
    if project_row is None:
        from ..monitoring.service import MonitoringService

        monitoring = getattr(service, "monitoring_service", None) or MonitoringService(repo)
        project_row = monitoring.create_project(organization_id, {
            "code": PROJECT_CODE,
            "name": PROJECT_TITLE,
            "description": f"{PROJECT_DESCRIPTION} {PROJECT_SITE}. Responsable fictif : {PROJECT_RESPONSIBLE}. {SYNTHETIC_NOTICE}",
            "region": PROJECT_SITE,
            "start_date": PROJECT_START_DATE,
            "end_date": PROJECT_END_DATE,
            "status": "planned",
            "manager": PROJECT_RESPONSIBLE,
            "is_demo": True,
        })
        # MonitoringService.create_project force is_demo=False historiquement :
        # on bascule le flag démo de façon explicite et tracée si le repo le permet.
        try:
            repo.update_monitoring_row(organization_id, "projects", str(project_row["id"]), {"is_demo": True})
            project_row = repo.get_monitoring_row(organization_id, "projects", str(project_row["id"])) or project_row
        except Exception:
            project_row = {**project_row, "is_demo": True, "is_demo_note": "flag démo non persisté par ce repository"}
    project_id = str(project_row["id"])

    # 2. Protocole immuable v1.0.0 (409 si doublon → réutilisation).
    protocol = None
    for existing in repo.list_protocols(organization_id, project_id):
        if existing.get("code") == PROTOCOL_CODE and str(existing.get("version")) == PROTOCOL_VERSION:
            protocol = existing
            break
    if protocol is None:
        protocol = service.create_protocol(
            user_id=user_id, organization_id=organization_id, project_id=project_id,
            payload={
                "code": PROTOCOL_CODE,
                "version": PROTOCOL_VERSION,
                "title": PROTOCOL_TITLE,
                "description": f"Protocole pédagogique fictif. {SYNTHETIC_NOTICE}",
                "protocol": copy.deepcopy(PROTOCOL_JSON),
                "contract_version": "imt-protocol.v1",
                "status": "active",
            },
        )
    protocol_id = str(protocol.get("protocol_id") or protocol.get("id"))

    # 3. Schéma scientifique mil.fertilization-2026 v1.0.0.
    schema = None
    for existing in repo.list_scientific_schemas(organization_id, project_id):
        if existing.get("schema_id") == SCHEMA_ID and str(existing.get("version")) == SCHEMA_VERSION:
            schema = existing
            break
    if schema is None:
        schema = service.create_scientific_schema(
            user_id=user_id, organization_id=organization_id, project_id=project_id,
            payload=copy.deepcopy(SCIENTIFIC_SCHEMA_PAYLOAD),
        )
    schema_row_id = str(schema.get("scientific_schema_id") or schema.get("id"))

    # 4. Expérimentation EXP-MIL-001 liée protocole + schéma.
    experiment = None
    for existing in repo.list_experiments(organization_id, project_id):
        if existing.get("code") == EXPERIMENT_CODE:
            experiment = existing
            break
    if experiment is None:
        experiment = service.create_experiment(
            user_id=user_id, organization_id=organization_id,
            payload={
                "project_id": project_id,
                "protocol_id": protocol_id,
                "code": EXPERIMENT_CODE,
                "title": EXPERIMENT_TITLE,
                "status": "planned",
                "started_on": PROJECT_START_DATE,
                "ended_on": PROJECT_END_DATE,
                "scientific_schema_id": schema_row_id,
            },
        )
    experiment_id = str(experiment.get("experiment_id") or experiment.get("id"))

    return {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "classification": "SYNTHETIC_DEMO_ONLY",
        "organization_id": organization_id,
        "project_id": project_id,
        "project_code": PROJECT_CODE,
        "protocol_id": protocol_id,
        "protocol_code": PROTOCOL_CODE,
        "protocol_display_code": "PROT-MIL-FERT-001",
        "protocol_version": PROTOCOL_VERSION,
        "scientific_schema_id": schema_row_id,
        "schema_id": SCHEMA_ID,
        "schema_version": SCHEMA_VERSION,
        "experiment_id": experiment_id,
        "experiment_code": EXPERIMENT_CODE,
        "note": "Seed de démonstration pour environnement de test explicite ; aucune donnée réelle.",
    }
