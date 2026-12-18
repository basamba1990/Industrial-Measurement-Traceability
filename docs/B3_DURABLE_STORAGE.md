# B3 — Persistance durable IMT

B3 conserve les enveloppes B2 et leurs réponses HTTP, mais remplace la ligne JSON unique par un stockage SQLite normalisé et versionné. Les migrations `schema_migrations` sont atomiques et idempotentes. La migration 1 crée les tables de mesures, événements, requêtes, exécutions, reçus et clés d’idempotence avec contraintes d’unicité, clés étrangères et index. La migration 2 importe les lignes d’un ancien fichier B2 (`traces`) vers ces tables et conserve la table d’origine pour audit. Un reçu B2 migré sans événements ne peut pas être présenté comme une chaîne vérifiée.

## Persistance et idempotence

La mesure source brute et l’entrée normalisée destinée à QHP sont conservées dans des colonnes JSON distinctes de `measurements`. `trace_events` conserve les événements ordonnés par trace; les tables `execution_requests`, `executions`, `receipts` et `idempotency_records` conservent les états et références durables. Chaque événement est chaîné par SHA-256 et les transitions de fin sont stockées dans une transaction SQLite.

La réservation d’une clé et l’écriture de la requête initiale se font sous `BEGIN IMMEDIATE`. La contrainte `UNIQUE` sur la clé et le verrou d’écriture SQLite assurent qu’un seul processus obtient la réservation; l’appel réseau QHP a lieu après la validation de cette réservation et hors transaction. Un concurrent qui retrouve une requête en cours n’effectue pas un second appel QHP. Le même contenu reprend l’enregistrement existant; le même identifiant de clé avec un contenu différent renvoie HTTP 409.

Un replay `COMPLETED` retourne le résultat enregistré. Un état `PROCESSING` ou `INCONCLUSIVE` peut être résolu par les méthodes facultatives QHP `get_execution(execution_id)` ou `get_execution_by_trace(trace_id)`. Une réponse de statut n’est acceptée qu’après validation complète de l’enveloppe. En l’absence de protocole de statut, en cas d’échec de consultation ou de réponse ambiguë, IMT répond `INCONCLUSIVE` et ne relance jamais `execute` à l’aveugle. Pour compatibilité B2, l’erreur transport immédiate est encore exposée comme `FAILED` lors de l’appel initial; le résultat durable reste incertain et n’autorise aucune répétition de l’exécution.

## API de consultation

Toutes les routes de données requièrent `X-API-Key` :

- `GET /api/v1/measurements/{trace_id}` retourne les formes brute et normalisée séparées.
- `GET /api/v1/executions/{execution_id}` retourne l’état et les données d’exécution enregistrées.
- `GET /api/v1/receipts/{receipt_id}` retourne l’enveloppe et son empreinte recalculée.
- `GET /api/v1/receipts/{receipt_id}/verify` recalcule l’empreinte du reçu, vérifie l’enveloppe B1, recalcule les événements en séquence et compare la tête de chaîne enregistrée. Toute pièce manquante ou falsifiée donne `INCONCLUSIVE`; seule une vérification complète renvoie `VERIFIED_SOFTWARE_TRACE`.

## Limites cryptographiques et opérationnelles

Les empreintes SHA-256 et la chaîne d’événements détectent les incohérences par rapport aux valeurs conservées. Elles ne sont **ni des signatures**, ni un **ancrage anti-réécriture** : un acteur capable de réécrire la base peut aussi recalculer les empreintes et la chaîne. Aucun stockage externe immuable, signature par clé indépendante, protocole QHP de recherche garanti, ou preuve de vérité métrologique n’est fourni par B3. SQLite reste un stockage local; le mode WAL et `synchronous=FULL` améliorent la durabilité locale, sans remplacer des sauvegardes ni un service de base hautement disponible.
