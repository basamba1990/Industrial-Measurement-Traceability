"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Loader2 } from "lucide-react";
import { PageHeader, PreviewNotice, UnavailableState } from "@/components/ui";
import {
  loadStoredSession,
  restoreSession,
  type AuthSession,
} from "@/lib/imt-api";

export type MonitoringLoader<T> = (accessToken: string) => Promise<T>;

/**
 * Shared shell for Monitoring & Evaluation pages.
 * Authentication reuses the existing Supabase session mechanism; the
 * organization is always resolved by the backend, never by the client.
 */
export function MonitoringShell<T>({
  title,
  description,
  actions,
  loader,
  children,
}: {
  title: string;
  description: string;
  actions?: React.ReactNode;
  loader: MonitoringLoader<T>;
  children: (data: T) => React.ReactNode;
}) {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [ready, setReady] = useState(false);
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(
    async (activeSession: AuthSession) => {
      setLoading(true);
      setError(null);
      try {
        const result = await loader(activeSession.accessToken);
        setData(result);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Chargement impossible.");
      } finally {
        setLoading(false);
      }
    },
    [loader],
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const restored = await restoreSession(loadStoredSession());
      if (cancelled) return;
      setSession(restored);
      setReady(true);
      if (restored) void load(restored);
    })();
    return () => {
      cancelled = true;
    };
  }, [load]);

  return (
    <>
      <PageHeader
        eyebrow="Monitoring & Evaluation — projets de recherche"
        title={title}
        description={description}
        actions={actions}
      />
      <PreviewNotice title="Module Monitoring & Evaluation — données de démonstration fictives" tone="blue">
        Les données affichées ici proviennent du mode démonstration synthétique (codes DEMO, marquées
        « fictives ») ou de votre organisation après connexion. Aucune donnée d’une autre organisation
        n’est accessible depuis cette section.
      </PreviewNotice>

      {!ready ? (
        <div className="state-card" role="status" style={{ marginTop: 18 }}>
          <Loader2 size={17} />
          <div><strong>Vérification de la session…</strong><p>Connexion à l’API IMT en cours.</p></div>
        </div>
      ) : !session ? (
        <div className="state-card" role="status" style={{ marginTop: 18 }}>
          <div>
            <strong>Connexion requise</strong>
            <p>
              Connectez-vous sur la page <Link className="inline-link" href="/imports">Imports CSV</Link> pour
              accéder au suivi-évaluation de votre organisation. Le mode démonstration reste consultable
              sans compte via les liens ci-dessous une fois connecté à l’espace de démonstration.
            </p>
          </div>
        </div>
      ) : error ? (
        <div style={{ marginTop: 18 }}>
          <UnavailableState title="Module Monitoring & Evaluation indisponible">
            {error} Vérifiez que le backend IMT est déployé avec le module monitoring, puis rechargez la page.
          </UnavailableState>
        </div>
      ) : loading || data === null ? (
        <div className="state-card" role="status" style={{ marginTop: 18 }}>
          <Loader2 size={17} />
          <div><strong>Chargement des données de suivi…</strong><p>Calcul des taux d’atteinte et des contrôles qualité.</p></div>
        </div>
      ) : (
        <div style={{ marginTop: 18 }}>{children(data)}</div>
      )}
    </>
  );
}

export function bandTone(band: string): "green" | "amber" | "red" | "blue" | "gray" {
  switch (band) {
    case "reached":
      return "green";
    case "on_track":
      return "blue";
    case "at_risk":
      return "amber";
    case "critical":
      return "red";
    default:
      return "gray";
  }
}

export function bandLabel(band: string): string {
  switch (band) {
    case "reached":
      return "Atteint";
    case "on_track":
      return "En bonne voie";
    case "at_risk":
      return "À risque";
    case "critical":
      return "Critique";
    default:
      return "Inconnu";
  }
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 }).format(value);
}
