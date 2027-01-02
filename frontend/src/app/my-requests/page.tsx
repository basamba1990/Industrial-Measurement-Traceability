"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { PageHeader, SectionCard, UnavailableState } from "@/components/ui";
import {
  cancelMembershipRequest, cancelOrganizationRequest,
  listMyMembershipRequests, listMyOrganizationRequests, listOrganizations,
  loadStoredSession, restoreSession,
  type AuthSession, type OnboardingRecord,
} from "@/lib/imt-api";

const STATUS_LABEL: Record<string, string> = {
  pending: "En attente",
  approved: "Approuvée",
  rejected: "Refusée",
  cancelled: "Annulée",
  expired: "Expirée",
};

function fmt(value: unknown): string {
  return value === null || value === undefined || value === "" ? "—" : String(value);
}

export default function MyRequestsPage() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [ready, setReady] = useState(false);
  const [orgNames, setOrgNames] = useState<Record<string, string>>({});
  const [membershipRequests, setMembershipRequests] = useState<OnboardingRecord[]>([]);
  const [organizationRequests, setOrganizationRequests] = useState<OnboardingRecord[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async (current: AuthSession) => {
    const [joins, orgReqs, orgs] = await Promise.all([
      listMyMembershipRequests(current.accessToken),
      listMyOrganizationRequests(current.accessToken),
      listOrganizations(current.accessToken).catch(() => []),
    ]);
    setMembershipRequests(joins);
    setOrganizationRequests(orgReqs);
    const names: Record<string, string> = {};
    for (const o of orgs) names[o.id] = o.name ?? o.id;
    setOrgNames(names);
  }, []);

  useEffect(() => {
    let live = true;
    void (async () => {
      const current = await restoreSession(loadStoredSession());
      if (!live) return;
      setSession(current);
      setReady(true);
      if (!current) return;
      try { await refresh(current); }
      catch (e) { if (live) setError(e instanceof Error ? e.message : "Impossible de charger vos demandes."); }
    })();
    return () => { live = false; };
  }, [refresh]);

  async function act(action: () => Promise<unknown>) {
    if (!session) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await action();
      setNotice("Action effectuée.");
      await refresh(session);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action impossible.");
    } finally { setBusy(false); }
  }

  const renderRow = (r: OnboardingRecord, kind: "membership" | "organization") => (
    <li key={String(r.id)}>
      <span>
        <strong>{kind === "membership"
          ? `Adhésion à ${orgNames[String(r.organization_id)] ?? String(r.organization_id ?? "une organisation")}`
          : `Création de « ${fmt(r.name)} »`}</strong>
        {" — "}{STATUS_LABEL[String(r.status)] ?? String(r.status)}
      </span>
      <span> Soumise le {fmt(r.created_at)}</span>
      <span> Dernière mise à jour : {fmt(r.decided_at ?? r.created_at)}</span>
      {r.status === "rejected" && <span> Motif : {fmt(r.decision_reason ?? "Non précisé")}</span>}
      {r.status === "pending" && (
        <button className="button" disabled={busy} onClick={() => void act(() => kind === "membership"
          ? cancelMembershipRequest(session!.accessToken, String(r.id))
          : cancelOrganizationRequest(session!.accessToken, String(r.id)))}>
          Annuler la demande
        </button>
      )}
    </li>
  );

  return (
    <>
      <PageHeader eyebrow="Suivi" title="Mes demandes" description="Organisation, type de demande, dates, statut actuel et décision éventuelle — toujours dérivés des données backend." />
      {!ready ? (
        <UnavailableState title="Chargement">Vérification de votre session…</UnavailableState>
      ) : !session ? (
        <UnavailableState title="Connexion requise">Connectez-vous pour consulter vos demandes.</UnavailableState>
      ) : (
        <>
          {error && <div className="org-error" role="alert">{error}</div>}
          {notice && <div className="org-success" role="status">{notice}</div>}
          <SectionCard title="Demandes d’adhésion">
            {membershipRequests.length === 0 ? (
              <UnavailableState title="Aucune demande d’adhésion">
                Vous n’avez soumis aucune demande d’adhésion. <Link className="inline-link" href="/organizations/join">Rejoindre une organisation</Link>
              </UnavailableState>
            ) : (
              <ul className="org-records">{membershipRequests.map((r) => renderRow(r, "membership"))}</ul>
            )}
          </SectionCard>
          <SectionCard title="Demandes de création d’organisation">
            {organizationRequests.length === 0 ? (
              <UnavailableState title="Aucune demande de création">
                Vous n’avez soumis aucune demande de création d’organisation. <Link className="inline-link" href="/organizations/request">Demander la création d’une organisation</Link>
              </UnavailableState>
            ) : (
              <ul className="org-records">{organizationRequests.map((r) => renderRow(r, "organization"))}</ul>
            )}
          </SectionCard>
          <p><Link className="inline-link" href="/onboarding">Retour à l’accueil d’onboarding</Link></p>
        </>
      )}
    </>
  );
}
