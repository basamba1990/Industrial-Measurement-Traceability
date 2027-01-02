# Onboarding utilisateur IMT

## Principe

L'inscription au compte IMT (Supabase Auth) et l'adhésion à une organisation sont deux étapes distinctes. Aucun rôle ni accès organisationnel n'est attribué automatiquement à l'inscription.

## Parcours

1. **Inscription unique** — page `/register` : prénom/nom complet, adresse e-mail, mot de passe et confirmation (validation locale + messages d'erreur, protection contre les doubles soumissions via l'état `busy`). La vérification e-mail suit la configuration Supabase Auth existante ; tant qu'elle n'est pas confirmée, la connexion est refusée par le backend d'authentification.
2. **Première connexion** — page `/onboarding` : « Bienvenue sur IMT. Pour commencer, rejoignez une organisation ou acceptez une invitation. » Trois actions sont proposées : rejoindre une organisation, accepter une invitation, demander la création d'une organisation. Les demandes déjà soumises sont affichées ; le backend refuse une seconde demande en attente identique (409).
3. **Recherche d'organisation** — page `/organizations/join` : seuls le nom et l'identifiant (et, selon le backend, les informations publiques déjà exposées) sont affichés. Aucune donnée interne, aucun membre privé, aucun projet privé n'est exposé.
4. **Demande d'adhésion** — `POST /api/v1/onboarding/membership-requests` avec organisation, motif (`message`/`relationship`) ; statut initial `pending` dans `imt.membership_requests`.
5. **Suivi** — page `/my-requests` : organisation, type de demande, dates, statut dérivé du backend (En attente / Approuvée / Refusée / Annulée), motif de refus éventuel, annulation possible tant que la demande est en attente.
6. **Décision** — page `/admin/membership-requests` (administrateurs de l'organisation uniquement) : approuver ou refuser. Le backend vérifie le rôle, l'état de la demande et interdit l'auto-décision (`self_approval_forbidden`). L'approbation crée ou active le membership dans `imt.profiles` (rôle `member`) dans la même transaction que l'audit.
7. **Invitations** — page `/invitations` : l'utilisateur connecté avec son compte existant accepte une invitation par jeton ; le backend vérifie l'e-mail confirmé (jamais un champ client), l'expiration et l'usage unique. Le rôle reçu ne peut pas être modifié par l'invité.
8. **Demande de création d'organisation** — page `/organizations/request` : demande soumise aux approbateurs de plateforme (`imt.organization_approvers`). Aucun owner n'est créé automatiquement ; le statut `owner` n'est attribué qu'après approbation explicite par un approbateur habilité.
9. **Espace personnel** — page `/my-workspace` : identité, organisations et rôles, demandes en attente, invitations reçues, activités récentes autorisées. Sans organisation, le message « Votre compte IMT est actif, mais vous n'appartenez pas encore à une organisation… » est affiché ; avec une demande en attente, « Votre demande d'adhésion est en cours d'examen… ». Aucun accès organisationnel n'est accordé avant décision.

## Notifications

Les événements sont inscrits dans `imt.outbox_events` (demande créée, approuvée, refusée, invitation créée) et dans `imt.audit_events`. **L'envoi d'e-mail n'est pas configuré** dans cet environnement : la notification est disponible dans l'application, mais aucun e-mail n'est envoyé — ne jamais annoncer un envoi sans preuve.

## Limites

- Staging Supabase réel non exécuté : le parcours est prouvé sur repository mémoire, sur PostgreSQL local (script `scripts/validate_onboarding_migration_local.py`) et en CI.
- La page `/register` conserve un champ « organisation demandée » en nom libre historique : il ne crée ni demande ni membership ; l'adhésion réelle passe par les pages ci-dessus.
