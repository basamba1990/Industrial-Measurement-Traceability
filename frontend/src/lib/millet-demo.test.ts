import { afterEach, describe, expect, it, vi } from "vitest";

async function loadApiClient() {
  vi.resetModules();
  vi.stubEnv("NEXT_PUBLIC_IMT_API_URL", "https://api.example.test");
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "https://auth.example.test");
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "anon-test-key");
  return import("@/lib/imt-api");
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.resetModules();
});

describe("démonstrateur mil — client API", () => {
  it("buildExcelImportFormData ajoute excel_sheet aux liens existants", async () => {
    const api = await loadApiClient();
    const file = new File(["x"], "mil.xlsx", { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
    const form = api.buildExcelImportFormData(file, "{}", {
      project_id: "p1", scientific_schema_id: "s1", experiment_id: "e1", protocol_id: "pr1",
    }, "EXPERIMENTAL_DATA");
    expect(form.get("excel_sheet")).toBe("EXPERIMENTAL_DATA");
    expect(form.get("project_id")).toBe("p1");
    expect(form.get("experiment_id")).toBe("e1");
    expect(form.get("file")).toBeInstanceOf(File);
  });

  it("inspectExcelWorkbook poste le fichier vers /imports/inspect", async () => {
    const fetchMock = vi.fn(async (..._args: Parameters<typeof fetch>) => new Response(
      JSON.stringify({ sheets: [{ name: "EXPERIMENTAL_DATA", headers: ["plot_id"], preview: [], max_row: 81, max_column: 19 }] }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    ));
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();
    const file = new File(["x"], "mil.xlsx");
    const result = await api.inspectExcelWorkbook("tok", file);
    expect(result.sheets[0]?.name).toBe("EXPERIMENTAL_DATA");
    expect(String(fetchMock.mock.calls[0]?.[0])).toContain("/api/v1/imports/inspect");
  });

  it("seedMilletDemo et getMilletIndicators utilisent les routes backend dédiées", async () => {
    const urls: string[] = [];
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      urls.push(String(args[0]));
      const isSeed = String(args[0]).includes("/seed");
      return new Response(JSON.stringify(isSeed
        ? { project_code: "ISRA-DEMO-MIL-001" }
        : { indicators: [], activities: [], imports_count: 0, limits: [] }),
        { status: 200, headers: { "Content-Type": "application/json" } });
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();
    await api.seedMilletDemo("tok");
    await api.getMilletIndicators("tok", "proj-1");
    expect(urls.some((u) => u.includes("/api/v1/millet-demo/seed"))).toBe(true);
    expect(urls.some((u) => u.includes("/api/v1/millet-demo/projects/proj-1/indicators"))).toBe(true);
  });
});
