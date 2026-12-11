# Rapport d’exécution des tests

## Commande exécutée

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

La commande a été exécutée depuis la racine du dépôt indépendant le 11 décembre 2026.

## Résultat observé

La commande s’est terminée avec le code de sortie `0`.

```text
Ran 25 tests in 0.021s
OK
EXIT_CODE=0
```

Les 25 tests ont tous réussi. La suite inclut les tests initiaux et les tests adversariaux ajoutés pendant la Phase 2 et la revue finale. Elle vérifie la validation des mesures, la normalisation, les doublons, la chaîne d’événements, la canonicalisation, le verrou avant exécution, les preuves d’entrée et de sortie, la robustesse des reçus face aux champs malformés et l’isolation entre propriétaires.

Les fixtures sont synthétiques et les runners sont des doubles de test. Aucun service externe, aucune base de données, aucun équipement industriel, aucun capteur et aucune donnée de production n’ont été contactés.

Ce résultat valide les comportements logiciels couverts par ces tests dans le noyau local. Il ne constitue pas une qualification industrielle, une validation de capteur, une preuve d’exactitude physique ou d’étalonnage, une persistance immuable de production ou une attestation indépendante du fonctionnement interne d’un modèle réel.
