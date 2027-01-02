"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Building2, MailOpen, PlusCircle } from "lucide-react";
import { PageHeader, SectionCard, UnavailableState } from "@/components/ui";
import {
  listMyMembershipRequests, listMyOrganizationRequests, listOrganizations,
  loadStoredSession, restoreSession, type AuthSession, type OnboardingRecord,
} from "@/lib/imt-api";

const STATUS_LABEL: Record<string, string> = {
  pending: "En attente",
  approved: "Approuvée",
  rejected: "Refusée",
  cancelled: "Annulée",
};

export default function OnboardingPage() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [ready, setReady] = useState(false);
  const [orgCount, setOrgCount] = useState(0);
  const [membershipRequests, setMembershipRequests] = useState<OnboardingRecord[]>([]);
  const [organizationRequests, setOrganizationRequests] = useState<OnboardingRecord[]>([]);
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
        const [orgs, joins, orgReqs] = await Promise.all([
          listOrganizations(current.accessToken),
          listMyMembershipRequests(current.accessToken),
          listMyOrganizationRequests(current.accessToken),
        ]);
        if (!live) return;
        setOrgCount(orgs.length);
        setMembershipRequests(joins);
        setOrganizationRequests(orgReqs);
      } catch (e) {
        if (live) setError(e instanceof Error ? e.message : "Impossible de charger vos demandes.");
      }
    })();
    return () => { live = false; };
  }, []);

  const hasPending = [...membershipRequests, ...organizationRequests].some((r) => r.status === "pending");

  return (
    <>
      <PageHeader
        eyebrow="Première connexion"
        title="Bienvenue sur IMT"
        description="Bienvenue sur IMT. Pour commencer, rejoignez une organisation ou acceptez une invitation."
      />
      {!ready ? (
        <UnavailableState title="Chargement">Vérification de votre session…</UnavailableState>
      ) : !session ? (
        <UnavailableState title="Connexion requise">
          Connectez-vous avec votre compte IMT pour accéder à votre espace organisationnel.
        </UnavailableState>
      ) : (
        <>
          {orgCount > 0 && (
            <SectionCard title="Vous appartenez déjà à une organisation">
              <p>Votre compte est associé à {orgCount} organisation(s). Vous pouvez ouvrir votre espace de travail.</p>
              <p style={{ marginTop: 8 }}><Link className="button primary" href="/my-workspace">Ouvrir mon espace</Link></p>
            </SectionCard>
          )}
          {hasPending && (
            <SectionCard title="Demande en cours d’examen">
              <p>Votre demande d’adhésion est en cours d’examen. Vous serez informé lorsqu’une décision sera prise.</p>
              <p style={{ marginTop: 8 }}><Link className="button" href="/my-requests">Suivre mes demandes</Link></p>
            </SectionCard>
          )}
          <SectionCard title="Trois façons de commencer">
            <div className="org-form">
              <p><Building2 size={15} /> <strong>Rejoindre une organisation</strong> — recherchez une organisation existante et demandez à la rejoindre.</p>
              <Link className="button primary" href="/organizations/join">Rejoindre une organisation</Link>
              <p><MailOpen size={15} /> <strong>Accepter une invitation</strong> — utilisez le jeton reçu avec l’adresse courriel de votre compte.</p>
              <Link className="button" href="/invitations">Accepter une invitation</Link>
              <p><PlusCircle size={15} /> <strong>Demander la création d’une organisation</strong> — soumettez une demande institutionnelle aux approbateurs habilités.</p>
              <Link className="button" href="/organizations/request">Demander la création d’une organisation</Link>
            </div>
          </SectionCard>
          <SectionCard title="Mes demandes existantes" subtitle="État réel retourné par le backend ; aucune demande n’est simulée.">
            {error && <div className="org-error" role="alert">{error}</div>}
            {membershipRequests.length === 0 && organizationRequests.length === 0 ? (
              <UnavailableState title="Aucune demande">Vous n’avez encore soumis aucune demande.</UnavailableState>
            ) : (
              <ul className="org-records">
                {membershipRequests.map((r) => (
                  <li key={String(r.id)}>
                    <span>Adhésion — {STATUS_LABEL[String(r.status)] ?? String(r.status)}</span>
                    <span> Soumise le {String(r.created_at ?? "—")}</span>
                  </li>
                ))}
                {organizationRequests.map((r) => (
                  <li key={String(r.id)}>
                    <span>Création d’organisation « {String(r.name ?? "")} » — {STATUS_LABEL[String(r.status)] ?? String(r.status)}</span>
                    <span> Soumise le {String(r.created_at ?? "—")}</span>
                  </li>
                ))}
              </ul>
            )}
            <p style={{ marginTop: 8 }}><Link className="inline-link" href="/my-requests">Voir le détail de suivi</Link></p>
          </SectionCard>
        </>
      )}
    </>
  );
}
