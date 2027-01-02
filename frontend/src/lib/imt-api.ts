/**
 * Client navigateur pour l'API FastAPI IMT P1 et Supabase Auth.
 *
 * Sécurité navigateur :
 * - seule la clé publishable/anon publique est utilisée côté client
 *   (NEXT_PUBLIC_SUPABASE_ANON_KEY) ; la clé service_role ne doit JAMAIS
 *   apparaître dans le navigateur ni dans le code frontend ;
 * - les écritures passent uniquement par le backend FastAPI : le frontend
 *   n'écrit jamais directement dans les tables `imt` ;
 * - l'organisation n'est jamais choisie par le client pour autoriser un
 *   accès : le backend la résout depuis le profil serveur de l'utilisateur.
 */

export interface ImtImportSummary {
  import_id: string;
  trace_id: string;
  status: string;
  result_status: string | null;
  source_filename: string | null;
  source_sha256_initial: string | null;
  report_sha256: string | null;
  row_count: number | null;
  accepted_count: number | null;
  rejected_count: number | null;
  scientific_project_id?: string | null;
  scientific_schema_id?: string | null;
  scientific_schema_version?: string | null;
  scientific_schema_sha256?: string | null;
  experiment_id?: string | null;
  protocol_id?: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface ImtImportDetail extends ImtImportSummary {
  organization_id: string;
  created_by: string;
  contract_version: string;
  source_sha256_final: string | null;
  source_size_bytes: number | null;
  comparison_pass_count: number | null;
  comparison_fail_count: number | null;
  comparison_not_applicable_count: number | null;
  storage_path: string | null;
}

export interface ImtAnomaly {
  code: string;
  status: string;
  row: number | null;
  column: string | null;
  detail: string;
}

export type ImtReport = Record<string, unknown>;
export type ImtReceipt = Record<string, unknown>;

export interface ImtVerifyResult {
  import_id: string;
  status: string;
  event_chain_valid: boolean;
  report_valid: boolean | null;
  source_hashes_consistent: boolean;
  receipt_verifiable: boolean;
  receipt_hash_valid?: boolean;
  schema_reference_valid?: boolean;
  protocol_reference_valid?: boolean;
  experiment_reference_valid?: boolean;
  event_count: number;
}

export interface ImtCreateImportResult {
  import_id: string;
  trace_id: string;
  status: string;
  result_status?: string | null;
  row_count?: number | null;
  accepted_count?: number | null;
  rejected_count?: number | null;
  scientific_schema?: ImtScientificSchemaReference | null;
  experiment?: ImtExperimentReference | null;
  protocol?: ImtProtocolReference | null;
  excel_source?: { source_format: string; excel_sheet: string; source_file_sha256: string } | null;
}

export interface ImtScientificSchemaReference {
  project_id: string;
  scientific_schema_id: string;
  schema_id: string;
  version: string;
  schema_sha256: string;
  contract_version: string;
}

export interface ImtProtocolReference {
  protocol_id: string;
  code: string;
  version: string;
  protocol_sha256: string;
  contract_version: string;
}

export interface ImtExperimentReference {
  experiment_id: string;
  code: string;
  project_id: string;
  protocol_id: string;
  protocol_version: string;
  scientific_schema_id: string | null;
  scientific_schema_version: string | null;
  scientific_schema_sha256: string | null;
}

export interface ImtProtocol {
  protocol_id: string;
  organization_id: string;
  project_id: string;
  code: string;
  version: string;
  title: string;
  description: string | null;
  contract_version: string;
  protocol_sha256: string;
  status: string;
  protocol: Record<string, unknown>;
  created_at: string;
}

export interface ImtExperiment {
  experiment_id: string;
  organization_id: string;
  project_id: string;
  protocol_id: string;
  protocol_version: string;
  scientific_schema_id: string | null;
  scientific_schema_version: string | null;
  scientific_schema_sha256: string | null;
  code: string;
  title: string;
  status: string;
  started_on: string | null;
  ended_on: string | null;
  created_at: string;
}

export interface ImtProtocolPayload {
  code: string;
  version: string;
  title: string;
  description?: string | null;
  status?: string;
  contract_version?: string;
  protocol: Record<string, unknown>;
}

export interface ImtExperimentPayload {
  project_id: string;
  protocol_id: string;
  code: string;
  title: string;
  status?: string;
  started_on?: string | null;
  ended_on?: string | null;
  scientific_schema_id?: string | null;
}

export interface ImtScientificSchema {
  scientific_schema_id: string;
  organization_id: string;
  project_id: string;
  schema_id: string;
  version: string;
  discipline_id: string;
  title: string;
  contract_version: string;
  schema_sha256: string;
  schema: Record<string, unknown>;
  created_at: string;
}

export interface AuthSession {
  accessToken: string;
  refreshToken: string;
  expiresAt: number;
  email: string;
}

export class ImtApiError extends Error {
  readonly status: number;
  readonly code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const SUPABASE_URL = (process.env.NEXT_PUBLIC_SUPABASE_URL ?? "").replace(/\/$/, "");
const SUPABASE_ANON_KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? "";
const API_BASE = (process.env.NEXT_PUBLIC_IMT_API_URL ?? "").replace(/\/$/, "");

export const authConfigured = Boolean(SUPABASE_URL && SUPABASE_ANON_KEY);
export const apiConfigured = Boolean(API_BASE);

export interface BackendHealth {
  api: "available" | "unavailable" | "not_configured";
  database: "ready" | "unavailable" | "not_configured";
}

/** Public health probes contain status only; response bodies are never surfaced to the UI. */
export async function checkBackendHealth(): Promise<BackendHealth> {
  if (!apiConfigured) return { api: "not_configured", database: "not_configured" };
  const probe = async (path: string, expected: string): Promise<boolean> => {
    try {
      const response = await fetch(`${API_BASE}${path}`, { cache: "no-store" });
      if (!response.ok) return false;
      const body = (await response.json()) as { status?: unknown };
      return body.status === expected;
    } catch { return false; }
  };
  const [api, database] = await Promise.all([probe("/health", "ok"), probe("/ready", "ready")]);
  return { api: api ? "available" : "unavailable", database: database ? "ready" : "unavailable" };
}

const SESSION_KEY = "imt.supabase.session.v1";

export function loadStoredSession(): AuthSession | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(SESSION_KEY) ?? window.localStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AuthSession;
    if (!parsed.accessToken || !parsed.refreshToken || !Number.isFinite(parsed.expiresAt) || !parsed.email) return null;
    if (!window.sessionStorage.getItem(SESSION_KEY)) {
      window.sessionStorage.setItem(SESSION_KEY, JSON.stringify(parsed));
      window.localStorage.removeItem(SESSION_KEY);
    }
    return parsed;
  } catch {
    return null;
  }
}

