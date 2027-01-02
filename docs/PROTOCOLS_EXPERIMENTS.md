# Protocoles et expérimentations IMT

La chaîne fonctionnelle couverte est la suivante :

**Organisation → Projet → Protocole (versionné, immuable) → Expérimentation → Schéma scientifique (versionné, immuable) → Import de jeu de données.**

Elle s’appuie sur l’architecture existante : les schémas scientifiques de la PR #18, le hardening de la branche `feat/imt-scientific-schemas-hardening`, les rôles existants, l’isolation par organisation résolue côté serveur, l’idempotence par `content_hash`, les reçus SHA-256 et la vérification `/verify`. Aucun noyau parallèle n’est introduit et aucune fonctionnalité existante n’est supprimée. Les imports historiques, sans protocole ni expérimentation, restent valides.

## Modèle de données

La migration additive `supabase/migrations/20270102000001_imt_protocols_experiments.sql` crée deux tables et étend `imt.imports`. Elle ne modifie aucune migration historique.

`imt.protocols` décrit une définition de protocole versionnée pour un projet. Chaque ligne est une version immuable identifiée par `(organization_id, project_id, code, version)` : le code suit `^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$`, la version suit `X.Y.Z`, le titre fait 1 à 200 caractères, la description au plus 2000 caractères, le contrat est fixé à `imt-protocol.v1`, le contenu `protocol_json` est un objet JSON borné à 1 Mio et son empreinte `protocol_sha256` est le SHA-256 canonique trié de ce contenu. Le statut vaut `draft`, `active`, `suspended`, `completed` ou `closed`. Un trigger `reject_protocol_mutation()` rejette tout `UPDATE` ou `DELETE` avec SQLSTATE 55000 : changer le contenu exige une nouvelle version.

`imt.experiments` décrit une expérimentation qui exécute exactement une version de protocole d’un projet, et qui peut être liée à exactement une version de schéma scientifique du même projet. Le `project_id` est stocké directement afin que les clés étrangères composites puissent garantir l’appartenance du protocole et du schéma au projet de l’expérimentation. Le code est unique par `(organization_id, project_id, code)`, le titre fait 1 à 200 caractères, le statut vaut `planned`, `running`, `completed`, `suspended` ou `cancelled`, et `ended_on` ne peut précéder `started_on`. Le lien scientifique est tout-ou-rien : soit les trois colonnes (identifiant, version, empreinte) sont `NULL`, soit les trois sont renseignées. Un trigger `reject_experiment_relink()` empêche de repointer le projet, le protocole ou le schéma après création (55000).

`imt.imports` gagne deux colonnes facultatives, `experiment_id` et `protocol_id`. Un `CHECK` impose qu’elles soient toutes les deux `NULL` (import historique ou générique) ou toutes les deux renseignées. Lorsqu’une expérimentation est liée, un second `CHECK` impose un lien scientifique complet sur l’import : sans cela, les colonnes `NULL` contourneraient tous les contrôles de schéma. La provenance expérimentation/protocole d’un import est immuable après création (trigger 55000).

## Relations et contraintes SQL vérifiées

Les clés étrangères composites portent l’organisation et le projet, ce qui rend les références croisées impossibles au niveau de la base elle-même, et pas seulement dans le code applicatif :

- `protocols(project_id, organization_id)` → `monitoring_projects(id, organization_id)` ;
- `experiments(project_id, organization_id)` → `monitoring_projects(id, organization_id)` ;
- `experiments(protocol_id, organization_id, project_id, protocol_version)` → `protocols(id, organization_id, project_id, version)` ;
- `experiments(scientific_schema_id, organization_id, project_id, scientific_schema_version, scientific_schema_sha256)` → `scientific_dataset_schemas(id, organization_id, project_id, version, schema_sha256)` ;
- `imports(experiment_id, organization_id, protocol_id)` → `experiments(id, organization_id, protocol_id)`.

Le point délicat est le comportement `MATCH SIMPLE` de PostgreSQL : si l’une des colonnes d’une clé étrangère composite est `NULL`, le contrôle est entièrement ignoré. Chaque référence nullable est donc accompagnée d’un `CHECK` tout-ou-rien. Pour les imports, une clé étrangère pure vers le schéma de l’expérimentation ne peut pas exprimer la règle « si l’expérimentation a un schéma, l’import doit porter exactement le même » : une expérimentation sans schéma a des colonnes `NULL`, distinctes dans un index unique, donc non référencables. Cette règle est donc portée par le trigger `enforce_import_experiment_schema()`, qui lève SQLSTATE 23503 lorsque le schéma de l’import diffère de celui de son expérimentation. Ce comportement a été prouvé sur PostgreSQL 16 réel avant l’écriture de la migration finale, puis vérifié par le script d’acceptation.

Le script `scripts/validate_protocols_migration_local.py` applique les dix migrations dans l’ordre sur une base jetable, simule `auth.users`/`auth.uid()` et deux organisations, puis vérifie notamment : la préservation des imports historiques ; le rejet d’un protocole étranger (23503) ; le rejet d’une expérimentation d’un autre projet (23503) ; les liens partiels rejetés (23514) ; le contournement par `NULL` scientifiques rejeté par le trigger (23503) ; un mauvais schéma, une mauvaise version de protocole ou un mauvais projet (23503) ; un schéma d’un autre projet (23503) ; le doublon de version de protocole (23505) ; l’immutabilité des protocoles, des bindings d’expérimentation et de la provenance des imports (55000) ; et l’isolation RLS entre organisations. Toutes les fonctions ont un `search_path` fixé à `imt, pg_temp`. Les nouvelles tables activent la RLS avec une policy de lecture pour les membres de l’organisation, accordent `SELECT` à `authenticated`, les écritures au seul `service_role` du backend et révoquent tout accès à `anon` ; aucune écriture directe `authenticated` n’est ajoutée.

