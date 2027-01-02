# Méthodes statistiques — démonstrateur mil

> **DONNÉES SYNTHÉTIQUES FICTIVES — DÉMONSTRATION TECHNIQUE. AUCUN RÉSULTAT EXPÉRIMENTAL RÉEL DE L'ISRA.**
>
> Aucun résultat n'est codé en dur : chaque valeur provient des records réellement importés. Le générateur n'encode aucun effet moyen de traitement ; les écarts observés sont le produit de la variation aléatoire reproductible (graine `20261231`).

## Principe général

L'analyse (`millet_demo/statistics.py`) s'exécute uniquement depuis les records normalisés stockés pour un import donné. Elle renvoie toujours sa provenance : identifiant d'import, SHA-256 de la source, version du schéma, méthode, paramètres (seuil alpha = 0,05), versions Python/scipy, date d'exécution et mention synthétique. Une analyse non concluante n'est jamais maquillée : elle vaut `INCONCLUSIVE` avec un motif explicite.

## Statistiques descriptives

Pour chaque variable numérique et chaque regroupement pertinent (ensemble, traitement, date) : effectif, moyenne, médiane, écart-type, variance, minimum, maximum, quartiles Q1/Q3, intervalle interquartile et coefficient de variation. La croissance (hauteur, feuilles, diamètre) est présentée par traitement et par date de visite (J+30, J+50, J+70, J+110) ; le rendement final est séparé, car il n'existe qu'à la récolte (une ligne par parcelle).

## Rendement final par traitement

Pour T0, T1, T2, T3 : moyenne, écart-type, intervalle de confiance à 95 % de la moyenne (distribution de Student) et différences brutes par rapport au traitement de référence choisi, avec leurs intervalles.

## ANOVA du dispositif en blocs complets randomisés

Modèle additif équilibré bloc + traitement, sommes de carrés par moyennes marginales, degrés de liberté résiduels, statistique F, p-value (`scipy.stats.f.sf`) et eta² partiel du traitement. L'ANOVA n'est présentée comme concluante que si ses conditions sont réunies :

- normalité des résidus (test de Shapiro-Wilk) ;
- homogénéité des variances entre traitements (test de Levene) ;
- effectifs suffisants (au moins 12 observations finales et 3 par traitement, degrés résiduels > 0).

Si une condition échoue ou si les données sont insuffisantes, le statut est `INCONCLUSIVE` et le motif est écrit dans le résultat ; les descriptives restent fournies.

## Comparaisons multiples de Tukey

Le HSD de Tukey (`scipy.stats.studentized_range`) n'est calculé **que si** l'ANOVA est significative au seuil de 5 % **et** que ses conditions sont satisfaites. Sinon, le résultat indique explicitement pourquoi aucun test post-hoc n'a été produit. Exemple réel du jeu livré : ANOVA F(3,12) = 0,482, p ≈ 0,701 → aucun Tukey, ce qui est le comportement attendu pour des données générées sans effet de traitement.

## Interprétation

Une p-value ne mesure ni l'importance agronomique ni la validité scientifique du dispositif. Le contrôle qualité informatique et la vérification `VERIFIED` portent sur l'intégrité et la structure, jamais sur la vérité agronomique. Les valeurs aberrantes signalées par le contrôle qualité (méthode IQR) sont conservées dans l'analyse ; aucune suppression automatique n'est pratiquée.
