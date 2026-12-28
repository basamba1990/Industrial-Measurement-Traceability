# Sécurité — onboarding des organisations et gestion des membres

**Date :** 2026-12-28
**Statut :** exigences de conception Phase 2A; non implémentées ni validées en base réelle.

## Autorité et contexte

- Vérifier chaque JWT par Supabase Auth côté serveur; extraire l’identifiant d’utilisateur de la réponse vérifiée, pas d’un claim fourni séparément par le frontend.
- Charger un contexte tenanté unique à partir du profil exact `imt.profiles(user_id, organization_id)` et exiger `is_active = true`.
- Le `organization_id` reçu du client ne fait que sélectionner le contexte; toute absence de membership actif donne un refus.
- Ne jamais utiliser `user_metadata` pour décider d’un rôle, d’un membership, d’une approbation ou d’un tenant.
- Refuser par défaut les routes non associées à une permission explicite. Tester les routes de l’API B2 historique séparément; ne pas étendre leur garantie sans audit dédié.

## Matrice et séparation des pouvoirs

- Centraliser les permissions sous forme d’actions nommées (`organization:read`, `data:write`, `members:manage`, `requests:decide`, `ownership:transfer`, etc.). Les routes API et services métier invoquent les mêmes règles.
- Les `viewer` sont en lecture seule; aucun endpoint de mutation ne s’appuie sur un simple contrôle d’appartenance.
- Un admin ne peut pas se promouvoir owner ni attribuer le rôle owner.
- Le dernier owner actif ne peut pas être désactivé ou rétrogradé. Le transfert de propriété est un flux distinct.
- Les changements de rôle, désactivations, invitations et décisions vérifient l’acteur et le tenant dans la même transaction que la mutation.

## Demandes d’organisation et d’adhésion

- Les demandes sont des objets de workflow et n’accordent aucun accès par elles-mêmes.
- L’approbateur de création d’organisation relève d’une politique de plateforme clairement provisionnée; un rôle tenant `owner` n’accorde pas automatiquement un pouvoir global.
- Toute transition d’état est validée par le backend à partir de l’état courant, avec contrôle de concurrence et acteur autorisé.
- Une demande d’adhésion ne devient un membership qu’après décision autorisée; le rôle est attribué côté serveur.
- Imposer une unicité des demandes en attente pertinentes et des limites de taux pour prévenir spam et automatisation.
- Éviter les réponses distinguant les emails enregistrés/non enregistrés lorsqu’elles pourraient faciliter l’énumération de comptes.

## Invitations

- Produire un token aléatoire cryptographiquement sûr d’au moins 256 bits; ne stocker qu’un hash robuste (par exemple SHA-256 d’un token à forte entropie ou HMAC avec une clé serveur protégée).
- Rendre le secret visible uniquement dans le lien envoyé; ne pas le journaliser, le mettre en analytics, l’inscrire dans l’audit ou le conserver en base.
- Exiger organisation, email normalisé, rôle autorisé, expiration, état et usage unique.
- Vérifier en serveur que l’email Auth est confirmé et correspond à l’adresse invitée; le frontend ne peut fournir un flag de vérification.
- Accepter l’invitation, créer/réactiver le profil et consommer le token dans une transaction verrouillée. Une seconde acceptation échoue.
- Révocation, expiration, refus et consommation sont des transitions terminales appropriées; aucune réutilisation n’est possible.
- L’email est envoyé après commit via outbox. Tant qu’aucun fournisseur n’est configuré et testé, ne pas annoncer l’envoi réussi.

## PostgreSQL, PostgREST et Storage

- Créer seulement des migrations additives, préalablement testées sur une base jetable/staging correspondant au schéma réel.
- Examiner GRANT/REVOKE au niveau schéma, table, colonne, séquence et fonctions; traiter séparément `PUBLIC`, `anon`, `authenticated`, rôles hérités et rôle backend.
- RLS doit être activé et les policies doivent différencier lecture/écriture selon tenant et rôle, ou les écritures directes doivent être explicitement révoquées si les mutations doivent exclusivement transiter par FastAPI.
- Les politiques ne doivent pas permettre aux clients de modifier `imt.profiles.role`, `is_active`, `organization_id`, décisions, invitations ou événements d’audit.
- Les fonctions `SECURITY DEFINER` ont un `search_path` fixe, droits d’exécution minimaux, validation de toutes les entrées et propriétaire contrôlé.
- Les transactions métier doivent être correctes même si le backend utilise un rôle PostgreSQL privilégié qui contourne RLS; ne pas revendiquer RLS comme contrôle effectif sans vérifier le rôle réel de connexion.
- Accès Storage privé, noms de chemins tenantés et policies qui vérifient membership/permission; tests de téléchargement et d’upload inter-tenant via l’API directe.
- Les événements d’audit sont inscriptibles uniquement par le chemin serveur autorisé et immuables pour les rôles applicatifs.

## Intégrité et concurrence

- Changer les états, créer un membership et ajouter l’événement d’audit dans une seule transaction.
- Utiliser contrainte unique, verrou de ligne ou verrou advisory pour token unique, invitation à usage unique, demande active et invariant du dernier owner.
- En cas d’échec, aucune mise à jour partielle ne doit rester.
- L’outbox doit être idempotente; une erreur email ne doit pas annuler une décision déjà validée ni créer une invitation consommable non notifiée sans état clair.

## Tests de sécurité obligatoires

- JWT absent, invalide, expiré; utilisateur externe; profil absent, inactif ou tenant falsifié.
- Utilisateur membre de deux organisations avec rôles différents; vérification que la permission est calculée sur le profil exact du tenant courant.
- Matrice lecture/mutation pour `owner/admin/member/viewer`; auto-promotion et attribution owner par admin refusées.
- Demandes dupliquées, décisions concurrentes, approbation/rejet/annulation par acteur non autorisé.
- Invitation email non vérifié, adresse différente, rôle interdit, expirée, révoquée, token altéré et seconde consommation.
- Dernier owner, transferts simultanés, rollback atomique, audit invariant.
- Tentatives inter-tenant sur chaque route, identifiant direct, FK croisée, PostgREST et Storage.
- Vérification des grants/policies effectifs après migration sur une base réaliste; les tests in-memory ne suffisent pas.

## Données d’audit

Les événements consignent un acteur, une organisation (si applicable), une action, une cible, un horodatage UTC, un résultat et des métadonnées filtrées. Exclure tokens, mots de passe, secrets, contenu de courriel, pièces jointes sensibles et données métier inutiles. Définir durée de conservation, accès de lecture et procédure de sauvegarde avant production.

## Critères de sortie vers la phase suivante

La Phase 2B ne commence qu’après validation des décisions de produit suivantes : qui peut approuver la création globale d’organisation; qui peut approuver les adhésions; quels rôles un admin peut attribuer; politiques d’email et durée d’expiration; sens exact des permissions `member`; et politique de conservation du journal d’audit. Aucune migration de production ne découle de ce document.
