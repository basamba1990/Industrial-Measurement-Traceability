# Rapport de déploiement production — IMT tenant RBAC

**État : NON DÉPLOYÉ.** Aucun merge, déploiement frontend/backend ou changement de base de production n’a été effectué pendant cette reprise.

Aucun projet Supabase staging ou production n’était configuré dans l’environnement. Les tests effectués sont locaux et utilisent le repository mémoire; ils ne vérifient pas la configuration réelle, les appels PostgREST directs, Storage, ni les permissions `service_role` déployées.

## Gate de livraison

Le déploiement est bloqué jusqu’à: revue finale positive; tests staging backend et frontend; vérification de toutes les surfaces API pertinentes, dont l’API B2 historique; application contrôlée et validation de la migration sur staging; preuves d’isolation tenant, refus viewer, refus DML direct et comportements Storage; plan de retour et validation opérationnelle.

Après autorisation de fusion, déployer les versions présentes sur `main`, puis vérifier les versions réellement actives, la santé/readiness, les scénarios d’accès autorisés/refusés et les logs sans exposer de secrets. Aucune de ces vérifications post-déploiement n’est revendiquée dans ce rapport.
