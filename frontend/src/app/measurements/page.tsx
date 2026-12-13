import { PageHeader } from "@/components/ui";
import { MeasurementExplorer } from "@/components/measurement-explorer";

export default function MeasurementsPage() {
  return (
    <>
      <PageHeader eyebrow="Explorer" title="Mesures" description="Recherchez et filtrez les mesures d’un futur registre backend. L’extrait MetroPT-3 disponible est isolé dans une zone d’aperçu historique." />
      <MeasurementExplorer />
    </>
  );
}
