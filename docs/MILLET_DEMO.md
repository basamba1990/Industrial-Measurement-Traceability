# Démonstrateur scientifique mil — IMT

> **DONNÉES SYNTHÉTIQUES FICTIVES — DÉMONSTRATION TECHNIQUE. AUCUN RÉSULTAT EXPÉRIMENTAL RÉEL DE L'ISRA.**
>
> Toutes les valeurs de cette démonstration sont générées par un script reproductible à graine fixe. Aucune dose n'est présentée comme une recommandation scientifique et aucun statut informatique (par exemple `VERIFIED` pour l'intégrité des empreintes) ne vaut validation scientifique.

## Objet

Démontrer de bout en bout, sur l'architecture IMT existante (sans système parallèle ni migration nouvelle), le parcours complet d'un projet expérimental fictif de mil au Sénégal : organisation de test → projet → protocole immuable → schéma scientifique → expérimentation → classeur Excel réel → import lié avec provenance → contrôle qualité catégorisé → analyse statistique reproductible → indicateurs de suivi-évaluation calculés → rapport PDF généré depuis les données stockées.

## Architecture réutilisée

Aucune table nouvelle n'a été créée. La démonstration réutilise : les projets et indicateurs du module monitoring, les protocoles immuables et expérimentations (chaîne organisation → projet → protocole → expérimentation → schéma), le contrat `imt-scientific-dataset.v1`, le pipeline d'ingestion CSV existant (anomalies, reçu SHA-256, chaîne d'événements, idempotence), les repositories mémoire/PostgreSQL existants et leurs contrôles d'organisation (profil serveur, `X-Organization-Id` jamais preuve d'autorisation, isolation inter-tenant).

Le nouveau code se limite au package `industrial_measurement_traceability/millet_demo/` (`definitions.py`, `generate_dataset.py`, `excel_io.py`, `quality.py`, `statistics.py`, `monitoring_demo.py`, `report_pdf.py`, `seed.py`) et à des extensions additives dans `supabase_api.py` (branche Excel de l'import, endpoints de lecture/analyse démo). Le générateur historique `scripts/create_isra_millet_demo.py` n'est pas modifié.

## Installation

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[test,demo]'
cd frontend && corepack pnpm install --frozen-lockfile
```

Les dépendances `openpyxl`, `scipy` et `reportlab` sont déclarées dans les extras `test` et `demo` de `pyproject.toml` ; la CI les installe via l'extra `test`.

## Génération du jeu de données

```bash
python3 -m industrial_measurement_traceability.millet_demo.generate_dataset
```

Produit dans `artifacts/millet-demo/` : `ISRA-DEMO-MIL-001_donnees.xlsx` (5 feuilles : `METADATA`, `EXPERIMENTAL_DATA`, `VARIABLE_DICTIONARY`, `OBSERVATION_LOG`, `PROTOCOL_REFERENCE`), le CSV équivalent et `provenance.json` (graine `20261231`, SHA-256 des deux fichiers, comptages). Le générateur n'encode **aucune différence moyenne entre traitements** : les codes de traitement n'entrent pas dans l'équation des variables de résultat ; toute différence observée provient de la variation aléatoire reproductible documentée. Le CSV est reproductible à l'octet ; le classeur dépend de la date de génération inscrite en métadonnée.

## Parcours d'exécution

1. Créer une organisation de test explicite et un utilisateur membre (onboarding existant) — jamais de contournement des memberships réels.
2. `POST /api/v1/millet-demo/seed` (rôle d'écriture requis) : projet `ISRA-DEMO-MIL-001`, protocole affiché `PROT-MIL-FERT-001` v1.0.0 (code stocké `prot-mil-fert-001`), schéma `mil.fertilization-2026` v1.0.0, expérimentation `EXP-MIL-001`. Idempotent ; un doublon de version de protocole répond 409.
3. `GET /api/v1/millet-demo/workbook` : classeur généré par le backend.
4. `POST /api/v1/imports/inspect` : lecture réelle multi-feuilles avec aperçu, sans persistance.
5. `POST /api/v1/imports` (multipart) avec `excel_sheet`, `project_id`, `scientific_schema_id`, `experiment_id`, `protocol_id` et le mapping démo : la feuille choisie est convertie en CSV texte puis soumise au pipeline existant. L'empreinte SHA-256 du `.xlsx` original, la feuille et les transformations sont tracées en métadonnées et dans le reçu ; l'original n'est jamais modifié.
6. `POST /api/v1/imports/{id}/verify` : cohérence interne des empreintes uniquement.
7. `GET /api/v1/imports/{id}/quality` : contrôle catégorisé calculé depuis les records stockés, sans correction ni suppression.
8. `POST /api/v1/imports/{id}/analysis` (écriture requise) : descriptives, ANOVA BCR conditionnelle, Tukey seulement si l'ANOVA est significative et les hypothèses satisfaites, sinon `INCONCLUSIVE` motivé.
9. `GET /api/v1/millet-demo/projects/{project_id}/indicators` : indicateurs calculés (parcelles, complétude, anomalies, rendements, hauteur, traçabilité).
10. `POST /api/v1/imports/{id}/report-pdf` : PDF en 9 parties, SHA-256 retourné en en-tête `X-Report-SHA256` (il ne peut pas figurer dans le document lui-même).

Interface : page `/demos/millet-scientific-project` (états dérivés des réponses réelles), plus le champ `excel_sheet` accepté par la page Imports existante.

## Limites connues

- Les compteurs d'analyses et de contrôles qualité sont en mémoire du processus (non persistés en base) : ils se réinitialisent au redémarrage.
- Le parcours a été prouvé sur le repository mémoire, en PostgreSQL local (non-régression des scripts existants, aucune migration nouvelle) et en CI. **Le staging Supabase réel n'a pas été exécuté faute d'accès** : ne pas annoncer d'intégration Supabase réelle testée pour cette démo.
- Les formules Excel sont lues via `data_only=True` : une formule jamais calculée par Excel vaut vide et sera signalée par les règles de complétude.
- Aucune PR, fusion ou déploiement n'est effectué par cette tâche.

Voir aussi `docs/MILLET_DATA_DICTIONARY.md`, `docs/MILLET_STATISTICAL_METHODS.md` et `docs/MILLET_ACCEPTANCE_TESTS.md`.
