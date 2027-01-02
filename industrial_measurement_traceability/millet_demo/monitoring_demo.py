"""Suivi-évaluation (S&E) du démonstrateur mil — indicateurs calculés.

Chaque indicateur est calculé depuis les imports, records, anomalies et
analyses réellement présents. Aucun chiffre n'est codé en dur : lorsque la
source n'existe pas, la réalisation est null avec le motif explicite.
Les activités sont déclaratives et étiquetées fictives (démo) ; leurs
statuts sont dérivés de l'état réel quand la source existe (import,
contrôle qualité demandé, analyse exécutée), sinon « non_démarré ».
"""
from __future__ import annotations

import statistics
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from .definitions import SYNTHETIC_NOTICE


def _rows(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for rec in records:
        row = rec.get("normalized") if isinstance(rec.get("normalized"), dict) else rec
        out.append(row or {})
    return out


def demo_indicators(*, imports: list[dict[str, Any]], records_by_import: dict[str, list[dict[str, Any]]],
                    anomalies_by_import: dict[str, list[dict[str, Any]]] | None = None,
                    analyses_executed: int = 0, quality_checks_executed: int = 0,
                    project: dict[str, Any] | None = None) -> dict[str, Any]:
    anomalies_by_import = anomalies_by_import or {}
    all_rows: list[dict[str, Any]] = []
    linked = [i for i in imports if i.get("scientific_project_id") or i.get("experiment_id")]
    for imp in imports:
        all_rows.extend(_rows(records_by_import.get(str(imp.get("id")), [])))

    plots = {str(r.get("plot_id")) for r in all_rows if r.get("plot_id")}
    plots_observed = {str(r.get("plot_id")) for r in all_rows if r.get("plot_id") and r.get("observation_date")}
    final_plots = {str(r.get("plot_id")) for r in all_rows if r.get("plot_id") and r.get("grain_yield_kg_ha") not in (None, "")}
    total_anomalies = sum(len(anomalies_by_import.get(str(i.get("id")), [])) for i in imports)
    traceable = sum(1 for i in imports if i.get("experiment_id") and i.get("protocol_id") and i.get("scientific_schema_id"))

    yield_by_treatment: dict[str, float | None] = {}
    treatments = sorted({str(r.get("treatment")) for r in all_rows if r.get("treatment")})
    for t in treatments:
        vals = []
        seen = set()
        for r in all_rows:
            if str(r.get("treatment")) == t and r.get("grain_yield_kg_ha") not in (None, "") and r.get("plot_id") not in seen:
                seen.add(r.get("plot_id"))
                try:
                    vals.append(float(r["grain_yield_kg_ha"]))
                except (TypeError, ValueError):
                    pass
        yield_by_treatment[t] = statistics.fmean(vals) if vals else None

    last_date = max((str(r.get("observation_date")) for r in all_rows if r.get("observation_date")), default=None)
    heights = []
    if last_date:
        heights = [float(r["plant_height_cm"]) for r in all_rows
                   if str(r.get("observation_date")) == last_date and r.get("plant_height_cm") not in (None, "")
                   and _is_float(r.get("plant_height_cm"))]
    mean_height = statistics.fmean(heights) if heights else None

    def ind(code, name, definition, unit, method, source, target, actual, *, responsible="Équipe pédagogique fictive (démo)"):
        gap = None
        if isinstance(target, (int, float)) and isinstance(actual, (int, float)):
            gap = actual - target
        return {
            "code": code, "name": name, "definition": definition, "unit": unit,
            "method": method, "source": source, "frequency": "À chaque import / analyse (calcul à la demande)",
            "responsible": responsible, "target": target, "actual": actual, "gap": gap,
            "value_origin": "calculated" if actual is not None else "unavailable",
            "is_demo": True,
        }

    indicators = [
        ind("MIL-PARC-INST", "Parcelles installées", "Nombre de parcelles distinctes présentes dans les records importés.", "parcelles",
            "Comptage distinct plot_id sur les records normalisés.", "Records des imports du projet", 20, len(plots)),
        ind("MIL-PARC-OBS", "Parcelles observées", "Parcelles distinctes avec au moins une date d'observation.", "parcelles",
            "Comptage distinct plot_id avec observation_date renseignée.", "Records des imports du projet", 20, len(plots_observed)),
        ind("MIL-COMPL-FIN", "Complétude finale", "Part des parcelles observées disposant d'une ligne finale avec rendement.", "ratio",
            "Parcelles avec grain_yield_kg_ha / parcelles observées.", "Records des imports du projet", 1.0,
            (len(final_plots) / len(plots_observed)) if plots_observed else None),
        ind("MIL-QC-REAL", "Contrôles qualité réalisés", "Nombre d'appels au contrôle qualité catégorisé dans ce processus.", "contrôles",
            "Compteur mémoire du service (non historisé en base dans la démo).", "Endpoint qualité (mémoire)", None, quality_checks_executed),
        ind("MIL-ANOM", "Anomalies d'ingestion", "Total des anomalies stockées pour les imports du projet.", "anomalies",
            "Somme des anomalies des imports.", "Anomalies stockées", 0, total_anomalies if imports else None),
        ind("MIL-ANALYSES", "Analyses statistiques réalisées", "Nombre d'exécutions du module d'analyse dans ce processus.", "analyses",
            "Compteur mémoire du service (non historisé en base dans la démo).", "Endpoint analyse (mémoire)", None, analyses_executed),
        ind("MIL-TRAC", "Proportion traçable", "Imports liés expérimentation + protocole + schéma / imports totaux.", "ratio",
            "Comptage des imports avec chaîne complète.", "Métadonnées des imports", 1.0,
            (traceable / len(imports)) if imports else None),
        ind("MIL-HAUT", "Hauteur moyenne finale", "Moyenne plant_height_cm à la dernière date d'observation.", "cm",
            "Moyenne arithmétique des records de la dernière date.", "Records des imports du projet", None, mean_height),
    ]
    for t in treatments:
        indicators.append(ind(
            f"MIL-REND-{t}", f"Rendement moyen {t}",
            "Moyenne du rendement final (une valeur par parcelle) pour le traitement.",
            "kg/ha", "Moyenne arithmétique des lignes finales par parcelle.", "Records des imports du projet",
            None, yield_by_treatment.get(t)))

    activities = [
        {"code": "ACT-PREP", "label": "Préparation et installation fictive du dispositif", "status": "déclaré (démo)", "source": "déclaration pédagogique fictive"},
        {"code": "ACT-SEMIS", "label": "Semis fictif du 2026-07-01", "status": "terminé (déclaré)" if plots else "non_démarré", "source": "records importés" if plots else "aucune source"},
        {"code": "ACT-COLLECTE", "label": "Collecte des observations J+30/50/70/110", "status": "terminé (calculé)" if plots_observed else "non_démarré", "source": "records importés"},
        {"code": "ACT-RENDEMENT", "label": "Mesure finale du rendement", "status": "terminé (calculé)" if final_plots else "non_démarré", "source": "records importés"},
        {"code": "ACT-QC", "label": "Contrôle qualité catégorisé", "status": "terminé (calculé)" if quality_checks_executed else "non_démarré", "source": "endpoint qualité"},
        {"code": "ACT-ANALYSE", "label": "Analyse statistique reproductible", "status": "terminé (calculé)" if analyses_executed else "non_démarré", "source": "endpoint analyse"},
        {"code": "ACT-RAPPORT", "label": "Rapport PDF généré depuis les données stockées", "status": "disponible via l'endpoint dédié", "source": "endpoint rapport PDF"},
    ]

    return {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "classification": "SYNTHETIC_DEMO_ONLY",
        "project": project,
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "objectives": {
            "general": "Évaluer comparativement différentes stratégies de fertilisation sur la croissance et le rendement du mil (démonstration fictive).",
            "specific": [
                "Installer et suivre un dispositif BCR fictif de 20 parcelles.",
                "Importer les observations dans IMT avec traçabilité complète.",
                "Contrôler la qualité sans correction silencieuse.",
                "Analyser les données importées avec une méthode documentée et ses limites.",
                "Produire un rapport PDF reproductible depuis les données stockées.",
            ],
        },
        "imports_count": len(imports),
        "linked_imports_count": len(linked),
        "indicators": indicators,
        "activities": activities,
        "manual_values_note": "Aucune valeur manuelle n'est présentée comme calculée : value_origin distingue calculated et unavailable.",
        "limits": [
            "Les compteurs QC/analyses sont en mémoire du processus de démonstration (non persistés en base).",
            "Les activités déclaratives sont fictives et étiquetées comme telles.",
        ],
    }


def _is_float(value: Any) -> bool:
    try:
        float(value)
        return True
    except (TypeError, ValueError):
        return False
