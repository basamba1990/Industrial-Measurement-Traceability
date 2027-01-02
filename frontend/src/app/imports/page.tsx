"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle, CheckCircle2, FileUp, Loader2, LogOut, RefreshCw, ShieldCheck,
} from "lucide-react";
import {
  apiConfigured, authConfigured, createExperiment, createImport, createProtocol, createScientificSchema, getImport, getReceipt, getReport, listAnomalies,
  listExperiments, listImports, listMonitoringProjects, listProtocols, listScientificSchemas, loadStoredSession, restoreSession, signInWithPassword, signOut, verifyImport,
  type AuthSession, type ImtAnomaly, type ImtCreateImportResult, type ImtExperiment, type ImtImportDetail, type ImtProtocol, type ImtReceipt,
  type ImtImportSummary, type ImtReport, type ImtVerifyResult, type ImtScientificSchema, type MonitoringProject,
} from "@/lib/imt-api";
import { parseCsvPreview, validateImportSpec, type CsvPreview } from "@/lib/csv-preview";

const MAX_FILE_BYTES = 25 * 1024 * 1024;
const NEW_SCHEMA_TEMPLATE = JSON.stringify({
  contract_version: "imt-scientific-dataset.v1",
  schema_id: "mil.field-trial",
  version: "1.0.0",
  discipline_id: "agronomy",
  title: "Jeu de données agronomiques",
  allow_extra_fields: false,
  variables: [
    { key: "observed_at", label: "Date d’observation", value_type: "datetime", required: true },
    { key: "yield", label: "Rendement", value_type: "number", required: true, unit: "kg/ha" },
  ],
}, null, 2);

function errorText(error: unknown): string {
  if (error instanceof Error) return error.message;
  return "Erreur inattendue. Réessayez ou contactez le support.";
}

function importSpecErrors(raw: string, headers: string[], delimiter: string): string[] {
  if (!raw.trim()) return ["Ajoutez la spécification de colonnes documentée pour votre fichier."];
  try { return validateImportSpec(JSON.parse(raw), headers, delimiter); }
  catch { return ["La spécification n’est pas un JSON valide."]; }
}

