import { PageHeader } from "@/components/ui";
import { MetroPT3Demo } from "@/components/metropt3-demo";

export default function MetroPT3DemoPage() {
  return (
    <>
      <PageHeader eyebrow="Démonstration publique · archive" title="MetroPT-3 — rejeu historique" description="Lecture locale du reçu Phase 4 conservé dans ce dépôt. Aucun backend, capteur ou flux de mesures en direct n’est relié à cette page." />
      <MetroPT3Demo />
    </>
  );
}
