# IMT P1 — Intégration cloud réelle : résultats vérifiés (2026-12-23)

Projet Supabase exclusif : `ugiklcufbucfrjwdvzof` (région `eu-north-1`).
Branche : `feat/supabase-p1-foundation`. Aucun déploiement public effectué.

## Objets cloud vérifiés en direct

- Huit tables dans le schéma `imt` : `organizations`, `profiles`, `imports`,
  `import_records`, `anomalies`, `trace_events`, `trace_receipts`,
  `idempotency_records`.
- RLS activée sur les huit tables (vérifié par `pg_class.relrowsecurity`).
- 31 politiques au total (`imt` + Storage), toutes réservées au rôle
  `authenticated` côté utilisateur ; le backend utilise une connexion
  privilégiée serveur (modèle `service_role` du dépôt) tout en filtrant
  chaque requête par organisation résolue côté serveur.
- Fonctions `imt.current_org_ids()`, `imt.is_org_member(uuid)`,
  `imt.set_updated_at()` présentes.
- Bucket privé `imt-imports` (`public = false`) avec les quatre politiques
  Storage (select/insert/update/delete) limitées au premier segment du
  chemin = organisation active de l'utilisateur.

## Test de bout en bout réel (données synthétiques uniquement)

Chaîne exécutée : JWT Supabase réel → `SupabaseTokenVerifier`
(`GET /auth/v1/user`) → résolution d'organisation depuis `imt.profiles` →
moteur CSV P0 inchangé → `SupabaseIMTRepository` → PostgreSQL via le
pooler Supabase (mode transaction, port 6543).

Résultats observés :

- Import A : HTTP 201, `COMPLETED` / `PASS`, 2 lignes acceptées,
  `report_sha256` de 64 caractères, `trace_id` émis par le moteur P0.
- Idempotence : rejeu avec la même clé et le même contenu → même
  `import_id`, aucun doublon.
- Import B : HTTP 201 dans l'organisation B.
- Relectures API : détail, enregistrements (2), anomalies (1 pour A),
  rapport JSON (2 acceptées) — tous HTTP 200 pour le propriétaire.
- Vérification : `POST /verify` → `VERIFIED`, chaîne d'événements valide,
  2 événements (aller-retour PostgreSQL inclus).
- Rapport vérifié indépendamment : `CsvIngestionService.verify_report`
  → `valid = true`.
- Persistance après redémarrage : nouvelle instance d'application et
  nouvelle connexion → import relu en HTTP 200, vérification toujours
  `VERIFIED`, rapport toujours valide.
- Preuve SQL indépendante (requête directe sur `imt.imports`) :
  enregistrements, anomalies, événements, reçu `verifiable = true` et
  enregistrement d'idempotence `COMPLETED` présents en base.

## Isolation A/B

- A lit ses imports ; B lit les siens.
- A sur un import de B → HTTP 404 ; B sur un import de A → HTTP 404
  (détail et rapport), sans fuite d'information.
- Sans jeton → HTTP 401.
- Storage (tests REST avec JWT réels, cf. historique de session) :
  upload/download de son propre fichier OK ; fichier de l'autre
  organisation illisible (404) ; upload dans l'organisation d'autrui
  refusé (403 RLS) ; accès anonyme refusé ; bucket toujours privé.

## Correctifs apportés pendant l'E2E

1. `SupabaseTokenVerifier` : validation JWT réelle via Supabase Auth
   (`GET /auth/v1/user`, clé publishable), rejet des rôles non
   `authenticated` (un `service_role` présenté par un client est refusé).
2. `make_storage_uploader` : téléversement serveur du CSV source vers le
   bucket privé (clé `service_role` uniquement côté serveur, jamais dans
   le navigateur).
3. Dépôt PostgreSQL : conservation de l'`event_id` du noyau dans
   `payload_json` (clé réservée) — la table n'a pas de colonne dédiée et
   l'identifiant est couvert par le hash d'événement ; la vérification de
   chaîne reste exacte après persistance.
4. Dépôt PostgreSQL : `prepare_threshold=None` pour psycopg — le pooler
   Supabase en mode transaction ne conserve pas les prepared statements
   entre transactions (`DuplicatePreparedStatement` sinon).

## Frontend

- Client typé `frontend/src/lib/imt-api.ts` : session Supabase Auth par
  mot de passe (clé publishable publique uniquement), appels FastAPI,
  erreurs traduites en messages explicites (401, 403, 404, réseau,
  configuration absente).
- Page `/imports` : connexion, liste des imports de l'organisation,
  détail, anomalies, vérification de chaîne, déconnexion.
- Aucune clé secrète dans le navigateur ; aucune écriture directe du
  frontend vers les tables `imt` (le schéma `imt` n'est d'ailleurs pas
  exposé par PostgREST : seuls `public, graphql_public` le sont).
- Activation : définir `NEXT_PUBLIC_SUPABASE_URL`,
  `NEXT_PUBLIC_SUPABASE_ANON_KEY` (publishable) et
  `NEXT_PUBLIC_IMT_API_URL` (backend FastAPI déployé).

## Blocages précis restants

- **Connexion PostgreSQL durable du backend** : l'E2E a utilisé un rôle
  temporaire créé puis supprimé immédiatement (accès limité au schéma
  `imt`). Pour un déploiement réel, le backend doit recevoir son secret
  serveur via un gestionnaire de secrets (DSN pooler ou connexion
  `service_role`), jamais via la conversation ni le frontend.
- **Téléversement Storage automatique** : le code est prêt
  (`make_storage_uploader`) mais exige la clé `service_role` côté serveur.
- **Déploiement public** : non effectué, conformément à la demande —
  à lancer uniquement après fourniture des secrets serveur ci-dessus et
  vérification finale.

## Tests

- Python : 142 tests, OK (4 ignorés préexistants).
- Frontend : `tsc --noEmit` propre ; Vitest 12/12.
- Cloud : E2E réel décrit ci-dessus (JWT, PostgreSQL, idempotence,
  isolation A/B, persistance après redémarrage, Storage).

Limite inchangée : les empreintes SHA-256 prouvent l'intégrité du contenu
stocké ; ce ne sont ni des signatures cryptographiques ni un ancrage
externe, et elles ne rendent pas les preuves immuables.
