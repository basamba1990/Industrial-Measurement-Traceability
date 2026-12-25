"""Pure monitoring & evaluation logic: achievement rates and data quality.

This module is deliberately storage-agnostic. It operates on plain
dictionaries shaped like the ``imt.monitoring_*`` tables (see
``supabase/migrations/20261223000003_imt_monitoring.sql``) so the same
calculations can be unit-tested without a database and reused by the
FastAPI service layer. Monitoring data is a separate business domain from
metrology measurements; nothing here touches the import/trace pipeline.
"""
from __future__ import annotations

import statistics
import math
from collections import Counter, defaultdict
from typing import Any

PROJECT_STATUSES = ("planned", "active", "completed", "suspended")
ISSUE_CODES = (
    "missing_value",
    "duplicate_observation",
    "invalid_format",
    "inconsistent_value",
    "achievement_over_100",
    "negative_value",
    "missing_source",
)


def achievement_rate(target: float | None, actual: float | None) -> float | None:
    """Return actual/target as a percentage, or None when not computable."""
    try:
        target, actual = float(target), float(actual)
        if not math.isfinite(target) or not math.isfinite(actual) or target == 0:
            return None
        return round(actual / target * 100.0, 2)
    except (TypeError, ValueError, OverflowError):
        return None


def gap(target: float | None, actual: float | None) -> float | None:
    """Return actual - target, or None when either side is missing."""
    try:
        target, actual = float(target), float(actual)
        if not math.isfinite(target) or not math.isfinite(actual):
            return None
        return round(actual - target, 4)
    except (TypeError, ValueError, OverflowError):
        return None


def achievement_band(rate: float | None) -> str:
    """Qualitative band for an achievement rate percentage."""
    if rate is None:
        return "unknown"
    if rate >= 100:
        return "reached"
    if rate >= 75:
        return "on_track"
    if rate >= 50:
        return "at_risk"
    return "critical"


def summarize_indicator(indicator: dict[str, Any], observations: list[dict[str, Any]]) -> dict[str, Any]:
    """Combine an indicator definition with its observations into a summary."""
    target = indicator.get("target_value")
    actual = indicator.get("actual_value")
    period = indicator.get("period")
    if observations:
        latest = max(
            observations,
            key=lambda obs: (
                str(obs.get("observation_date") or obs.get("period") or ""),
                str(obs.get("created_at") or ""),
            ),
        )
        actual = latest.get("value")
        period = latest.get("period") or period
    direction = indicator.get("direction", "higher")
    if direction == "lower_is_better":
        try:
            t, a = float(target), float(actual)
            rate = round(t / a * 100.0, 2) if math.isfinite(t) and math.isfinite(a) and t != 0 and a != 0 else None
        except (TypeError, ValueError, OverflowError):
            rate = None
    else:
        rate = achievement_rate(target, actual)
    return {
        "indicator_id": indicator.get("id"),
        "project_id": indicator.get("project_id"),
        "name": indicator.get("name"),
        "description": indicator.get("description"),
        "category": indicator.get("category"),
        "unit": indicator.get("unit"),
        "periodicity": indicator.get("periodicity"),
        "method": indicator.get("method"),
        "data_source_id": indicator.get("data_source_id"),
        "is_demo": indicator.get("is_demo", False),
        "period": period,
        "target_value": target,
        "actual_value": actual,
        "direction": direction,
        "gap": gap(target, actual),
        "achievement_rate": rate,
        "achievement_band": achievement_band(rate),
        "observation_count": len(observations),
        "regions_covered": sorted({o.get("region") for o in observations if o.get("region")}),
    }


def _finite(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError, OverflowError):
        return False


def descriptive_stats(values: list[float]) -> dict[str, Any]:
    """Descriptive statistics for a numeric series (empty-safe)."""
    values = [float(v) for v in values if _finite(v)]
    if not values:
        return {"count": 0, "min": None, "max": None, "mean": None, "median": None, "stdev": None}
    return {
        "count": len(values),
        "min": round(min(values), 4),
        "max": round(max(values), 4),
        "mean": round(statistics.fmean(values), 4),
        "median": round(statistics.median(values), 4),
        "stdev": round(statistics.pstdev(values), 4) if len(values) > 1 else 0.0,
    }


