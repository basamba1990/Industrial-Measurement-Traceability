# Architecture du noyau indépendant

Le noyau est un package Python autonome qui ne dépend que de la bibliothèque standard. Il ne contient aucun import de Quantum-Hybrid-PINN, FastAPI, Supabase, PostgreSQL, Next.js, PyTorch ou OpenFOAM.

## Flux implémenté

`mesure brute → validation → normalisation → événement append-only → entrée modèle canonique → résultat attesté → reçu vérifiable`

## Modules

- `models/contracts.py` définit `ModelResult` et `TraceReceipt`.
- `interfaces/contracts.py` définit les protocoles injectés `EventStore` et `ModelRunner`.
- `integrity/canonical.py` fournit la sérialisation déterministe et SHA-256.
- `core/service.py` orchestre validation, événements, exécution et reçu.
- `core/errors.py` expose les erreurs métier.
- `tests/test_core.py` utilise uniquement des données synthétiques marquées `synthetic`.

## Contrat EventStore

Le stockage doit fournir `append`, `events` et `find_measurement`. Le noyau fourni contient seulement un stockage mémoire destiné aux tests. Aucun adaptateur PostgreSQL ou Supabase n’est implémenté dans cette phase.

## Contrat ModelRunner

Le runner déclare `model_version` et reçoit les octets canoniques, un `run_id` et les paramètres. Il doit retourner le run ID, la version, le résultat, les paramètres et l’empreinte SHA-256 des octets consommés.

La comparaison des empreintes vérifie la cohérence déclarée du flux. Elle ne prouve pas indépendamment le fonctionnement interne du modèle.
