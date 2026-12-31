"use client";

import { useMemo, useRef, useState } from "react";
import Link from "next/link";
import ExcelJS from "exceljs";
import { ArrowLeft, BarChart3, CheckCircle2, Download, FileSpreadsheet, Fingerprint, ShieldCheck, Upload, AlertTriangle, Printer } from "lucide-react";
import { PageHeader, SectionCard, StatusPill } from "@/components/ui";
import {
  analyzeDataset, autoMapHeaders, FIELD_DEFINITIONS, mapGrid, parseCsvText, REQUIRED_FIELDS,
  summarizeIndicators, TREATMENT_LABELS, validateDataset,
  type Cell, type DemoRow, type Grid, type QualityReport,
} from "@/lib/agriculture-demo";

type ImportRecord = {
  fileName: string; fileSize: number; fileSha256: string; format: string; sheet: string;
  importedAt: string; importId: string; runId: string; rows: DemoRow[]; quality: QualityReport;
  mapping: Record<string, string>;
};

const MAX_FILE_BYTES = 25 * 1024 * 1024;
const VARS = FIELD_DEFINITIONS;
const COLORS: Record<string, string> = { T0: "#83928b", T1: "#2c8a61", T2: "#477a9f", T3: "#b0813c" };
const nf = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });
const pct = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });
const fileSizeLabel = (bytes: number) => `${nf.format(bytes / 1024)} Ko`;
const makeId = (prefix: string) => `${prefix}-${typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : Math.random().toString(36).slice(2)}`;

function flattenCell(value: ExcelJS.CellValue): Cell {
  if (value === null || value === undefined) return null;
  if (value instanceof Date || typeof value === "string" || typeof value === "number") return value;
  if (typeof value === "object") {
    if ("result" in value) return flattenCell(value.result as ExcelJS.CellValue);
    if ("text" in value) return String(value.text ?? "");
    if ("richText" in value) return (value.richText ?? []).map((part) => part.text).join("");
    if ("hyperlink" in value) {
      const link = value as { text?: unknown; hyperlink?: unknown };
      return String(link.text ?? link.hyperlink ?? "");
    }
  }
  return String(value);
}

async function readWorkbook(file: File): Promise<{ workbook: ExcelJS.Workbook; names: string[] }> {
  const workbook = new ExcelJS.Workbook();
  await workbook.xlsx.load(await file.arrayBuffer());
  return { workbook, names: workbook.worksheets.map((sheet) => sheet.name) };
}

function worksheetGrid(workbook: ExcelJS.Workbook, sheetName: string): Grid {
  const sheet = workbook.getWorksheet(sheetName);
  if (!sheet) throw new Error("La feuille choisie n’existe plus dans ce classeur.");
  const grid: Grid = [];
  sheet.eachRow({ includeEmpty: false }, (row) => {
    const values: Cell[] = [];
    for (let col = 1; col <= sheet.columnCount; col += 1) values.push(flattenCell(row.getCell(col).value));
    grid.push(values);
  });
  return grid;
}

function chooseHeaderRow(grid: Grid): Grid {
  const required = new Set<string>(REQUIRED_FIELDS);
  const headerIndex = grid.findIndex((row) => row.some((item) => required.has(String(item ?? "").trim().toLowerCase())));
  return headerIndex > 0 ? grid.slice(headerIndex) : grid;
}

