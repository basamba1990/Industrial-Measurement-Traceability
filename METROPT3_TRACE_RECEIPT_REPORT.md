# Rapport d’inspection du TraceReceipt MetroPT-3

Le reçu run-006 confirme un rejeu logiciel vérifié sur l’échantillon réel de la ligne 2. Il identifie la source, le runner et sa version, le run, les hashes de l’entrée et de la sortie, les limites temporelles et les événements de preuve.

## Identifiants et empreintes

| Élément | Valeur |
|---|---|
| Statut du rejeu | `VERIFIED_SOFTWARE_TRACE` |
| Trace ID | `a7a23ea7-fb9c-4773-a991-983062f8fb35` |
| Run ID | `476d9687-93e6-49b8-ad77-0feb455dc807` |
| Runner ID | `industrial_measurement_traceability.metropt3_deterministic_trace_runner` |
| Version du runner | `metropt3-deterministic-trace-harness-v1` |
| Hash entrée transmise | `93f4700538608bf096f7035134241e3d5bd4991887b625f76fe3283b2805c41a` |
| Hash entrée consommée | `93f4700538608bf096f7035134241e3d5bd4991887b625f76fe3283b2805c41a` |
| Hash de sortie | `32a902be4a1944a04bb1f6ce6c0de1684e1120e40f0dc3263e8d62c2bfdbe6a6` |
| Chaîne d’événements | `event_chain_valid: true`; vérifiée après relecture |

## Séquence enregistrée

Le reçu contient sept événements ordonnés : `measurement_received`, `quality_checks_passed`, `measurement_validated`, `measurement_normalized`, `model_input_transmitted`, `model_input_consumed` et `model_output_recorded`. Chaque événement inclut l’empreinte de l’événement précédent. La vérification recalcule les empreintes à partir du contenu relu.

L’entrée canonique transmet la valeur normalisée `326.75 K` et garde dans `temporal_context` le timestamp brut `2020-02-01 00:00:00`, l’absence de fuseau documenté, l’absence d’instant absolu, la séquence de source et l’état `no_predecessor`. Fraîcheur, retard et date future sont marqués `NOT_APPLICABLE` avec le motif `source_timezone_unknown`.

Le runner a été appelé une fois. Sa sortie porte l’opération `identity_trace_harness` et recopie la valeur normalisée. Cette sortie atteste l’exécution et la traçabilité logicielle, pas une prédiction.

## Discordance interne au reçu

Le champ supérieur `status` vaut `VERIFIED_SOFTWARE_TRACE`, tandis que `verification_classification` vaut `PARTIALLY_IMPLEMENTED`. La chaîne est valide et les hashes d’entrée correspondent, mais ces deux champs de classification ne concordent pas. Le JSON original est archivé sans modification; la discordance est reportée pour éviter d’attribuer à ce champ une signification qui n’est pas démontrée.

## Fichier intégral

Le JSON complet, avec tous les événements et leurs payloads, est disponible ici : [`metropt3_trace_receipt.json`](artifacts/phase4/run-006/metropt3_trace_receipt.json). La sortie stdout de l’exécution est dans [`replay_stdout.json`](artifacts/phase4/run-006/replay_stdout.json).
