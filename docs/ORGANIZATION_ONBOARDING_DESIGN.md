# Conception — onboarding des organisations et gestion des utilisateurs

**Date :** 2026-12-28
**Base examinée :** `main` à `aa049813b75af579579bf13b32b548a059384b18`
**Branche de travail :** `feat/imt-organization-onboarding`
**Statut :** proposition Phase 2A; aucun schéma ni endpoint décrit ici n’est encore implémenté.

## Principes

1. Supabase Auth demeure la source d’identité; `imt.profiles` demeure la seule source d’autorité des memberships, rôles et états actifs.
2. Les demandes d’organisation, demandes d’adhésion, invitations et événements d’audit sont des workflows liés à `imt.organizations` ou à une identité, pas de nouvelles tables de membership.
3. Tous les droits sont déterminés côté serveur à partir du token vérifié et du profil exact utilisateur/organisation. Aucune valeur de rôle, statut, `organization_id` de payload ou `user_metadata` n’accorde de permission.
4. Les mutations d’administration, leur événement d’audit et les changements de profil sont atomiques dans PostgreSQL. Les emails sont envoyés après commit via une outbox.
5. Les opérations de création globale d’organisation sont distinctes des opérations d’administration d’un tenant existant.

## Modèle de données proposé

Les noms sont indicatifs; Phase 2B devra les confronter aux contraintes et politiques réellement appliquées.

### `imt.organization_requests`

Demande de création d’une institution, indépendante de `imt.organizations` jusqu’à approbation. Champs suggérés : UUID, demandeur Auth, nom officiel, nom court, type, pays, ville, adresse facultative, domaine d’activité, site web facultatif, email institutionnel, nom/fonction du demandeur, statut, dates de création/mise à jour/décision, décideur, motif de refus non sensible, et organisation créée si approuvée.

La transition `pending → approved` crée l’organisation et le premier profil `owner` dans la même transaction que l’événement d’audit. Une demande rejetée ou annulée ne crée aucun tenant. Les approbateurs doivent être déterminés par une politique de plateforme explicite, externe aux rôles `owner/admin/member/viewer` d’un tenant.

### `imt.membership_requests`

Demande d’un utilisateur authentifié pour rejoindre une organisation existante : organisation, demandeur, relation professionnelle, statut, date et décision, décideur et motif non sensible. Index unique partiel sur `(organization_id, requester_user_id)` pour les demandes `pending`. L’approbation insère ou réactive le profil exact dans `imt.profiles`; elle ne prend jamais un rôle du demandeur. Le rôle attribué provient d’une politique serveur (par défaut `member`) et d’une décision d’un approbateur autorisé.

### `imt.organization_invitations`

Invitation tenant-scoped : organisation, email normalisé, rôle proposé dans un enum allow-list sans `owner` par invitation ordinaire, hash du token, expiration obligatoire, état (pending/accepted/declined/revoked/expired), créateur, dates, destinataire Auth lors de l’acceptation. Contrainte ou mécanisme de verrouillage empêchant la consommation multiple. Le token brut n’est rendu qu’une fois dans le lien envoyé et n’est jamais stocké.

L’acceptation requiert une session authentifiée, une adresse Auth vérifiée correspondant à l’email invité, une invitation non expirée et non révoquée, puis insertion/activation du profil et consommation du token dans une seule transaction. Le transfert de rôle `owner` ne passe pas par ce flux.

### `imt.audit_events`

Journal append-only : ID, organisation nullable pour les décisions globales, acteur, action, cible typée/ID, date UTC, résultat, métadonnées filtrées non sensibles, identifiant de corrélation. Pas de token, mot de passe ou contenu confidentiel. Les rôles applicatifs ordinaires ne peuvent ni modifier ni supprimer ces entrées. Les écritures se font dans la même transaction que la décision observée.

### `imt.outbox_events`

