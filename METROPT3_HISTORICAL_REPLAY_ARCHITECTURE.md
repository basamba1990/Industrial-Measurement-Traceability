# Architecture du rejeu historique MetroPT-3

Le rejeu de run-006 a transmis au runner un échantillon réel sans attribuer de fuseau à son timestamp civil. Le reçu prouve sa réception, sa validation logicielle, sa transmission, sa consommation et l’enregistrement d’une sortie.

## Flux de traitement

1. `scripts/metropt3_demo.py` vérifie le SHA-256 de l’archive avant extraction. Il vérifie ensuite celui du CSV extrait. Les deux empreintes correspondent aux valeurs de référence.
2. L’adaptateur audite le CSV, son schéma, les champs numériques et la séquence des timestamps. Il conserve les anomalies dans l’audit. Il ne supprime pas les longues interruptions.
3. L’échantillon réel de la première ligne de données est converti en contrat de mesure. La chaîne de timestamp est transmise sans suffixe ni conversion de fuseau.
4. `MeasurementTraceService.receive_historical` applique une validation distincte de `receive`. Il qualifie le timestamp civil comme non interprété et enregistre l’ordre de source, l’intervalle relatif et les contrôles temporels non applicables.
5. `MeasurementTraceService.execute` vérifie la chaîne d’événements et le contrat du runner. Il sérialise l’entrée canonique, inscrit sa transmission, appelle le runner, compare le hash consommé au hash transmis, puis enregistre la sortie.
6. `MeasurementTraceService.receipt` relit les événements, vérifie leurs empreintes et construit le `TraceReceipt`.

Le parcours normal reste strict. `parse_time` continue de rejeter les timestamps naïfs. Les dates avec fuseau sont ramenées en UTC et les contrôles d’âge, de retard et de date future restent en place.

## Contrats et compatibilité

`receive_historical` est une voie additive. Elle n’élargit pas `receive` et n’assouplit pas globalement `parse_time`. Elle exige une chaîne `observed_at` identique à `raw_timestamp`, un statut de fuseau `unknown_not_documented`, une interprétation `uninterpreted_civil_time_not_an_absolute_instant` et un booléen `timestamp_is_absolute_instant` strictement égal à `false`.

Le protocole `ModelRunner.run(run_id, canonical_input, parameters)` et le contrat `ModelResult` sont conservés. Le JSON transmis est étendu avec `execution_mode` et `temporal_context`. Le contexte précise la chaîne brute, le statut de fuseau, l’absence d’instant absolu, la séquence, l’intervalle et la politique temporelle. Les champs de `TraceReceipt` dédiés au runner et aux limites temporelles sont ajoutés avec des valeurs par défaut, afin de préserver les constructions existantes qui ne les fournissent pas.

Le runner MetroPT-3 est un harnais déterministe d’identité. Il n’effectue ni prédiction ni calcul physique. Il renvoie la valeur déjà normalisée en kelvins et déclare le hash de l’entrée qu’il a effectivement reçue.

## Chaîne de preuve

Le reçu contient les événements `measurement_received`, `quality_checks_passed`, `measurement_validated`, `measurement_normalized`, `model_input_transmitted`, `model_input_consumed` et `model_output_recorded`. Les événements portent des numéros de séquence et sont liés par SHA-256.

Le magasin `InMemoryAppendOnlyEventStore` est un stockage mémoire de test. La chaîne détecte une altération du contenu relu. Elle ne fournit ni stockage durable, ni signature externe, ni ancrage cryptographique indépendant.

## Artefacts

- Reçu complet : [`metropt3_trace_receipt.json`](artifacts/phase4/run-006/metropt3_trace_receipt.json)
- Audit CSV : [`metropt3_audit.json`](artifacts/phase4/run-006/metropt3_audit.json)
- Empreintes des sources : [`SOURCE_SHA256.txt`](artifacts/phase4/run-006/SOURCE_SHA256.txt)
- Commande de rejeu : [`REPRODUCE.md`](artifacts/phase4/run-006/REPRODUCE.md)
- Rapport de tests : [`METROPT3_TEST_REPORT.md`](METROPT3_TEST_REPORT.md)
