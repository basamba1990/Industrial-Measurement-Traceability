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
from collections import Counter, defaultdict
from typing import Any

PROJECT_STATUSES = ("draft", "active", "suspended", "completed", "closed")
ISSUE_CODES = (
    "missing_value",
    "duplicate_observation",
    "invalid_format",
    "inconsistent_value",
    "achievement_over_100",
)


def achievement_rate(target: float | None, actual: float | None) -> float | None:
    """Return actual/target as a percentage, or None when not computable."""
    if target is None or actual is None:
        return None
    if target == 0:
        return None
    return round(actual / target * 100.0, 2)


def gap(target: float | None, actual: float | None) -> float | None:
    """Return actual - target, or None when either side is missing."""
    if target is None or actual is None:
        return None
    return round(actual - target, 4)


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
    rate = achievement_rate(target, actual)
    return {
        "indicator_id": indicator.get("id"),
        "project_id": indicator.get("project_id"),
        "name": indicator.get("name"),
        "unit": indicator.get("unit"),
        "period": indicator.get("period"),
        "target_value": target,
        "actual_value": actual,
        "gap": gap(target, actual),
        "achievement_rate": rate,
        "achievement_band": achievement_band(rate),
        "observation_count": len(observations),
        "regions_covered": sorted({o.get("region") for o in observations if o.get("region")}),
    }


def descriptive_stats(values: list[float]) -> dict[str, Any]:
    """Descriptive statistics for a numeric series (empty-safe)."""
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

    def add(code: str, entity: str, entity_id: Any, detail: str, severity: str = "warning") -> None:
        issues.append(
            {
                "code": code,
                "entity_type": entity,
                "entity_id": str(entity_id) if entity_id is not None else None,
                "detail": detail,
                "severity": severity,
                "status": "open",
            }
        )

    indicator_ids = {i.get("id") for i in indicators}
    source_ids = {s.get("id") for s in data_sources}

    for indicator in indicators:
        if indicator.get("target_value") is None or indicator.get("actual_value") is None:
            add("missing_value", "indicator", indicator.get("id"),
                "Valeur cible ou valeur réalisée manquante.")
        rate = achievement_rate(indicator.get("target_value"), indicator.get("actual_value"))
        if rate is not None and rate > 100:
            add("achievement_over_100", "indicator", indicator.get("id"),
                f"Taux d'atteinte supérieur à 100 % ({rate} %).")

    seen_keys: Counter[tuple[Any, ...]] = Counter()
    for obs in observations:
        if obs.get("value") is None:
            add("missing_value", "observation", obs.get("id"),
                "Observation sans valeur numérique.")
        if obs.get("indicator_id") not in indicator_ids:
            add("inconsistent_value", "observation", obs.get("id"),
                "Observation rattachée à un indicateur inconnu.", severity="error")
        if obs.get("source_id") is not None and obs.get("source_id") not in source_ids:
            add("inconsistent_value", "observation", obs.get("id"),
                "Observation rattachée à une source de données inconnue.", severity="error")
        seen_keys[(obs.get("indicator_id"), obs.get("period"), obs.get("region"))] += 1

    for (indicator_id, period, region), count in seen_keys.items():
        if count > 1:
            add("duplicate_observation", "indicator", indicator_id,
                f"{count} observations pour la période {period!r} et la région {region!r}.")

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
            r for r in (achievement_rate(i.get("target_value"), i.get("actual_value")) for i in items)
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
