# Rapport de qualité des données publiques

## Résultat de l’audit

L’audit documentaire est `PASS`. L’audit des lignes et des fichiers téléchargés est `NOT TESTED`. Aucune donnée originale n’a été téléchargée ou modifiée.

| Contrôle | MetroPT-3 | PRONTO | QUANT |
|---|---|---|---|
| Fichier local et SHA-256 | NOT TESTED | NOT TESTED | NOT TESTED |
| Schéma réel extrait du fichier | NOT TESTED | NOT TESTED | NOT TESTED |
| Valeurs manquantes recomptées | NOT TESTED | NOT TESTED | NOT TESTED |
| Timestamps vérifiés | NOT TESTED; contradiction 1 Hz/0,1 Hz | Partiellement documentés; contrôle local non fait | Périodes documentées; contrôle local non fait |
| Doublons et ordre temporel | NOT TESTED | NOT TESTED; journaux signalés décroissants | NOT TESTED |
| Unités | Documentées par la fiche | Documentées par les sources | Documentées par les sources |
| Anomalies connues | Fréquence contradictoire | Problème timestamp, décalage possible, segments 70 s | Calibration, flags et co-localisation à détailler |

Les mentions « sans valeurs manquantes » de MetroPT-3 et de l’artefact PRONTO ne remplacent pas un recomptage local. Les valeurs codées, les flags qualité et les changements de version doivent rester distingués des valeurs manquantes.

## Références

[1]: https://archive.ics.uci.edu/dataset/791/metropt%2B3%2Bdataset "UCI MetroPT-3 Dataset"
[2]: https://zenodo.org/records/1341583 "Zenodo PRONTO dataset"
[3]: https://zenodo.org/records/10775692 "QUANT hourly data on Zenodo"
