"""Synthetic demonstration dataset for the Monitoring & Evaluation module.

Every record here is fictitious: project codes start with ``DEMO-`` and
names state that they are demonstration data. The dataset is never
attributed to any real organisation. It intentionally contains a few
data-quality anomalies (a missing actual value, an achievement rate above
100 % and a duplicated observation) so the quality page can demonstrate
detection on realistic shapes.
"""
from __future__ import annotations

from typing import Any


def build_demo_dataset() -> dict[str, list[dict[str, Any]]]:
    """Return a fresh copy of the synthetic demo dataset (unscoped rows)."""
    projects = [
        {
            "id": "demo-project-1",
            "code": "DEMO-AGRO-01",
            "name": "Projet de démonstration — résilience agricole (données fictives)",
            "description": "Jeu synthétique de découverte du module Monitoring & Evaluation.",
            "region": "Région fictive A",
            "start_date": "2025-01-01",
            "end_date": "2027-12-31",
            "status": "active",
        },
        {
            "id": "demo-project-2",
            "code": "DEMO-SANTE-02",
            "name": "Projet de démonstration — santé communautaire (données fictives)",
            "description": "Jeu synthétique de découverte du module Monitoring & Evaluation.",
            "region": "Région fictive B",
            "start_date": "2025-06-01",
            "end_date": "2028-05-31",
            "status": "active",
        },
        {
            "id": "demo-project-3",
            "code": "DEMO-EDU-03",
            "name": "Projet de démonstration — éducation numérique (données fictives)",
            "description": "Jeu synthétique de découverte du module Monitoring & Evaluation.",
            "region": "Région fictive C",
            "start_date": "2024-01-01",
            "end_date": "2025-12-31",
            "status": "completed",
        },
    ]

    data_sources = [
        {
            "id": "demo-source-1",
            "name": "Enquête terrain fictive 2026",
            "method": "Questionnaire administré auprès d'un échantillon fictif de ménages.",
            "description": "Source synthétique créée pour la démonstration.",
        },
        {
            "id": "demo-source-2",
            "name": "Registre administratif fictif",
            "method": "Extraction mensuelle d'un registre administratif fictif.",
            "description": "Source synthétique créée pour la démonstration.",
        },
    ]

    indicators = [
        {
            "id": "demo-ind-1",
            "project_id": "demo-project-1",
            "name": "Rendement moyen des cultures ciblées",
            "description": "Production moyenne par hectare sur les parcelles du projet fictif.",
            "unit": "t/ha",
            "target_value": 3.5,
            "actual_value": 3.1,
            "period": "2026-S1",
            "data_source_id": "demo-source-1",
        },
        {
            "id": "demo-ind-2",
            "project_id": "demo-project-1",
            "name": "Ménages bénéficiaires",
            "description": "Nombre de ménages fictifs ayant reçu un appui du projet.",
            "unit": "ménages",
            "target_value": 1200,
            "actual_value": 1260,
            "period": "2026-S1",
            "data_source_id": "demo-source-2",
        },
        {
            "id": "demo-ind-3",
            "project_id": "demo-project-2",
            "name": "Couverture vaccinale des enfants",
            "description": "Part des enfants fictifs à jour de vaccination.",
            "unit": "%",
            "target_value": 80,
            "actual_value": 64,
            "period": "2026-S1",
            "data_source_id": "demo-source-1",
        },
        {
            "id": "demo-ind-4",
            "project_id": "demo-project-2",
            "name": "Centres de santé équipés",
            "description": "Valeur réelle volontairement absente dans le jeu de démonstration.",
            "unit": "centres",
            "target_value": 25,
            "actual_value": None,
            "period": "2026-S1",
            "data_source_id": "demo-source-2",
        },
        {
            "id": "demo-ind-5",
            "project_id": "demo-project-3",
            "name": "Apprenants connectés",
            "description": "Nombre d'apprenants fictifs utilisant la plateforme du projet.",
            "unit": "apprenants",
            "target_value": 5000,
            "actual_value": 4100,
            "period": "2025-S2",
            "data_source_id": "demo-source-2",
        },
        {
            "id": "demo-ind-6",
            "project_id": "demo-project-3",
            "name": "Taux d'assiduité",
            "description": "Assiduité moyenne déclarée dans les centres fictifs.",
            "unit": "%",
            "target_value": 90,
            "actual_value": 87,
            "period": "2025-S2",
            "data_source_id": "demo-source-1",
        },
    ]

    observations = [
        {"id": "demo-obs-1", "indicator_id": "demo-ind-1", "period": "2025-S2", "region": "Région fictive A", "value": 2.8, "source_id": "demo-source-1", "notes": "Donnée fictive."},
        {"id": "demo-obs-2", "indicator_id": "demo-ind-1", "period": "2026-S1", "region": "Région fictive A", "value": 3.1, "source_id": "demo-source-1", "notes": "Donnée fictive."},
        {"id": "demo-obs-3", "indicator_id": "demo-ind-2", "period": "2026-S1", "region": "Région fictive A", "value": 1260, "source_id": "demo-source-2", "notes": "Donnée fictive."},
        {"id": "demo-obs-4", "indicator_id": "demo-ind-3", "period": "2025-S2", "region": "Région fictive B", "value": 58, "source_id": "demo-source-1", "notes": "Donnée fictive."},
        {"id": "demo-obs-5", "indicator_id": "demo-ind-3", "period": "2026-S1", "region": "Région fictive B", "value": 64, "source_id": "demo-source-1", "notes": "Donnée fictive."},
        # Duplicate pair (same indicator/period/region) to exercise detection.
        {"id": "demo-obs-6", "indicator_id": "demo-ind-3", "period": "2026-S1", "region": "Région fictive B", "value": 64, "source_id": "demo-source-1", "notes": "Doublon fictif volontaire."},
        {"id": "demo-obs-7", "indicator_id": "demo-ind-5", "period": "2025-S1", "region": "Région fictive C", "value": 3300, "source_id": "demo-source-2", "notes": "Donnée fictive."},
        {"id": "demo-obs-8", "indicator_id": "demo-ind-5", "period": "2025-S2", "region": "Région fictive C", "value": 4100, "source_id": "demo-source-2", "notes": "Donnée fictive."},
        {"id": "demo-obs-9", "indicator_id": "demo-ind-6", "period": "2025-S2", "region": "Région fictive C", "value": 87, "source_id": "demo-source-1", "notes": "Donnée fictive."},
        # Missing numeric value to exercise detection.
        {"id": "demo-obs-10", "indicator_id": "demo-ind-4", "period": "2026-S1", "region": "Région fictive B", "value": None, "source_id": "demo-source-2", "notes": "Valeur fictive absente volontairement."},
    ]

    return {
        "projects": projects,
        "indicators": indicators,
        "observations": observations,
        "data_sources": data_sources,
    }
