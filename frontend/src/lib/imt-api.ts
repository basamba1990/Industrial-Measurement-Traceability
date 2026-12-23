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

export interface ImtVerifyResult {
  import_id: string;
  status: string;
  event_chain_valid: boolean;
  report_valid: boolean | null;
  source_hashes_consistent: boolean;
  receipt_verifiable: boolean;
  event_count: number;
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

const SESSION_KEY = "imt.supabase.session.v1";

export function loadStoredSession(): AuthSession | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AuthSession;
    if (!parsed.accessToken || !parsed.expiresAt) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function storeSession(session: AuthSession | null): void {
  if (typeof window === "undefined") return;
  if (session) window.localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  else window.localStorage.removeItem(SESSION_KEY);
}

async function parseError(response: Response): Promise<ImtApiError> {
  let code = "unknown_error";
  let message = `Erreur HTTP ${response.status}`;
  try {
    const body = (await response.json()) as { detail?: unknown };
    const detail = body?.detail;
    if (typeof detail === "string") {
      code = detail;
      message = detail;
    } else if (detail && typeof detail === "object") {
      const d = detail as { error?: string };
      if (d.error) {
        code = d.error;
        message = d.error;
      }
    }
  } catch {
    /* réponse non JSON : conserver le message HTTP générique */
  }
  const friendly: Record<string, string> = {
    unauthorized: "Session absente ou expirée. Reconnectez-vous.",
    no_organization_membership:
      "Aucune organisation n'est associée à ce compte. Contactez un administrateur.",
    organization_not_authorized:
      "Vous n'appartenez pas à l'organisation demandée.",
    organization_id_required:
      "Plusieurs organisations sont associées à ce compte ; sélection requise côté backend.",
    import_not_found: "Import introuvable ou non accessible pour votre organisation.",
    report_not_found: "Rapport non disponible pour cet import.",
    receipt_not_found: "Reçu de traçabilité non disponible pour cet import.",
    invalid_import_spec: "Spécification CSV invalide ou fichier non conforme.",
    file_too_large: "Fichier trop volumineux (limite 25 Mio).",
  };
  return new ImtApiError(response.status, code, friendly[code] ?? message);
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
  if (!response.ok) throw await parseError(response);
  const body = (await response.json()) as {
    access_token: string;
    refresh_token: string;
    expires_in: number;
    user?: { email?: string };
  };
  const session: AuthSession = {
    accessToken: body.access_token,
    refreshToken: body.refresh_token,
    expiresAt: Date.now() + body.expires_in * 1000,
    email: body.user?.email ?? email,
  };
  storeSession(session);
  return session;
}

export function signOut(): void {
  storeSession(null);
}

async function apiFetch<T>(path: string, accessToken: string, init?: RequestInit): Promise<T> {
  if (!apiConfigured) {
    throw new ImtApiError(0, "api_not_configured", "URL du backend FastAPI absente (NEXT_PUBLIC_IMT_API_URL).");
  }
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        Authorization: `Bearer ${accessToken}`,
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

export async function verifyImport(accessToken: string, importId: string): Promise<ImtVerifyResult> {
  return apiFetch<ImtVerifyResult>(`/api/v1/imports/${importId}/verify`, accessToken, {
    method: "POST",
  });
}
