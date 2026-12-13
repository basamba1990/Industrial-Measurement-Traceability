import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ArrowRight, Thermometer } from "lucide-react";
import { PageHeader, PreviewNotice, SectionCard, StatusPill, UnavailableState } from "@/components/ui";
import { phase4Archive, phase4Measurement, phase4Receipt } from "@/lib/phase4-preview";

export default async function MeasurementDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (decodeURIComponent(id) !== phase4Measurement.measurement_id) notFound();
  const metadata = phase4Measurement.source_metadata;
  const validated = phase4Receipt.measurement_validated;
  const transformation = validated?.transformation;
  const normalized = transformation && typeof transformation === "object" && !Array.isArray(transformation) ? transformation : null;

  return (
    <>
      <PageHeader eyebrow="Mesures · Détail" title="Mesure archivée" description="Détail de l’unique échantillon référencé par le reçu Phase 4 run-006. Il ne provient pas d’une API live." actions={<Link className="button" href="/measurements"><ArrowLeft size={14} /> Retour aux mesures</Link>} />
      <PreviewNotice title="HISTORICAL REPLAY — NOT LIVE SENSOR DATA">
        Horodatage source conservé exactement : <code>{phase4Measurement.observed_at}</code>. TIMEZONE UNKNOWN — ORIGINAL CIVIL TIME PRESERVED.
      </PreviewNotice>
      <div className="grid-two section-block">
        <SectionCard title="Valeurs de mesure" subtitle="La donnée brute et la transformation du reçu sont présentées séparément.">
          <div className="value-pair">
            <div className="value-box raw"><span className="field-label"><Thermometer size={12} style={{ display: "inline", verticalAlign: "-2px", marginRight: 4 }} />Valeur brute originale</span><strong className="value-number">{String(phase4Measurement.value)}</strong><span className="value-unit">{phase4Measurement.unit}</span></div>
            <div className="value-box normalized"><span className="field-label">Valeur normalisée consignée</span><strong className="value-number">{normalized && typeof normalized.normalized_value === "number" ? String(normalized.normalized_value) : "—"}</strong><span className="value-unit">{normalized && typeof normalized.normalized_unit === "string" ? normalized.normalized_unit : "Non consignée"}</span></div>
          </div>
          <div className="kv-list section-block">
            <div className="kv-row"><span className="kv-key">Identifiant</span><span className="kv-value mono">{phase4Measurement.measurement_id}</span></div>
            <div className="kv-row"><span className="kv-key">Source</span><span className="kv-value">{phase4Measurement.source_id}</span></div>
            <div className="kv-row"><span className="kv-key">Quantité physique</span><span className="kv-value">{phase4Measurement.quantity}</span></div>
            <div className="kv-row"><span className="kv-key">Timestamp source (inchangé)</span><span className="kv-value mono">{phase4Measurement.observed_at}</span></div>
            <div className="kv-row"><span className="kv-key">Fuseau / interprétation</span><span className="kv-value">{String(metadata.timestamp_timezone_status)} · {String(metadata.timestamp_interpretation_status)}</span></div>
            <div className="kv-row"><span className="kv-key">Séquence source</span><span className="kv-value">{String(metadata.source_sequence)}</span></div>
            <div className="kv-row"><span className="kv-key">Transformation consignée</span><span className="kv-value mono">{normalized && typeof normalized.id === "string" ? normalized.id : "Non consignée"}</span></div>
            <div className="kv-row"><span className="kv-key">Mode</span><span className="kv-value"><StatusPill tone="amber">historical_replay</StatusPill></span></div>
          </div>
        </SectionCard>
        <SectionCard title="Validation et traçabilité" subtitle="Interprétation limitée aux événements présents dans le reçu.">
          <div className="status-grid" style={{ gridTemplateColumns: "1fr 1fr" }}>
            <div className="status-tile"><div className="status-tile-title">Événement de contrôles qualité</div><div className="status-tile-value"><StatusPill tone="blue">Présent dans l’archive</StatusPill></div><div className="status-tile-note">Contrôle logiciel seulement</div></div>
            <div className="status-tile"><div className="status-tile-title">Validation métrologique</div><div className="status-tile-value"><StatusPill tone="gray">NOT ASSESSED</StatusPill></div><div className="status-tile-note">Non fournie par cet artefact</div></div>
          </div>
          <div className="kv-list section-block">
            <div className="kv-row"><span className="kv-key">Classification du reçu</span><span className="kv-value"><StatusPill tone="amber">{phase4Receipt.verification_classification}</StatusPill></span></div>
            <div className="kv-row"><span className="kv-key">ID de trace lié</span><span className="kv-value"><Link className="inline-link" href={`/traces/${phase4Receipt.trace_id}`}>{phase4Receipt.trace_id}<ArrowRight size={12} /></Link></span></div>
            <div className="kv-row"><span className="kv-key">Reçu</span><span className="kv-value">Archive Phase 4 · {phase4Archive.runner_version}</span></div>
          </div>
          <UnavailableState title="Événements de validation live indisponibles">Aucune route de détail de mesure n’est définie par le backend du dépôt.</UnavailableState>
        </SectionCard>
      </div>
      <SectionCard title="Métadonnées source" subtitle="Champs copiés depuis le reçu; les horodatages ne sont pas interprétés par le navigateur.">
        <pre className="json-block">{JSON.stringify(metadata, null, 2)}</pre>
      </SectionCard>
    </>
  );
}
