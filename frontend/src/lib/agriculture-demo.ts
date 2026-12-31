export type Cell = string | number | Date | null | undefined;
export type Grid = Cell[][];
export type DemoRow = Record<string, string | number | null>;

export const FIELD_DEFINITIONS = [
  { key: "observation_id", label: "Identifiant observation", unit: "—", type: "text" },
  { key: "project_id", label: "Projet", unit: "—", type: "text" },
  { key: "plot_id", label: "Unité expérimentale", unit: "—", type: "text" },
  { key: "block_id", label: "Bloc", unit: "—", type: "text" },
  { key: "treatment", label: "Traitement", unit: "—", type: "text" },
  { key: "replication", label: "Répétition", unit: "—", type: "number" },
  { key: "sowing_date", label: "Date de semis", unit: "date", type: "date" },
  { key: "observation_date", label: "Date d’observation", unit: "date", type: "date" },
  { key: "plant_height_cm", label: "Hauteur", unit: "cm", type: "number" },
  { key: "leaf_count", label: "Nombre de feuilles", unit: "feuilles", type: "number" },
  { key: "stem_diameter_mm", label: "Diamètre de tige", unit: "mm", type: "number" },
  { key: "panicle_length_cm", label: "Longueur de panicule", unit: "cm", type: "number" },
  { key: "panicle_weight_g", label: "Poids de panicule", unit: "g", type: "number" },
  { key: "grain_yield_kg_ha", label: "Rendement grain", unit: "kg/ha", type: "number" },
  { key: "soil_ph", label: "pH du sol", unit: "pH", type: "number" },
  { key: "soil_moisture_percent", label: "Humidité du sol", unit: "% v/v", type: "number" },
  { key: "rainfall_mm", label: "Pluie cumulée", unit: "mm", type: "number" },
  { key: "operator_id", label: "Opérateur fictif", unit: "—", type: "text" },
  { key: "measurement_method", label: "Méthode", unit: "—", type: "text" },
] as const;

export const REQUIRED_FIELDS = FIELD_DEFINITIONS.map((field) => field.key);
export const TREATMENT_LABELS: Record<string, string> = {
  T0: "T0 · témoin", T1: "T1 · organique", T2: "T2 · minéral", T3: "T3 · combiné",
};
const NUMERIC_FIELDS = FIELD_DEFINITIONS.filter((field) => field.type === "number").map((field) => field.key);
const QUALITY_RANGES: Record<string, [number, number]> = {
  plant_height_cm: [0, 350], leaf_count: [0, 40], stem_diameter_mm: [0, 50],
  panicle_length_cm: [0, 100], panicle_weight_g: [0, 500], grain_yield_kg_ha: [0, 10000],
  soil_ph: [3.5, 9.5], soil_moisture_percent: [0, 100], rainfall_mm: [0, 2000],
};

export function parseCsvText(text: string, delimiter = ","): Grid {
  const source = text.replace(/^\uFEFF/, "");
  const grid: Grid = [];
  let row: Cell[] = [];
  let value = "";
  let quoted = false;
  for (let i = 0; i < source.length; i += 1) {
    const char = source[i];
    if (quoted) {
      if (char === '"' && source[i + 1] === '"') { value += '"'; i += 1; }
      else if (char === '"') quoted = false;
      else value += char;
    } else if (char === '"' && value.length === 0) quoted = true;
    else if (char === delimiter) { row.push(value); value = ""; }
    else if (char === "\n" || char === "\r") {
      if (char === "\r" && source[i + 1] === "\n") i += 1;
      row.push(value); value = "";
      if (row.some((cell) => String(cell ?? "").trim() !== "")) grid.push(row);
      row = [];
    } else value += char;
  }
  if (quoted) throw new Error("CSV mal formé : guillemet non refermé.");
  if (value.length || row.length) { row.push(value); if (row.some((cell) => String(cell ?? "").trim() !== "")) grid.push(row); }
  if (!grid.length) throw new Error("Le fichier ne contient aucune ligne exploitable.");
  return grid;
}

function normalizedHeader(value: Cell): string {
  return String(value ?? "").trim().replace(/^\uFEFF/, "").toLowerCase().replace(/[\s.-]+/g, "_");
}

export function autoMapHeaders(headers: Cell[]): Record<string, string> {
  const sources = new Map(headers.map((header) => [normalizedHeader(header), String(header ?? "").trim()]));
  return Object.fromEntries(REQUIRED_FIELDS.map((field) => [field, sources.get(field) ?? ""]));
}

