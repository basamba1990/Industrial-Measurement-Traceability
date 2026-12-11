# Dictionnaire de données — MetroPT-3

## Provenance

La fiche UCI identifie un dataset tabulaire, multivarié et temporel avec 1 516 948 instances et 15 signaux. Elle fournit le DOI `10.24432/C5VW3R`, une licence CC BY 4.0 et un ZIP officiel annoncé à 208,3 MB [1]. Le ZIP n’a pas été téléchargé dans cette mission.

## Champs documentés

| Champ ou groupe | Unité ou nature | État |
|---|---|---|
| `index` | Index de ligne | Documenté |
| `timestamp` | Horodatage | Documenté; monotonie et fuseau non vérifiés |
| `TP2`, `TP3`, `H1`, `DV_pressure`, `Reservoirs` | bar | Documenté |
| `Oil_temperature` | °C | Documenté |
| `Motor_current` | A | Documenté |
| `COMP`, `DV_electric`, `TOWERS`, `MPG`, `LPS`, `Pressure_switch`, `Oil_Level`, `Caudal_impulse` | Signaux numériques; unité physique non indiquée | Documenté |

La fiche annonce l’absence de valeurs manquantes. Cette information reste une déclaration de métadonnées tant que le CSV n’est pas lu et recompté.

## Temps et événements

La période annoncée couvre février à août 2020. La fiche contient une contradiction : le texte principal indique 1 Hz et une section de description indique 0,1 Hz. La fréquence médiane, les trous, les doublons, les timestamps désordonnés et les interruptions sont `NOT TESTED`.

Les quatre intervalles de défaillance publiés sont des annotations de fiche. Leur alignement avec les lignes du CSV reste `NOT TESTED`.

## Adaptation au moteur

L’adaptateur futur devra conserver le fichier original ou sa référence vérifiable, son SHA-256, le timestamp original, les unités originales et chaque transformation. Aucune conversion d’unité ne doit écraser les colonnes sources.

## Référence

[1]: https://archive.ics.uci.edu/dataset/791/metropt%2B3%2Bdataset "UCI MetroPT-3 Dataset"
