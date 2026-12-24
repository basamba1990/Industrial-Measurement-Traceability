"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle, CheckCircle2, FileUp, Loader2, LogOut, RefreshCw, ShieldCheck,
} from "lucide-react";
import {
  apiConfigured, authConfigured, getImport, getReport, listAnomalies, listImports,
  loadStoredSession, restoreSession, signInWithPassword, signOut, verifyImport,
  type AuthSession, type ImtAnomaly, type ImtImportDetail, type ImtImportSummary,
  type ImtReport, type ImtVerifyResult,
} from "@/lib/imt-api";

function errorText(error: unknown): string {
  if (error instanceof Error) return error.message;
  return "Erreur inattendue. Réessayez ou contactez le support.";
}

export default function ImportsPage() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [imports, setImports] = useState<ImtImportSummary[]>([]);
  const [selected, setSelected] = useState<ImtImportDetail | null>(null);
  const [anomalies, setAnomalies] = useState<ImtAnomaly[]>([]);
  const [report, setReport] = useState<ImtReport | null>(null);
  const [verify, setVerify] = useState<ImtVerifyResult | null>(null);

  useEffect(() => {
    const stored = loadStoredSession();
    let mounted = true;
    if (stored) {
      void restoreSession(stored).then((restored) => {
        const current = loadStoredSession();
        if (mounted && ((restored && current?.refreshToken === restored.refreshToken) || (!restored && !current))) {
          setSession(restored);
        }
      });
    }
    return () => { mounted = false; };
  }, []);

  const refresh = useCallback(async (token: string) => {
    setError(null);
    try {
      setImports(await listImports(token));
    } catch (err) {
      if (err && typeof err === "object" && "status" in err && err.status === 401) {
        void signOut();
        setSession(null);
      }
      setError(errorText(err));
    }
  }, []);

  useEffect(() => {
    if (session) void Promise.resolve().then(() => refresh(session.accessToken));
  }, [session, refresh]);

  async function handleSignIn(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const next = await signInWithPassword(email, password);
      setPassword("");
      setSession(next);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function openImport(summary: ImtImportSummary) {
    if (!session) return;
    setError(null);
    setVerify(null);
    try {
      const [detail, foundAnomalies, foundReport] = await Promise.all([
        getImport(session.accessToken, summary.import_id),
        listAnomalies(session.accessToken, summary.import_id),
        getReport(session.accessToken, summary.import_id),
      ]);
      setSelected(detail);
      setAnomalies(foundAnomalies);
      setReport(foundReport);
    } catch (err) {
      setError(errorText(err));
    }
  }

  async function runVerify() {
    if (!session || !selected) return;
    setBusy(true);
    setError(null);
    try {
      setVerify(await verifyImport(session.accessToken, selected.import_id));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="page-heading">
        <div className="page-heading-copy">
          <p className="eyebrow">Imports CSV · P1</p>
          <h1 className="page-title">Imports et rapports</h1>
          <p className="page-description">
            Connexion Supabase Auth, puis lecture des imports de votre organisation via le
            backend FastAPI. Aucune clé secrète n&apos;est utilisée dans le navigateur et
            l&apos;organisation est résolue côté serveur.
          </p>
        </div>
      </div>

      {(!authConfigured || !apiConfigured) && (
        <div className="preview-banner" role="status">
          <AlertTriangle size={18} />
          <div>
            <strong>Configuration requise</strong>
            <p>
              Définissez NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_ANON_KEY (clé
              publishable publique uniquement) et NEXT_PUBLIC_IMT_API_URL (backend FastAPI).
            </p>
          </div>
        </div>
      )}

      {error && (
        <div className="preview-banner" role="alert" style={{ marginTop: 16 }}>
          <AlertTriangle size={18} />
          <div>
            <strong>Erreur</strong>
            <p>{error}</p>
          </div>
        </div>
      )}

      {!session ? (
        <form className="card card-pad" onSubmit={handleSignIn} style={{ marginTop: 20, maxWidth: 520 }}>
          <h2 className="card-title">Se connecter</h2>
          <p className="card-subtitle">Session Supabase Auth de l&apos;utilisateur.</p>
          <label style={{ display: "block", marginTop: 14, fontSize: 13 }}>
            Adresse courriel
            <input
              type="email" required value={email} autoComplete="username"
              onChange={(e) => setEmail(e.target.value)}
              style={{ display: "block", width: "100%", marginTop: 6, padding: "9px 11px" }}
            />
          </label>
          <label style={{ display: "block", marginTop: 12, fontSize: 13 }}>
            Mot de passe
            <input
              type="password" required value={password} autoComplete="current-password"
              onChange={(e) => setPassword(e.target.value)}
              style={{ display: "block", width: "100%", marginTop: 6, padding: "9px 11px" }}
            />
          </label>
          <button type="submit" disabled={busy || !authConfigured} style={{ marginTop: 16 }}>
            {busy ? <Loader2 size={15} /> : <ShieldCheck size={15} />} Se connecter
          </button>
        </form>
      ) : (
        <>
          <div className="card card-pad" style={{ marginTop: 20 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
              <div>
                <strong>{session.email}</strong>
                <p className="card-subtitle">Session active — les imports sont filtrés par organisation côté serveur.</p>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" onClick={() => void refresh(session.accessToken)}>
                  <RefreshCw size={15} /> Actualiser
                </button>
                <button type="button" onClick={() => { void signOut(session); setSession(null); setImports([]); setSelected(null); setReport(null); }}>
                  <LogOut size={15} /> Déconnexion
                </button>
              </div>
            </div>
          </div>

          <div className="card card-pad" style={{ marginTop: 16 }}>
            <h2 className="card-title">Vos imports ({imports.length})</h2>
            {imports.length === 0 ? (
              <p className="card-subtitle" style={{ marginTop: 8 }}>
                Aucun import pour votre organisation pour le moment.
              </p>
            ) : (
              <ul style={{ listStyle: "none", padding: 0, margin: "12px 0 0" }}>
                {imports.map((item) => (
                  <li key={item.import_id} style={{ borderTop: "1px solid var(--line)", padding: "10px 0" }}>
                    <button type="button" onClick={() => void openImport(item)} style={{ textAlign: "left" }}>
                      <FileUp size={15} /> {item.source_filename ?? "import.csv"} — {item.status}
                      {item.result_status ? ` (${item.result_status})` : ""} —{" "}
                      {item.accepted_count ?? "—"}/{item.row_count ?? "—"} lignes acceptées
                    </button>
                    <div className="card-subtitle">trace {item.trace_id}</div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {selected && (
            <div className="card card-pad" style={{ marginTop: 16 }}>
              <h2 className="card-title">Détail de l&apos;import</h2>
              <p className="card-subtitle">
                Statut {selected.status} · résultat {selected.result_status ?? "—"} · organisation{" "}
                {selected.organization_id}
              </p>
              <p style={{ fontSize: 12, wordBreak: "break-all" }}>
                SHA-256 source : {selected.source_sha256_initial ?? "—"}<br />
                SHA-256 rapport : {selected.report_sha256 ?? "—"}
              </p>
              <button type="button" onClick={() => void runVerify()} disabled={busy}>
                {busy ? <Loader2 size={15} /> : <CheckCircle2 size={15} />} Vérifier la chaîne
              </button>
              {verify && (
                <p style={{ fontSize: 13 }}>
                  Vérification : <strong>{verify.status}</strong> — chaîne{" "}
                  {verify.event_chain_valid ? "valide" : "non valide"}, rapport{" "}
                  {verify.report_valid === true ? "valide" : "non concluant"},{" "}
                  {verify.event_count} événement(s). Les empreintes SHA-256 prouvent l&apos;intégrité
                  du contenu stocké, pas une signature cryptographique.
                </p>
              )}
              <h3 style={{ fontSize: 13, marginTop: 16 }}>Anomalies ({anomalies.length})</h3>
              {anomalies.length === 0 ? (
                <p className="card-subtitle">Aucune anomalie enregistrée.</p>
              ) : (
                <ul style={{ fontSize: 12 }}>
                  {anomalies.map((a, index) => (
                    <li key={`${a.code}-${a.row ?? index}`}>
                      {a.code} — ligne {a.row ?? "—"} — {a.column ?? "—"} : {a.detail}
                    </li>
                  ))}
                </ul>
              )}
              <h3 style={{ fontSize: 13, marginTop: 16 }}>Rapport JSON</h3>
              {report ? (
                <pre style={{ maxHeight: 420, overflow: "auto", padding: 12, borderRadius: 8, background: "#f5f7f6", fontSize: 11, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                  {JSON.stringify(report, null, 2)}
                </pre>
              ) : (
                <p className="card-subtitle">Rapport non chargé.</p>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
