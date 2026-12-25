"use client";

import { useCallback, useState } from "react";
import { MonitoringShell, bandLabel, bandTone, formatNumber } from "@/components/monitoring-shell";
import { StatusPill } from "@/components/ui";
import {
  createMonitoringIndicator,
  listMonitoringDataSources,
  listMonitoringIndicators,
  listMonitoringProjects,
  loadStoredSession,
  type MonitoringDataSource,
  type MonitoringIndicatorSummary,
  type MonitoringProject,
} from "@/lib/imt-api";

type IndicatorPageData = { indicators: MonitoringIndicatorSummary[]; projects: MonitoringProject[]; sources: MonitoringDataSource[] };

export default function MonitoringIndicatorsPage() {
  const [query, setQuery] = useState("");
  const [band, setBand] = useState("all");
  const [projectId, setProjectId] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("");
  const [unit, setUnit] = useState("");
  const [target, setTarget] = useState("");
  const [period, setPeriod] = useState("");
  const [periodicity, setPeriodicity] = useState("");
  const [method, setMethod] = useState("");
  const [dataSourceId, setDataSourceId] = useState("");
  const [direction, setDirection] = useState<"higher" | "lower_is_better">("higher");
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const handleCreate = useCallback(async (event: React.FormEvent) => {
    event.preventDefault();
    const session = loadStoredSession();
    if (!session || !projectId || !name.trim()) return;
    setSaving(true);
    setMessage(null);
    try {
      await createMonitoringIndicator(session.accessToken, {
        project_id: projectId,
        name: name.trim(),
        description: description.trim() || undefined,
        category: category.trim() || undefined,
        unit: unit.trim() || undefined,
        target_value: target === "" ? null : Number(target),
        period: period.trim() || undefined,
        periodicity: periodicity.trim() || undefined,
        method: method.trim() || undefined,
        data_source_id: dataSourceId || undefined,
        direction,
      });
      setMessage("Indicateur enregistré.");
      window.location.reload();
    } catch {
      setMessage("Enregistrement impossible : vérifiez le projet, le nom et la cible numérique.");
    } finally {
      setSaving(false);
    }
  }, [projectId, name, description, category, unit, target, period, periodicity, method, dataSourceId, direction]);

  const loadIndicatorsPage = useCallback(async (token: string): Promise<IndicatorPageData> => {
    const [indicators, projects, sources] = await Promise.all([
      listMonitoringIndicators(token), listMonitoringProjects(token), listMonitoringDataSources(token),
    ]);
    return { indicators, projects, sources };
  }, []);

  return (
    <MonitoringShell<IndicatorPageData>
      title="Indicateurs"
      description="Définissez des indicateurs par projet, puis suivez cible, observations, méthode, source et sens de performance."
      loader={loadIndicatorsPage}
    >
      {({ indicators, projects, sources }) => {
        const filtered = indicators.filter((indicator) => {
          const matchesQuery = !query || indicator.name.toLowerCase().includes(query.toLowerCase()) || (indicator.period ?? "").toLowerCase().includes(query.toLowerCase());
          const matchesBand = band === "all" || indicator.achievement_band === band;
          const matchesProject = !projectId || indicator.project_id === projectId;
          return matchesQuery && matchesBand && matchesProject;
        });
        const series = filtered.filter((i) => i.achievement_rate !== null).sort((a, b) => (a.period ?? "").localeCompare(b.period ?? ""));
        return (
          <>
            <section className="card card-pad">
              <div className="card-heading"><div><h2 className="card-title">Créer un indicateur</h2><p className="card-subtitle">Les valeurs cibles sont non négatives; les observations sont saisies séparément dans Données de suivi.</p></div></div>
              {projects.length === 0 ? <p className="section-note">Créez d’abord un projet dans <a className="inline-link" href="/monitoring/projects">Projets de recherche</a>.</p> : (
                <form onSubmit={handleCreate} style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit,minmax(190px,1fr))", alignItems: "end" }}>
                  <label><span className="field-label">Projet</span><select className="select-input" required value={projectId} onChange={(e) => setProjectId(e.target.value)}><option value="">Choisir un projet</option>{projects.map((p) => <option key={p.id} value={p.id}>{p.code ? `${p.code} — ` : ""}{p.name}</option>)}</select></label>
                  <label><span className="field-label">Nom</span><input className="search-input" required value={name} onChange={(e) => setName(e.target.value)} /></label>
                  <label><span className="field-label">Catégorie</span><input className="search-input" value={category} onChange={(e) => setCategory(e.target.value)} placeholder="Production, formation…" /></label>
                  <label><span className="field-label">Unité</span><input className="search-input" value={unit} onChange={(e) => setUnit(e.target.value)} placeholder="personnes, %, ha…" /></label>
                  <label><span className="field-label">Valeur cible</span><input className="search-input" type="number" min="0" step="any" value={target} onChange={(e) => setTarget(e.target.value)} /></label>
                  <label><span className="field-label">Période</span><input className="search-input" value={period} onChange={(e) => setPeriod(e.target.value)} placeholder="2026-S1" /></label>
                  <label><span className="field-label">Périodicité</span><input className="search-input" value={periodicity} onChange={(e) => setPeriodicity(e.target.value)} placeholder="Mensuelle, trimestrielle…" /></label>
                  <label><span className="field-label">Source de vérification</span><select className="select-input" value={dataSourceId} onChange={(e) => setDataSourceId(e.target.value)}><option value="">Non précisée</option>{sources.map((source) => <option key={source.id} value={source.id}>{source.name}</option>)}</select></label>
                  <label><span className="field-label">Sens de performance</span><select className="select-input" value={direction} onChange={(e) => setDirection(e.target.value as "higher" | "lower_is_better")}><option value="higher">Plus élevé = mieux</option><option value="lower_is_better">Plus faible = mieux</option></select></label>
                  <label><span className="field-label">Méthode de calcul / mesure</span><input className="search-input" value={method} onChange={(e) => setMethod(e.target.value)} /></label>
                  <label style={{ gridColumn: "1 / -1" }}><span className="field-label">Description</span><textarea className="search-input" rows={2} value={description} onChange={(e) => setDescription(e.target.value)} /></label>
                  <button type="submit" className="button primary" disabled={saving}>{saving ? "Enregistrement…" : "Créer l’indicateur"}</button>
                </form>
              )}
              {message ? <p className="section-note" role="status" style={{ marginTop: 10 }}>{message}</p> : null}
            </section>

            <div className="filter-bar section-block">
              <label className="search-field"><input className="search-input" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Rechercher un indicateur ou une période…" aria-label="Rechercher un indicateur" /></label>
              <select className="select-input" value={projectId} onChange={(e) => setProjectId(e.target.value)} aria-label="Filtrer par projet"><option value="">Tous les projets</option>{projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
              <select className="select-input" value={band} onChange={(e) => setBand(e.target.value)} aria-label="Filtrer par état d’atteinte"><option value="all">Tous les états</option><option value="reached">Atteint</option><option value="on_track">En bonne voie</option><option value="at_risk">À risque</option><option value="critical">Critique</option><option value="unknown">Inconnu</option></select>
              <span className="filter-count">{filtered.length} indicateur(s)</span>
            </div>

            <section className="card card-pad">
              <div className="card-heading"><div><h2 className="card-title">Indicateurs de votre organisation</h2><p className="card-subtitle">Le taux d’atteinte est calculé par le serveur en tenant compte du sens de performance.</p></div></div>
              {filtered.length === 0 ? <p className="section-note">Aucun indicateur ne correspond aux filtres.</p> : (
                <div className="data-table-wrap"><table className="data-table"><thead><tr><th>Indicateur</th><th>Période</th><th>Unité</th><th>Cible</th><th>Réalisé</th><th>Écart</th><th>Atteinte</th><th>État</th><th>Observations</th></tr></thead>
                  <tbody>{filtered.map((indicator) => <tr key={indicator.indicator_id}><td><span className="table-primary">{indicator.name}</span>{indicator.category ? <span className="table-secondary">{indicator.category}</span> : null}</td><td>{indicator.period ?? "—"}</td><td>{indicator.unit ?? "—"}</td><td>{formatNumber(indicator.target_value)}</td><td>{formatNumber(indicator.actual_value)}</td><td>{indicator.gap === null ? "—" : formatNumber(indicator.gap)}</td><td>{indicator.achievement_rate === null ? "—" : `${formatNumber(indicator.achievement_rate)} %`}</td><td><StatusPill tone={bandTone(indicator.achievement_band)}>{bandLabel(indicator.achievement_band)}</StatusPill></td><td>{indicator.observation_count}</td></tr>)}</tbody>
                </table></div>
              )}
            </section>

            <section className="card card-pad section-block"><div className="card-heading"><div><h2 className="card-title">Évolution temporelle des taux d’atteinte</h2><p className="card-subtitle">Triée par période; les indicateurs sans taux calculable sont exclus.</p></div></div>
              {series.length === 0 ? <p className="section-note">Aucune série temporelle disponible.</p> : <div className="timeline">{series.map((indicator) => <div className="timeline-item" key={`series-${indicator.indicator_id}`}><div className="timeline-rail"><span className="timeline-dot" /></div><div className="timeline-body"><div className="timeline-title"><strong>{indicator.period ?? "Sans période"} — {indicator.name}</strong></div><div className="timeline-meta">Atteinte : {formatNumber(indicator.achievement_rate)} % · Cible {formatNumber(indicator.target_value)} · Réalisé {formatNumber(indicator.actual_value)}</div></div></div>)}</div>}
            </section>
          </>
        );
      }}
    </MonitoringShell>
  );
}
