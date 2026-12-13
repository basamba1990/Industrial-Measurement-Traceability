import Image from "next/image";
import Link from "next/link";
import { Activity, ArrowRight, CircleHelp, Gauge, Network, ShieldCheck } from "lucide-react";
import { PageHeader, MetricCard, PreviewNotice, SectionCard, StatusPill, UnavailableState } from "@/components/ui";
import { phase4Archive, phase4Receipt, phase4Measurement } from "@/lib/phase4-preview";

export default function DashboardPage() {
  return (
    <>
      <PageHeader eyebrow="Industrial measurement traceability" title="Vue d’ensemble" description="Un espace orienté preuves pour explorer les mesures, exécutions et événements de traçabilité. Les données backend ne sont pas connectées dans cette version." />
      <PreviewNotice>
        Vue de démonstration locale. Les cartes ci-dessous n’interrogent pas de backend. Le reçu MetroPT-3 est un artefact archivé, distinct de tout registre live.
      </PreviewNotice>
      <section className="hero-card" aria-label="Accès à la démonstration MetroPT-3">
        <div className="hero-copy">
          <span className="hero-kicker"><Activity size={13} /> Démonstration historique</span>
          <h2 className="hero-title">Une mesure. Une trace. Des limites explicites.</h2>
          <p>Parcourez l’échantillon MetroPT-3 inscrit dans le reçu Phase 4. L’horodatage original, le fuseau inconnu et les étapes absentes restent visibles.</p>
          <div className="hero-links"><Link className="hero-link" href="/demos/metropt-3">Ouvrir la démonstration <ArrowRight size={13} /></Link><Link className="hero-link" href={`/traces/${phase4Receipt.trace_id}`}>Voir la trace archivée <Network size={13} /></Link></div>
        </div>
        <div className="hero-visual">
          <Image src="/compressor-unsplash.jpg" alt="Illustration d’un équipement de compression industriel, non liée à l’échantillon archivé." fill priority sizes="(max-width: 850px) 100vw, 42vw" className="hero-image" />
          <span className="hero-caption">Illustration générique · source Unsplash · crédits dans docs/ASSET_CREDITS.md</span>
        </div>
      </section>
      <div className="section-block">
        <div className="section-head"><h2 className="section-title">État des métriques plateforme</h2><span className="pill outline">Non alimenté</span></div>
        <div className="metric-grid">
          <MetricCard label="Traces enregistrées" icon={Network} />
          <MetricCard label="Mesures reçues" icon={Gauge} />
          <MetricCard label="Chaînes d’événements vérifiées" icon={ShieldCheck} />
          <MetricCard label="Traces rejetées" icon={CircleHelp} />
          <MetricCard label="Résultats indécis" icon={CircleHelp} />
          <MetricCard label="Santé du service" icon={Activity} note="Aucun endpoint de santé vérifié" />
        </div>
      </div>
      <div className="grid-two section-block">
        <SectionCard title="Registres récents" subtitle="Données backend indisponibles dans le dépôt audité." action={<Link className="inline-link" href="/traces">Explorer <ArrowRight size={13} /></Link>}>
          <UnavailableState title="Aucune liste de traces connectée">Le noyau expose un magasin mémoire Python; aucune route HTTP de consultation n’est définie.</UnavailableState>
        </SectionCard>
        <SectionCard title="Contrôles et exécutions" subtitle="Pas de flux d’état temps réel." action={<Link className="inline-link" href="/executions">Exécutions <ArrowRight size={13} /></Link>}>
          <div className="kv-list">
            <div className="kv-row"><span className="kv-key">Résultats backend récents</span><span className="kv-value">Indisponibles</span></div>
            <div className="kv-row"><span className="kv-key">Santé du service</span><span className="kv-value">Non exposée</span></div>
            <div className="kv-row"><span className="kv-key">Authentification web</span><span className="kv-value">Absente du dépôt</span></div>
          </div>
        </SectionCard>
      </div>
      <SectionCard title="Aperçu d’une trace archivée" subtitle="Source : reçu Phase 4 run-006; ne représente pas un résultat nouvellement récupéré.">
        <div className="snapshot-top"><div><span className="field-label">Trace ID</span><span className="snapshot-id mono">{phase4Receipt.trace_id}</span></div><StatusPill tone="amber">HISTORICAL REPLAY</StatusPill></div>
        <div className="snapshot-grid">
          <div><span className="field-label">Mesure</span><span className="field-value">{phase4Measurement.quantity} · {String(phase4Measurement.value)} {phase4Measurement.unit}</span></div>
          <div><span className="field-label">Horodatage civil original</span><span className="field-value mono">{phase4Measurement.observed_at}</span></div>
          <div><span className="field-label">Classification archivée</span><span className="field-value"><StatusPill tone="amber">{phase4Receipt.verification_classification}</StatusPill></span></div>
          <div><span className="field-label">Statut archivé distinct</span><span className="field-value"><StatusPill tone="green">{phase4Receipt.status}</StatusPill></span></div>
          <div><span className="field-label">Runner</span><span className="field-value mono">{phase4Archive.runner_version}</span></div>
          <div><span className="field-label">Type d’information</span><span className="field-value">Reçu historique local, pas une donnée live</span></div>
        </div>
        <div className="section-block"><Link className="inline-link" href={`/traces/${phase4Receipt.trace_id}`}>Ouvrir le détail de la trace <ArrowRight size={13} /></Link></div>
      </SectionCard>
      <footer className="footer-note"><span>© Industrial Measurement Traceability · Aperçu frontend local</span><span>Les badges d’archive ne remplacent pas une validation scientifique ou métrologique.</span></footer>
    </>
  );
}
