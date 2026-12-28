# IMT — état d’implémentation onboarding et administration

## État de cette branche

Cette branche ajoute une première tranche fonctionnelle d’onboarding, d’administration et d’interface. Elle est poussée pour revue, mais **elle n’est pas prête pour un déploiement SaaS en production**.

### Implémenté dans le checkout

- Formulaire de demande institutionnelle avec nom officiel/court, type, pays, ville, adresse, activité, site, email professionnel et identité/fonction du demandeur.
- Demandes d’organisation: création, liste « mes demandes », annulation, décision approve/reject; principal d’approbation explicitement distinct des rôles tenant dans le prototype mémoire.
- Recherche d’organisations et demandes d’adhésion; invitations avec token aléatoire, hash SHA-256 stocké, expiration, usage unique, restriction des rôles aux membres/viewers, vérification côté serveur de l’email Auth confirmé, révocation et outbox déclarative.
- Gestion membre dans le prototype mémoire, restriction de l’élévation admin, transfert de propriété distinct, protections contre modification/désactivation d’un owner hors transfert; journal d’audit en mémoire.
- Pages `/organizations`, `/organizations/request`, `/organizations/join`, `/organizations/invitations`, `/settings/members`, `/settings/audit`, `/admin/organization-requests` et navigation correspondante.
- Migration additive préparée pour tables de demandes, invitations, approbateurs, audit append-only et outbox. `imt.profiles` reste la source prévue pour les memberships; aucune seconde table membership n’est créée.

### Limites bloquantes, à ne pas minimiser

- Les routes FastAPI sont montées **uniquement lorsque le repository est `MemoryIMTRepository`**. Elles ne sont pas disponibles avec `SupabaseIMTRepository`; ce contrôle empêche d’exposer en production des workflows dont la persistance durable n’est pas implémentée.
- Aucun repository PostgreSQL onboarding, aucune transaction SQL atomique, aucune fonction RPC d’approbation/acceptation/transfert ne sont livrés. Les tests valident le service mémoire, pas les contraintes de concurrence ni les transactions PostgreSQL.
- La migration SQL définit les tables et les contrôles RLS/grants, mais les workflows backend ne les utilisent pas encore; la création réelle de l’organisation et du profil owner n’est donc pas réalisée en base par cette implémentation.
- Aucun fournisseur ni worker email n’a été configuré. L’outbox est une structure de persistance proposée, mais le prototype mémoire n’assure pas de livraison d’email. Le jeton d’invitation est rendu une seule fois à l’émetteur pour un partage manuel; l’interface ne doit pas prétendre qu’un email est envoyé.
- Les colonnes de détail institutionnel sont proposées dans la migration; les écritures/lectures du repository durable ne sont pas implémentées.
- Aucun environnement Supabase staging/base jetable n’était disponible. La migration n’a pas été appliquée, et PostgreSQL, RLS, grants, PostgREST et Storage n’ont pas été vérifiés.
- L’API B2 historique demeure séparée et n’est pas couverte par ce lot.

## Contrôles locaux exécutés

- `python3 -m unittest discover -s tests -q`: **175 tests passés, 4 ignorés** (dont tests onboarding sur store mémoire).
- `python3 -m compileall -q industrial_measurement_traceability tests`: réussi.
- `cd frontend && pnpm test`: **25 tests passés**.
- `pnpm lint`, `pnpm exec tsc --noEmit`, `pnpm build`: réussis.
- `git diff --check`: réussi.

Ces résultats ne constituent pas une preuve d’isolation PostgreSQL réelle ni d’un déploiement.

## Prochain travail obligatoire avant production

1. Implémenter un repository PostgreSQL dédié avec transactions et verrous pour décisions, invitations et transfert; intégrer les tables et `imt.profiles`.
2. Ajouter les lectures/écritures outbox et un worker email idempotent, sans tokens en clair persistés (chiffrement géré par clé protégée si token requis pour livraison).
3. Ajouter la provisioning documentée des approvers de plateforme via rôle opérateur hors application; aucun accès frontend ne peut créer cette autorité.
4. Compléter les routes qui affichent les invitations reçues et la gestion membre/audit avec le repository durable.
5. Tester sur staging toutes les autorisations, cas concurrents, transactions, RLS/grants, PostgREST et Storage; effectuer la revue indépendante et le déploiement contrôlé.
