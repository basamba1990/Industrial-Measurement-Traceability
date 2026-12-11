# Dictionnaire de données — PRONTO

## Provenance et fichiers

Le record Zenodo 1341583 est ouvert et placé sous CC BY 4.0. Il contient un README, un rapport technique PDF et une archive `PRONTO benchmark case study.zip` annoncée à 1 720 560 937 octets. L’archive n’a pas été téléchargée ni extraite [1].

## Flux documentés

| Flux | Échantillonnage ou nature | Utilisation prévue |
|---|---|---|
| Procédé SCADA/DeltaV | 1 Hz | Débits, températures, pressions, densité, niveaux et contrôleurs |
| Pression haute fréquence | 5 kHz, segments d’environ 60 s | Signaux bruts puis conversion calibrée en bar(g) |
| Doppler ultrasonore | 10 kHz, segments d’environ 60 s | Tension liée au décalage Doppler; conversion en vitesse à documenter |
| Alarmes et événements | Événementiel | Alignement des changements et alarmes |
| Journal d’exploitation | Événementiel | Relation entre points de fonctionnement et acquisitions |
| Vidéos | Contextuelles, environ 30–60 s | Observation du régime; jamais mesure de capteur |

Les unités publiées comprennent `Sm³/h`, `kg/s`, `°C`, `kg/m³`, `bar(g)`, `m³/h`, `%` et `m`. La documentation présente des différences apparentes entre 17 variables de procédé, 19 variables dans l’article et une liste élargie de tags. Cette différence doit être résolue par inspection des fichiers.

## Qualité et synchronisation

Le rapport signale des timestamps en ordre décroissant dans les journaux, un problème de timestamp dans `0911Testday3.csv`, des segments ultrasonores de 70 s et un décalage manuel possible de 0,5 à 1 s entre flux haute fréquence. Ces points doivent être conservés comme événements ou limitations, pas corrigés silencieusement.

## Référence

[1]: https://zenodo.org/records/1341583 "Zenodo PRONTO heterogeneous benchmark dataset"
