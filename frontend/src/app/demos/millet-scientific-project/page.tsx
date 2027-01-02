"use client";

/**
 * Démonstrateur scientifique mil — DONNÉES SYNTHÉTIQUES FICTIVES.
 * Cette page ne calcule rien côté navigateur : classeur, import, contrôle
 * qualité, analyses, indicateurs et rapport PDF proviennent du backend
 * FastAPI authentifié. Les états affichés sont dérivés des réponses réelles
 * (jamais « terminé » sans exécution).
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle, BarChart3, CheckCircle2, FileDown, FileText, Loader2,
  RefreshCw, ShieldCheck, Sprout,
} from "lucide-react";
import {
  createExcelImport, downloadMilletBinary, getMilletIndicators, getMilletQuality,
  inspectExcelWorkbook, listImports, loadStoredSession, restoreSession, runMilletAnalysis,
  seedMilletDemo, signInWithPassword, signOut, verifyImport,
  type AuthSession, type ExcelSheetPreview, type ImtCreateImportResult,
  type ImtVerifyResult, type MilletAnalysis, type MilletDemoIndicators,
  type MilletDemoSeed, type MilletQualityReport,
} from "@/lib/imt-api";

const SYNTHETIC_NOTICE =
  "DONNÉES SYNTHÉTIQUES FICTIVES — DÉMONSTRATION TECHNIQUE. AUCUN RÉSULTAT EXPÉRIMENTAL RÉEL DE L'ISRA.";

const DEMO_SPEC = JSON.stringify({
  version: "imt-csv-import.v1",
  delimiter: ",",
  encoding: "utf-8",
  allow_extra_columns: false,
  timestamp: { column: "observation_date" },
  columns: [
    ["project_id", "string"], ["experiment_id", "string"], ["plot_id", "string"],
    ["block_id", "integer"], ["treatment", "string"], ["replication", "integer"],
    ["sowing_date", "string"], ["observation_date", "string"],
    ["plant_height_cm", "number"], ["leaf_count", "integer"], ["stem_diameter_mm", "number"],
    ["panicle_length_cm", "number"], ["panicle_weight_g", "number"], ["grain_yield_kg_ha", "number"],
    ["soil_ph", "number"], ["soil_moisture_percent", "number"], ["rainfall_mm", "number"],
    ["operator_id", "string"], ["measurement_method", "string"],
  ].map(([key, type]) => ({ source: key, target: key, value_type: type })),
});

type StepState = "Non démarré" | "En cours" | "Terminé" | "Attention requise" | "Bloqué";

function fmt(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : value.toFixed(2);
  return String(value);
}

function stateBadge(state: StepState) {
  const cls = state === "Terminé" ? "text-emerald-700 bg-emerald-50"
    : state === "Attention requise" ? "text-amber-700 bg-amber-50"
    : state === "Bloqué" ? "text-red-700 bg-red-50"
    : state === "En cours" ? "text-sky-700 bg-sky-50"
    : "text-slate-600 bg-slate-100";
  return <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${cls}`}>{state}</span>;
}

export default function MilletDemoPage() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [seed, setSeed] = useState<MilletDemoSeed | null>(null);
  const [workbookFile, setWorkbookFile] = useState<File | null>(null);
  const [sheets, setSheets] = useState<ExcelSheetPreview[]>([]);
  const [sheet, setSheet] = useState("EXPERIMENTAL_DATA");
  const [imported, setImported] = useState<ImtCreateImportResult | null>(null);
  const [verify, setVerify] = useState<ImtVerifyResult | null>(null);
  const [quality, setQuality] = useState<MilletQualityReport | null>(null);
  const [analysis, setAnalysis] = useState<MilletAnalysis | null>(null);
  const [indicators, setIndicators] = useState<MilletDemoIndicators | null>(null);
  const [reportSha, setReportSha] = useState<string | null>(null);
  const [linkedImports, setLinkedImports] = useState(0);

  useEffect(() => {
    const stored = loadStoredSession();
    if (stored) {
      void restoreSession(stored).then((restored) => {
        if (restored) setSession(restored);
      });
    }
  }, []);

  const refreshLinked = useCallback(async (token: string) => {
    try {
      const items = await listImports(token);
      setLinkedImports(items.filter((i) => i.scientific_project_id && i.experiment_id).length);
    } catch {
      setLinkedImports(0);
    }
  }, []);

  useEffect(() => {
    if (session) void refreshLinked(session.accessToken);
  }, [session, refreshLinked]);

  const fail = (err: unknown) => {
    if (err && typeof err === "object" && "status" in err && (err as { status: number }).status === 401) {
      void signOut();
      setSession(null);
    }
    setError(err instanceof Error ? err.message : "Erreur inattendue. Réessayez.");
  };

  async function act(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }

  const token = session?.accessToken ?? "";
  const importId = imported?.import_id ?? null;

  const steps: Array<{ label: string; state: StepState; detail: string }> = useMemo(() => [
    { label: "Organisation, projet, protocole, expérimentation, schéma", state: seed ? "Terminé" : "Non démarré", detail: seed ? `${seed.project_code} · ${seed.protocol_display_code} v${seed.protocol_version} · ${seed.experiment_code}` : "Amorçage via POST /millet-demo/seed (organisation de test explicite)." },
    { label: "Téléchargement du classeur synthétique", state: workbookFile ? "Terminé" : "Non démarré", detail: workbookFile ? workbookFile.name : "Fichier .xlsx généré par le backend (graine fixe documentée)." },
    { label: "Inspection des feuilles", state: sheets.length ? "Terminé" : "Non démarré", detail: sheets.length ? `${sheets.length} feuilles lues réellement.` : "Aperçu multi-feuilles sans persistance." },
    { label: "Import Excel lié", state: imported ? "Terminé" : "Non démarré", detail: imported ? `${imported.accepted_count ?? "—"} lignes acceptées / ${imported.row_count ?? "—"}.` : "Conversion de la feuille choisie puis pipeline d'ingestion existant." },
    { label: "Vérification d'intégrité", state: verify ? (verify.status === "VERIFIED" ? "Terminé" : "Attention requise") : "Non démarré", detail: verify ? `Intégrité des empreintes : ${verify.status} (ne vaut pas validation scientifique).` : "Chaîne d'événements + reçu SHA-256." },
    { label: "Contrôle qualité catégorisé", state: quality ? (quality.status === "FAIL" ? "Bloqué" : quality.status === "WARNING" ? "Attention requise" : "Terminé") : "Non démarré", detail: quality ? `Statut ${quality.status} — aucune correction automatique.` : "Structurel, temporel, agronomique, statistique." },
    { label: "Analyse statistique", state: analysis ? (analysis.anova?.status === "INCONCLUSIVE" ? "Attention requise" : "Terminé") : "Non démarré", detail: analysis ? `ANOVA : ${String(analysis.anova?.status ?? "—")}.` : "Descriptives, ANOVA BCR conditionnelle, Tukey seulement si justifié." },
    { label: "Suivi-évaluation calculé", state: indicators ? "Terminé" : "Non démarré", detail: indicators ? `${indicators.indicators.length} indicateurs calculés depuis les données.` : "Aucun chiffre codé en dur." },
    { label: "Rapport PDF", state: reportSha ? "Terminé" : "Non démarré", detail: reportSha ? `SHA-256 du PDF : ${reportSha.slice(0, 16)}…` : "Généré depuis les données stockées." },
  ], [seed, workbookFile, sheets, imported, verify, quality, analysis, indicators, reportSha]);

  const yieldRows = useMemo(() => {
    const by = analysis?.yield_final?.by_treatment ?? {};
    return Object.keys(by).sort().map((t) => ({ treatment: t, ...(by[t] ?? {}) }));
  }, [analysis]);

  const growthHeights = useMemo(() => {
    const series = analysis?.growth_series ?? {};
    const dates = Array.from(new Set(Object.values(series).flatMap((pts) => pts.map((p) => String(p.observation_date ?? ""))))).sort();
    return dates.map((d) => ({
      date: d.slice(0, 10),
      values: Object.keys(series).sort().map((t) => {
        const point = series[t]?.find((p) => String(p.observation_date ?? "") === d);
        return typeof point?.plant_height_cm === "number" ? point.plant_height_cm : null;
      }),
    }));
  }, [analysis]);

  const maxYield = Math.max(1, ...yieldRows.map((r) => (typeof r.mean === "number" ? r.mean : 0)));
  const maxHeight = Math.max(1, ...growthHeights.flatMap((g) => g.values.filter((v): v is number => v !== null)));

  if (!session) {
    return (
      <main className="mx-auto max-w-xl px-4 py-16">
        <p className="text-center text-sm font-semibold text-amber-700">{SYNTHETIC_NOTICE}</p>
        <h1 className="mt-4 text-center text-2xl font-bold text-emerald-950">Démonstrateur mil — données synthétiques</h1>
        <p className="mt-3 text-center text-sm text-slate-600">
          Connectez-vous avec un compte de l&apos;environnement de démonstration pour accéder au parcours complet.
          Aucune donnée réelle n&apos;est utilisée.
        </p>
        <form className="mt-8 space-y-3" onSubmit={(e) => { e.preventDefault(); void act(async () => setSession(await signInWithPassword(email, password))); }}>
          <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Adresse courriel" className="w-full rounded-lg border px-3 py-2" />
          <input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Mot de passe" className="w-full rounded-lg border px-3 py-2" />
          {error && <p className="text-sm text-red-700">{error}</p>}
          <button disabled={busy} className="flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-800 px-4 py-2 text-white disabled:opacity-60">
            {busy && <Loader2 className="h-4 w-4 animate-spin" />} Se connecter
          </button>
        </form>
        <p className="mt-4 text-center text-xs text-slate-500"><Link href="/imports" className="underline">Aller à la page Imports</Link></p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl px-4 py-10">
      <header className="border-b border-emerald-100 pb-6">
        <p className="flex items-center gap-2 text-sm font-semibold text-amber-700"><AlertTriangle className="h-4 w-4" /> {SYNTHETIC_NOTICE}</p>
        <h1 className="mt-3 flex items-center gap-2 text-3xl font-bold text-emerald-950"><Sprout className="h-8 w-8 text-emerald-700" /> Projet scientifique mil — démonstrateur technique</h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-600">
          Évaluation comparative de stratégies de fertilisation du mil au Sénégal (projet fictif pédagogique).
          Parcours réel : amorçage → classeur Excel synthétique → import lié → intégrité → qualité → analyse → suivi-évaluation → rapport PDF.
          Les états ci-dessous sont dérivés des réponses du backend.
        </p>
        <div className="mt-3 flex flex-wrap gap-2 text-xs">
          <button onClick={() => { void signOut(); setSession(null); }} className="rounded-full border px-3 py-1">Se déconnecter</button>
          <Link href="/imports" className="rounded-full border px-3 py-1">Page Imports</Link>
          <span className="rounded-full bg-slate-100 px-3 py-1">Imports liés trouvés : {linkedImports}</span>
        </div>
      </header>

      {error && <p className="mt-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-800">{error}</p>}

      <section className="mt-8">
        <h2 className="text-lg font-semibold text-emerald-950">Étapes du parcours (état réel)</h2>
        <div className="mt-3 grid gap-2 md:grid-cols-2">
          {steps.map((s) => (
            <div key={s.label} className="flex items-start justify-between gap-3 rounded-xl border bg-white px-4 py-3">
              <div>
                <p className="text-sm font-medium">{s.label}</p>
                <p className="text-xs text-slate-500">{s.detail}</p>
              </div>
              {stateBadge(s.state)}
            </div>
          ))}
        </div>
      </section>

      <section className="mt-10 grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border bg-white p-5">
          <h2 className="font-semibold text-emerald-950">1 · Organisation, projet, protocole, expérimentation, schéma</h2>
          <p className="mt-1 text-sm text-slate-600">Amorce une organisation de test explicite (aucun contournement d&apos;onboarding). Idempotent.</p>
          <button disabled={busy} onClick={() => void act(async () => setSeed(await seedMilletDemo(token)))} className="mt-3 rounded-lg bg-emerald-800 px-4 py-2 text-sm text-white disabled:opacity-60">
            {busy ? "Traitement…" : "Amorcer la démo (seed)"}
          </button>
          {seed && (
            <dl className="mt-4 space-y-1 text-sm">
              <div><dt className="inline font-medium">Projet : </dt><dd className="inline">{seed.project_code} ({seed.project_id})</dd></div>
              <div><dt className="inline font-medium">Protocole : </dt><dd className="inline">{seed.protocol_display_code} v{seed.protocol_version} — {seed.protocol_id}</dd></div>
              <div><dt className="inline font-medium">Expérimentation : </dt><dd className="inline">{seed.experiment_code} — {seed.experiment_id}</dd></div>
              <div><dt className="inline font-medium">Schéma : </dt><dd className="inline">{seed.schema_id} v{seed.schema_version} — {seed.scientific_schema_id}</dd></div>
            </dl>
          )}
        </div>

        <div className="rounded-2xl border bg-white p-5">
          <h2 className="font-semibold text-emerald-950">2 · Classeur Excel synthétique et inspection</h2>
          <div className="mt-3 flex flex-wrap gap-2">
            <button disabled={busy} onClick={() => void act(async () => {
              const { blob } = await downloadMilletBinary(token, "/api/v1/millet-demo/workbook");
              const file = new File([blob], "ISRA-DEMO-MIL-001_donnees.xlsx", { type: blob.type });
              setWorkbookFile(file);
              const inspected = await inspectExcelWorkbook(token, file);
              setSheets(inspected.sheets);
              if (!inspected.sheets.some((s) => s.name === "EXPERIMENTAL_DATA")) setSheet(inspected.sheets[0]?.name ?? "");
            })} className="rounded-lg bg-emerald-800 px-4 py-2 text-sm text-white disabled:opacity-60">
              <FileDown className="mr-1 inline h-4 w-4" /> Télécharger et inspecter le classeur
            </button>
            <input type="file" accept=".xlsx" className="text-sm" onChange={(e) => {
              const f = e.target.files?.[0] ?? null;
              setWorkbookFile(f);
              if (f) void act(async () => setSheets((await inspectExcelWorkbook(token, f)).sheets));
            }} />
          </div>
          {sheets.length > 0 && (
            <div className="mt-3">
              <label className="text-sm font-medium">Feuille à importer : </label>
              <select value={sheet} onChange={(e) => setSheet(e.target.value)} className="rounded border px-2 py-1 text-sm">
                {sheets.map((s) => <option key={s.name} value={s.name}>{s.name} ({s.max_row} lignes)</option>)}
              </select>
              <p className="mt-2 text-xs text-slate-500">Feuilles détectées : {sheets.map((s) => s.name).join(", ")}. L&apos;aperçu reste côté backend ; seule la feuille choisie est importée.</p>
            </div>
          )}
        </div>

        <div className="rounded-2xl border bg-white p-5">
          <h2 className="font-semibold text-emerald-950">3 · Import Excel lié (mapping démo)</h2>
          <p className="mt-1 text-sm text-slate-600">Projet + schéma + expérimentation + protocole. Idempotence gérée par le backend.</p>
          <button disabled={busy || !seed || !workbookFile} onClick={() => void act(async () => {
            const result = await createExcelImport(token, workbookFile as File, DEMO_SPEC, {
              project_id: seed!.project_id, scientific_schema_id: seed!.scientific_schema_id,
              experiment_id: seed!.experiment_id, protocol_id: seed!.protocol_id,
            }, sheet);
            setImported(result);
            setQuality(null); setAnalysis(null); setVerify(null); setReportSha(null);
            await refreshLinked(token);
          })} className="mt-3 rounded-lg bg-emerald-800 px-4 py-2 text-sm text-white disabled:opacity-60">
            Importer la feuille « {sheet} »
          </button>
          {imported && (
            <p className="mt-3 text-sm">
              Import <code>{imported.import_id}</code> — {imported.accepted_count ?? "—"}/{imported.row_count ?? "—"} lignes acceptées.
              {imported.excel_source && <> Feuille : {imported.excel_source.excel_sheet} · SHA-256 xlsx : <code>{imported.excel_source.source_file_sha256.slice(0, 16)}…</code></>}
            </p>
          )}
          <button disabled={busy || !importId} onClick={() => void act(async () => setVerify(await verifyImport(token, importId as string)))} className="mt-2 rounded-lg border px-4 py-2 text-sm disabled:opacity-60">
            <ShieldCheck className="mr-1 inline h-4 w-4" /> Vérifier l&apos;intégrité des empreintes
          </button>
          {verify && <p className="mt-2 text-sm">Statut d&apos;intégrité : <b>{verify.status}</b> (cohérence interne seulement — pas une validation scientifique).</p>}
        </div>

        <div className="rounded-2xl border bg-white p-5">
          <h2 className="font-semibold text-emerald-950">4 · Contrôle qualité catégorisé</h2>
          <p className="mt-1 text-sm text-slate-600">Aucune correction automatique ; les atypiques sont signalés et conservés.</p>
          <button disabled={busy || !importId} onClick={() => void act(async () => setQuality(await getMilletQuality(token, importId as string)))} className="mt-3 rounded-lg bg-emerald-800 px-4 py-2 text-sm text-white disabled:opacity-60">
            Lancer le contrôle qualité
          </button>
          {quality && (
            <div className="mt-3 text-sm">
              <p>Statut : <b>{quality.status}</b> · lignes {fmt(quality.counts.rows)} · manquantes requises {fmt(quality.counts.missing_required_values)} · doublons {fmt(quality.counts.duplicates)} · atypiques IQR {fmt(quality.counts.iqr_outliers)} (conservées)</p>
              <ul className="mt-2 max-h-48 space-y-1 overflow-auto text-xs">
                {quality.checks.filter((c) => c.status !== "PASS").slice(0, 12).map((c, i) => (
                  <li key={i}><b>{c.category}/{c.code}</b> [{c.status}] {c.detail}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </section>

      <section className="mt-6 rounded-2xl border bg-white p-5">
        <h2 className="flex items-center gap-2 font-semibold text-emerald-950"><BarChart3 className="h-5 w-5" /> 5 · Analyse statistique depuis les données importées</h2>
        <button disabled={busy || !importId} onClick={() => void act(async () => setAnalysis(await runMilletAnalysis(token, importId as string)))} className="mt-3 rounded-lg bg-emerald-800 px-4 py-2 text-sm text-white disabled:opacity-60">
          Exécuter l&apos;analyse
        </button>
        {analysis && (
          <div className="mt-4">
            <p className="text-sm">
              ANOVA bloc + traitement : <b>{String(analysis.anova?.status ?? "—")}</b>
              {typeof analysis.anova?.p_treatment === "number" ? <> · p = {fmt(analysis.anova.p_treatment)}</> : null}
              {analysis.anova?.reason ? <> — {String(analysis.anova.reason)}</> : null}
            </p>
            <div className="mt-4 grid gap-6 lg:grid-cols-2">
              <div>
                <h3 className="text-sm font-medium">Rendement final moyen par traitement (kg/ha)</h3>
                <svg viewBox="0 0 420 190" className="mt-2 w-full" role="img" aria-label="Barres du rendement par traitement">
                  {yieldRows.map((r, i) => {
                    const h = typeof r.mean === "number" ? (r.mean / maxYield) * 140 : 0;
                    return (
                      <g key={r.treatment}>
                        <rect x={50 + i * 85} y={160 - h} width={52} height={h} fill="#174D3B" />
                        <text x={76 + i * 85} y={178} textAnchor="middle" fontSize="11">{r.treatment}</text>
                        <text x={76 + i * 85} y={152 - h} textAnchor="middle" fontSize="10">{fmt(r.mean)}</text>
                      </g>
                    );
                  })}
                </svg>
                <table className="mt-2 w-full text-sm">
                  <thead><tr className="text-left"><th>Traitement</th><th>n</th><th>Moyenne</th><th>Écart-type</th><th>IC95</th></tr></thead>
                  <tbody>{yieldRows.map((r) => (
                    <tr key={r.treatment} className="border-t"><td>{r.treatment}</td><td>{fmt(r.n)}</td><td>{fmt(r.mean)}</td><td>{fmt(r.sd)}</td>
                      <td>{Array.isArray(r.mean_ci95) ? `[${fmt(r.mean_ci95[0])}, ${fmt(r.mean_ci95[1])}]` : "—"}</td></tr>
                  ))}</tbody>
                </table>
              </div>
              <div>
                <h3 className="text-sm font-medium">Croissance : hauteur moyenne (cm) par date</h3>
                <svg viewBox="0 0 420 190" className="mt-2 w-full" role="img" aria-label="Hauteur moyenne par date et traitement">
                  {growthHeights.map((g, gi) => (
                    <g key={g.date}>
                      <text x={40 + gi * 95} y={182} textAnchor="middle" fontSize="10">{g.date}</text>
                      {g.values.map((v, vi) => v === null ? null : (
                        <rect key={vi} x={22 + gi * 95 + vi * 18} y={160 - (v / maxHeight) * 135} width={14} height={(v / maxHeight) * 135} fill={["#174D3B", "#5B8C5A", "#9DBE9C", "#2F6690"][vi] ?? "#174D3B"} />
                      ))}
                    </g>
                  ))}
                </svg>
                <p className="text-xs text-slate-500">Séries calculées par le backend depuis les records importés (aucune valeur codée en dur ici).</p>
              </div>
            </div>
            <ul className="mt-3 space-y-1 text-xs text-slate-600">
              {(analysis.limits ?? []).map((l, i) => <li key={i}>Limite : {l}</li>)}
            </ul>
          </div>
        )}
      </section>

      <section className="mt-6 grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border bg-white p-5">
          <h2 className="font-semibold text-emerald-950">6 · Suivi-évaluation calculé</h2>
          <button disabled={busy || !seed} onClick={() => void act(async () => setIndicators(await getMilletIndicators(token, seed!.project_id)))} className="mt-3 rounded-lg bg-emerald-800 px-4 py-2 text-sm text-white disabled:opacity-60">
            Calculer les indicateurs
          </button>
          {indicators && (
            <table className="mt-3 w-full text-sm">
              <thead><tr className="text-left"><th>Indicateur</th><th>Cible</th><th>Réalisation</th><th>Origine</th></tr></thead>
              <tbody>{indicators.indicators.map((ind) => (
                <tr key={ind.code} className="border-t"><td>{ind.name}<span className="block text-xs text-slate-400">{ind.code}</span></td>
                  <td>{fmt(ind.target)}</td><td>{fmt(ind.actual)}</td><td>{ind.value_origin}</td></tr>
              ))}</tbody>
            </table>
          )}
        </div>

        <div className="rounded-2xl border bg-white p-5">
          <h2 className="font-semibold text-emerald-950">7 · Rapport PDF et traçabilité</h2>
          <p className="mt-1 text-sm text-slate-600">PDF généré par le backend depuis l&apos;import, la qualité et l&apos;analyse stockés.</p>
          <button disabled={busy || !importId} onClick={() => void act(async () => {
            const { blob, sha256 } = await downloadMilletBinary(token, `/api/v1/imports/${importId}/report-pdf`, { method: "POST" });
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = `IMT_mil_${importId}_rapport.pdf`;
            a.click();
            URL.revokeObjectURL(url);
            setReportSha(sha256);
          })} className="mt-3 rounded-lg bg-emerald-800 px-4 py-2 text-sm text-white disabled:opacity-60">
            <FileText className="mr-1 inline h-4 w-4" /> Générer et télécharger le PDF
          </button>
          {reportSha && <p className="mt-3 flex items-center gap-1 text-sm text-emerald-800"><CheckCircle2 className="h-4 w-4" /> SHA-256 du rapport : <code>{reportSha}</code></p>}
          {imported && (
            <dl className="mt-3 space-y-1 text-sm">
              <div><dt className="inline font-medium">Import : </dt><dd className="inline"><code>{imported.import_id}</code></dd></div>
              <div><dt className="inline font-medium">Trace : </dt><dd className="inline"><code>{imported.trace_id}</code></dd></div>
              {imported.excel_source && <div><dt className="inline font-medium">Source xlsx : </dt><dd className="inline"><code>{imported.excel_source.source_file_sha256}</code></dd></div>}
            </dl>
          )}
          <p className="mt-3 text-xs text-slate-500">
            VERIFIED atteste la cohérence interne des empreintes ; ce n&apos;est pas une validation scientifique.
            Historique complet : <Link href="/imports" className="underline">page Imports</Link>.
          </p>
          <button disabled={busy} onClick={() => void refreshLinked(token)} className="mt-2 inline-flex items-center gap-1 rounded-full border px-3 py-1 text-xs">
            <RefreshCw className="h-3 w-3" /> Actualiser les imports liés
          </button>
        </div>
      </section>
    </main>
  );
}
