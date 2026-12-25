"use client";

import { useState } from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, Loader2, MailCheck, ShieldCheck, UserPlus } from "lucide-react";
import { authConfigured, signUpWithPassword, type SignUpResult } from "@/lib/imt-api";

const MIN_PASSWORD_LENGTH = 6;

function errorText(error: unknown): string {
  if (error instanceof Error) return error.message;
  return "Erreur inattendue. Réessayez ou contactez le support.";
}

export default function RegisterPage() {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [organization, setOrganization] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<SignUpResult | null>(null);

  const localErrors: string[] = [];
  if (fullName.trim().length < 2) localErrors.push("Indiquez votre nom complet.");
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) localErrors.push("Indiquez une adresse courriel valide.");
  if (organization.trim().length < 2) localErrors.push("Indiquez le nom de l’organisation à associer à votre demande.");
  if (password.length < MIN_PASSWORD_LENGTH) localErrors.push(`Utilisez au moins ${MIN_PASSWORD_LENGTH} caractères pour le mot de passe.`);
  if (confirmation && confirmation !== password) localErrors.push("La confirmation ne correspond pas au mot de passe.");
  if (password && confirmation.length < MIN_PASSWORD_LENGTH) localErrors.push("Confirmez le même mot de passe.");

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setResult(null);
    if (localErrors.length > 0) {
      setError(localErrors[0] ?? "Vérifiez les informations saisies.");
      return;
    }
    setBusy(true);
    try {
      const next = await signUpWithPassword({
        fullName,
        email,
        password,
        requestedOrganizationName: organization,
      });
      setPassword("");
      setConfirmation("");
      setResult(next);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const inputStyle = { display: "block", width: "100%", marginTop: 6, padding: "9px 11px" } as const;
  const labelStyle = { display: "block", marginTop: 14, fontSize: 13 } as const;

  return (
    <div>
      <div className="page-heading">
        <div className="page-heading-copy">
          <p className="eyebrow">Création de compte · Supabase Auth</p>
          <h1 className="page-title">Créer un compte</h1>
          <p className="page-description">
            Créez un compte utilisateur, puis demandez son association à une organisation.
            Aucun rôle ni accès organisationnel n’est attribué automatiquement.
          </p>
        </div>
      </div>

      {!authConfigured && (
        <div className="preview-banner" role="status">
          <AlertTriangle size={18} />
          <div>
            <strong>Configuration requise</strong>
            <p>Définissez NEXT_PUBLIC_SUPABASE_URL et NEXT_PUBLIC_SUPABASE_ANON_KEY (clé publishable publique uniquement). Ne placez jamais de clé service_role dans le frontend.</p>
          </div>
        </div>
      )}

      {error && (
        <div className="preview-banner" role="alert" style={{ marginTop: 16 }}>
          <AlertTriangle size={18} />
          <div><strong>Inscription non terminée</strong><p>{error}</p></div>
        </div>
      )}

      {result?.requiresEmailConfirmation && (
        <div className="preview-banner blue" role="status" style={{ marginTop: 16 }}>
          <MailCheck size={18} />
          <div>
            <strong>Confirmez votre adresse courriel</strong>
            <p>Un courriel de confirmation a été envoyé à {result.email}. Ouvrez le lien reçu, puis revenez vous connecter. Tant que votre demande n’est pas validée et associée à une organisation par un administrateur, l’accès aux imports restera refusé.</p>
          </div>
        </div>
      )}

      {result?.hasSession && (
        <div className="preview-banner green" role="status" style={{ marginTop: 16 }}>
          <CheckCircle2 size={18} />
          <div>
            <strong>Compte créé</strong>
            <p>Vous pouvez vous connecter. L’accès aux imports exige encore une association active à une organisation, validée côté serveur.</p>
          </div>
        </div>
      )}

      {!result ? (
        <form className="card card-pad" onSubmit={handleSubmit} style={{ marginTop: 20, maxWidth: 560 }}>
          <h2 className="card-title">Demande d’inscription</h2>
          <p className="card-subtitle">
            Le champ organisation est un nom libre de demande. Il ne permet pas de rejoindre une organisation existante ni de choisir un rôle.
          </p>

          <label style={labelStyle} htmlFor="register-full-name">Nom complet
            <input id="register-full-name" type="text" required autoComplete="name" value={fullName} onChange={(e) => setFullName(e.target.value)} style={inputStyle} />
          </label>
          <label style={labelStyle} htmlFor="register-email">Adresse courriel
            <input id="register-email" type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} style={inputStyle} />
          </label>
          <label style={labelStyle} htmlFor="register-organization">Organisation demandée
            <input id="register-organization" type="text" required autoComplete="organization" value={organization} onChange={(e) => setOrganization(e.target.value)} aria-describedby="organization-help" style={inputStyle} />
          </label>
          <p id="organization-help" className="card-subtitle">Nom de l’organisation à faire valider. Ne sélectionnez pas un rôle.</p>
          <label style={labelStyle} htmlFor="register-password">Mot de passe
            <input id="register-password" type="password" required minLength={MIN_PASSWORD_LENGTH} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} aria-describedby="password-help" style={inputStyle} />
          </label>
          <p id="password-help" className="card-subtitle">Au moins {MIN_PASSWORD_LENGTH} caractères. Choisissez un mot de passe unique et non réutilisé ailleurs.</p>
          <label style={labelStyle} htmlFor="register-password-confirmation">Confirmer le mot de passe
            <input id="register-password-confirmation" type="password" required minLength={MIN_PASSWORD_LENGTH} autoComplete="new-password" value={confirmation} onChange={(e) => setConfirmation(e.target.value)} aria-invalid={confirmation.length > 0 && confirmation !== password} style={inputStyle} />
          </label>

          {localErrors.length > 0 && password.length > 0 && (
            <ul role="status" style={{ color: "#805a1b", fontSize: 11, paddingLeft: 20, marginTop: 12 }}>
              {localErrors.map((issue) => <li key={issue}>{issue}</li>)}
            </ul>
          )}

          <button className="button primary" type="submit" disabled={busy || !authConfigured || localErrors.length > 0} style={{ marginTop: 16 }}>
            {busy ? <Loader2 size={15} aria-hidden="true" /> : <UserPlus size={15} aria-hidden="true" />}
            {busy ? "Création du compte…" : "Créer un compte"}
          </button>
          <p className="card-subtitle" style={{ marginTop: 12 }}>
            Déjà inscrit ? <Link className="inline-link" href="/imports">Revenir à la connexion</Link>
          </p>
        </form>
      ) : (
        <section className="card card-pad" style={{ marginTop: 20, maxWidth: 560 }} aria-labelledby="register-next-title">
          <h2 id="register-next-title" className="card-title">Prochaine étape</h2>
          <p className="card-subtitle" style={{ marginTop: 8 }}>
            {result.requiresEmailConfirmation
              ? "Après confirmation du courriel, connectez-vous. Un administrateur doit ensuite valider votre demande et créer l’association utilisateur–organisation côté serveur."
              : "Connectez-vous maintenant. Un administrateur doit ensuite valider votre demande et créer l’association utilisateur–organisation côté serveur avant l’accès aux imports."}
          </p>
          <Link className="button primary" href="/imports" style={{ marginTop: 16 }}>
            <ShieldCheck size={15} aria-hidden="true" /> Aller à la connexion
          </Link>
        </section>
      )}
    </div>
  );
}
