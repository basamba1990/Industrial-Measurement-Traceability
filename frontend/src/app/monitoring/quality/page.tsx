"use client";

import { MonitoringShell } from "@/components/monitoring-shell";
import { StatusPill } from "@/components/ui";
import { getMonitoringQuality, type MonitoringQualityIssue } from "@/lib/imt-api";

const CODE_LABELS: Record<string, string> = {
  missing_value: "Valeur manquante",
  duplicate_observation: "Observation en doublon",
  invalid_format: "Erreur de format",
  inconsistent_value: "Valeur incohérente",
  achievement_over_100: "Atteinte supérieure à 100 %",
};

const ENTITY_LABELS: Record<string, string> = {
  project: "Projet",
  indicator: "Indicateur",
  observation: "Observation",
  data_source: "Source de données",
};

export default function MonitoringQualityPage() {
  return (
    <MonitoringShell<{ issue_count: number; issues: MonitoringQualityIssue[] }>
      title="Qualité des données"
      description="Valeurs manquantes, doublons, erreurs de format et incohérences détectés automatiquement sur les données de votre organisation."
      loader={getMonitoringQuality}
    >
      {(quality) => (
        <section className="card card-pad">
          <div className="card-heading">
            <div>
              <h2 className="card-title">Journal des anomalies</h2>
              <p className="card-subtitle">
                {quality.issue_count} anomalie(s) détectée(s) à la volée par le backend. Les anomalies
                de démonstration sont volontaires et servent à illustrer la détection.
              </p>
            </div>
          </div>
          {quality.issues.length === 0 ? (
            <p className="section-note">Aucune anomalie détectée pour votre organisation.</p>
          ) : (
            <div className="data-table-wrap">
              <table className="data-table">
                <thead><tr><th>Code</th><th>Entité</th><th>Détail</th><th>Sévérité</th><th>Statut</th></tr></thead>
                <tbody>
                  {quality.issues.map((issue, index) => (
                    <tr key={`${issue.code}-${issue.entity_id ?? "none"}-${index}`}>
                      <td><StatusPill tone={issue.severity === "error" ? "red" : "amber"}>{CODE_LABELS[issue.code] ?? issue.code}</StatusPill></td>
                      <td>{ENTITY_LABELS[issue.entity_type] ?? issue.entity_type}</td>
                      <td>{issue.detail}</td>
                      <td>{issue.severity}</td>
                      <td><StatusPill tone="outline">{issue.status}</StatusPill></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </MonitoringShell>
  );
}
