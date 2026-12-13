"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { Search, SlidersHorizontal } from "lucide-react";
import { phase4Archive, phase4Measurement, phase4Receipt } from "@/lib/phase4-preview";
import { PreviewNotice, StatusPill, UnavailableState } from "@/components/ui";

const sample = phase4Measurement;
const qualityCheckPresent = phase4Receipt.evidence_events.some((event) => event.event_type === "quality_checks_passed");
const sourceSequence = sample.source_metadata.source_sequence;

export function MeasurementExplorer() {
  const [search, setSearch] = useState("");
  const [source, setSource] = useState("all");
  const [quantity, setQuantity] = useState("all");
  const [validation, setValidation] = useState("all");
  const [mode, setMode] = useState("all");

  const matches = useMemo(() => {
    const text = `${sample.measurement_id} ${sample.source_id} ${sample.quantity} ${sample.observed_at}`.toLowerCase();
    return text.includes(search.trim().toLowerCase())
      && (source === "all" || source === sample.source_id)
      && (quantity === "all" || quantity === sample.quantity)
      && (validation === "all" || validation === (qualityCheckPresent ? "checks-present" : "unknown"))
      && (mode === "all" || mode === "historical_replay");
  }, [search, source, quantity, validation, mode]);

  return (
    <>
      <UnavailableState title="Registre backend non connecté">
        Aucun endpoint de liste ou de détail n’existe dans le dépôt audité. Le contenu ci-dessous est un extrait du reçu Phase 4 archivé, séparé du registre de preuves persistées.
      </UnavailableState>
      <div className="section-block">
        <div className="section-head">
          <h2 className="section-title">Aperçu historique du reçu run-006</h2>
          <span className="pill amber">1 enregistrement d’archive</span>
        </div>
        <PreviewNotice title="HISTORICAL REPLAY — NOT LIVE SENSOR DATA">
          L’échantillon est issu du reçu archivé. Le tableau n’est pas un inventaire de mesures en base.
        </PreviewNotice>
        <div className="filter-bar" style={{ marginTop: 14 }}>
          <label className="search-field">
            <Search size={14} />
            <input className="search-input" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Rechercher ID, source, quantité…" aria-label="Rechercher dans l’aperçu archivé" />
          </label>
          <select className="select-input" aria-label="Filtrer par source" value={source} onChange={(event) => setSource(event.target.value)}>
            <option value="all">Toutes les sources</option><option value={sample.source_id}>{sample.source_id}</option>
          </select>
          <select className="select-input" aria-label="Filtrer par quantité" value={quantity} onChange={(event) => setQuantity(event.target.value)}>
            <option value="all">Toutes quantités</option><option value={sample.quantity}>{sample.quantity}</option>
          </select>
          <select className="select-input" aria-label="Filtrer par validation" value={validation} onChange={(event) => setValidation(event.target.value)}>
            <option value="all">Tous statuts archivés</option><option value="checks-present">Événement de contrôles qualité présent</option><option value="unknown">Statut indisponible</option>
          </select>
          <select className="select-input" aria-label="Filtrer par mode" value={mode} onChange={(event) => setMode(event.target.value)}>
            <option value="all">Tous modes</option><option value="historical_replay">Rejeu historique</option><option value="normal">Mode normal</option>
          </select>
        </div>
        <div className="filter-count"><SlidersHorizontal size={11} style={{ display: "inline", verticalAlign: "-2px", marginRight: 4 }} />{matches ? "1 entrée de l’archive correspond aux filtres" : "Aucune entrée d’archive ne correspond aux filtres"}. Filtres temporels omis : fuseau source inconnu.</div>
        {matches ? (
          <div className="data-table-wrap" style={{ marginTop: 10 }}>
            <table className="data-table">
              <thead><tr><th>Measurement ID</th><th>Source / équipement</th><th>Quantité</th><th>Valeur brute</th><th>Timestamp original</th><th>Séquence source</th><th>État archivé</th><th>Mode</th></tr></thead>
              <tbody><tr>
                <td><Link className="table-id" href={`/measurements/${encodeURIComponent(sample.measurement_id)}`}>{sample.measurement_id}</Link></td>
                <td><span className="table-primary">{sample.source_id}</span><span className="table-secondary">Équipement non précisé dans ce champ</span></td>
                <td>{sample.quantity}</td>
                <td><span className="table-primary">{String(sample.value)} {sample.unit}</span></td>
                <td className="mono">{sample.observed_at}</td>
                <td>{typeof sourceSequence === "number" ? sourceSequence : "—"}</td>
                <td><StatusPill tone={qualityCheckPresent ? "blue" : "gray"}>{qualityCheckPresent ? "Contrôles qualité présents dans le reçu" : "Non renseigné"}</StatusPill></td>
                <td><StatusPill tone="amber">Rejeu historique</StatusPill></td>
              </tr></tbody>
            </table>
          </div>
        ) : <div className="state-card" style={{ marginTop: 10 }}><Search size={16} /><div><strong>Aucun résultat dans cet extrait d’archive</strong><p>Les filtres ne consultent pas un registre backend.</p></div></div>}
      </div>
      <p className="section-note" style={{ marginTop: 13 }}>Reçu d’origine : <code>{phase4Archive.runner_version}</code>. L’événement de contrôles qualité ne constitue ni une validation scientifique ni une validation métrologique.</p>
    </>
  );
}
