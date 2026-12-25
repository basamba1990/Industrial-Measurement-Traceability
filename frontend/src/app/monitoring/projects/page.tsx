"use client";

import { useCallback, useState } from "react";
import { FolderKanban } from "lucide-react";
import { MonitoringShell } from "@/components/monitoring-shell";
import { StatusPill } from "@/components/ui";
import {
  createMonitoringProject,
  listMonitoringProjects,
  loadStoredSession,
  type MonitoringProject,
} from "@/lib/imt-api";

const STATUS_LABELS: Record<string, string> = {
  draft: "Brouillon",
  active: "Actif",
  suspended: "Suspendu",
  completed: "Terminé",
  closed: "Clôturé",
};

export default function MonitoringProjectsPage() {
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [region, setRegion] = useState("");
  const [status, setStatus] = useState("active");
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const handleCreate = useCallback(
    async (event: React.FormEvent) => {
      event.preventDefault();
      const session = loadStoredSession();
      if (!session || !name.trim()) return;
      setSaving(true);
      setMessage(null);
      try {
        await createMonitoringProject(session.accessToken, {
          code: code.trim() || undefined,
          name: name.trim(),
          region: region.trim() || undefined,
          status,
        });
        setMessage("Projet créé dans votre organisation.");
        setCode("");
        setName("");
        setRegion("");
        window.location.reload();
      } catch {
        setMessage("Création impossible : vérifiez le code (unique par organisation) et le nom.");
      } finally {
        setSaving(false);
      }
    },
    [code, name, region, status],
  );

  return (
    <MonitoringShell<MonitoringProject[]>
      title="Projets de recherche"
      description="Code, nom, région, période et statut des projets suivis par votre organisation."
      loader={listMonitoringProjects}
    >
      {(projects) => (
        <>
          <section className="card card-pad">
            <div className="card-heading">
              <div>
                <h2 className="card-title">Créer un projet</h2>
                <p className="card-subtitle">Le projet sera rattaché à votre organisation résolue côté serveur.</p>
              </div>
              <span className="metric-icon"><FolderKanban size={15} strokeWidth={1.8} /></span>
            </div>
            <form onSubmit={handleCreate} style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit,minmax(170px,1fr))", alignItems: "end" }}>
              <label>
                <span className="field-label">Code du projet</span>
                <input className="search-input" value={code} onChange={(e) => setCode(e.target.value)} placeholder="EX : AGRO-2026-01" />
              </label>
              <label>
                <span className="field-label">Nom du projet</span>
                <input className="search-input" value={name} onChange={(e) => setName(e.target.value)} required placeholder="Nom du projet de recherche" />
              </label>
              <label>
                <span className="field-label">Région</span>
                <input className="search-input" value={region} onChange={(e) => setRegion(e.target.value)} placeholder="Région d’intervention" />
              </label>
              <label>
                <span className="field-label">Statut</span>
                <select className="select-input" value={status} onChange={(e) => setStatus(e.target.value)}>
                  {Object.entries(STATUS_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>{label}</option>
                  ))}
                </select>
              </label>
              <button type="submit" className="button primary" disabled={saving}>
                {saving ? "Création…" : "Créer le projet"}
              </button>
            </form>
            {message ? <p className="section-note" role="status" style={{ marginTop: 10 }}>{message}</p> : null}
          </section>

          <section className="card card-pad section-block">
            <div className="card-heading">
              <div>
                <h2 className="card-title">Projets de votre organisation</h2>
                <p className="card-subtitle">{projects.length} projet(s) — les projets d’autres organisations ne sont jamais affichés.</p>
              </div>
            </div>
            {projects.length === 0 ? (
              <p className="section-note">Aucun projet. Créez-en un ci-dessus ou chargez la démonstration fictive depuis la vue d’ensemble.</p>
            ) : (
              <div className="data-table-wrap">
                <table className="data-table">
                  <thead><tr><th>Code</th><th>Nom</th><th>Région</th><th>Statut</th><th>Type</th></tr></thead>
                  <tbody>
                    {projects.map((project) => (
                      <tr key={project.id}>
                        <td className="table-id">{project.code ?? "—"}</td>
                        <td><span className="table-primary">{project.name}</span>{project.description ? <span className="table-secondary">{project.description}</span> : null}</td>
                        <td>{project.region ?? "—"}</td>
                        <td><StatusPill tone={project.status === "active" ? "green" : project.status === "completed" ? "blue" : "gray"}>{STATUS_LABELS[project.status] ?? project.status}</StatusPill></td>
                        <td>{project.is_demo ? <StatusPill tone="amber">Démo fictive</StatusPill> : <StatusPill tone="outline">Réel</StatusPill>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </MonitoringShell>
  );
}
