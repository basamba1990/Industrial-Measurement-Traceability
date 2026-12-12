# Limites du rejeu historique MetroPT-3

Run-006 prouve un chemin logiciel de traçabilité sur une donnée publique réelle. Il ne constitue pas une expérience scientifique ou une validation d’un modèle prédictif.

## Limites de mesure et de modèle

Le runner est un harnais d’identité déterministe. Il consomme le JSON canonique, produit `identity_trace_harness` et restitue la valeur normalisée. Il n’est ni un modèle prédictif, ni une simulation, ni une estimation de l’état d’un compresseur.

La conversion de `53.60000000000001 degC` en `326.75 K` vérifie le contrat logiciel d’unité. Aucun étalonnage du capteur, certificat, budget d’incertitude, comparaison à un étalon ou analyse de tolérance n’est associé à cet échantillon. La validation métrologique reste INCONCLUSIVE.

Aucun équipement n’a été connecté et aucune mesure physique n’a été prise pendant l’exécution. La validation physique reste INCONCLUSIVE.

## Limites temporelles

Le fuseau horaire du timestamp source n’est pas documenté. Le rejeu ne peut donc pas établir l’instant UTC de l’observation, mesurer son âge absolu ou calculer un retard de livraison. Ces contrôles sont explicitement `NOT_APPLICABLE` en mode historique.

Le premier échantillon n’a pas de prédécesseur. Son intervalle relatif vaut donc `null`. L’audit complet relève 351 intervalles supérieurs au seuil de 20 secondes; ils restent conservés et signalés.

## Limites de stockage et de portée

Le magasin d’événements est en mémoire. Les hashes chaînés et leur vérification détectent les modifications présentes dans le reçu relu, mais le système ne signe pas le reçu, ne l’ancre pas hors processus et ne fournit pas de stockage durable.

Le rejeu exécute un seul échantillon. Il ne mesure ni la performance d’un modèle, ni sa généralisation, ni un taux de défaillance. L’audit de tout le CSV décrit la structure et les intervalles, sans lancer une inférence sur chaque ligne.

## Classification à clarifier

Le reçu conserve une discordance entre `status: VERIFIED_SOFTWARE_TRACE` et `verification_classification: PARTIALLY_IMPLEMENTED`. Le rapport de rejeu s’appuie sur les événements et les hashes vérifiables pour qualifier le PASS logiciel, et conserve la discordance comme limite de la classification produite.

À la demande de la propriétaire, le code, les rapports et les artefacts de run-006 sont publiés dans le dépôt source GitHub public. Le CSV brut n’y est pas inclus. Aucun déploiement ni validation physique n’a été effectué.
