# Sémantique temporelle des timestamps MetroPT-3

Le champ `timestamp` du CSV MetroPT-3 est traité comme une heure civile dont le fuseau est inconnu et non documenté. La valeur de l’échantillon run-006 est conservée exactement : `2020-02-01 00:00:00`.

## Représentation de l’échantillon

| Champ | Valeur | Sens |
|---|---|---|
| `raw_timestamp` | `2020-02-01 00:00:00` | Chaîne source conservée sans modification |
| `timestamp_timezone` | `null` | Aucun fuseau n’est attribué |
| `timestamp_timezone_status` | `unknown_not_documented` | La source ne documente pas de fuseau |
| `timestamp_interpretation_status` | `uninterpreted_civil_time_not_an_absolute_instant` | Heure civile non convertie en instant |
| `timestamp_is_absolute_instant` | `false` | Aucun instant absolu n’est revendiqué |
| `source_sequence` | `1` | Première ligne de données, numérotation à partir de 1 |
| `relative_interval_seconds` | `null` | Aucun prédécesseur pour le premier échantillon |
| `relative_interval_status` | `no_predecessor` | L’intervalle précédent n’existe pas |

`observed_at` conserve aussi la chaîne civile. `received_at` est un champ distinct : il enregistre l’instant UTC de réception par le logiciel, ici `2026-12-12T13:02:52.190600+00:00`. Il ne sert pas à convertir ou interpréter le timestamp source.

## Ordre et intervalles relatifs

L’ordre est dérivé de la position dans le CSV et non d’une comparaison avec l’horloge locale. Deux timestamps civils valides peuvent fournir un intervalle relatif sans fuseau, à condition qu’ils soient comparables dans la même séquence source. Les intervalles nuls, négatifs ou non calculables sont qualifiés comme doublons, inversions ou indisponibles. Un échantillon ayant un timestamp invalide, un doublon ou une inversion est rejeté par la voie historique.

L’audit de l’artefact réel compte 1 516 948 lignes de données. Toutes les valeurs temporelles sont naïves. Aucune date invalide, répétition, inversion ou intervalle nul n’a été compté. Les 1 516 947 intervalles positifs ont une médiane de 10 secondes. L’audit marque 351 interruptions supérieures à 20 secondes, seuil défini comme deux fois cette médiane. Ces interruptions restent dans le fichier et dans l’audit.

## Garanties et frontière d’interprétation

Le code ne concatène pas `Z`, `UTC` ou un décalage au timestamp source. Il ne déduit pas de fuseau depuis le lieu, l’ordinateur ou l’horloge du serveur. La date de réception est une métadonnée logicielle de l’exécution, pas une correction du timestamp d’observation.

La présence d’une chaîne conforme à la syntaxe civile permet de vérifier sa forme et un ordre relatif. Elle ne suffit pas à identifier un instant UTC, un fuseau historique ou une heure locale avec ses règles d’été.

## Artefacts de référence

L’audit complet se trouve dans [`metropt3_audit.json`](artifacts/phase4/run-006/metropt3_audit.json). Le reçu complet et ses champs temporels se trouvent dans [`metropt3_trace_receipt.json`](artifacts/phase4/run-006/metropt3_trace_receipt.json).
