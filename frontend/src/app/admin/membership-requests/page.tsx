"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader, SectionCard, UnavailableState } from "@/components/ui";
import {
  decideMembershipRequest, listOrganizations, listPendingMembershipRequests,
  loadStoredSession, restoreSession,
  type AuthSession, type OnboardingRecord, type OrganizationRecord,
} from "@/lib/imt-api";

function fmt(value: unknown): string {
  return value === null || value === undefined || value === "" ? "—" : String(value);
}

export default function AdminMembershipRequestsPage() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [ready, setReady] = useState(false);
  const [orgs, setOrgs] = useState<OrganizationRecord[]>([]);
  const [organizationId, setOrganizationId] = useState("");
  const [rows, setRows] = useState<OnboardingRecord[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);

  const refresh = useCallback(async (current: AuthSession, orgId: string) => {
    setError(""); setLoaded(false);
    if (!orgId) { setRows([]); setLoaded(true); return; }
    try {
      setRows(await listPendingMembershipRequests(current.accessToken, orgId));
    } catch (e) {
      setRows([]);
      setError(e instanceof Error ? e.message : "Impossible de charger les demandes en attente.");
    } finally { setLoaded(true); }
  }, []);

  useEffect(() => {
    let live = true;
    void (async () => {
      const current = await restoreSession(loadStoredSession());
      if (!live) return;
      setSession(current);
      setReady(true);
      if (!current) return;
      try {
        const myOrgs = await listOrganizations(current.accessToken);
        if (!live) return;
        setOrgs(myOrgs);
        const first = myOrgs[0]?.id ?? "";
        setOrganizationId(first);
        await refresh(current, first);
      } catch (e) {
        if (live) setError(e instanceof Error ? e.message : "Impossible de charger vos organisations.");
      }
    })();
    return () => { live = false; };
  }, [refresh]);

  async function decide(id: string, decision: "approve" | "reject") {
    if (!session) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await decideMembershipRequest(session.accessToken, id, { decision });
      setNotice(decision === "approve" ? "Demande approuvée : le membership a été créé côté serveur." : "Demande refusée.");
      await refresh(session, organizationId);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Décision impossible.");
    } finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Demandes d’adhésion"
        description="Examinez les demandes en attente pour une organisation dont vous êtes administrateur ou propriétaire. Chaque décision est vérifiée côté serveur et auditée."
      />
      {!ready ? (
        <UnavailableState title="Chargement">Vérification de votre session…</UnavailableState>
      ) : !session ? (
        <UnavailableState title="Connexion requise">Connectez-vous pour accéder à l’administration des adhésions.</UnavailableState>
      ) : (
        <>
          <SectionCard title="Organisation concernée">
            <label className="org-select-label">Organisation
              <select value={organizationId} onChange={(e) => { setOrganizationId(e.target.value); void refresh(session, e.target.value); }}>
                <option value="">Sélectionner une organisation</option>
                {orgs.map((o) => <option key={o.id} value={o.id}>{o.name ?? o.id}</option>)}
              </select>
            </label>
            {orgs.length === 0 && (
              <p className="section-note">Votre compte n’appartient à aucune organisation administrable. Aucune demande ne peut vous être présentée.</p>
            )}
          </SectionCard>
          {error && <div className="org-error" role="alert">{error}</div>}
          {notice && <div className="org-success" role="status">{notice}</div>}
          <SectionCard title="Demandes en attente" subtitle="Un utilisateur ne peut jamais approuver sa propre demande ; le backend refuse toute auto-décision.">
            {!loaded ? (
              <UnavailableState title="Chargement">Récupération des demandes en attente…</UnavailableState>
            ) : rows.length === 0 ? (
              <UnavailableState title="Aucune demande en attente">Aucune demande d’adhésion en attente n’est retournée par le backend pour cette organisation.</UnavailableState>
            ) : (
              <ul className="org-records">
                {rows.map((r) => (
                  <li key={String(r.id)}>
                    <span><strong>Demandeur :</strong> {fmt(r.requester_id ?? r.requester_user_id)}</span>
                    <span> Date : {fmt(r.created_at)}</span>
                    <span> Motif : {fmt(r.relationship ?? r.message)}</span>
                    <span> Statut : {fmt(r.status)}</span>
                    <button className="button primary" disabled={busy} onClick={() => void decide(String(r.id), "approve")}>Approuver</button>
                    <button className="button" disabled={busy} onClick={() => void decide(String(r.id), "reject")}>Refuser</button>
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>
        </>
      )}
    </>
  );
}