Outbox transactionnelle minimale pour notifications d’invitation et de décision. Contient un type d’événement et une charge utile strictement filtrée, jamais de token brut. Un worker configuré envoie le courriel après commit et marque le traitement. Si aucun fournisseur fiable n’est configuré, les endpoints d’invitation ne doivent pas prétendre qu’un email a été envoyé.

## Permissions proposées

| Action | Owner | Admin | Member | Viewer |
|---|---:|---:|---:|---:|
| Lire les données et les membres de son organisation | Oui | Oui | Oui | Oui |
| Créer/mettre à jour des données métier | Oui | Oui | Selon règles métier | Non |
| Inviter un member/viewer | Oui | Oui | Non | Non |
| Approuver une demande d’adhésion | Oui | Oui | Non | Non |
| Modifier rôles member/viewer | Oui | Oui, sans pouvoir attribuer owner | Non | Non |
| Désactiver/réactiver un membre non-owner | Oui | Oui, selon garde-fous | Non | Non |
| Attribuer ou transférer owner | Flux distinct | Non | Non | Non |
| Supprimer/désactiver le dernier owner | Interdit | Interdit | Interdit | Interdit |

La matrice doit être validée par le propriétaire du produit avant Phase 2B; chaque endpoint exige une permission explicite, pas seulement un rôle présent.

## API proposée

Toutes les routes tenantées requièrent Bearer JWT valide et profil actif de l’organisation demandée. L’organisation du header est un sélecteur validé, jamais un justificatif d’accès.

- `POST /api/v1/organization-requests`, `GET /api/v1/organization-requests/me`, `POST /api/v1/organization-requests/{id}/cancel`
- Routes de revue globale des demandes d’organisation, accessibles uniquement aux approbateurs de plateforme définis par une politique explicite.
- `GET /api/v1/organizations`, `GET /api/v1/organizations/{id}` pour les organisations consultables/demandables, sans exposition d’informations privées non nécessaires.
- `POST /api/v1/organizations/{id}/membership-requests`, `GET /api/v1/membership-requests/me`, annulation d’une demande en attente.
- Routes tenant-scoped pour lister et décider les demandes d’adhésion, soumises à permission d’administration.
- Routes d’invitation tenant-scoped : créer, lister, révoquer, accepter et refuser; l’acceptation est liée à la session et à l’email vérifié.
- Routes `/api/v1/organizations/{id}/members` pour lister et gérer les profils, sans endpoint générique permettant au client de choisir n’importe quel rôle.
- Route dédiée de transfert de propriété avec confirmation explicite et mécanisme de prévention des courses.
- `GET /api/v1/organizations/{id}/audit-events` avec pagination et filtrage borné.

Toutes les mutations doivent valider le corps, limiter les taux des endpoints publics/authentifiés sensibles et retourner des erreurs qui ne révèlent pas l’existence d’un email ou d’une ressource hors tenant.

## Interface

Pages proposées selon les conventions Next.js App Router existantes : `/organizations`, `/organizations/request`, `/organizations/join`, `/organizations/invitations`, `/settings/members`, `/settings/audit`, et une zone d’administration de plateforme pour les demandes de création. États de chargement, erreurs, confirmations d’action, navigation clavier, tableaux accessibles et pagination sont requis. Les permissions d’interface ne sont qu’un confort; le backend reste l’autorité.

## Séquençage de réalisation

- **2A — Audit/conception :** ce document, audit de l’existant et décision sur la gouvernance des demandes de création.
- **2B — Schéma/API :** migration additive en staging, fonctions transactionnelles, dépendances/outbox, endpoints et contexte d’autorisation partagé.
- **2C — Sécurité/tests backend :** tests d’intégration PostgreSQL/Supabase, RLS/grants, concurrence et accès directs.
- **2D — Frontend :** interfaces et états de session tenantée; aucun secret privilégié dans le bundle client.
- **2E — Intégration/docs :** contrats API, tests E2E avec comptes de test, rapports réels et décision de déploiement.
