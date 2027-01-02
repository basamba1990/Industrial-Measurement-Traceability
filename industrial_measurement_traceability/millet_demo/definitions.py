"""Définitions du démonstrateur scientifique mil (données synthétiques fictives).

Toutes les valeurs descriptives de ce module sont des paramètres pédagogiques
fictifs destinés à la démonstration technique. Elles ne constituent ni des
recommandations agronomiques, ni des résultats expérimentaux réels.
"""
from __future__ import annotations

SYNTHETIC_NOTICE = (
    "DONNÉES SYNTHÉTIQUES FICTIVES — DÉMONSTRATION TECHNIQUE. "
    "AUCUN RÉSULTAT EXPÉRIMENTAL RÉEL DE L'ISRA."
)
SYNTHETIC_NOTICE_EN = (
    "SYNTHETIC FICTIONAL DATA — TECHNICAL DEMONSTRATION. "
    "NO REAL EXPERIMENTAL RESULT FROM ISRA."
)

PROJECT_CODE = "ISRA-DEMO-MIL-001"
PROJECT_TITLE = (
    "Évaluation comparative de l'effet de différentes stratégies de "
    "fertilisation sur la croissance et le rendement du mil au Sénégal"
)
PROJECT_DESCRIPTION = (
    "Projet pédagogique fictif destiné à démontrer les fonctionnalités d'IMT "
    "dans le contexte de la recherche agronomique."
)
PROJECT_DISCIPLINE = "Agronomie — productions végétales"
PROJECT_CROP = "Mil (Pennisetum glaucum)"
PROJECT_SITE = "Centre du Sénégal — site expérimental fictif"
PROJECT_CAMPAIGN = "2026"
PROJECT_RESPONSIBLE = "Responsable pédagogique fictif (démonstration IMT)"
PROJECT_OBJECTIVE = (
    "Évaluer comparativement différentes stratégies de fertilisation sur la "
    "croissance et le rendement du mil dans le cadre d'une démonstration "
    "expérimentale fictive."
)
PROJECT_START_DATE = "2026-07-01"
PROJECT_END_DATE = "2026-10-18"

PROTOCOL_DISPLAY_CODE = "PROT-MIL-FERT-001"
PROTOCOL_CODE = "prot-mil-fert-001"  # forme stockée (regex IMT minuscules)
PROTOCOL_TITLE = "Protocole comparatif d'évaluation de stratégies de fertilisation du mil"
PROTOCOL_VERSION = "1.0.0"

TREATMENTS: dict[str, str] = {
    "T0": "Témoin sans fertilisation ajoutée",
    "T1": "Fertilisation organique (apport pédagogique fictif, aucune dose recommandée)",
    "T2": "Fertilisation minérale (apport pédagogique fictif, aucune dose recommandée)",
    "T3": "Fertilisation organique et minérale combinée (paramètres pédagogiques fictifs)",
}
BLOCKS = [1, 2, 3, 4, 5]
VISIT_DAYS = [30, 50, 70, 110]

