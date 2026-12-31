# Industrial Measurement Traceability

IMT est une plateforme indépendante de traçabilité, de qualité, d’intégrité et de vérification de données de mesure, expérimentales et de suivi-évaluation. Elle conserve un noyau de validation et de preuves pour les mesures industrielles et prépare des modèles configurables pour plusieurs disciplines scientifiques. IMT n’est pas un système officiel de l’ISRA et aucune donnée réelle de l’ISRA n’est incluse dans ce dépôt.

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

## Application web et état réel

Le frontend Next.js est dans `frontend/`. Les imports CSV authentifiés, le monitoring et l’onboarding sont raccordés à des contrats FastAPI versionnés dans le code. Les routes Mesures, Traçabilité, Intégrité, Exécutions et MetroPT-3 restent en partie des archives ou démonstrations locales lorsqu’aucun endpoint live consommé n’est prouvé. Les sondes `/health` et `/ready` ne prouvent ni les permissions métier ni l’application effective des migrations distantes.

L’audit vérifié des 16 pages est dans [`docs/ISRA_PHASE1_PAGE_AUDIT.md`](docs/ISRA_PHASE1_PAGE_AUDIT.md). La cible fonctionnelle est décrite dans [`docs/ISRA_RESEARCH_EVALUATION_FOUNDATION.md`](docs/ISRA_RESEARCH_EVALUATION_FOUNDATION.md). La route locale `/demos/isra-research-evaluation` permet de sélectionner et lire un CSV ou un XLSX fictif, de contrôler les cellules et de calculer des statistiques descriptives ainsi qu’une ANOVA en blocs pour le rendement. Le [guide utilisateur](docs/ISRA_DEMO_MILLET_GUIDE.md) décrit les étapes et limites. Cet import reste uniquement dans le navigateur : il ne crée ni import persistant, ni historique backend, ni rapport PDF serveur. Aucun déploiement de cette démonstration n’est déclaré.

## Moteur CSV P0

Le CLI `imt-csv-import` ingère un fichier CSV supervisé par une spécification JSON : mapping de colonnes typé, normalisation d’unités explicites, compteurs `row_count` / `accepted_count` / `rejected_count`, comparaison mesure/référence en unité commune, rapport JSON horodaté par empreinte SHA-256 vérifiable de façon autonome, et écriture atomique des rapports. Les règles complètes sont dans `docs/CSV_INGESTION_P0.md` ; un exemple reproductible est dans `examples/synthetic_csv/`.

## Périmètre et limites

Le stockage mémoire du noyau et du moteur CSV reste réservé aux tests et aux démonstrations locales. L’API de production versionnée utilise FastAPI, Supabase Auth, PostgreSQL et des repositories organisation-scopés, mais l’état d’un déploiement cloud donné, les migrations réellement appliquées et les grants/RLS effectifs doivent être vérifiés séparément. Les empreintes SHA-256 garantissent l’intégrité relative du contenu couvert, pas l’authenticité ni l’immutabilité. Voir `docs/LIMITATIONS.md`.
