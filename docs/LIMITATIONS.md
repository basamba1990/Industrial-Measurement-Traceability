# Limites et hypothèses

Le noyau et le moteur CSV valident des contrats logiciels. Ils ne vérifient pas l’exactitude physique d’une mesure, l’étalonnage d’un capteur, la qualité du réseau ou l’authenticité d’un équipement.

Une empreinte cryptographique détecte une modification du contenu couvert. Elle ne prouve pas que le contenu initial était vrai, elle n’authentifie pas son auteur (ce n’est pas une signature) et elle ne rend pas le stockage immuable. Voir la distinction intégrité / authenticité / immutabilité dans `docs/CSV_INGESTION_P0.md`.

Le stockage mémoire fourni (noyau et moteur CSV) est réservé aux tests et aux démonstrations locales. Il ne garantit ni durabilité, ni concurrence multi-processus, ni reprise après panne. L’API HTTP repose sur un SQLite local durable, mono-instance.

Les unités supportées sont limitées à celles déclarées dans `core/service.py` : pression (Pa, kPa, bar), température (K, degC), débit massique (kg/s) et vitesse (m/s). Un registre métrologique plus complet reste à définir. Le moteur CSV compare la mesure, la référence et la tolérance uniquement dans les unités explicitement déclarées dans la spécification d’import ; aucune conversion n’est inventée.

Aucune intégration MQTT, OPC UA, Modbus, Supabase, capteur physique ou interface web multi-utilisateur n’est implémentée. Une frontière PostgreSQL existe (`storage/postgres.py`) mais refuse toute connexion tant que le schéma cible n’est pas formellement validé et que des dépôts ne sont pas injectés. Le frontend présent dans le dépôt est une maquette de démonstration.

Les rapports CSV contiennent les valeurs brutes des colonnes lues, y compris les colonnes supplémentaires autorisées. Aucune politique de masquage ou de classification des données n’est implémentée : ne pas traiter de données clients avec le moteur CSV en l’état.

Les résultats `VERIFIED_SOFTWARE_TRACE` des tests sont synthétiques. Ils ne constituent pas une qualification industrielle ni une attestation indépendante du modèle.
