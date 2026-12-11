# Convergence avec le moteur existant

Le noyau dispose déjà de `MeasurementTraceService`, de `EventStore`, de `ModelRunner`, de canonicalisation SHA-256 et de `TraceReceipt`. Les datasets publics doivent être adaptés autour de ces contrats, sans introduire d’abstraction parallèle inutile.

L’adaptateur public devra transformer une ligne sélectionnée en mesure déclarée, conserver la provenance du fichier, l’unité et le timestamp originaux, puis transmettre une entrée canonique au runner. Les événements devront distinguer ingestion, validation, transformation, entrée transmise, entrée consommée et sortie.

La provenance déclarée, l’intégrité logicielle, la qualité des données, l’exactitude métrologique et la validité physique du modèle resteront des statuts distincts. `VERIFIED_SOFTWARE_TRACE` ne devra pas être interprété comme validation physique.

Statut : conception préparée, code d’adaptateur `NOT STARTED`.
