# Limites et hypothèses

Le noyau valide un contrat logiciel de mesure. Il ne vérifie pas l’exactitude physique d’une mesure, l’étalonnage d’un capteur, la qualité du réseau ou l’authenticité d’un équipement.

Une empreinte cryptographique détecte une modification du contenu couvert. Elle ne prouve pas que le contenu initial était vrai.

Le stockage mémoire fourni est réservé aux tests. Il ne garantit ni durabilité, ni concurrence multi-processus, ni reprise après panne.

Les unités supportées sont limitées à celles déclarées dans `core/service.py`. Un registre métrologique plus complet reste à définir.

Aucune intégration MQTT, OPC UA, Modbus, PostgreSQL, Supabase, capteur physique ou interface web n’est implémentée.

Les résultats `VERIFIED_SOFTWARE_TRACE` des tests sont synthétiques. Ils ne constituent pas une qualification industrielle ni une attestation indépendante du modèle.
