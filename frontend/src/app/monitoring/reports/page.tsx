"use client";

import { useCallback, useState } from "react";
import { Download, FileText } from "lucide-react";
import { MonitoringShell, formatNumber } from "@/components/monitoring-shell";
import { StatusPill } from "@/components/ui";
import {
  getMonitoringOverview,
  loadStoredSession,
  monitoringExportUrl,
  type MonitoringOverview,
} from "@/lib/imt-api";

const EXPORTS: Array<{ kind: string; label: string; description: string }> = [
  { kind: "projects", label: "Projets", description: "Code, nom, région, statut et type (réel/démo)." },
  { kind: "indicators", label: "Indicateurs", description: "Cible, réalisé, écart et taux d’atteinte calculés." },
  { kind: "observations", label: "Observations", description: "Valeurs périodiques par indicateur et région." },
  { kind: "data_sources", label: "Sources de données", description: "Méthodes de collecte documentées." },
  { kind: "quality_issues", label: "Anomalies qualité", description: "Journal des anomalies persistées pour votre organisation." },
];

export default function MonitoringReportsPage() {
  const [downloading, setDownloading] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const handleDownload = useCallback(async (kind: string) => {
    const session = loadStoredSession();
    if (!session) return;
    setDownloading(kind);
    setMessage(null);
    try {
      const response = await fetch(monitoringExportUrl(kind), {
        headers: { Authorization: `Bearer ${session.accessToken}` },
      });
      if (!response.ok) throw new Error("Export refusé");
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `monitoring_${kind}.csv`;
      anchor.click();
      URL.revokeObjectURL(url);
      setMessage(`Export ${kind} téléchargé.`);
    } catch {
      setMessage("Export impossible : vérifiez la session et réessayez.");
    } finally {
      setDownloading(null);
    }
  }, []);

  return (
    <MonitoringShell<MonitoringOverview>
      title="Rapports & exports"
      description="Export CSV des données de votre organisation et résumé des indicateurs. Les exports Excel et PDF sont générés côté serveur dans une étape ultérieure."
      loader={getMonitoringOverview}
    >
      {(data) => (
        <>
          <section className="card card-pad">
            <div className="card-heading">
              <div>
                <h2 className="card-title">Résumé des indicateurs</h2>
                <p className="card-subtitle">
                  {data.project_count} projet(s) · {data.indicator_count} indicateur(s) · atteinte moyenne{" "}
                  {data.mean_achievement_rate === null ? "—" : `${formatNumber(data.mean_achievement_rate)} %`}
                </p>
              </div>
              <span className="metric-icon"><FileText size={15} strokeWidth={1.8} /></span>
            </div>
            <div className="status-grid">
              {EXPORTS.map((item) => (
                <div className="status-tile" key={item.kind}>
                  <div className="status-tile-title">{item.label}</div>
                  <div className="status-tile-value">
                    <button
                      type="button"
                      className="button"
                      onClick={() => void handleDownload(item.kind)}
                      disabled={downloading === item.kind}
                    >
                      <Download size={14} /> {downloading === item.kind ? "Export…" : "Exporter CSV"}
                    </button>
                  </div>
                  <div className="status-tile-note">{item.description}</div>
                </div>
              ))}
              <div className="status-tile">
                <div className="status-tile-title">Excel (.xlsx) / PDF</div>
                <div className="status-tile-value"><StatusPill tone="amber">Étape ultérieure</StatusPill></div>
                <div className="status-tile-note">Non implémenté : aucun faux export n’est proposé.</div>
              </div>
            </div>
            {message ? <p className="section-note" role="status" style={{ marginTop: 12 }}>{message}</p> : null}
          </section>
        </>
      )}
    </MonitoringShell>
  );
}
