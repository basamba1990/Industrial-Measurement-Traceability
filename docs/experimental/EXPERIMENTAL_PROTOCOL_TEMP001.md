# Protocole expérimental TEMP-001

## Objet

TEMP-001 est une proposition de test limité pour une seule grandeur : la température. Il ne s’agit pas d’une installation disponible ni d’un accord conclu.

## Configuration minimale

Un capteur de température, un système d’acquisition, une référence de température documentée, une série de mesures horodatées, les informations d’étalonnage disponibles, un runner identifié et un reçu de traçabilité.

## Séquence proposée

1. Décrire le capteur, l’acquisition et la référence avant la mesure.
2. Vérifier la plage, la résolution, l’incertitude et les certificats disponibles.
3. Synchroniser les horloges et enregistrer le fuseau.
4. Enregistrer les données originales sans écrasement.
5. Calculer l’empreinte du fichier et conserver la méthode de calcul.
6. Valider les champs, unités, timestamps et valeurs hors plage.
7. Déclarer séparément la donnée transmise et l’entrée réellement consommée.
8. Exécuter le modèle versionné.
9. Générer un reçu qui distingue intégrité logicielle, qualité des données et comparaison expérimentale.
10. Archiver les anomalies et l’incertitude sans les corriger silencieusement.

## Critère de conclusion

Le résultat peut établir une cohérence logicielle et une comparaison documentée. Il ne devient une validation métrologique que si une procédure et une référence indépendantes le permettent.

Le statut actuel est `NOT TESTED` et aucun partenaire n’a confirmé sa participation.