function cellText(value: Cell): string {
  if (value instanceof Date) return value.toISOString().slice(0, 10);
  return String(value ?? "").trim();
}

function dateText(value: Cell): string {
  if (value instanceof Date) return value.toISOString().slice(0, 10);
  const text = String(value ?? "").trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(text)) return text;
  const parsed = new Date(text);
  return Number.isNaN(parsed.valueOf()) ? text : parsed.toISOString().slice(0, 10);
}

export interface QualityReport {
  inputRows: number;
  inputColumns: number;
  missingHeaders: string[];
  missingCells: number;
  duplicateObservationIds: string[];
  duplicatePlotDates: string[];
  invalidDates: number;
  datesBeforeSowing: number;
  invalidNumericCells: number;
  certainErrors: string[];
  potentialAnomalies: string[];
  outOfRange: Array<{ field: string; count: number }>;
  unknownTreatments: string[];
  unknownPlotTreatments: string[];
  uniquePlots: number;
  uniqueTreatments: number;
  uniqueBlocks: number;
  compliantRows: number;
  completenessPercent: number;
  status: "TECHNICAL_VALIDATION" | "INCONCLUSIVE" | "REJECTED";
}

export function mapGrid(grid: Grid, mapping: Record<string, string>): DemoRow[] {
  if (grid.length < 2) return [];
  const headers = grid[0].map((cell) => String(cell ?? "").trim());
  const indexFor = new Map(headers.map((header, index) => [header, index]));
  return grid.slice(1).map((cells) => {
    const result: DemoRow = {};
    for (const field of FIELD_DEFINITIONS) {
      const source = mapping[field.key];
      const index = source ? indexFor.get(source) : undefined;
      const raw = index === undefined ? null : cells[index];
      const text = raw === null || raw === undefined ? "" : String(raw).trim();
      if (!text) { result[field.key] = null; continue; }
      if (field.type === "number") {
        const number = typeof raw === "number" ? raw : Number(text.replace(",", "."));
        result[field.key] = Number.isFinite(number) ? number : text;
      } else if (field.type === "date") result[field.key] = dateText(raw ?? "");
      else result[field.key] = cellText(raw ?? "");
    }
    return result;
  });
}

const HARVEST_ONLY_FIELDS = new Set(["panicle_length_cm", "panicle_weight_g", "grain_yield_kg_ha"]);

