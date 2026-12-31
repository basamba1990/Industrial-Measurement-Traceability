# Fondation ISRA Research & Evaluation — architecture cible

## Positionnement

IMT évolue vers une plateforme de traçabilité, de qualité, d’intégrité et de vérification des données scientifiques, expérimentales et de suivi-évaluation. IMT reste un projet indépendant et ne constitue pas un système officiel de l’ISRA. Aucun tenant, compte, résultat ou jeu de données réel de l’ISRA n’est présent dans cette démonstration.

Le flux cible est :

`source → collecte → import → contrôle qualité → validation technique → analyse reproductible → suivi-évaluation → rapport → preuves`

Les statuts doivent rester distincts : `TECHNICAL_VALIDATION`, `STATISTICAL_VALIDATION`, `SCIENTIFIC_REVIEW` et `INCONCLUSIVE`. La cohérence informatique ou la présence d’un hash ne constitue pas une validité scientifique.

## Architecture conservée

La phase actuelle réutilise les fondations existantes :

- FastAPI pour le service HTTP ;
- PostgreSQL/Supabase et Supabase Auth ;
- `imt.profiles` comme autorité RBAC et d’appartenance, sans seconde table de memberships ;
- isolation par `organization_id` et contrôles côté serveur ;
- moteur CSV supervisé, contrats de mapping, normalisation d’unités et détection d’anomalies ;
- canonicalisation et empreintes SHA-256 ;
- événements de trace, reçus et journal d’audit ;
- module Monitoring & Evaluation existant, avec données de démo explicitement marquées.

## Cible fonctionnelle

Les projets de recherche, expérimentations, variables, méthodes, unités et observations doivent être configurables. Le schéma ne doit pas imposer des variables agronomiques aux domaines animal, forestier, halieutique, socio-économique, environnemental ou physique.

Un futur module d’import Excel doit converger vers le même modèle de données et le même moteur de validation que le CSV. Il devra conserver le fichier source, les feuilles non sélectionnées et les métadonnées, distinguer formules et valeurs enregistrées, produire une empreinte SHA-256 et historiser le mapping et les transformations. Tant que cette chaîne complète n’est pas implémentée et testée avec persistance réelle, le support XLSX doit rester marqué non terminé.

## Démonstration livrée

La route `/demos/isra-research-evaluation` présente un projet agricole sénégalais entièrement fictif : effet de trois traitements sur le rendement du mil. Elle montre des parcelles, traitements, pluie, croissance, rendements, contrôles qualité, indicateurs et une comparaison descriptive.

La page affiche en toutes lettres : **« Données synthétiques fictives — démonstration technique, aucun résultat expérimental réel de l’ISRA »**. Elle ne lance aucune analyse scientifique réelle, ne se connecte pas à PostgreSQL et ne présente aucune affiliation institutionnelle.

## Limites et prochaines étapes

L’audit page par page de l’état réel est dans `docs/ISRA_PHASE1_PAGE_AUDIT.md`. L’état cloud des migrations, de RLS et du déploiement Render/Vercel reste à vérifier avec des accès et des comptes autorisés.

Avant toute migration de production : contrôler les sauvegardes et la restauration, appliquer les migrations sur un environnement de staging, exécuter les tests d’isolation avec deux organisations et vérifier les grants/RLS effectifs. Aucun résultat scientifique ne doit être généré ou présenté automatiquement sans revue humaine compétente.
