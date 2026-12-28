import { describe, expect, it } from "vitest";
import { describeBackendStatus } from "@/lib/backend-status";
import type { BackendHealth } from "@/lib/imt-api";

describe("statut backend affiché", () => {
  it("indique que les sondes sont en cours avant leur réponse", () => {
    expect(describeBackendStatus(null, false)).toMatchObject({
      state: "checking",
      label: "Vérification des services",
    });
  });

  it("distingue une URL API absente", () => {
    expect(describeBackendStatus({ api: "not_configured", database: "not_configured" }, false)).toMatchObject({
      state: "not_configured",
      label: "API non configurée",
    });
  });

  it("n’annonce pas l’API disponible quand /health ne passe pas", () => {
    expect(describeBackendStatus({ api: "unavailable", database: "unavailable" }, false)).toMatchObject({
      state: "api_unavailable",
      label: "API inaccessible",
    });
  });

  it("sépare une API accessible d’une base non confirmée", () => {
    expect(describeBackendStatus({ api: "available", database: "unavailable" }, false)).toMatchObject({
      state: "database_unavailable",
      label: "API disponible · base non vérifiée",
    });
  });

  it("indique que les services sont prêts, mais qu’une session est requise", () => {
    const ready: BackendHealth = { api: "available", database: "ready" };
    const status = describeBackendStatus(ready, false);
    expect(status).toMatchObject({
      state: "ready",
      label: "API et base prêtes · connexion requise",
    });
    expect(status.detail).toContain("droits pour l’organisation");
  });

  it("rappelle que les opérations métier restent limitées par organisation", () => {
    const status = describeBackendStatus({ api: "available", database: "ready" }, true);
    expect(status).toMatchObject({
      state: "ready",
      label: "API et base prêtes · accès par organisation",
    });
    expect(status.detail).toContain("contrôlées côté serveur");
  });
});
