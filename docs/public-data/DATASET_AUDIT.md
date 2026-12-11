# Audit des jeux de données publics

L’audit documentaire recommande **MetroPT-3 comme premier candidat de démonstration**, mais sans télécharger ni analyser son CSV à ce stade. Sa fiche UCI est claire sur la provenance, le DOI, la licence et les variables. Elle contient toutefois une contradiction de fréquence entre 1 Hz et 0,1 Hz. Cette contradiction doit être résolue par lecture des timestamps avant toute conclusion sur la fréquence réelle.

## Comparaison vérifiée

| Critère | MetroPT-3 | PRONTO | QUANT |
|---|---|---|---|
| Source officielle | UCI Dataset 791 [1] | Zenodo record 1341583 [2] | CEDA UUID ae1df3ef736f4248927984b7aa079d2e [3], Zenodo 10775692 [4] |
| Licence | CC BY 4.0 [1] | CC BY 4.0 [2] | OGL v3 pour CEDA [3], CC BY 4.0 pour Zenodo [4] |
| Téléchargement vérifié | Non téléchargé | Non téléchargé; archive ~1,72 Go | Non téléchargé |
| Format | ZIP officiel, CSV et PDF | ZIP, PDF et README | CSV, NetCDF et métadonnées |
| Taille annoncée | ZIP 208,3 MB [1] | ZIP 1 720 560 937 octets [2] | CSV horaires jusqu’à 476 864 853 octets [4] |
| Nombre de mesures | 1 516 948 instances annoncées [1] | Non vérifié dans les fichiers | Période et fichiers documentés; nombre de lignes non recalculé |
| Grandeurs | Pression, température, courant, signaux numériques | Procédé, pression, ultrason, alarmes, exploitation | Température, pression, humidité et polluants |
| Horodatages | Champ `timestamp`; fréquence contradictoire dans la fiche | Flux 1 Hz, haute fréquence et journaux événementiels | Données horaires et périodes de co-localisation |
| Fréquence | Non résolue: 1 Hz ou 0,1 Hz [1] | Procédé 1 Hz, pression 5 kHz, Doppler 10 kHz [2] | Horaire pour les CSV étudiés [4] |
| Référence expérimentale | Rapports de défaillance, pas référence métrologique | Instrumentation de procédé documentée | Références QA/QC et instruments de comparaison, pas certification automatique de chaque mesure |
| Compatibilité noyau | Bonne après adaptateur fichier | Possible mais fusion multimodale plus complexe | Possible avec métadonnées et flags |
| Limite principale | CSV non audité localement | Archive volumineuse et synchronisation complexe | Instrumentation et calibration individuelle incomplètement documentées |

## Statut des voies

| Élément | Statut |
|---|---|
| Audit documentaire des trois sources | PASS |
| Téléchargement et empreinte locale | NOT TESTED |
| Audit des lignes, timestamps et valeurs manquantes | INCONCLUSIVE |
| Sélection initiale pour démonstration légère | PASS — MetroPT-3 candidat |
| Démonstration intégrée au moteur | NOT STARTED |
| Phase 3 PostgreSQL | BLOCKED — ENVIRONMENT UNAVAILABLE |

MetroPT-3 ne doit pas être présenté comme un flux de capteur connecté en direct. Les résultats futurs devront être étiquetés « données historiques publiques ».

## Références

[1]: https://archive.ics.uci.edu/dataset/791/metropt%2B3%2Bdataset "UCI MetroPT-3 Dataset"
[2]: https://zenodo.org/records/1341583 "Zenodo PRONTO heterogeneous benchmark dataset"
[3]: https://catalogue.ceda.ac.uk/uuid/ae1df3ef736f4248927984b7aa079d2e "CEDA QUANT sensor data catalogue"
[4]: https://zenodo.org/records/10775692 "Zenodo QUANT hourly data"
