# Configuration scientifique

Le module `configuration.py` fournit un contrat local versionné pour décrire des variables de jeu de données sans imposer de discipline. Utilisez `ScientificDatasetSchema.from_dict(...)` pour charger un profil et `validate_observation(...)` pour vérifier la conformité technique d’une ligne.

`unit` est une étiquette déclarative. Ce paquet ne convertit pas les unités, ne stocke pas les profils et ne les associe pas à une organisation ou à un projet. Les erreurs rapportées concernent seulement le schéma technique; elles ne constituent pas une conclusion scientifique.

Voir [`docs/MULTIDISCIPLINARY_SCHEMA_FOUNDATION.md`](../../docs/MULTIDISCIPLINARY_SCHEMA_FOUNDATION.md) et les exemples synthétiques sous `examples/scientific_profiles/`.
