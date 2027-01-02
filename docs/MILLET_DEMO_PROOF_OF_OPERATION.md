# Preuve de fonctionnement — démonstrateur scientifique mil

> Démonstrateur technique utilisant des données synthétiques fictives. Les résultats présentés ne constituent pas des résultats expérimentaux réels ni une validation scientifique ou institutionnelle de l'ISRA.

## Objectif

Documenter, étape par étape, le fonctionnement réel du démonstrateur mil livré dans la tâche précédente (branche `feat/imt-millet-scientific-demo`, commits `4b5187d` + `fd17e1a`), en distinguant strictement les niveaux de preuve. Aucun mock n'est présenté comme une intégration réelle.

## Architecture

Aucune table nouvelle. Le parcours réutilise : projets/indicateurs du module monitoring, protocoles immuables et expérimentations (chaîne organisation → projet → protocole → expérimentation → schéma), contrat `imt-scientific-dataset.v1`, pipeline d'ingestion CSV existant (anomalies, reçu SHA-256, chaîne d'événements, idempotence), repositories mémoire/PostgreSQL existants. Le code nouveau est le package `industrial_measurement_traceability/millet_demo/` et des extensions additives dans `supabase_api.py`. Le classeur est converti en CSV texte puis soumis au pipeline inchangé ; l'original n'est jamais modifié.

## Parcours et preuves, étape par étape

| # | Étape | Fonctionnalité / endpoint | Entrée → Sortie | Identifiants / provenance | Preuve | Limites |
|---|---|---|---|---|---|---|
| 1 | Organisation | Onboarding existant (`imt.profiles`) | Compte membre → contexte organisationnel | `organization_id` résolu serveur | Tests d'isolation (backend) | Pas de création arbitraire d'owner |
| 2 | Projet | `POST /api/v1/millet-demo/seed` (écriture) | Compte membre → projet `ISRA-DEMO-MIL-001` | `project_id` | Test e2e backend, CI | Compteurs mémoire |
| 3 | Protocole | Seed via service protocoles | `PROT-MIL-FERT-001` v1.0.0 → SHA-256, immuable | `protocol_id`, `protocol_sha256` | Doublon de version → 409 prouvé | Aucune dose recommandée |
| 4 | Schéma | Seed via service schémas | 19 variables → `mil.fertilization-2026` v1.0.0 | `scientific_schema_id`, `schema_sha256` | Contrat `imt-scientific-dataset.v1` | Bornes de plausibilité documentées |
| 5 | Expérimentation | Seed via service expérimentations | `EXP-MIL-001` liée projet + protocole + schéma | `experiment_id` | FK composites PG (validation locale) | — |
| 6 | Fichier Excel | `GET /api/v1/millet-demo/workbook` + générateur CLI | Graine `20261231` → classeur 5 feuilles + CSV | SHA-256 CSV reproductible (`3df34277…`) | Génération rejouée à l'identique | Le xlsx dépend de la date de génération |
| 7 | Inspection | `POST /api/v1/imports/inspect` | Upload → feuilles, en-têtes, aperçus | — (sans persistance) | Test e2e | Lecture seule |
| 8 | Import | `POST /api/v1/imports` (multipart, `excel_sheet`) | Feuille `EXPERIMENTAL_DATA` → 80/80 acceptées, `PASS` | `import_id`, SHA-256 du xlsx, feuille, transformations tracées | Test e2e + `verify` → `VERIFIED` (intégrité uniquement) | Formules lues en valeurs calculées |
| 9 | Contrôle qualité | `GET /api/v1/imports/{id}/quality` | Records stockés → `WARNING` | Rapport recalculable depuis les records | 8 outliers IQR signalés **et conservés**, 0 correction/suppression | Seuils documentés, jamais universels |
| 10 | Analyse statistique | `POST /api/v1/imports/{id}/analysis` (écriture) | Records importés → descriptives + ANOVA BCR | Provenance complète (import, SHA, schéma, méthode, versions) | F(3,12)=0,482, p≈0,701 ; Tukey non calculé, motif explicite | `INCONCLUSIVE` si conditions non remplies |
| 11 | Suivi-évaluation | `GET /api/v1/millet-demo/projects/{id}/indicators` | Imports/records/analyses → indicateurs calculés | Codes `MIL-*`, `value_origin` | 20 parcelles, complétude 1,0, traçabilité 1,0 | Compteurs d'analyses en mémoire |
| 12 | Rapport PDF | `POST /api/v1/imports/{id}/report-pdf` (écriture) | Données stockées → PDF 9 parties | SHA-256 du rapport en en-tête `X-Report-SHA256` | HTTP 200, `%PDF-`, graphique depuis les moyennes calculées | Le SHA ne peut pas figurer dans le document lui-même |