PROTOCOL_JSON: dict = {
    "objective": (
        "Comparer, dans un dispositif fictif en blocs complets randomisés, "
        "la croissance et le rendement du mil sous quatre stratégies de "
        "fertilisation pédagogiques."
    ),
    "hypothesis": (
        "Hypothèse de démonstration : les stratégies de fertilisation "
        "pourraient différer dans leurs effets sur la croissance et le "
        "rendement. Le générateur synthétique n'encode aucune différence "
        "moyenne entre traitements ; toute différence observée provient "
        "uniquement de la variation aléatoire documentée."
    ),
    "design": {
        "type": "Blocs complets randomisés (BCR)",
        "blocks": 5,
        "treatments": 4,
        "experimental_units": 20,
        "randomization": (
            "Dans chaque bloc, les quatre traitements sont affectés aux "
            "parcelles selon un tirage aléatoire reproductible (graine fixe "
            "documentée dans le script de génération)."
        ),
    },
    "treatments": TREATMENTS,
    "experimental_units": (
        "20 parcelles fictives identifiées MIL-B01-T0 … MIL-B05-T3 "
        "(un traitement par bloc, cinq blocs)."
    ),
    "observed_variables": [
        "plant_height_cm", "leaf_count", "stem_diameter_mm",
        "panicle_length_cm", "panicle_weight_g", "grain_yield_kg_ha",
        "soil_ph", "soil_moisture_percent", "rainfall_mm",
    ],
    "measurement_methods": {
        "plant_height_cm": "Règle graduée fictive, moyenne de plants sentinelles",
        "leaf_count": "Comptage fictif sur plants sentinelles",
        "stem_diameter_mm": "Pied à coulisse fictif à hauteur standard",
        "panicle_length_cm": "Règle graduée fictive (récolte uniquement)",
        "panicle_weight_g": "Balance fictive, masse sèche (récolte uniquement)",
        "grain_yield_kg_ha": "Récolte fictive extrapolée à l'hectare (finale uniquement)",
        "soil_ph": "Suspension sol-eau fictive",
        "soil_moisture_percent": "Sonde fictive, humidité volumique",
        "rainfall_mm": "Pluviomètre commun fictif, cumul depuis le semis",
    },
    "observation_frequency": "J+30, J+50, J+70 (croissance) et J+110 (récolte).",
    "collection_conditions": (
        "Données entièrement synthétiques générées par script reproductible ; "
        "aucune collecte terrain réelle."
    ),
    "planned_analyses": (
        "Statistiques descriptives par traitement ; ANOVA additive à deux "
        "facteurs (bloc + traitement) sur le rendement final si les "
        "conditions sont raisonnablement satisfaites, sinon INCONCLUSIVE "
        "motivé ; comparaisons multiples de Tukey uniquement si l'ANOVA est "
        "significative et les conditions satisfaites."
    ),
    "data_quality_criteria": [
        "Identifiants de parcelles uniques et stables",
        "Dates d'observation postérieures au semis et chronologiques",
        "Valeurs dans les bornes documentées du schéma scientifique",
        "Aucune correction silencieuse : les anomalies sont signalées",
    ],
    "methodological_limits": [
        "Données synthétiques fictives : aucune conclusion agronomique réelle",
        "Aucune dose n'est présentée comme une recommandation scientifique",
        "La conformité structurelle ne vaut pas validation scientifique",
    ],
    "synthetic_notice": SYNTHETIC_NOTICE,
}

EXPERIMENT_CODE = "EXP-MIL-001"
EXPERIMENT_TITLE = "Expérimentation comparative des stratégies de fertilisation du mil — campagne 2026"
EXPERIMENT_RESPONSIBLE = "Responsable pédagogique fictif (démonstration IMT)"

SCHEMA_ID = "mil.fertilization-2026"
SCHEMA_VERSION = "1.0.0"

