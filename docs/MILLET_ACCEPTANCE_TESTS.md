# Tests d'acceptation — démonstrateur mil

> **DONNÉES SYNTHÉTIQUES FICTIVES — DÉMONSTRATION TECHNIQUE. AUCUN RÉSULTAT EXPÉRIMENTAL RÉEL DE L'ISRA.**
>
> Ce document consigne le parcours réellement exécuté (repository mémoire, puis CI). Les chiffres ci-dessous sont des résultats obtenus lors de l'exécution de référence, pas des attendus codés en dur dans les tests.

## Parcours fonctionnel exécuté (20 étapes)

1. Création d'une organisation de test explicite et d'un utilisateur membre via l'onboarding existant — aucun contournement de membership.
2. Amorçage démo (`POST /api/v1/millet-demo/seed`, écriture requise) : projet `ISRA-DEMO-MIL-001`, protocole `PROT-MIL-FERT-001` v1.0.0, schéma `mil.fertilization-2026` v1.0.0, expérimentation `EXP-MIL-001`.
3. Second amorçage : réutilisation idempotente des mêmes objets.
4. Téléchargement du classeur généré (`GET /api/v1/millet-demo/workbook`) : 5 feuilles présentes.
5. Inspection du classeur (`POST /api/v1/imports/inspect`) : feuilles, en-têtes et aperçus réels, sans persistance.
6. Import de la feuille `EXPERIMENTAL_DATA` avec mapping, projet, schéma, expérimentation et protocole liés : 80 lignes acceptées sur 80, statut `PASS`.
7. Vérification du reçu : `VERIFIED` (intégrité des empreintes uniquement, jamais une validation scientifique).
8. Retrouve l'import par son identifiant ; SHA-256 du `.xlsx` original tracé dans les métadonnées et le reçu.
9. Contrôle qualité : statut `WARNING`, 20 parcelles, 0 doublon, 0 valeur hors bornes, 8 valeurs atypiques IQR signalées **et conservées**, 0 correction, 0 suppression.
10. Analyse statistique depuis les records importés : descriptives calculées, séries de croissance par traitement × date.
11. Rendements finaux moyens par traitement calculés (T0 à T3) avec intervalles de confiance.
12. ANOVA BCR : conditions satisfaites (Shapiro et Levene ≥ 0,05), F(3,12) = 0,482, p ≈ 0,701, eta² partiel ≈ 0,108.
13. Tukey non calculé, motif explicite (ANOVA non significative) — comportement attendu, le générateur n'encode aucun effet.
14. Indicateurs de suivi-évaluation calculés : 20 parcelles installées et observées, complétude finale 1,0, proportion traçable 1,0, hauteur finale moyenne ≈ 154,0 cm, anomalies = 1, rendements par traitement.
15. Rapport PDF généré : HTTP 200, en-têtes `%PDF-`, 9 parties, mention synthétique obligatoire, graphique construit depuis les moyennes calculées, SHA-256 du rapport en en-tête `X-Report-SHA256`.
16. Relecture du PDF et des indicateurs après génération (consultation ultérieure).
17. Reproduction : réimportation avec la même clé d'idempotence = même import ; rejeu de l'analyse = mêmes résultats et même provenance.
18. Immutabilité du protocole : une seconde version identique répond 409.
19. Permissions : un lecteur (viewer) lit le contrôle qualité mais reçoit 403 sur l'analyse et le rapport ; l'accès inter-organisations répond 404.
20. Données insuffisantes : l'analyse répond `INCONCLUSIVE` motivé au lieu d'inventer un résultat.

## Suites automatisées

- Backend : `tests/test_millet_demo_e2e.py` (4 tests : parcours complet Excel → qualité → statistiques → indicateurs → PDF ; erreurs Excel, permissions et isolation ; immutabilité et reproductibilité ; `INCONCLUSIVE` si données insuffisantes) inclus dans la suite complète.
- Frontend : `frontend/src/lib/millet-demo.test.ts` (3 tests sur les helpers d'API de la démo).
- Non-régression PostgreSQL locale : scripts de validation des migrations existants rejoués ; aucune migration nouvelle n'est introduite par cette tâche.

## Non testé / limites

- **Staging Supabase réel non exécuté** (aucun accès dans cet environnement) : le parcours est prouvé sur repository mémoire et en CI (PostgreSQL 16 éphémère pour les migrations existantes). Ne pas annoncer d'intégration Supabase réelle testée.
- Les compteurs de contrôles/analyses sont en mémoire du processus (réinitialisés au redémarrage).
- Les formules Excel sont lues en valeurs calculées (`data_only`) ; une formule jamais calculée vaut vide.
