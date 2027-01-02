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

describe("onboarding — client API", () => {
  it("listPendingMembershipRequests cible la route administrateur avec organization_id", async () => {
    const urls: string[] = [];
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      urls.push(String(args[0]));
      return new Response(JSON.stringify([{ id: "req-1", requester_id: "user-1", status: "pending" }]), {
        status: 200, headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();
    const rows = await api.listPendingMembershipRequests("tok", "org 1");
    expect(rows).toHaveLength(1);
    expect(rows[0]?.requester_id).toBe("user-1");
    expect(urls[0]).toContain("/api/v1/onboarding/membership-requests/pending?organization_id=org%201");
  });

  it("createMembershipRequest transmet organization_id et message", async () => {
    let body: unknown = null;
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      const init = args[1] as RequestInit | undefined;
      body = init?.body ? JSON.parse(String(init.body)) : null;
      return new Response(JSON.stringify({ id: "req-2", status: "pending" }), {
        status: 200, headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();
    await api.createMembershipRequest("tok", { organization_id: "org-1", message: "Équipe recherche" });
    expect(body).toMatchObject({ organization_id: "org-1", message: "Équipe recherche" });
  });

  it("acceptInvitation poste le jeton sur la route d'acceptation", async () => {
    const urls: string[] = [];
    const fetchMock = vi.fn(async (...args: Parameters<typeof fetch>) => {
      urls.push(String(args[0]));
      return new Response(JSON.stringify({ id: "inv-1", status: "accepted" }), {
        status: 200, headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const api = await loadApiClient();
    const result = await api.acceptInvitation("tok", "jeton-test");
    expect(result.status).toBe("accepted");
    expect(urls[0]).toContain("/api/v1/onboarding/invitations/jeton-test/accept");
  });
});
