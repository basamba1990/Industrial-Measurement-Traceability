import { afterEach, describe, expect, it, vi } from "vitest";

async function loadApiClient() {
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "https://auth.example.test");
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "publishable-test-key");
  vi.stubEnv("NEXT_PUBLIC_IMT_API_URL", "https://api.example.test");
  vi.resetModules();
  return import("@/lib/imt-api");
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.resetModules();
});

describe("client API IMT", () => {
  it("traduit l’enveloppe d’erreur Supabase Auth sans afficher le corps brut", async () => {
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      void args;
      return new Response(
        JSON.stringify({ msg: "Invalid login credentials", message: "internal detail must stay private" }),
        { status: 400, headers: { "Content-Type": "application/json" } },
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();

    await expect(api.signInWithPassword("test@example.test", "not-a-real-password")).rejects.toMatchObject({
      status: 400,
      code: "invalid_credentials",
      message: "Adresse courriel ou mot de passe incorrect.",
    });
    expect(String(fetchMock.mock.calls[0]?.[0])).toBe("https://auth.example.test/auth/v1/token?grant_type=password");
    expect(JSON.parse(String(fetchMock.mock.calls[0]?.[1]?.body))).toEqual({
      email: "test@example.test",
      password: "not-a-real-password",
    });
  });

  it("convertit une réponse Supabase Auth réussie en session frontend", async () => {
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      void args;
      return new Response(JSON.stringify({
        access_token: "access-token-test",
        refresh_token: "refresh-token-test",
        expires_in: 3600,
        user: { email: "test@example.test" },
      }), { status: 200, headers: { "Content-Type": "application/json" } });
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();

    const session = await api.signInWithPassword("test@example.test", "not-a-real-password");
    expect(session.accessToken).toBe("access-token-test");
    expect(session.refreshToken).toBe("refresh-token-test");
    expect(session.email).toBe("test@example.test");
    expect(session.expiresAt).toBeGreaterThan(Date.now());
  });

  it("n’expose pas les détails arbitraires d’une erreur backend", async () => {
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      void args;
      return new Response(
        JSON.stringify({ detail: { error: "unknown_error", database_password: "sensitive-value" } }),
        { status: 400, headers: { "Content-Type": "application/json" } },
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();
    const file = new File(["sensor,observed_at\ns1,2026-01-01T00:00:00Z"], "sample.csv", { type: "text/csv" });

    let message = "";
    try {
      await api.createImport("test-access-token", file, "{}");
    } catch (error) {
      message = error instanceof Error ? error.message : String(error);
    }
    expect(message).toContain("HTTP 400");
    expect(message).not.toContain("sensitive-value");
    expect(message).not.toContain("database_password");
  });

  it("envoie le multipart file + spec sans fixer manuellement Content-Type", async () => {
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      void args;
      return new Response(
        JSON.stringify({ import_id: "import-test", trace_id: "trace-test", status: "queued" }),
        { status: 201, headers: { "Content-Type": "application/json" } },
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();
    const file = new File(["sensor,observed_at\ns1,2026-01-01T00:00:00Z"], "sample.csv", { type: "text/csv" });
    const spec = JSON.stringify({ columns: [{ source: "sensor", target: "source_id" }], timestamp: { column: "observed_at" }, delimiter: "," });

    await api.createImport("test-access-token", file, spec);
    const [url, init] = fetchMock.mock.calls[0] ?? [];
    expect(String(url)).toBe("https://api.example.test/api/v1/imports");
    expect(init?.method).toBe("POST");
    expect((init?.headers as Record<string, string>)?.Authorization).toBe("Bearer test-access-token");
    expect((init?.headers as Record<string, string>)?.["Content-Type"]).toBeUndefined();
    expect(init?.body).toBeInstanceOf(FormData);
    expect((init?.body as FormData).get("file")).toBeInstanceOf(File);
    expect((init?.body as FormData).get("spec")).toBe(spec);
  });

  it("lit le reçu d’un import avec le jeton d’accès", async () => {
    const receipt = { import_id: "import-test", receipt_id: "receipt-test" };
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      void args;
      return new Response(JSON.stringify(receipt), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();

    await expect(api.getReceipt("test-access-token", "import-test")).resolves.toEqual(receipt);
    const [url, init] = fetchMock.mock.calls[0] ?? [];
    expect(String(url)).toBe("https://api.example.test/api/v1/imports/import-test/receipt");
    expect((init?.headers as Record<string, string>)?.Authorization).toBe("Bearer test-access-token");
  });

  it("inscrit un compte sans session immédiate quand la confirmation e-mail est requise", async () => {
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      void args;
      return new Response(JSON.stringify({
        user: { id: "user-test", email: "personne@example.test" },
        session: null,
      }), { status: 200, headers: { "Content-Type": "application/json" } });
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();

    await expect(api.signUpWithPassword({
      fullName: "Personne Test",
      email: "Personne@Example.Test",
      password: "mot-de-passe-test",
      requestedOrganizationName: "Organisation demandée",
    })).resolves.toEqual({
      hasSession: false,
      requiresEmailConfirmation: true,
      userId: "user-test",
      email: "personne@example.test",
    });
    const [url, init] = fetchMock.mock.calls[0] ?? [];
    expect(String(url)).toBe("https://auth.example.test/auth/v1/signup");
    const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
    expect(body.email).toBe("personne@example.test");
    expect(body.data).toEqual({
      full_name: "Personne Test",
      requested_organization_name: "Organisation demandée",
    });
    expect(JSON.stringify(body)).not.toContain("organization_id");
    expect(JSON.stringify(body)).not.toContain("\"role\"");
    expect(JSON.stringify(body)).not.toContain("admin");
  });

  it("conserve une session immédiate si Supabase la retourne après inscription", async () => {
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      void args;
      return new Response(JSON.stringify({
        access_token: "access-token-test",
        refresh_token: "refresh-token-test",
        expires_in: 3600,
        user: { id: "user-test", email: "personne@example.test" },
      }), { status: 200, headers: { "Content-Type": "application/json" } });
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();

    await expect(api.signUpWithPassword({
      fullName: "Personne Test",
      email: "Personne@Example.Test",
      password: "mot-de-passe-test",
      requestedOrganizationName: "Organisation demandée",
    })).resolves.toMatchObject({ hasSession: true, requiresEmailConfirmation: false, userId: "user-test" });
  });

  it("envoie experiment_id et protocol_id dans le multipart d’import lié", async () => {
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      void args;
      return new Response(
        JSON.stringify({ import_id: "import-test", trace_id: "trace-test", status: "COMPLETED" }),
        { status: 201, headers: { "Content-Type": "application/json" } },
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();
    const file = new File(["date,yield_kg_ha\n2026-01-01T00:00:00Z,1.4"], "mil.csv", { type: "text/csv" });

    await api.createImport(
      "test-access-token", file, "{}",
      { project_id: "project-test", scientific_schema_id: "schema-test" },
      { experiment_id: "experiment-test", protocol_id: "protocol-test" },
    );
    const [, init] = fetchMock.mock.calls[0] ?? [];
    const form = init?.body as FormData;
    expect(form.get("project_id")).toBe("project-test");
    expect(form.get("scientific_schema_id")).toBe("schema-test");
    expect(form.get("experiment_id")).toBe("experiment-test");
    expect(form.get("protocol_id")).toBe("protocol-test");
  });

  it("liste et crée protocoles et expérimentations via le backend", async () => {
    const calls: string[] = [];
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      const [url, init] = args;
      calls.push(`${init?.method ?? "GET"} ${String(url)}`);
      const target = String(url);
      const payload = target.includes("/protocols") && init?.method === "POST"
        ? { protocol_id: "protocol-test", code: "mil.field-trial", version: "1.0.0" }
        : target.includes("/experiments") && init?.method === "POST"
          ? { experiment_id: "experiment-test", code: "exp-2026-01", protocol_version: "1.0.0" }
          : target.includes("/protocols")
            ? { protocols: [{ protocol_id: "protocol-test", code: "mil.field-trial", version: "1.0.0" }] }
            : { experiments: [{ experiment_id: "experiment-test", code: "exp-2026-01" }] };
      return new Response(JSON.stringify(payload), {
        status: target.includes("POST") ? 201 : 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();

    await expect(api.listProtocols("test-access-token", "project-test"))
      .resolves.toMatchObject([{ protocol_id: "protocol-test", version: "1.0.0" }]);
    await expect(api.createProtocol("test-access-token", "project-test", {
      code: "mil.field-trial", version: "1.0.0", title: "Protocole", protocol: { steps: [] },
    })).resolves.toMatchObject({ protocol_id: "protocol-test" });
    await expect(api.listExperiments("test-access-token", "project-test"))
      .resolves.toMatchObject([{ experiment_id: "experiment-test" }]);
    await expect(api.createExperiment("test-access-token", {
      project_id: "project-test", protocol_id: "protocol-test", code: "exp-2026-01", title: "Essai",
    })).resolves.toMatchObject({ experiment_id: "experiment-test" });
    expect(calls).toEqual([
      "GET https://api.example.test/api/v1/protocols?project_id=project-test",
      "POST https://api.example.test/api/v1/protocols",
      "GET https://api.example.test/api/v1/experiments?project_id=project-test",
      "POST https://api.example.test/api/v1/experiments",
    ]);
  });

  it("traduit les erreurs de cohérence protocole/expérimentation sans corps brut", async () => {
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      void args;
      return new Response(
        JSON.stringify({ detail: { error: "experiment_protocol_mismatch", internal: "secret-detail" } }),
        { status: 422, headers: { "Content-Type": "application/json" } },
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();

    await expect(api.createExperiment("test-access-token", {
      project_id: "project-test", protocol_id: "protocol-test", code: "exp", title: "Essai",
    })).rejects.toMatchObject({ status: 422, code: "experiment_protocol_mismatch" });
  });
});
