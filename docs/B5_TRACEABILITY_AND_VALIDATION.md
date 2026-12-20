# B5 — Rapport de traçabilité et plan de validation LAME

## Portée

Ce document décrit le premier POC de température et la frontière entre IMT, QHP et les futures données LAME. Il ne constitue ni une certification ISO/IEC 17025, ni une validation scientifique, ni un procès-verbal d'essai. Les fixtures présentes dans les tests sont synthétiques et ne représentent aucune mesure LAME.

## Matrice de traçabilité

| Exigence B5 | Implémentation actuelle | Preuve | Limite |
|---|---|---|---|
| Réception/validation d'une mesure | `contracts/v1/b5_temperature.py` | `tests/test_b5_temperature.py` | Pas de route HTTP B5 dans cet incrément |
| Identification instrument | Provenance `instrument` | Tests de structure | Référence fournie par l'appelant, non vérifiée |
| Unité et conversion | `K` et `degC`, normalisation Kelvin | Tests de conversion et zéro absolu | Pas de métrologie physique |
| Horodatage/provenance | UTC obligatoire, provenance versionnée | Tests de timestamps et empreintes | Pas d'horloge matérielle attestée |
| Idempotence | Empreinte déterministe mesure + provenance | Test de rejeu | La politique de conflit reste B4 |
| Certificat/incertitude | Statuts `available`/`unavailable` | Validation de contrat | Aucun certificat réel fourni ou vérifié |
| Preuve scientifique | Paquet QHP B5 référencé par la branche QHP homonyme | Contrats QHP et tests associés | Pas de conclusion scientifique automatique |

## Format minimal attendu d'une observation LAME future

Une observation réelle devra fournir, au minimum : identifiant capteur, type et identifiant instrument, valeur et unité, timestamp UTC, référence de certificat d'étalonnage, incertitude avec unité et niveau de couverture déclaré, conditions expérimentales, méthode de comparaison et référence de la source. L'adaptateur devra conserver les valeurs originales et produire l'objet canonique sans réécrire une donnée absente.

Les valeurs 20, 25, 30, 35 et 40 °C peuvent servir de fixtures synthétiques contrôlées ; elles doivent rester marquées `synthetic` jusqu'à réception d'un enregistrement LAME traçable.

## Plan de validation avec le LAME

1. **Préparer l'interface** : convenir du format d'export et du vocabulaire des instruments, unités, certificats et conditions.
2. **Recevoir un petit lot identifié** : obtenir les métadonnées et la chaîne de possession avec l'accord du LAME.
3. **Contrôler l'intégrité** : calculer les empreintes à la réception, conserver le document source et vérifier la cohérence des timestamps.
4. **Comparer** : définir à l'avance la référence, la méthode, les tolérances, l'incertitude et les règles PASS/FAIL/INCONCLUSIVE.
5. **Rejouer** : vérifier que le même enregistrement produit la même empreinte et que toute altération est détectée.
6. **Revue conjointe** : faire examiner les résultats par les responsables IMT, QHP et LAME avant toute conclusion scientifique.
7. **Étendre prudemment** : seulement après accord, ajouter l'adaptateur HTTP et les intégrations de stockage nécessaires ; ne pas activer Supabase dans ce périmètre.

## Risques et recommandations

Les empreintes SHA-256 détectent les changements de contenu mais ne signent pas l'identité de l'émetteur. Une provenance déclarée n'est pas une preuve indépendante. Les certificats, instruments, incertitudes et résultats scientifiques nécessitent des contrôles externes et une gouvernance de validation. La prochaine étape recommandée est une revue de contrat avec un jeu réel fourni par le LAME, sans mélange avec les fixtures synthétiques et sans fusion automatique de la branche B5.
