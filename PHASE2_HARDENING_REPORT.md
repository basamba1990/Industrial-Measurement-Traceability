# Rapport Phase 2 — durcissement adversarial

## Verdict

**PASS pour le périmètre logiciel local testé.** Les 25 tests passent avec le code de sortie `0`.

Ce verdict porte sur le noyau Python et ses fixtures synthétiques. Il ne porte pas sur une chaîne industrielle réelle, une persistance de production, un capteur ou un modèle externe.

## Défauts confirmés avant correction

Les reproductions préalables ont confirmé les défauts suivants :

- une chaîne d’événements altérée pouvait encore conduire à l’exécution du modèle ;
- une mutation imbriquée d’un événement retourné par le stockage modifiait le stockage interne ;
- `verify_event_chain([])` retournait `True` ;
- un champ ajouté à un événement pouvait rester hors du calcul du hash et être présenté avec une chaîne pourtant considérée valide ;
- des événements malformés pouvaient provoquer des `KeyError` ;
- la canonicalisation pouvait accepter une clé JSON non textuelle après conversion implicite ;
- une recherche de doublon pouvait exposer l’identifiant d’une trace appartenant à un autre propriétaire ;
- le reçu ne séparait pas suffisamment les étapes d’entrée transmise, d’entrée consommée et de sortie ;
- une empreinte de sortie incohérente devait être signalée comme inconclusive.

## Matrice des catégories testées

| Catégorie | Tests | Verdict | Contrôle démontré |
|---|---|---|---|
| Validation d’une mesure valide | `test_01_valid_measurement_preserves_raw_and_normalized` | PASS | La valeur brute est conservée et la normalisation est enregistrée. |
| Doublon du même propriétaire | `test_02_duplicate_measurement` | PASS | Le doublon lève `DuplicateMeasurement`. |
| Doublon entre propriétaires | `test_cross_owner_duplicate_does_not_disclose_existing_trace_id` | PASS | Le doublon est détecté sans divulgation de l’identifiant de trace existant. |
| Valeur absente, non numérique ou non finie | `test_03_non_numeric_or_invalid_value`, `test_05_missing_measurement` | PASS | Les entrées invalides sont rejetées avec une erreur métier. |
| Unité non supportée | `test_04_unsupported_unit` | PASS | Une unité hors contrat est rejetée. |
| Mesure obsolète ou livrée en retard | `test_06_stale_and_delayed_measurements` | PASS | Les seuils d’âge et de délai sont appliqués. |
| Mutation d’un événement stocké | `test_07_modified_event_is_detected` | PASS | Une modification du payload invalide la chaîne et le reçu. |
| Rupture, réordonnancement ou extension non hachée | `test_08_broken_event_chain_is_detected`, `test_08d_missing_field_and_reordering_are_invalid` | PASS | Les séquences, liens précédents et champs exacts sont vérifiés. |
| Blocage avant exécution | `test_08b_tampered_chain_blocks_execution_before_runner` | PASS | Le runner n’est pas appelé si la chaîne est invalide. |
| Mutation externe et canonicalisation ambiguë | `test_08c_returned_nested_event_mutation_does_not_change_store`, `test_08e_malformed_and_ambiguous_json_are_rejected`, `test_canonicalization_is_deterministic_and_sha256_is_stable` | PASS | Les copies profondes protègent le stockage et la représentation canonique est déterministe. |
| Cohérence et robustesse des reçus | `test_11_declared_and_consumed_inputs_mismatch`, `test_11b_model_version_change_is_blocked`, `test_11c_output_evidence_mismatch_is_inconclusive`, `test_11d_output_digest_tampering_is_inconclusive`, `test_11e_malformed_output_is_reported_as_inconclusive`, `test_11f_unhashable_run_ids_are_reported_as_inconclusive`, `test_11g_verified_run_is_not_marked_inconclusive_by_later_block` | PASS | Les incohérences d’entrée, de version, d’exécution et de sortie sont bloquées ou classées sans exception ni contradiction de statut. |
| Reçu détaillé et isolation d’accès | `test_09_successful_model_execution_and_receipt`, `test_10_model_execution_failure`, `test_12_receipt_replays_and_verifies`, `test_cross_owner_cannot_read_receipt` | PASS | Le reçu expose les étapes testées, rejoue les preuves et respecte l’isolation par propriétaire. |

