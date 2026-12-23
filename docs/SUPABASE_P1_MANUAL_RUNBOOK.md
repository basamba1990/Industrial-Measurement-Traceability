# IMT P1 — Runbook SQL Editor (exécution manuelle, projet `ugiklcufbucfrjwdvzof` uniquement)

Ce document donne tout le nécessaire pour terminer l’intégration réelle sur Supabase Cloud depuis le SQL Editor du dashboard, sans communiquer aucun secret dans la conversation. Branche : `feat/supabase-p1-foundation`. Commits : `3c0e046` (fondation P1) puis `aeb2e37` (correctif d’ordre de création des fonctions). `main` n’est pas modifié.

## Étape 0 — Vérifier le projet cible

Ouvrez le dashboard, sélectionnez **exactement** le projet « Industrial-Measurement-Traceability's Project » (référence `ugiklcufbucfrjwdvzof`, région eu-north-1). Ne touchez jamais au projet KORTRADE-TRACE. Allez dans **SQL Editor → New query**.

## Étape 1 — Inventaire préalable (lecture seule)

```sql
select schemaname, tablename
from pg_tables
where schemaname not in ('pg_catalog', 'information_schema')
order by 1, 2;

select * from supabase_migrations.schema_migrations order by version;
```

Si le schéma `imt` existe déjà partiellement, les migrations ci-dessous sont idempotentes : elles ne créent que les objets manquants et ne suppriment aucune donnée.

## Étape 2 — Migration 1 : fondation `imt`, RLS

Collez **tout** le fichier `supabase/migrations/20261223000001_imt_foundation.sql` (commit `aeb2e37`) et cliquez sur **Run**. Elle crée le schéma `imt`, les huit tables `organizations`, `profiles`, `imports`, `import_records`, `anomalies`, `trace_events`, `trace_receipts`, `idempotency_records`, les fonctions d’appartenance `imt.current_org_ids()` et `imt.is_org_member(uuid)`, les index, les déclencheurs `updated_at`, les `GRANT` et active la RLS avec les politiques par organisation sur les huit tables. Le correctif `aeb2e37` ajoute `set check_function_bodies = off/on` autour des fonctions, car elles référencent `imt.profiles` créé plus bas dans le même script. Aucune politique n’autorise le rôle `anon` ; le provisionnement des profils reste réservé au backend.

## Étape 3 — Migration 2 : bucket Storage privé

Collez ensuite **tout** le fichier `supabase/migrations/20261223000002_imt_storage_bucket.sql` et cliquez sur **Run**. Elle crée le bucket `imt-imports` avec `public = false`, limite 25 Mio et types CSV/texte/JSON/Markdown autorisés, puis les quatre politiques `storage.objects` limitées aux organisations actives de l’utilisateur (premier segment du chemin). Le bucket ne doit jamais passer en public.

## Étape 4 — Vérifications schéma, RLS et bucket

```sql
-- Huit tables attendues dans le schéma imt
select tablename from pg_tables where schemaname = 'imt' order by 1;

-- RLS active sur les huit tables (rowsecurity = true attendu partout)
select relname, relrowsecurity
from pg_class
where relnamespace = 'imt'::regnamespace
order by 1;

-- Politiques par table
select tablename, policyname, cmd, roles
from pg_policies
where schemaname = 'imt'
order by 1, 2;

-- Bucket privé
select id, name, public, file_size_limit, allowed_mime_types
from storage.buckets
where id = 'imt-imports';

-- Politiques Storage du bucket
select policyname, cmd, roles
from pg_policies
where schemaname = 'storage' and tablename = 'objects'
order by 1;
```

Résultat attendu : huit tables, `rowsecurity = true` sur chacune, des politiques `*_member_select/insert/update/delete` scopées par `imt.is_org_member`, bucket `imt-imports` avec `public = false`, et quatre politiques `imt_imports_member_*` sur `storage.objects`.

