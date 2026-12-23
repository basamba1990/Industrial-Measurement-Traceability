# B4 — Contrats de stockage, préparation PostgreSQL et sauvegarde SQLite

## Abstraction et règles métier

`interfaces/contracts.py` expose les protocoles `MeasurementRepository`, `TraceEventRepository`, `ExecutionRepository`, `ReceiptRepository` et `IdempotencyRepository`. `SQLiteStore` B3 implémente ces contrats tout en conservant ses transactions existantes; `IMTService` demeure l’unique orchestration des règles de validation, de transformation, d’idempotence, de récupération et de preuve. Les adaptateurs ne doivent pas recopier ces règles.

`storage/postgres.py` fournit une frontière DB-API injectée, sans import ni dépendance psycopg, et expose commit/rollback ainsi que les bindings des cinq dépôts. Elle n’ouvre une connexion qu’à l’appel explicite de `connection()` ou `transaction()`. Par défaut, sa construction échoue avec `PostgresTargetNotValidated` avant toute connexion. Elle exige aussi une fabrique DB-API, un identifiant de schéma simple et les cinq implémentations de dépôt fournis par l’application intégratrice. Le booléen de validation est un garde-fou d’intégration, pas une vérification autonome de schéma. Aucun DDL, migration, accès Supabase ou tentative réseau n’est fourni ici. Le schéma `imt_phase5` observé n’est pas considéré comme cible approuvée.

## Mapping logique SQLite → PostgreSQL à valider

Ce mapping est une proposition de compatibilité, non une migration. Les types et noms physiques doivent être comparés au schéma cible approuvé avant d’injecter les dépôts PostgreSQL.

| Contrat logique | Table B3 SQLite | Mapping PostgreSQL candidat |
|---|---|---|
| MeasurementRepository | `measurements` | conserver `trace_id`, `source_id`, `measurement_id`; convertir `raw_json` et `normalized_json` de texte JSON en `jsonb` si le schéma le permet; `created_at` en `timestamptz` |
| TraceEventRepository | `trace_events` | conserver unicité `(trace_id, sequence)`, ordre de séquence, `previous_event_hash` et `event_hash`; `payload_json` → `jsonb`; `occurred_at` → `timestamptz` |
| ExecutionRepository | `executions` | mêmes identifiants et états, `payload_json` → `jsonb`, `created_at` → `timestamptz`; préserver la FK vers la requête |
| ReceiptRepository | `receipts` | `payload_json` → `jsonb`, hash SHA-256 et tête d’événements en texte hexadécimal, date en `timestamptz`; préserver les FKs |
| IdempotencyRepository | `idempotency_records`, avec `execution_requests` | unicité globale de `idempotency_key`, `content_hash` et états; JSON → `jsonb`; horodatages → `timestamptz`; réservation atomique protégée par contrainte unique et transaction |

Les identifiants restent `text` dans la proposition tant que le schéma réel n’a pas démontré une représentation UUID compatible avec les identifiants historiques. Les contraintes d’unicité, clés étrangères, règles d’état et index B3 doivent être vérifiés explicitement, et non supposés à partir de noms similaires.

## Transactions, idempotence et intégrité

Dans B3, la réservation idempotente et l’écriture de la mesure ainsi que du premier événement sont atomiques sous `BEGIN IMMEDIATE`. L’appel réseau QHP intervient hors transaction. Une erreur annule toutes les écritures de la transaction courante. Le résultat final, l’événement terminal, l’exécution et le reçu sont persistés dans une transaction SQLite. Une implémentation PostgreSQL devra préserver ces frontières atomiques, gérer la concurrence via la contrainte unique de clé idempotente et verrouiller/sérialiser les ajouts concurrents d’une même chaîne d’événements. Elle ne doit jamais relancer aveuglément une exécution dont le résultat est ambigu.

Les dates produites par IMT sont des horodatages UTC ISO-8601; le stockage PostgreSQL proposé utilise `timestamptz` et doit normaliser les lectures/écritures en UTC. Les enregistrements historiques dont le fuseau est inconnu restent des heures civiles qualifiées et ne doivent pas être convertis arbitrairement en instant UTC. Les empreintes SHA-256 gardent leur encodage canonique et leur périmètre B3. Ce sont des contrôles de cohérence, pas des signatures ni un ancrage anti-réécriture.

La validation d’enveloppe, les règles de domaine et les réponses d’idempotence demeurent dans le service commun. Tout adaptateur doit borner ses requêtes, employer des paramètres SQL DB-API et ne jamais interpoler des valeurs utilisateur dans du SQL.

## Sauvegarde et restauration SQLite

`storage/sqlite_backup.py` sauvegarde une connexion ouverte via `Connection.backup()`, donc copie de façon cohérente les transactions validées même en mode WAL. Le manifeste JSON version 1 consigne l’heure UTC, le numéro de migration de schéma et le SHA-256 du fichier. Un `PRAGMA integrity_check` est exécuté après copie. Les fichiers générés sont en mode `0600`; un répertoire de destination nouvellement créé est en mode `0700`. Le manifeste est un contrôle d’intégrité local, pas une preuve d’origine si un acteur peut remplacer simultanément les deux fichiers.

La restauration exige explicitement `test_only=True`, uniquement pour des données synthétiques/test, et un backup plus son manifeste valides. Elle recalcule le hash, vérifie SQLite, son intégrité et sa version avant de préparer un fichier temporaire dans le répertoire cible puis de faire le remplacement atomique. L’appelant doit fermer toutes les connexions au fichier cible; la présence de `-wal` ou `-shm` entraîne un refus sûr. La restauration ne supprime pas automatiquement les anciens backups. Toute politique de rétention doit être choisie/configurée par l’opérateur; aucun fichier n’est effacé par ce module.

## Service-à-service, stockage local et rotation

L’API compare les secrets avec `hmac.compare_digest`, refuse l’authentification si la clé de service est absente, valide la clé d’idempotence et limite le corps HTTP à 1 000 000 octets. Les erreurs de validation/authentification ne reflètent pas le contenu soumis. Les réponses et erreurs de transport ne comprennent pas de secret; aucune clé n’est journalisée par ces modules. En exécution, `IMT_API_KEY`, `QHP_API_KEY`, `QHP_URL` et `IMT_DB_PATH` sont configurés depuis l’environnement; le fichier `.env.example` ne contient que des valeurs vides ou locales d’exemple. Ne jamais committer de secret réel.

La rotation consiste à provisionner la nouvelle clé dans le gestionnaire de secrets/environnement, mettre à jour les consommateurs, redémarrer IMT/QHP, vérifier un appel authentifié puis révoquer immédiatement l’ancienne clé. B3 n’implémente pas de période de chevauchement multi-clés; si une rotation sans interruption est requise, ajouter et valider séparément un mécanisme de double clé plutôt que d’écrire les secrets dans les fichiers du dépôt.

La base SQLite et ses sidecars doivent être accessibles uniquement au compte du service (`0600`); sauvegardes et répertoires de sauvegarde doivent rester privés. Le mode WAL et `synchronous=FULL` améliorent la durabilité locale, sans constituer une stratégie de sauvegarde ou un stockage immuable.
