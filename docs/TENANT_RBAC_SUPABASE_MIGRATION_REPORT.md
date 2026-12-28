# Rapport de migration Supabase — IMT tenant RBAC

**État : BLOQUÉE — migration préparée, non appliquée.**

## Constat

Le dépôt contient les migrations `20261223000001_imt_foundation.sql`, `20261223000002_imt_storage_bucket.sql`, `20261223000003_imt_monitoring.sql`, `20261224221450_lockdown_profile_updates.sql` et `20261225000001_imt_monitoring_phase2.sql`. L’audit statique montre des grants DML à `authenticated` sur les tables IMT core et Monitoring. Les politiques Storage existantes autorisent les membres authentifiés à insérer, modifier et supprimer leurs objets du bucket `imt-imports`.

La migration proposée `20261227000002_imt_revoke_authenticated_dml.sql` retire ces accès directs et conserve le chemin serveur `service_role`. Un diagnostic en lecture seule est fourni dans `supabase/diagnostics/tenant_rbac_privileges.sql`.

## Non exécuté / non vérifié

Aucun `SUPABASE_URL`, projet/ref, URL de base ou connexion staging n’était configuré dans l’environnement de travail. Aucune migration n’a été appliquée. L’état réel du journal de migrations, les privilèges effectifs du projet, les politiques supplémentaires, la compatibilité et les tests PostgREST/Storage ne sont donc pas établis.

## Conditions avant application

Identifier et autoriser explicitement un projet staging ou une base jetable; récupérer l’historique appliqué et inventorier les privilèges/policies; examiner le diff SQL; appliquer uniquement sur staging; vérifier les privilèges avec le diagnostic; exercer des cas de lecture et mutation via PostgREST et Storage (owner/admin/member/viewer et tenant non autorisé); confirmer les écritures backend `service_role`; conserver les résultats. Ne pas appliquer en production sans ces étapes et sans procédure de retour validée.