export function validateDataset(rows: DemoRow[], inputColumns: number, mapping: Record<string, string>): QualityReport {
  const missingHeaders = REQUIRED_FIELDS.filter((field) => !mapping[field]);
  const idCounts = new Map<string, number>();
  const plotDateCounts = new Map<string, number>();
  const plotAssignments = new Map<string, string>();
  const rangeCounts = new Map<string, number>();
  const treatmentSet = new Set<string>();
  const blockSet = new Set<string>();
  const plotSet = new Set<string>();
  const errors: string[] = [];
  const anomalies: string[] = [];
  let missingCells = 0, invalidDates = 0, datesBeforeSowing = 0, invalidNumericCells = 0;
  let expectedCells = 0, unmappedExpectedCells = 0;
  const rowConformity: boolean[] = [];
  const expectedNumeric = new Set(NUMERIC_FIELDS);
  const latestObservationDate = rows
    .map((row) => String(row.observation_date ?? ""))
    .filter((value) => value && !Number.isNaN(Date.parse(value)))
    .sort()
    .at(-1);
  for (const row of rows) {
    const isHarvestObservation = Boolean(latestObservationDate && row.observation_date === latestObservationDate);
    for (const field of FIELD_DEFINITIONS) {
      if (HARVEST_ONLY_FIELDS.has(field.key) && !isHarvestObservation) continue;
      expectedCells += 1;
      if (!mapping[field.key]) { unmappedExpectedCells += 1; continue; }
      const value = row[field.key];
      if (value === null || value === undefined || value === "") missingCells += 1;
    }
  }
  for (const row of rows) {
    let rowConforms = true;
    const id = String(row.observation_id ?? "");
    const plot = String(row.plot_id ?? "");
    const date = String(row.observation_date ?? "");
    const treatment = String(row.treatment ?? "");
    if (id) idCounts.set(id, (idCounts.get(id) ?? 0) + 1);
    if (plot && date) plotDateCounts.set(`${plot}|${date}`, (plotDateCounts.get(`${plot}|${date}`) ?? 0) + 1);
    if (plot) plotSet.add(plot);
    if (treatment) treatmentSet.add(treatment);
    if (row.block_id) blockSet.add(String(row.block_id));
    if (plot && treatment) {
      const previous = plotAssignments.get(plot);
      if (previous && previous !== treatment) { anomalies.push(`Unité ${plot}: traitement variable (${previous}/${treatment}).`); rowConforms = false; }
      plotAssignments.set(plot, treatment);
    }
    const isHarvestObservation = Boolean(latestObservationDate && date === latestObservationDate);
    for (const field of REQUIRED_FIELDS) {
      if (HARVEST_ONLY_FIELDS.has(field) && !isHarvestObservation) continue;
      const value = row[field];
      if (!mapping[field] || value === null || value === undefined || value === "") rowConforms = false;
    }
    if (date && Number.isNaN(Date.parse(date))) { invalidDates += 1; rowConforms = false; }
    if (String(row.sowing_date ?? "") && Number.isNaN(Date.parse(String(row.sowing_date)))) { invalidDates += 1; rowConforms = false; }
    if (date && row.sowing_date && Date.parse(date) < Date.parse(String(row.sowing_date))) { datesBeforeSowing += 1; rowConforms = false; }
    for (const field of expectedNumeric) {
      const value = row[field];
      if (value !== null && value !== undefined && value !== "" && (typeof value !== "number" || !Number.isFinite(value))) { invalidNumericCells += 1; rowConforms = false; }
      if (typeof value === "number") {
        if ((field === "grain_yield_kg_ha" || field === "plant_height_cm" || field === "leaf_count" || field === "stem_diameter_mm") && value < 0) {
          errors.push(`${field}: valeur négative (${value}).`); rowConforms = false;
        }
        const range = QUALITY_RANGES[field];
        if (range && (value < range[0] || value > range[1])) { rangeCounts.set(field, (rangeCounts.get(field) ?? 0) + 1); rowConforms = false; }
      }
    }
    if (row.project_id && row.project_id !== "ISRA-DEMO-MIL-001") { anomalies.push(`Identifiant de projet inattendu: ${row.project_id}.`); rowConforms = false; }
    if (treatment && !Object.hasOwn(TREATMENT_LABELS, treatment)) { anomalies.push(`Traitement inconnu: ${treatment}.`); rowConforms = false; }
    rowConformity.push(rowConforms);
  }
  const duplicateObservationIds = [...idCounts.entries()].filter(([, count]) => count > 1).map(([id]) => id);
  const duplicatePlotDates = [...plotDateCounts.entries()].filter(([, count]) => count > 1).map(([key]) => key);
  const duplicateIds = new Set(duplicateObservationIds);
  const duplicatePlotDateKeys = new Set(duplicatePlotDates);
  const compliantRows = rows.reduce((count, row, index) => {
    const plotDateKey = `${row.plot_id ?? ""}|${row.observation_date ?? ""}`;
    return count + Number(rowConformity[index] && !duplicateIds.has(String(row.observation_id ?? "")) && !duplicatePlotDateKeys.has(plotDateKey));
  }, 0);
  if (duplicateObservationIds.length) errors.push(`${duplicateObservationIds.length} identifiant(s) d'observation dupliqué(s).`);
  if (duplicatePlotDates.length) errors.push(`${duplicatePlotDates.length} couple(s) unité-date dupliqué(s).`);
  if (invalidDates) errors.push(`${invalidDates} valeur(s) de date invalide(s).`);
  if (datesBeforeSowing) errors.push(`${datesBeforeSowing} observation(s) antérieure(s) au semis.`);
  if (invalidNumericCells) errors.push(`${invalidNumericCells} valeur(s) numérique(s) mal formée(s).`);
  if (missingHeaders.length) errors.push(`Colonnes non associées: ${missingHeaders.join(", ")}.`);
  if (missingCells) anomalies.push(`${missingCells} cellule(s) applicable(s) manquante(s); aucune valeur n'est imputée.`);
  for (const [field, count] of rangeCounts) anomalies.push(`${count} valeur(s) hors de la plage indicative pour ${field}; non supprimées.`);
  if (treatmentSet.size !== 4) anomalies.push(`Nombre de traitements observés: ${treatmentSet.size} (4 attendus dans ce protocole pédagogique).`);
  const missingExpectedCells = missingCells + unmappedExpectedCells;
  const completenessPercent = expectedCells ? Math.max(0, (1 - missingExpectedCells / expectedCells) * 100) : 0;
  const status = errors.length ? "REJECTED" : rows.length ? "TECHNICAL_VALIDATION" : "INCONCLUSIVE";
  return {
    inputRows: rows.length, inputColumns, missingHeaders, missingCells,
    duplicateObservationIds, duplicatePlotDates, invalidDates, datesBeforeSowing, invalidNumericCells,
    certainErrors: errors, potentialAnomalies: anomalies, outOfRange: [...rangeCounts].map(([field, count]) => ({ field, count })),
    unknownTreatments: [...treatmentSet].filter((item) => !Object.hasOwn(TREATMENT_LABELS, item)),
    unknownPlotTreatments: [...plotAssignments].filter(([plot, treatment]) => !plot.startsWith(`${treatment}-`)).map(([plot]) => plot),
    uniquePlots: plotSet.size, uniqueTreatments: treatmentSet.size, uniqueBlocks: blockSet.size,
    compliantRows, completenessPercent: Math.round(completenessPercent * 10) / 10, status,
  };
}

