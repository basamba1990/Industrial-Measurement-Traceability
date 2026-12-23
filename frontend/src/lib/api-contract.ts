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
 * P1 (2026-12-23) : le backend FastAPI `supabase_api.py` expose désormais
 * des routes réelles, vérifiées de bout en bout contre PostgreSQL/Supabase :
 * GET /health, POST /api/v1/imports, GET /api/v1/imports,
 * GET /api/v1/imports/{id}, .../records, .../anomalies, .../report,
 * .../receipt, POST .../verify. Le client navigateur typé est dans
 * `@/lib/imt-api` (session Supabase Auth, clé publishable uniquement).
 * Tant que les variables NEXT_PUBLIC_* ne sont pas définies et que le
 * backend n'est pas déployé, l'interface reste en mode démonstration.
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
  { page: "Dashboard", contract: "Absent", note: "Aucun endpoint de métriques ou de santé." },
  { page: "Measurements", contract: "Absent", note: "Le noyau accepte une mesure en Python; aucune route de liste/détail." },
  { page: "Traces", contract: "Absent", note: "Le magasin mémoire lit les événements par trace/propriétaire; aucune API HTTP." },
  { page: "Integrity", contract: "Absent", note: "Vérification Python locale seulement; aucun endpoint indépendant." },
  { page: "Executions", contract: "Absent", note: "Méthode de service Python; aucun endpoint d’exécution ou de lecture." },
  { page: "MetroPT-3", contract: "CLI/artefact seulement", note: "Le reçu run-006 est archivé dans le dépôt; aucun endpoint de rejeu." },
] as const;
