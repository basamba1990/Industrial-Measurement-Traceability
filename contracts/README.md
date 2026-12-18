# Contrat `lame-trace-envelope.v1`

Le schéma versionné est `lame-trace-envelope.v1.schema.json`. Les deux dépôts contiennent une copie identique du schéma et des vecteurs de canonique.

## Sérialisation et hachages

`lame-json-utf8-sortkeys.v1` accepte des valeurs JSON. Les clés d'objet sont des chaînes ASCII triées par ordre lexicographique. Les chaînes sont encodées en UTF-8 sans échapper les caractères Unicode. Les séparateurs ne contiennent pas d'espaces. Les nombres finis utilisent les chiffres décimaux les plus courts permettant de retrouver le même flottant; la notation exponentielle est développée, les flottants entiers deviennent des entiers et `-0` devient `0`. Les valeurs entières doivent rester dans la plage sûre JavaScript (±9 007 199 254 740 991). Les tableaux conservent leur ordre. Les nombres non finis sont représentés par une sentinelle explicite uniquement dans les tests du sérialiseur; le validateur de mesure les refuse.

SHA-256 est calculé sur les octets UTF-8 canoniques de l'objet indiqué, avant d'ajouter son champ d'empreinte. `measurement.data_sha256` porte sur les champs de mesure sans empreinte. `transmission.input_sha256` porte sur l'objet exact `exact_qhp_input`. `model_execution.consumed_input_sha256` doit être identique à cette empreinte. `result_sha256` porte sur l'objet `result`. Le reçu ajoute enfin `envelope_sha256` sur l'enveloppe complète et `receipt_sha256` sur le reçu sans son propre champ de hachage.

Les vecteurs exécutés en Python et TypeScript couvrent l'ordre des clés, les valeurs UTF-8, les unités, null, des décimaux, les flottants entiers, la notation exponentielle, le zéro négatif et les valeurs non finies réservées au test du sérialiseur. Les valeurs du scénario B1 sont dans ce domaine. Toute nouvelle extension du profil doit ajouter des vecteurs partagés avant d'être utilisée.

## Portée des preuves

Une empreinte SHA-256 permet de détecter une différence de contenu lorsque la valeur de référence est fiable. Elle ne signe pas l'identité de l'émetteur et ne prouve pas qu'un modèle scientifique particulier a réellement exécuté les octets déclarés. Le champ `consumed_input_sha256` est une affirmation du runner; IMT vérifie qu'elle correspond à l'entrée transmise. L'attestation cryptographique indépendante n'est pas implémentée.

Le parcours local utilise le stockage événementiel en mémoire prévu pour les tests. Il n'est pas durable. Le calcul PVT réutilisé est l'équation de gaz simplifiée déjà présente dans `qhp/apps/api/pvt_physics_engine.py`; sa densité est un résultat logiciel illustratif, sans validation scientifique. Aucune acquisition physique, donnée LAME, connexion Supabase ou exécution PCCV n'a lieu.

## Démonstration

Depuis `phase-b-work/imt`, lancer :

```sh
python3 scripts/lame_trace_demo.py
```

Le script écrit `phase-b-work/artifacts/lame-trace-receipt.synthetic.json` et affiche le statut, les identifiants, le résultat et l'empreinte du reçu.
