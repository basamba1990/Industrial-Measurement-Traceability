import { KeyRound, Link2, ScanSearch, ShieldCheck, ShieldX } from "lucide-react";
import { PageHeader, PreviewNotice, SectionCard, StatusPill, UnavailableState } from "@/components/ui";
import { phase4Receipt } from "@/lib/phase4-preview";
import { TraceTimeline } from "@/components/trace-timeline";

const dimensions = [
  { title: "Résultat d’exécution", value: phase4Receipt.status, tone: "green" as const, note: "Valeur consignée dans le reçu archivé; distincte de la validation scientifique." },
  { title: "Intégrité des preuves", value: "NOT VERIFIED BY THIS UI", tone: "amber" as const, note: "Le navigateur n’a pas recalculé la chaîne ni les hashes." },
  { title: "Complétude d’implémentation", value: phase4Receipt.verification_classification, tone: "amber" as const, note: "Classification conservée telle quelle dans l’artefact." },
  { title: "Validation scientifique / physique", value: "NOT ASSESSED", tone: "gray" as const, note: "Aucune validation physique indépendante n’est fournie ici." },
  { title: "Validation métrologique", value: "NOT ASSESSED", tone: "gray" as const, note: "Aucun certificat ou résultat métrologique n’est disponible dans le reçu." },
  { title: "Vérification indépendante", value: "NOT VERIFIED", tone: "gray" as const, note: "Aucun événement de vérification indépendante n’apparaît dans la liste archivée." },
];

const checks = [
  { title: "Event-chain consistency", icon: Link2, archived: `event_chain_valid = ${String(phase4Receipt.event_chain_valid)}`, status: "NOT RECALCULATED" },
  { title: "Sequence continuity", icon: ScanSearch, archived: "Séquences et événements visibles dans le reçu", status: "NOT RECALCULATED" },
  { title: "Détection de payload modifié", icon: ShieldX, archived: "Pas de rapport backend indépendant", status: "NOT VERIFIED" },
  { title: "Receipt consistency", icon: ShieldCheck, archived: `${phase4Receipt.status} / ${phase4Receipt.verification_classification}`, status: "FIELDS DISCORDANT" },
  { title: "Input hash", icon: KeyRound, archived: phase4Receipt.input_sha256 ?? "Non fourni", status: "VALUE PRESERVED; NOT REHASHED" },
  { title: "Output hash", icon: KeyRound, archived: phase4Receipt.output_sha256 ?? "Non fourni", status: "VALUE PRESERVED; NOT REHASHED" },
];

export default function IntegrityPage() {
  return (
    <>
      <PageHeader eyebrow="Assurance des preuves" title="Intégrité" description="Séparez l’état d’exécution, l’intégrité logicielle, la complétude et les validations scientifiques ou métrologiques." />
      <PreviewNotice title="Aucun contrôle indépendant exécuté par le navigateur">
        Les valeurs suivantes viennent d’un reçu archivé. La chaîne, les références précédentes, les hashes et la cohérence n’ont pas été recalculés dans cette interface.
      </PreviewNotice>
      <div className="section-block">
        <div className="section-head"><h2 className="section-title">Dimensions de statut distinctes</h2><span className="pill outline">Archive run-006</span></div>
        <div className="status-grid">
          {dimensions.map((dimension) => <div className="status-tile" key={dimension.title}><div className="status-tile-title">{dimension.title}</div><div className="status-tile-value"><StatusPill tone={dimension.tone}>{dimension.value}</StatusPill></div><div className="status-tile-note">{dimension.note}</div></div>)}
        </div>
      </div>
      <SectionCard title="Constats au niveau des champs archivés" subtitle="Les libellés affichent des valeurs du reçu et l’état de leur contrôle par cette interface.">
        <div className="data-table-wrap"><table className="data-table"><thead><tr><th>Contrôle</th><th>Valeur dans l’archive</th><th>État du contrôle frontend</th></tr></thead><tbody>
          {checks.map(({ title, icon: Icon, archived, status }) => <tr key={title}><td><span style={{ display: "inline-flex", alignItems: "center", gap: 7 }}><Icon size={14} />{title}</span></td><td className="mono">{archived}</td><td><StatusPill tone={status.includes("NOT") ? "amber" : "blue"}>{status}</StatusPill></td></tr>)}
        </tbody></table></div>
        <p className="section-note" style={{ marginTop: 12 }}>Le champ <code>event_chain_valid</code> vaut true dans le JSON original. Ce fait décrit le contenu de l’archive, pas une vérification nouvellement faite ici.</p>
      </SectionCard>
      <div className="grid-two section-block">
        <SectionCard title="Valeurs de hash enregistrées" subtitle="Valeurs textuelles du reçu; aucune opération SHA-256 côté navigateur.">
          <div className="hash-row"><span className="hash-label">input_sha256</span><span className="hash-value">{phase4Receipt.input_sha256 ?? "Non fourni"}</span></div>
          <div className="hash-row"><span className="hash-label">consumed_input_sha256</span><span className="hash-value">{phase4Receipt.consumed_input_sha256 ?? "Non fourni"}</span></div>
          <div className="hash-row"><span className="hash-label">output_sha256</span><span className="hash-value">{phase4Receipt.output_sha256 ?? "Non fourni"}</span></div>
          <div className="preview-banner blue" style={{ marginTop: 11 }}><KeyRound size={15} /><div><strong>Valeurs conservées, non recalculées</strong><p>Le rapport backend requis doit valider l’entrée, la sortie et la chaîne par une source indépendante.</p></div></div>
        </SectionCard>
        <SectionCard title="Étapes requises dans une preuve complète" subtitle="Étape absente visible dans le reçu run-006.">
          <div className="state-card"><ShieldX size={16} /><div><strong>Vérification indépendante absente du reçu</strong><p>Aucun événement de type independent_verification ne figure parmi les événements archivés.</p></div></div>
          <p className="section-note" style={{ marginTop: 12 }}>La liste d’événements est présentée sur la page de détail de trace, avec les étapes absentes conservées dans la chronologie.</p>
        </SectionCard>
      </div>
      <div className="section-block"><SectionCard title="Séquence archivée" subtitle="Chronologie des événements d’origine; l’interface n’en déduit aucun verdict de sécurité."><TraceTimeline /></SectionCard></div>
      <div className="section-block"><UnavailableState title="Rapport backend d’intégrité indisponible">Le dépôt ne fournit aucun endpoint de vérification indépendante. Les résultats backend et les rapports par trace nécessitent un contrat serveur.</UnavailableState></div>
    </>
  );
}
