"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Building2, RefreshCw } from "lucide-react";
import { PageHeader, SectionCard, UnavailableState } from "@/components/ui";
import {
  acceptInvitation, cancelMembershipRequest, cancelOrganizationRequest,
  createInvitation, createMembershipRequest, createOrganizationRequest,
  decideOrganizationRequest, listAuditEvents, listMembers,
  listMyInvitations, listMyMembershipRequests, listMyOrganizationRequests,
  listOrganizations, listPendingOrganizationRequests, restoreSession,
  revokeInvitation, searchOrganizations, transferOwnership, updateMember,
  loadStoredSession, type AuthSession, type OnboardingRecord, type OrganizationRecord,
} from "@/lib/imt-api";

type Load = (token: string, organizationId: string) => Promise<OnboardingRecord[] | OrganizationRecord[]>;
const pages: Record<string, { title: string; description: string; load: Load }> = {
  organizations: { title: "Organisations", description: "Consultez les organisations accessibles à votre compte.", load: (t) => listOrganizations(t) },
  request: { title: "Demander une organisation", description: "Soumettez une demande institutionnelle à examiner.", load: (t) => listMyOrganizationRequests(t) },
  join: { title: "Rejoindre une organisation", description: "Recherchez une organisation et demandez à la rejoindre.", load: (t) => listMyMembershipRequests(t) },
  invitations: { title: "Invitations", description: "Consultez les invitations qui vous sont adressées et acceptez-les avec leur jeton.", load: (t) => listMyInvitations(t) },
  members: { title: "Membres", description: "Consultez et gérez les membres de l’organisation sélectionnée.", load: (t, o) => listMembers(t, o) },
  audit: { title: "Journal d’audit", description: "Consultez les événements retournés par le backend pour l’organisation sélectionnée.", load: (t, o) => listAuditEvents(t, o) },
  admin: { title: "Demandes d’organisation", description: "Examinez les demandes si votre compte est provisionné comme approbateur de plateforme.", load: (t) => listPendingOrganizationRequests(t) },
};
const links = [["/organizations", "Organisations"], ["/organizations/request", "Demander une organisation"], ["/organizations/join", "Rejoindre"], ["/organizations/invitations", "Invitations"], ["/settings/members", "Membres"], ["/settings/audit", "Audit"], ["/admin/organization-requests", "Administration"]] as const;
function safeRecord(record: OnboardingRecord) {
  return Object.fromEntries(Object.entries(record).filter(([key]) => !/(token|secret|credential)/i.test(key)));
}