export function storeSession(session: AuthSession | null): void {
  if (typeof window === "undefined") return;
  if (session) window.sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
  else window.sessionStorage.removeItem(SESSION_KEY);
  window.localStorage.removeItem(SESSION_KEY);
}

type RefreshFlight = { refreshToken: string; promise: Promise<AuthSession | null> };
let refreshInFlight: RefreshFlight | null = null;

async function refreshSession(session: AuthSession): Promise<AuthSession | null> {
  if (!authConfigured || !session.refreshToken) return null;
  if (refreshInFlight?.refreshToken === session.refreshToken) return refreshInFlight.promise;
  const promise = (async () => {
    try {
      const response = await fetch(`${SUPABASE_URL}/auth/v1/token?grant_type=refresh_token`, {
        method: "POST",
        headers: { apikey: SUPABASE_ANON_KEY, "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: session.refreshToken }),
      });
      if (!response.ok) {
        if (loadStoredSession()?.refreshToken === session.refreshToken) storeSession(null);
        return null;
      }
      const body = (await response.json()) as {
        access_token: string;
        refresh_token: string;
        expires_in: number;
        user?: { email?: string };
      };
      const next: AuthSession = {
        accessToken: body.access_token,
        refreshToken: body.refresh_token,
        expiresAt: Date.now() + body.expires_in * 1000,
        email: body.user?.email ?? session.email,
      };
      if (loadStoredSession()?.refreshToken !== session.refreshToken) return null;
      storeSession(next);
      return next;
    } catch {
      // Keep the current session if its access token has not yet expired.
      if (loadStoredSession()?.refreshToken !== session.refreshToken) return null;
      return session.expiresAt > Date.now() ? session : null;
    } finally {
      if (refreshInFlight?.refreshToken === session.refreshToken) refreshInFlight = null;
    }
  })();
  refreshInFlight = { refreshToken: session.refreshToken, promise };
  return promise;
}

export async function restoreSession(session = loadStoredSession()): Promise<AuthSession | null> {
  if (!session) return null;
  if (session.expiresAt > Date.now() + 60_000) return session;
  const renewed = await refreshSession(session);
  if (!renewed && loadStoredSession()?.refreshToken === session.refreshToken) storeSession(null);
  return renewed;
}

type ErrorContext = "auth" | "api";

function normalizeErrorCode(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const normalized = value.trim().toLowerCase();
  if (/^[a-z0-9_]{1,64}$/.test(normalized)) return normalized;
  const message = normalized.replace(/[.!]+$/g, "").replace(/\s+/g, " ");
  if (message === "invalid login credentials" || message === "user not found") return "invalid_credentials";
  if (message === "email not confirmed") return "email_not_confirmed";
  if (message === "user is banned" || message === "user banned") return "user_banned";
  if (message === "email rate limit exceeded" || message === "too many requests") return "rate_limit";
  if (message === "user already registered" || message === "user already exists") return "user_already_exists";
  if (message === "password should be at least 6 characters") return "weak_password";
  if (message === "signups not allowed for this instance") return "signup_disabled";
  return null;
}

async function parseError(response: Response, context: ErrorContext = "api"): Promise<ImtApiError> {
  let code = "unknown_error";
  let safeMessage = `La requête a échoué (HTTP ${response.status}). Réessayez; si le problème persiste, transmettez le code ${response.status} au support.`;
  try {
    const body = (await response.json()) as {
      detail?: unknown;
      error?: unknown;
      error_code?: unknown;
      code?: unknown;
      msg?: unknown;
      message?: unknown;
      error_description?: unknown;
    };
    const detail = body?.detail;
    const detailObject = detail && typeof detail === "object" ? detail as { error?: unknown; code?: unknown } : null;
    const candidates = [
      body.error_code, body.code, detailObject?.error, detailObject?.code,
      body.error, detail, body.msg, body.error_description, body.message,
    ];
    for (const candidate of candidates) {
      const normalizedCode = normalizeErrorCode(candidate);
      if (normalizedCode) { code = normalizedCode; break; }
    }
  } catch {
    /* Ne jamais afficher un corps arbitraire qui pourrait contenir des détails internes. */
  }
  const friendly: Record<string, string> = {
    invalid_credentials: "Adresse courriel ou mot de passe incorrect.",
    invalid_grant: "Adresse courriel ou mot de passe incorrect.",
    email_not_confirmed: "Confirmez votre adresse courriel avant de vous connecter.",
    user_banned: "Ce compte est temporairement indisponible. Contactez un administrateur.",
    user_already_exists: "Un compte existe déjà pour cette adresse courriel. Connectez-vous ou utilisez une autre adresse.",
    weak_password: "Mot de passe trop court. Utilisez au moins 6 caractères, idéalement une phrase de passe unique.",
    signup_disabled: "Les inscriptions publiques sont désactivées pour ce projet. Contactez un administrateur.",
    rate_limit: "Trop de tentatives. Patientez avant de réessayer.",
    over_request_rate_limit: "Trop de tentatives. Patientez avant de réessayer.",
    over_email_send_rate_limit: "Trop de tentatives. Patientez avant de réessayer.",
    unauthorized: "Session absente ou expirée. Reconnectez-vous.",
    no_organization_membership:
      "Aucune organisation n'est associée à ce compte. Contactez un administrateur.",
    organization_not_authorized:
      "Vous n'appartenez pas à l'organisation demandée.",
    organization_id_required:
      "Plusieurs organisations sont associées à ce compte ; sélection requise côté backend.",
    monitoring_project_not_found: "Projet introuvable ou non accessible pour votre organisation.",
    scientific_schema_not_found: "Schéma scientifique introuvable ou non accessible pour votre organisation/projet.",
    scientific_schema_version_exists: "Cette version de schéma existe déjà. Créez une nouvelle version sémantique.",
    invalid_scientific_schema: "Le schéma ne respecte pas le contrat scientifique versionné.",
    scientific_schema_mapping_invalid: "Le mapping CSV ne correspond pas aux champs, types ou unités du schéma.",
    scientific_link_required: "Sélectionnez ensemble un projet et un schéma versionné, ou aucun des deux.",
    protocol_not_found: "Protocole introuvable ou non accessible pour votre organisation.",
    experiment_not_found: "Expérimentation introuvable ou non accessible pour votre organisation.",
    protocol_version_exists: "Cette version de protocole existe déjà. Créez une nouvelle version sémantique.",
    experiment_code_exists: "Ce code d’expérimentation existe déjà dans le projet.",
    invalid_protocol: "Le protocole ne respecte pas le contrat imt-protocol.v1 (code, version X.Y.Z, titre, contenu borné).",
    invalid_experiment: "L’expérimentation est invalide : vérifiez projet, code, titre, statut et dates.",
    experiment_protocol_mismatch: "Le protocole sélectionné ne correspond pas au projet ou à la version attendue.",
    experiment_schema_mismatch: "Le schéma sélectionné ne correspond pas au projet ou à l’expérimentation.",
    experiment_link_required: "Sélectionnez ensemble une expérimentation et son protocole, ou aucun des deux.",
    import_not_found: "Import introuvable ou non accessible pour votre organisation.",
    report_not_found: "Rapport non disponible pour cet import.",
    receipt_not_found: "Reçu de traçabilité non disponible pour cet import.",
    invalid_import_spec: "Spécification CSV invalide ou fichier non conforme.",
    spec_required: "La spécification d’import est requise avec le fichier CSV.",
    csv_file_required: "Choisissez un fichier CSV avant de lancer l’import.",
    csv_required: "Le contenu CSV est requis.",
    invalid_json: "Le corps envoyé n’est pas un JSON valide.",
    invalid_request: "La requête ne respecte pas le format attendu par le backend.",
    file_too_large: "Fichier trop volumineux (limite 25 Mio).",
  };
  if (friendly[code]) safeMessage = friendly[code];
  else if (context === "auth" && response.status === 400) safeMessage = "Authentification refusée (HTTP 400). Vérifiez les informations saisies ou contactez l’administrateur du compte.";
  else if (response.status === 400) safeMessage = "La requête a été refusée comme invalide (HTTP 400). Vérifiez le fichier et la spécification d’import.";
  else if (response.status === 422) safeMessage = "Le fichier ou la spécification ne respecte pas le contrat d’import (HTTP 422). Vérifiez les colonnes et les types.";
  else if (response.status === 503) safeMessage = "Le service est temporairement indisponible. Réessayez plus tard.";
  return new ImtApiError(response.status, code, safeMessage);
}

export interface SignUpRequest {
  fullName: string;
  email: string;
  password: string;
  /** Nom libre de l’organisation demandée. Il ne sélectionne aucune organisation existante. */
  requestedOrganizationName: string;
}

export interface SignUpResult {
  /** true quand Supabase a immédiatement retourné une session utilisable. */
  hasSession: boolean;
  /** true quand une confirmation par courriel reste nécessaire avant connexion. */
  requiresEmailConfirmation: boolean;
  userId: string | null;
  email: string;
}

function toAuthSession(body: {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  user?: { email?: string };
}, fallbackEmail: string): AuthSession {
  return {
    accessToken: body.access_token,
    refreshToken: body.refresh_token,
    expiresAt: Date.now() + body.expires_in * 1000,
    email: body.user?.email ?? fallbackEmail,
  };
}

/**
 * Crée un compte Supabase Auth par courriel/mot de passe.
 *
 * Sécurité : seuls le nom complet et le nom d’organisation demandée sont
 * transmis comme métadonnées affichables. Aucun rôle, aucune organisation_id
 * et aucun statut d’activation ne sont envoyés; l’association réelle à une
 * organisation reste une décision backend/admin via imt.profiles.
 */
export async function signUpWithPassword(request: SignUpRequest): Promise<SignUpResult> {
  if (!authConfigured) {
    throw new ImtApiError(0, "auth_not_configured", "Configuration Supabase Auth absente côté frontend.");
  }
  const email = request.email.trim().toLowerCase();
  let response: Response;
  try {
    const origin = typeof window !== "undefined" && window.location?.origin && window.location.origin !== "null"
      ? window.location.origin
      : null;
    response = await fetch(`${SUPABASE_URL}/auth/v1/signup`, {
      method: "POST",
      headers: { apikey: SUPABASE_ANON_KEY, "Content-Type": "application/json" },
      body: JSON.stringify({
        email,
        password: request.password,
        data: {
          full_name: request.fullName.trim(),
          requested_organization_name: request.requestedOrganizationName.trim(),
        },
        ...(origin ? { options: { emailRedirectTo: `${origin}/imports` } } : {}),
      }),
    });
  } catch {
    throw new ImtApiError(0, "network_error", "Réseau injoignable : vérifiez la connexion et l’URL Supabase.");
  }
  if (!response.ok) throw await parseError(response, "auth");
  const body = (await response.json()) as {
    access_token?: string;
    refresh_token?: string;
    expires_in?: number;
    user?: { id?: string; email?: string } | null;
  };
  const hasSession = Boolean(body.access_token && body.refresh_token && body.expires_in);
  if (hasSession) {
    storeSession(toAuthSession(body as {
      access_token: string;
      refresh_token: string;
      expires_in: number;
      user?: { email?: string };
    }, email));
  }
  return {
    hasSession,
    requiresEmailConfirmation: !hasSession,
    userId: body.user?.id ?? null,
    email: body.user?.email ?? email,
  };
}

/** Connexion Supabase Auth par mot de passe (clé publishable uniquement). */
export async function signInWithPassword(
  email: string,
  password: string,
): Promise<AuthSession> {
  if (!authConfigured) {
    throw new ImtApiError(0, "auth_not_configured", "Configuration Supabase Auth absente côté frontend.");
  }
  let response: Response;
  try {
    response = await fetch(`${SUPABASE_URL}/auth/v1/token?grant_type=password`, {
      method: "POST",
      headers: { apikey: SUPABASE_ANON_KEY, "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
  } catch {
    throw new ImtApiError(0, "network_error", "Réseau injoignable : vérifiez la connexion et l'URL Supabase.");
  }
  if (!response.ok) throw await parseError(response, "auth");
  const body = (await response.json()) as {
    access_token: string;
    refresh_token: string;
    expires_in: number;
    user?: { email?: string };
  };
  const session = toAuthSession(body, email);
  storeSession(session);
  return session;
}

export async function signOut(session = loadStoredSession()): Promise<void> {
  storeSession(null);
  if (!session || !authConfigured) return;
  try {
    await fetch(`${SUPABASE_URL}/auth/v1/logout`, {
      method: "POST",
      headers: {
        apikey: SUPABASE_ANON_KEY,
        Authorization: `Bearer ${session.accessToken}`,
      },
    });
  } catch {
    // Local credentials are already removed even if revocation is unreachable.
  }
}

async function apiFetch<T>(path: string, accessToken: string, init?: RequestInit): Promise<T> {
  if (!apiConfigured) {
    throw new ImtApiError(0, "api_not_configured", "URL du backend FastAPI absente (NEXT_PUBLIC_IMT_API_URL).");
  }
  const stored = loadStoredSession();
  let token = accessToken;
  if (stored && stored.expiresAt <= Date.now() + 60_000) {
    const renewed = await restoreSession(stored);
    if (!renewed) {
      throw new ImtApiError(401, "unauthorized", "Session absente ou expirée. Reconnectez-vous.");
    }
    token = renewed.accessToken;
  } else if (stored && stored.accessToken !== accessToken) {
    // A prior request may have refreshed the persisted session while this
    // component still holds the previous token in React state.
    token = stored.accessToken;
  }
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new ImtApiError(0, "network_error", "Backend FastAPI injoignable. Vérifiez NEXT_PUBLIC_IMT_API_URL.");
  }
  if (!response.ok) throw await parseError(response);
  return (await response.json()) as T;
}

export async function listImports(accessToken: string): Promise<ImtImportSummary[]> {
  const data = await apiFetch<{ imports: ImtImportSummary[] }>("/api/v1/imports", accessToken);
  return data.imports ?? [];
}

/** Multipart FastAPI: fichier, mapping et, en option, références projet/schéma. */
export function buildImportFormData(
  file: File,
  spec: string,
  schemaLink?: { project_id: string; scientific_schema_id: string },
  experimentLink?: { experiment_id: string; protocol_id: string },
): FormData {
  const form = new FormData();
  form.append("file", file, file.name);
  form.append("spec", spec);
  if (schemaLink) {
    form.append("project_id", schemaLink.project_id);
    form.append("scientific_schema_id", schemaLink.scientific_schema_id);
  }
  if (experimentLink) {
    form.append("experiment_id", experimentLink.experiment_id);
    form.append("protocol_id", experimentLink.protocol_id);
  }
  return form;
}

export async function createImport(
  accessToken: string,
  file: File,
  spec: string,
  schemaLink?: { project_id: string; scientific_schema_id: string },
  experimentLink?: { experiment_id: string; protocol_id: string },
): Promise<ImtCreateImportResult> {
  return apiFetch<ImtCreateImportResult>("/api/v1/imports", accessToken, {
    method: "POST",
    body: buildImportFormData(file, spec, schemaLink, experimentLink),
  });
}

export async function listScientificSchemas(accessToken: string, projectId: string): Promise<ImtScientificSchema[]> {
  const query = new URLSearchParams({ project_id: projectId });
  const data = await apiFetch<{ schemas: ImtScientificSchema[] }>(
    `/api/v1/scientific-schemas?${query.toString()}`, accessToken,
  );
  return data.schemas ?? [];
}

export async function createScientificSchema(
  accessToken: string,
  projectId: string,
  schema: Record<string, unknown>,
): Promise<ImtScientificSchema> {
  return apiFetch<ImtScientificSchema>("/api/v1/scientific-schemas", accessToken, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_id: projectId, schema }),
  });
}

