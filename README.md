# Industrial Measurement Traceability

Noyau Python de validation, d’intégrité et de traçabilité des mesures industrielles, du contrat de mesure jusqu’à son utilisation déclarée par un modèle.

```text
industrial_measurement_traceability/
├── core/            # service de trace, validation, historique, unités
├── csv_ingestion/   # ingestion CSV supervisée P0 (CLI imt-csv-import)
├── integrity/       # canonicalisation JSON et empreintes
├── interfaces/      # contrats de stockage et d’exécution de modèle
├── models/          # contrats de données (TraceReceipt, ModelResult)
├── storage/         # frontière PostgreSQL et sauvegarde SQLite
└── http_api.py      # API HTTP IMT -> QHP (SQLite durable)
tests/
docs/
contracts/
examples/
```

## Exécuter les tests

Depuis la racine du projet :

```bash
pip install -e '.[test]'
python3 -m unittest discover -s tests -v
```

Les fixtures sont synthétiques. Aucun test ne contacte une base distante, un service externe ou un équipement industriel ; quatre tests d’intégration sur données MetroPT-3 réelles sont ignorés sauf si `METROPT3_CSV` et `METROPT3_ARCHIVE` sont définis.

## Moteur CSV P0

Le CLI `imt-csv-import` ingère un fichier CSV supervisé par une spécification JSON : mapping de colonnes typé, normalisation d’unités explicites, compteurs `row_count` / `accepted_count` / `rejected_count`, comparaison mesure/référence en unité commune, rapport JSON horodaté par empreinte SHA-256 vérifiable de façon autonome, et écriture atomique des rapports. Les règles complètes sont dans `docs/CSV_INGESTION_P0.md` ; un exemple reproductible est dans `examples/synthetic_csv/`.

## Périmètre et limites

Le stockage mémoire du noyau et du moteur CSV est réservé aux tests et aux démonstrations locales : ni durabilité, ni concurrence, ni authentification multi-utilisateur. L’API HTTP utilise un SQLite local durable. La frontière PostgreSQL refuse toute connexion tant que le schéma cible n’est pas formellement validé ; aucune intégration Supabase n’est implémentée. Les empreintes SHA-256 garantissent l’intégrité relative du contenu couvert, pas l’authenticité ni l’immutabilité. Voir `docs/LIMITATIONS.md`.
