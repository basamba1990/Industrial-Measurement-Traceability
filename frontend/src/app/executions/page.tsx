import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { PageHeader, PreviewNotice, StatusPill, UnavailableState } from "@/components/ui";
import { phase4Archive, phase4Measurement, phase4Receipt } from "@/lib/phase4-preview";

export default function ExecutionsPage() {
  return (
    <>
      <PageHeader eyebrow="Explorer" title="Exécutions" description="Le registre backend n’est pas connecté. L’unique ligne ci-dessous résume le runner et le run consignés dans le reçu archivé." />
      <UnavailableState title="Liste d’exécutions backend indisponible">Aucune route HTTP d’exécution ou de lecture n’est définie. La page n’envoie ni mesure ni commande d’exécution.</UnavailableState>
      <section className="section-block">
        <div className="section-head"><h2 className="section-title">Extrait du reçu Phase 4</h2><span className="pill amber">Archive locale</span></div>
        <PreviewNotice title="DETERMINISTIC TRACE HARNESS">
          Ce runner n’est pas un modèle prédictif, un jumeau numérique physique ou une simulation indépendamment validée.
        </PreviewNotice>
        <div className="data-table-wrap" style={{ marginTop: 12 }}><table className="data-table">
          <thead><tr><th>Runner</th><th>Version</th><th>Run ID</th><th>Trace ID</th><th>État d’exécution archivé</th><th>Entrée normalisée consignée</th><th></th></tr></thead>
          <tbody><tr><td className="mono">{phase4Archive.runner_id}</td><td className="mono">{phase4Archive.runner_version}</td><td className="mono">{phase4Receipt.run_id}</td><td className="mono">{phase4Receipt.trace_id}</td><td><StatusPill tone="green">{phase4Archive.demo_attempt_status}</StatusPill></td><td>{String(phase4Receipt.transmitted_input?.value ?? "—")} {String(phase4Receipt.transmitted_input?.unit ?? "")}</td><td><Link className="inline-link" href={`/executions/${phase4Receipt.run_id}`}>Détail <ArrowRight size={12} /></Link></td></tr></tbody>
        </table></div>
        <p className="section-note" style={{ marginTop: 10 }}>Mesure source : <code>{phase4Measurement.measurement_id}</code>. Les valeurs sont copiées du reçu, elles ne proviennent pas d’un nouveau run.</p>
      </section>
    </>
  );
}
