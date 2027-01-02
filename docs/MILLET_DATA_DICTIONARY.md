# Dictionnaire de données — démonstrateur mil

> **DONNÉES SYNTHÉTIQUES FICTIVES — DÉMONSTRATION TECHNIQUE. AUCUN RÉSULTAT EXPÉRIMENTAL RÉEL DE L'ISRA.**
> Schéma `mil.fertilization-2026` v1.0.0, contrat `imt-scientific-dataset.v1`. Les bornes ci-dessous sont des limites de plausibilité documentées pour la démonstration, pas des seuils agronomiques universels.

| Variable | Définition | Type schéma | Unité | Règle | Obligatoire | Source | Méthode (fictive) | Nature |
|---|---|---|---|---|---|---|---|---|
| `project_id` | Code du projet démo (`ISRA-DEMO-MIL-001`) | string | — | Non vide | Oui | Métadonnée du projet | — | Identification |
| `experiment_id` | Code de l'expérimentation (`EXP-MIL-001`) | string | — | Non vide | Oui | Métadonnée de l'expérimentation | — | Identification |
| `plot_id` | Parcelle `MIL-Bxx-Tx` (5 blocs × 4 traitements = 20) | string | — | Format `MIL-B{01..05}-T{0..3}`, cohérent bloc/traitement | Oui | Plan de randomisation du générateur | — | Identification |
| `block_id` | Numéro de bloc | integer | — | 1 à 5 | Oui | Dispositif BCR | — | Structure |
| `treatment` | Stratégie de fertilisation | category | — | `T0`, `T1`, `T2` ou `T3` uniquement | Oui | Dispositif BCR | — | Facteur |
| `replication` | Numéro de répétition (= bloc) | integer | — | 1 à 5 | Oui | Dispositif BCR | — | Structure |
| `sowing_date` | Date de semis fictive (2026-07-01) | date | — | `YYYY-MM-DD`, avant les observations | Oui | Calendrier du générateur | — | Temporel |
| `observation_date` | Date et heure d'observation (J+30/50/70/110) | datetime | — | ISO avec fuseau après conversion Excel documentée | Oui | Calendrier du générateur | — | Temporel |
| `plant_height_cm` | Hauteur des plants | number | cm | 0 à 350 | Oui | Mesure synthétique générée | Règle graduée fictive | Longitudinale |
| `leaf_count` | Nombre de feuilles | integer | — | 0 à 40 | Oui | Mesure synthétique générée | Comptage fictif | Longitudinale |
| `stem_diameter_mm` | Diamètre des tiges | number | mm | 0 à 50 | Oui | Mesure synthétique générée | Pied à coulisse fictif | Longitudinale |
| `panicle_length_cm` | Longueur de panicule | number | cm | 0 à 100 ; récolte (J+110) seulement | Non | Mesure synthétique générée | Règle graduée fictive | Finale |
| `panicle_weight_g` | Masse de panicule | number | g | 0 à 500 ; récolte seulement | Non | Mesure synthétique générée | Balance fictive | Finale |
| `grain_yield_kg_ha` | Rendement en grains | number | kg/ha | 0 à 10000 ; final seulement (1/parcelle) | Non | Mesure synthétique générée | Récolte fictive extrapolée | Finale |
| `soil_ph` | pH du sol | number | pH | 3.5 à 9.5 | Oui | Mesure synthétique générée | Suspension sol-eau fictive | Longitudinale |
| `soil_moisture_percent` | Humidité du sol | number | % | 0 à 100 | Oui | Mesure synthétique générée | Sonde fictive | Longitudinale |
| `rainfall_mm` | Pluviométrie cumulée depuis le semis | number | mm | 0 à 2000 ; non décroissante par parcelle | Oui | Mesure synthétique générée | Pluviomètre commun fictif | Longitudinale |
| `operator_id` | Opérateur fictif (`OP-DEMO-xx`) | string | — | Non vide | Oui | Journal synthétique | — | Provenance |
| `measurement_method` | Fiche de mesure associée à la visite | string | — | Non vide | Oui | Protocole pédagogique fictif | — | Provenance |

## Règles de lecture

- **Longitudinales** : mesurées aux 4 visites (J+30, J+50, J+70, J+110). **Finales** : renseignées uniquement à J+110 ; un champ vide avant récolte signifie « non applicable », pas une erreur — le pipeline conserve alors le champ absent pour les variables optionnelles.
- **Traitement constant par parcelle** : une parcelle donnée garde le même bloc et le même traitement sur ses 4 lignes ; toute variation est un échec structurel du contrôle qualité.
- **Conversion Excel** : les dates Excel de la colonne horodatage reçoivent le fuseau UTC explicite (`Z`) ; les colonnes de type `date` du schéma sont ramenées à `YYYY-MM-DD`. Ces deux conversions sont tracées dans les métadonnées de l'import ; aucune autre cellule n'est modifiée et le fichier source n'est jamais altéré.
- **Formules** : lues en valeurs calculées (`data_only`) ; une formule jamais calculée par un tableur vaut vide.
- Le générateur n'encode aucune différence moyenne entre traitements (graine `20261231`, voir `docs/MILLET_DEMO.md`).