export async function listProtocols(accessToken: string, projectId: string): Promise<ImtProtocol[]> {
  const query = new URLSearchParams({ project_id: projectId });
  const data = await apiFetch<{ protocols: ImtProtocol[] }>(
    `/api/v1/protocols?${query.toString()}`, accessToken,
  );
  return data.protocols ?? [];
}

export async function getProtocol(accessToken: string, protocolId: string): Promise<ImtProtocol> {
  return apiFetch<ImtProtocol>(`/api/v1/protocols/${encodeURIComponent(protocolId)}`, accessToken);
}

export async function createProtocol(
  accessToken: string,
  projectId: string,
  payload: ImtProtocolPayload,
): Promise<ImtProtocol> {
  return apiFetch<ImtProtocol>("/api/v1/protocols", accessToken, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_id: projectId, ...payload }),
  });
}

export async function listExperiments(accessToken: string, projectId: string): Promise<ImtExperiment[]> {
  const query = new URLSearchParams({ project_id: projectId });
  const data = await apiFetch<{ experiments: ImtExperiment[] }>(
    `/api/v1/experiments?${query.toString()}`, accessToken,
  );
  return data.experiments ?? [];
}

export async function getExperiment(accessToken: string, experimentId: string): Promise<ImtExperiment> {
  return apiFetch<ImtExperiment>(`/api/v1/experiments/${encodeURIComponent(experimentId)}`, accessToken);
}