# Variables du schéma imt-scientific-dataset.v1 (spec §7).
# "decimal" de la spec = type "number" du contrat IMT.
# Bornes : limites de plausibilité documentées pour la démonstration,
# pas des seuils agronomiques universels.
SCHEMA_VARIABLES: list[dict] = [
    {"key": "project_id", "label": "Identifiant du projet", "value_type": "string", "required": True},
    {"key": "experiment_id", "label": "Identifiant de l'expérimentation", "value_type": "string", "required": True},
    {"key": "plot_id", "label": "Identifiant de parcelle", "value_type": "string", "required": True},
    {"key": "block_id", "label": "Numéro de bloc", "value_type": "integer", "required": True, "minimum": 1, "maximum": 5},
    {"key": "treatment", "label": "Code du traitement", "value_type": "category", "required": True,
     "allowed_values": ["T0", "T1", "T2", "T3"]},
    {"key": "replication", "label": "Numéro de répétition", "value_type": "integer", "required": True, "minimum": 1, "maximum": 5},
    {"key": "sowing_date", "label": "Date de semis", "value_type": "date", "required": True},
    {"key": "observation_date", "label": "Date d'observation", "value_type": "datetime", "required": True},
    {"key": "plant_height_cm", "label": "Hauteur des plants", "value_type": "number", "required": True,
     "unit": "cm", "minimum": 0, "maximum": 350},
    {"key": "leaf_count", "label": "Nombre de feuilles", "value_type": "integer", "required": True,
     "minimum": 0, "maximum": 40},
    {"key": "stem_diameter_mm", "label": "Diamètre des tiges", "value_type": "number", "required": True,
     "unit": "mm", "minimum": 0, "maximum": 50},
    {"key": "panicle_length_cm", "label": "Longueur de panicule (récolte)", "value_type": "number", "required": False,
     "unit": "cm", "minimum": 0, "maximum": 100},
    {"key": "panicle_weight_g", "label": "Masse de panicule (récolte)", "value_type": "number", "required": False,
     "unit": "g", "minimum": 0, "maximum": 500},
    {"key": "grain_yield_kg_ha", "label": "Rendement en grains (final)", "value_type": "number", "required": False,
     "unit": "kg/ha", "minimum": 0, "maximum": 10000},
    {"key": "soil_ph", "label": "pH du sol", "value_type": "number", "required": True,
     "unit": "pH", "minimum": 3.5, "maximum": 9.5},
    {"key": "soil_moisture_percent", "label": "Humidité du sol", "value_type": "number", "required": True,
     "unit": "%", "minimum": 0, "maximum": 100},
    {"key": "rainfall_mm", "label": "Pluviométrie cumulée", "value_type": "number", "required": True,
     "unit": "mm", "minimum": 0, "maximum": 2000},
    {"key": "operator_id", "label": "Identifiant d'opérateur fictif", "value_type": "string", "required": True},
    {"key": "measurement_method", "label": "Méthode de mesure", "value_type": "string", "required": True},
]

SCIENTIFIC_SCHEMA_PAYLOAD: dict = {
    "contract_version": "imt-scientific-dataset.v1",
    "schema_id": SCHEMA_ID,
    "version": SCHEMA_VERSION,
    "discipline_id": "agronomy",
    "title": "Schéma mil — stratégies de fertilisation (campagne fictive 2026)",
    "allow_extra_fields": False,
    "variables": SCHEMA_VARIABLES,
}

DATA_HEADERS: list[str] = [v["key"] for v in SCHEMA_VARIABLES]

# Mapping CSV/Excel par défaut pour l'import du jeu de démonstration.
# unit_policy declared_only : aucune conversion d'unité n'est effectuée,
# les unités déclarées sont conservées telles quelles (NOT_PERFORMED).
def demo_import_spec() -> dict:
    numeric = {
        "plant_height_cm": "cm", "stem_diameter_mm": "mm",
        "panicle_length_cm": "cm", "panicle_weight_g": "g",
        "grain_yield_kg_ha": "kg/ha", "soil_ph": "pH",
        "soil_moisture_percent": "%", "rainfall_mm": "mm",
    }
    columns = []
    for var in SCHEMA_VARIABLES:
        col: dict = {
            "source": var["key"],
            "target": var["key"],
            "required": bool(var["required"]),
        }
        if var["value_type"] in {"number", "integer"}:
            col["value_type"] = var["value_type"]
        elif var["value_type"] in {"category", "date", "datetime"}:
            # Le pipeline CSV ne parse que string/number/integer/boolean ;
            # date/datetime du schéma se lient à des colonnes CSV string
            # (compatibilité validate_schema_binding), la validation de
            # format reste assurée par le schéma scientifique.
            col["value_type"] = "string"
        else:
            col["value_type"] = var["value_type"]
        if var["key"] in numeric:
            col["unit"] = numeric[var["key"]]
            col["unit_policy"] = "declared_only"
        columns.append(col)
    return {
        "version": "imt-csv-import.v1",
        "columns": columns,
        "timestamp": {"column": "observation_date"},
        "delimiter": ",",
        "encoding": "utf-8",
        "allow_extra_columns": False,
    }
