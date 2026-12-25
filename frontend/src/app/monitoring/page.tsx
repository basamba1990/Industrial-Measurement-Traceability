"use client";

import { useCallback, useState } from "react";
import Link from "next/link";
import { ClipboardList, Database, FolderKanban, Sparkles, Target } from "lucide-react";
import { MonitoringShell, bandLabel, bandTone, formatNumber } from "@/components/monitoring-shell";
import { StatusPill } from "@/components/ui";
import {
  getMonitoringOverview,
  listMonitoringIndicators,
  listMonitoringProjects,
  loadStoredSession,
  seedMonitoringDemo,
  type MonitoringOverview,
  type MonitoringProject,
} from "@/lib/imt-api";

type DashboardPayload = { overview: MonitoringOverview; allProjects: MonitoringProject[]; periods: string[] };

export default function MonitoringPage() {
  const [seedMessage, setSeedMessage] = useState<string | null>(null);
  const [seeding, setSeeding] = useState(false);
  const [projectId, setProjectId] = useState("");
  const [region, setRegion] = useState("");
  const [period, setPeriod] = useState("");

  const loadDashboard = useCallback(async (token: string): Promise<DashboardPayload> => {
    const [overview, allProjects, allIndicators] = await Promise.all([
      getMonitoringOverview(token, { project_id: projectId || undefined, region: region || undefined, period: period || undefined }),
      listMonitoringProjects(token),
      listMonitoringIndicators(token),
    ]);
    return { overview, allProjects, periods: [...new Set(allIndicators.map((item) => item.period).filter((item): item is string => Boolean(item)))].sort() };
  }, [projectId, region, period]);

  const handleSeed = useCallback(async () => {
    const session = loadStoredSession();
    if (!session) return;
    setSeeding(true);
    try {
      const result = await seedMonitoringDemo(session.accessToken);
      setSeedMessage(result.seeded ? "Données de démonstration synthétiques créées pour votre organisation (codes DEMO)." : "Les données de démonstration existent déjà pour votre organisation.");
      window.location.reload();
    } catch {
      setSeedMessage("Impossible de créer les données de démonstration pour le moment.");
    } finally {
      setSeeding(false);
    }
  }, []);

  return (
    <MonitoringShell<DashboardPayload>
      title="Monitoring & Evaluation"
      description="Suivi-évaluation des projets de recherche : taux d’atteinte, écarts, comparaisons régionales et qualité des données."
      loader={loadDashboard}
      actions={<button type="button" className="button primary" onClick={handleSeed} disabled={seeding}><Sparkles size={14} /> {seeding ? "Création…" : "Charger la démo fictive"}</button>}
    >
      {({ overview: data, allProjects, periods }) => {
        const regions = [...new Set(allProjects.map((p) => p.region).filter((v): v is string => Boolean(v)))].sort();
        return (
          <>
            {seedMessage ? <p className="section-note" role="status">{seedMessage}</p> : null}
            <section className="card card-pad">
              <div className="card-heading"><div><h2 className="card-title">Filtres du tableau de bord</h2><p className="card-subtitle">Les nombres et agrégats sont recalculés à partir des données persistées de l’organisation.</p></div></div>
              <div className="filter-bar">
                <select className="select-input" value={projectId} onChange={(e) => setProjectId(e.target.value)} aria-label="Filtrer le dashboard par projet"><option value="">Tous les projets</option>{allProjects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
                <select className="select-input" value={region} onChange={(e) => setRegion(e.target.value)} aria-label="Filtrer le dashboard par région"><option value="">Toutes les régions</option>{regions.map((r) => <option key={r} value={r}>{r}</option>)}</select>
                <select className="select-input" value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="Filtrer le dashboard par période"><option value="">Toutes les périodes</option>{periods.map((p) => <option key={p} value={p}>{p}</option>)}</select>
              </div>
            </section>
            <div className="metric-grid section-block">
              <article className="card metric-card"><div className="metric-head"><span>Projets suivis</span><span className="metric-icon"><FolderKanban size={15} strokeWidth={1.8} /></span></div><div className="metric-value">{data.project_count}</div><div className="metric-foot">Organisation résolue côté serveur</div></article>
              <article className="card metric-card"><div className="metric-head"><span>Indicateurs</span><span className="metric-icon"><Target size={15} strokeWidth={1.8} /></span></div><div className="metric-value">{data.indicator_count}</div><div className="metric-foot">{data.observation_count} observations · {data.data_source_count} sources</div></article>
              <article className="card metric-card"><div className="metric-head"><span>Atteinte moyenne</span><span className="metric-icon"><ClipboardList size={15} strokeWidth={1.8} /></span></div><div className="metric-value">{data.mean_achievement_rate === null ? "—" : `${formatNumber(data.mean_achievement_rate)} %`}</div><div className="metric-foot">Moyenne arithmétique des taux calculables (sens pris en compte)</div></article>
            </div>

            <section className="card card-pad section-block">
              <div className="card-heading"><div><h2 className="card-title">Projets et atteinte par indicateur</h2><p className="card-subtitle">Écart entre valeur cible et valeur réalisée, avec bande qualitative.</p></div><Link className="inline-link" href="/monitoring/projects">Tous les projets</Link></div>
              {data.projects.length === 0 ? <p className="section-note">Aucun résultat avec ces filtres. Modifiez la sélection ou créez un projet.</p> : <div className="data-table-wrap"><table className="data-table"><thead><tr><th>Projet</th><th>Région</th><th>Indicateur</th><th>Cible</th><th>Réalisé</th><th>Écart</th><th>Atteinte</th><th>État</th></tr></thead><tbody>{data.projects.flatMap((project) => project.summaries.map((summary) => <tr key={`${project.project_id}-${summary.indicator_id}`}><td><span className="table-primary">{project.name}</span><span className="table-secondary">{project.code ?? ""}</span></td><td>{project.region ?? "—"}</td><td>{summary.name}</td><td>{formatNumber(summary.target_value)} {summary.unit ?? ""}</td><td>{formatNumber(summary.actual_value)}</td><td>{summary.gap === null ? "—" : formatNumber(summary.gap)}</td><td>{summary.achievement_rate === null ? "—" : `${formatNumber(summary.achievement_rate)} %`}</td><td><StatusPill tone={bandTone(summary.achievement_band)}>{bandLabel(summary.achievement_band)}</StatusPill></td></tr>))}</tbody></table></div>}
            </section>

            <section className="card card-pad section-block"><div className="card-heading"><div><h2 className="card-title">Comparaison régionale</h2><p className="card-subtitle">Taux moyens des indicateurs regroupés par région de projet et recalculés selon les filtres.</p></div><span className="metric-icon"><Database size={15} strokeWidth={1.8} /></span></div>
              {data.regional_comparison.length === 0 ? <p className="section-note">Aucune comparaison régionale disponible sans indicateur.</p> : <div className="data-table-wrap"><table className="data-table"><thead><tr><th>Région</th><th>Indicateurs</th><th>Atteinte moyenne</th></tr></thead><tbody>{data.regional_comparison.map((row) => <tr key={row.region}><td>{row.region}</td><td>{row.indicator_count}</td><td>{row.mean_achievement_rate === null ? "—" : `${formatNumber(row.mean_achievement_rate)} %`}</td></tr>)}</tbody></table></div>}
              <p className="section-note" style={{ marginTop: 12 }}>Accédez aux <Link className="inline-link" href="/monitoring/quality">contrôles qualité</Link> ou aux <Link className="inline-link" href="/monitoring/reports">rapports exportables</Link>.</p>
            </section>
          </>
        );
      }}
    </MonitoringShell>
  );
}
