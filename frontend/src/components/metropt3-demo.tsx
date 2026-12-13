"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { Activity, ArrowRight, Clock3, Database, FileCheck2, Thermometer } from "lucide-react";
import { phase4Measurement, phase4Receipt } from "@/lib/phase4-preview";
import { PreviewNotice, SectionCard, StatusPill } from "@/components/ui";
import { ReceiptViewer } from "@/components/receipt-viewer";
import { TraceTimeline } from "@/components/trace-timeline";

const sampleId = phase4Measurement.measurement_id;
const transformValue = phase4Receipt.measurement_validated?.transformation;
const normalizedValue = transformValue && typeof transformValue === "object" && !Array.isArray(transformValue)
  ? transformValue.normalized_value
  : undefined;
const normalizedUnit = transformValue && typeof transformValue === "object" && !Array.isArray(transformValue)
  ? transformValue.normalized_unit
  : undefined;

export function MetroPT3Demo() {
  const [selected, setSelected] = useState(sampleId);
  const measurement = useMemo(() => selected === sampleId ? phase4Measurement : null, [selected]);
  if (!measurement) return <div role="alert" className="state-card"><Database size={16} /><div><strong>Enregistrement d’archive introuvable</strong><p>Aucun autre échantillon n’est fourni par le reçu run-006 copié dans l’application.</p></div></div>;

  return (
    <>
      <PreviewNotice title="HISTORICAL REPLAY — NOT LIVE SENSOR DATA" tone="blue">
        Ce parcours affiche les valeurs du reçu MetroPT-3 Phase 4 archivé. Aucun capteur, flux temps réel ou rejeu serveur n’est connecté.
      </PreviewNotice>
      <div className="grid-two section-block">
        <SectionCard title="Échantillon historique" subtitle="Sélection parmi les mesures présentes dans l’archive locale run-006.">
          <label className="field-label" htmlFor="historical-measurement">Mesure archivée</label>
          <select id="historical-measurement" className="select-input" value={selected} onChange={(event) => setSelected(event.target.value)}>
            <option value={sampleId}>{measurement.source_metadata.signal_name as string} · CSV ligne {measurement.source_metadata.csv_line_number as number}</option>
          </select>
          <div className="value-pair" style={{ marginTop: 15 }}>
            <div className="value-box raw"><span className="field-label"><Thermometer size={12} style={{ display: "inline", verticalAlign: "-2px", marginRight: 4 }} />Valeur brute originale</span><strong className="value-number">{String(measurement.value)}</strong><span className="value-unit">{measurement.unit}</span></div>
            <div className="value-box normalized"><span className="field-label">Valeur normalisée consignée</span><strong className="value-number">{typeof normalizedValue === "number" ? String(normalizedValue) : "—"}</strong><span className="value-unit">{typeof normalizedUnit === "string" ? normalizedUnit : "Non consignée"}</span></div>
          </div>
          <div className="section-block">
            <div className="kv-list">
              <div className="kv-row"><span className="kv-key">Horodatage source (exact)</span><span className="kv-value mono">{measurement.observed_at}</span></div>
              <div className="kv-row"><span className="kv-key">Fuseau</span><span className="kv-value">TIMEZONE UNKNOWN — ORIGINAL CIVIL TIME PRESERVED</span></div>
              <div className="kv-row"><span className="kv-key">Séquence source</span><span className="kv-value">{String(measurement.source_metadata.source_sequence)}</span></div>
              <div className="kv-row"><span className="kv-key">Transformation consignée</span><span className="kv-value mono">{String((transformValue as Record<string, unknown> | undefined)?.id ?? "Non renseignée")}</span></div>
              <div className="kv-row"><span className="kv-key">Mode</span><span className="kv-value"><StatusPill tone="amber">HISTORICAL REPLAY</StatusPill></span></div>
              <div className="kv-row"><span className="kv-key">Dataset</span><span className="kv-value">{String(measurement.source_metadata.dataset)}</span></div>
            </div>
          </div>
        </SectionCard>
        <SectionCard title="Cadre de lecture" subtitle="Interprétation bornée par les éléments du dépôt.">
          <div className="status-grid" style={{ gridTemplateColumns: "1fr 1fr" }}>
            <div className="status-tile"><div className="status-tile-title">Origine de la mesure</div><div className="status-tile-value"><Database size={14} /> Archive Phase 4</div><div className="status-tile-note">Pas un registre live</div></div>
            <div className="status-tile"><div className="status-tile-title">Sémantique temporelle</div><div className="status-tile-value"><Clock3 size={14} /> Civile naïve</div><div className="status-tile-note">Aucune conversion UTC</div></div>
          </div>
          <div className="preview-banner amber" style={{ marginTop: 14 }}><Activity size={15} /><div><strong>DETERMINISTIC TRACE HARNESS</strong><p>Le runner inscrit une trace de passage d’entrée/sortie. Il n’est pas un modèle prédictif, un jumeau numérique physique ou une simulation indépendamment validée.</p></div></div>
          <div className="section-block">
            <span className="field-label">Traçabilité associée</span>
            <Link className="inline-link" href={`/traces/${phase4Receipt.trace_id}`}>Ouvrir la trace {phase4Receipt.trace_id.slice(0, 8)}… <ArrowRight size={13} /></Link>
          </div>
          <div className="section-block">
            <span className="field-label">Exécution archivée</span>
            <Link className="inline-link" href={`/executions/${phase4Receipt.run_id}`}>Voir le run {phase4Receipt.run_id} <ArrowRight size={13} /></Link>
          </div>
          <div className="section-block">
            <span className="field-label">Extrait de preuve</span>
            <div className="field-value"><FileCheck2 size={13} style={{ display: "inline", verticalAlign: "-3px", marginRight: 4 }} />{phase4Receipt.evidence_events.length} événements présents dans le reçu; aucune revalidation exécutée par l’interface.</div>
          </div>
        </SectionCard>
      </div>
      <SectionCard title="Historique d’événements du reçu" subtitle="Les événements proviennent du JSON archivé; les étapes absentes restent visibles.">
        <TraceTimeline />
      </SectionCard>
      <div className="section-block"><ReceiptViewer /></div>
      <p className="section-note" style={{ marginTop: 13 }}>Source incorporée à la compilation : <code>src/data/phase4-run-006-receipt.json</code>. Les timestamps de traitement UTC du reçu sont distincts de l’horodatage civil source ci-dessus; aucun export backend n’est disponible.</p>
    </>
  );
}
