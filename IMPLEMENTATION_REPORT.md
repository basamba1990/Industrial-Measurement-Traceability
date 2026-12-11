# Rapport d’implémentation

## Périmètre construit

Le projet local contient un package Python autonome sous `industrial_measurement_traceability/`. Le service central valide les mesures, conserve la valeur brute, normalise un ensemble limité d’unités, déclare les événements, calcule les empreintes SHA-256, vérifie la chaîne, exécute un `ModelRunner` injecté et produit un `TraceReceipt` rejouable.

Les contrats `EventStore` et `ModelRunner` sont définis par protocoles. Le seul stockage fourni est un stockage mémoire explicitement réservé aux tests. Aucun adaptateur externe n’a été ajouté.

## Durcissement de la Phase 2

Les corrections appliquées au noyau couvrent les défauts reproduits avant correction :

- la chaîne d’événements est vérifiée avant toute utilisation de la mesure par le runner ; une chaîne invalide lève `EventChainInvalid` et le runner n’est pas appelé ;
- les événements et leurs charges imbriquées sont copiés en profondeur à l’entrée et à la sortie du stockage mémoire ;
- `verify_event_chain` rejette les chaînes vides, incomplètes, malformées, réordonnées ou falsifiées, ainsi que les champs d’événement supplémentaires non couverts par le hash ;
- la canonicalisation refuse les clés JSON non textuelles au lieu de les convertir silencieusement ;
- l’unicité globale d’une mesure est conservée sans divulguer l’identifiant de trace d’un autre propriétaire ;
- le reçu distingue la mesure reçue, la mesure validée, l’entrée transmise, l’entrée consommée et la sortie enregistrée ;
- les incohérences de version, d’identifiant d’exécution, d’empreinte d’entrée et d’empreinte de sortie produisent un état inconclusif ou une erreur métier, selon le point de détection ;
- les preuves malformées produisent un reçu inconclusif plutôt qu’une exception, et un blocage ultérieur n’ajoute pas de motif inconclusif contradictoire à un reçu vérifié.

## Tests réellement exécutés

La commande suivante a été exécutée depuis la racine :

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

Résultat exact : code de sortie `0`, `Ran 25 tests in 0.021s`, `OK`.

## Contrôles complémentaires

Le dépôt source `Quantum-Hybrid-PINN` est resté inchangé sur le commit `58581265b070d17836596b16c66df49ea5e4ab56`. Son diff de travail est nul.

Au contrôle de la Phase 2, le dépôt indépendant pointait localement et sur `origin/main` vers `c3cc39173c876b45578be195fec0febc99d18d2f`. Les changements n’étaient alors pas encore enregistrés dans un commit. Aucun commit, push ou déploiement n’a été réalisé au cours de cette phase.

Aucun secret, credential de production, accès PostgreSQL, Supabase, capteur, MQTT, OPC UA, Modbus, API web ou environnement de production n’a été utilisé.

## Limites

Le stockage mémoire n’est pas une persistance immuable de production. La chaîne SHA-256 établit une cohérence des événements selon la représentation canonique testée. Elle ne prouve pas l’exactitude physique de la mesure, l’étalonnage du capteur, l’identité matérielle de la source ni l’exactitude interne d’un modèle.

La classification `VERIFIED_SOFTWARE_TRACE` décrit uniquement la cohérence logicielle des preuves présentes dans ce noyau. Elle n’est produite que lorsque les contrôles couverts par le service réussissent. Les connecteurs industriels, l’authentification de production, la persistance durable et les contrôles métrologiques restent à développer.
