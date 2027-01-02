# Memberships et organisations IMT

## Autorité unique

`imt.profiles(user_id, organization_id, role, is_active, …)` est l'unique autorité pour les memberships et les rôles (`owner`, `admin`, `member`, `viewer`). Il n'existe pas de seconde table de membership. `user_metadata` n'est jamais une autorité de permission, et l'en-tête `X-Organization-Id` n'est jamais une preuve d'autorisation : le backend résout l'organisation depuis le profil serveur de l'utilisateur authentifié (JWT vérifié), avec `imt.current_org_ids()` / `imt.is_org_member(uuid)` et la RLS côté base.

## Tables du parcours (migration `20261228000001`, déjà en place)

- `imt.organization_approvers` — principaux de plateforme habilités à approuver les créations d'organisation.
- `imt.organization_requests` — demandes de création ; statuts `pending|approved|rejected|cancelled` ; un seul `pending` par demandeur (index unique partiel) ; `approved` ⟺ `organization_id` non nul (CHECK).
- `imt.membership_requests` — demandes d'adhésion ; mêmes statuts ; un seul `pending` par organisation + demandeur (index unique partiel) ; `relationship` ≤ 200 caractères.
- `imt.organization_invitations` — rôles `member|viewer` uniquement ; jeton stocké uniquement en SHA-256 ; expiration obligatoire ; statuts `pending|accepted|revoked|expired`.
- `imt.audit_events` — journal append-only (trigger interdisant UPDATE/DELETE).
- `imt.outbox_events` — file de notifications en application (`pending|processing|sent|failed`).

RLS est activée sur ces tables ; les rôles `anon`/`authenticated` n'ont aucun droit direct ; seul `service_role` (côté serveur uniquement, jamais exposé au frontend) peut lire/écrire.

## Règles de décision

- Une demande d'adhésion ne peut être décidée que par un `owner` ou un `admin` actif **de l'organisation concernée**.
- **Auto-décision interdite** : le demandeur ne peut ni approuver ni refuser sa propre demande (`403 self_approval_forbidden`), dans le dépôt mémoire comme dans le dépôt PostgreSQL. Cette comparaison normalise les identifiants en chaînes (les pilotes renvoient des objets UUID).
- L'approbation crée ou active le membership (`member`, actif) dans `imt.profiles` et inscrit l'audit + l'événement outbox dans la même transaction.
- Une demande déjà traitée ne peut pas être re-décidée (`409 request_not_pending`).
- Le rôle `owner` ne peut pas être attribué par invitation ni par simple mise à jour de membre ; il passe par le transfert de propriété explicite.

## Endpoints (`/api/v1/onboarding`)

| Endpoint | Accès |
|---|---|
| `GET /organizations` | Utilisateur authentifié (ses organisations actives) |
| `GET /organizations/search?q=` | Utilisateur authentifié ; ne renvoie que des informations publiques (id, nom) |
| `POST /organization-requests`, `GET /organization-requests/mine`, `POST /organization-requests/{id}/cancel` | Demandeur |
| `GET /organization-requests/pending`, `POST /organization-requests/{id}/decision` | Approbateurs de plateforme uniquement |
| `POST /membership-requests`, `GET /membership-requests/mine`, `POST /membership-requests/{id}/cancel` | Demandeur |
| `GET /membership-requests/pending?organization_id=` | `owner`/`admin` actif de cette organisation uniquement |
| `POST /membership-requests/{id}/decision` | `owner`/`admin` actif de l'organisation, jamais le demandeur lui-même |
| `GET /invitations/mine`, `POST /invitations/{token}/accept`, `POST /invitations`, `POST /invitations/{id}/revoke` | Destinataire (e-mail confirmé vérifié serveur) / administrateur émetteur |
| `GET /members`, `PATCH /members/{user_id}`, `POST /ownership-transfer`, `GET /audit` | Selon rôle dans l'organisation |

## Isolation

Un membre de l'organisation A ne peut ni voir les demandes privées de B, ni les décider, ni lire ses projets, ni modifier ses memberships : chaque lecture/écriture revérifie le profil actif dans l'organisation cible côté serveur. Le rôle `viewer` peut lire mais ne peut décider aucune demande ni modifier de membership.
