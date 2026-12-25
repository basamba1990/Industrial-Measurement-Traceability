"use client";

import { MonitoringShell } from "@/components/monitoring-shell";
import { StatusPill } from "@/components/ui";
import { listMonitoringProjects } from "@/lib/imt-api";

interface MonitoringDataRow {
  id: string;
  indicator_id?: string;
  period?: string | null;
  region?: string | null;
  value?: number | null;
  notes?: string | null;
  is_demo?: boolean;
}

/**
 * The data page reads projects (always available) and explains where the
 * observation-level endpoints plug in; observations themselves are listed
 * through the indicators summary counts to keep this page read-only.
 */
export default function MonitoringDataPage() {
  return (
    <MonitoringShell<MonitoringDataRow[]>
      title="Données de suivi"
      description="Observations périodiques et sources de données des indicateurs, distinctes des mesures métrologiques d’IMT."
      loader={async (accessToken) => {
        const projects = await listMonitoringProjects(accessToken);
        return projects.map((project) => ({
          id: project.id,
          region: project.region,
          notes: project.description,
          is_demo: project.is_demo,
        }));
      }}
    >
      {(rows) => (
        <section className="card card-pad">
          <div className="card-heading">
            <div>
              <h2 className="card-title">Couverture par projet</h2>
              <p className="card-subtitle">
                Les observations détaillées (valeur, période, région, source) sont exposées par
                l’API <code>/api/v1/monitoring/observations</code> et comptabilisées sur la page Indicateurs.
              </p>
            </div>
          </div>
          {rows.length === 0 ? (
            <p className="section-note">Aucun projet : chargez la démonstration fictive pour voir des données de suivi.</p>
          ) : (
            <div className="data-table-wrap">
              <table className="data-table">
                <thead><tr><th>Projet</th><th>Région</th><th>Description</th><th>Type</th></tr></thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.id}>
                      <td className="table-id">{row.id}</td>
                      <td>{row.region ?? "—"}</td>
                      <td>{row.notes ?? "—"}</td>
                      <td>{row.is_demo ? <StatusPill tone="amber">Démo fictive</StatusPill> : <StatusPill tone="outline">Réel</StatusPill>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="section-note" style={{ marginTop: 12 }}>
            Valeurs numériques suivies : voir la page <a className="inline-link" href="/monitoring/indicators">Indicateurs</a> pour les cibles, réalisations et taux d’atteinte.
          </p>
        </section>
      )}
    </MonitoringShell>
  );
}
