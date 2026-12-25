# Monitoring & Evaluation — Research Projects

Extension métier intégrée à IMT (et non application indépendante) pour le
suivi-évaluation des projets de recherche. Les données métrologiques et les
indicateurs de suivi-évaluation restent des domaines séparés ; aucun modèle
métrologique n’est modifié par ce module.

## Audit de l’existant (réalisé avant modification)

- Frontend : Next.js 16.5.1 / React 19.3.1 (App Router), Vitest, ESLint,
  TypeScript ; navigation centralisée dans `frontend/src/components/app-shell.tsx`.
- Backend : FastAPI (`create_supabase_app`), authentification Supabase Auth,
  organisation résolue côté serveur depuis `imt.profiles`
  (`403 no_organization_membership` sans profil actif).
- Stockage : `MemoryIMTRepository` (tests) et `SupabaseIMTRepository`
  (PostgreSQL), tous deux scopés par `organization_id`.
- Base : schéma `imt`, RLS membre via `imt.is_org_member()` ; la politique
  `profiles_member_update` a déjà été retirée par la migration lockdown
  `20261224221450_lockdown_profile_updates`.
- Tests : suite Python `unittest` (163 tests) et Vitest (25 tests) verts
  avant l’ajout du module.

## Pages

| Route | Contenu |
| --- | --- |
| `/monitoring` | Vue d’ensemble : compteurs, atteinte moyenne, atteinte par indicateur, comparaison régionale, amorçage démo |
| `/monitoring/projects` | Gestion des projets (code, nom, région, statut) |
| `/monitoring/indicators` | Indicateurs : cible, réalisé, écart, taux d’atteinte, bandes qualitatives, évolution temporelle |
| `/monitoring/data` | Couverture des données de suivi par projet (observations exposées par l’API) |
| `/monitoring/quality` | Journal des anomalies : valeurs manquantes, doublons, formats, incohérences, atteinte > 100 % |
| `/monitoring/reports` | Résumé + exports CSV authentifiés |

## API (`/api/v1/monitoring`)

Authentification Bearer + organisation résolue serveur, identique à la
surface imports. Une ligne d’une autre organisation renvoie 404 (jamais de
fuites inter-organisations).

- `GET /overview` — roll-up projets/indicateurs/régions + statistiques descriptives
- `GET|POST /projects`, `GET /projects/{id}`
- `GET|POST /indicators` — résumés avec taux d’atteinte calculés serveur
- `GET /observations`, `GET /data-sources`
- `GET /quality` — détection à la volée des anomalies
- `POST /demo/seed` — crée les données synthétiques démo (idempotent)
- `GET /export/{kind}.csv` — projects, indicators, observations, data_sources, quality_issues

## Modèle de données

Migration additive `supabase/migrations/20261223000003_imt_monitoring.sql`
(à appliquer après accord explicite) :

- `imt.monitoring_projects` (code unique par organisation, statut contraint)
- `imt.monitoring_data_sources`
- `imt.monitoring_indicators` (FK composites vers projet/source **de la même organisation**)
- `imt.monitoring_observations`
- `imt.monitoring_quality_issues` (codes/sévérités contraints)

Chaque table porte `organization_id`, `is_demo`, `created_at`, `updated_at`
(trigger `imt.set_updated_at()`), des index par organisation, des grants
`authenticated`/`service_role`, `revoke all` pour `anon`, et des politiques
RLS membre (select/insert/update/delete) via `imt.is_org_member()`.
Aucune table ni politique existante n’est altérée.

## Mode démonstration

`POST /api/v1/monitoring/demo/seed` insère, pour l’organisation de
l’utilisateur connecté uniquement, un jeu synthétique clairement fictif :
codes `DEMO-*`, noms « données fictives », lignes marquées `is_demo = true`.
Il n’est attribué à aucune organisation réelle et ne contient pas de données
d’un tiers. Quelques anomalies volontaires (valeur manquante, doublon,
atteinte > 100 %) illustrent la page Qualité.

## Sécurité

- Aucune clé `service_role` côté navigateur ; les écritures passent par le
  backend FastAPI.
- L’organisation n’est jamais choisie par le client ; `user_metadata`
  n’est jamais utilisé pour autoriser.
- RLS inchangée pour les tables existantes ; nouvelles politiques limitées
  aux membres de l’organisation.
- Aucune migration n’a été appliquée en production pendant cette tâche.

## Tests

- Python : `tests/test_monitoring.py` (12 tests) — calculs purs, détection
  qualité, API, refus 401, isolation A/B (404 inter-organisations), rejet
  d’un indicateur rattaché à un projet étranger, export CSV.
- Suite complète : 163 tests Python + 25 Vitest, TypeScript, ESLint et
  build Next.js verts ; smoke test HTTP sur les routes existantes et
  monitoring.

## Limites connues (étapes suivantes)

1. **Migration non appliquée** : le backend de production exige
   `20261223000003_imt_monitoring.sql` avant tout usage réel ; ne pas
   déployer avant accord explicite.
2. **Exports Excel/PDF** : seul le CSV est implémenté ; la page Rapports
   l’indique honnêtement (aucun faux export).
3. **Page Données** : lecture seule (couverture par projet) ; la création
   d’observations/sources via l’UI reste à brancher sur les endpoints déjà
   disponibles côté API.
4. **Tests live** : l’isolation est prouvée en mémoire (tests) ; elle doit
   être revalidée avec deux comptes réels après déploiement de la migration.
