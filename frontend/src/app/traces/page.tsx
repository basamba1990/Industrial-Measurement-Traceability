import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { PageHeader, PreviewNotice, StatusPill, UnavailableState } from "@/components/ui";
import { phase4Archive, phase4Measurement, phase4Receipt } from "@/lib/phase4-preview";

export default function TracesPage() {
  return (
    <>
      <PageHeader eyebrow="Explorer" title="Traçabilité" description="Explorez les traces quand une API de consultation sera disponible. La ligne d’archive ci-dessous est affichée séparément du registre backend." />
      <UnavailableState title="Liste de traces backend indisponible">Le dépôt contient un service Python et un magasin mémoire. Il ne définit pas de route HTTP de liste ou de détail.</UnavailableState>
      <section className="section-block">
        <div className="section-head"><h2 className="section-title">Aperçu d’archive Phase 4</h2><span className="pill amber">Pas un registre live</span></div>
        <PreviewNotice title="Archive locale run-006">
          Les champs de statut et de classification reproduisent le reçu conservé. L’interface n’a pas recalculé l’intégrité ni la validité du logiciel.
        </PreviewNotice>
        <div className="data-table-wrap" style={{ marginTop: 12 }}>
          <table className="data-table"><thead><tr><th>Trace ID</th><th>Source</th><th>Measurement ID</th><th>Execution ID</th><th>Reçu</th><th>Classification archivée</th><th>Mode</th><th></th></tr></thead>
            <tbody><tr><td><Link className="table-id" href={`/traces/${phase4Receipt.trace_id}`}>{phase4Receipt.trace_id}</Link></td><td>{phase4Measurement.source_id}</td><td className="mono">{phase4Measurement.measurement_id}</td><td className="mono">{phase4Receipt.run_id}</td><td className="mono">{String(phase4Receipt.measurement.received_at ?? "Non fourni")}</td><td><StatusPill tone="amber">{phase4Receipt.verification_classification}</StatusPill></td><td><StatusPill tone="amber">historical_replay</StatusPill></td><td><Link className="inline-link" href={`/traces/${phase4Receipt.trace_id}`}>Détail <ArrowRight size={12} /></Link></td></tr></tbody>
          </table>
        </div>
        <p className="section-note" style={{ marginTop: 10 }}>Runner archivé : <code>{phase4Archive.runner_version}</code>. Horodatage civil source non interprété.</p>
      </section>
    </>
  );
}