function mean(values: number[]): number { return values.reduce((sum, x) => sum + x, 0) / values.length; }
function variance(values: number[]): number { const m = mean(values); return values.reduce((sum, x) => sum + (x - m) ** 2, 0) / Math.max(values.length - 1, 1); }
function median(values: number[]): number { const sorted = [...values].sort((a, b) => a - b); const m = Math.floor(sorted.length / 2); return sorted.length % 2 ? sorted[m] : (sorted[m - 1] + sorted[m]) / 2; }

const LANCZOS = [676.5203681218851, -1259.1392167224028, 771.3234287776531, -176.6150291621406, 12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
function logGamma(z: number): number {
  if (z < 0.5) return Math.log(Math.PI) - Math.log(Math.sin(Math.PI * z)) - logGamma(1 - z);
  z -= 1; let x = 0.99999999999980993;
  for (let i = 0; i < LANCZOS.length; i += 1) x += LANCZOS[i] / (z + i + 1);
  const t = z + LANCZOS.length - 0.5;
  return 0.5 * Math.log(2 * Math.PI) + (z + 0.5) * Math.log(t) - t + Math.log(x);
}
function betaFraction(a: number, b: number, x: number): number {
  const maxIterations = 180, eps = 3e-14, tiny = 1e-300;
  const qab = a + b, qap = a + 1, qam = a - 1;
  let c = 1, d = 1 - qab * x / qap;
  if (Math.abs(d) < tiny) d = tiny;
  d = 1 / d; let h = d;
  for (let m = 1; m <= maxIterations; m += 1) {
    const m2 = 2 * m;
    let aa = m * (b - m) * x / ((qam + m2) * (a + m2));
    d = 1 + aa * d; if (Math.abs(d) < tiny) d = tiny;
    c = 1 + aa / c; if (Math.abs(c) < tiny) c = tiny;
    d = 1 / d; h *= d * c;
    aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
    d = 1 + aa * d; if (Math.abs(d) < tiny) d = tiny;
    c = 1 + aa / c; if (Math.abs(c) < tiny) c = tiny;
    d = 1 / d; const delta = d * c; h *= delta;
    if (Math.abs(delta - 1) < eps) break;
  }
  return h;
}
function regularizedBeta(x: number, a: number, b: number): number {
  if (x <= 0) return 0; if (x >= 1) return 1;
  const bt = Math.exp(logGamma(a + b) - logGamma(a) - logGamma(b) + a * Math.log(x) + b * Math.log1p(-x));
  if (x < (a + 1) / (a + b + 2)) return bt * betaFraction(a, b, x) / a;
  return 1 - bt * betaFraction(b, a, 1 - x) / b;
}
function fSurvival(f: number, df1: number, df2: number): number {
  if (!(f >= 0) || df1 <= 0 || df2 <= 0) return Number.NaN;
  return regularizedBeta(df2 / (df2 + df1 * f), df2 / 2, df1 / 2);
}
function studentTCdf(t: number, df: number): number {
  const x = df / (df + t * t);
  const tail = 0.5 * regularizedBeta(x, df / 2, 0.5);
  return t >= 0 ? 1 - tail : tail;
}
function tCritical975(df: number): number {
  let low = 0, high = 20;
  for (let i = 0; i < 70; i += 1) { const mid = (low + high) / 2; if (studentTCdf(mid, df) < 0.975) low = mid; else high = mid; }
  return (low + high) / 2;
}

export interface TreatmentSummary {
  treatment: string; n: number; mean: number; median: number; sd: number; variance: number;
  min: number; max: number; cvPercent: number; ci95Low: number; ci95High: number;
}
export interface AnovaResult {
  available: boolean; reason: string; dfTreatment: number; dfBlock: number; dfResidual: number;
  ssTreatment: number; ssBlock: number; ssResidual: number; fTreatment: number | null;
  pTreatment: number | null; etaSquared: number | null; residualNormalityP: number | null;
  homogeneityP: number | null; assumptionsAcceptable: boolean;
}

function jarqueBeraP(values: number[]): number | null {
  if (values.length < 4) return null;
  const m = mean(values), sd = Math.sqrt(variance(values));
  if (!sd) return 1;
  const skew = values.reduce((s, x) => s + ((x - m) / sd) ** 3, 0) / values.length;
  const kurtosis = values.reduce((s, x) => s + ((x - m) / sd) ** 4, 0) / values.length;
  const jb = values.length / 6 * (skew * skew + (kurtosis - 3) ** 2 / 4);
  return Math.exp(-jb / 2); // chi-square(df=2) upper-tail probability
}

function leveneMedianP(groups: number[][]): number | null {
  if (groups.length < 2 || groups.some((group) => group.length < 2)) return null;
  const deviations = groups.map((group) => group.map((x) => Math.abs(x - median(group))));
  const all = deviations.flat(), groupMeans = deviations.map(mean), grand = mean(all);
  const ssBetween = deviations.reduce((s, values, i) => s + values.length * (groupMeans[i] - grand) ** 2, 0);
  const ssWithin = deviations.reduce((s, values, i) => s + values.reduce((x, v) => x + (v - groupMeans[i]) ** 2, 0), 0);
  const df1 = groups.length - 1, df2 = all.length - groups.length;
  if (df2 <= 0 || ssWithin === 0) return ssWithin === 0 ? 1 : null;
  return fSurvival((ssBetween / df1) / (ssWithin / df2), df1, df2);
}

export function analyzeDataset(rows: DemoRow[]): { summaries: TreatmentSummary[]; anova: AnovaResult; finalRows: DemoRow[]; heightSeries: Array<{ date: string; treatment: string; mean: number; n: number }> } {
  const finalRows = rows.filter((row) => typeof row.grain_yield_kg_ha === "number" && row.observation_date);
  const groups = [...new Set(finalRows.map((row) => String(row.treatment)))].sort().map((treatment) => ({
    treatment, values: finalRows.filter((row) => row.treatment === treatment && typeof row.grain_yield_kg_ha === "number").map((row) => row.grain_yield_kg_ha as number),
  })).filter((group) => group.values.length > 0);
  const summaries = groups.map(({ treatment, values }) => {
    const m = mean(values), sd = Math.sqrt(variance(values));
    const half = values.length > 1 ? tCritical975(values.length - 1) * sd / Math.sqrt(values.length) : Number.NaN;
    return { treatment, n: values.length, mean: m, median: median(values), sd, variance: variance(values), min: Math.min(...values), max: Math.max(...values), cvPercent: m ? sd / m * 100 : Number.NaN, ci95Low: m - half, ci95High: m + half };
  });
  const treatments = [...new Set(finalRows.map((row) => String(row.treatment)))];
  const blocks = [...new Set(finalRows.map((row) => String(row.block_id)))];
  const counts = new Map<string, number>();
  finalRows.forEach((row) => { const key = `${row.treatment}|${row.block_id}`; counts.set(key, (counts.get(key) ?? 0) + 1); });
  const balanced = treatments.length >= 2 && blocks.length >= 2 && finalRows.length === treatments.length * blocks.length && treatments.every((t) => blocks.every((b) => counts.get(`${t}|${b}`) === 1));
  const unavailable = (reason: string): AnovaResult => ({ available: false, reason, dfTreatment: 0, dfBlock: 0, dfResidual: 0, ssTreatment: 0, ssBlock: 0, ssResidual: 0, fTreatment: null, pTreatment: null, etaSquared: null, residualNormalityP: null, homogeneityP: null, assumptionsAcceptable: false });
  let anova: AnovaResult;
  if (!balanced) anova = unavailable("ANOVA en blocs non exécutée : les rendements finaux ne forment pas un plan complet équilibré avec une observation par traitement et par bloc.");
  else {
    const grand = mean(finalRows.map((row) => row.grain_yield_kg_ha as number));
    const treatmentMeans = new Map(treatments.map((t) => [t, mean(finalRows.filter((r) => r.treatment === t).map((r) => r.grain_yield_kg_ha as number))]));
    const blockMeans = new Map(blocks.map((b) => [b, mean(finalRows.filter((r) => r.block_id === b).map((r) => r.grain_yield_kg_ha as number))]));
    const ssTreatment = blocks.length * [...treatmentMeans.values()].reduce((s, m) => s + (m - grand) ** 2, 0);
    const ssBlock = treatments.length * [...blockMeans.values()].reduce((s, m) => s + (m - grand) ** 2, 0);
    const residuals = finalRows.map((row) => (row.grain_yield_kg_ha as number) - (treatmentMeans.get(String(row.treatment)) ?? grand) - (blockMeans.get(String(row.block_id)) ?? grand) + grand);
    const ssResidual = residuals.reduce((s, value) => s + value ** 2, 0);
    const dfTreatment = treatments.length - 1, dfBlock = blocks.length - 1;
    const dfResidual = (treatments.length - 1) * (blocks.length - 1);
    const fTreatment = (ssTreatment / dfTreatment) / (ssResidual / dfResidual);
    const pTreatment = fSurvival(fTreatment, dfTreatment, dfResidual);
    const residualNormalityP = jarqueBeraP(residuals);
    const homogeneityP = leveneMedianP(treatments.map((t) => finalRows.filter((r) => r.treatment === t).map((r) => r.grain_yield_kg_ha as number)));
    const assumptionsAcceptable = (residualNormalityP ?? 0) >= 0.05 && (homogeneityP ?? 0) >= 0.05;
    anova = { available: true, reason: assumptionsAcceptable ? "Plan complet équilibré; contrôle exploratoire des résidus et des dispersions sans alerte au seuil de 5 %. Les petits effectifs limitent la puissance des diagnostics." : "Plan complet calculé, mais au moins un diagnostic exploratoire signale une hypothèse à examiner; la p-valeur de l'ANOVA est fournie à titre diagnostique et ne fonde pas une conclusion.", dfTreatment, dfBlock, dfResidual, ssTreatment, ssBlock, ssResidual, fTreatment, pTreatment, etaSquared: ssTreatment / (ssTreatment + ssBlock + ssResidual), residualNormalityP, homogeneityP, assumptionsAcceptable };
  }
  const byDateTreatment = new Map<string, number[]>();
  rows.filter((row) => typeof row.plant_height_cm === "number" && row.observation_date && row.treatment).forEach((row) => {
    const key = `${row.observation_date}|${row.treatment}`;
    byDateTreatment.set(key, [...(byDateTreatment.get(key) ?? []), row.plant_height_cm as number]);
  });
  const heightSeries = [...byDateTreatment.entries()].map(([key, values]) => { const [date, treatment] = key.split("|"); return { date, treatment, mean: mean(values), n: values.length }; }).sort((a, b) => a.date.localeCompare(b.date) || a.treatment.localeCompare(b.treatment));
  return { summaries, anova, finalRows, heightSeries };
}

export function summarizeIndicators(rows: DemoRow[], analysis: ReturnType<typeof analyzeDataset>) {
  const yields = analysis.finalRows.map((row) => row.grain_yield_kg_ha).filter((v): v is number => typeof v === "number");
  const control = analysis.summaries.find((item) => item.treatment === "T0")?.mean;
  const treatmentResults = analysis.summaries.map((item) => ({
    treatment: item.treatment,
    meanYield: item.mean,
    relativeYieldPercent: control && control !== 0 ? item.mean / control * 100 : null,
    relativeGainPercent: control && control !== 0 ? (item.mean - control) / control * 100 : null,
  }));
  return {
    rowCount: rows.length, plots: new Set(rows.map((row) => row.plot_id).filter(Boolean)).size,
    observationCount: rows.length, yieldCount: yields.length,
    yieldMean: yields.length ? mean(yields) : null,
    yieldMin: yields.length ? Math.min(...yields) : null,
    yieldMax: yields.length ? Math.max(...yields) : null,
    treatmentResults,
  };
}
