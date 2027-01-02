"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { PageHeader, SectionCard, UnavailableState } from "@/components/ui";
import {
  listAuditEvents, listMembers, listMyInvitations, listMyMembershipRequests,
  listOrganizations, loadStoredSession, restoreSession,
  type AuthSession, type OnboardingRecord, type OrganizationRecord,
} from "@/lib/imt-api";

export default function MyWorkspacePage() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [ready, setReady] = useState(false);
  const [orgs, setOrgs] = useState<OrganizationRecord[]>([]);
  const [roles, setRoles] = useState<Record<string, string>>({});
  const [selectedOrg, setSelectedOrg] = useState("");
  const [pendingCount, setPendingCount] = useState(0);
  const [invitations, setInvitations] = useState<OnboardingRecord[]>([]);
  const [audit, setAudit] = useState<OnboardingRecord[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    void (async () => {
      const current = await restoreSession(loadStoredSession());
      if (!live) return;
      setSession(current);
      setReady(true);
      if (!current) return;
      try {
        const [myOrgs, joins, invites] = await Promise.all([
          listOrganizations(current.accessToken),
          listMyMembershipRequests(current.accessToken),
          listMyInvitations(current.accessToken),
        ]);
        if (!live) return;
        setOrgs(myOrgs);
        setPendingCount(joins.filter((r) => r.status === "pending").length);
        setInvitations(invites.filter((r) => r.status === "pending"));
        const first = myOrgs[0]?.id ?? "";
        setSelectedOrg(first);
        if (first) {
          const [members, events] = await Promise.all([
            listMembers(current.accessToken, first).catch(() => [] as OnboardingRecord[]),
            listAuditEvents(current.accessToken, first).catch(() => [] as OnboardingRecord[]),
          ]);
          if (!live) return;
          const roleMap: Record<string, string> = {};
          for (const m of members) {
            const orgId = String(m.organization_id ?? first);
            roleMap[orgId] = String(m.role ?? "");
          }
          setRoles(roleMap);
          setAudit(events.slice(0, 10));
        }
      } catch (e) {
        if (live) setError(e instanceof Error ? e.message : "Impossible de charger votre espace.");
      }
    })();
    return () => { live = false; };
  }, []);

  async function selectOrganization(orgId: string) {
    setSelectedOrg(orgId);
    setAudit([]);
    setError("");
    if (!session || !orgId) return;
    try {
      const events = await listAuditEvents(session.accessToken, orgId);
      setAudit(events.slice(0, 10));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Impossible de charger les activités de cette organisation.");
    }
  }

  return (
    <>
      <PageHeader eyebrow="Espace personnel" title="Mon espace de travail" description="Identité, organisations, demandes et activités autorisées de votre compte." />
      {!ready ? (
        <UnavailableState title="Chargement">Vérification de votre session…</UnavailableState>
      ) : !session ? (
        <UnavailableState title="Connexion requise">Connectez-vous pour accéder à votre espace personnel.</UnavailableState>
      ) : (
        <>
          {error && <div className="org-error" role="alert">{error}</div>}
          <SectionCard title="Identité">
            <p><strong>Adresse courriel :</strong> {session.email}</p>
            <p><strong>Organisations :</strong> {orgs.length}</p>
            <p><strong>Demandes d’adhésion en attente :</strong> {pendingCount}</p>
            <p><strong>Invitations en attente :</strong> {invitations.length}</p>
          </SectionCard>

          {orgs.length === 0 ? (
            <SectionCard title="Aucune organisation pour le moment">
              <p>Votre compte IMT est actif, mais vous n’appartenez pas encore à une organisation. Rejoignez une organisation ou acceptez une invitation pour commencer.</p>
              <p style={{ marginTop: 8 }}>
                <Link className="button primary" href="/onboarding">Voir les actions possibles</Link>{" "}
                <Link className="button" href="/organizations/join">Rejoindre une organisation</Link>{" "}
                <Link className="button" href="/invitations">Accepter une invitation</Link>
              </p>
            </SectionCard>
          ) : (
            <>
              <SectionCard title="Organisations auxquelles vous appartenez" subtitle="Sélectionnez une organisation pour charger ses activités autorisées. Le membership est vérifié côté serveur à chaque chargement.">
                <label className="org-select-label">Organisation active
                  <select value={selectedOrg} onChange={(e) => void selectOrganization(e.target.value)}>
                    <option value="">Sélectionner une organisation</option>
                    {orgs.map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.name ?? o.id}{roles[o.id] ? ` — ${roles[o.id]}` : ""}
                      </option>
                    ))}
                  </select>
                </label>
                <ul className="org-records" style={{ marginTop: 12 }}>
                  {orgs.map((o) => (
                    <li key={o.id}><span>{o.name ?? o.id}</span><span> Rôle : {roles[o.id] ?? "non précisé par le backend"}</span></li>
                  ))}
                </ul>
              </SectionCard>
              <SectionCard title="Activités récentes autorisées" subtitle="Événements d’audit de l’organisation sélectionnée, retournés par le backend.">
                {audit.length === 0 ? (
                  <UnavailableState title="Aucune activité récente">Aucun événement d’audit n’est retourné pour cette organisation.</UnavailableState>
                ) : (
                  <ul className="org-records">
                    {audit.map((a, i) => (
                      <li key={String(a.id ?? i)}>
                        <span>{String(a.action ?? "événement")}</span>
                        <span> — {String(a.created_at ?? "")}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </SectionCard>
            </>
          )}

          {pendingCount > 0 && (
            <SectionCard title="Demande en cours d’examen">
              <p>Votre demande d’adhésion est en cours d’examen. Vous serez informé lorsqu’une décision sera prise.</p>
              <p style={{ marginTop: 8 }}><Link className="button" href="/my-requests">Suivre ma demande</Link></p>
            </SectionCard>
          )}
          <SectionCard title="Invitations reçues">
            {invitations.length === 0 ? (
              <UnavailableState title="Aucune invitation en attente">Aucune invitation n’est en attente pour votre compte.</UnavailableState>
            ) : (
              <ul className="org-records">
                {invitations.map((inv, i) => (
                  <li key={String(inv.id ?? i)}>
                    <span>Invitation — rôle proposé : {String(inv.role ?? "—")}</span>
                    <span> Expire le {String(inv.expires_at ?? "—")}</span>
                  </li>
                ))}
              </ul>
            )}
            <p style={{ marginTop: 8 }}><Link className="button" href="/invitations">Gérer mes invitations</Link></p>
          </SectionCard>
        </>
      )}
    </>
  );
}
