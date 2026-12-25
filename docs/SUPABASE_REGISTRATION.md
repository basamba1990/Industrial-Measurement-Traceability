# Inscription IMT — parcours et validation d’organisation

## Parcours utilisateur

1. Depuis `/imports`, l’utilisateur non connecté peut suivre **Créer un compte**.
2. La page `/register` demande le nom complet, l’adresse courriel, le nom de l’organisation demandée, un mot de passe et sa confirmation.
3. Le frontend appelle uniquement `POST {NEXT_PUBLIC_SUPABASE_URL}/auth/v1/signup` avec la clé publishable/anon. Il transmet `full_name` et `requested_organization_name` dans `user_metadata` à titre informatif.
4. Si Supabase exige la confirmation du courriel, l’interface affiche un message explicite et ne crée aucune session locale.
5. Après confirmation, l’utilisateur revient à la connexion sur `/imports`.
6. Le backend FastAPI continue de résoudre l’organisation uniquement depuis `imt.profiles`. Un compte sans profil actif reçoit `403 no_organization_membership` sur les routes d’imports; aucun accès cross-organisation n’est créé par l’inscription.

## Limites de sécurité volontaires

- Le formulaire ne demande ni rôle, ni `organization_id`, ni sélection d’une organisation existante.
- Aucun rôle `admin`/`owner` n’est attribué par le navigateur.
- Aucune écriture directe dans `imt.profiles` ou `imt.organizations` n’est effectuée depuis le frontend.
- La clé `service_role` ne doit jamais être placée dans Vercel ni dans une variable `NEXT_PUBLIC_*`.
- Les métadonnées `user_metadata` ne sont jamais utilisées pour autoriser l’accès; seule `imt.profiles` compte.

## Validation administrative d’une demande

Après création du compte Auth et confirmation du courriel, un administrateur vérifie l’identité et le rattachement réel, puis provisionne manuellement ou via le backend `service_role` :

1. créer ou retrouver l’organisation dans `imt.organizations`;
2. insérer une ligne active dans `imt.profiles` avec le rôle métier minimal accordé (`viewer` ou `member` par défaut; `admin`/`owner` seulement sur décision explicite);
3. vérifier que l’utilisateur peut se connecter et lister uniquement les imports de son organisation;
4. vérifier qu’un utilisateur d’une autre organisation ne voit pas ces imports.

Exemple de contrôle SQL en lecture seule après provisionnement :

```sql
select p.user_id, p.organization_id, o.name, p.role, p.is_active
from imt.profiles p
join imt.organizations o on o.id = p.organization_id
where p.user_id = '<UUID_AUTH_UTILISATEUR>'
order by p.created_at;
```

N’exécutez jamais de création de profil depuis le navigateur. Le provisionnement doit passer par le SQL Editor/backend avec `service_role`, hors frontend.

## Paramètres Supabase à vérifier

Dans le projet IMT (`ugiklcufbucfrjwdvzof`) :

- **Authentication → Sign In / Providers → Email** : inscription publique activée si le parcours doit être ouvert (`disable_signup=false`).
- **Confirm email** : activé recommandé (`mailer_autoconfirm=false`); l’interface gère les deux réponses possibles.
- **Site URL** : `https://industrial-measurement-traceability.vercel.app`.
- **Redirect URLs** : ajouter `https://industrial-measurement-traceability.vercel.app/imports` et, pour les tests locaux, `http://localhost:3000/imports`.
- **Password requirements** : vérifier la longueur minimale; le frontend impose au moins 6 caractères pour rester compatible avec le défaut Supabase, mais une politique plus forte doit être définie côté projet.
- **Leaked password protection** : recommandée; l’audit du 2026-12-25 la signalait désactivée.
- **CAPTCHA / rate limits** : activer selon le trafic pour limiter l’abus d’inscription.

## Migrations

Aucune nouvelle migration n’est requise pour le parcours frontend. La migration `20261224221450_lockdown_profile_updates.sql` supprime `profiles_member_update` et révoque `UPDATE` sur `imt.profiles` pour `authenticated`; elle était déjà appliquée au projet le 2026-12-25. Le dépôt doit conserver ce nom et son test associé pour rester aligné avec l’historique appliqué.