export function OrganizationWorkspace({ page }: { page: keyof typeof pages }) {
  const config = pages[page];
  const [session, setSession] = useState<AuthSession | null>(null);
  const [rows, setRows] = useState<(OnboardingRecord | OrganizationRecord)[]>([]);
  const [orgs, setOrgs] = useState<OrganizationRecord[]>([]);
  const [organizationId, setOrganizationId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [oneTimeToken, setOneTimeToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [query, setQuery] = useState("");
  const [searchResults, setSearchResults] = useState<OrganizationRecord[]>([]);

  const refresh = useCallback(async (current: AuthSession, selectedOrg = organizationId) => {
    setError("");
    try { setRows(await config.load(current.accessToken, selectedOrg)); }
    catch (e) { setError(e instanceof Error ? e.message : "Impossible de charger les données."); }
  }, [config, organizationId]);

  useEffect(() => {
    let live = true;
    void (async () => {
      const current = await restoreSession(loadStoredSession());
      if (!live) return;
      setSession(current);
      if (!current) return;
      try {
        const available = await listOrganizations(current.accessToken);
        if (!live) return;
        setOrgs(available);
        const selected = available[0]?.id ?? "";
        setOrganizationId(selected);
        await refresh(current, selected);
      } catch (e) {
        if (live) setError(e instanceof Error ? e.message : "Impossible de charger les organisations.");
      }
    })();
    return () => { live = false; };
  }, [refresh]);

  async function act(action: () => Promise<unknown>, tokenOnce = false) {
    if (!session) return;
    setBusy(true); setError(""); setNotice(""); setOneTimeToken("");
    try {
      const result = await action();
      const returnedToken = tokenOnce && result && typeof result === "object" && "token" in result && typeof result.token === "string" ? result.token : "";
      if (returnedToken) {
        setOneTimeToken(returnedToken);
        setNotice("Invitation créée. Copiez le jeton affiché maintenant et transmettez-le au destinataire par un canal sûr; il ne sera plus affiché.");
      } else setNotice("Action effectuée.");
      await refresh(session);
    } catch (e) { setError(e instanceof Error ? e.message : "Action impossible."); }
    finally { setBusy(false); }
  }

  async function search() {
    if (!session || !query.trim()) return;
    setBusy(true); setError("");
    try { setSearchResults(await searchOrganizations(session.accessToken, query)); }
    catch (e) { setError(e instanceof Error ? e.message : "Recherche impossible."); }
    finally { setBusy(false); }
  }

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!session) return;
    const form = new FormData(e.currentTarget);
    const val = (key: string) => String(form.get(key) ?? "").trim();
    if (page === "request") await act(() => createOrganizationRequest(session.accessToken, {
      name: val("name"), short_name: val("short_name"), organization_type: val("organization_type"),
      country: val("country"), city: val("city"), address: val("address"), industry: val("industry"),
      website: val("website"), professional_email: val("professional_email"),
      requester_name: val("requester_name"), requester_title: val("requester_title"), reason: val("reason"),
    }));
    if (page === "join") await act(() => createMembershipRequest(session.accessToken, { organization_id: val("organization_id"), message: val("message") }));
    if (page === "invitations") await act(() => acceptInvitation(session.accessToken, val("token")));
    if (page === "members") await act(() => createInvitation(session.accessToken, { organization_id: organizationId, email: val("email"), role: val("role") }), true);
  }

  return <>
    <PageHeader eyebrow="Espace de travail · Organisations" title={config.title} description={config.description}
      actions={session ? <button className="button" onClick={() => void refresh(session)} disabled={busy}><RefreshCw size={14} /> Actualiser</button> : null} />
    <nav className="org-nav" aria-label="Navigation organisations">{links.map(([href, label]) => <Link key={href} href={href}>{label}<ArrowRight size={12} /></Link>)}</nav>
    {!session ? <UnavailableState title="Connexion requise">Connectez-vous pour accéder aux organisations et demandes. Aucune donnée fictive n’est affichée.</UnavailableState> : <>
      {page === "request" && <SectionCard title="Demande institutionnelle"><form className="org-form org-form-grid" onSubmit={submit}>
        <label>Nom officiel<input required name="name" maxLength={200} /></label><label>Nom court<input name="short_name" maxLength={100} /></label>
        <label>Type d’organisation<input required name="organization_type" placeholder="Laboratoire, institut, entreprise…" /></label>
        <label>Pays<input required name="country" /></label><label>Ville<input required name="city" /></label><label>Adresse<input name="address" /></label>
        <label>Domaine d’activité<input required name="industry" /></label><label>Site web<input name="website" type="url" /></label>
        <label>Email professionnel<input required name="professional_email" type="email" /></label><label>Nom du demandeur<input required name="requester_name" autoComplete="name" /></label>
        <label>Fonction du demandeur<input required name="requester_title" /></label><label>Motif<textarea name="reason" rows={3} maxLength={2000} /></label>
        <button className="button primary" disabled={busy}>Envoyer la demande</button>
      </form></SectionCard>}
      {page === "join" && <SectionCard title="Rechercher une organisation"><div className="org-form">
        <label>Nom ou terme de recherche<input value={query} onChange={(e) => setQuery(e.target.value)} /></label>
        <button className="button" onClick={() => void search()} disabled={busy || !query.trim()}>Rechercher</button>
        {searchResults.length > 0 && <form className="org-form" onSubmit={submit}>
          <label>Organisation<select name="organization_id" required defaultValue=""><option value="" disabled>Sélectionner</option>{searchResults.map((o) => <option key={o.id} value={o.id}>{o.name ?? o.id}</option>)}</select></label>
          <label>Message facultatif<textarea name="message" rows={2} /></label><button className="button primary" disabled={busy}>Demander à rejoindre</button>
        </form>}
      </div></SectionCard>}
      {page === "invitations" && <SectionCard title="Accepter une invitation"><form className="org-form" onSubmit={submit}>
        <label>Jeton d’invitation<input required name="token" autoComplete="off" /></label><button className="button primary" disabled={busy}>Accepter</button>
        <p className="section-note">Le jeton est vérifié côté serveur contre l’adresse email confirmée de votre compte.</p>
      </form></SectionCard>}
      {(page === "members" || page === "audit") && <SectionCard title="Organisation active"><label className="org-select-label">Organisation
        <select value={organizationId} onChange={(e) => { setOrganizationId(e.target.value); if (session) void refresh(session, e.target.value); }}>
          <option value="">Sélectionner une organisation</option>{orgs.map((o) => <option key={o.id} value={o.id}>{o.name ?? o.id}</option>)}
        </select></label></SectionCard>}
      {page === "members" && <SectionCard title="Inviter un membre"><form className="org-form" onSubmit={submit}>
        <label>Adresse courriel<input required type="email" name="email" autoComplete="email" /></label>
        <label>Rôle<input required name="role" value="member" readOnly aria-readonly="true" /></label>
        <p className="section-note">Le rôle owner ne peut pas être attribué par invitation. Les permissions sont contrôlées par l’API.</p>
        <button className="button primary" disabled={busy || !organizationId}>Créer l’invitation</button>
      </form></SectionCard>}
      {error && <div className="org-error" role="alert">{error}</div>}{notice && <div className="org-success" role="status">{notice}</div>}
      {oneTimeToken && <SectionCard title="Jeton affiché une seule fois"><code className="org-onetime-token">{oneTimeToken}</code></SectionCard>}
      <SectionCard title={page === "admin" ? "File de demandes" : "Données du serveur"} subtitle="L’interface ne confère aucun droit; les autorisations sont appliquées côté backend.">
        {rows.length === 0 ? <UnavailableState title="Aucune donnée à afficher">Le backend ne retourne aucun élément pour ce périmètre.</UnavailableState> :
          <ul className="org-records">{rows.map((row, index) => <li key={row.id ?? index}><Building2 size={15} /><code>{JSON.stringify(safeRecord(row))}</code>
            {page === "request" && row.id && row.status === "pending" && <button className="button" onClick={() => void act(() => cancelOrganizationRequest(session.accessToken, row.id!))}>Annuler</button>}
            {page === "join" && row.id && row.status === "pending" && <button className="button" onClick={() => void act(() => cancelMembershipRequest(session.accessToken, row.id!))}>Annuler</button>}
            {page === "invitations" && row.id && row.status === "pending" && <button className="button" onClick={() => void act(() => revokeInvitation(session.accessToken, row.id!))}>Révoquer</button>}
            {page === "admin" && row.id && <><button className="button primary" onClick={() => void act(() => decideOrganizationRequest(session.accessToken, row.id!, { decision: "approve" }))}>Approuver</button><button className="button" onClick={() => void act(() => decideOrganizationRequest(session.accessToken, row.id!, { decision: "reject" }))}>Refuser</button></>}
            {page === "members" && Boolean(row.user_id) && row.role !== "owner" && <><select aria-label={`Rôle de ${row.user_id}`} defaultValue={String(row.role)} onChange={(e) => void act(() => updateMember(session.accessToken, organizationId, String(row.user_id), { role: e.target.value as "admin" | "member" | "viewer" }))}><option value="admin">admin</option><option value="member">member</option><option value="viewer">viewer</option></select><button className="button" onClick={() => void act(() => updateMember(session.accessToken, organizationId, String(row.user_id), { is_active: row.is_active === false }))}>{row.is_active === false ? "Réactiver" : "Désactiver"}</button>{row.role !== "admin" && <button className="button" onClick={() => { if (window.confirm("Confirmer le transfert de propriété ?")) void act(() => transferOwnership(session.accessToken, organizationId, { user_id: String(row.user_id) })); }}>Transférer la propriété</button>}</>}
          </li>)}</ul>}
      </SectionCard>
    </>}
  </>;
}