## API

L’organisation est toujours résolue côté serveur depuis le profil ; les rôles existants sont réutilisés, sans nouveau rôle : la lecture est ouverte aux membres, la création exige `require_write` (un `viewer` reçoit 403). Les erreurs sont explicites et les réponses cross-tenant sont uniformément 404, sans fuite d’existence.

| Endpoint | Description |
| --- | --- |
| `POST /api/v1/protocols` | Crée une version de protocole immuable. Corps : `project_id`, `code`, `version`, `title`, `description?`, `status?`, `protocol` (objet). Réponses : 201, 404 `monitoring_project_not_found`, 409 `protocol_version_exists`, 422 `invalid_protocol`. |
| `GET /api/v1/protocols?project_id=` | Liste les versions du projet, triées par code puis version. |
| `GET /api/v1/protocols/{protocol_id}` | Consulte une version ; 404 `protocol_not_found` hors organisation. |
| `POST /api/v1/experiments` | Crée une expérimentation. Corps : `project_id`, `protocol_id`, `code`, `title`, `status?`, `started_on?`, `ended_on?`, `scientific_schema_id?`. La version de protocole et le schéma sont résolus depuis les lignes stockées, jamais crus depuis le client. Réponses : 201, 404 `monitoring_project_not_found` / `protocol_not_found` / `scientific_schema_not_found`, 409 `experiment_code_exists`, 422 `experiment_protocol_mismatch` / `experiment_schema_mismatch` / `invalid_experiment`. |
| `GET /api/v1/experiments?project_id=` | Liste les expérimentations du projet. |
| `GET /api/v1/experiments/{experiment_id}` | Consulte une expérimentation ; 404 `experiment_not_found` hors organisation. |

L’empreinte d’un protocole est calculée par le backend avec le même hachage canonique que les schémas (`sha256_v1_hex`). Les réponses exposent les identifiants, versions et empreintes, jamais de validation scientifique.

## Imports liés, reçu et vérification

`POST /api/v1/imports` accepte en plus `experiment_id` et `protocol_id`, en JSON comme en multipart, avec la même règle tout-ou-rien (422 `experiment_link_required`). Le backend retrouve alors l’organisation, le projet exact, le protocole exact et sa version, l’expérimentation, puis le schéma, sa version et son empreinte. Si l’expérimentation est liée à un schéma, l’import doit porter exactement ce schéma et ce projet (422 `experiment_schema_mismatch`) ; le protocole fourni doit être celui de l’expérimentation (422 `experiment_protocol_mismatch`). Si l’expérimentation n’a pas de schéma, le lien scientifique propre de l’import, déjà contrôlé par les FK existantes, vaut. Sans lien expérimentation, le comportement antérieur est inchangé.

L’empreinte d’idempotence `content_hash` inclut désormais, en plus du contenu et du lien scientifique, l’identifiant d’expérimentation, l’identifiant de protocole, sa version et son empreinte : rejouer la même clé avec une autre expérimentation est un conflit 409, pas une réutilisation silencieuse. Le reçu (`receipt_json`, payload de hachage du reçu et réponse de création) porte les références `experiment` et `protocol` complètes uniquement lorsqu’elles existent, de sorte que les anciens reçus restent vérifiables à l’identique. La réponse de vérification gagne `protocol_reference_valid` et `experiment_reference_valid`, vrais par défaut sans lien, et inclus dans le `valid` global : un import lié ne peut être `VERIFIED` que si sa chaîne organisation → projet → protocole → expérimentation → schéma est cohérente avec les lignes stockées.

## Frontend

La page d’imports permet de sélectionner le projet, puis une version de protocole (avec son empreinte), puis une expérimentation ; sélectionner une expérimentation pré-remplit le schéma qui lui est lié. La création de versions de protocole et d’expérimentations est exposée dans la même page, avec les messages d’erreur du backend traduits côté client. Le détail d’un import affiche la chaîne de provenance (projet, schéma et version/empreinte, expérimentation, protocole) et le résultat de vérification inclut les références protocole et expérimentation. Aucun libellé ne présente une conformité structurelle comme une validation scientifique.

## Limites de validation

La conformité structurelle d’un protocole ou d’un schéma ne démontre pas sa validité scientifique : le système garantit l’identité, la version, l’appartenance au projet et l’intégrité des contenus stockés, pas la pertinence du protocole expérimental ni la qualité des mesures. Les empreintes SHA-256 sont des contrôles d’intégrité, pas des signatures. Les tests backend et frontend utilisent le repository mémoire et des mocks HTTP : ils ne valent pas test Supabase réel. Les contraintes critiques ont en revanche été exécutées sur PostgreSQL 16 réel, en local et en mode TCP de CI, via les deux scripts de validation. Aucune migration n’a été appliquée à un environnement hébergé et l’état staging n’a pas été exécuté faute d’accès : la migration reste à appliquer et à vérifier sur un staging Supabase dédié avant toute promotion.
