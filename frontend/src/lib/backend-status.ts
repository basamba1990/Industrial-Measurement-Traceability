import type { BackendHealth } from "@/lib/imt-api";

export type BackendStatusState =
  | "checking"
  | "not_configured"
  | "api_unavailable"
  | "database_unavailable"
  | "ready";

export interface BackendStatusInfo {
  state: BackendStatusState;
  label: string;
  detail: string;
}

/** Describe only what the public probes establish, keeping business access separate. */
export function describeBackendStatus(
  health: BackendHealth | null,
  hasStoredSession: boolean,
): BackendStatusInfo {
  if (!health) {
    return {
      state: "checking",
      label: "Vérification des services",
      detail: "Les sondes publiques /health et /ready sont en cours.",
    };
  }

  if (health.api === "not_configured") {
    return {
      state: "not_configured",
      label: "API non configurée",
      detail: "L’URL du backend n’est pas définie dans cette version frontend.",
    };
  }

  if (health.api !== "available") {
    return {
      state: "api_unavailable",
      label: "API inaccessible",
      detail: "La sonde /health n’a pas confirmé HTTP 200 avec status=ok.",
    };
  }

  if (health.database !== "ready") {
    return {
      state: "database_unavailable",
      label: health.database === "not_configured"
        ? "API disponible · base non configurée"
        : "API disponible · base non vérifiée",
      detail: "La sonde /ready n’a pas confirmé HTTP 200 avec status=ready; la base ou sa sonde peut être indisponible.",
    };
  }

  if (!hasStoredSession) {
    return {
      state: "ready",
      label: "API et base prêtes · connexion requise",
      detail: "Les fonctions métier exigent une session authentifiée et des droits pour l’organisation.",
    };
  }

  return {
    state: "ready",
    label: "API et base prêtes · accès par organisation",
    detail: "Les sondes sont positives; les autorisations métier restent contrôlées côté serveur.",
  };
}
