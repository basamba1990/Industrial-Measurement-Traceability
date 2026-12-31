# Rapport technique final — démonstration agricole sur le mil

**Conclusion.** Une démonstration locale fonctionnelle importe et analyse réellement les fichiers CSV et XLSX synthétiques. Le parcours a été vérifié dans Chromium, y compris sur le build de production local. L’import reste dans le navigateur : aucun transfert API, historique persistant ni rapport PDF backend n’a été réalisé. La branche n’a pas été commitée, fusionnée ou déployée.

## A. État initial

Le dépôt existant est une application IMT avec un frontend Next.js 16, React 19 et TypeScript, une API FastAPI et des intégrations Supabase. Il contient déjà les fonctions industrielles de traçabilité et le cas MetroPT-3, ainsi qu’une base de démonstration « ISRA Research & Evaluation » sur `main`.

La branche de travail `feat/agricultural-demo-local` part du commit `058d83dd13c18a5ac003be5d9670c693dc4ee44d`. L’examen a identifié l’absence d’un jeu agricole importé et analysé de bout en bout, d’un traitement XLSX vérifié, d’un jeu de données synthétiques dédié au mil et d’un guide correspondant. L’API, le stockage et l’historique existants n’ont pas été étendus pour cette démo.

## B. Travaux réalisés

Une route de démonstration locale a été ajoutée à `/demos/isra-research-evaluation`. Elle réutilise l’application et sa navigation IMT. Elle importe les données côté navigateur, permet de choisir une feuille Excel, montre un aperçu, propose l’association des colonnes, exécute des contrôles qualité et calcule des résultats à partir des lignes importées.

Le jeu `ISRA-DEMO-MIL-001` comprend 80 observations longitudinales, 19 colonnes, 20 parcelles, quatre traitements et cinq blocs. Le classeur comporte cinq feuilles : métadonnées, données expérimentales, dictionnaire, journal des observations et protocole. Le dispositif est un bloc complet randomisé fictif. Les données originales de démonstration restent disponibles en XLSX et CSV.

Les traitements comprennent des résumés descriptifs du rendement final, des intervalles de confiance par traitement, une ANOVA additive avec effet de bloc, des diagnostics exploratoires, des indicateurs de rendement, des graphiques et une matrice de suivi-évaluation pédagogique. L’interface calcule l’empreinte SHA-256 et produit un reçu JSON de session. Le bouton d’impression ouvre l’impression navigateur.

**Mention affichée dans la démonstration :** « Les données, observations, traitements et résultats présentés dans cette démonstration sont entièrement synthétiques. Ils ne proviennent pas de l’ISRA et ne constituent pas des résultats expérimentaux réels. Cette démonstration illustre les capacités techniques de la plateforme IMT. »

Fichiers ajoutés :

- `scripts/create_isra_millet_demo.py` : générateur déterministe du jeu de données.
- `frontend/src/lib/agriculture-demo.ts` : lecture CSV, contrôles, calculs et statistiques.
- `frontend/src/lib/agriculture-demo.test.ts` et `frontend/src/lib/agriculture-import.test.ts` : tests unitaires et import des artefacts réels.
- `docs/ISRA_DEMO_MILLET_GUIDE.md` : guide utilisateur.
- `artifacts/agriculture-demo/` : XLSX, CSV, provenance et PDF d’impression locale.
- `frontend/public/demos/agriculture/` : fichiers d’exemple téléchargeables depuis la démo.

Fichiers modifiés : `README.md`, `frontend/package.json`, `frontend/pnpm-lock.yaml`, `frontend/src/app/demos/isra-research-evaluation/page.tsx` et `frontend/src/components/app-shell.tsx`. ExcelJS 4.4 est utilisé pour lire XLSX dans le navigateur. Une incompatibilité avec les tables structurées ExcelJS/OpenPyXL a été corrigée en supprimant ces tables du fichier généré et en conservant les filtres des feuilles.

Aucune migration ni modification backend n’a été effectuée. Aucun changement n’a été apporté à MetroPT-3 ou aux configurations sensibles.

## C. Résultats des tests

| Vérification | Résultat |
|---|---|
| Tests frontend Vitest | 42 réussis, 0 échoué |
| Tests Python du dépôt | 199 réussis, 4 ignorés, 0 échoué |
| ESLint | Réussi, aucune erreur |
| TypeScript | Réussi, aucune erreur |
| Build Next.js | Réussi |
| Import navigateur local | XLSX et CSV équivalent importés dans Chromium; le classeur comporte cinq feuilles, la feuille expérimentale 80 lignes et 19 colonnes, et l’analyse produit les résultats attendus |
| Vérification après le build final | Import du XLSX réel, clic d’impression confirmé, reçu JSON téléchargé et vérifié, PDF local produit; aucune erreur JavaScript |
| Vérification du PDF | Six pages; le texte extrait comprend l’avertissement synthétique, l’identifiant du projet, la feuille, les résultats et l’empreinte source |
| Tests de la nouvelle fonctionnalité en production | Non exécutés : cette branche n’a pas été déployée |

Le reçu JSON de la vérification finale indique le projet `ISRA-DEMO-MIL-001`, 80 lignes, la feuille « Données expérimentales », le statut `PENDING` et l’empreinte XLSX concordante. Ce reçu provient de la session locale et n’est pas conservé dans le dépôt comme journal serveur.