## Étape 5 — Deux utilisateurs de test et deux organisations

Créez deux utilisateurs dans **Authentication → Users** (ou par SQL avec `auth.users`, en choisissant des mots de passe forts que vous ne communiquerez pas ici) : utilisateur A et utilisateur B. Récupérez leurs UUID depuis **Authentication → Users**. Puis, dans le SQL Editor :

```sql
insert into imt.organizations (id, name) values
  ('11111111-1111-1111-1111-111111111111', 'Organisation A (test P1)'),
  ('22222222-2222-2222-2222-222222222222', 'Organisation B (test P1)')
on conflict (id) do nothing;

insert into imt.profiles (user_id, organization_id, role, is_active) values
  ('UUID_UTILISATEUR_A', '11111111-1111-1111-1111-111111111111', 'owner', true),
  ('UUID_UTILISATEUR_B', '22222222-2222-2222-2222-222222222222', 'owner', true)
on conflict (organization_id, user_id) do nothing;
```

Remplacez `UUID_UTILISATEUR_A` et `UUID_UTILISATEUR_B` par les vrais UUID Auth. N’utilisez jamais `user_metadata` pour l’autorisation : seule `imt.profiles` compte.

## Étape 6 — Test d’isolation réel A/B

Connectez-vous successivement avec A puis B (ou via l’API Auth pour obtenir leurs jetons, côté backend uniquement). Avec le jeton de A, créez un import via le backend P1 ou insérez une ligne dans `imt.imports` pour l’organisation A. Vérifiez ensuite que B, authentifié, ne voit rien :

```sql
-- Exécuté en tant qu’utilisateur B authentifié (JWT B) :
select count(*) from imt.imports;        -- attendu : 0
select count(*) from imt.import_records; -- attendu : 0
select count(*) from imt.anomalies;      -- attendu : 0
```

Et en tant que A, les mêmes requêtes doivent retourner les lignes de A. Un accès direct par B à l’`import_id` de A doit échouer ou retourner zéro ligne, jamais les données de A. Ne désactivez jamais la RLS pour ce test.

## Étape 7 — Storage : upload/download et permissions

Avec le jeton de A, téléversez un petit CSV synthétique dans le bucket `imt-imports` au chemin `<org_a>/<import_id>/synthetic.csv` (Storage → `imt-imports` → Upload, ou via l’API Storage avec le JWT de A). Vérifiez que le téléchargement avec le jeton de A réussit, que celui avec le jeton de B échoue, et qu’aucune URL publique ne fonctionne (bucket privé : seuls des URLs signées courtes émises par le backend sont valides). Vérifiez aussi que le chemin de l’organisation B est inaccessible à A.

## Étape 8 — Persistance PostgreSQL de bout en bout

Lancez le backend P1 avec `IMT_SUPABASE_DB_URL` pointant sur le pooler Supabase (mode session, port 6543, côté serveur uniquement) et le dépôt PostgreSQL, puis importez le CSV synthétique `examples/synthetic_csv/input.csv` avec `spec.json` via `POST /api/v1/imports`. Vérifiez dans le SQL Editor que les lignes apparaissent dans `imt.imports`, `imt.import_records`, `imt.anomalies`, `imt.trace_events` et `imt.trace_receipts` avec les SHA-256 attendus, puis appelez `POST /api/v1/imports/{import_id}/verify` et confirmez `VERIFIED`. SHA-256 reste un contrôle d’intégrité, ni signature ni preuve d’immuabilité.

## Ce qu’il faut me rapporter

Collez-moi les résultats bruts des requêtes des étapes 4 et 6 (noms de tables, `rowsecurity`, politiques, `public` du bucket, comptages A/B) et le résultat de l’étape 7. Je classerai alors chaque composant IMPLEMENTED / PARTIALLY IMPLEMENTED / NOT IMPLEMENTED sur preuve réelle. Aucun déploiement public avant cette vérification.
