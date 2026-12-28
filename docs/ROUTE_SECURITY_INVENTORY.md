# Inventaire de sécurité des routes IMT

| Surface | Accès établi dans ce checkout | État de vérification |
|---|---|---|
| `POST /api/v1/imports` | JWT vérifié, organisation résolue côté serveur, profil actif exact requis pour écrire; viewer refusé | Test local mémoire ajouté |
| `GET /api/v1/imports` et détails/records/anomalies/report/receipt | JWT + tenant actif; repository filtré par `organization_id` | Suite locale baseline et isolation existante |
| `POST /api/v1/imports/{id}/verify` | Vérification d’écriture requise, les viewers sont refusés | Test local mémoire ajouté |
| `GET /api/v1/monitoring/*` | JWT + organisation active; requêtes scopées au tenant | Suite locale existante |
| `POST /api/v1/monitoring/projects`, `/indicators`, `/observations`, `/data-sources`, `/demo/seed` | Profil actif exact; viewer refusé | Test local ciblé sur projet, pas chaque handler |
| PostgREST direct sur schéma `imt` | Migration proposée: DML `authenticated` révoqué, lecture conserve RLS | Non vérifié sur Supabase |
| Storage bucket `imt-imports` | Migration proposée: écritures authentifiées interdites, backend `service_role` | Non vérifié sur Supabase |
| API B2 historique | Surface historique indépendante, non couverte par les routes `/api/v1` examinées ici | Revue dédiée requise avant production |

## Prochaines vérifications obligatoires

Sur un projet staging identifié, vérifier les versions et effets de toutes les migrations, grants hérités, RLS et toutes les politiques Storage; exécuter des requêtes directes authentifiées pour les cas membre/viewer/tenant étranger; tester lecture et mutation PostgREST et opérations Storage. Un code HTTP 200 seul ne démontre pas l’isolation: vérifier le contenu tenant, l’absence de mutation interdite et les effets persistés.
