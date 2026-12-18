# Audit Supabase IMT — B4 (lecture seule)

Date de vérification : 2026-12-18. Cet inventaire a porté exclusivement sur les métadonnées de schéma et les rôles; aucune ligne de données métier n’a été lue, modifiée ou supprimée. Aucune migration n’a été appliquée.

## État du projet et portée de la connexion

- Projet demandé : `ugiklcufbucfrjwdvzof`, région `eu-north-1`.
- État déclaré par Supabase : `ACTIVE_HEALTHY`; moteur PostgreSQL 17, version rapportée `17.12.0.002`.
- L’accès au projet et aux catalogues a réussi par les outils Supabase gérés (MCP), en lecture seule.
- Cela ne prouve pas que le réseau PostgreSQL direct ou les identifiants de connexion directe sont réparés. Le précédent échec externe `SQLSTATE 28P01` reste un échec d’authentification distinct; aucune nouvelle connexion directe avec un secret n’a été tentée.

## Inventaire applicatif

Le schéma applicatif trouvé est **`imt_phase5`**, et non `public`. Les migrations Supabase enregistrées sont `20261216223738 / imt_phase5_initial_schema` et `20261216224110 / imt_phase5_rls_backend_only`.

| Table | Colonnes et types essentiels | Clés / contraintes importantes |
|---|---|---|
| `schema_migrations` | `version text`, `applied_at timestamptz` | PK `version` |
| `trace_streams` | `trace_id text`, `owner_id text`, `last_sequence bigint`, `last_event_hash text?`, pointeurs du dernier reçu et `created_at timestamptz` | PK `trace_id`; unique `(trace_id, owner_id)`; tête et pointeur de reçu cohérents |
| `measurement_index` | `source_id text`, `measurement_id text`, `trace_id text`, `owner_id text` | PK `(source_id, measurement_id)`; FK `(trace_id, owner_id)` vers `trace_streams`; identifiants non vides |
| `trace_events` | `event_id text`, `trace_id text`, `owner_id text`, `sequence bigint`, `event_type text`, `payload jsonb`, `occurred_at text`, `previous_event_hash text?`, `event_hash text` | PK `event_id`; unique `(trace_id, sequence)`; FK composite vers `trace_streams`; séquence non négative; formats de hash SHA-256 hexadécimal validés |
| `trace_receipts` | `receipt_id text`, `trace_id text`, `owner_id text`, `covered_sequence bigint`, `covered_event_hash text`, `receipt_version text`, `receipt_sha256 text`, `receipt_json jsonb`, `created_at timestamptz` | PK `receipt_id`; unique `(trace_id, owner_id, covered_sequence, receipt_sha256)`; FK composite vers `trace_streams`; ancrage et empreintes validés |

Les index observés correspondent aux clés primaires et contraintes uniques ci-dessus : `measurement_index_pk`, `schema_migrations_pkey`, `trace_events_pkey`, `trace_events_trace_sequence_unique`, `trace_receipts_pkey`, `trace_receipts_stream_sequence_digest_unique`, `trace_streams_pkey` et `trace_streams_trace_owner_unique`.

Aucune routine ni aucun déclencheur d’application n’a été trouvé dans `imt_phase5` lors de l’inventaire. Les extensions effectivement installées rapportées incluent `pgcrypto` 1.3, `uuid-ossp` 1.1, `supabase_vault` 0.3.2, `pg_stat_statements` 1.11 et `plpgsql` 1.0.

## Sécurité, RLS et privilèges observés

RLS est activé sur les cinq tables du schéma (`relrowsecurity = true`); `FORCE ROW LEVEL SECURITY` est désactivé. La vue des politiques `pg_policies` n’a renvoyé aucune policy pour `imt_phase5`. Les privilèges directs visibles dans `information_schema.table_privileges` concernaient le rôle `postgres`.

Vérification des privilèges effectifs sur `imt_phase5.trace_events` : `postgres` possède USAGE de schéma et les droits SELECT/INSERT; `anon`, `authenticated`, `service_role` et `authenticator` ne possèdent pas USAGE du schéma ni SELECT/INSERT sur cette table. Cette vérification est limitée aux opérations indiquées; elle ne remplace pas une revue complète de toutes les fonctions ou chemins d’accès du service.

Rôles applicatifs/usuels visibles : `anon`, `authenticated`, `authenticator`, `service_role`, `postgres` et les rôles internes Supabase. Aucun secret, hash d’authentification ou contenu Vault n’a été lu.

## Conséquences pour la préparation PostgreSQL

Le schéma Supabase existant est une structure de flux (`trace_streams`, `trace_events`, `trace_receipts`, index de mesures), avec `owner_id`, des colonnes JSONB et RLS. Le stockage SQLite B3 local contient un autre modèle (requêtes, mesures normalisées, exécutions, reçus et idempotence). Une migration ne peut donc pas être déduite par simple renommage de tables : la correspondance, les règles d’identité/propriété, les politiques d’accès, l’idempotence et la représentation des horodatages doivent être validées explicitement.

B4 ne crée ni n’applique de migration PostgreSQL et n’écrit pas dans Supabase. Avant une connexion directe ou toute migration ultérieure, il faudra obtenir/rétablir un mode d’authentification sécurisé sans publier de secret dans le chat, vérifier les droits avec le rôle d’exécution prévu, valider le schéma cible et définir une procédure de sauvegarde/retour arrière.
