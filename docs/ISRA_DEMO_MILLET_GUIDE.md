# Guide utilisateur — démonstration agricole sur le mil

## Portée

La démonstration se trouve à `/demos/isra-research-evaluation`. Elle présente le projet fictif `ISRA-DEMO-MIL-001` dans l’application IMT. L’URL est locale à l’environnement de développement tant qu’aucun déploiement n’a été effectué.

> **DÉMONSTRATION AGRICOLE — DONNÉES SYNTHÉTIQUES FICTIVES**<br>
> Les données, observations, traitements et résultats présentés dans cette démonstration sont entièrement synthétiques. Ils ne proviennent pas de l’ISRA et ne constituent pas des résultats expérimentaux réels. Cette démonstration illustre les capacités techniques de la plateforme IMT.

## Parcours rapide

1. Ouvrir la route de démonstration depuis la navigation IMT.
2. Dans « Importer un jeu de données », choisir le classeur `ISRA-DEMO-MIL-001_donnees.xlsx` ou son équivalent CSV.
3. Pour le classeur, choisir la feuille « Données expérimentales ». Les quatre autres feuilles contiennent les métadonnées, le dictionnaire, le journal et le protocole.
4. Examiner l’aperçu et les associations proposées. Les noms de colonnes du jeu d’exemple sont déjà associés.
5. Cliquer sur « Lire, contrôler et calculer ».
6. Consulter le rapport qualité, les résumés par traitement, l’ANOVA avec effet de bloc, les indicateurs, les graphiques et les identifiants de session.
7. Cliquer sur « Imprimer / enregistrer en PDF » et choisir l’impression en PDF dans le navigateur. Le bouton du reçu JSON télécharge les paramètres et résultats de la session.

## Fichiers d’exemple

- Classeur : `artifacts/agriculture-demo/ISRA-DEMO-MIL-001_donnees.xlsx`
- CSV : `artifacts/agriculture-demo/ISRA-DEMO-MIL-001_donnees.csv`
- Provenance et empreintes : `artifacts/agriculture-demo/provenance.json`

Le classeur contient cinq feuilles. La feuille de données comprend 80 lignes, 19 colonnes, 20 parcelles, quatre traitements, cinq blocs et quatre dates d’observation. Chaque parcelle possède une mesure finale de rendement. Les variables de croissance sont longitudinales.

Les contrôles attendus sur le jeu d’exemple indiquent 100 % de complétude des cellules applicables, aucun identifiant d’observation dupliqué, aucun couple parcelle-date dupliqué et 80 observations techniquement conformes selon les règles de la démo.

Les moyennes de rendement calculées sont proches de 1 341,0 kg/ha pour T0, 1 421,4 kg/ha pour T1, 1 471,0 kg/ha pour T2 et 1 408,7 kg/ha pour T3. L’ANOVA additive en blocs donne `F(3,12) = 0,4825` et `p = 0,7006` sur ce jeu synthétique. Aucun effet significatif n’est indiqué par ce test global.

## Provenance et confidentialité

La page lit le fichier dans le navigateur. Elle ne l’envoie pas à l’API IMT et ne l’enregistre pas dans une base de données. L’empreinte SHA-256, l’identifiant d’import et l’identifiant d’analyse sont conservés dans l’état de la session seulement. Recharger ou fermer la page efface l’historique local.

Le reçu JSON et le PDF obtenu par impression du navigateur ne sont pas des enregistrements serveur scellés. Aucun journal multi-organisation n’est créé par cette démo. L’empreinte aide à reconnaître les octets d’un fichier; elle ne certifie pas les mesures ni une validation scientifique.

## Limites de l’analyse

L’analyse descriptive et l’ANOVA portent sur le rendement final. Le modèle inclut le traitement et le bloc. Des diagnostics exploratoires de normalité et d’homogénéité sont affichés. L’interface ne lance pas de test post-hoc.

Les graphiques de croissance résument la hauteur moyenne observée par date et traitement. Le module ne réalise pas encore toutes les comparaisons demandées pour chacune des variables agronomiques, les corrélations exploratoires, un rapport PDF backend, un historique persistant ou un suivi-évaluation complet avec valeurs de référence, écarts et responsables.

## Lancer localement

Depuis `frontend/` :

```bash
pnpm install
pnpm dev
```

Ouvrir `http://localhost:3000/demos/isra-research-evaluation`. Pour la validation de production locale, utiliser `pnpm build` puis `pnpm start`.
