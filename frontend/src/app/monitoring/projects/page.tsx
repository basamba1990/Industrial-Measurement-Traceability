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
  planned: "Planifié",
  active: "Actif",
  suspended: "Suspendu",
  completed: "Terminé",
};

export default function MonitoringProjectsPage() {
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [region, setRegion] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [manager, setManager] = useState("");
  const [status, setStatus] = useState("planned");
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const handleCreate = useCallback(async (event: React.FormEvent) => {
    event.preventDefault();
    const session = loadStoredSession();
    if (!session || !name.trim()) return;
    setSaving(true);
    setMessage(null);
    try {
      await createMonitoringProject(session.accessToken, {
        code: code.trim() || undefined,
        name: name.trim(),
        description: description.trim() || undefined,
        region: region.trim() || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        manager: manager.trim() || undefined,
        status,
      });
      setMessage("Projet enregistré dans votre organisation.");
      window.location.reload();
    } catch {
      setMessage("Enregistrement impossible : vérifiez le code, les dates et le nom du projet.");
    } finally {
      setSaving(false);
    }
  }, [code, name, description, region, startDate, endDate, manager, status]);

  return (
    <MonitoringShell<MonitoringProject[]>
      title="Projets de recherche"
      description="Code, description, région, dates, responsable et statut des projets suivis par votre organisation."
      loader={listMonitoringProjects}
    >
      {(projects) => (
        <>
          <section className="card card-pad">
            <div className="card-heading">
              <div>
                <h2 className="card-title">Créer un projet</h2>
                <p className="card-subtitle">Enregistrement authentifié et rattaché à votre organisation côté serveur.</p>
              </div>
              <span className="metric-icon"><FolderKanban size={15} strokeWidth={1.8} /></span>
            </div>
            <form onSubmit={handleCreate} style={{ display: "grid", gap: 12, gridTemplateColumns: "repeat(auto-fit,minmax(190px,1fr))", alignItems: "end" }}>
              <label><span className="field-label">Code du projet</span><input className="search-input" value={code} onChange={(e) => setCode(e.target.value)} placeholder="EX : RIZ-2026-01" /></label>
              <label><span className="field-label">Nom du projet</span><input className="search-input" value={name} onChange={(e) => setName(e.target.value)} required placeholder="Nom du projet de recherche" /></label>
              <label><span className="field-label">Région</span><input className="search-input" value={region} onChange={(e) => setRegion(e.target.value)} placeholder="Région d’intervention" /></label>
              <label><span className="field-label">Responsable</span><input className="search-input" value={manager} onChange={(e) => setManager(e.target.value)} placeholder="Responsable du projet" /></label>
              <label><span className="field-label">Date de début</span><input className="search-input" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} /></label>
              <label><span className="field-label">Date de fin</span><input className="search-input" type="date" value={endDate} min={startDate || undefined} onChange={(e) => setEndDate(e.target.value)} /></label>
              <label><span className="field-label">Statut</span><select className="select-input" value={status} onChange={(e) => setStatus(e.target.value)}>{Object.entries(STATUS_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
              <label style={{ gridColumn: "1 / -1" }}><span className="field-label">Description</span><textarea className="search-input" value={description} onChange={(e) => setDescription(e.target.value)} rows={3} placeholder="Objectif et portée du projet" /></label>
              <button type="submit" className="button primary" disabled={saving}>{saving ? "Enregistrement…" : "Créer le projet"}</button>
            </form>
            {message ? <p className="section-note" role="status" style={{ marginTop: 10 }}>{message}</p> : null}
          </section>

          <section className="card card-pad section-block">
            <div className="card-heading"><div><h2 className="card-title">Projets de votre organisation</h2><p className="card-subtitle">{projects.length} projet(s) — les projets d’autres organisations ne sont jamais affichés.</p></div></div>
            {projects.length === 0 ? <p className="section-note">Aucun projet. Créez-en un ci-dessus ou chargez le jeu de démonstration fictif depuis la vue d’ensemble.</p> : (
              <div className="data-table-wrap"><table className="data-table">
                <thead><tr><th>Code</th><th>Nom et description</th><th>Région</th><th>Dates</th><th>Responsable</th><th>Statut</th><th>Type</th></tr></thead>
                <tbody>{projects.map((project) => <tr key={project.id}>
                  <td className="table-id">{project.code ?? "—"}</td>
                  <td><span className="table-primary">{project.name}</span>{project.description ? <span className="table-secondary">{project.description}</span> : null}</td>
                  <td>{project.region ?? "—"}</td>
                  <td>{project.start_date ?? "—"} → {project.end_date ?? "—"}</td>
                  <td>{project.manager ?? "—"}</td>
                  <td><StatusPill tone={project.status === "active" ? "green" : project.status === "completed" ? "blue" : "gray"}>{STATUS_LABELS[project.status] ?? project.status}</StatusPill></td>
                  <td>{project.is_demo ? <StatusPill tone="amber">Démo fictive</StatusPill> : <StatusPill tone="outline">Organisation</StatusPill>}</td>
                </tr>)}</tbody>
              </table></div>
            )}
          </section>
        </>
      )}
    </MonitoringShell>
  );
}
