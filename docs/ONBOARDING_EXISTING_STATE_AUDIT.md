# Audit de l’existant — onboarding et gestion des organisations

**Date de l’audit :** 2026-12-28
**Dépôt :** `basamba1990/Industrial-Measurement-Traceability`
**Branche de référence :** `main`
**Commit inspecté :** `aa049813b75af579579bf13b32b548a059384b18`
**Portée :** inspection en lecture seule du dépôt et des migrations versionnées. Aucune connexion à la base Supabase, aucun appel de production et aucun test automatisé n’ont été exécutés dans cette phase.

## Résumé

Le dépôt possède déjà un socle d’identité et de membership à conserver : Supabase Auth identifie l’utilisateur et `imt.profiles` associe `user_id`, `organization_id`, `role` et `is_active`. Les rôles acceptés par le schéma sont `owner`, `admin`, `member` et `viewer`. Le couple `(organization_id, user_id)` est unique, ce qui permet à un utilisateur d’avoir un membership dans plusieurs organisations.

En revanche, l’onboarding institutionnel, les demandes d’adhésion, les invitations, l’administration des membres, le transfert de propriété et l’audit des décisions ne sont pas implémentés comme workflows persistés dans le code inspecté. Le formulaire `/register` crée un compte Auth et transmet `full_name` et `requested_organization_name` en métadonnées Auth; il précise qu’aucun accès ou rôle n’est attribué automatiquement. Ces métadonnées ne constituent pas une demande persistée ou un système d’approbation.

## Éléments déjà présents

### Authentification et memberships

- L’authentification de l’API P1 repose sur un Bearer token vérifié côté serveur (`SupabaseImportService.authenticate`).
- `resolve_organization` obtient la liste des organisations actives via le repository, valide l’organisation demandée et refuse une organisation qui ne figure pas dans cette liste. Si plusieurs organisations existent et qu’aucune n’est choisie, l’API refuse de choisir arbitrairement.
- Le frontend ne transmet pas de rôle ni d’identifiant d’organisation lors de l’inscription; le texte de l’interface indique que l’association doit être faite côté serveur.
- `imt.profiles` contient le rôle et le statut d’activation et autorise plusieurs organisations par utilisateur.
- Les politiques de base des données métier s’appuient sur `imt.current_org_ids()` et `imt.is_org_member()` pour l’isolation d’organisation.
- La migration `20261224221450_lockdown_profile_updates.sql` révoque la mise à jour directe des profils par `authenticated` et supprime la policy de mise à jour concernée.

### Inscription actuelle

- La page `frontend/src/app/register/page.tsx` demande nom, courriel, nom d’organisation et mot de passe.
- `signUpWithPassword` appelle Supabase Auth directement avec la clé publique et transmet le nom et l’organisation demandée en métadonnées descriptives.
- Le frontend indique que la confirmation d’adresse et l’association organisationnelle sont des étapes distinctes.
- Aucun endpoint backend ni aucune table de demande d’organisation/adhésion n’ont été trouvés dans les chemins applicatifs et migrations inspectés.

### Données et API métier

- `industrial_measurement_traceability/supabase_api.py` protège les routes Imports et Monitoring par le token et le contexte d’organisation.
- Les accès repository pour imports et monitoring reçoivent un `organization_id` et le filtrent dans leurs opérations de lecture/écriture.
- Les migrations métier établissent déjà plusieurs clés étrangères composites incluant `organization_id` pour les relations entre import et objets dépendants.
- Les migrations versionnées sont dans `supabase/migrations/`; le schéma métier est `imt`.

## Lacunes et risques à traiter

1. **Résolution de profil ambiguë.** `SupabaseIMTRepository.profile_for_user` utilise `LIMIT 1` sans organisation explicite. Une API d’administration doit toujours charger le profil exact `(user_id, organization_id)` et vérifier qu’il est actif.
2. **Rôles présents, autorisation fine non démontrée.** La résolution actuelle établit l’appartenance, mais les routes inspectées ne démontrent pas une matrice complète d’autorisations `read/write/admin` attachée à chaque route.
3. **Pas de demande institutionnelle persistée.** La valeur `requested_organization_name` en métadonnées Auth peut être fournie par le client et ne doit pas devenir une autorité d’approbation.
4. **Pas de demandes d’adhésion persistées ni de protection contre les doublons actifs.**
5. **Pas de cycle de vie d’invitation.** Aucun mécanisme versionné d’invitation à usage unique, expirante et liée à une organisation n’a été trouvé.
6. **Pas d’interface d’administration des membres, des demandes ou de l’audit** dans les routes frontend inspectées.
7. **Audit transactionnel absent.** Aucun journal append-only dédié aux décisions d’administration n’a été trouvé.
8. **Contrôle PostgreSQL non exécuté.** La présence de RLS dans les migrations ne prouve ni que les migrations sont appliquées au projet cible, ni que les privilèges effectifs ou les chemins PostgREST/Storage correspondent au code.
9. **Configuration d’envoi d’email inconnue.** Aucun fournisseur ni secret d’email n’a été vérifié; les invitations nécessitent un mécanisme configuré ou doivent rester désactivées.

## Inventaire des workflows

| Workflow | État observé | Suite recommandée |
|---|---|---|
| Création d’un compte Auth | Présent via Supabase Auth et `/register` | Conserver; ne pas en faire un membership implicite |
| Demande de création d’organisation | Nom libre uniquement, non persisté comme workflow | Ajouter une table dédiée, une approbation et un audit |
| Demande d’adhésion | Non trouvée | Ajouter un workflow séparé, sans créer automatiquement `imt.profiles` |
| Invitations | Non trouvées | Ajouter tokens hachés, expiration, usage unique, vérification d’email et outbox |
| Liste et administration des membres | Non trouvées | Ajouter endpoints et écran tenant-scoped, avec matrice RBAC |
| Changement de rôle / désactivation | Pas de workflow applicatif trouvé | Transactions, permission administrative, audit et invariants du dernier owner |
| Transfert de propriété | Non trouvé | Workflow distinct avec confirmation, verrou transactionnel et audit |
| Journal d’audit | Non trouvé | Journal append-only, lecture autorisée, aucune mutation utilisateur |
| Sélection de tenant pour l’API métier | Présente sous forme de validation du tenant demandé | Réutiliser le modèle, mais passer un contexte typé contenant rôle et permissions |

## Décision d’architecture

- Garder `imt.profiles` comme source unique des memberships et rôles; ne pas créer de table concurrente `memberships`.
- Les demandes, invitations, décisions et événements d’audit sont des entités de workflow, pas des memberships alternatifs.
- Un demandeur, une invitation acceptée ou une métadonnée Auth ne reçoit jamais un membership ou un rôle privilégié sans transaction serveur autorisée.
- Séparer les approbations globales de création d’organisation des permissions ordinaires au sein d’une organisation; ne pas inventer un rôle de plateforme sans définir son provisioning et sa gouvernance.
- Livrer en petits lots sur `feat/imt-organization-onboarding`, sans migration de production dans les phases de développement.

## Vérifications restantes

Avant la Phase 2B, comparer cet audit aux migrations effectivement appliquées dans un environnement de staging, inspecter les privilèges PostgreSQL réels et confirmer l’existence d’un mécanisme d’email. Aucun de ces éléments n’a été vérifié par cet audit local du dépôt.
