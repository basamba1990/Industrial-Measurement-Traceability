import Link from "next/link";
import { FileJson, TriangleAlert } from "lucide-react";
import { phase4Archive, phase4Receipt } from "@/lib/phase4-preview";
import { SectionCard, StatusPill } from "@/components/ui";

export function ReceiptViewer({ compact = false }: { compact?: boolean }) {
  const receipt = phase4Receipt;
  return (
    <SectionCard
      title="Reçu de traçabilité archivé"
      subtitle="Source : artefact Phase 4 run-006 conservé dans le dépôt. Ce n’est pas une réponse d’API actuelle."
    >
      <p className="section-note" style={{ marginTop: 0, marginBottom: 14 }}>Aucun export backend n’est disponible. Le contenu archivé ci-dessous est consultable, sans génération ni modification du reçu.</p>
      <div className="snapshot-top">
        <div>
          <span className="field-label">Trace ID</span>
          <span className="snapshot-id mono">{receipt.trace_id}</span>
        </div>
        <StatusPill tone="amber">Archive, non revalidée par cette UI</StatusPill>
      </div>
      <div className="snapshot-grid">
        <div><span className="field-label">Statut du champ source</span><div className="field-value"><StatusPill tone="green">{receipt.status}</StatusPill></div></div>
        <div><span className="field-label">Classification du champ source</span><div className="field-value"><StatusPill tone="amber">{receipt.verification_classification}</StatusPill></div></div>
        <div><span className="field-label">Run ID</span><span className="field-value mono">{receipt.run_id ?? "—"}</span></div>
        <div><span className="field-label">Chaîne déclarée dans le reçu</span><span className="field-value">{receipt.event_chain_valid ? "event_chain_valid = true" : "event_chain_valid = false"}</span></div>
        <div><span className="field-label">Hash d’entrée</span><span className="field-value mono">{receipt.input_sha256 ?? "—"}</span></div>
        <div><span className="field-label">Hash de sortie</span><span className="field-value mono">{receipt.output_sha256 ?? "—"}</span></div>
      </div>
      <div className="preview-banner amber" style={{ marginTop: 17 }}>
        <TriangleAlert size={16} />
        <div>
          <strong>Discordance conservée</strong>
          <p>Le reçu original porte à la fois <code>{receipt.status}</code> et <code>{receipt.verification_classification}</code>. L’artefact n’a pas été corrigé ni réécrit. Le navigateur ne recalcule aucun hash.</p>
        </div>
      </div>
      {!compact ? (
        <details className="details" style={{ marginTop: 14 }}>
          <summary><span><FileJson size={14} style={{ display: "inline", verticalAlign: "-3px", marginRight: 7 }} />Afficher le JSON original incorporé</span><span>Déplier</span></summary>
          <div className="details-content"><pre className="json-block">{JSON.stringify(phase4Archive, null, 2)}</pre></div>
        </details>
      ) : (
        <p style={{ margin: "14px 0 0" }}><Link className="inline-link" href={`/traces/${receipt.trace_id}`}>Ouvrir le détail de la trace</Link></p>
      )}
    </SectionCard>
  );
}
