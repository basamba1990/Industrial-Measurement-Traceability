# Fondation multi-tenant/RBAC IMT

## Résumé

L’API IMT résout d’abord l’utilisateur depuis le bearer token, puis l’organisation active autorisée côté serveur. Cette branche ajoute une lecture exacte du profil actif `(user_id, organization_id)` dans les repositories mémoire et PostgreSQL. L’écriture des endpoints applicatifs est refusée au rôle `viewer`; les rôles reconnus sont `owner`, `admin`, `member` et `viewer`.

Les mutations couvertes sont la création d’import, la vérification d’import (qui modifie l’état persistant), et les routes Monitoring de création de projets, indicateurs, observations, sources de données et seed de démonstration. Les routes de lecture restent accessibles aux viewers. Les lectures/écritures métiers sont toujours scopées par `organization_id`.

## Accès direct Supabase

La migration `20261227000002_imt_revoke_authenticated_dml.sql` retire les privilèges DML directs au rôle `authenticated` sur les tables IMT et retire les politiques Storage d’écriture membres pour `imt-imports`. Les écritures sont destinées au backend qui utilise `service_role` côté serveur. La migration n’a pas été exécutée : aucun environnement Supabase de staging/base jetable n’était configuré au moment du travail.

## Limites

Les tests réalisés utilisent le repository mémoire et des tokens synthétiques. Ils ne prouvent ni les grants effectifs du projet Supabase, ni les politiques effectives après cumul avec d’autres migrations/policies, ni les accès directs PostgREST/Storage. La migration exige la validation de son historique et des tests sur un projet staging identifié avant toute application. L’API B2 historique constitue une surface distincte et n’est pas déclarée couverte par cette protection.
