import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import ExcelJS from "exceljs";
import { describe, expect, it } from "vitest";
import {
  analyzeDataset, autoMapHeaders, mapGrid, parseCsvText, validateDataset,
  type Cell, type Grid,
} from "@/lib/agriculture-demo";

const workbookUrl = new URL("../../../artifacts/agriculture-demo/ISRA-DEMO-MIL-001_donnees.xlsx", import.meta.url);
const csvUrl = new URL("../../../artifacts/agriculture-demo/ISRA-DEMO-MIL-001_donnees.csv", import.meta.url);
const provenanceUrl = new URL("../../../artifacts/agriculture-demo/provenance.json", import.meta.url);

async function workbookGrid(bytes: Buffer): Promise<{ names: string[]; grid: Grid }> {
  const workbook = new ExcelJS.Workbook();
  const data = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  await workbook.xlsx.load(data as unknown as Parameters<typeof workbook.xlsx.load>[0]);
  const sheet = workbook.getWorksheet("Données expérimentales");
  if (!sheet) throw new Error("Feuille expérimentale absente du classeur de test.");
  const grid: Grid = [];
  sheet.eachRow({ includeEmpty: false }, (row) => {
    const cells: Cell[] = [];
    for (let column = 1; column <= sheet.columnCount; column += 1) {
      cells.push(row.getCell(column).value as Cell);
    }
    grid.push(cells);
  });
  return { names: workbook.worksheets.map((worksheet) => worksheet.name), grid };
}

describe("import réel du classeur agricole synthétique", () => {
  it("lit le XLSX multi-feuilles et produit des contrôles et des statistiques à partir de ses cellules", async () => {
    const bytes = await readFile(workbookUrl);
    const provenance = JSON.parse(await readFile(provenanceUrl, "utf8")) as { xlsx_sha256: string };
    expect(createHash("sha256").update(bytes).digest("hex")).toBe(provenance.xlsx_sha256);

    const { names, grid } = await workbookGrid(bytes);
    expect(names).toEqual([
      "Métadonnées", "Données expérimentales", "Dictionnaire des variables",
      "Journal des observations", "Protocole",
    ]);
    expect(grid).toHaveLength(81);
    expect(grid[0]).toHaveLength(19);

    const mapping = autoMapHeaders(grid[0]);
    const rows = mapGrid(grid, mapping);
    const quality = validateDataset(rows, grid[0].length, mapping);
    const analysis = analyzeDataset(rows);
    expect(rows).toHaveLength(80);
    expect(quality.missingHeaders).toHaveLength(0);
    expect(quality.missingCells).toBe(0);
    expect(quality.completenessPercent).toBe(100);
    expect(quality.compliantRows).toBe(80);
    expect(quality.duplicateObservationIds).toHaveLength(0);
    expect(quality.duplicatePlotDates).toHaveLength(0);
    expect(analysis.finalRows).toHaveLength(20);
    expect(analysis.summaries.map(({ treatment, n }) => [treatment, n])).toEqual([
      ["T0", 5], ["T1", 5], ["T2", 5], ["T3", 5],
    ]);
    expect(analysis.summaries.find((item) => item.treatment === "T0")?.mean).toBeCloseTo(1341, 1);
    expect(analysis.summaries.find((item) => item.treatment === "T1")?.mean).toBeCloseTo(1421.4, 1);
    expect(analysis.summaries.find((item) => item.treatment === "T2")?.mean).toBeCloseTo(1471, 1);
    expect(analysis.summaries.find((item) => item.treatment === "T3")?.mean).toBeCloseTo(1408.7, 1);
    expect(analysis.anova.available).toBe(true);
    expect(analysis.anova.dfTreatment).toBe(3);
    expect(analysis.anova.dfBlock).toBe(4);
    expect(analysis.anova.dfResidual).toBe(12);
    expect(analysis.anova.pTreatment).toBeCloseTo(0.7006, 3);
  });

  it("obtient les mêmes nombres de lignes et moyennes depuis le CSV équivalent", async () => {
    const text = await readFile(csvUrl, "utf8");
    const grid = parseCsvText(text);
    const mapping = autoMapHeaders(grid[0]);
    const rows = mapGrid(grid, mapping);
    const analysis = analyzeDataset(rows);
    expect(rows).toHaveLength(80);
    const expectedMeans = [1341, 1421.4, 1471, 1408.7];
    analysis.summaries.forEach((item, index) => expect(item.mean).toBeCloseTo(expectedMeans[index], 1));
  });
});