## Niveaux de test réellement exécutés

1. **Test unitaire** : suites backend existantes + `tests/test_millet_demo_e2e.py` (4 tests). Exécuté.
2. **Test d'intégration** : parcours complet via `TestClient` sur le service réel (repository mémoire). Exécuté.
3. **Test PostgreSQL local** : non-régression des scripts de validation des migrations existants (schémas scientifiques, protocoles) sur PostgreSQL 16 local. Exécuté — aucune migration nouvelle dans cette tâche.
4. **Test repository mémoire** : l'ensemble du parcours ci-dessus. Exécuté.
5. **Test API** : endpoints réels via `TestClient` (permissions viewer 403, isolation inter-tenant 404, idempotence). Exécuté.
6. **Test frontend** : `frontend/src/lib/millet-demo.test.ts` (3 tests) + page `/demos/millet-scientific-project`. Exécuté.
7. **Test end-to-end** : chaîne complète seed → classeur → inspection → import → qualité → analyse → indicateurs → PDF, rejouée en test automatisé et en CI. Exécuté.
8. **Test Supabase staging réel** : **non exécuté** — aucun accès à un projet Supabase dans cet environnement. Ne pas annoncer d'intégration Supabase réelle testée.

## Résultats réels obtenus (jeu généré, graine 20261231)

- Import : 80 lignes acceptées sur 80, statut `PASS`, reçu `VERIFIED`.
- Qualité : `WARNING` (8 valeurs atypiques IQR signalées et conservées ; 0 doublon ; 0 hors bornes).
- ANOVA BCR : conditions satisfaites (Shapiro, Levene), F(3,12) = 0,482, p ≈ 0,701, eta² partiel ≈ 0,108 → Tukey non calculé (comportement correct : le générateur n'encode aucun effet de traitement).
- Indicateurs : 20 parcelles installées/observées, complétude finale 1,0, proportion traçable 1,0, hauteur finale moyenne ≈ 154,0 cm.
- Suites : backend 231 tests OK (4 ignorés préexistants), frontend 48/48, CI 3/3 jobs en succès (run `53265479558`).

## Limites

- Compteurs de contrôles/analyses en mémoire du processus (réinitialisés au redémarrage).
- Formules Excel lues via `data_only=True` : une formule jamais calculée vaut vide.
- L'empreinte du classeur dépend de la date de génération inscrite en métadonnée ; le CSV est reproductible à l'octet.
- `VERIFIED` atteste l'intégrité des empreintes, jamais une validation scientifique.

## Éléments non testés

- Staging Supabase réel (niveau 8 ci-dessus).
- Persistance PostgreSQL du parcours démo complet (les validations PG portent sur les migrations et les contraintes, pas sur un import démo rejoué en base réelle de bout en bout).

## Conclusion technique

Le démonstrateur fonctionne de bout en bout sur l'architecture existante, avec une provenance complète et aucune donnée présentée comme réelle. Décision : **PARTIALLY_READY** tant que le niveau 8 (staging Supabase réel) n'a pas été exécuté.
