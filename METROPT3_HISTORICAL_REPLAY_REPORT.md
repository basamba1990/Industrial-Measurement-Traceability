# Rapport du rejeu historique MetroPT-3 — run-006

Run-006 obtient le statut **PASS pour la démonstration logicielle de traçabilité**. Le runner déterministe a été appelé une fois sur l’échantillon réel de la ligne 2, a consommé l’entrée dont le hash correspond à celle transmise et a produit une sortie enregistrée. La chaîne d’événements a été vérifiée après relecture du reçu. Ce PASS ne constitue pas une validation prédictive, métrologique ou physique.

## Échantillon et provenance

La source est l’archive UCI MetroPT-3, DOI 10.24432/C5VW3R [1]. L’archive et le CSV extrait ont été comparés à leurs SHA-256 de référence avant le rejeu. Les deux empreintes concordent : archive `aab991a970e58210de853bb8078ce0e63abb4d9412fdc5c79792dae3d8e1721a`, CSV `db30ccb4ea402e3c8bf2c99db06e288d4f2a772f6928f9dbe26a920d69793e24`.

La ligne CSV 2 porte le signal `Oil_temperature`, la valeur brute `53.60000000000001`, l’unité source `°C` et le timestamp brut `2020-02-01 00:00:00`. La valeur est admise avec unité de service `degC`. La transformation déclarée produit `326.75 K`.

## Exécution du runner

Le runner `industrial_measurement_traceability.metropt3_deterministic_trace_runner`, version `metropt3-deterministic-trace-harness-v1`, a été invoqué une fois. Il s’agit d’un harnais d’identité logiciel, et non d’un modèle prédictif. Le runner renvoie la valeur normalisée reçue.

Le hash canonique de l’entrée transmise et consommée est `93f4700538608bf096f7035134241e3d5bd4991887b625f76fe3283b2805c41a`. Le hash de sortie est `32a902be4a1944a04bb1f6ce6c0de1684e1120e40f0dc3263e8d62c2bfdbe6a6`. Le reçu porte le trace ID `a7a23ea7-fb9c-4773-a991-983062f8fb35` et le run ID `476d9687-93e6-49b8-ad77-0feb455dc807`.

## Statut par catégorie

| Catégorie | Statut | Motif factuel |
|---|---|---|
| Provenance des données | PASS | Les hashes de l’archive et du CSV correspondent aux références. |
| Sémantique temporelle | PASS | Le timestamp brut est conservé; son fuseau reste inconnu et il n’est pas traité comme instant absolu. |
| Validation de la mesure | PASS logiciel | Les champs, la valeur finie, la syntaxe civile, les métadonnées temporelles et l’unité satisfont le contrat logiciel. |
| Transmission de l’entrée | PASS | Un événement de transmission contient l’entrée canonique et son hash. |
| Consommation de l’entrée | PASS | Le hash consommé égale le hash transmis. |
| Exécution du runner | PASS logiciel | L’identifiant et la version sont consignés; le compteur d’invocation vaut 1. |
| Production de la sortie | PASS logiciel | Une sortie d’identité est enregistrée et hachée. |
| Vérification du reçu | PASS | Les événements requis sont présents et la chaîne est vérifiée après relecture. |
| Tests logiciels | PASS | Les 29 tests noyau, 20 tests historiques et 13 tests adaptateur réussissent. |
| Validation métrologique | INCONCLUSIVE | Aucun étalonnage, budget d’incertitude ou comparaison à une référence métrologique n’est exécuté. |
| Validation physique | INCONCLUSIVE | Aucun équipement ou processus physique n’est mesuré pendant ce rejeu. |

## Incohérence de classification enregistrée

Le JSON du reçu porte `status: VERIFIED_SOFTWARE_TRACE` et `verification_classification: PARTIALLY_IMPLEMENTED`. Le premier champ est cohérent avec les événements et leurs hashes. Le second est contradictoire pour cette exécution. Le reçu est conservé tel qu’il a été produit; cette discordance est signalée et n’est pas masquée par une réécriture.

## Fichiers modifiés et justification

- `industrial_measurement_traceability/core/service.py` ajoute la voie `receive_historical`, ses contrôles d’ordre et d’intervalle, son contexte explicite pour le runner et la vérification des éléments du reçu. Le chemin normal reste strict.
- `industrial_measurement_traceability/models/contracts.py` ajoute au `TraceReceipt` les champs d’identité du runner, leur cohérence et les limites temporelles, avec des valeurs par défaut.
- `scripts/metropt3_demo.py` vérifie les hashes de référence, extrait et audite l’archive officielle, conserve les anomalies temporelles et appelle le harnais déterministe avec l’échantillon réel.
- `tests/test_core.py` conserve et exécute les 29 tests du noyau.
- `tests/test_historical_replay.py` ajoute 20 tests pour la voie historique et la non-régression temporelle.
- `tests/test_metropt3_adapter.py` conserve 13 tests : 9 synthétiques et 4 sur les artefacts réels.
- Les sept rapports de Phase 4 décrivent l’architecture, la sémantique temporelle, la fraîcheur, l’exécution, le reçu, les tests et les limites.
- `artifacts/phase4/run-006/` conserve le reçu complet, l’audit, le résumé d’exécution, les sorties intégrales des tests, les hashes et la commande reproductible.

À la demande de la propriétaire, cette version mise à jour est destinée à être commitée et poussée vers le dépôt GitHub public du projet. Cet envoi publie le code, les rapports et les artefacts de preuve dans le dépôt source; il ne constitue pas un déploiement. Le CSV brut n’est pas inclus. Aucun fichier de Quantum-Hybrid-PINN n’a été modifié et aucune connexion à Supabase n’a été créée.

## Reproduction et preuves

La commande exacte est dans [`REPRODUCE.md`](artifacts/phase4/run-006/REPRODUCE.md). Les empreintes sont dans [`SOURCE_SHA256.txt`](artifacts/phase4/run-006/SOURCE_SHA256.txt). Le reçu complet, l’audit CSV et les sorties intégrales de tests sont archivés sous [`artifacts/phase4/run-006/`](artifacts/phase4/run-006/).

[1]: https://doi.org/10.24432/C5VW3R "UCI MetroPT-3 dataset"
