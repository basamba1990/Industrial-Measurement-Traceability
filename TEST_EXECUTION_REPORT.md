# Rapport d’exécution des tests

## Commande exécutée

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

## Résultat observé

La commande s’est terminée avec le code de sortie `0`.

```text
Ran 14 tests in 0.004s
OK
```

Les 14 tests synthétiques couvrent les 12 scénarios obligatoires, ainsi que la stabilité de canonicalisation/SHA-256 et l’isolation de lecture entre propriétaires. Les fixtures portent `synthetic` ou sont des doubles de test. Aucun service externe, aucune base de données et aucun équipement industriel n’a été contacté.

Ce résultat valide le comportement logiciel testé du noyau local. Il ne constitue pas une qualification industrielle, une validation de capteur, une preuve métrologique ou une attestation indépendante du fonctionnement interne d’un modèle réel.
