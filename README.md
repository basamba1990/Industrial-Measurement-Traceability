# Industrial Measurement Traceability

Noyau Python autonome pour la validation, l’intégrité et la traçabilité d’une mesure jusqu’à son utilisation déclarée par un modèle.

Cette première phase est indépendante de Quantum-Hybrid-PINN et fonctionne avec la bibliothèque standard Python uniquement.

```text
industrial_measurement_traceability/
├── core/
├── integrity/
├── interfaces/
└── models/
tests/
docs/
```

## Exécuter les tests

Depuis la racine du projet :

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

Les fixtures sont synthétiques et portent le marqueur `synthetic`. Aucun test ne contacte une base, un service externe ou un équipement industriel.

## Périmètre

Le stockage mémoire est un adaptateur de test. Les intégrations industrielles, la persistance durable, l’authentification, les API et les déploiements sont hors périmètre de cette phase.
