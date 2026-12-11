# Rapport des deux voies parallèles

## Verdict actuel

La Voie A dispose d’un audit documentaire vérifié et d’un candidat de démonstration : MetroPT-3. La Voie B dispose d’un protocole expérimental et d’une liste de cibles documentaires. Aucune intégration de données, aucun essai physique et aucun contact n’ont été réalisés.

| Élément | Statut |
|---|---|
| Audit public MetroPT-3, PRONTO et QUANT | PASS documentaire |
| Téléchargement et inspection locale des fichiers | NOT TESTED |
| Démonstration publique | NOT STARTED |
| Protocole TEMP-001 | PASS comme préparation |
| Partenaires vérifiés sur sources publiques | PASS documentaire |
| Contact ou accord de collaboration | NOT STARTED |
| Phase 3 PostgreSQL | BLOCKED — ENVIRONMENT UNAVAILABLE |

Les deux voies restent distinctes. Les données publiques historiques ne sont pas assimilées à des acquisitions physiques. Une empreinte SHA-256 ne prouve pas l’exactitude physique ou l’étalonnage.

## Résultats par source

MetroPT-3 est le candidat initial parce que sa fiche UCI offre un format et un volume plus adaptés à une première démonstration. La contradiction de fréquence entre 1 Hz et 0,1 Hz impose une vérification des timestamps avant usage.

PRONTO offre une démonstration multimodale plus riche, mais son archive d’environ 1,72 Go, ses flux à plusieurs fréquences et son décalage de synchronisation en font un second chantier.

QUANT offre des métadonnées et des flags de qualité utiles. La documentation des instruments commerciaux et des références doit rester séparée. Elle ne permet pas de traiter automatiquement les mesures de température et de pression comme des références certifiées.

## Contraintes respectées durant l’audit initial

Pendant l’audit initial, aucun PostgreSQL, Supabase, secret, équipement, contact externe, migration distante, déploiement, commit ou push n’a été utilisé ou effectué. La publication de l’état restauré a été autorisée séparément après la revue finale.

## Références

[1]: https://archive.ics.uci.edu/dataset/791/metropt%2B3%2Bdataset "UCI MetroPT-3 Dataset"
[2]: https://zenodo.org/records/1341583 "Zenodo PRONTO dataset"
[3]: https://www.nature.com/articles/s41597-024-03767-2 "QUANT Scientific Data publication"
[4]: https://catalogue.ceda.ac.uk/uuid/ae1df3ef736f4248927984b7aa079d2e "CEDA QUANT catalogue"
