# Moteur CSV P0 — règles de fonctionnement

Ce document décrit le comportement réel du moteur d’ingestion CSV supervisée (`industrial_measurement_traceability/csv_ingestion/`), après les corrections P0 (lots 1 à 4). Il remplace toute description antérieure du moteur.

## Compteurs et traitement par ligne (lot 1)

- `row_count` : nombre de lignes de données lues, en-tête exclu. Les lignes entièrement vides sont ignorées : ni comptées, ni rejetées.
- `accepted_count` : nombre de lignes conservées dans `records`.
- `rejected_count` : `row_count - accepted_count`. Il est toujours publié, dans le résultat, le reçu et les deux rapports.
- Une ligne invalide (trop courte, trop longue, valeur requise absente, type invalide, nombre non fini, timestamp invalide) est rejetée seule. Les autres lignes valides du même fichier sont acceptées.
- Seules les erreurs structurelles globales rejettent tout le fichier, sans aucun enregistrement : fichier vide, encodage invalide, en-tête vide ou dupliqué, colonne de la spécification absente, colonne supplémentaire non autorisée.

## Agrégation des statuts (lot 1)

Le statut global de l’import suit une règle unique, appliquée dans le moteur et revérifiée par `verify_report` :

1. `FAIL` si au moins une anomalie `FAIL` existe, ou si au moins une comparaison par enregistrement est `FAIL`.
2. Sinon `INCONCLUSIVE` si au moins une anomalie `INCONCLUSIVE` existe (par exemple `SOURCE_CHANGED_DURING_READ`).
3. Sinon `PASS`.

Les statuts `NOT_APPLICABLE` (pas de comparaison demandée, colonne de référence absente, valeur de référence inutilisable) n’affectent jamais le statut global. Ils sont comptés séparément (`comparison_not_applicable_count`).

## Comparaison mesure/référence (lot 2)

Aucune unité n’est inventée. Pour demander une comparaison, la spécification doit fournir ensemble : `reference_column` (cible mappée et numérique, avec unité déclarée), `tolerance`, `reference_unit` et `tolerance_unit`. Toute autre combinaison est rejetée par `validate_spec`.

Les trois valeurs sont converties dans l’unité normalisée de `reference_column` (par exemple Pa pour la pression, K pour la température) avant calcul de l’écart :

- la mesure est convertie par le transformateur du registre `UNIT_NORMALIZERS` ;
- la référence, lue dans la colonne `reference_<reference_column>`, est convertie depuis `reference_unit` ;
- la tolérance est convertie depuis `tolerance_unit`.

Le rapport publie, pour chaque enregistrement comparé : `difference`, `unit` (unité commune), `tolerance` (convertie), `measured_normalized` et `reference_converted`. Le seuil est inclusif : un écart égal à la tolérance donne `PASS`. Une référence absente du fichier donne une anomalie fichier `REFERENCE_MISSING/NOT_APPLICABLE` et aucune comparaison par enregistrement. Une valeur de référence non numérique ou non finie donne une comparaison `NOT_APPLICABLE` pour cet enregistrement uniquement. La colonne de référence est reconnue comme attendue : elle ne déclenche pas `EXTRA_COLUMN` même sans `allow_extra_columns`.

## Intégrité du rapport et TraceReceipt (lot 3)

Chaque rapport JSON publié contient un champ `report_sha256` : empreinte SHA-256 du corps canonique (enregistrements, anomalies, compteurs, statuts de comparaison, empreintes source, identifiant de trace). Cette empreinte est aussi inscrite dans l’événement `csv_import_completed` de la chaîne du reçu, ce qui lie le rapport à la preuve d’événements.

`CsvIngestionService.verify_report(rapport)` est une fonction autonome : elle ne requiert ni le fichier source, ni l’objet résultat. Elle recalcule l’empreinte depuis le contenu du rapport et contrôle la cohérence interne (compteurs contre enregistrements, compteurs de comparaison, statut global reconstruit selon la règle ci-dessus, cohérence des empreintes source). Toute altération d’un enregistrement, d’une anomalie ou d’un compteur rend la vérification invalide.

`write_reports` écrit le JSON et le Markdown de façon atomique en paire : validation préalable des deux cibles, écriture dans des fichiers temporaires du même répertoire, puis renommage. En cas d’échec, aucun des deux fichiers n’est laissé en place et un fichier préexistant n’est jamais écrasé.

### Intégrité, authenticité, immutabilité : trois notions distinctes

- **Intégrité (SHA-256)** : les empreintes détectent toute modification du contenu couvert après calcul. C’est ce que garantit le moteur.
- **Authenticité** : prouver qui a produit le rapport exigerait une signature (clé privée) ou un ancrage externe. Le moteur ne signe rien ; n’importe qui peut recalculer une empreinte cohérente sur un contenu fabriqué. Ne jamais présenter `verify_report` comme une preuve d’origine.
- **Immutabilité** : empêcher la réécriture exigerait un stockage append-only durable avec ancrage externe. Le moteur CSV utilise un magasin mémoire par import ; la preuve ne survit pas à l’arrêt du processus. La persistance durable relève de la phase P1 (contrat `IMTStorage` existant).

## Parsing, flux et limites (lot 4)

- **BOM** : un BOM UTF-8 en tête de fichier est retiré avant analyse et signalé (`bom_stripped: true` dans le rapport, `metadata` du résultat).
- **En-têtes** : les noms sont tronçonnés (espaces retirés) avant comparaison à la spécification et détection des doublons. Les valeurs des cellules ne sont pas modifiées.
- **Champs optionnels vides** : une cellule vide sur une colonne non requise est traitée comme absente (aucune clé dans `mapped`/`normalized`), jamais comme une erreur de type. Une cellule vide sur une colonne requise donne `REQUIRED_VALUE_MISSING`.
- **Nombres** : les littéraux avec underscore (`1_000`) sont rejetés ; le type `integer` exige un littéral entier (ni point décimal, ni exposant).
- **Timestamps historiques** : le mode historique exige une date et une heure (une date seule est rejetée) et conserve la chaîne d’origine sans interprétation de fuseau.
- **Flux et empreinte incrémentale** : le fichier est lu en blocs de 1 Mio avec empreinte SHA-256 incrémentale. La limite actuelle, documentée, est que le texte décodé et la matrice restent en mémoire pendant l’analyse ; un traitement par ligne sans matérialisation complète est un travail futur.
- **Limites configurables** : `max_bytes` (taille du fichier source) et `max_rows` (lignes de données) dans la spécification. Dépassement de `max_bytes` : anomalie `FILE_TOO_LARGE/FAIL`, aucun enregistrement. Dépassement de `max_rows` : les lignes au-delà de la limite sont rejetées individuellement avec `FILE_TOO_LARGE`, les précédentes sont conservées.

## Limites restantes

- Registre d’unités limité aux couples déclarés dans `core/service.py` (pression, température, débit massique, vitesse).
- Aucune persistance durable des reçus CSV (magasin mémoire par import).
- Aucune signature ni ancrage externe : intégrité relative uniquement.
- Le moteur CSV n’est pas exposé par l’API HTTP ; le CLI est le seul point d’entrée.
- Les rapports contiennent les valeurs brutes de toutes les colonnes lues ; aucune politique de masquage n’existe encore. Ne pas traiter de données clients avec ce moteur en l’état.
