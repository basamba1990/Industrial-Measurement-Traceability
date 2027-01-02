"""Contrôle qualité catégorisé du démonstrateur mil (données synthétiques).

Le rapport est calculé uniquement depuis les records normalisés réellement
stockés pour un import. Aucune correction n'est appliquée : une valeur
atypique est signalée WARNING, documentée et laissée en place pour
interprétation humaine. Un contrôle informatique ne vaut jamais preuve de
validité scientifique.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime
from typing import Any

from .definitions import SCHEMA_VARIABLES, SYNTHETIC_NOTICE

_PLOT_RE = re.compile(r"^MIL-B(\d{2})-(T[0-3])$")
_NUMERIC_KEYS = [
    v["key"] for v in SCHEMA_VARIABLES
    if v["value_type"] in {"number", "integer"}
]


def _parse_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _check(checks: list[dict], category: str, code: str, status: str,
           detail: str, recommendation: str, *, row: int | None = None,
           column: str | None = None, severity: str | None = None) -> None:
    checks.append({
        "category": category,
        "code": code,
        "status": status,
        "severity": severity or ("FAIL" if status == "FAIL" else "WARNING" if status == "WARNING" else "INFO"),
        "row": row,
        "column": column,
        "detail": detail,
        "recommendation": recommendation,
    })


def quality_report(records: list[dict[str, Any]], *, import_id: str | None = None) -> dict[str, Any]:
    """Rapport QC déterministe calculé depuis les records normalisés."""
    checks: list[dict[str, Any]] = []
    normalized = []
    for rec in records:
        row = rec.get("normalized") if isinstance(rec.get("normalized"), dict) else rec
        normalized.append((rec.get("row_number"), row or {}))

    required_keys = [v["key"] for v in SCHEMA_VARIABLES if v["required"]]
    missing_by_var: Counter = Counter()
    for row_no, row in normalized:
        for key in required_keys:
            if row.get(key) is None or row.get(key) == "":
                missing_by_var[key] += 1
                _check(checks, "structural", "REQUIRED_VALUE_MISSING", "FAIL",
                       f"Valeur requise absente pour {key}.", "Vérifier la feuille source ; aucune correction automatique.",
                       row=row_no, column=key)
    if not missing_by_var:
        _check(checks, "structural", "REQUIRED_VALUES_PRESENT", "PASS",
               "Toutes les variables requises du schéma sont présentes sur chaque ligne conservée.",
               "Aucune action.")

    # Unicité parcelle × date d'observation.
    keys = Counter((r.get("plot_id"), r.get("observation_date")) for _, r in normalized if r.get("plot_id"))
    dups = [k for k, c in keys.items() if c > 1]
    if dups:
        for plot, obs in sorted(dups, key=str)[:20]:
            _check(checks, "structural", "DUPLICATE_PLOT_OBSERVATION", "FAIL",
                   f"Observation dupliquée pour {plot} le {obs}.",
                   "Conserver l'original ; qualifier le doublon avant toute analyse.", column="plot_id")
    else:
        _check(checks, "structural", "PLOT_OBSERVATION_UNIQUE", "PASS",
               "Chaque couple parcelle × date d'observation est unique.", "Aucune action.")

    # Cohérence identifiant de parcelle / bloc / traitement.
    plot_meta: dict[str, tuple[Any, Any]] = {}
    for row_no, row in normalized:
        plot = row.get("plot_id")
        match = _PLOT_RE.match(str(plot or ""))
        if plot and not match:
            _check(checks, "structural", "PLOT_ID_FORMAT", "WARNING",
                   f"Identifiant de parcelle hors format MIL-Bxx-Tx : {plot}.",
                   "Vérifier la liste maîtresse des unités.", row=row_no, column="plot_id")
        elif match:
            if int(match.group(1)) != row.get("block_id") or match.group(2) != row.get("treatment"):
                _check(checks, "structural", "PLOT_ID_INCONSISTENT", "FAIL",
                       f"{plot} incohérent avec bloc={row.get('block_id')} traitement={row.get('treatment')}.",
                       "Qualifier l'incohérence ; ne pas corriger silencieusement.", row=row_no, column="plot_id")
        if plot:
            sig = (row.get("block_id"), row.get("treatment"))
            if plot in plot_meta and plot_meta[plot] != sig:
                _check(checks, "structural", "PLOT_TREATMENT_CHANGED", "FAIL",
                       f"Bloc/traitement variables pour la parcelle {plot}.",
                       "Une parcelle doit conserver un seul traitement.", row=row_no, column="treatment")
            plot_meta.setdefault(plot, sig)

    # Temporel : semis < observation, chronologie par parcelle, récolte finale.
    by_plot: dict[str, list[tuple[int, dict]]] = defaultdict(list)
    for row_no, row in normalized:
        if row.get("plot_id"):
            by_plot[str(row["plot_id"])].append((row_no, row))
    final_yield_plots = set()
    for plot, items in by_plot.items():
        items_sorted = sorted(items, key=lambda x: str(x[1].get("observation_date") or ""))
        prev_date = None
        for row_no, row in items_sorted:
            sow = _parse_date(row.get("sowing_date"))
            obs = _parse_date(row.get("observation_date"))
            if sow and obs and obs <= sow:
                _check(checks, "temporal", "OBSERVATION_BEFORE_SOWING", "FAIL",
                       f"Observation {obs} antérieure ou égale au semis {sow} pour {plot}.",
                       "Vérifier les dates source.", row=row_no, column="observation_date")
            if prev_date and obs and obs < prev_date:
                _check(checks, "temporal", "CHRONOLOGY", "FAIL",
                       f"Dates non chronologiques pour {plot}.", "Vérifier l'ordre source.", row=row_no, column="observation_date")
            if obs:
                prev_date = obs
            days = (obs - sow).days if sow and obs else None
            harvest_vars = [row.get(k) for k in ("panicle_length_cm", "panicle_weight_g", "grain_yield_kg_ha")]
            if days is not None and days < 110 and any(v not in (None, "") for v in harvest_vars):
                _check(checks, "temporal", "HARVEST_VARIABLE_EARLY", "WARNING",
                       f"Variable de récolte renseignée avant J+110 (J+{days}) pour {plot}.",
                       "Confirmer qu'il ne s'agit pas d'une erreur de saisie.", row=row_no)
            if row.get("grain_yield_kg_ha") not in (None, ""):
                final_yield_plots.add(plot)
    if by_plot and len(final_yield_plots) == len(by_plot):
        _check(checks, "temporal", "FINAL_YIELD_COMPLETE", "PASS",
               "Chaque parcelle observée possède une ligne finale avec rendement.", "Aucune action.")
    elif by_plot:
        _check(checks, "temporal", "FINAL_YIELD_INCOMPLETE", "WARNING",
               f"Rendement final présent pour {len(final_yield_plots)}/{len(by_plot)} parcelles.",
               "Compléter la collecte finale avant interprétation du rendement.")

    # Agronomique : bornes documentées du schéma (plausibilité démo, pas seuils universels).
    bounds = {v["key"]: v for v in SCHEMA_VARIABLES if "minimum" in v or "maximum" in v}
    out_of_bounds = 0
    for row_no, row in normalized:
        for key, var in bounds.items():
            val = _num(row.get(key))
            if val is None:
                continue
            if ("minimum" in var and val < var["minimum"]) or ("maximum" in var and val > var["maximum"]):
                out_of_bounds += 1
                _check(checks, "agronomic", "OUT_OF_DOCUMENTED_BOUNDS", "FAIL",
                       f"{key}={val} hors bornes documentées [{var.get('minimum')}, {var.get('maximum')}].",
                       "Vérifier la valeur source ; aucune correction automatique.", row=row_no, column=key)
    if out_of_bounds == 0 and normalized:
        _check(checks, "agronomic", "WITHIN_DOCUMENTED_BOUNDS", "PASS",
               "Aucune valeur conservée hors des bornes documentées du schéma.", "Aucune action.")

    # Pluviométrie cumulée par campagne : non décroissante dans le temps (par parcelle).
    for plot, items in by_plot.items():
        prev = None
        for row_no, row in sorted(items, key=lambda x: str(x[1].get("observation_date") or "")):
            rain = _num(row.get("rainfall_mm"))
            if rain is not None and prev is not None and rain < prev - 1e-9:
                _check(checks, "agronomic", "RAINFALL_NOT_CUMULATIVE", "WARNING",
                       f"Pluviométrie cumulée décroissante pour {plot} ({prev} -> {rain}).",
                       "Vérifier si la colonne est cumulative ou par période.", row=row_no, column="rainfall_mm")
            if rain is not None:
                prev = rain

    # Statistique : valeurs atypiques IQR par variable × traitement (signalées, jamais supprimées).
    groups: dict[tuple[str, str], list[tuple[int, float]]] = defaultdict(list)
    for row_no, row in normalized:
        treatment = str(row.get("treatment") or "?")
        for key in _NUMERIC_KEYS:
            val = _num(row.get(key))
            if val is not None:
                groups[(key, treatment)].append((row_no, val))
    outliers = 0
    for (key, treatment), values in sorted(groups.items()):
        if len(values) < 8:
            continue
        nums = sorted(v for _, v in values)
        q1 = statistics.quantiles(nums, n=4, method="inclusive")[0]
        q3 = statistics.quantiles(nums, n=4, method="inclusive")[2]
        iqr = q3 - q1
        if iqr <= 0:
            continue
        low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        for row_no, val in values:
            if val < low or val > high:
                outliers += 1
                _check(checks, "statistical", "OUTLIER_IQR", "WARNING",
                       f"{key}={val} atypique (IQR {treatment} : [{low:.3g}, {high:.3g}]). Valeur conservée, non supprimée.",
                       "Interprétation humaine requise avant toute exclusion.", row=row_no, column=key)
    if outliers == 0 and normalized:
        _check(checks, "statistical", "NO_IQR_OUTLIER", "PASS",
               "Aucune valeur atypique IQR (1,5×) détectée par variable × traitement.", "Aucune action.")

    # Déséquilibre d'effectifs par traitement.
    counts = Counter(str(r.get("treatment")) for _, r in normalized if r.get("treatment"))
    if counts and len(set(counts.values())) > 1:
        _check(checks, "statistical", "UNBALANCED_TREATMENTS", "WARNING",
               f"Effectifs par traitement déséquilibrés : {dict(sorted(counts.items()))}.",
               "Tenir compte du déséquilibre dans le choix de la méthode d'analyse.")

    statuses = [c["status"] for c in checks]
    global_status = "FAIL" if "FAIL" in statuses else "WARNING" if "WARNING" in statuses else "PASS"
    if not normalized:
        global_status = "INCONCLUSIVE"
        _check(checks, "structural", "NO_RECORDS", "INCONCLUSIVE",
               "Aucun record conservé : contrôle qualité non concluant.", "Importer des données avant QC.")

    return {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "classification": "SYNTHETIC_DEMO_ONLY",
        "import_id": import_id,
        "status": global_status,
        "counts": {
            "rows": len(normalized),
            "columns": len(SCHEMA_VARIABLES),
            "missing_required_values": int(sum(missing_by_var.values())),
            "missing_by_variable": dict(sorted(missing_by_var.items())),
            "distinct_plots": len(by_plot),
            "final_yield_plots": len(final_yield_plots),
            "duplicates": len(dups),
            "out_of_documented_bounds": out_of_bounds,
            "iqr_outliers": outliers,
            "checks_total": len(checks),
            "checks_passed": statuses.count("PASS"),
            "warnings": statuses.count("WARNING"),
            "failures": statuses.count("FAIL"),
            "inconclusive": statuses.count("INCONCLUSIVE"),
        },
        "thresholds_documented": [
            {"rule": "Bornes du schéma mil.fertilization-2026", "source": "docs/MILLET_DATA_DICTIONARY.md", "note": "Limites de plausibilité de démonstration, pas des seuils agronomiques universels."},
            {"rule": "IQR 1,5× par variable × traitement (groupes n>=8)", "source": "Règle statistique classique de détection, signalement seulement."},
            {"rule": "Variables de récolte attendues à J+110", "source": "Protocole de démonstration PROT-MIL-FERT-001."},
            {"rule": "Pluviométrie cumulée non décroissante", "source": "Définition de la variable rainfall_mm (cumul depuis le semis)."},
        ],
        "corrections_applied": [],
        "records_removed": 0,
        "note": (
            "Aucune correction automatique et aucune suppression : le rapport signale, "
            "l'humain interprète. La conformité structurelle ne vaut pas validation scientifique."
        ),
        "checks": checks,
    }
