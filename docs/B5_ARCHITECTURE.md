# B5 — Architecture du POC de traçabilité température

## Objectif et périmètre

B5 ajoute un premier contrat réutilisable pour une mesure de température et son modèle de provenance. Il couvre la validation structurelle, la normalisation vers Kelvin, la normalisation UTC, l’empreinte déterministe et une clé de rejeu idempotente. Il ne collecte aucune donnée, ne contacte ni Supabase ni PostgreSQL, et ne déploie rien.

Les données d’entrée doivent être fournies par l’appelant. Le dépôt ne contient aucun jeu de données LAME inventé. Les fixtures de test sont explicitement synthétiques et ne constituent pas des résultats expérimentaux.

## Contrat versionné

`contracts/v1/b5_temperature.py` expose `CONTRACT_VERSION = imt-b5-temperature.v1` et `PROVENANCE_VERSION = imt-provenance.v1`. Une mesure comporte un identifiant, une source, une valeur, une unité (`K` ou `degC`), deux timestamps, et des métadonnées instrumentées. La validation refuse les valeurs non finies, les températures sous le zéro absolu, les unités inconnues, les timestamps sans fuseau et les réceptions antérieures à l’observation.

La sortie canonique conserve la mesure reçue, produit une valeur normalisée en `K`, et calcule `measurement_sha256`, `provenance_sha256` et une empreinte d’idempotence. Les timestamps sont comparés et émis en UTC avec le suffixe `Z`; la valeur et l’unité d’origine restent disponibles pour audit.

## Provenance et statut de preuve

La provenance est obligatoire et comporte :

- `kind`: `synthetic` ou `experimental`, distinction stricte et explicite ;
- `instrument`: disponibilité et référence de l’instrument ;
- `certificate`: disponibilité et référence du certificat ;
- `uncertainty`: disponibilité et référence de l’incertitude ;
- `conditions`: conditions d’acquisition déclarées par l’appelant ;
- `method`: méthode d’observation ou d’essai ;
- `reference`: référence humaine ou documentaire.

`synthetic` décrit un scénario contrôlé de test ou de démonstration. `experimental` est réservé à une observation réellement fournie par une source expérimentale ; le module n’en déduit jamais ce statut. Une référence commençant par « synthetic » ne peut pas être déclarée expérimentale.

Une référence indisponible est représentée par `status: unavailable` et une justification explicite. L’absence de certificat ou d’incertitude ne transforme pas une mesure en preuve métrologique. Les empreintes SHA-256 vérifient la cohérence du contenu canonique mais ne sont pas une signature ni une attestation indépendante.

## Intégration B4 et idempotence

Le module est pur et sans état. La fonction `idempotency_fingerprint` peut être utilisée comme clé de déduplication avant écriture dans le stockage déjà livré en B4. Elle inclut la version, la mesure canonique et la provenance ; deux soumissions identiques ont donc la même empreinte, tandis qu’une modification de valeur, de timestamp, de métadonnée ou de provenance produit une autre empreinte. La persistance et la politique de conflit restent la responsabilité de B4.

Le contrat LAME v1 et les routes HTTP B4 ne sont pas modifiés. Les contrats B5 ne remplacent pas l’enveloppe LAME : ils constituent le premier objet métier température pouvant alimenter une adaptation ultérieure, après revue.

## Limites et suite proposée

B5 ne vérifie pas la validité externe d’un certificat, l’étalonnage réel, la chaîne de possession de l’instrument, la qualité physique du capteur ou la véracité d’une déclaration expérimentale. La suite devra définir un adaptateur de provenance vers l’enveloppe de trace existante, avec vecteurs inter-langages et règles de conservation, sans activer Supabase ni modifier la branche `main` dans cet incrément.
