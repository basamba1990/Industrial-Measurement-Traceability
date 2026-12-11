# Statut d’implémentation

## Implémenté dans cette phase

- Contrat de mesure et validation des champs.
- Conservation de la mesure brute dans l’événement de réception.
- Normalisation d’un ensemble limité d’unités.
- Détection des doublons, valeurs invalides, mesures anciennes et retards.
- Événements identifiés, horodatés et chaînés par SHA-256.
- Canonicalisation JSON déterministe.
- Interface `ModelRunner` indépendante.
- Vérification de version, run ID et empreinte de l’entrée consommée.
- Empreinte du résultat et reçu rejouable.
- Tests unitaires synthétiques exécutés localement, avec rapport séparé.

## Non implémenté

- Connecteurs industriels.
- Registre de capteurs.
- Persistance durable PostgreSQL/Supabase.
- Authentification et isolation multi-utilisateur.
- Runner de modèle réel.
- Attestation indépendante du fonctionnement interne du modèle.
- API HTTP, interface web et déploiement.
