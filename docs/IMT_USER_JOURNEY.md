# Parcours utilisateur IMT — inscription unique et accès organisationnel

## Vue d'ensemble

```
Créer un compte (une fois)          Supabase Auth — /register
        │
        ▼
Confirmer l'e-mail (si configuré)   selon la configuration Supabase existante
        │
        ▼
Première connexion                  /onboarding
   ├─ Rejoindre une organisation    /organizations/join → demande d'adhésion
   ├─ Accepter une invitation       /invitations (jeton + e-mail confirmé)
   └─ Demander une création         /organizations/request → approbateurs plateforme
        │
        ▼
Suivi de la demande                 /my-requests (statuts dérivés du backend)
        │
        ▼
Décision (administrateur)           /admin/membership-requests
        │  approbation → membership créé dans imt.profiles (même transaction)
        ▼
Espace personnel                    /my-workspace (sélecteur d'organisation)
```

## États réels affichés

- **Compte actif sans organisation** : « Votre compte IMT est actif, mais vous n'appartenez pas encore à une organisation. Rejoignez une organisation ou acceptez une invitation pour commencer. » Aucun tableau de bord scientifique vide n'est présenté comme un accès.
- **Demande en attente** : « Votre demande d'adhésion est en cours d'examen. Vous serez informé lorsqu'une décision sera prise. » Aucun accès organisationnel prématuré.
- **Approuvée** : le membership `member` actif est créé côté serveur ; l'utilisateur voit l'organisation dans `/my-workspace` et peut la sélectionner.
- **Refusée / annulée** : le statut et le motif éventuel sont affichés dans `/my-requests` ; l'utilisateur peut soumettre une nouvelle demande (l'ancien `pending` n'existe plus).

## Invitations

L'émetteur (admin/owner de l'organisation) crée l'invitation depuis la page Membres ; le jeton n'est affiché qu'une fois, à transmettre par un canal sûr. L'invité se connecte avec son compte existant, puis accepte : le backend vérifie le jeton (SHA-256), l'expiration, l'usage unique et la correspondance avec l'adresse e-mail **confirmée** du compte. Le rôle proposé (`member` ou `viewer`) est fixé par l'émetteur et ne peut pas être modifié par l'invité.

## Changement d'organisation active

Depuis `/my-workspace` (et les pages Organisations/Membres/Audit), l'utilisateur sélectionne une organisation parmi celles où son profil est actif. À chaque sélection, les données sont rechargées avec vérification serveur du membership ; aucune donnée d'une autre organisation ne peut fuir dans le contexte courant.

## Notifications

Chaque transition écrit un événement dans `imt.outbox_events` et un événement d'audit dans `imt.audit_events`. L'e-mail n'étant pas configuré dans cet environnement, la notification est visible dans l'application ; aucun envoi d'e-mail n'est affirmé sans preuve d'envoi.
