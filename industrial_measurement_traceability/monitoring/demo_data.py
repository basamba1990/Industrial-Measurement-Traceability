"""Jeu synthétique de démonstration du module Monitoring & Evaluation.

Tous les enregistrements sont fictifs, préfixés par DEMO et décrits comme
synthétiques. Le jeu unique DEMO-RIZ-001 comprend des exemples délibérés de
valeur manquante, doublon, valeur négative, source absente et dépassement
supérieur à 100 %, pour vérifier les alertes sans modifier les observations.
"""
from __future__ import annotations

from typing import Any


def build_demo_dataset() -> dict[str, list[dict[str, Any]]]:
    """Retourner une copie fraîche du jeu de démo rizicole, non encore scoped."""
    project_id = "a1100000-0000-4000-8000-000000000001"
    source_register = "a1200000-0000-4000-8000-000000000001"
    source_survey = "a1200000-0000-4000-8000-000000000002"
    indicator_producers = "a1300000-0000-4000-8000-000000000001"
    indicator_plots = "a1300000-0000-4000-8000-000000000002"
    indicator_yield = "a1300000-0000-4000-8000-000000000003"
    indicator_sessions = "a1300000-0000-4000-8000-000000000004"

    projects = [{
        "id": project_id,
        "code": "DEMO-RIZ-001",
        "name": "Projet fictif d’amélioration de la riziculture à Saint-Louis",
        "description": "Jeu synthétique de démonstration; aucune donnée réelle de bénéficiaire ou de production.",
        "region": "Saint-Louis (fictif)",
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
        "manager": "Équipe de démonstration (fictive)",
        "status": "active",
    }]
    data_sources = [
        {"id": source_register, "name": "Registre de formation fictif 2026", "method": "Registre synthétique des sessions fictives, consolidé semestriellement.", "description": "Source inventée exclusivement pour la démonstration."},
        {"id": source_survey, "name": "Enquête terrain fictive — campagne 2026", "method": "Questionnaire synthétique administré auprès d’un échantillon fictif.", "description": "Source inventée exclusivement pour la démonstration."},
    ]
    indicators = [
        {"id": indicator_producers, "project_id": project_id, "name": "Producteurs formés", "description": "Producteurs fictifs ayant terminé une formation.", "category": "Formation", "unit": "personnes", "target_value": 200, "actual_value": 214, "period": "2026-S2", "periodicity": "Semestrielle", "method": "Registre de formation fictif", "direction": "higher", "data_source_id": source_register},
        {"id": indicator_plots, "project_id": project_id, "name": "Parcelles aménagées", "description": "Superficie fictive aménagée et fonctionnelle.", "category": "Infrastructures", "unit": "hectares", "target_value": 100, "actual_value": 82, "period": "2026-S2", "periodicity": "Semestrielle", "method": "Enquête fictive", "direction": "higher", "data_source_id": source_survey},
        {"id": indicator_yield, "project_id": project_id, "name": "Rendement moyen", "description": "Rendement synthétique des parcelles fictives.", "category": "Production", "unit": "tonnes/ha", "target_value": 5, "actual_value": 4.2, "period": "2026-S2", "periodicity": "Semestrielle", "method": "Enquête fictive", "direction": "higher", "data_source_id": source_survey},
        {"id": indicator_sessions, "project_id": project_id, "name": "Sessions de formation", "description": "Nombre de sessions fictives organisées.", "category": "Formation", "unit": "sessions", "target_value": 20, "actual_value": None, "period": "2026-S2", "periodicity": "Semestrielle", "method": "Registre de formation fictif", "direction": "higher", "data_source_id": source_register},
    ]
    observations = [
        {"id": "a1400000-0000-4000-8000-000000000001", "indicator_id": indicator_producers, "period": "2026-S1", "region": "Saint-Louis (fictif)", "value": 96, "source_id": source_register, "notes": "Donnée fictive."},
        {"id": "a1400000-0000-4000-8000-000000000002", "indicator_id": indicator_producers, "period": "2026-S2", "region": "Saint-Louis (fictif)", "value": 214, "source_id": source_register, "notes": "Dépassement d’objectif synthétique volontaire (214 > 200)."},
        {"id": "a1400000-0000-4000-8000-000000000003", "indicator_id": indicator_plots, "period": "2026-S1", "region": "Saint-Louis (fictif)", "value": 45, "source_id": source_survey, "notes": "Donnée fictive."},
        {"id": "a1400000-0000-4000-8000-000000000004", "indicator_id": indicator_plots, "period": "2026-S1", "region": "Saint-Louis (fictif)", "value": 45, "source_id": source_survey, "notes": "Doublon synthétique volontaire."},
        {"id": "a1400000-0000-4000-8000-000000000005", "indicator_id": indicator_plots, "period": "2026-S2", "region": "Saint-Louis (fictif)", "value": 82, "source_id": source_survey, "notes": "Donnée fictive."},
        {"id": "a1400000-0000-4000-8000-000000000006", "indicator_id": indicator_yield, "period": "2026-S1", "region": "Saint-Louis (fictif)", "value": 3.8, "source_id": source_survey, "notes": "Donnée fictive."},
        {"id": "a1400000-0000-4000-8000-000000000007", "indicator_id": indicator_yield, "period": "2026-S2", "region": "Saint-Louis (fictif)", "value": 4.2, "source_id": source_survey, "notes": "Donnée fictive."},
        {"id": "a1400000-0000-4000-8000-000000000008", "indicator_id": indicator_sessions, "period": "2026-S1", "region": "Saint-Louis (fictif)", "value": -3, "source_id": source_register, "notes": "Valeur négative synthétique volontaire (erreur de saisie simulée)."},
        {"id": "a1400000-0000-4000-8000-000000000009", "indicator_id": indicator_sessions, "period": "2026-S1", "region": "Saint-Louis (fictif)", "value": 9, "source_id": source_register, "notes": "Donnée fictive."},
        {"id": "a1400000-0000-4000-8000-000000000010", "indicator_id": indicator_sessions, "period": "2026-S2", "region": "Saint-Louis (fictif)", "value": None, "source_id": None, "notes": "Valeur fictive absente volontairement; source non documentée."},
    ]
    return {"projects": projects, "indicators": indicators, "observations": observations, "data_sources": data_sources}
