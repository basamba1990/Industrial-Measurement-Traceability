import type { JsonObject, Phase4Event, Phase4Receipt } from "@/lib/phase4-preview";

/**
 * UI-side port for a future backend adapter. These signatures are not an HTTP
 * schema and do not imply that matching server routes currently exist.
 */
export interface TraceabilityReadPort {
  getDashboardSnapshot(): Promise<DashboardSnapshot>;
  listMeasurements(query?: MeasurementQuery): Promise<MeasurementRecord[]>;
  getMeasurement(id: string): Promise<MeasurementRecord | null>;
  listTraces(query?: TraceQuery): Promise<TraceRecord[]>;
  getTrace(id: string): Promise<TraceDetail | null>;
  getIntegrityReport(traceId: string): Promise<IntegrityReport | null>;
  listExecutions(query?: TraceQuery): Promise<ExecutionRecord[]>;
  getExecution(id: string): Promise<ExecutionRecord | null>;
}

export interface DashboardSnapshot {
  totalTraces: number;
  receivedMeasurements: number;
  verifiedEventChains: number;
  rejectedTraces: number;
  inconclusiveTraces: number;
  serviceHealth: "healthy" | "degraded" | "unavailable";
}

export interface MeasurementQuery {
  source?: string;
  quantity?: string;
  validationStatus?: string;
  operatingMode?: "normal" | "historical_replay";
}

export interface TraceQuery {
  classification?: string;
  operatingMode?: "normal" | "historical_replay";
}

export interface MeasurementRecord {
  measurementId: string;
  sourceId: string;
  quantity: string;
  originalValue: number | string;
  originalUnit: string;
  normalizedValue?: number;
  normalizedUnit?: string;
  rawTimestamp: string;
  timestampTimezoneStatus: string;
  sourceSequence?: number;
  validationStatus: string;
  operatingMode: "normal" | "historical_replay";
  traceId?: string;
  sourceMetadata: JsonObject;
}

export interface TraceRecord {
  traceId: string;
  sourceId?: string;
  measurementId?: string;
  executionId?: string;
  receivedAt?: string;
  verificationClassification?: string;
  operatingMode?: "normal" | "historical_replay";
  origin: "backend" | "phase4_archive";
}

export interface TraceDetail extends TraceRecord {
  events: Phase4Event[];
  receipt: Phase4Receipt;
}

export interface IntegrityReport {
  eventChain: "VERIFIED" | "FAILED" | "INCONCLUSIVE" | "NOT_VERIFIED";
  missingEvents: string[];
  inputHash: "VERIFIED" | "FAILED" | "INCONCLUSIVE" | "NOT_VERIFIED";
  outputHash: "VERIFIED" | "FAILED" | "INCONCLUSIVE" | "NOT_VERIFIED";
  receiptConsistency: "VERIFIED" | "FAILED" | "INCONCLUSIVE" | "NOT_VERIFIED";
  source: "backend" | "phase4_archive";
}

export interface ExecutionRecord {
  executionId: string;
  traceId: string;
  runnerName: string;
  runnerVersion: string;
  executionOutcome: string;
  input: JsonObject | null;
  consumedInput: JsonObject | null;
  output: JsonObject | null;
  inputHash: string | null;
  outputHash: string | null;
  origin: "backend" | "phase4_archive";
}

export type IntegrationState =
  | { state: "unavailable"; reason: "no_verified_http_routes"; detail: string }
  | { state: "configured"; baseUrl: string };

/**
 * P1 exposes FastAPI health/readiness and protected import routes. Their
 * OpenAPI contract exists; only public probes have been exercised from the
 * deployed browser in this task. Do not infer an authenticated production
 * import or end-to-end validation from the route definitions alone.
 */
export const backendIntegration: IntegrationState =
  process.env.NEXT_PUBLIC_IMT_API_URL
    ? { state: "configured", baseUrl: process.env.NEXT_PUBLIC_IMT_API_URL }
    : {
        state: "unavailable",
        reason: "no_verified_http_routes",
        detail:
          "Routes FastAPI P1 définies dans le dépôt, mais backend non configuré côté navigateur (NEXT_PUBLIC_IMT_API_URL absent).",
      };

export const apiPageMatrix = [
  { page: "Dashboard", contract: "Health/readiness + imports si authentifié", note: "Pas d’agrégat anomalies, vérifications ou événements; valeurs affichées indisponibles." },
  { page: "Imports", contract: "P1 FastAPI", note: "Routes protégées pour imports, records, anomalies, report, receipt et verify; parcours de production authentifié non testé sans compte autorisé." },
  { page: "Measurements", contract: "Absent", note: "Aucune route HTTP de liste/détail de mesures dans le contrat déployé." },
  { page: "Traces", contract: "Partiel / archive", note: "Import lié aux IDs de trace; aucun registre général d’événements consommé par cette page." },
  { page: "Integrity", contract: "Vérification par import", note: "La route /verify appartient au flux P1; résultat d’un import de production non testé ici." },
  { page: "Executions", contract: "Absent", note: "Aucune route HTTP d’exécution ou de lecture consommée par cette vue." },
  { page: "MetroPT-3", contract: "Archive locale", note: "Le reçu run-006 est historique; pas de route de rejeu live." },
] as const;
