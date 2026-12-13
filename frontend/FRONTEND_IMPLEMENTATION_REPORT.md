# Rapport d’audit et d’implémentation du frontend

## Audit du dépôt de départ

Le dépôt public `basamba1990/Industrial-Measurement-Traceability` a été repris sur `main`, commit de base `316e51a9eae297137cce4b1c50901246bed9a319` (Phase 4). Cette révision contient le noyau Python, les contrats internes et le rejeu historique MetroPT-3. Elle ne contenait pas de frontend, de serveur HTTP, de schéma OpenAPI, de système d’authentification web, d’adaptateur PostgreSQL/Supabase ou de configuration Vercel.

Le magasin d’événements est en mémoire. Le runner MetroPT-3 est un harnais de trace déterministe. Le reçu `run-006` est un artefact de rejeu archivé, pas un résultat live.

## Frontend livré

Une application Next.js 16, React 19 et TypeScript est installée dans `frontend/`. Aucun fichier du backend Python n’a été modifié.

| Route | Fonction |
| --- | --- |
| `/dashboard` | Indicateurs indisponibles sans API; accès à l’archive run-006 clairement séparée |
| `/measurements` | Explorateur filtrable du seul échantillon d’archive fourni |
| `/traces` et `/traces/[id]` | Registre indisponible; détail de la trace archivée |
| `/integrity` | Valeurs du reçu et limites de contrôle; aucun recalcul dans le navigateur |
| `/executions` et `/executions/[id]` | Run archivé, identifié comme `DETERMINISTIC TRACE HARNESS` |
| `/demos/metropt-3` | Aperçu `HISTORICAL REPLAY — NOT LIVE SENSOR DATA` |

Le dépôt initial ne fournissait aucun composant d’interface réutilisable. Le frontend sépare la navigation, les états API, les badges, les cartes de sections, la chronologie, les explorateurs, la démonstration et le lecteur de reçu. La photo du compresseur est une illustration générique, distincte de toute preuve d’archive.

## Données, intégration et sécurité

Le reçu JSON et sa feuille CSS ont été récupérés depuis les artefacts complets du replay après constat de troncation dans la copie de conversation. Le reçu d’origine est conservé et incorporé sans correction.

L’horodatage source reste exactement `2020-02-01 00:00:00`; l’interface indique `TIMEZONE UNKNOWN — ORIGINAL CIVIL TIME PRESERVED`. Les badges de statut d’exécution et de classification restent distincts. La chaîne et les hashes ne sont pas recalculés côté navigateur. Le runner n’est pas présenté comme un modèle prédictif.

Aucun appel réseau n’est émis par cette version. Les tableaux de bord live, mesures, traces, intégrité indépendante, exécutions et rejeu serveur n’ont pas d’endpoint vérifié. Aucun secret ni `NEXT_PUBLIC_API_URL` n’est nécessaire.

Le dépôt ne définit pas d’authentification web. Le site ne peut donc pas servir de traces privées ni protéger des données industrielles confidentielles. Le contenu intégré est une archive issue du dépôt public; les futures données privées nécessitent une API et un contrôle d’accès côté serveur.

| Page | Contrat backend vérifié | Travail restant |
| --- | --- | --- |
| Dashboard | Non | API de métriques et de santé |
| Measurements | Non | API de liste et détail |
| Traces | Non | API de liste et détail |
| Integrity | Non | Rapport de vérification indépendant par trace |
| Executions | Non | API de liste, détail et reçus |
| MetroPT-3 | CLI/artefact archivé seulement | API de rejeu et récupération de reçu si prévue |

## Contrôles exécutés

- `pnpm lint` : réussi sans avertissement.
- `pnpm test` : 3 tests réussis. Ils protègent la sémantique du timestamp source, l’étiquetage d’archive et l’état API indisponible.
- `pnpm exec tsc --noEmit` : réussi.
- `pnpm build` : réussi; les routes principales et pages de détail sont générées.
- Smoke test de production local : HTTP 200 sur `/dashboard`, `/measurements`, `/traces`, `/integrity`, `/executions`, `/demos/metropt-3` et `/compressor-unsplash.jpg`.

Ces résultats valident le frontend local. Ils ne valident pas une intégration de bout en bout avec un backend inexistant.

## Publication et éléments en attente

`DEPLOYMENT.md` décrit le répertoire racine `frontend`, les commandes pnpm et l’absence de variables d’environnement requises. Un aperçu Vercel temporaire est maintenant publié : https://brisk-peridot-pgvnbgu.tmp.now. La CLI indique qu’il expirera dans 60 minutes s’il n’est pas réclamé.

Le contrôle HTTP après publication a renvoyé 200 sur les six routes principales, les trois pages de détail et l’image. Le navigateur a également rendu le dashboard. La première vérification CLI a signalé des 403 sur deux pages; les requêtes directes suivantes et l’inspection du navigateur ont toutes renvoyé 200.

Aucun commit ni push n’a été effectué. Les modifications restent locales dans `frontend/`. Aucun paramètre de production ni DNS n’a été modifié. Cette publication temporaire n’est pas rattachée à un projet Vercel du compte.
