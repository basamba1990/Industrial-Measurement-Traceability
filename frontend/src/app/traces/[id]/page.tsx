import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ArrowRight, ShieldAlert } from "lucide-react";
import { PageHeader, PreviewNotice, SectionCard, StatusPill, UnavailableState } from "@/components/ui";
import { ReceiptViewer } from "@/components/receipt-viewer";
import { TraceTimeline } from "@/components/trace-timeline";
import { phase4Archive, phase4Measurement, phase4Receipt } from "@/lib/phase4-preview";

export default async function TraceDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (decodeURIComponent(id) !== phase4Receipt.trace_id) notFound();

  return (
    <>
      <PageHeader eyebrow="Traçabilité · Détail" title="Trace archivée" description="Détail statique du reçu Phase 4. Les événements affichés proviennent du JSON original, pas d’une requête backend." actions={<Link className="button" href="/traces"><ArrowLeft size={14} /> Retour aux traces</Link>} />
      <PreviewNotice title="HISTORICAL REPLAY — NOT LIVE SENSOR DATA">
        Trace ID <code>{phase4Receipt.trace_id}</code> · source {phase4Measurement.source_id} · timestamp source conservé <code>{phase4Measurement.observed_at}</code>.
      </PreviewNotice>
      <div className="grid-two section-block">
        <SectionCard title="Résumé du reçu" subtitle="Les deux classifications sont présentées telles qu’archivées.">
          <div className="kv-list">
            <div className="kv-row"><span className="kv-key">Trace ID</span><span className="kv-value mono">{phase4Receipt.trace_id}</span></div>
            <div className="kv-row"><span className="kv-key">Measurement ID</span><span className="kv-value mono">{phase4Measurement.measurement_id}</span></div>
            <div className="kv-row"><span className="kv-key">Execution / run ID</span><span className="kv-value"><Link className="inline-link" href={`/executions/${phase4Receipt.run_id}`}>{phase4Receipt.run_id}<ArrowRight size={12} /></Link></span></div>
            <div className="kv-row"><span className="kv-key">Statut du reçu</span><span className="kv-value"><StatusPill tone="green">{phase4Receipt.status}</StatusPill></span></div>
            <div className="kv-row"><span className="kv-key">Classification d’implémentation</span><span className="kv-value"><StatusPill tone="amber">{phase4Receipt.verification_classification}</StatusPill></span></div>
            <div className="kv-row"><span className="kv-key">Runner</span><span className="kv-value mono">{phase4Archive.runner_version}</span></div>
            <div className="kv-row"><span className="kv-key">Mode</span><span className="kv-value"><StatusPill tone="amber">historical_replay</StatusPill></span></div>
          </div>
          <div className="preview-banner amber" style={{ marginTop: 15 }}><ShieldAlert size={16} /><div><strong>Deux champs distincts, aucune correction automatique</strong><p>La discordance entre <code>{phase4Receipt.status}</code> et <code>{phase4Receipt.verification_classification}</code> reste visible. Aucun statut « PASS » global n’est créé.</p></div></div>
        </SectionCard>
        <SectionCard title="Valeur associée" subtitle="Donnée brute et valeur normalisée consignées dans le reçu.">
          <div className="value-pair">
            <div className="value-box raw"><span className="field-label">Valeur brute</span><strong className="value-number">{String(phase4Measurement.value)}</strong><span className="value-unit">{phase4Measurement.unit}</span></div>
            <div className="value-box normalized"><span className="field-label">Valeur normalisée</span><strong className="value-number">326.75</strong><span className="value-unit">K · enregistrée dans le reçu</span></div>
          </div>
          <div className="kv-list section-block">
            <div className="kv-row"><span className="kv-key">Horodatage civil source</span><span className="kv-value mono">{phase4Measurement.observed_at}</span></div>
            <div className="kv-row"><span className="kv-key">Fuseau</span><span className="kv-value">TIMEZONE UNKNOWN — ORIGINAL CIVIL TIME PRESERVED</span></div>
            <div className="kv-row"><span className="kv-key">Source sequence</span><span className="kv-value">{String(phase4Measurement.source_metadata.source_sequence)}</span></div>
            <div className="kv-row"><span className="kv-key">Événements dans l’archive</span><span className="kv-value">{phase4Receipt.evidence_events.length}</span></div>
          </div>
        </SectionCard>
      </div>
      <SectionCard title="Chronologie des preuves" subtitle="Les hachages et payloads sont copiés du reçu. Les champs d’événement n’ont pas été recalculés.">
        <TraceTimeline />
      </SectionCard>
      <div className="section-block"><ReceiptViewer /></div>
      <div className="section-block"><UnavailableState title="Accès backend à cette trace indisponible">Ce détail est une vue d’archive locale. Aucun contrôle d’accès serveur ou endpoint de trace n’est configuré dans le dépôt.</UnavailableState></div>
    </>
  );
}
