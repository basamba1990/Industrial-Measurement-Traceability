# Protocole de démonstration publique

## Candidat retenu

MetroPT-3 est le premier candidat. La démonstration sera explicitement étiquetée **données historiques publiques**, jamais capteur connecté ni validation métrologique.

## Étapes reproductibles

1. Télécharger le ZIP depuis l’URL UCI officielle.
2. Conserver l’archive originale en lecture seule.
3. Calculer et enregistrer sa taille, son SHA-256, son URL, son DOI, sa date d’accès et sa licence.
4. Extraire une copie de travail sans écraser l’original.
5. Lire l’en-tête et vérifier les colonnes contre le dictionnaire.
6. Calculer min/max des timestamps, intervalles inter-lignes, fréquence médiane, trous, doublons et ordre temporel.
7. Recompter les valeurs manquantes et les valeurs hors plage observables.
8. Conserver les unités originales et documenter toute conversion.
9. Sélectionner un petit segment reproductible et enregistrer sa sélection.
10. Transmettre au runner uniquement l’entrée canonique documentée.
11. Produire le reçu avec source, fichier, empreinte, transformation, entrée consommée, version du modèle et résultat.

## Critères d’arrêt

Arrêter la démonstration si le SHA-256 ne correspond pas à l’artefact enregistré, si les colonnes attendues manquent, si les timestamps sont invalides ou si une conversion d’unité n’est pas documentée.

## Statut

Le protocole est `PASS` comme préparation. Le téléchargement, l’adaptateur et l’exécution restent `NOT STARTED`.

## Référence

[1]: https://archive.ics.uci.edu/dataset/791/metropt%2B3%2Bdataset "UCI MetroPT-3 Dataset"
