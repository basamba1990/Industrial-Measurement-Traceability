import archivedJson from "@/data/phase4-run-006-receipt.json";

export type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue };
export type JsonObject = Record<string, JsonValue>;

export interface Phase4Event {
  event_id: string;
  trace_id: string;
  owner_id: string;
  sequence: number;
  event_type: string;
  payload: JsonObject;
  occurred_at: string;
  previous_event_hash: string | null;
  event_hash: string;
}

export interface Phase4Receipt {
  trace_id: string;
  status: string;
  verification_classification: string;
  measurement: JsonObject;
  measurement_received: JsonObject | null;
  measurement_validated: JsonObject | null;
  measurement_rejected: JsonObject[];
  transmitted_input: JsonObject | null;
  consumed_input: JsonObject | null;
  recorded_output: JsonObject | null;
  run_id_consistent: boolean;
  model_version: string | null;
  run_id: string | null;
  output: JsonObject | null;
  input_sha256: string | null;
  consumed_input_sha256: string | null;
  output_sha256: string | null;
  event_chain_valid: boolean;
  evidence_events: Phase4Event[];
  missing_evidence: string[];
  inconclusive_reasons: string[];
  runner_id?: string | null;
  runner_id_consistent?: boolean;
  temporal_limits?: JsonObject;
}

export interface Phase4Archive {
  demo_attempt_status: string;
  receive_accepted: boolean;
  runner_invoked: boolean;
  runner_invocation_count: number;
  runner_id: string;
  runner_version: string;
  selected_measurement: {
    source_id: string;
    measurement_id: string;
    quantity: string;
    value: number;
    unit: string;
    observed_at: string;
    synthetic: boolean;
    source_metadata: JsonObject;
  };
  trace_receipt: Phase4Receipt;
}

/**
 * Static copy of the original Phase 4 run-006 JSON. This is a repository archive,
 * not a response from an HTTP endpoint and not a live/persisted PostgreSQL record.
 */
export const phase4Archive = archivedJson as unknown as Phase4Archive;
export const phase4Receipt = phase4Archive.trace_receipt;
export const phase4Measurement = phase4Archive.selected_measurement;
export const previewOrigin = "ARCHIVE PHASE 4 — RUN-006 · DONNÉE HISTORIQUE" as const;