export async function createExperiment(
  accessToken: string,
  payload: ImtExperimentPayload,
): Promise<ImtExperiment> {
  return apiFetch<ImtExperiment>("/api/v1/experiments", accessToken, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function getImport(accessToken: string, importId: string): Promise<ImtImportDetail> {
  return apiFetch<ImtImportDetail>(`/api/v1/imports/${importId}`, accessToken);
}

export async function listAnomalies(accessToken: string, importId: string): Promise<ImtAnomaly[]> {
  const data = await apiFetch<{ anomalies: ImtAnomaly[] }>(
    `/api/v1/imports/${importId}/anomalies`,
    accessToken,
  );
  return data.anomalies ?? [];
}

export async function getReport(accessToken: string, importId: string): Promise<ImtReport> {
  return apiFetch<ImtReport>(`/api/v1/imports/${importId}/report`, accessToken);
}

export async function getReceipt(accessToken: string, importId: string): Promise<ImtReceipt> {
  return apiFetch<ImtReceipt>(`/api/v1/imports/${importId}/receipt`, accessToken);
}

export async function verifyImport(accessToken: string, importId: string): Promise<ImtVerifyResult> {
  return apiFetch<ImtVerifyResult>(`/api/v1/imports/${importId}/verify`, accessToken, {
    method: "POST",
  });
}

// ---------------------------------------------------------------------------
// Démonstrateur scientifique mil — données synthétiques fictives uniquement.
// Tous les appels passent par le backend ; aucun calcul scientifique n'est
// effectué dans le navigateur.
// ---------------------------------------------------------------------------

export interface ExcelSheetPreview {
  name: string;
  headers: string[];
  preview: unknown[][];
  max_row: number | null;
  max_column: number | null;
}

export interface MilletDemoSeed {
  synthetic_notice: string;
  classification: string;
  organization_id: string;
  project_id: string;
  project_code: string;
  protocol_id: string;
  protocol_code: string;
  protocol_display_code: string;
  protocol_version: string;
  scientific_schema_id: string;
  schema_id: string;
  schema_version: string;
  experiment_id: string;
  experiment_code: string;
}

export interface MilletQualityCheck {
  category: string;
  code: string;
  status: string;
  severity: string;
  row: number | null;
  column: string | null;
  detail: string;
  recommendation: string;
}

export interface MilletQualityReport {
  synthetic_notice: string;
  classification: string;
  import_id: string | null;
  status: string;
  counts: Record<string, unknown>;
  thresholds_documented: unknown[];
  corrections_applied: unknown[];
  records_removed: number;
  checks: MilletQualityCheck[];
}

export interface MilletDescriptive {
  n: number;
  mean: number;
  median: number;
  sd: number;
  variance: number;
  min: number;
  max: number;
  q1: number;
  q3: number;
  cv_percent: number | null;
  mean_ci95?: [number, number];
}

export interface MilletAnalysis {
  synthetic_notice: string;
  classification: string;
  provenance: Record<string, unknown>;
  descriptive_global: Record<string, MilletDescriptive>;
  descriptive_by_treatment: Record<string, Record<string, MilletDescriptive>>;
  growth_series: Record<string, Array<Record<string, unknown>>>;
  yield_final: { n_plots_with_yield: number; by_treatment: Record<string, MilletDescriptive | null> };
  anova: Record<string, unknown> | null;
  pairwise: Record<string, unknown> | null;
  pairwise_vs_reference?: unknown[];
  limits: string[];
}

export interface MilletIndicator {
  code: string;
  name: string;
  definition: string;
  unit: string | null;
  method: string;
  source: string;
  target: number | null;
  actual: number | null;
  gap: number | null;
  value_origin: string;
  is_demo: boolean;
}

export interface MilletDemoIndicators {
  synthetic_notice: string;
  classification: string;
  indicators: MilletIndicator[];
  activities: Array<Record<string, unknown>>;
  imports_count: number;
  limits: string[];
}

export function buildExcelImportFormData(
  file: File,
  spec: string,
  links: { project_id: string; scientific_schema_id: string; experiment_id: string; protocol_id: string },
  excelSheet: string,
): FormData {
  const form = buildImportFormData(
    file, spec,
    { project_id: links.project_id, scientific_schema_id: links.scientific_schema_id },
    { experiment_id: links.experiment_id, protocol_id: links.protocol_id },
  );
  form.append("excel_sheet", excelSheet);
  return form;
}

export async function createExcelImport(
  accessToken: string,
  file: File,
  spec: string,
  links: { project_id: string; scientific_schema_id: string; experiment_id: string; protocol_id: string },
  excelSheet: string,
): Promise<ImtCreateImportResult> {
  return apiFetch<ImtCreateImportResult>("/api/v1/imports", accessToken, {
    method: "POST",
    body: buildExcelImportFormData(file, spec, links, excelSheet),
  });
}

export async function inspectExcelWorkbook(accessToken: string, file: File): Promise<{ sheets: ExcelSheetPreview[] }> {
  const form = new FormData();
  form.append("file", file, file.name);
  return apiFetch<{ sheets: ExcelSheetPreview[] }>("/api/v1/imports/inspect", accessToken, {
    method: "POST",
    body: form,
  });
}

export async function seedMilletDemo(accessToken: string): Promise<MilletDemoSeed> {
  return apiFetch<MilletDemoSeed>("/api/v1/millet-demo/seed", accessToken, { method: "POST" });
}

export async function getMilletQuality(accessToken: string, importId: string): Promise<MilletQualityReport> {
  return apiFetch<MilletQualityReport>(`/api/v1/imports/${importId}/quality`, accessToken);
}

export async function runMilletAnalysis(accessToken: string, importId: string): Promise<MilletAnalysis> {
  return apiFetch<MilletAnalysis>(`/api/v1/imports/${importId}/analysis`, accessToken, { method: "POST" });
}

export async function getMilletIndicators(accessToken: string, projectId: string): Promise<MilletDemoIndicators> {
  return apiFetch<MilletDemoIndicators>(`/api/v1/millet-demo/projects/${projectId}/indicators`, accessToken);
}

/** Téléchargement binaire (classeur démo ou rapport PDF) via le backend authentifié. */
export async function downloadMilletBinary(
  accessToken: string,
  path: string,
  init?: RequestInit,
): Promise<{ blob: Blob; sha256: string | null }> {
  if (!apiConfigured) {
    throw new ImtApiError(0, "api_not_configured", "URL du backend FastAPI absente (NEXT_PUBLIC_IMT_API_URL).");
  }
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { Authorization: `Bearer ${accessToken}`, ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ImtApiError(0, "network_error", "Backend FastAPI injoignable. Vérifiez NEXT_PUBLIC_IMT_API_URL.");
  }
  if (!response.ok) throw await parseError(response);
  return { blob: await response.blob(), sha256: response.headers.get("x-report-sha256") };
}

// ---------------------------------------------------------------------------
// Monitoring & Evaluation module (research projects)
// ---------------------------------------------------------------------------

export interface MonitoringProject {
  id: string;
  code: string | null;
  name: string;
  description: string | null;
  region: string | null;
  start_date: string | null;
  end_date: string | null;
  status: string;
  manager?: string | null;
  is_demo?: boolean;
}

export interface MonitoringIndicatorSummary {
  indicator_id: string | null;
  project_id: string | null;
  name: string;
  description?: string | null;
  category?: string | null;
  unit: string | null;
  direction?: "higher" | "lower_is_better";
  periodicity?: string | null;
  method?: string | null;
  data_source_id?: string | null;
  period: string | null;
  target_value: number | null;
  actual_value: number | null;
  gap: number | null;
  achievement_rate: number | null;
  achievement_band: string;
  observation_count: number;
  regions_covered: string[];
}

export interface MonitoringQualityIssue {
  code: string;
  entity_type: string;
  entity_id: string | null;
  detail: string;
  severity: string;
  status: string;
}

export interface MonitoringOverview {
  organization_id: string;
  project_count: number;
  indicator_count: number;
  observation_count: number;
  data_source_count: number;
  mean_achievement_rate: number | null;
  projects: Array<{
    project_id: string | null;
    code: string | null;
    name: string;
    region: string | null;
    status: string;
    indicator_count: number;
    mean_achievement_rate: number | null;
    bands: Record<string, number>;
    summaries: MonitoringIndicatorSummary[];
  }>;
  regional_comparison: Array<{
    region: string;
    indicator_count: number;
    mean_achievement_rate: number | null;
  }>;
}

export async function getMonitoringOverview(
  accessToken: string,
  filters: { project_id?: string; region?: string; period?: string } = {},
): Promise<MonitoringOverview> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value) params.set(key, value);
  }
  const query = params.size ? `?${params.toString()}` : "";
  return apiFetch<MonitoringOverview>(`/api/v1/monitoring/overview${query}`, accessToken);
}

