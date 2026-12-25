"use client";

import { useState } from "react";
import { MonitoringShell, bandLabel, bandTone, formatNumber } from "@/components/monitoring-shell";
import { StatusPill } from "@/components/ui";
import { listMonitoringIndicators, type MonitoringIndicatorSummary } from "@/lib/imt-api";

export default function MonitoringIndicatorsPage() {
  const [query, setQuery] = useState("");
  const [band, setBand] = useState("all");

  return (
    <MonitoringShell<MonitoringIndicatorSummary[]>
      title="Indicateurs"
      description="Valeurs cible et réalisées, taux d’atteinte, écarts et évolution temporelle par période."
      loader={listMonitoringIndicators}
    >
      {(indicators) => {
        const filtered = indicators.filter((indicator) => {
          const matchesQuery =
            !query ||
            indicator.name.toLowerCase().includes(query.toLowerCase()) ||
            (indicator.period ?? "").toLowerCase().includes(query.toLowerCase());
          const matchesBand = band === "all" || indicator.achievement_band === band;
          return matchesQuery && matchesBand;
        });
        const series = indicators
          .filter((i) => i.achievement_rate !== null)
          .sort((a, b) => (a.period ?? "").localeCompare(b.period ?? ""));
        return (
          <>
            <div className="filter-bar">
              <label className="search-field">
                <input
                  className="search-input"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Rechercher un indicateur ou une période…"
                  aria-label="Rechercher un indicateur"
                />
              </label>
              <select className="select-input" value={band} onChange={(e) => setBand(e.target.value)} aria-label="Filtrer par état d’atteinte">
                <option value="all">Tous les états</option>
                <option value="reached">Atteint</option>
                <option value="on_track">En bonne voie</option>
                <option value="at_risk">À risque</option>
                <option value="critical">Critique</option>
                <option value="unknown">Inconnu</option>
              </select>
              <span className="filter-count">{filtered.length} indicateur(s)</span>
            </div>

            <section className="card card-pad">
              <div className="card-heading">
                <div>
                  <h2 className="card-title">Indicateurs de votre organisation</h2>
                  <p className="card-subtitle">Le taux d’atteinte est calculé côté serveur (réalisé ÷ cible).</p>
                </div>
              </div>
              {filtered.length === 0 ? (
                <p className="section-note">Aucun indicateur ne correspond aux filtres.</p>
              ) : (
                <div className="data-table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr><th>Indicateur</th><th>Période</th><th>Unité</th><th>Cible</th><th>Réalisé</th><th>Écart</th><th>Atteinte</th><th>État</th><th>Observations</th></tr>
                    </thead>
                    <tbody>
                      {filtered.map((indicator) => (
                        <tr key={indicator.indicator_id}>
                          <td><span className="table-primary">{indicator.name}</span></td>
                          <td>{indicator.period ?? "—"}</td>
                          <td>{indicator.unit ?? "—"}</td>
                          <td>{formatNumber(indicator.target_value)}</td>
                          <td>{formatNumber(indicator.actual_value)}</td>
                          <td>{indicator.gap === null ? "—" : formatNumber(indicator.gap)}</td>
                          <td>{indicator.achievement_rate === null ? "—" : `${formatNumber(indicator.achievement_rate)} %`}</td>
                          <td><StatusPill tone={bandTone(indicator.achievement_band)}>{bandLabel(indicator.achievement_band)}</StatusPill></td>
                          <td>{indicator.observation_count}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="card card-pad section-block">
              <div className="card-heading">
                <div>
                  <h2 className="card-title">Évolution temporelle des taux d’atteinte</h2>
                  <p className="card-subtitle">Triée par période ; les indicateurs sans taux calculable sont exclus.</p>
                </div>
              </div>
              {series.length === 0 ? (
                <p className="section-note">Aucune série temporelle disponible.</p>
              ) : (
                <div className="timeline">
                  {series.map((indicator) => (
                    <div className="timeline-item" key={`series-${indicator.indicator_id}`}>
                      <div className="timeline-rail"><span className="timeline-dot" /></div>
                      <div className="timeline-body">
                        <div className="timeline-title"><strong>{indicator.period ?? "Sans période"} — {indicator.name}</strong></div>
                        <div className="timeline-meta">
                          Atteinte : {formatNumber(indicator.achievement_rate)} % · Cible {formatNumber(indicator.target_value)} · Réalisé {formatNumber(indicator.actual_value)}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </>
        );
      }}
    </MonitoringShell>
  );
}
