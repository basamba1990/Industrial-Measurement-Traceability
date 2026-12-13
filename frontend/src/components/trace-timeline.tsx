import { AlertTriangle, Check, ChevronDown, CircleDashed } from "lucide-react";
import { phase4Receipt } from "@/lib/phase4-preview";
import type { Phase4Event } from "@/lib/phase4-preview";

const requiredSteps = [
  { eventType: "acquisition", title: "Acquisition physique", aliases: ["sensor_acquired", "measurement_acquired"] },
  { eventType: "measurement_received", title: "Réception de la mesure" },
  { eventType: "quality_checks_passed", title: "Validation qualité" },
  { eventType: "measurement_normalized", title: "Normalisation" },
  { eventType: "model_input_transmitted", title: "Transmission de l’entrée modèle" },
  { eventType: "model_input_consumed", title: "Consommation de l’entrée" },
  { eventType: "model_output_recorded", title: "Enregistrement de la sortie" },
  { eventType: "independent_verification", title: "Vérification indépendante" },
];

function matchingEvent(step: (typeof requiredSteps)[number], events: Phase4Event[]) {
  return events.find((event) => event.event_type === step.eventType || step.aliases?.includes(event.event_type));
}

export function TraceTimeline({ events = phase4Receipt.evidence_events }: { events?: Phase4Event[] }) {
  return (
    <div className="timeline">
      {requiredSteps.map((step, index) => {
        const event = matchingEvent(step, events);
        return (
          <div className={`timeline-item${event ? "" : " missing"}`} key={step.eventType}>
            <div className="timeline-rail"><span className="timeline-dot" /></div>
            <div className="timeline-body">
              <div className="timeline-title">
                <strong>{String(index + 1).padStart(2, "0")} · {step.title}</strong>
                {event ? <span className="pill green"><Check size={11} /> Présent dans l’archive</span> : <span className="pill amber"><AlertTriangle size={11} /> Absent du reçu</span>}
              </div>
              {event ? (
                <>
                  <div className="timeline-meta">{event.event_type} · séquence {event.sequence} · {event.occurred_at}</div>
                  <span className="hash">ID {event.event_id} · SHA-256 {event.event_hash}</span>
                  <span className="hash">Précédent {event.previous_event_hash ?? "(premier événement)"}</span>
                  <details className="details" style={{ marginTop: 9 }}>
                    <summary><span>Payload complet</span><ChevronDown size={13} /></summary>
                    <div className="details-content"><pre className="json-block">{JSON.stringify(event.payload, null, 2)}</pre></div>
                  </details>
                </>
              ) : (
                <div className="timeline-meta"><CircleDashed size={12} style={{ display: "inline", verticalAlign: "-2px", marginRight: 5 }} />Aucun événement correspondant n’est présent dans le reçu run-006.</div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