export async function listMonitoringProjects(accessToken: string): Promise<MonitoringProject[]> {
  const data = await apiFetch<{ projects: MonitoringProject[] }>(
    "/api/v1/monitoring/projects",
    accessToken,
  );
  return data.projects ?? [];
}

export async function createMonitoringProject(
  accessToken: string,
  payload: { code?: string; name: string; description?: string; region?: string; start_date?: string; end_date?: string; manager?: string; status?: string },
): Promise<MonitoringProject> {
  return apiFetch<MonitoringProject>("/api/v1/monitoring/projects", accessToken, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function listMonitoringIndicators(
  accessToken: string,
): Promise<MonitoringIndicatorSummary[]> {
  const data = await apiFetch<{ indicators: MonitoringIndicatorSummary[] }>(
    "/api/v1/monitoring/indicators",
    accessToken,
  );
  return data.indicators ?? [];
}

export interface MonitoringDataSource {
  id: string;
  name: string;
  method?: string | null;
  description?: string | null;
  is_demo?: boolean;
}

export interface MonitoringObservation {
  id: string;
  indicator_id: string;
  period: string | null;
  region: string | null;
  value: number | null;
  source_id: string | null;
  notes: string | null;
  is_demo?: boolean;
}

async function monitoringPost<T>(path: string, accessToken: string, payload: unknown): Promise<T> {
  return apiFetch<T>(path, accessToken, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function createMonitoringIndicator(accessToken: string, payload: {
  project_id: string; name: string; description?: string; category?: string; unit?: string;
  target_value?: number | null; actual_value?: number | null; period?: string;
  periodicity?: string; method?: string; data_source_id?: string;
  direction?: "higher" | "lower_is_better";
}): Promise<MonitoringIndicatorSummary> {
  return monitoringPost("/api/v1/monitoring/indicators", accessToken, payload);
}

export async function listMonitoringDataSources(accessToken: string): Promise<MonitoringDataSource[]> {
  const data = await apiFetch<{ data_sources: MonitoringDataSource[] }>("/api/v1/monitoring/data-sources", accessToken);
  return data.data_sources ?? [];
}

export async function createMonitoringDataSource(accessToken: string, payload: {
  name: string; method?: string; description?: string;
}): Promise<MonitoringDataSource> {
  return monitoringPost("/api/v1/monitoring/data-sources", accessToken, payload);
}

export async function listMonitoringObservations(accessToken: string): Promise<MonitoringObservation[]> {
  const data = await apiFetch<{ observations: MonitoringObservation[] }>("/api/v1/monitoring/observations", accessToken);
  return data.observations ?? [];
}

export async function createMonitoringObservation(accessToken: string, payload: {
  indicator_id: string; period?: string; region?: string; value: number | null; source_id?: string; notes?: string;
}): Promise<MonitoringObservation> {
  return monitoringPost("/api/v1/monitoring/observations", accessToken, payload);
}

export async function getMonitoringQuality(accessToken: string): Promise<{
  issue_count: number;
  issues: MonitoringQualityIssue[];
}> {
  return apiFetch("/api/v1/monitoring/quality", accessToken);
}

export async function seedMonitoringDemo(accessToken: string): Promise<{
  seeded: boolean;
  counts?: Record<string, number>;
}> {
  return apiFetch("/api/v1/monitoring/demo/seed", accessToken, { method: "POST" });
}

export function monitoringExportUrl(kind: string): string {
  return `${API_BASE}/api/v1/monitoring/export/${kind}.csv`;
}

const MONITORING_ERRORS: Record<string, string> = {
  monitoring_project_not_found: "Projet introuvable ou non accessible pour votre organisation.",
  monitoring_export_not_found: "Export introuvable pour votre organisation.",
  invalid_project: "Projet invalide : vérifiez le nom et le statut.",
  invalid_indicator: "Indicateur invalide : vérifiez le nom et les valeurs.",
  invalid_observation: "Observation invalide : vérifiez la période, la valeur et la source.",
  invalid_data_source: "Source invalide : un nom est requis.",
  monitoring_indicator_not_found: "Indicateur introuvable ou non accessible pour votre organisation.",
};

export function monitoringErrorMessage(error: unknown): string {
  if (error instanceof ImtApiError) {
    return MONITORING_ERRORS[error.code] ?? error.message;
  }
  return "Erreur inattendue lors de l’appel au module Monitoring & Evaluation.";
}

// ---------------------------------------------------------------------------
// Organization onboarding & governance
// ---------------------------------------------------------------------------
export interface OnboardingRecord { id: string; [key: string]: unknown }
export interface OrganizationRecord extends OnboardingRecord { name?: string; display_name?: string; slug?: string }
export interface OrganizationRequestInput {
  name: string; short_name?: string; organization_type: string; country: string; city: string;
  address?: string; industry: string; website?: string; professional_email: string;
  requester_name: string; requester_title: string; reason?: string;
}
export interface MembershipRequestInput { organization_id: string; message?: string }
export interface InvitationInput { organization_id: string; email: string; role?: string }
export interface DecisionInput { decision: "approve" | "reject"; reason?: string }
export interface MemberUpdateInput { role?: "admin" | "member" | "viewer"; is_active?: boolean }

async function onboardingList<T extends OnboardingRecord>(path: string, accessToken: string, key: string): Promise<T[]> {
  const result = await apiFetch<Record<string, unknown> | T[]>(`/api/v1/onboarding${path}`, accessToken);
  if (Array.isArray(result)) return result as T[];
  const rows = result[key];
  if (!Array.isArray(rows)) throw new ImtApiError(200, "onboarding_contract_mismatch", `Réponse backend inattendue pour ${path} : champ « ${key} » absent.`);
  return rows as T[];
}
async function onboardingPost<T>(path: string, accessToken: string, payload?: unknown): Promise<T> {
  return apiFetch<T>(`/api/v1/onboarding${path}`, accessToken, {
    method: "POST",
    ...(payload === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }),
  });
}
export const listOrganizations = (token: string) => onboardingList<OrganizationRecord>("/organizations", token, "organizations");
export const createOrganizationRequest = (token: string, input: OrganizationRequestInput) => onboardingPost<OnboardingRecord>("/organization-requests", token, input);
export const listMyOrganizationRequests = (token: string) => onboardingList("/organization-requests/mine", token, "requests");
export const listPendingOrganizationRequests = (token: string) => onboardingList("/organization-requests/pending", token, "requests");
export const cancelOrganizationRequest = (token: string, id: string) => onboardingPost<OnboardingRecord>(`/organization-requests/${encodeURIComponent(id)}/cancel`, token);
export const decideOrganizationRequest = (token: string, id: string, input: DecisionInput) => onboardingPost<OnboardingRecord>(`/organization-requests/${encodeURIComponent(id)}/decision`, token, input);
export async function searchOrganizations(token: string, query: string): Promise<OrganizationRecord[]> {
  const params = new URLSearchParams({ q: query });
  return onboardingList(`/organizations/search?${params}`, token, "organizations");
}
export const createMembershipRequest = (token: string, input: MembershipRequestInput) => onboardingPost<OnboardingRecord>("/membership-requests", token, input);
export const listMyMembershipRequests = (token: string) => onboardingList("/membership-requests/mine", token, "requests");
export const listPendingMembershipRequests = (token: string, organizationId: string) => onboardingList(`/membership-requests/pending?organization_id=${encodeURIComponent(organizationId)}`, token, "requests");
export const cancelMembershipRequest = (token: string, id: string) => onboardingPost<OnboardingRecord>(`/membership-requests/${encodeURIComponent(id)}/cancel`, token);
export const decideMembershipRequest = (token: string, id: string, input: DecisionInput) => onboardingPost<OnboardingRecord>(`/membership-requests/${encodeURIComponent(id)}/decision`, token, input);
export const listMyInvitations = (token: string) => onboardingList("/invitations/mine", token, "invitations");
export const createInvitation = (token: string, input: InvitationInput) => onboardingPost<OnboardingRecord>("/invitations", token, input);
export const acceptInvitation = (token: string, invitationToken: string) => onboardingPost<OnboardingRecord>(`/invitations/${encodeURIComponent(invitationToken)}/accept`, token);
export const revokeInvitation = (token: string, id: string) => onboardingPost<OnboardingRecord>(`/invitations/${encodeURIComponent(id)}/revoke`, token);
export const listMembers = (token: string, organizationId: string) => onboardingList(`/members?organization_id=${encodeURIComponent(organizationId)}`, token, "members");
export async function updateMember(token: string, organizationId: string, userId: string, input: MemberUpdateInput): Promise<OnboardingRecord> {
  const params = new URLSearchParams({ organization_id: organizationId });
  return apiFetch(`/api/v1/onboarding/members/${encodeURIComponent(userId)}?${params}`, token, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input) });
}
export const transferOwnership = (token: string, organizationId: string, input: { user_id: string }) => onboardingPost<OnboardingRecord>(`/ownership-transfer?organization_id=${encodeURIComponent(organizationId)}`, token, input);
export const listAuditEvents = (token: string, organizationId: string) => onboardingList(`/audit?organization_id=${encodeURIComponent(organizationId)}`, token, "events");