function downloadJson(filename: string, value: unknown) {
  const blob = new Blob([JSON.stringify(value, null, 2)], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a"); a.href = url; a.download = filename; a.click(); URL.revokeObjectURL(url);
}

function YieldChart({ summaries, source }: { summaries: ReturnType<typeof analyzeDataset>["summaries"]; source: string }) {
  if (!summaries.length) return <p className="section-note">Aucune ligne de rendement final analysable.</p>;
  const max = Math.max(...summaries.map((item) => item.ci95High), 1) * 1.12;
  const w = 720, h = 285, left = 68, top = 18, bottom = 52, plotH = h - top - bottom;
  return <div>
    <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Rendement moyen par traitement avec intervalle de confiance à 95 %" style={{ width: "100%", height: "auto", maxHeight: 320 }}>
      {[0, .25, .5, .75, 1].map((ratio) => <g key={ratio}><line x1={left} x2={w - 14} y1={top + ratio * plotH} y2={top + ratio * plotH} stroke="#e7eeea"/><text x={left - 9} y={top + ratio * plotH + 4} textAnchor="end" fontSize="10" fill="#687a70">{nf.format(max * (1 - ratio))}</text></g>)}
      {summaries.map((item, i) => {
        const x = left + 60 + i * 150, barW = 64, y = top + (1 - item.mean / max) * plotH;
        const hiY = top + (1 - item.ci95High / max) * plotH, loY = top + (1 - item.ci95Low / max) * plotH;
        return <g key={item.treatment}><rect x={x} y={y} width={barW} height={top + plotH - y} rx="5" fill={COLORS[item.treatment] ?? "#567"} opacity=".86"/><line x1={x + barW / 2} x2={x + barW / 2} y1={hiY} y2={loY} stroke="#203d30" strokeWidth="2"/><line x1={x + 18} x2={x + barW - 18} y1={hiY} y2={hiY} stroke="#203d30" strokeWidth="2"/><line x1={x + 18} x2={x + barW - 18} y1={loY} y2={loY} stroke="#203d30" strokeWidth="2"/><text x={x + barW / 2} y={Math.max(12, y - 8)} textAnchor="middle" fontSize="10" fontWeight="700" fill="#233a2f">{nf.format(item.mean)}</text><text x={x + barW / 2} y={h - 25} textAnchor="middle" fontSize="11" fill="#3c5146">{item.treatment} · n={item.n}</text></g>;
      })}
      <text transform={`translate(16 ${top + plotH / 2}) rotate(-90)`} textAnchor="middle" fontSize="10" fill="#687a70">Rendement (kg/ha)</text>
    </svg>
    <p className="section-note">Moyenne par unité expérimentale; moustaches = IC à 95 % t de Student, calculés séparément par traitement. Source : {source}. Méthode : {summaries.length} groupes; {summaries.reduce((n, item) => n + item.n, 0)} récoltes finales.</p>
  </div>;
}

function GrowthChart({ series, source }: { series: ReturnType<typeof analyzeDataset>["heightSeries"]; source: string }) {
  const dates = [...new Set(series.map((item) => item.date))].sort();
  if (dates.length < 2) return <p className="section-note">Deux dates de mesure de hauteur au minimum sont nécessaires au graphique longitudinal.</p>;
  const values = series.map((item) => item.mean), min = Math.min(...values) - 6, max = Math.max(...values) + 6;
  const w = 720, h = 285, left = 58, top = 18, bottom = 50, right = 18, plotH = h - top - bottom, plotW = w - left - right;
  const x = (date: string) => left + dates.indexOf(date) * plotW / (dates.length - 1);
  const y = (value: number) => top + (max - value) * plotH / (max - min || 1);
  const treatments = [...new Set(series.map((item) => item.treatment))].sort();
  return <div><svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Évolution moyenne de la hauteur selon le traitement" style={{ width: "100%", height: "auto", maxHeight: 320 }}>
    {[0, .25, .5, .75, 1].map((ratio) => <g key={ratio}><line x1={left} x2={w - right} y1={top + ratio * plotH} y2={top + ratio * plotH} stroke="#e7eeea"/><text x={left - 8} y={top + ratio * plotH + 4} textAnchor="end" fontSize="10" fill="#687a70">{nf.format(max - ratio * (max - min))}</text></g>)}
    {treatments.map((treatment) => { const points = dates.map((date) => series.find((item) => item.date === date && item.treatment === treatment)).filter((item): item is (typeof series)[number] => Boolean(item)); return <g key={treatment}><polyline points={points.map((item) => `${x(item.date)},${y(item.mean)}`).join(" ")} fill="none" stroke={COLORS[treatment] ?? "#567"} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/>{points.map((item) => <circle key={item.date} cx={x(item.date)} cy={y(item.mean)} r="4" fill="white" stroke={COLORS[treatment] ?? "#567"} strokeWidth="3"/>)}<text x={w - 110} y={top + treatments.indexOf(treatment) * 17} fontSize="10" fill={COLORS[treatment] ?? "#567"}>{TREATMENT_LABELS[treatment] ?? treatment}</text></g>; })}
    {dates.map((date) => <text key={date} x={x(date)} y={h - 24} textAnchor="middle" fontSize="9" fill="#687a70">{new Date(`${date}T00:00:00Z`).toLocaleDateString("fr-FR", { day: "2-digit", month: "short", timeZone: "UTC" })}</text>)}
    <text transform={`translate(15 ${top + plotH / 2}) rotate(-90)`} textAnchor="middle" fontSize="10" fill="#687a70">Hauteur moyenne (cm)</text>
  </svg><p className="section-note">Moyenne des parcelles observées à chaque date; les mesures répétées restent longitudinales et ne sont pas traitées comme des unités indépendantes. Source : {source}; {series.reduce((sum, item) => sum + item.n, 0)} mesures.</p></div>;
}

export default function IsraResearchEvaluationDemoPage() {
  const workbookRef = useRef<ExcelJS.Workbook | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [sheetNames, setSheetNames] = useState<string[]>([]);
  const [selectedSheet, setSelectedSheet] = useState("");
  const [grid, setGrid] = useState<Grid>([]);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [imported, setImported] = useState<ImportRecord | null>(null);
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);

  const sourceGrid = useMemo(() => chooseHeaderRow(grid), [grid]);
  const headers = sourceGrid[0]?.map((cell) => String(cell ?? "").trim()) ?? [];
  const mappedRows = useMemo(() => sourceGrid.length > 1 ? mapGrid(sourceGrid, mapping) : [], [sourceGrid, mapping]);
  const currentQuality = useMemo(() => grid.length > 1 ? validateDataset(mappedRows, Math.max(0, (sourceGrid[0]?.length ?? 0) - 1), mapping) : null, [grid.length, mappedRows, mapping, sourceGrid]);
  const analysis = useMemo(() => imported ? analyzeDataset(imported.rows) : null, [imported]);
  const indicators = useMemo(() => imported && analysis ? summarizeIndicators(imported.rows, analysis) : null, [imported, analysis]);

  async function chooseFile(selected?: File) {
    setError(""); setImported(null); setFile(null); setGrid([]); setMapping({}); setSheetNames([]); setSelectedSheet(""); workbookRef.current = null;
    if (!selected) return;
    if (!/\.(csv|xlsx)$/i.test(selected.name)) { setError("Format refusé : choisissez un fichier .csv ou .xlsx."); return; }
    if (selected.size > MAX_FILE_BYTES) { setError("Le fichier dépasse la limite locale de 25 Mio."); return; }
    if (!selected.size) { setError("Le fichier est vide."); return; }
    setWorking(true);
    try {
      setFile(selected);
      if (/\.csv$/i.test(selected.name)) {
        const text = await selected.text();
        const firstLine = text.split(/\r?\n/, 1)[0] ?? "";
        const delimiter = firstLine.includes(";") && !firstLine.includes(",") ? ";" : ",";
        const parsed = parseCsvText(text, delimiter);
        setGrid(parsed); setSheetNames(["CSV"]); setSelectedSheet("CSV"); setMapping(autoMapHeaders(parsed[0] ?? []));
      } else {
        const { workbook, names } = await readWorkbook(selected);
        workbookRef.current = workbook; setSheetNames(names);
        const best = names.find((name) => /donn[eé]es exp[eé]rimentales/i.test(name)) ?? names[0] ?? "";
        setSelectedSheet(best);
        const parsed = chooseHeaderRow(worksheetGrid(workbook, best));
        setGrid(parsed); setMapping(autoMapHeaders(parsed[0] ?? []));
      }
    } catch (cause) {
      setFile(null); setGrid([]);
      setError(cause instanceof Error ? cause.message : "Lecture impossible. Le fichier est peut-être mal formé ou protégé.");
    } finally { setWorking(false); }
  }

  function changeSheet(name: string) {
    setSelectedSheet(name); setImported(null); setError("");
    try {
      const next = name === "CSV" ? grid : chooseHeaderRow(worksheetGrid(workbookRef.current!, name));
      setGrid(next); setMapping(autoMapHeaders(next[0] ?? []));
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Lecture de la feuille impossible."); }
  }

  async function runImport() {
    if (!file || !sourceGrid.length) return;
    setWorking(true); setError(""); setImported(null);
    try {
      const rows = mapGrid(sourceGrid, mapping);
      const quality = validateDataset(rows, headers.length, mapping);
      const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
      const fileSha256 = [...new Uint8Array(digest)].map((value) => value.toString(16).padStart(2, "0")).join("");
      const importedAt = new Date().toISOString();
      setImported({ fileName: file.name, fileSize: file.size, fileSha256, format: file.name.toLowerCase().endsWith(".xlsx") ? "XLSX" : "CSV", sheet: selectedSheet, importedAt, importId: makeId("IMT-AGRI-IMPORT"), runId: makeId("IMT-AGRI-ANALYSIS"), rows, quality, mapping: { ...mapping } });
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Import local impossible."); }
    finally { setWorking(false); }
  }

  function downloadReceipt() {
    if (!imported || !analysis || !indicators) return;
    downloadJson(`${imported.importId}_receipt.json`, {
      project_id: "ISRA-DEMO-MIL-001", dataset_id: makeId("DATASET"), import_id: imported.importId,
      analysis_run_id: imported.runId, source_filename: imported.fileName, source_format: imported.format,
      source_size_bytes: imported.fileSize, source_sha256: imported.fileSha256, imported_at: imported.importedAt,
      sheet: imported.sheet, row_count: imported.rows.length, column_count: headers.length,
      quality: imported.quality, analysis_method: "Statistiques descriptives; ANOVA additive en blocs randomisés si plan final équilibré; IC t à 95 % par traitement.",
      analysis: { treatment_summary: analysis.summaries, blocked_anova: analysis.anova, indicators },
      software: "IMT agricultural demo · client-side browser calculation · ExcelJS 4.4.0",
      status: "PENDING", persistence: "session navigateur uniquement; aucun historique serveur",
      limitation: "Le SHA-256 identifie les octets du fichier; il ne certifie pas l'exactitude des mesures ni leur validation scientifique.",
      synthetic_notice: "Données entièrement synthétiques; aucune affiliation ni validation scientifique de l'ISRA.",
    });
  }

  const canAnalyze = Boolean(imported && analysis?.finalRows.length);
  const previewRows = sourceGrid.slice(1, 9);

  return <>
    <PageHeader eyebrow="Recherche agricole · démonstration isolée" title="ISRA Research & Evaluation Demo" description="Parcours pédagogique sur un projet fictif consacré au mil. Importez un fichier CSV ou Excel, vérifiez son contenu, puis calculez des résultats à partir de ses lignes." actions={<Link className="button" href="/"><ArrowLeft size={14} /> Retour</Link>} />
    <div className="preview-banner green" role="note" style={{ marginTop: 16 }}>
      <ShieldCheck size={18} /><div><strong>DÉMONSTRATION AGRICOLE — DONNÉES SYNTHÉTIQUES FICTIVES</strong><p>« Les données, observations, traitements et résultats présentés dans cette démonstration sont entièrement synthétiques. Ils ne proviennent pas de l’ISRA et ne constituent pas des résultats expérimentaux réels. Cette démonstration illustre les capacités techniques de la plateforme IMT. »</p></div>
    </div>
    <div className="preview-banner blue" role="note" style={{ marginTop: 10 }}><Fingerprint size={17} /><div><strong>Traitement local au navigateur</strong><p>Le fichier n’est pas envoyé à l’API IMT. L’empreinte SHA-256, l’import et l’analyse ne sont conservés que dans cette session. Il n’y a ni journal backend ni stockage multi-organisation pour ce parcours.</p></div></div>

    <section className="card card-pad section-block" aria-labelledby="project-heading">
      <div className="section-head"><div><p className="eyebrow" style={{ marginBottom: 5 }}>Projet unique · campagne 2026 · site fictif</p><h2 id="project-heading" className="section-title">Évaluation comparative de l’effet de différentes stratégies de fertilisation sur la croissance et le rendement du mil au Sénégal</h2></div><StatusPill tone="amber">PENDING · revue humaine absente</StatusPill></div>
      <div className="snapshot-grid"><div><span className="field-label">Identifiant</span><span className="field-value mono">ISRA-DEMO-MIL-001</span></div><div><span className="field-label">Culture / discipline</span><span className="field-value">Mil (Pennisetum glaucum) · Agronomie</span></div><div><span className="field-label">Site / campagne</span><span className="field-value">Centre du Sénégal fictif · 2026</span></div><div><span className="field-label">Dispositif</span><span className="field-value">BCRD · 4 traitements · 5 blocs · 20 parcelles</span></div><div><span className="field-label">Responsable et équipe</span><span className="field-value">Personnes et structure entièrement fictives</span></div><div><span className="field-label">Mesures</span><span className="field-value">4 dates de croissance · récolte finale par parcelle</span></div></div>
      <div className="data-table-wrap" style={{ marginTop: 16 }}><table className="data-table" style={{ minWidth: 520 }}><thead><tr><th>Code</th><th>Traitement du protocole</th><th>Répétitions</th></tr></thead><tbody>{[["T0", "Témoin — sans fertilisation supplémentaire"], ["T1", "Fertilisation organique"], ["T2", "Fertilisation minérale"], ["T3", "Fertilisation combinée"]].map(([code, name]) => <tr key={code}><td className="table-id">{code}</td><td>{name}</td><td>5</td></tr>)}</tbody></table></div>
    </section>

    <section className="card card-pad section-block" aria-labelledby="import-heading">
      <div className="card-heading"><div><h2 id="import-heading" className="card-title">Importer un jeu de données</h2><p className="card-subtitle">CSV ou XLSX · 25 Mio maximum · choix de la feuille · aperçu · association des colonnes · contrôles techniques.</p></div><FileSpreadsheet size={20} color="#277454" /></div>
      <p className="section-note" style={{ marginTop: 0 }}>Exemple synthétique à télécharger : <a className="inline-link" href="/demos/agriculture/ISRA-DEMO-MIL-001_donnees.xlsx" download>Télécharger le classeur Excel</a> · <a className="inline-link" href="/demos/agriculture/ISRA-DEMO-MIL-001_donnees.csv" download>Télécharger le CSV</a>.</p>
      <label style={{ display: "block", marginTop: 12, color: "var(--ink-soft)", fontSize: 11, fontWeight: 650 }}>Fichier source
        <input type="file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onChange={(event) => void chooseFile(event.target.files?.[0])} style={{ display: "block", width: "100%", marginTop: 7, padding: 11, border: "1px dashed #bdcec4", borderRadius: 9, background: "#fbfdfc" }} />
      </label>
      {working && <div className="state-card" role="status" style={{ marginTop: 12 }}><Upload size={16} /><div><strong>Lecture et calcul en cours…</strong><p>Les octets du fichier restent dans ce navigateur.</p></div></div>}
      {error && <div className="preview-banner" role="alert" style={{ marginTop: 12 }}><AlertTriangle size={17} /><div><strong>Import impossible</strong><p>{error}</p></div></div>}
      {sheetNames.length > 1 && <label style={{ display: "block", maxWidth: 420, marginTop: 14, color: "var(--ink-soft)", fontSize: 11 }}>Feuille à lire<select className="select-input" value={selectedSheet} onChange={(event) => changeSheet(event.target.value)} style={{ display: "block", marginTop: 6 }}>{sheetNames.map((name) => <option key={name} value={name}>{name}</option>)}</select></label>}
      {file && grid.length > 0 && <>
        <div className="status-grid" style={{ marginTop: 15 }}><div className="status-tile"><div className="status-tile-title">Fichier détecté</div><div className="status-tile-value">{file.name}</div><div className="status-tile-note">{fileSizeLabel(file.size)} · {selectedSheet}</div></div><div className="status-tile"><div className="status-tile-title">Aperçu</div><div className="status-tile-value">{Math.max(grid.length - 1, 0)} lignes · {headers.length} colonnes</div><div className="status-tile-note">En-têtes lus depuis le fichier</div></div><div className="status-tile"><div className="status-tile-title">Format</div><div className="status-tile-value">{file.name.toLowerCase().endsWith(".xlsx") ? "Excel XLSX" : "CSV"}</div><div className="status-tile-note">Analyse côté navigateur</div></div></div>
        <div className="section-block"><div className="section-head"><div><h3 className="section-title">Associer les colonnes aux variables</h3><p className="card-subtitle">Les noms identiques sont associés automatiquement. Vérifiez les unités attendues dans le protocole avant l’analyse.</p></div></div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(235px,1fr))", gap: 9 }}>{VARS.map((field) => <label key={field.key} style={{ display: "grid", gridTemplateColumns: "minmax(120px,1fr) 1fr", alignItems: "center", gap: 8, padding: "7px 9px", border: "1px solid var(--line)", borderRadius: 8, background: "#fcfdfc", color: "var(--ink-soft)", fontSize: 10 }}><span><strong>{field.label}</strong><small style={{ display: "block", color: "var(--muted)" }}>{field.key} · {field.unit}</small></span><select aria-label={`Colonne pour ${field.key}`} value={mapping[field.key] ?? ""} onChange={(event) => setMapping((current) => ({ ...current, [field.key]: event.target.value }))} style={{ minWidth: 0, width: "100%", padding: "7px 6px", border: "1px solid var(--line)", borderRadius: 6, background: "white", fontSize: 10 }}><option value="">— non associée —</option>{headers.map((header, index) => <option key={`${header}-${index}`} value={header}>{header || `(colonne ${index + 1})`}</option>)}</select></label>)}</div>
        </div>
        <div className="section-block"><div className="section-head"><h3 className="section-title">Prévisualisation des premières lignes</h3><span className="filter-count">{previewRows.length} / {Math.max(grid.length - 1, 0)} affichées</span></div><div className="data-table-wrap"><table className="data-table"><thead><tr>{headers.map((header, i) => <th key={`${header}-${i}`}>{header || `Colonne ${i + 1}`}</th>)}</tr></thead><tbody>{previewRows.map((row, ri) => <tr key={ri}>{headers.map((_, ci) => <td key={ci}>{row[ci] instanceof Date ? row[ci]?.toISOString().slice(0, 10) : String(row[ci] ?? "")}</td>)}</tr>)}</tbody></table></div></div>
        {currentQuality && <div className="preview-banner blue" role="status" style={{ marginTop: 14 }}><CheckCircle2 size={16} /><div><strong>Rapport préalable de contrôle</strong><p>Colonnes non associées : {currentQuality.missingHeaders.length} · valeurs numériques mal formées : {currentQuality.invalidNumericCells} · dates incohérentes : {currentQuality.invalidDates + currentQuality.datesBeforeSowing} · doublons de ligne : {currentQuality.duplicateObservationIds.length + currentQuality.duplicatePlotDates.length}. Aucune ligne n’est corrigée ou supprimée.</p></div></div>}
        <button type="button" className="button primary" disabled={working || !grid.length} onClick={() => void runImport()} style={{ marginTop: 14 }}><Upload size={14} /> Lire, contrôler et calculer</button>
      </>}
    </section>

    {imported && analysis && indicators && <>
      <section className="section-block" aria-labelledby="quality-heading"><div className="section-head"><div><p className="eyebrow" style={{ marginBottom: 4 }}>Résultat calculé sur le fichier importé</p><h2 id="quality-heading" className="section-title">État de l’import et qualité</h2></div><StatusPill tone={imported.quality.certainErrors.length ? "red" : "amber"}>{imported.quality.status}</StatusPill></div>
        <div className="metric-grid">{[["Lignes lues", imported.rows.length, imported.sheet], ["Unités expérimentales", imported.quality.uniquePlots, "plot_id distincts"], ["Variables requises associées", REQUIRED_FIELDS.length - imported.quality.missingHeaders.length, `sur ${REQUIRED_FIELDS.length}`]].map(([label, value, sub]) => <div className="card metric-card" key={String(label)}><div className="metric-head">{label}<span className="metric-icon"><BarChart3 size={15} /></span></div><div className="metric-value" style={{ color: "var(--ink)" }}>{value}</div><div className="metric-foot">{sub}</div></div>)}</div>
        <div className="grid-two section-block"><SectionCard title="Contrôles exécutés" subtitle="Règles visibles; les données sources ne sont pas altérées."><dl className="kv-list"><div className="kv-row"><dt className="kv-key">Couverture des cellules attendues</dt><dd className="kv-value">{pct.format(imported.quality.completenessPercent)} %</dd></div><div className="kv-row"><dt className="kv-key">Cellules applicables manquantes</dt><dd className="kv-value">{imported.quality.missingCells}</dd></div><div className="kv-row"><dt className="kv-key">Identifiants dupliqués</dt><dd className="kv-value">{imported.quality.duplicateObservationIds.length}</dd></div><div className="kv-row"><dt className="kv-key">Couples parcelle-date dupliqués</dt><dd className="kv-value">{imported.quality.duplicatePlotDates.length}</dd></div><div className="kv-row"><dt className="kv-key">Dates invalides / avant semis</dt><dd className="kv-value">{imported.quality.invalidDates} / {imported.quality.datesBeforeSowing}</dd></div><div className="kv-row"><dt className="kv-key">Cellules numériques mal formées</dt><dd className="kv-value">{imported.quality.invalidNumericCells}</dd></div></dl><p className="section-note">Les cellules de panicule et de rendement avant récolte sont non applicables selon le protocole. Une valeur hors plage est signalée, jamais corrigée automatiquement.</p></SectionCard>
          <SectionCard title="Erreurs certaines et anomalies potentielles" subtitle="Les catégories restent distinctes.">{imported.quality.certainErrors.length === 0 ? <p className="section-note">Aucune erreur certaine détectée par les règles activées.</p> : <ul style={{ paddingLeft: 18, color: "var(--red)", fontSize: 10 }}>{imported.quality.certainErrors.map((item, i) => <li key={i}>{item}</li>)}</ul>}{imported.quality.potentialAnomalies.length === 0 ? <p className="section-note">Aucune anomalie potentielle détectée.</p> : <ul style={{ paddingLeft: 18, color: "var(--amber)", fontSize: 10 }}>{imported.quality.potentialAnomalies.map((item, i) => <li key={i}>{item}</li>)}</ul>}</SectionCard></div>
      </section>

      <section className="card card-pad section-block" aria-labelledby="analysis-heading"><div className="section-head"><div><p className="eyebrow" style={{ marginBottom: 4 }}>Analyse à partir des lignes importées</p><h2 id="analysis-heading" className="section-title">Comparaison des traitements</h2></div><StatusPill tone="blue">Exécution {imported.runId}</StatusPill></div>
        {!canAnalyze ? <div className="preview-banner" role="status"><AlertTriangle size={16} /><div><strong>Comparaison indisponible</strong><p>Aucune récolte finale n’a été associée à grain_yield_kg_ha. Les indicateurs de rendement ne sont pas générés.</p></div></div> : <>
          <div className="grid-two"><SectionCard title="Rendement moyen et intervalle de confiance" subtitle="Une unité statistique par parcelle; les lignes de croissance répétées ne sont pas comptées comme récoltes supplémentaires."><YieldChart summaries={analysis.summaries} source={`${imported.fileName} · ${imported.sheet}`} /></SectionCard><SectionCard title="Évolution de la hauteur" subtitle="Moyenne observée par date et traitement."><GrowthChart series={analysis.heightSeries} source={imported.fileName} /></SectionCard></div>
          <div className="section-block"><h3 className="section-title">Statistiques descriptives du rendement final</h3><div className="data-table-wrap" style={{ marginTop: 10 }}><table className="data-table" style={{ minWidth: 890 }}><thead><tr><th>Traitement</th><th>n parcelles</th><th>Moyenne</th><th>Médiane</th><th>Écart-type</th><th>Variance</th><th>Min.</th><th>Max.</th><th>CV (%)</th><th>IC 95 % moyenne</th></tr></thead><tbody>{analysis.summaries.map((item) => <tr key={item.treatment}><td><strong style={{ color: COLORS[item.treatment] }}>{TREATMENT_LABELS[item.treatment] ?? item.treatment}</strong></td><td>{item.n}</td><td>{nf.format(item.mean)} kg/ha</td><td>{nf.format(item.median)}</td><td>{nf.format(item.sd)}</td><td>{nf.format(item.variance)}</td><td>{nf.format(item.min)}</td><td>{nf.format(item.max)}</td><td>{nf.format(item.cvPercent)} %</td><td>[{nf.format(item.ci95Low)} ; {nf.format(item.ci95High)}]</td></tr>)}</tbody></table></div><p className="section-note">Le gain relatif est calculé par (moyenne traitement − moyenne T0) / moyenne T0 × 100. L’IC est un intervalle t séparé pour chaque moyenne; il ne remplace pas un intervalle de contraste.</p></div>
          <div className="grid-two section-block"><SectionCard title="ANOVA avec effet de bloc" subtitle="Modèle additif : rendement = traitement + bloc + résidu.">{analysis.anova.available ? <><dl className="kv-list"><div className="kv-row"><dt className="kv-key">F traitement ({analysis.anova.dfTreatment}, {analysis.anova.dfResidual} ddl)</dt><dd className="kv-value">{nf.format(analysis.anova.fTreatment ?? 0)}</dd></div><div className="kv-row"><dt className="kv-key">p-valeur globale</dt><dd className="kv-value">{nf.format(analysis.anova.pTreatment ?? 0)}</dd></div><div className="kv-row"><dt className="kv-key">Eta carré descriptif · SS traitement / SS totale</dt><dd className="kv-value">{pct.format((analysis.anova.etaSquared ?? 0) * 100)} %</dd></div><div className="kv-row"><dt className="kv-key">Diagnostic normalité JB · p</dt><dd className="kv-value">{nf.format(analysis.anova.residualNormalityP ?? 0)}</dd></div><div className="kv-row"><dt className="kv-key">Diagnostic dispersion Levene · p</dt><dd className="kv-value">{nf.format(analysis.anova.homogeneityP ?? 0)}</dd></div></dl><p className="section-note">{analysis.anova.reason}</p><p className="section-note">{analysis.anova.assumptionsAcceptable && (analysis.anova.pTreatment ?? 1) < 0.05 ? "Le test global franchit le seuil descriptif de 5 % pour ce jeu synthétique; une comparaison post-hoc et une revue statistique indépendante restent à effectuer." : "Aucune conclusion d'effet n'est formulée ici. Les diagnostics exploratoires et le faible nombre de blocs limitent l'interprétation; aucun test post-hoc n'est lancé."}</p></> : <p className="section-note">{analysis.anova.reason}</p>}</SectionCard>
            <SectionCard title="Indicateurs de rendement calculés" subtitle="Résultats descriptifs issus des récoltes finales du fichier."><dl className="kv-list"><div className="kv-row"><dt className="kv-key">Rendement moyen</dt><dd className="kv-value">{indicators.yieldMean === null ? "—" : `${nf.format(indicators.yieldMean)} kg/ha`}</dd></div><div className="kv-row"><dt className="kv-key">Étendue observée</dt><dd className="kv-value">{indicators.yieldMin === null || indicators.yieldMax === null ? "—" : `${nf.format(indicators.yieldMin)} – ${nf.format(indicators.yieldMax)} kg/ha`}</dd></div>{indicators.treatmentResults.map((item) => <div className="kv-row" key={item.treatment}><dt className="kv-key">{TREATMENT_LABELS[item.treatment] ?? item.treatment} · relatif / gain</dt><dd className="kv-value">{item.relativeYieldPercent === null || item.relativeGainPercent === null ? "Non applicable" : `${nf.format(item.relativeYieldPercent)} % / ${nf.format(item.relativeGainPercent)} %`}</dd></div>)}</dl><p className="section-note">Si la moyenne T0 est nulle ou absente, rendement relatif et gain relatif sont déclarés non applicables.</p></SectionCard></div>
        </>}
      </section>

      <div className="grid-two section-block"><SectionCard title="Matrice de suivi-évaluation" subtitle="Cibles fictives du projet pédagogique; activité et résultat scientifique sont distincts."><div className="data-table-wrap"><table className="data-table" style={{ minWidth: 680 }}><thead><tr><th>Niveau</th><th>Indicateur</th><th>Cible fictive</th><th>Réalisation calculée</th><th>Statut</th></tr></thead><tbody><tr><td>Objectif</td><td>Rendement moyen par traitement</td><td>4 traitements documentés</td><td>{analysis?.summaries.length ?? 0} traitements comparables</td><td>{analysis?.summaries.length === 4 ? "Information calculée; objectif scientifique non validé" : "Informations insuffisantes"}</td></tr><tr><td>Résultat</td><td>Hauteur par date</td><td>4 dates fictives</td><td>{analysis?.heightSeries.length ? `${new Set(analysis.heightSeries.map((item) => item.date)).size} dates · ${analysis.heightSeries.length} séries` : "—"}</td><td>{analysis?.heightSeries.length ? "Activité de mesure documentée" : "Informations insuffisantes"}</td></tr><tr><td>Activité</td><td>Collecte des observations</td><td>80 lignes attendues dans l’exemple</td><td>{imported.rows.length} lignes importées</td><td>Import exécuté localement</td></tr><tr><td>Activité</td><td>Analyse reproductible</td><td>1 exécution documentée</td><td>{analysis ? "1" : "0"}</td><td>Rapport local à télécharger</td></tr></tbody></table></div></SectionCard>
        <SectionCard title="Rapport et preuve de traçabilité" subtitle="Empreinte, identifiants, paramètres et résultats de cette session."><dl className="kv-list"><div className="kv-row"><dt className="kv-key">Fichier / format</dt><dd className="kv-value">{imported?.fileName} · {imported?.format} · {fileSizeLabel(imported?.fileSize ?? 0)}</dd></div><div className="kv-row"><dt className="kv-key">Feuille</dt><dd className="kv-value">{imported?.sheet}</dd></div><div className="kv-row"><dt className="kv-key">Import / analyse</dt><dd className="kv-value mono">{imported?.importId}<br />{imported?.runId}</dd></div><div className="kv-row"><dt className="kv-key">SHA-256 source</dt><dd className="kv-value mono" style={{ fontSize: 9 }}>{imported?.fileSha256}</dd></div><div className="kv-row"><dt className="kv-key">Date import</dt><dd className="kv-value">{imported ? new Date(imported.importedAt).toLocaleString("fr-FR") : "—"}</dd></div><div className="kv-row"><dt className="kv-key">Historique</dt><dd className="kv-value">Session locale uniquement; non conservé au backend</dd></div></dl>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 12 }}><button className="button primary" type="button" disabled={!imported} onClick={() => window.print()}><Printer size={14} /> Imprimer / enregistrer en PDF</button><button className="button" type="button" disabled={!imported} onClick={downloadReceipt}><Download size={14} /> Télécharger le reçu JSON</button></div><p className="section-note">Le rapport imprimable reflète les résultats calculés. Le reçu permet de retrouver l’empreinte et la méthode, mais il ne constitue pas un journal serveur scellé.</p>
        </SectionCard></div>
      <section className="card card-pad section-block"><div className="section-head"><div><h2 className="section-title">Aperçu des lignes effectivement importées</h2><p className="card-subtitle">Les enregistrements affichés proviennent du fichier chargé, pas de valeurs codées en dur.</p></div><StatusPill tone={imported?.quality.certainErrors.length ? "red" : "green"}>{imported ? `${imported.rows.length} lignes` : "En attente d’import"}</StatusPill></div>
        {imported ? <div className="data-table-wrap"><table className="data-table"><thead><tr>{["observation_id", "plot_id", "block_id", "treatment", "observation_date", "plant_height_cm", "grain_yield_kg_ha"].map((key) => <th key={key}>{key}</th>)}</tr></thead><tbody>{imported.rows.slice(0, 14).map((row, i) => <tr key={`${row.observation_id}-${i}`}>{["observation_id", "plot_id", "block_id", "treatment", "observation_date", "plant_height_cm", "grain_yield_kg_ha"].map((key) => <td key={key}>{row[key] === null ? "—" : String(row[key] ?? "")}</td>)}</tr>)}</tbody></table></div> : <div className="state-card"><FileSpreadsheet size={16} /><div><strong>Aucune donnée chargée</strong><p>Téléchargez le classeur synthétique ci-dessus ou choisissez un fichier pour démarrer.</p></div></div>}
      </section>
      </>}
      <footer className="footer-note"><span>IMT · démonstration indépendante · projet ISRA-DEMO-MIL-001</span><span>Statut maximal affiché : validation technique locale; aucune validation scientifique institutionnelle.</span></footer>
      <style jsx global>{`@media print { body { background:#fff !important; } .sidebar, .topbar, .page-heading .heading-actions, input[type=file], button, .preview-banner.blue:first-of-type { display:none !important; } .app-shell { display:block !important; } .content { width:100% !important; padding:8mm !important; } .card { box-shadow:none !important; break-inside:avoid; } .section-block { break-inside:avoid; } .data-table-wrap { overflow:visible !important; } .data-table { min-width:0 !important; font-size:8pt !important; } .footer-note { display:flex !important; } a { color:#111 !important; } }`}</style>
    </>;
}
