import { describe, expect, it } from "vitest";
import { parseCsvPreview, validateImportSpec } from "@/lib/csv-preview";
import { buildImportFormData } from "@/lib/imt-api";

describe("parseCsvPreview", () => {
  it("gère BOM, CRLF, guillemets et séparateurs échappés", () => {
    const result = parseCsvPreview('\uFEFFsensor,reading,note\r\ns-1,2.5,"valeur, contrôlée"\r\ns-2,3,"dit ""OK"""');
    expect(result.headers).toEqual(["sensor", "reading", "note"]);
    expect(result.rows).toEqual([["s-1", "2.5", "valeur, contrôlée"], ["s-2", "3", 'dit "OK"']]);
    expect(result.rowCount).toBe(2);
  });

  it("utilise le séparateur choisi sans découper les champs cités", () => {
    const result = parseCsvPreview('sensor;reading;note\ns-1;2.5;"contrôle; qualité"', 6, ";");
    expect(result.headers).toEqual(["sensor", "reading", "note"]);
    expect(result.rows).toEqual([["s-1", "2.5", "contrôle; qualité"]]);
  });

  it("rejette les guillemets non fermés et les séparateurs invalides", () => {
    expect(() => parseCsvPreview('a,b\n"valeur,1')).toThrow("non fermé");
    expect(() => parseCsvPreview("a;b", 6, "||")).toThrow("caractère unique");
  });

  it("valide les sources, l’horodatage et le séparateur contre les en-têtes et le choix UI", () => {
    const spec = { columns: [{ source: "sensor", target: "source_id" }], timestamp: { column: "observed_at" }, delimiter: ";" };
    expect(validateImportSpec(spec, ["sensor", "observed_at"], ";")).toEqual([]);
    expect(validateImportSpec(spec, ["sensor", "time"], ";")).toContain("La colonne d’horodatage « observed_at » n’existe pas dans le fichier.");
    expect(validateImportSpec(spec, ["sensor", "observed_at"], ",")).toContain("delimiter doit correspondre au séparateur choisi (,).");
  });

  it("signale les JSON vides/non objets et les mappings invalides", () => {
    expect(validateImportSpec(null, [])).toEqual(["La spécification doit être un objet JSON."]);
    expect(validateImportSpec({ columns: [], timestamp: { column: "t" } }, ["t"])).toContain("Ajoutez au moins une entrée dans « columns ».");
  });
});

describe("multipart d’import", () => {
  it("utilise les champs file et spec sans définir un Content-Type manuel", () => {
    const file = new File(["sensor,observed_at\ns1,2026-01-01T00:00:00Z"], "readings.csv", { type: "text/csv" });
    const spec = JSON.stringify({ version: "imt-csv-import.v1", columns: [{ source: "sensor", target: "source_id" }], timestamp: { column: "observed_at" } });
    const body = buildImportFormData(file, spec);
    expect(body.get("file")).toBeInstanceOf(File);
    expect((body.get("file") as File).name).toBe("readings.csv");
    expect(body.get("spec")).toBe(spec);
    expect([...body.keys()]).toEqual(["file", "spec"]);
  });
});
