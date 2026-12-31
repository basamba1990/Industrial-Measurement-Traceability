import { describe, expect, it } from "vitest";
import {
  analyzeDataset, autoMapHeaders, mapGrid, parseCsvText, validateDataset,
  type DemoRow,
} from "@/lib/agriculture-demo";

const headers = [
  "observation_id", "project_id", "plot_id", "block_id", "treatment", "replication",
  "sowing_date", "observation_date", "plant_height_cm", "leaf_count", "stem_diameter_mm",
  "panicle_length_cm", "panicle_weight_g", "grain_yield_kg_ha", "soil_ph",
  "soil_moisture_percent", "rainfall_mm", "operator_id", "measurement_method",
];

function row(block: number, treatment: string, yieldValue: number): DemoRow {
  const rep = block;
  return {
    observation_id: `${treatment}-R${rep}-20261019`, project_id: "ISRA-DEMO-MIL-001",
    plot_id: `${treatment}-R${rep}`, block_id: `B${block}`, treatment, replication: rep,
    sowing_date: "2026-07-01", observation_date: "2026-10-19", plant_height_cm: 145 + block,
    leaf_count: 12, stem_diameter_mm: 11.8, panicle_length_cm: 28, panicle_weight_g: 30,
    grain_yield_kg_ha: yieldValue, soil_ph: 6.1, soil_moisture_percent: 9.4,
    rainfall_mm: 514, operator_id: "OP-DEMO-01", measurement_method: "Méthode fictive",
  };
}

const balancedRows = [
  row(1, "T0", 100), row(2, "T0", 110), row(3, "T0", 90),
  row(1, "T1", 108), row(2, "T1", 117), row(3, "T1", 98),
  row(1, "T2", 95), row(2, "T2", 105), row(3, "T2", 87),
];

describe("parcours de démonstration agricole — parsing", () => {
  it("lit BOM, CRLF et champs CSV cités avec séparateur incorporé", () => {
    expect(parseCsvText('\uFEFFa,b,note\r\n1,2,"mil, synthétique"')).toEqual([
      ["a", "b", "note"], ["1", "2", "mil, synthétique"],
    ]);
  });

  it("rejette un CSV dont les guillemets ne sont pas refermés", () => {
    expect(() => parseCsvText('a,b\n1,"non fermé')).toThrow("non refermé");
  });

  it("associe automatiquement les en-têtes exacts et convertit les types", () => {
    const mapping = autoMapHeaders(headers);
    const grid = [headers, ["obs1", "ISRA-DEMO-MIL-001", "T0-R1", "B1", "T0", "1", "2026-07-01", "2026-10-19", "152.3", "12", "11.2", "29", "30", "1300", "6.2", "9.1", "514", "OP-DEMO-01", "fiche"]];
    const parsed = mapGrid(grid, mapping);
    expect(parsed[0].plant_height_cm).toBe(152.3);
    expect(parsed[0].replication).toBe(1);
    expect(parsed[0].observation_date).toBe("2026-10-19");
  });

  it("signale les répétitions d'identifiant, les dates incohérentes et les valeurs négatives", () => {
    const bad = [row(1, "T0", -2), { ...row(1, "T0", 120), sowing_date: "2026-10-20" }];
    const mapping = autoMapHeaders(headers);
    const quality = validateDataset(bad, headers.length, mapping);
    expect(quality.duplicateObservationIds).toHaveLength(1);
    expect(quality.duplicatePlotDates).toHaveLength(1);
    expect(quality.datesBeforeSowing).toBe(1);
    expect(quality.certainErrors.some((item) => item.includes("négative"))).toBe(true);
    expect(quality.status).toBe("REJECTED");
  });

  it("calcule la complétude en excluant les mesures de récolte non applicables avant la dernière date", () => {
    const mapping = autoMapHeaders(headers);
    const early = {
      ...row(1, "T0", 100), observation_id: "T0-R1-20260801", observation_date: "2026-08-01",
      panicle_length_cm: null, panicle_weight_g: null, grain_yield_kg_ha: null,
    };
    const harvest = row(1, "T0", 100);
    const quality = validateDataset([early, harvest], headers.length, mapping);
    expect(quality.completenessPercent).toBe(100);
    expect(quality.missingCells).toBe(0);
    expect(quality.compliantRows).toBe(2);
  });

  it("compte les lignes techniquement conformes séparément des erreurs d'autres lignes", () => {
    const mapping = autoMapHeaders(headers);
    const bad = { ...row(1, "T0", -2), observation_id: "T0-R1-20261019" };
    const good = { ...row(2, "T1", 120), observation_id: "T1-R2-20261019" };
    const quality = validateDataset([bad, good], headers.length, mapping);
    expect(quality.certainErrors.some((item) => item.includes("négative"))).toBe(true);
    expect(quality.compliantRows).toBe(1);
  });

  it("inclut les champs non associés dans le pourcentage de complétude", () => {
    const mapping = autoMapHeaders(headers);
    delete mapping.leaf_count;
    const quality = validateDataset([row(1, "T0", 100)], headers.length, mapping);
    expect(quality.missingHeaders).toContain("leaf_count");
    expect(quality.completenessPercent).toBe(94.7);
  });

  it("calcule statistiques descriptives et ANOVA additive en blocs uniquement sur plan équilibré", () => {
    const result = analyzeDataset(balancedRows);
    expect(result.summaries).toHaveLength(3);
    expect(result.summaries.find((item) => item.treatment === "T0")?.mean).toBe(100);
    expect(result.summaries.find((item) => item.treatment === "T0")?.sd).toBe(10);
    expect(result.anova.available).toBe(true);
    expect(result.anova.dfTreatment).toBe(2);
    expect(result.anova.dfBlock).toBe(2);
    expect(result.anova.dfResidual).toBe(4);
    expect(result.anova.pTreatment).toBeGreaterThan(0);
    expect(result.anova.pTreatment).toBeLessThan(1);
  });

  it("n'exécute pas l'ANOVA sur un plan déséquilibré", () => {
    const result = analyzeDataset(balancedRows.slice(0, 8));
    expect(result.anova.available).toBe(false);
    expect(result.anova.pTreatment).toBeNull();
  });
});