Sur les 20 rendements synthétiques, les moyennes calculées sont de 1 341,0 kg/ha pour T0, 1 421,4 pour T1, 1 471,0 pour T2 et 1 408,7 pour T3. L’ANOVA avec blocs donne `F(3,12) = 0,4825` et `p = 0,7006`. Ce test global n’indique pas de différence statistiquement significative dans ce jeu synthétique.

Les tests automatisés ne couvrent pas toute la matrice initiale : les imports malformés, volumineux ou répétés, tous les défauts d’unités et l’isolation multi-organisation n’ont pas été validés de bout en bout. L’analyse statistique reste limitée principalement au rendement final; aucun test post-hoc n’est lancé.

## D. État réel des fonctionnalités et du déploiement

| Fonctionnalité | Statut | Portée vérifiée |
|---|---|---|
| Page de démonstration et navigation IMT | `DEMONSTRATION_ONLY` | Route locale accessible; pas de déploiement de la branche |
| Import réel XLSX/CSV et sélection de feuille | `IMPLEMENTED_AND_VERIFIED` | Vérifié localement dans Chromium sur les fichiers d’exemple |
| Contrôle qualité | `PARTIALLY_IMPLEMENTED` | Contrôles structurels et agronomiques de base vérifiés; la matrice complète d’erreurs et d’alertes n’est pas couverte |
| Comparaison statistique | `PARTIALLY_IMPLEMENTED` | Résumés de rendement, IC par traitement, ANOVA en blocs et diagnostics exploratoires; pas de post-hoc ni d’analyse complète de toutes les variables |
| Indicateurs et visualisations | `PARTIALLY_IMPLEMENTED` | Indicateurs et graphiques calculés à partir des lignes importées; couverture partielle des indicateurs demandés |
| Suivi-évaluation | `PARTIALLY_IMPLEMENTED` | Matrice pédagogique présente; références, écarts, responsables et suivi complet ne sont pas persistés |
| PDF scientifique | `DEMONSTRATION_ONLY` | PDF imprimé localement depuis le navigateur et vérifié; aucun générateur PDF backend ni historique serveur |
| Historique persistant, API agricole, stockage et isolation multi-tenant | `NOT_IMPLEMENTED` | L’import et les identifiants restent dans l’état de session du navigateur |
| Déploiement de cette branche | `NOT_IMPLEMENTED` | Aucun déploiement Vercel ou Render effectué |

Les vérifications publiques du 31 décembre 2026 ont donné HTTP 200 pour la page d’accueil Vercel et `/health` de l’API Render. La route publique `/demos/isra-research-evaluation` répond aussi HTTP 200, mais son HTML initial ne contient ni l’identifiant du projet ni les marqueurs attendus de la nouvelle démonstration. Ce résultat ne confirme donc pas le déploiement de cette branche. La racine de l’API Render répond HTTP 404.

## E. Accès à la démonstration

L’URL locale documentée est `http://localhost:3000/demos/isra-research-evaluation`. Depuis `frontend/`, lancer `pnpm install`, puis `pnpm dev`. Pour reproduire les essais sur build, exécuter `pnpm build`, puis `pnpm start`.

Le projet unique est `ISRA-DEMO-MIL-001`. Dans l’interface, sélectionner le classeur, choisir la feuille « Données expérimentales », examiner l’aperçu et les associations de colonnes, puis cliquer sur « Lire, contrôler et calculer ». Pour créer le PDF, choisir « Imprimer / enregistrer en PDF » et sélectionner un périphérique PDF dans le navigateur. Le reçu JSON se télécharge séparément.

- [Classeur XLSX synthétique](/home/ubuntu/imt-review/artifacts/agriculture-demo/ISRA-DEMO-MIL-001_donnees.xlsx)
- [Données CSV équivalentes](/home/ubuntu/imt-review/artifacts/agriculture-demo/ISRA-DEMO-MIL-001_donnees.csv)
- [Provenance et empreintes](/home/ubuntu/imt-review/artifacts/agriculture-demo/provenance.json)
- [PDF imprimé depuis la session locale](/home/ubuntu/imt-review/artifacts/agriculture-demo/ISRA-DEMO-MIL-001_rapport_session_locale.pdf)
- [Guide utilisateur](/home/ubuntu/imt-review/docs/ISRA_DEMO_MILLET_GUIDE.md)

Le PDF est une impression du tableau de bord après import. Il ne s’agit pas d’un rapport généré ou archivé par le backend. Fermer ou recharger la page efface les identifiants et l’historique locaux.

## F. État GitHub et déploiement

- **Branche :** `feat/agricultural-demo-local`.
- **Base :** commit `058d83dd13c18a5ac003be5d9670c693dc4ee44d`, identique au `main` local au démarrage.
- **Commit de cette mission :** aucun.
- **Working tree :** modifications non commitées dans cinq fichiers suivis et nouveaux fichiers de la démo, des tests, de la documentation et des artefacts listés ci-dessus.
- **Pull request / merge :** aucun.
- **Vercel :** aucun déploiement de la branche. L’application publique répond, mais le contenu observé ne vérifie pas la nouvelle démonstration.
- **Render :** aucun déploiement de cette branche ni modification de l’API. `/health` répond HTTP 200; `/` répond HTTP 404.

Aucune migration de production, sauvegarde, restauration ou modification de configuration n’a été nécessaire ou effectuée.