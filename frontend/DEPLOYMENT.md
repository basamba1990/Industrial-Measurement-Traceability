# Déploiement du frontend

Le frontend se trouve dans `frontend/`. Le dépôt de base ne contient ni projet Vercel, ni API HTTP documentée, ni authentification web. Le site fonctionne comme aperçu statique à partir de l’archive Phase 4 intégrée.

## Vérifications locales

Exécuter les commandes depuis `frontend/` :

```sh
pnpm install --frozen-lockfile
pnpm exec tsc --noEmit
pnpm lint
pnpm test
pnpm build
pnpm start
```

## Configuration Vercel

- Root Directory : `frontend`
- Framework : Next.js (détection automatique)
- Install Command : `pnpm install --frozen-lockfile`
- Build Command : `pnpm build`
- Output : sortie Next.js par défaut
- Variables d’environnement requises pour cet aperçu : aucune
- `NEXT_PUBLIC_API_URL` : ne pas définir tant qu’un endpoint backend documenté et vérifié n’existe pas
- Secrets : aucun secret frontend requis; ne jamais exposer une clé privée avec un préfixe `NEXT_PUBLIC_`

Le frontend ne lit pas un backend. Les métriques de service sont marquées indisponibles; le reçu MetroPT-3 est identifié comme archive historique, non live. Les résultats de tests locaux ne sont pas des résultats d’intégration de bout en bout.

## Publication

Une preview temporaire peut être créée sans connexion :

```sh
pnpm dlx vercel deploy --temporary --yes
```

La CLI utilisée ici indique que ce type de déploiement expire après 60 minutes s’il n’est pas réclamé. L’URL temporaire actuelle est `https://brisk-peridot-pgvnbgu.tmp.now`.

Pour une Preview rattachée à un projet durable, connecter le compte Vercel puis choisir ou créer le projet. Aucun domaine ni réglage DNS n’est configuré par ce dépôt. Ne pas pousser de commit ni promouvoir en production sans autorisation distincte.