export default function ImportsPage() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [listLoading, setListLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [imports, setImports] = useState<ImtImportSummary[]>([]);
  const [selected, setSelected] = useState<ImtImportDetail | null>(null);
  const [anomalies, setAnomalies] = useState<ImtAnomaly[]>([]);
  const [report, setReport] = useState<ImtReport | null>(null);
  const [receipt, setReceipt] = useState<ImtReceipt | null>(null);
  const [verify, setVerify] = useState<ImtVerifyResult | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<CsvPreview | null>(null);
  const [delimiter, setDelimiter] = useState(",");
  const [spec, setSpec] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [uploadResult, setUploadResult] = useState<ImtCreateImportResult | null>(null);
  const [projects, setProjects] = useState<MonitoringProject[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [schemas, setSchemas] = useState<ImtScientificSchema[]>([]);
  const [selectedSchemaId, setSelectedSchemaId] = useState("");
  const [schemaDraft, setSchemaDraft] = useState(NEW_SCHEMA_TEMPLATE);
  const [schemaSaving, setSchemaSaving] = useState(false);
  const [protocols, setProtocols] = useState<ImtProtocol[]>([]);
  const [selectedProtocolId, setSelectedProtocolId] = useState("");
  const [experiments, setExperiments] = useState<ImtExperiment[]>([]);
  const [selectedExperimentId, setSelectedExperimentId] = useState("");
  const [protocolDraft, setProtocolDraft] = useState('{\n  "code": "mil.field-trial",\n  "version": "1.0.0",\n  "title": "Protocole essai mil",\n  "protocol": { "steps": [] }\n}');
  const [protocolSaving, setProtocolSaving] = useState(false);
  const [experimentCode, setExperimentCode] = useState("");
  const [experimentTitle, setExperimentTitle] = useState("");
  const [experimentSaving, setExperimentSaving] = useState(false);
  const specIssues = useMemo(() => preview ? importSpecErrors(spec, preview.headers, delimiter) : [], [spec, preview, delimiter]);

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
    setListLoading(true);
    try {
      setImports(await listImports(token));
    } catch (err) {
      if (err && typeof err === "object" && "status" in err && err.status === 401) {
        void signOut();
        setSession(null);
      }
      setError(errorText(err));
    } finally { setListLoading(false); }
  }, []);

  useEffect(() => {
    if (session) void Promise.resolve().then(() => refresh(session.accessToken));
  }, [session, refresh]);

  useEffect(() => {
    if (!session) { setProjects([]); return; }
    let active = true;
    void listMonitoringProjects(session.accessToken).then((items) => {
      if (active) setProjects(items);
    }).catch((err) => { if (active) setError(errorText(err)); });
    return () => { active = false; };
  }, [session]);

  useEffect(() => {
    if (!session || !selectedProjectId) { setSchemas([]); return; }
    let active = true;
    void listScientificSchemas(session.accessToken, selectedProjectId).then((items) => {
      if (active) setSchemas(items);
    }).catch((err) => { if (active) setError(errorText(err)); });
    return () => { active = false; };
  }, [session, selectedProjectId]);

  useEffect(() => {
    if (!session || !selectedProjectId) { setProtocols([]); setExperiments([]); return; }
    let active = true;
    void listProtocols(session.accessToken, selectedProjectId).then((items) => {
      if (active) setProtocols(items);
    }).catch((err) => { if (active) setError(errorText(err)); });
    void listExperiments(session.accessToken, selectedProjectId).then((items) => {
      if (active) setExperiments(items);
    }).catch((err) => { if (active) setError(errorText(err)); });
    return () => { active = false; };
  }, [session, selectedProjectId]);

  async function handleSignIn(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true); setError(null);
    try {
      const next = await signInWithPassword(email, password);
      setPassword(""); setSession(next);
    } catch (err) { setError(errorText(err)); }
    finally { setBusy(false); }
  }

  async function chooseFile(selectedFile?: File) {
    setError(null); setUploadResult(null); setConfirmed(false); setSpec("");
    if (!selectedFile) { setFile(null); setPreview(null); return; }
    if (!selectedFile.name.toLowerCase().endsWith(".csv")) {
      setFile(null); setPreview(null); setError("Sélectionnez un fichier avec l’extension .csv."); return;
    }
    if (selectedFile.size > MAX_FILE_BYTES) {
      setFile(null); setPreview(null); setError("Le fichier dépasse la limite de 25 Mio."); return;
    }
    setFile(selectedFile);
    try { setPreview(parseCsvPreview(await selectedFile.text(), 6, delimiter)); }
    catch { setPreview(null); setError("Impossible de lire ce fichier. Vérifiez son encodage et son contenu CSV."); }
  }

  async function changeDelimiter(next: string) {
    setDelimiter(next);
    setConfirmed(false);
    if (!file) return;
    try {
      setPreview(parseCsvPreview(await file.text(), 6, next));
      setError(null);
    } catch {
      setPreview(null);
      setError("Impossible de prévisualiser le fichier avec ce séparateur. Vérifiez son contenu CSV.");
    }
  }

  async function submitImport(event: React.FormEvent) {
    event.preventDefault();
    if (!session || !file || !preview || specIssues.length || !confirmed) return;
    setBusy(true); setError(null); setUploadResult(null);
    try {
      const selectedSchema = schemas.find((item) => item.scientific_schema_id === selectedSchemaId);
      const schemaLink = selectedSchema && selectedProjectId
        ? { project_id: selectedProjectId, scientific_schema_id: selectedSchema.scientific_schema_id }
        : undefined;
      const selectedExperiment = experiments.find((item) => item.experiment_id === selectedExperimentId);
      const experimentLink = selectedExperiment
        ? { experiment_id: selectedExperiment.experiment_id, protocol_id: selectedExperiment.protocol_id }
        : undefined;
      const result = await createImport(session.accessToken, file, spec, schemaLink, experimentLink);
      setUploadResult(result);
      setFile(null); setPreview(null); setSpec(""); setConfirmed(false);
      setSelected(null); setAnomalies([]); setReport(null); setReceipt(null); setVerify(null);
      await refresh(session.accessToken);
    } catch (err) {
      setError(errorText(err));
    } finally { setBusy(false); }
  }

  async function saveProtocol() {
    if (!session || !selectedProjectId) return;
    setProtocolSaving(true); setError(null);
    try {
      const payload = JSON.parse(protocolDraft) as Parameters<typeof createProtocol>[2];
      const created = await createProtocol(session.accessToken, selectedProjectId, payload);
      setProtocols((current) => [...current.filter((item) => item.protocol_id !== created.protocol_id), created]);
      setSelectedProtocolId(created.protocol_id);
    } catch (err) {
      setError(errorText(err));
    } finally { setProtocolSaving(false); }
  }

  async function saveExperiment() {
    if (!session || !selectedProjectId || !selectedProtocolId) return;
    setExperimentSaving(true); setError(null);
    try {
      const created = await createExperiment(session.accessToken, {
        project_id: selectedProjectId,
        protocol_id: selectedProtocolId,
        code: experimentCode.trim(),
        title: experimentTitle.trim(),
        ...(selectedSchemaId ? { scientific_schema_id: selectedSchemaId } : {}),
      });
      setExperiments((current) => [...current.filter((item) => item.experiment_id !== created.experiment_id), created]);
      setSelectedExperimentId(created.experiment_id);
      setExperimentCode(""); setExperimentTitle("");
    } catch (err) {
      setError(errorText(err));
    } finally { setExperimentSaving(false); }
  }

  async function saveScientificSchema() {
    if (!session || !selectedProjectId) return;
    setSchemaSaving(true); setError(null);
    try {
      const payload = JSON.parse(schemaDraft) as Record<string, unknown>;
      const created = await createScientificSchema(session.accessToken, selectedProjectId, payload);
      setSchemas((current) => [...current.filter((item) => item.scientific_schema_id !== created.scientific_schema_id), created]);
      setSelectedSchemaId(created.scientific_schema_id);
      setSchemaDraft(NEW_SCHEMA_TEMPLATE);
    } catch (err) {
      setError(errorText(err));
    } finally { setSchemaSaving(false); }
  }

  async function openImport(summary: ImtImportSummary) {
    if (!session) return;
    setError(null); setVerify(null); setSelected(null); setReport(null); setReceipt(null); setAnomalies([]); setDetailLoading(true);
    try {
      const detail = await getImport(session.accessToken, summary.import_id);
      setSelected(detail);
      const [foundAnomalies, foundReport, foundReceipt] = await Promise.allSettled([
        listAnomalies(session.accessToken, summary.import_id),
        getReport(session.accessToken, summary.import_id),
        getReceipt(session.accessToken, summary.import_id),
      ]);
      setAnomalies(foundAnomalies.status === "fulfilled" ? foundAnomalies.value : []);
      setReport(foundReport.status === "fulfilled" ? foundReport.value : null);
      setReceipt(foundReceipt.status === "fulfilled" ? foundReceipt.value : null);
      if (foundReport.status === "rejected" || foundAnomalies.status === "rejected" || foundReceipt.status === "rejected") {
        setError("Le détail est chargé, mais le rapport, le reçu ou les anomalies ne sont pas tous disponibles pour cet import.");
      }
    } catch (err) { setError(errorText(err)); }
    finally { setDetailLoading(false); }
  }

  async function runVerify() {
    if (!session || !selected) return;
    setBusy(true); setError(null);
    try { setVerify(await verifyImport(session.accessToken, selected.import_id)); }
    catch (err) { setError(errorText(err)); }
    finally { setBusy(false); }
  }

  function logout() {
    void signOut(session);
    setSession(null); setImports([]); setSelected(null); setReport(null); setReceipt(null); setAnomalies([]); setVerify(null);
    setProjects([]); setSchemas([]); setSelectedProjectId(""); setSelectedSchemaId("");
  }

  return (
    <div>
      <div className="page-heading">
        <div className="page-heading-copy">
          <p className="eyebrow">Imports CSV · P1</p>
          <h1 className="page-title">Imports et rapports</h1>
          <p className="page-description">
            Importez un fichier CSV avec son mapping métier explicite. L’authentification Supabase est conservée;
            le backend résout l’organisation et traite les écritures.
          </p>
        </div>
      </div>

      {(!authConfigured || !apiConfigured) && <div className="preview-banner" role="status">
        <AlertTriangle size={18} /><div><strong>Configuration requise</strong><p>
          Définissez NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_ANON_KEY (clé publishable publique uniquement)
          et NEXT_PUBLIC_IMT_API_URL. Ne placez jamais de clé service_role dans le frontend.
        </p></div>
      </div>}
      {error && <div className="preview-banner" role="alert" style={{ marginTop: 16 }}>
        <AlertTriangle size={18} /><div><strong>La requête n’a pas abouti</strong><p>{error}</p></div>
      </div>}
      {uploadResult && <div className="preview-banner green" role="status" style={{ marginTop: 16 }}>
        <CheckCircle2 size={18} /><div><strong>Import créé</strong><p>Identifiant {uploadResult.import_id} · état {uploadResult.status}
          {uploadResult.row_count != null ? ` · ${uploadResult.row_count} lignes` : ""}
          {uploadResult.accepted_count != null ? ` · ${uploadResult.accepted_count} acceptées` : ""}
          {uploadResult.scientific_schema ? ` · ${uploadResult.scientific_schema.schema_id} v${uploadResult.scientific_schema.version}` : " · sans schéma scientifique lié"}
          {uploadResult.protocol ? ` · protocole ${uploadResult.protocol.code} v${uploadResult.protocol.version} · ${uploadResult.protocol.protocol_sha256.slice(0, 12)}` : ""}
          {uploadResult.experiment ? ` · expérimentation ${uploadResult.experiment.code}` : ""}
        </p></div>
      </div>}

      {!session ? (
        <form className="card card-pad" onSubmit={handleSignIn} style={{ marginTop: 20, maxWidth: 520 }}>
          <h2 className="card-title">Se connecter</h2>
          <p className="card-subtitle">Session utilisateur Supabase Auth requise pour accéder aux imports.</p>
          <label style={{ display: "block", marginTop: 14, fontSize: 13 }}>Adresse courriel
            <input type="email" required value={email} autoComplete="username" onChange={(e) => setEmail(e.target.value)}
              style={{ display: "block", width: "100%", marginTop: 6, padding: "9px 11px" }} />
          </label>
          <label style={{ display: "block", marginTop: 12, fontSize: 13 }}>Mot de passe
            <input type="password" required value={password} autoComplete="current-password" onChange={(e) => setPassword(e.target.value)}
              style={{ display: "block", width: "100%", marginTop: 6, padding: "9px 11px" }} />
          </label>
          <button className="button primary" type="submit" disabled={busy || !authConfigured} style={{ marginTop: 16 }}>
            {busy ? <Loader2 size={15} aria-hidden="true" /> : <ShieldCheck size={15} aria-hidden="true" />} {busy ? "Connexion…" : "Se connecter"}
          </button>
          <p className="card-subtitle" style={{ marginTop: 12 }}>
            Pas encore de compte ? <Link className="inline-link" href="/register">Créer un compte</Link>
          </p>
        </form>
      ) : <>
        <section className="card card-pad" style={{ marginTop: 20 }} aria-labelledby="upload-title">
          <div className="card-heading"><div><h2 id="upload-title" className="card-title">Nouvel import</h2>
            <p className="card-subtitle">Fichier CSV jusqu’à 25 Mio · les cibles doivent être déclarées dans votre mapping.</p></div>
          </div>
          <form onSubmit={(event) => void submitImport(event)}>
            <div className="preview-banner" style={{ marginTop: 14 }}>
              <div style={{ width: "100%" }}>
                <strong>Projet de recherche et schéma de données</strong>
                <p className="card-subtitle" style={{ marginTop: 5 }}>Le lien est facultatif pour les imports historiques/génériques. Pour lier un import, choisissez un projet et une version immuable; le backend vérifie leur appartenance à votre organisation.</p>
                <label htmlFor="scientific-project" style={{ display: "block", marginTop: 10, fontSize: 12, fontWeight: 650 }}>Projet scientifique</label>
                <select id="scientific-project" value={selectedProjectId} disabled={busy || schemaSaving}
                  onChange={(event) => { setSelectedProjectId(event.target.value); setSelectedSchemaId(""); setSchemas([]); setSelectedProtocolId(""); setSelectedExperimentId(""); setProtocols([]); setExperiments([]); }}
                  style={{ display: "block", width: "100%", maxWidth: 520, marginTop: 6, padding: "9px 11px" }}>
                  <option value="">Aucun projet sélectionné</option>
                  {projects.map((project) => <option key={project.id} value={project.id}>{project.name}{project.code ? ` · ${project.code}` : ""}</option>)}
                </select>
                {selectedProjectId && <>
                  <label htmlFor="protocol-version" style={{ display: "block", marginTop: 10, fontSize: 12, fontWeight: 650 }}>Version de protocole</label>
                  <select id="protocol-version" value={selectedProtocolId} disabled={busy || protocolSaving}
                    onChange={(event) => { setSelectedProtocolId(event.target.value); setSelectedExperimentId(""); }}
                    style={{ display: "block", width: "100%", maxWidth: 520, marginTop: 6, padding: "9px 11px" }}>
                    <option value="">Aucun protocole sélectionné</option>
                    {protocols.map((item) => <option key={item.protocol_id} value={item.protocol_id}>{item.code} · v{item.version} · {item.title} · {item.status}</option>)}
                  </select>
                  {protocols.find((item) => item.protocol_id === selectedProtocolId) && <p className="card-subtitle" style={{ marginTop: 6 }}>
                    SHA-256 du protocole : <code>{protocols.find((item) => item.protocol_id === selectedProtocolId)?.protocol_sha256}</code> · conformité structurelle uniquement, aucune validation scientifique.
                  </p>}
                  <details style={{ marginTop: 10 }}>
                    <summary style={{ cursor: "pointer", fontWeight: 650 }}>Enregistrer une nouvelle version de protocole</summary>
                    <p className="card-subtitle" style={{ marginTop: 7 }}>Une version de protocole est immuable. Toute évolution requiert une nouvelle version sémantique.</p>
                    <label htmlFor="protocol-json" style={{ display: "block", marginTop: 9, fontSize: 12, fontWeight: 650 }}>Contrat JSON imt-protocol.v1</label>
                    <textarea id="protocol-json" value={protocolDraft} onChange={(event) => setProtocolDraft(event.target.value)} rows={7}
                      spellCheck={false} style={{ display: "block", boxSizing: "border-box", width: "100%", marginTop: 6, padding: 12, border: "1px solid var(--line)", borderRadius: 8, fontFamily: "monospace", fontSize: 11 }} />
                    <button className="button" type="button" onClick={() => void saveProtocol()} disabled={protocolSaving || busy} style={{ marginTop: 9 }}>
                      {protocolSaving ? <Loader2 size={14} aria-hidden="true" /> : <CheckCircle2 size={14} aria-hidden="true" />} {protocolSaving ? "Enregistrement…" : "Enregistrer cette version"}
                    </button>
                  </details>
                  <label htmlFor="scientific-schema" style={{ display: "block", marginTop: 10, fontSize: 12, fontWeight: 650 }}>Version de schéma</label>
                  <select id="scientific-schema" value={selectedSchemaId} disabled={busy || schemaSaving}
                    onChange={(event) => setSelectedSchemaId(event.target.value)}
                    style={{ display: "block", width: "100%", maxWidth: 520, marginTop: 6, padding: "9px 11px" }}>
                    <option value="">Import non lié à un schéma</option>
                    {schemas.map((item) => <option key={item.scientific_schema_id} value={item.scientific_schema_id}>{item.schema_id} · v{item.version} · {item.title}</option>)}
                  </select>
                  {schemas.find((item) => item.scientific_schema_id === selectedSchemaId) && <p className="card-subtitle" style={{ marginTop: 6 }}>
                    SHA-256 de la version : <code>{schemas.find((item) => item.scientific_schema_id === selectedSchemaId)?.schema_sha256}</code>
                  </p>}
                  <label htmlFor="experiment" style={{ display: "block", marginTop: 10, fontSize: 12, fontWeight: 650 }}>Expérimentation</label>
                  <select id="experiment" value={selectedExperimentId} disabled={busy || experimentSaving}
                    onChange={(event) => {
                      const nextId = event.target.value;
                      setSelectedExperimentId(nextId);
                      const next = experiments.find((item) => item.experiment_id === nextId);
                      if (next?.scientific_schema_id) setSelectedSchemaId(next.scientific_schema_id);
                    }}
                    style={{ display: "block", width: "100%", maxWidth: 520, marginTop: 6, padding: "9px 11px" }}>
                    <option value="">Aucune expérimentation sélectionnée</option>
                    {experiments.map((item) => <option key={item.experiment_id} value={item.experiment_id}>{item.code} · {item.title} · protocole v{item.protocol_version} · {item.status}</option>)}
                  </select>
                  {experiments.find((item) => item.experiment_id === selectedExperimentId)?.scientific_schema_id ? <p className="card-subtitle" style={{ marginTop: 6 }}>
                    Schéma lié à l’expérimentation : <code>{experiments.find((item) => item.experiment_id === selectedExperimentId)?.scientific_schema_id}</code> v{experiments.find((item) => item.experiment_id === selectedExperimentId)?.scientific_schema_version} · SHA-256 <code>{experiments.find((item) => item.experiment_id === selectedExperimentId)?.scientific_schema_sha256}</code>
                  </p> : null}
                  <details style={{ marginTop: 10 }}>
                    <summary style={{ cursor: "pointer", fontWeight: 650 }}>Créer une expérimentation</summary>
                    <p className="card-subtitle" style={{ marginTop: 7 }}>L’expérimentation lie exactement une version de protocole et, si un schéma est sélectionné ci-dessus, cette version de schéma du même projet.</p>
                    <label htmlFor="experiment-code" style={{ display: "block", marginTop: 9, fontSize: 12, fontWeight: 650 }}>Code de l’expérimentation</label>
                    <input id="experiment-code" value={experimentCode} onChange={(e) => setExperimentCode(e.target.value)} placeholder="exp-2026-01"
                      style={{ display: "block", width: "100%", maxWidth: 520, marginTop: 6, padding: "9px 11px" }} />
                    <label htmlFor="experiment-title" style={{ display: "block", marginTop: 9, fontSize: 12, fontWeight: 650 }}>Titre</label>
                    <input id="experiment-title" value={experimentTitle} onChange={(e) => setExperimentTitle(e.target.value)} placeholder="Essai terrain 2026"
                      style={{ display: "block", width: "100%", maxWidth: 520, marginTop: 6, padding: "9px 11px" }} />
                    <button className="button" type="button" onClick={() => void saveExperiment()} disabled={experimentSaving || busy || !selectedProtocolId || !experimentCode.trim() || !experimentTitle.trim()} style={{ marginTop: 9 }}>
                      {experimentSaving ? <Loader2 size={14} aria-hidden="true" /> : <CheckCircle2 size={14} aria-hidden="true" />} {experimentSaving ? "Création…" : "Créer l’expérimentation"}
                    </button>
                  </details>
                  <details style={{ marginTop: 12 }}>
                    <summary style={{ cursor: "pointer", fontWeight: 650 }}>Enregistrer une nouvelle version de schéma</summary>
                    <p className="card-subtitle" style={{ marginTop: 7 }}>Une version existante ne se modifie pas. Toute évolution du contenu requiert une nouvelle version sémantique.</p>
                    <label htmlFor="scientific-schema-json" style={{ display: "block", marginTop: 9, fontSize: 12, fontWeight: 650 }}>Contrat JSON imt-scientific-dataset.v1</label>
                    <textarea id="scientific-schema-json" value={schemaDraft} onChange={(event) => setSchemaDraft(event.target.value)} rows={11}
                      spellCheck={false} style={{ display: "block", boxSizing: "border-box", width: "100%", marginTop: 6, padding: 12, border: "1px solid var(--line)", borderRadius: 8, fontFamily: "monospace", fontSize: 11 }} />
                    <button className="button" type="button" onClick={() => void saveScientificSchema()} disabled={schemaSaving || busy} style={{ marginTop: 9 }}>
                      {schemaSaving ? <Loader2 size={14} aria-hidden="true" /> : <CheckCircle2 size={14} aria-hidden="true" />} {schemaSaving ? "Enregistrement…" : "Enregistrer cette version"}
                    </button>
                  </details>
                </>}
              </div>
            </div>
            <p className="card-subtitle" style={{ marginTop: 8 }}>Pour une unité uniquement documentée, indiquez <code>unit_policy: "declared_only"</code> dans la colonne numérique. Aucune conversion n’est alors faite; les enregistrements portent explicitement <code>NOT_PERFORMED</code>. Sans ce champ, les conversions existantes restent actives.</p>
            <label style={{ display: "block", marginTop: 14, fontSize: 12, fontWeight: 650 }} htmlFor="csv-delimiter">Séparateur CSV</label>
            <select id="csv-delimiter" value={delimiter} onChange={(e) => void changeDelimiter(e.target.value)} disabled={busy}
              style={{ display: "block", width: "100%", maxWidth: 320, marginTop: 7, padding: "9px 11px" }}>
              <option value=",">Virgule (,)</option><option value=";">Point-virgule (;)</option>
              <option value="\t">Tabulation</option><option value="|">Barre verticale (|)</option>
            </select>
            <p className="card-subtitle" style={{ marginTop: 5 }}>Le champ <code>delimiter</code> de la spécification JSON doit correspondre à cette sélection.</p>
            <label style={{ display: "block", marginTop: 14, fontSize: 12, fontWeight: 650 }} htmlFor="csv-file">Fichier CSV</label>
            <input id="csv-file" type="file" accept=".csv,text/csv" onChange={(e) => void chooseFile(e.target.files?.[0])}
              aria-describedby="csv-help" style={{ display: "block", width: "100%", marginTop: 7 }} />
            <p id="csv-help" className="card-subtitle" style={{ marginTop: 6 }}>Sélectionnez un fichier à prévisualiser avant envoi.</p>
            {preview && file && <div style={{ marginTop: 16 }}>
              <div className="card-heading"><div><h3 className="card-title">Aperçu · {file.name}</h3>
                <p className="card-subtitle">{preview.headers.length} colonne(s) · {preview.rowCount} ligne(s) de données détectées (comptage aperçu)</p></div></div>
              {preview.headers.length === 0 ? <p className="card-subtitle" role="alert">Aucune ligne d’en-tête détectée.</p> :
                <div className="data-table-wrap" style={{ marginTop: 10 }}><table className="data-table" style={{ minWidth: 500 }}>
                  <thead><tr>{preview.headers.map((header, index) => <th key={`${header}-${index}`}>{header || `Colonne ${index + 1}`}</th>)}</tr></thead>
                  <tbody>{preview.rows.map((row, ri) => <tr key={ri}>{preview.headers.map((_, ci) => <td key={ci}>{row[ci] ?? ""}</td>)}</tr>)}</tbody>
                </table></div>}
              <label htmlFor="import-spec" style={{ display: "block", marginTop: 18, fontSize: 12, fontWeight: 650 }}>Spécification JSON de mapping</label>
              <textarea id="import-spec" value={spec} onChange={(e) => { setSpec(e.target.value); setConfirmed(false); }} rows={9}
                spellCheck={false} aria-describedby="spec-help" placeholder={'{"version":"imt-csv-import.v1","columns":[{"source":"<en-tête CSV>","target":"<champ métier>","value_type":"number","unit":"<unité déclarée>"}],"timestamp":{"column":"<colonne horodatage>"},"delimiter":",","encoding":"utf-8","allow_extra_columns":false}'}
                style={{ display: "block", boxSizing: "border-box", width: "100%", marginTop: 7, padding: 12, border: "1px solid var(--line)", borderRadius: 8, fontFamily: "monospace", fontSize: 11 }} />
              <p id="spec-help" className="card-subtitle" style={{ marginTop: 6 }}>Aucun mapping n’est deviné. Les noms de source doivent correspondre exactement aux en-têtes; indiquez vos cibles, types, unités et horodatage selon le contrat de votre jeu de données.</p>
              {specIssues.length > 0 && <ul role="status" style={{ color: "#805a1b", fontSize: 11, paddingLeft: 20 }}>
                {specIssues.map((issue) => <li key={issue}>{issue}</li>)}
              </ul>}
              <label style={{ display: "flex", alignItems: "flex-start", gap: 8, marginTop: 13, fontSize: 11 }}>
                <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} disabled={specIssues.length > 0} />
                <span>Je confirme que le fichier, le mapping métier et les unités ont été vérifiés avant envoi au backend.</span>
              </label>
              <button className="button primary" type="submit" disabled={busy || !confirmed || specIssues.length > 0 || !preview.headers.length} style={{ marginTop: 13 }}>
                {busy ? <Loader2 size={15} aria-hidden="true" /> : <FileUp size={15} aria-hidden="true" />}
                {busy ? "Import en cours…" : "Confirmer et importer"}
              </button>
            </div>}
          </form>
        </section>

        <section className="card card-pad" style={{ marginTop: 16 }} aria-labelledby="history-title">
          <div className="card-heading"><div><h2 id="history-title" className="card-title">Historique des imports</h2>
            <p className="card-subtitle">Données retournées par le backend pour l’organisation résolue côté serveur.</p></div>
            <button className="button" type="button" onClick={() => void refresh(session.accessToken)} disabled={listLoading}>
              {listLoading ? <Loader2 size={14} aria-hidden="true" /> : <RefreshCw size={14} aria-hidden="true" />} Actualiser
            </button></div>
          {listLoading ? <p className="card-subtitle" role="status" style={{ marginTop: 12 }}>Chargement des imports…</p> : imports.length === 0 ?
            <p className="card-subtitle" role="status" style={{ marginTop: 12 }}>Aucune donnée : aucun import retourné par le backend.</p> :
            <div className="data-table-wrap" style={{ marginTop: 12 }}><table className="data-table"><thead><tr>
              <th>Fichier / trace</th><th>Création</th><th>État</th><th>Schéma versionné</th><th>Lignes acceptées</th><th>Action</th>
            </tr></thead><tbody>{imports.map((item) => <tr key={item.import_id}>
              <td><span className="table-primary">{item.source_filename ?? "Nom indisponible"}</span><span className="table-secondary">{item.trace_id}</span></td>
              <td>{item.created_at ? new Date(item.created_at).toLocaleString() : "Non disponible"}</td>
              <td>{item.status}{item.result_status ? ` · ${item.result_status}` : ""}</td>
              <td>{item.scientific_schema_version ? `v${item.scientific_schema_version} · ${item.scientific_schema_sha256?.slice(0, 12) ?? "empreinte absente"}` : "—"}</td>
              <td>{item.accepted_count ?? "Non disponible"} / {item.row_count ?? "Non disponible"}</td>
              <td><button className="button" type="button" onClick={() => void openImport(item)} disabled={detailLoading}>Consulter</button></td>
            </tr>)}</tbody></table></div>}
        </section>

        {detailLoading && <p className="card-subtitle" role="status" style={{ marginTop: 12 }}>Chargement du détail, du rapport, du reçu et des anomalies…</p>}
        {selected && <section className="card card-pad" style={{ marginTop: 16 }} aria-labelledby="detail-title">
          <h2 id="detail-title" className="card-title">Détail de l’import</h2>
          <p className="card-subtitle" style={{ marginTop: 6 }}>État {selected.status} · résultat {selected.result_status ?? "Non disponible"} · ID {selected.import_id}</p>
          <dl className="kv-list" style={{ marginTop: 12 }}>
            <div className="kv-row"><dt className="kv-key">Empreinte SHA-256 source (hexadécimale)</dt><dd className="kv-value">{selected.source_sha256_initial ?? "Non disponible"}</dd></div>
            <div className="kv-row"><dt className="kv-key">Empreinte SHA-256 rapport</dt><dd className="kv-value">{selected.report_sha256 ?? "Non disponible"}</dd></div>
            <div className="kv-row"><dt className="kv-key">Projet scientifique</dt><dd className="kv-value">{selected.scientific_project_id ?? "Aucun lien"}</dd></div>
            <div className="kv-row"><dt className="kv-key">Version de schéma · SHA-256</dt><dd className="kv-value">{selected.scientific_schema_version ? `v${selected.scientific_schema_version} · ${selected.scientific_schema_sha256}` : "Aucun lien"}</dd></div>
            <div className="kv-row"><dt className="kv-key">Expérimentation</dt><dd className="kv-value">{selected.experiment_id ?? "Aucun lien"}</dd></div>
            <div className="kv-row"><dt className="kv-key">Protocole</dt><dd className="kv-value">{selected.protocol_id ?? "Aucun lien"}</dd></div>
          </dl>
          <p className="card-subtitle">Une empreinte SHA-256 permet un contrôle de cohérence du contenu; elle ne constitue ni une signature électronique, ni une certification métrologique.</p>
          <button className="button" type="button" onClick={() => void runVerify()} disabled={busy} style={{ marginTop: 12 }}>
            {busy ? <Loader2 size={14} aria-hidden="true" /> : <CheckCircle2 size={14} aria-hidden="true" />} Vérifier la chaîne
          </button>
          {verify && <p role="status" className="card-subtitle" style={{ marginTop: 10 }}>Résultat {verify.status} · chaîne d’événements {verify.event_chain_valid ? "valide" : "non valide"} · rapport {verify.report_valid === true ? "valide" : "non concluant"} · référence du schéma {verify.schema_reference_valid === false ? "non valide" : "valide"} · référence du protocole {verify.protocol_reference_valid === false ? "non valide" : "valide"} · référence de l’expérimentation {verify.experiment_reference_valid === false ? "non valide" : "valide"} · reçu SHA-256 {verify.receipt_hash_valid === false ? "non valide" : "valide"} · {verify.event_count} événement(s).</p>}
          <h3 className="card-title" style={{ marginTop: 18 }}>Anomalies ({anomalies.length})</h3>
          {anomalies.length === 0 ? <p className="card-subtitle" style={{ marginTop: 6 }}>Aucune donnée d’anomalie disponible ou enregistrée.</p> :
            <ul style={{ fontSize: 11 }}>{anomalies.map((a, index) => <li key={`${a.code}-${a.row ?? index}`}>{a.code} — ligne {a.row ?? "—"} — {a.column ?? "—"} : {a.detail}</li>)}</ul>}
          <h3 className="card-title" style={{ marginTop: 18 }}>Rapport</h3>
          {report ? <pre className="json-block" style={{ marginTop: 8 }}>{JSON.stringify(report, null, 2)}</pre> :
            <p className="card-subtitle" role="status" style={{ marginTop: 6 }}>Rapport non disponible pour cet import.</p>}
          <h3 className="card-title" style={{ marginTop: 18 }}>Reçu de traçabilité</h3>
          {receipt ? <pre className="json-block" style={{ marginTop: 8 }}>{JSON.stringify(receipt, null, 2)}</pre> :
            <p className="card-subtitle" role="status" style={{ marginTop: 6 }}>Reçu non disponible pour cet import.</p>}
        </section>}
        <div className="card card-pad" style={{ marginTop: 16, display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div><strong>{session.email}</strong><p className="card-subtitle">Session active — contrôle d’accès effectué par le backend.</p></div>
          <button className="button" type="button" onClick={logout}><LogOut size={14} aria-hidden="true" /> Déconnexion</button>
        </div>
      </>}
    </div>
  );
}
