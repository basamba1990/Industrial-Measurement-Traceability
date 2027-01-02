# Tests d'acceptation — onboarding et adhésion

> Les résultats ci-dessous sont ceux réellement obtenus pendant l'exécution de cette tâche. Le staging Supabase réel n'a pas été exécuté (aucun accès dans cet environnement) : l'intégration Supabase est donc déclarée **NON TESTÉE**, jamais validée.

## F1 — Authentification

| Cas | Preuve | Résultat |
|---|---|---|
| Inscription valide | Page `/register` (Supabase Auth `signUpWithPassword`), validation des champs, confirmation, protection double soumission | Implémenté ; testé en CI côté frontend (helpers) |
| E-mail déjà utilisé | Message `user_already_exists` traduit côté client | Implémenté |
| Mot de passe invalide | Longueur minimale + message `weak_password` | Implémenté |
| Vérification e-mail | Selon configuration Supabase existante ; connexion refusée tant que non confirmée | Implémenté (config dépendante) |
| Connexion / déconnexion / session expirée | `signInWithPassword`, `signOut`, `restoreSession` avec rafraîchissement | Implémenté ; tests frontend existants |

## F2 — Adhésion

| Cas | Preuve | Résultat |
|---|---|---|
| Demande valide | `test_join_decision_is_admin_scoped_and_defaults_to_member`, script PG | OK |
| Demande en double | Index unique partiel + `409 pending_request_exists` (mémoire, PG, script PG) | OK |
| Organisation inconnue | `404 not_found` (les deux dépôts) | OK |
| Organisation inactive / membre inactif | `authorize` exige un profil actif (`403 organization_access_denied`) | OK |
| Approbation autorisée | Admin/owner de l'organisation → profil `member` créé | OK |
| Approbation non autorisée | Membre/viewer/non-membre → `403` (tests ajoutés) | OK |
| Refus | `decide_join(..., approve=False)` → `rejected` + audit | OK |
| Demande déjà traitée | `409 request_not_pending` | OK |
| Utilisateur sans membership | `list_membership_requests` hors périmètre → `403` | OK |
| Utilisateur déjà membre | `409 already_member` (mémoire + PG, prouvé par le script) | OK |
| Auto-approbation | `403 self_approval_forbidden` — tests mémoire ajoutés + script PG réel | OK (nouveau dans cette tâche) |
| Liste des demandes en attente (admin) | Nouvel endpoint `GET /membership-requests/pending` + tests HTTP | OK (nouveau dans cette tâche) |

## F3 — Invitations

| Cas | Preuve | Résultat |
|---|---|---|
| Invitation valide | `test_invitation_token_is_only_returned_once_hashed_at_rest_and_one_use` | OK |
| Mauvais e-mail | `403 invitation_email_mismatch` ; l'e-mail provient du jeton vérifié, jamais du client | OK |
| Token invalide / expiré / déjà utilisé | `404 invitation_unavailable`, test d'expiration existant, script PG (usage unique) | OK |
| Acceptation / refus | Acceptation crée le profil au rôle proposé ; révocation par l'émetteur | OK |

## F4 — Isolation organisationnelle

- Deux organisations A et B : un admin de B ne peut ni lister ni décider les demandes de A (`403`) — test mémoire ajouté + script PG (décision cross-tenant refusée).
- Rôle `viewer` : lecture seule ; toute décision d'adhésion → `403` (test ajouté).
- Les tests d'isolation préexistants (`test_supabase_p1`) restent verts dans la suite complète.

## F5 — Frontend

- Nouveaux tests `frontend/src/lib/onboarding.test.ts` (3 tests : liste pending admin, création de demande avec motif, acceptation d'invitation) — verts.
- Pages ajoutées : `/onboarding`, `/my-requests`, `/admin/membership-requests`, `/invitations`, `/my-workspace` ; typage `tsc --noEmit` OK.
- Suite frontend complète : **51/51 tests OK**.

## F6 — Persistance PostgreSQL réelle

Script `scripts/validate_onboarding_migration_local.py` (base jetable, les 10 migrations appliquées, PostgreSQL 16 local) — **PASS** :

- demande de création d'organisation → approbation plateforme → profil `owner` créé ;
- demande d'adhésion → doublon rejeté → décision cross-tenant refusée → approbation → profil `member` dans `imt.profiles` ;
- auto-approbation refusée (`self_approval_forbidden`) ;
- invitation : jeton uniquement haché en base, acceptation unique ;
- audit + outbox persistés (événements `membership_request.created`, `membership_request.approved`, `invitation.created`) ;
- relecture complète par une **nouvelle instance du dépôt** (nouvelles connexions) : organisations, demandes, memberships, invitations et décisions toujours présents.

Ce script est également rejoué par le job CI `postgres-migrations` après ajout de son étape au workflow.

## Suites exécutées

| Suite | Commande | Résultat |
|---|---|---|
| Onboarding (mémoire + PG simulé) | `python -m unittest tests.test_onboarding tests.test_onboarding_postgres_service tests.test_postgres_onboarding_repository` | 28/28 OK |
| Preuve PG réelle | `python3 scripts/validate_onboarding_migration_local.py` (TCP local) | PASS |
| Non-régression PG | `validate_scientific_schema_migration_local.py`, `validate_protocols_migration_local.py` | PASS ×2 |
| Backend complet | `python -m unittest discover -s tests` | voir rapport final |
| Frontend | `pnpm test` + `tsc --noEmit` | 51/51 OK |

## Non testé

- **Staging Supabase réel** : inscription réelle, confirmation e-mail réelle, envoi d'e-mail — non exécutés faute d'accès. Décision C : **NON TESTÉE**.
- Captures d'écran des interfaces : non produites dans cet environnement (pas de navigateur connecté) ; les pages sont couvertes par les tests de helpers et le typage.
