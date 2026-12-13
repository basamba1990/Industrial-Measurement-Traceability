import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { PageHeader, PreviewNotice, SectionCard, StatusPill, UnavailableState } from "@/components/ui";
import { phase4Archive, phase4Measurement, phase4Receipt } from "@/lib/phase4-preview";

export default async function ExecutionDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (decodeURIComponent(id) !== phase4Receipt.run_id) notFound();
  return (
    <>
      <PageHeader eyebrow="Exécutions · Détail" title="Run archivé" description="Les champs ci-dessous sont extraits du reçu Phase 4. Aucun runner n’est invoqué par cette page." actions={<Link className="button" href="/executions"><ArrowLeft size={14} /> Retour aux exécutions</Link>} />
      <PreviewNotice title="DETERMINISTIC TRACE HARNESS">
        Non prédictif. Ni jumeau numérique physique, ni modèle de simulation indépendamment validé. Affichage d’un run archivé seulement.
      </PreviewNotice>
      <div className="grid-two section-block">
        <SectionCard title="Informations du run" subtitle="Identification et résultat consigné.">
          <div className="kv-list">
            <div className="kv-row"><span className="kv-key">Run ID</span><span className="kv-value mono">{phase4Receipt.run_id}</span></div>
            <div className="kv-row"><span className="kv-key">Runner ID</span><span className="kv-value mono">{phase4Archive.runner_id}</span></div>
            <div className="kv-row"><span className="kv-key">Version</span><span className="kv-value mono">{phase4Archive.runner_version}</span></div>
            <div className="kv-row"><span className="kv-key">Trace liée</span><span className="kv-value"><Link className="inline-link" href={`/traces/${phase4Receipt.trace_id}`}>{phase4Receipt.trace_id}</Link></span></div>
            <div className="kv-row"><span className="kv-key">Measurement ID</span><span className="kv-value mono">{phase4Measurement.measurement_id}</span></div>
            <div className="kv-row"><span className="kv-key">Résultat</span><span className="kv-value"><StatusPill tone="green">{phase4Archive.demo_attempt_status}</StatusPill></span></div>
            <div className="kv-row"><span className="kv-key">Appels du runner consignés</span><span className="kv-value">{phase4Archive.runner_invocation_count}</span></div>
          </div>
        </SectionCard>
        <SectionCard title="Valeurs associées" subtitle="Transmis, consommé et sortie enregistrée.">
          <div className="kv-list">
            <div className="kv-row"><span className="kv-key">Valeur transmise</span><span className="kv-value">{String(phase4Receipt.transmitted_input?.value ?? "—")} {String(phase4Receipt.transmitted_input?.unit ?? "")}</span></div>
            <div className="kv-row"><span className="kv-key">Valeur de sortie</span><span className="kv-value">{String(phase4Receipt.output?.normalized_value ?? "—")} {String(phase4Receipt.output?.normalized_unit ?? "")}</span></div>
            <div className="kv-row"><span className="kv-key">Input SHA-256 du reçu</span><span className="kv-value mono">{phase4Receipt.input_sha256 ?? "Non fourni"}</span></div>
            <div className="kv-row"><span className="kv-key">Input consommé SHA-256</span><span className="kv-value mono">{phase4Receipt.consumed_input_sha256 ?? "Non fourni"}</span></div>
            <div className="kv-row"><span className="kv-key">Output SHA-256</span><span className="kv-value mono">{phase4Receipt.output_sha256 ?? "Non fourni"}</span></div>
          </div>
        </SectionCard>
      </div>
      <div className="grid-equal section-block">
        <SectionCard title="Entrée transmise" subtitle="JSON original incorporé au reçu."><pre className="json-block">{JSON.stringify(phase4Receipt.transmitted_input, null, 2)}</pre></SectionCard>
        <SectionCard title="Entrée consommée" subtitle="Objet de consommation archivé; hash non recalculé ici."><pre className="json-block">{JSON.stringify(phase4Receipt.consumed_input, null, 2)}</pre></SectionCard>
      </div>
      <div className="section-block"><SectionCard title="Sortie enregistrée" subtitle="L’opération est celle consignée par le harness déterministe."><pre className="json-block">{JSON.stringify(phase4Receipt.recorded_output, null, 2)}</pre></SectionCard></div>
      <div className="section-block"><UnavailableState title="Consultation d’exécution backend indisponible">Cette page montre le run-006 archivé uniquement. Aucune route d’exécution n’est définie et aucune exécution nouvelle ne peut être demandée depuis le frontend.</UnavailableState></div>
    </>
  );
}