## Résultat de test

Commande exécutée :

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

Résultat réel :

```text
Ran 25 tests in 0.021s
OK
EXIT_CODE=0
```

Un premier lancement après l’ajout du test inter-propriétaire a échoué parce que le test utilisait par erreur un nouvel identifiant de mesure. Le scénario a été corrigé pour soumettre le même identifiant, puis la suite complète a été relancée. Le lancement final présenté ci-dessus est celui qui fait foi.

## Fichiers modifiés en Phase 2

- `industrial_measurement_traceability/core/errors.py` — ajout de l’erreur métier de chaîne invalide dans le noyau.
- `industrial_measurement_traceability/core/service.py` — validation préalable, copies profondes, contrôle des doublons, schéma strict de chaîne, preuves et reçus robustes.
- `industrial_measurement_traceability/integrity/canonical.py` — canonicalisation JSON stricte.
- `industrial_measurement_traceability/interfaces/contracts.py` — contrat de recherche de mesure sans divulgation d’identifiant.
- `industrial_measurement_traceability/models/contracts.py` — champs détaillés de `TraceReceipt`.
- `tests/test_core.py` — scénarios adversariaux supplémentaires sur les champs non hachés, les preuves malformées et la cohérence des statuts de reçu.
- `TEST_EXECUTION_REPORT.md` — résultat final des tests.
- `IMPLEMENTATION_REPORT.md` — état de l’implémentation et contrôles Phase 2.

## Dépôts et opérations interdites

`Quantum-Hybrid-PINN` est propre et inchangé. Son commit courant est `58581265b070d17836596b16c66df49ea5e4ab56` et son diff de travail est nul.

Au moment de la rédaction du rapport Phase 2, le dépôt indépendant était sur `c3cc39173c876b45578be195fec0febc99d18d2f`, identique à `origin/main`; les modifications n’étaient pas encore enregistrées dans un commit. Aucun commit, push, déploiement, migration distante ou accès de production n’avait alors été effectué.

## Risques résiduels et verdicts

| Domaine | Verdict | Risque restant |
|---|---|---|
| Intégrité logicielle de la chaîne testée | PASS | La couverture concerne le format et les contrôles du noyau local. |
| Protection contre les mutations retournées | PASS | Le stockage fourni reste un stockage mémoire de test. |
| Détection de doublons et non-divulgation testée | PASS | Le modèle d’autorisation complet d’une application de production n’est pas fourni. |
| Cohérence cryptographique des preuves | PASS | SHA-256 ne prouve ni la vérité physique ni l’étalonnage. |
| Persistance durable et immutabilité de production | INCONCLUSIVE | Aucun backend durable ou journal append-only de production n’est inclus. |
| Capteur, acquisition et connecteurs industriels | INCONCLUSIVE | Aucun équipement ni protocole industriel n’a été intégré ou testé. |
| Authentification et isolation de production | INCONCLUSIVE | Le contrôle testé repose sur `owner_id` injecté dans les contrats locaux. |
| Validation métrologique | INCONCLUSIVE | Aucun étalon, certificat, incertitude ou procédure d’étalonnage n’est modélisé. |
| Exactitude interne du modèle | INCONCLUSIVE | Le runner utilisé est synthétique et seule la cohérence des preuves est vérifiée. |

La propriété démontrée est donc une traçabilité logicielle locale sous les hypothèses et contrats du noyau. Aucune propriété industrielle ou métrologique plus large n’est revendiquée.
