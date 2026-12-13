import { AlertTriangle, FileWarning, LoaderCircle, LockKeyhole, SearchX, ServerOff } from "lucide-react";

export type ApiStateKind = "loading" | "error" | "unauthorized" | "not_found" | "invalid_response" | "empty" | "unavailable";

const stateCopy: Record<Exclude<ApiStateKind, "loading">, { title: string; icon: typeof AlertTriangle; role?: "alert" | "status" }> = {
  error: { title: "Erreur de communication avec le service", icon: AlertTriangle, role: "alert" },
  unauthorized: { title: "Accès non autorisé", icon: LockKeyhole, role: "alert" },
  not_found: { title: "Enregistrement introuvable", icon: SearchX },
  invalid_response: { title: "Réponse backend invalide", icon: FileWarning, role: "alert" },
  empty: { title: "Aucun résultat", icon: SearchX },
  unavailable: { title: "Service backend indisponible", icon: ServerOff },
};

export function ApiState({
  kind,
  title,
  detail,
}: {
  kind: ApiStateKind;
  title?: string;
  detail: string;
}) {
  if (kind === "loading") {
    return <div className="state-card" role="status" aria-live="polite"><LoaderCircle className="spinner" size={17} /><div><strong>{title ?? "Chargement…"}</strong><p>{detail}</p></div></div>;
  }
  const copy = stateCopy[kind];
  const Icon = copy.icon;
  return <div className="state-card" role={copy.role ?? "status"}><Icon size={17} /><div><strong>{title ?? copy.title}</strong><p>{detail}</p></div></div>;
}
