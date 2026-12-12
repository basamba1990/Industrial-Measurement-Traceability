# Politique de fraîcheur et de retard

Le mode normal conserve ses contrôles d’instant absolu. Le rejeu historique applique une politique séparée lorsque le fuseau de la source est inconnu.

## Mode normal

`MeasurementTraceService.receive` appelle `parse_time`. Cette fonction exige un timestamp ISO-8601 avec fuseau. Elle rejette les chaînes naïves ou invalides. Les timestamps portant `Z` ou un décalage explicite sont convertis en UTC; leur forme source est conservée dans la mesure reçue.

Le service compare l’instant d’observation à `received_at`, fourni par l’horloge UTC du service. Une date future est rejetée. Le seuil maximal d’âge est de 300 secondes et le seuil maximal de retard de livraison est de 60 secondes. Ces contrôles restent actifs dans `receive` et les tests de non-régression les couvrent.

## Mode `historical_replay`

`receive_historical` n’appelle pas `parse_time` pour convertir la date source en instant. Il vérifie une chaîne civile naïve conforme et exige les métadonnées explicites du fuseau inconnu. Le timestamp n’est pas comparé à l’horloge actuelle.

Le reçu indique les trois contrôles suivants comme non applicables, avec leur motif :

| Contrôle | Statut | Motif |
|---|---|---|
| Fraîcheur | `NOT_APPLICABLE` | `source_timezone_unknown` |
| Retard de livraison | `NOT_APPLICABLE` | `source_timezone_unknown` |
| Date future | `NOT_APPLICABLE` | `source_timezone_unknown` |

Cette voie ne déclare donc pas la mesure fraîche, périmée, en retard ou future. Elle vérifie plutôt l’ordre de la source et les intervalles relatifs. Les anomalies temporelles sont consignées, les interruptions restent présentes et les échantillons incohérents sont refusés.

`received_at` et l’heure des événements demeurent des instants UTC propres à l’exécution. Ils établissent quand le logiciel a reçu ou traité la mesure, mais ne déterminent pas le fuseau ni l’instant de l’observation historique.

## Vérification

Le code se trouve dans [`service.py`](industrial_measurement_traceability/core/service.py). Les tests de non-régression et du chemin historique sont consignés dans [`core_tests.txt`](artifacts/phase4/run-006/core_tests.txt) et [`historical_tests.txt`](artifacts/phase4/run-006/historical_tests.txt).
