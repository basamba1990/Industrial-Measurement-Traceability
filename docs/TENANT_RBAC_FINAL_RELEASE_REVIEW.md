# Revue finale de livraison — IMT tenant RBAC

**Décision : NE PAS FUSIONNER / NE PAS DÉPLOYER.** Le travail est préparé sur `feat/imt-tenant-rbac-foundation`, dérivée du `origin/main` actuel `2e0ef1ba968fde18d4a39f68c86e810b30e24a33` (merge PR #8). Le commit de base historique est ancêtre, pas HEAD.

## Changements locaux

- Résolution du rôle depuis le profil actif exact utilisateur/organisation; refus d’écriture des viewers dans les mutations Imports/Monitoring.
- Test ciblé: viewer peut lire, mais ne peut ni créer/importer, ni vérifier un import, ni créer un projet Monitoring.
- Migration SQL additive de révocation du DML direct authenticated et de blocage des écritures Storage `imt-imports`; non exécutée.
- Inventaire de routes, diagnostic SQL et rapports de livraison.

## Contrôles exécutés

- `python3 -m unittest discover -s tests -q`: **166 tests réussis, 4 ignorés**.
- `python3 -m compileall -q industrial_measurement_traceability`: réussi.
- Frontend: `pnpm test` (**25 tests réussis**), `pnpm lint`, `pnpm exec tsc --noEmit`, `pnpm build`: réussis.
- `git diff --check`: réussi.

## Bloqueurs

1. Migration et grants non vérifiés sur staging; accès Supabase de test absent.
2. Tests directs PostgREST et Storage non exécutés.
3. Les routes Monitoring de mutation ne disposent pas chacune d’un test RBAC isolé; l’API B2 historique n’a pas été auditée en profondeur.
4. Pas de revue indépendante/CI distante constatée.

Le commit `1032e9c` (`feat(security): establish multi-tenant RBAC foundation`) a été poussé sur `origin/feat/imt-tenant-rbac-foundation`. Cela ne constitue ni une fusion ni un déploiement. Ne pas fusionner ou déployer avant résolution des bloqueurs, revue de la migration sur une base identifiée et collecte des preuves staging.
