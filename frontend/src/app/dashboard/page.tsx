"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Activity, AlertTriangle, ArrowRight, Gauge, Network, ShieldCheck } from "lucide-react";
import { PageHeader, PreviewNotice, SectionCard, StatusPill, UnavailableState } from "@/components/ui";
import { phase4Archive, phase4Receipt, phase4Measurement } from "@/lib/phase4-preview";
import { apiConfigured, checkBackendHealth, listImports, loadStoredSession, restoreSession, type AuthSession, type BackendHealth, type ImtImportSummary } from "@/lib/imt-api";

function stateLabel(value: BackendHealth["api"] | BackendHealth["database"] | null): string {
  if (!value) return "Vérification…";
  if (value === "not_configured") return "Non configuré";
  if (value === "available" || value === "ready") return "Disponible";
  return "Indisponible";
}

export default function DashboardPage() {
  const [health, setHealth] = useState<BackendHealth | null>(null);
  const [session, setSession] = useState<AuthSession | null>(null);
  const [imports, setImports] = useState<ImtImportSummary[] | null>(null);
  const [importsState, setImportsState] = useState<"loading" | "ready" | "error" | "signed_out">("loading");

  useEffect(() => {
    let active = true;
    void checkBackendHealth().then((result) => { if (active) setHealth(result); });
    const stored = loadStoredSession();
    if (!stored) {
      void Promise.resolve().then(() => { if (active) setImportsState("signed_out"); });
      return () => { active = false; };
    }
    void restoreSession(stored).then(async (restored) => {
      if (!active) return;
      if (!restored) { setSession(null); setImportsState("signed_out"); return; }
      setSession(restored);
      try {
        const rows = await listImports(restored.accessToken);
        if (active) { setImports(rows); setImportsState("ready"); }
      } catch { if (active) setImportsState("error"); }
    });
    return () => { active = false; };
  }, []);

  const importCount = importsState === "ready" ? String(imports?.length ?? 0) : importsState === "loading" ? "Chargement…" : "Non disponible";
  const rowsCount = importsState === "ready" && imports && imports.every((item) => item.row_count != null)
    ? String(imports.reduce((sum, item) => sum + (item.row_count ?? 0), 0))
    : "Non disponible";
  const recent = imports?.slice(0, 5) ?? [];

  return <>
    <PageHeader eyebrow="Industrial measurement traceability" title="Vue d’ensemble" description="État observé des services et espace de démonstration des preuves. Les chiffres proviennent uniquement des réponses effectivement reçues." />
    <section className="status-grid" aria-label="État des services" style={{ marginBottom: 18 }}>
      <article className="status-tile"><div className="status-tile-title">API FastAPI · /health</div><div className="status-tile-value"><Activity size={15} />{stateLabel(health?.api ?? null)}</div><div className="status-tile-note">Sonde publique exécutée depuis le navigateur</div></article>
      <article className="status-tile"><div className="status-tile-title">Base · /ready</div><div className="status-tile-value"><ShieldCheck size={15} />{stateLabel(health?.database ?? null)}</div><div className="status-tile-note">Readiness API; ne valide pas les permissions métier</div></article>
      <article className="status-tile"><div className="status-tile-title">Session utilisateur</div><div className="status-tile-value"><Network size={15} />{session ? "Authentifiée" : "Non connectée"}</div><div className="status-tile-note">{session ? session.email : "Connectez-vous dans Imports pour accéder aux données"}</div></article>
    </section>
    {!apiConfigured && <PreviewNotice title="API non configurée">Les sondes et les données live ne sont pas accessibles dans cette configuration.</PreviewNotice>}
    {importsState === "error" && <div className="preview-banner" role="status"><AlertTriangle size={16} /><div><strong>Imports non chargés</strong><p>La session est présente, mais la liste n’a pas pu être lue; aucun chiffre n’est affiché.</p></div></div>}

    <section className="hero-card" aria-label="Accès à la démonstration MetroPT-3">
      <div className="hero-copy">
        <span className="hero-kicker"><Activity size={13} /> Démonstration historique</span>
        <h2 className="hero-title">Une mesure. Une trace. Des limites explicites.</h2>
        <p>Parcourez l’échantillon MetroPT-3 conservé dans le reçu Phase 4. Il s’agit d’un rejeu historique archivé, pas d’un traitement exécuté en direct.</p>
        <div className="hero-links"><Link className="hero-link" href="/demos/metropt-3">Ouvrir la démonstration <ArrowRight size={13} /></Link><Link className="hero-link" href={`/traces/${phase4Receipt.trace_id}`}>Voir la trace archivée <Network size={13} /></Link></div>
      </div>
      <div className="hero-visual"><Image src="/compressor-unsplash.jpg" alt="Illustration générique d’un équipement industriel, sans lien de provenance avec les mesures." fill priority sizes="(max-width: 850px) 100vw, 42vw" className="hero-image" /><span className="hero-caption">Illustration générique · source et crédits dans docs/ASSET_CREDITS.md</span></div>
    </section>

    <div className="section-block">
      <div className="section-head"><h2 className="section-title">Indicateurs disponibles</h2><span className="pill outline">Aucun chiffre estimé</span></div>
      <div className="metric-grid">
        <article className="card metric-card"><div className="metric-head"><span>Imports retournés</span><Network size={15} /></div><div className="metric-value">{importCount}</div><div className="metric-foot">{importsState === "ready" ? "Liste reçue de l’API" : "Connexion requise ou données non disponibles"}</div></article>
        <article className="card metric-card"><div className="metric-head"><span>Lignes importées</span><Gauge size={15} /></div><div className="metric-value">{rowsCount}</div><div className="metric-foot">Somme des compteurs API lorsqu’ils sont tous renseignés</div></article>
        <article className="card metric-card"><div className="metric-head"><span>Anomalies</span><AlertTriangle size={15} /></div><div className="metric-value">Non disponible</div><div className="metric-foot">Aucun endpoint agrégé testé sur le dashboard</div></article>
        <article className="card metric-card"><div className="metric-head"><span>Vérifications</span><ShieldCheck size={15} /></div><div className="metric-value">Non disponible</div><div className="metric-foot">Pas de résultat de vérification automatique agrégé</div></article>
      </div>
    </div>

    <div className="grid-two section-block">
      <SectionCard title="Derniers imports" subtitle="Historique réel, disponible après connexion." action={<Link className="inline-link" href="/imports">Imports <ArrowRight size={13} /></Link>}>
        {importsState === "loading" ? <UnavailableState title="Chargement des imports">La liste est en cours de lecture.</UnavailableState> :
          importsState === "signed_out" ? <UnavailableState title="Session requise">Connectez-vous dans la page Imports; aucune statistique n’est inventée pour les visiteurs.</UnavailableState> :
          importsState === "error" ? <UnavailableState title="Historique non disponible">L’API n’a pas retourné la liste dans cette session.</UnavailableState> : recent.length === 0 ?
          <UnavailableState title="Aucune donnée">Aucun import n’a été retourné pour l’organisation de la session.</UnavailableState> :
          <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>{recent.map((item) => <li key={item.import_id} style={{ padding: "10px 0", borderTop: "1px solid var(--line)" }}><Link href="/imports" className="inline-link">{item.source_filename ?? "Fichier sans nom"} <ArrowRight size={12} /></Link><p className="card-subtitle">{item.status} · {item.created_at ? new Date(item.created_at).toLocaleString() : "Date non disponible"}</p></li>)}</ul>}
      </SectionCard>
      <SectionCard title="Événements et portée" subtitle="Fonctions live vérifiées vs éléments de présentation.">
        <div className="kv-list"><div className="kv-row"><span className="kv-key">Événements récents</span><span className="kv-value">Non disponible · route de liste absente</span></div><div className="kv-row"><span className="kv-key">Session</span><span className="kv-value">{session ? "Supabase Auth active" : "Aucune session"}</span></div><div className="kv-row"><span className="kv-key">MetroPT-3</span><span className="kv-value">Archive de démonstration uniquement</span></div></div>
      </SectionCard>
    </div>

    <SectionCard title="Trace de démonstration archivée" subtitle="Source : reçu Phase 4 run-006; ne représente pas un résultat récupéré en direct.">
      <div className="snapshot-top"><div><span className="field-label">Trace ID</span><span className="snapshot-id mono">{phase4Receipt.trace_id}</span></div><StatusPill tone="amber">REPLAY HISTORIQUE</StatusPill></div>
      <div className="snapshot-grid"><div><span className="field-label">Mesure archivée</span><span className="field-value">{phase4Measurement.quantity} · {String(phase4Measurement.value)} {phase4Measurement.unit}</span></div><div><span className="field-label">Horodatage civil original</span><span className="field-value mono">{phase4Measurement.observed_at}</span></div><div><span className="field-label">Classification archivée</span><span className="field-value"><StatusPill tone="amber">{phase4Receipt.verification_classification}</StatusPill></span></div><div><span className="field-label">Statut archivé distinct</span><span className="field-value"><StatusPill tone="blue">{phase4Receipt.status}</StatusPill></span></div><div><span className="field-label">Runner indiqué dans l’archive</span><span className="field-value mono">{phase4Archive.runner_version}</span></div><div><span className="field-label">Statut des données</span><span className="field-value">Archive locale · pas de donnée live</span></div></div>
      <div className="section-block"><Link className="inline-link" href={`/traces/${phase4Receipt.trace_id}`}>Ouvrir la trace archivée <ArrowRight size={13} /></Link></div>
    </SectionCard>
    <footer className="footer-note"><span>Measurement Traceability — Evidence Workspace</span><span>SHA-256 n’est ni une signature ni une certification métrologique.</span></footer>
  </>;
}
