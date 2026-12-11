# Dictionnaire de données — QUANT

## Provenance

La publication QUANT décrit 49 systèmes de capteurs de 14 fabricants sur trois sites britanniques. Les fichiers des systèmes sont déposés dans CEDA, période annoncée du 10 décembre 2019 au 31 octobre 2022, sous Open Government Licence v3. Les CSV horaires complémentaires sont déposés sur Zenodo sous CC BY 4.0 [1] [2].

## Fichiers horaires

| Fichier | Taille annoncée | Contenu |
|---|---:|---|
| `QUANT_SensorSystems_hourly.csv` | 476 864 853 octets | Systèmes de capteurs |
| `QUANT_Reference_hourly.csv` | 26 658 532 octets | Références horaires |
| `QUANT_DuplicateRef_hourly.csv` | 1 434 199 octets | Références en double |

Les fichiers n’ont pas été téléchargés dans cette mission. Le record publie des MD5 pour chaque fichier.

## Variables météo

`Pressure` est documentée en hPa, `RelHumidity` en %, et `Temperature` en K. Les données comportent un temps, un lieu, une version QA (`Ratified` ou `Unratified`), un mesurande et une mesure. CEDA documente aussi des flags qualité et des champs de raison pour pression et température.

## Références et calibration

Les références de polluants et les contrôles QA/QC sont documentés dans l’article. La calibration des dispositifs commerciaux a été effectuée par les fabricants; les catégories incluent out-of-box, cal1 et cal2. Ces informations ne suffisent pas à classer chaque mesure de température ou de pression comme référence métrologique certifiée.

Les périodes de diffusion des références et les déplacements MAQS, LAQS et YoFi sont documentés. Une matrice complète de co-localisation par système reste à produire à partir des fichiers.

## Références

[1]: https://www.nature.com/articles/s41597-024-03767-2 "QUANT Scientific Data publication"
[2]: https://zenodo.org/records/10775692 "QUANT hourly data on Zenodo"
