# Fondation des schémas scientifiques multidisciplinaires

## Portée de ce lot

Ce lot ajoute le contrat versionné `imt-scientific-dataset.v1` dans `industrial_measurement_traceability/scientific_data/configuration.py`. Il décrit un schéma de variables extensible par fichier ou configuration et valide les valeurs techniques d’une observation. Les domaines sont des identifiants ouverts. Aucun domaine n’est codé dans une énumération métier.

Les champs configurables incluent le type, l’obligation, l’unité déclarée, les choix catégoriels, une plage numérique et une référence/version de méthode. Les types pris en charge sont chaîne, nombre, entier, booléen, catégorie, date et date-heure avec fuseau. L’unité est conservée comme métadonnée. Ce lot n’effectue aucune conversion.

Deux profils JSON synthétiques servent de contrats d’exemple : les observations du mil et une enquête socio-économique. Ils ne contiennent aucune observation réelle.

## Statut vérifié

| Capacité de ce lot | Statut | Preuve locale |
|---|---|---|
| Chargement et validation de profils JSON versionnés | `IMPLEMENTED_AND_VERIFIED` | `tests/test_scientific_data_configuration.py` |
| Domaines libres et variables configurables sans modification du noyau | `IMPLEMENTED_AND_VERIFIED` au niveau du contrat local | Profil de test `laboratory.custom_domain` |
| Validation des types, champs requis, choix et bornes déclarées | `IMPLEMENTED_AND_VERIFIED` au niveau unitaire | Tests de validation d’observation |
| Conversion d’unités et application de règles de métrologie | `NOT_IMPLEMENTED` | L’unité est descriptive; aucun calcul de conversion n’est appelé |
| Création, versionnement et activation par organisation | `NOT_IMPLEMENTED` | Aucun endpoint ni stockage associé à ce contrat |
| Parcours web de configuration ou lien avec un import persistant | `NOT_IMPLEMENTED` | Aucun composant frontend ou raccordement d’API ajouté |
| Validation statistique ou scientifique | `NOT_IMPLEMENTED` | Le résultat porte le périmètre `TECHNICAL_SCHEMA_ONLY` |

La validation est un contrôle de forme et de type. Elle ne confirme ni la qualité expérimentale, ni la justesse d’une méthode, ni la validité statistique ou scientifique.

## Intégration et sécurité

Le module est indépendant du stockage et ne modifie pas les tables, politiques RLS, rôles ou routes existantes. Il n’est pas encore raccordé à `imt.profiles`, à Supabase Auth, aux projets de Monitoring ou au moteur d’import CSV. L’activation tenant-scopée et les vérifications d’accès doivent précéder toute persistance de profils.

Aucune migration SQL n’a été créée ou appliquée. Aucun seed, déploiement ou appel à un environnement distant n’a été exécuté.

## Étapes suivantes

1. Décider le lien relationnel entre un schéma de données, un projet scientifique et un import existant.
2. Établir le contrat d’API et le dépôt organisation-scopé, avec référence de version immuable.
3. Faire converger l’import CSV sans changer les conversions d’unités existantes; documenter explicitement les unités déclarées non converties.
4. Préparer la migration additive et la valider sur un PostgreSQL de test ou staging avec deux organisations avant toute application hors environnement local.
5. Ajouter le parcours UI seulement après preuve du contrat backend, puis tester permissions, isolation, import et traçabilité de bout en bout.
