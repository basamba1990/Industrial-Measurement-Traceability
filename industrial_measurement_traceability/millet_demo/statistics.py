"""Analyses statistiques reproductibles du démonstrateur mil.

Tout est calculé depuis les records réellement importés et stockés.
Aucune valeur n'est codée en dur. L'ANOVA additive bloc + traitement
(modèle BCR équilibré) n'est présentée comme concluante que si la
normalité des résidus (Shapiro-Wilk) et l'homogénéité des variances
(Levene) sont raisonnablement satisfaites ; sinon le statut est
INCONCLUSIVE avec les descriptives et différences brutes. Tukey HSD
n'est calculé que si l'ANOVA est significative ET les conditions OK.
"""
from __future__ import annotations

import math
import platform
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from .definitions import SYNTHETIC_NOTICE

ALPHA = 0.05


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _rows(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for rec in records:
        row = rec.get("normalized") if isinstance(rec.get("normalized"), dict) else rec
        out.append(row or {})
    return out


def _descriptive(values: list[float]) -> dict[str, Any] | None:
    if not values:
        return None
    mean = statistics.fmean(values)
    var = statistics.variance(values) if len(values) > 1 else 0.0
    sd = math.sqrt(var)
    q1, median, q3 = statistics.quantiles(values, n=4, method="inclusive") if len(values) > 1 else (values[0], values[0], values[0])
    return {
        "n": len(values),
        "mean": mean,
        "median": median,
        "sd": sd,
        "variance": var,
        "min": min(values),
        "max": max(values),
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1,
        "cv_percent": (sd / mean * 100.0) if mean else None,
    }


def _t_critical(df: int) -> float:
    from scipy import stats as _stats
    return float(_stats.t.ppf(1 - ALPHA / 2, df))


def analyze(records: list[dict[str, Any]], *, import_id: str | None = None,
            source_sha256: str | None = None, schema_version: str | None = None,
            executed_at: str | None = None) -> dict[str, Any]:
    rows = _rows(records)
    provenance: dict[str, Any] = {
        "import_id": import_id,
        "source_sha256": source_sha256,
        "schema_version": schema_version,
        "method": "Descriptives + ANOVA additive bloc+traitement (BCR) ; Tukey HSD conditionnel",
        "parameters": {"alpha": ALPHA, "shapiro_alpha": ALPHA, "levene_alpha": ALPHA,
                       "iqr_factor": 1.5, "minimum_final_per_treatment": 3},
        "library_versions": {"python": platform.python_version()},
        "executed_at": executed_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "synthetic_notice": SYNTHETIC_NOTICE,
    }
    try:
        import scipy
        provenance["library_versions"]["scipy"] = scipy.__version__
    except Exception:
        provenance["library_versions"]["scipy"] = "unavailable"

    numeric_keys = ["plant_height_cm", "leaf_count", "stem_diameter_mm", "panicle_length_cm",
                    "panicle_weight_g", "grain_yield_kg_ha", "soil_ph", "soil_moisture_percent", "rainfall_mm"]
    global_desc = {}
    for key in numeric_keys:
        vals = [v for r in rows if (v := _num(r.get(key))) is not None]
        desc = _descriptive(vals)
        if desc:
            global_desc[key] = desc

    by_treatment: dict[str, Any] = {}
    treatments = sorted({str(r.get("treatment")) for r in rows if r.get("treatment")})
    for treatment in treatments:
        sub = [r for r in rows if str(r.get("treatment")) == treatment]
        by_treatment[treatment] = {}
        for key in numeric_keys:
            vals = [v for r in sub if (v := _num(r.get(key))) is not None]
            desc = _descriptive(vals)
            if desc:
                by_treatment[treatment][key] = desc

    # Croissance longitudinale : moyenne par traitement × date d'observation.
    growth: dict[str, list[dict[str, Any]]] = defaultdict(list)
    dates = sorted({str(r.get("observation_date")) for r in rows if r.get("observation_date")})
    for treatment in treatments:
        for obs in dates:
            sub = [r for r in rows if str(r.get("treatment")) == treatment and str(r.get("observation_date")) == obs]
            if not sub:
                continue
            point: dict[str, Any] = {"observation_date": obs, "n": len(sub)}
            for key in ("plant_height_cm", "leaf_count", "stem_diameter_mm"):
                vals = [v for r in sub if (v := _num(r.get(key))) is not None]
                point[key] = statistics.fmean(vals) if vals else None
            growth[treatment].append(point)

    # Rendement final : une ligne par parcelle avec rendement renseigné (J+110 attendu).
    final_rows = []
    seen_plots = set()
    for r in sorted(rows, key=lambda x: str(x.get("observation_date") or "")):
        y = _num(r.get("grain_yield_kg_ha"))
        plot = str(r.get("plot_id") or "")
        if y is not None and plot and plot not in seen_plots:
            seen_plots.add(plot)
            final_rows.append(r)
    yield_by_treatment = {}
    for treatment in treatments:
        vals = [_num(r.get("grain_yield_kg_ha")) for r in final_rows if str(r.get("treatment")) == treatment]
        vals = [v for v in vals if v is not None]
        desc = _descriptive(vals)
        if desc:
            df = max(len(vals) - 1, 1)
            half = _t_critical(df) * desc["sd"] / math.sqrt(len(vals)) if len(vals) > 1 else 0.0
            desc = {**desc, "mean_ci95": [desc["mean"] - half, desc["mean"] + half]}
        yield_by_treatment[treatment] = desc

    result: dict[str, Any] = {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "classification": "SYNTHETIC_DEMO_ONLY",
        "provenance": provenance,
        "descriptive_global": global_desc,
        "descriptive_by_treatment": by_treatment,
        "growth_series": dict(growth),
        "yield_final": {
            "n_plots_with_yield": len(final_rows),
            "by_treatment": yield_by_treatment,
        },
        "anova": None,
        "pairwise": None,
        "limits": [
            "Données synthétiques fictives : aucune conclusion agronomique réelle ne peut être tirée.",
            "La significativité statistique ne mesure pas l'importance agronomique.",
            "L'ANOVA suppose un dispositif en blocs complets randomisés équilibré et additif.",
        ],
    }

    # --- ANOVA additive bloc + traitement sur le rendement final ---
    blocks = sorted({r.get("block_id") for r in final_rows if r.get("block_id") is not None})
    enough = (
        len(final_rows) >= 12
        and len(treatments) >= 2
        and len(blocks) >= 2
        and all((yield_by_treatment.get(t) or {}).get("n", 0) >= 3 for t in treatments)
    )
    if not enough:
        result["anova"] = {
            "status": "INCONCLUSIVE",
            "reason": "Effectifs finaux insuffisants ou structure bloc×traitement incomplète pour une ANOVA BCR.",
            "n_final": len(final_rows),
        }
        return result

    try:
        from scipy import stats as _stats
    except Exception as exc:  # pragma: no cover
        result["anova"] = {"status": "INCONCLUSIVE", "reason": f"scipy indisponible : {exc}"}
        return result

    # Modèle additif par moyennes marginales (dispositif équilibré attendu).
    ys = [_num(r.get("grain_yield_kg_ha")) for r in final_rows]
    ys = [float(y) for y in ys if y is not None]
    grand = statistics.fmean(ys)
    block_means = {b: statistics.fmean([_num(r.get("grain_yield_kg_ha")) for r in final_rows if r.get("block_id") == b]) for b in blocks}
    treat_means = {t: statistics.fmean([_num(r.get("grain_yield_kg_ha")) for r in final_rows if str(r.get("treatment")) == t]) for t in treatments}
    # Réplication par traitement (équilibré si constant).
    reps = {t: sum(1 for r in final_rows if str(r.get("treatment")) == t) for t in treatments}
    ss_total = sum((y - grand) ** 2 for y in ys)
    ss_block = sum(reps[t] * 0 for t in treatments)  # remplacé ci-dessous par cellule
    # Sommes de carrés du modèle additif équilibré :
    per_block_n = {b: sum(1 for r in final_rows if r.get("block_id") == b) for b in blocks}
    ss_block = sum(per_block_n[b] * (block_means[b] - grand) ** 2 for b in blocks)
    ss_treat = sum(reps[t] * (treat_means[t] - grand) ** 2 for t in treatments)
    residuals = []
    for r in final_rows:
        y = float(_num(r.get("grain_yield_kg_ha")))
        fitted = block_means[r.get("block_id")] + treat_means[str(r.get("treatment"))] - grand
        residuals.append(y - fitted)
    ss_resid = sum(e * e for e in residuals)
    df_treat = len(treatments) - 1
    df_block = len(blocks) - 1
    df_resid = len(ys) - 1 - df_treat - df_block
    if df_resid <= 0:
        result["anova"] = {"status": "INCONCLUSIVE", "reason": "Degrés de liberté résiduels insuffisants.", "n_final": len(ys)}
        return result
    ms_treat = ss_treat / df_treat
    ms_resid = ss_resid / df_resid
    f_stat = ms_treat / ms_resid if ms_resid > 0 else float("inf")
    p_value = float(_stats.f.sf(f_stat, df_treat, df_resid))
    eta2_partial_treat = ss_treat / (ss_treat + ss_resid) if (ss_treat + ss_resid) else None

    shapiro_stat, shapiro_p = (float(_stats.shapiro(residuals).statistic), float(_stats.shapiro(residuals).pvalue)) if len(residuals) >= 3 else (None, None)
    resid_by_treat = [[float(_num(r.get("grain_yield_kg_ha"))) - (block_means[r.get("block_id")] + treat_means[str(r.get("treatment"))] - grand)
                       for r in final_rows if str(r.get("treatment")) == t] for t in treatments]
    try:
        levene_stat, levene_p = float(_stats.levene(*resid_by_treat).statistic), float(_stats.levene(*resid_by_treat).pvalue)
    except Exception:
        levene_stat, levene_p = None, None
    conditions_ok = bool(shapiro_p is not None and shapiro_p >= ALPHA and levene_p is not None and levene_p >= ALPHA)

    anova: dict[str, Any] = {
        "status": "OK" if conditions_ok else "INCONCLUSIVE",
        "model": "Rendement final ~ bloc + traitement (additif, BCR)",
        "n": len(ys),
        "ss_treatment": ss_treat,
        "ss_block": ss_block,
        "ss_residual": ss_resid,
        "ss_total": ss_total,
        "df_treatment": df_treat,
        "df_block": df_block,
        "df_residual": df_resid,
        "ms_treatment": ms_treat,
        "ms_residual": ms_resid,
        "F_treatment": f_stat,
        "p_treatment": p_value,
        "eta2_partial_treatment": eta2_partial_treat,
        "alpha": ALPHA,
        "assumptions": {
            "shapiro_residuals": {"statistic": shapiro_stat, "p_value": shapiro_p, "threshold": ALPHA},
            "levene_residuals_by_treatment": {"statistic": levene_stat, "p_value": levene_p, "threshold": ALPHA},
            "conditions_satisfied": conditions_ok,
        },
    }
    if not conditions_ok:
        anova["reason"] = (
            "Hypothèses raisonnablement non satisfaites (normalité des résidus ou homogénéité des variances) : "
            "l'ANOVA n'est pas présentée comme concluante. Descriptives et différences brutes ci-dessus."
        )
    result["anova"] = anova

    # Différences brutes vs T0 avec IC95 (t) — toujours descriptif.
    reference = "T0" if "T0" in treat_means else treatments[0]
    diffs = []
    for t in treatments:
        if t == reference:
            continue
        diff = treat_means[t] - treat_means[reference]
        se = math.sqrt(ms_resid * (1.0 / reps[t] + 1.0 / reps[reference])) if ms_resid else 0.0
        half = float(_stats.t.ppf(1 - ALPHA / 2, df_resid)) * se
        diffs.append({"treatment": t, "reference": reference, "difference": diff,
                      "ci95": [diff - half, diff + half], "se": se})
    result["pairwise_vs_reference"] = diffs

    # Tukey HSD seulement si ANOVA significative ET conditions OK.
    if conditions_ok and p_value < ALPHA:
        pairs = []
        q_crit = float(_stats.studentized_range.ppf(1 - ALPHA, len(treatments), df_resid))
        for i, a in enumerate(treatments):
            for b in treatments[i + 1:]:
                diff = treat_means[b] - treat_means[a]
                se = math.sqrt(ms_resid / 2.0 * (1.0 / reps[a] + 1.0 / reps[b])) if ms_resid else 0.0
                half = q_crit * se
                # p ajustée via la loi studentized_range sur |diff|/se.
                p_adj = float(_stats.studentized_range.sf(abs(diff) / se if se else 0.0, len(treatments), df_resid)) if se else None
                pairs.append({"a": a, "b": b, "difference_b_minus_a": diff,
                              "tukey_ci95": [diff - half, diff + half], "p_adj_tukey": p_adj})
        result["pairwise"] = {"method": "Tukey HSD", "q_critical": q_crit, "pairs": pairs}
    else:
        result["pairwise"] = {
            "method": "Tukey HSD non calculé",
            "reason": "Tukey HSD est réservé aux cas où l'ANOVA est significative et les conditions satisfaites.",
        }
    return result
