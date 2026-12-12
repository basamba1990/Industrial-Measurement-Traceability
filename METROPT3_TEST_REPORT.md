# Rapport des tests Phase 4 MetroPT-3

Les 62 tests exécutés réussissent : 29 tests du noyau, 20 tests du rejeu historique et 13 tests de l’adaptateur MetroPT-3. Les tests sur fixtures synthétiques sont distingués des tests intégrés aux artefacts UCI réels.

## Résultats par groupe

| Groupe | Réussis | Échec | Contenu |
|---|---:|---:|---|
| Noyau (`test_core.py`) | 29 | 0 | Validation normale, normalisation UTC, fraîcheur, retard, date future, chaîne et exécution runner |
| Rejeu historique (`test_historical_replay.py`) | 20 | 0 | Timestamp naïf, fuseau inconnu, intervalle relatif, anomalies temporelles, contrôles non applicables et cohérence des preuves |
| Adaptateur (`test_metropt3_adapter.py`) | 13 | 0 | 9 tests synthétiques et 4 tests sur le CSV, l’archive et le reçu réels |

Les tests du noyau démontrent que le mode normal rejette un timestamp sans fuseau, accepte les timestamps explicitement zonés après normalisation UTC et conserve ses contrôles temporels. Les tests historiques vérifient que `receive_historical` n’utilise pas l’horloge actuelle pour interpréter un timestamp sans fuseau.

Les 9 tests synthétiques contrôlent notamment le schéma, les champs manquants ou non numériques, l’ordre temporel, les doublons, les interruptions et la conservation des valeurs brutes. Ils ne sont pas des tests de données réelles.

Les 4 tests réels vérifient le schéma et le hash du CSV officiel, la sélection reproductible de la ligne 2, la production d’un reçu historique vérifié et la relecture du reçu enregistré. Les variables d’environnement `METROPT3_CSV`, `METROPT3_ARCHIVE` et `METROPT3_RECEIPT_JSON` étaient définies pour activer ces tests.

## Sorties intégrales

- [`core_tests.txt`](artifacts/phase4/run-006/core_tests.txt)
- [`historical_tests.txt`](artifacts/phase4/run-006/historical_tests.txt)
- [`adapter_tests.txt`](artifacts/phase4/run-006/adapter_tests.txt)

Les tests valident des propriétés logicielles et des preuves de rejeu. Ils ne valident ni l’exactitude métrologique du capteur ni la validité physique du signal.