def detect_quality_issues(
    indicators: list[dict[str, Any]],
    observations: list[dict[str, Any]],
    data_sources: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Detect data-quality anomalies; mirrors the monitoring_quality_issues table."""
    issues: list[dict[str, Any]] = []

    def add(code: str, entity: str, entity_id: Any, detail: str, severity: str = "warning", **context: Any) -> None:
        issues.append(
            {
                "code": code,
                "entity_type": entity,
                "entity_id": str(entity_id) if entity_id is not None else None,
                "detail": detail,
                "severity": severity,
                "status": "open",
                **context,
            }
        )

    indicator_ids = {i.get("id") for i in indicators}
    source_ids = {s.get("id") for s in data_sources}
    observations_by_indicator: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for observation in observations:
        observations_by_indicator[observation.get("indicator_id")].append(observation)

    for indicator in indicators:
        own_observations = observations_by_indicator.get(indicator.get("id"), [])
        summary = summarize_indicator(indicator, own_observations)
        actual = summary["actual_value"]
        if indicator.get("target_value") is None or actual is None:
            add("missing_value", "indicator", indicator.get("id"),
                "Valeur cible ou valeur réalisée manquante.")
        direction = indicator.get("direction", "higher")
        rate = summary["achievement_rate"]
        if rate is not None and rate > 100 and direction != "lower_is_better":
            add("achievement_over_100", "indicator", indicator.get("id"),
                f"Taux d'atteinte supérieur à 100 % ({rate} %).",
                project_id=indicator.get("project_id"), period=indicator.get("period"))

    seen_keys: Counter[tuple[Any, ...]] = Counter()
    for obs in observations:
        if obs.get("value") is None:
            add("missing_value", "observation", obs.get("id"),
                "Observation sans valeur numérique.", indicator_id=obs.get("indicator_id"), period=obs.get("period"))
        elif not _finite(obs.get("value")):
            add("invalid_format", "observation", obs.get("id"), "Valeur non numérique ou non finie.", severity="error", indicator_id=obs.get("indicator_id"), period=obs.get("period"))
        elif float(obs["value"]) < 0:
            add("negative_value", "observation", obs.get("id"), "Valeur négative conservée sans correction.", severity="error", indicator_id=obs.get("indicator_id"), period=obs.get("period"))
        if not obs.get("source_id") or obs.get("source_id") not in source_ids:
            add("missing_source", "observation", obs.get("id"), "Source de données absente ou inconnue.", severity="warning", indicator_id=obs.get("indicator_id"), period=obs.get("period"))
        if obs.get("indicator_id") not in indicator_ids:
            add("inconsistent_value", "observation", obs.get("id"),
                "Observation rattachée à un indicateur inconnu.", severity="error")
        seen_keys[(obs.get("indicator_id"), obs.get("period"), obs.get("region"))] += 1

    for (indicator_id, period, region), count in seen_keys.items():
        if count > 1:
            matches = [o for o in observations if (o.get("indicator_id"), o.get("period"), o.get("region")) == (indicator_id, period, region)]
            add("duplicate_observation", "indicator", indicator_id,
                f"{count} observations pour la période {period!r} et la région {region!r}.",
                observation_ids=[o.get("id") for o in matches], indicator_id=indicator_id, period=period, region=region)

    for source in data_sources:
        method = (source.get("method") or "").strip()
        if not method:
            add("invalid_format", "data_source", source.get("id"),
                "Source de données sans méthode de collecte documentée.", severity="error")

    return issues


def project_overview(
    project: dict[str, Any],
    indicators: list[dict[str, Any]],
    observations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Per-project roll-up: mean achievement, bands and observation coverage."""
    own = [i for i in indicators if i.get("project_id") == project.get("id")]
    summaries = [
        summarize_indicator(i, [o for o in observations if o.get("indicator_id") == i.get("id")])
        for i in own
    ]
    rates = [s["achievement_rate"] for s in summaries if s["achievement_rate"] is not None]
    bands = Counter(s["achievement_band"] for s in summaries)
    return {
        "project_id": project.get("id"),
        "code": project.get("code"),
        "name": project.get("name"),
        "region": project.get("region"),
        "status": project.get("status"),
        "indicator_count": len(own),
        "mean_achievement_rate": round(statistics.fmean(rates), 2) if rates else None,
        "achievement_stats": descriptive_stats(rates),
        "bands": dict(bands),
        "summaries": summaries,
    }


def regional_comparison(
    projects: list[dict[str, Any]],
    indicators: list[dict[str, Any]],
    observations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Group indicators by project region and aggregate achievement."""
    by_region: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for indicator in indicators:
        project = next((p for p in projects if p.get("id") == indicator.get("project_id")), None)
        region = (project or {}).get("region") or "Non précisée"
        by_region[region].append(indicator)

    rows: list[dict[str, Any]] = []
    for region, items in sorted(by_region.items()):
        rates = [
            r for r in (
                summarize_indicator(
                    i,
                    [o for o in observations if o.get("indicator_id") == i.get("id")],
                )["achievement_rate"]
                for i in items
            )
            if r is not None
        ]
        rows.append(
            {
                "region": region,
                "indicator_count": len(items),
                "mean_achievement_rate": round(statistics.fmean(rates), 2) if rates else None,
                "achievement_stats": descriptive_stats(rates),
            }
        )
    return rows
