#!/usr/bin/env python3
"""Build the explicitly synthetic IMT millet research demonstration workbook."""
from __future__ import annotations

import csv
import hashlib
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "agriculture-demo"
PROJECT_ID = "ISRA-DEMO-MIL-001"
PROJECT_TITLE = "Évaluation comparative de l'effet de différentes stratégies de fertilisation sur la croissance et le rendement du mil au Sénégal."
SOWING = date(2026, 7, 1)
TREATMENTS = {
    "T0": "Témoin — sans fertilisation supplémentaire",
    "T1": "Fertilisation organique — apport organique",
    "T2": "Fertilisation minérale — apport minéral",
    "T3": "Fertilisation combinée — association organique et minérale",
}
VISITS = [(30, "Végétation précoce"), (50, "Croissance végétative"), (70, "Développement reproductif"), (110, "Récolte")]
HEADERS = [
    "observation_id", "project_id", "plot_id", "block_id", "treatment", "replication",
    "sowing_date", "observation_date", "plant_height_cm", "leaf_count", "stem_diameter_mm",
    "panicle_length_cm", "panicle_weight_g", "grain_yield_kg_ha", "soil_ph",
    "soil_moisture_percent", "rainfall_mm", "operator_id", "measurement_method",
]

DICTIONARY = [
    ("observation_id", "Identifiant unique de l'observation", "Texte", "—", "Généré, combinaison parcelle-date", "Non vide et unique", "Une ligne par parcelle et date"),
    ("project_id", "Identifiant du projet", "Texte", "—", "Métadonnée du projet", "Égal à ISRA-DEMO-MIL-001", "Toutes les lignes"),
    ("plot_id", "Identifiant stable de l'unité expérimentale", "Texte", "—", "Plan de randomisation", "20 unités connues; stable dans le temps", "Ex. T0-R1"),
    ("block_id", "Bloc complet randomisé", "Texte", "—", "Plan expérimental", "B1 à B5; un traitement par bloc", "5 blocs"),
    ("treatment", "Code du traitement attribué", "Catégoriel", "—", "Plan expérimental", "T0, T1, T2 ou T3; stable par parcelle", "Affectation randomisée par bloc"),
    ("replication", "Numéro de répétition du traitement", "Entier", "—", "Plan expérimental", "1 à 5", "5 répétitions par traitement"),
    ("sowing_date", "Date de semis", "Date ISO-8601", "date", "Journal de parcelle synthétique", "Date valide antérieure aux observations", "Cycle fictif 2026"),
    ("observation_date", "Date de l'observation", "Date ISO-8601", "date", "Journal de collecte fictif", "Date valide >= semis", "J+30, J+50, J+70, J+110"),
    ("plant_height_cm", "Hauteur moyenne de plants sentinelles", "Décimal", "cm", "Règle graduée, moyenne de 5 plants fictifs", "0 à 350 cm; atypies signalées", "Mesure longitudinale"),
    ("leaf_count", "Nombre moyen de feuilles par plant sentinelle", "Décimal", "feuilles", "Comptage sur 5 plants fictifs", "0 à 40; atypies signalées", "Mesure longitudinale"),
    ("stem_diameter_mm", "Diamètre moyen de tige", "Décimal", "mm", "Pied à coulisse, hauteur standard fictive", "0 à 50 mm", "Mesure longitudinale"),
    ("panicle_length_cm", "Longueur de la panicule représentative", "Décimal", "cm", "Règle graduée", "0 à 100 cm; vide avant récolte = non applicable", "Mesure à récolte seulement"),
    ("panicle_weight_g", "Masse sèche moyenne de panicule représentative", "Décimal", "g", "Balance fictive, masse sèche", "0 à 500 g; vide avant récolte = non applicable", "Mesure à récolte seulement"),
    ("grain_yield_kg_ha", "Rendement en grains extrapolé par parcelle", "Décimal", "kg/ha", "Récolte fictive et extrapolation sur surface utile", "0 à 10000 kg/ha", "Mesure finale à J+110 seulement"),
    ("soil_ph", "pH du sol", "Décimal", "pH", "Suspension sol-eau fictive", "3.5 à 9.5; atypies signalées", "Mesure de parcelle répétée"),
    ("soil_moisture_percent", "Humidité volumique du sol", "Décimal", "% v/v", "Sonde fictive; humidité volumique", "0 à 100 %", "Mesure longitudinale"),
    ("rainfall_mm", "Pluviométrie cumulée depuis le semis", "Décimal", "mm", "Pluviomètre commun fictif, cumulé", "0 à 2000 mm; non décroissante", "Même valeur de campagne à date donnée"),
    ("operator_id", "Identifiant d'opérateur entièrement fictif", "Texte", "—", "Journal synthétique", "Préfixe OP-DEMO-", "Ne désigne aucune personne réelle"),
    ("measurement_method", "Méthode de collecte déclarée", "Texte", "—", "Protocole pédagogique fictif", "Non vide", "Doit correspondre au dictionnaire"),
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def make_rows() -> tuple[list[dict], list[dict]]:
    rng = random.Random(20261231)
    rows: list[dict] = []
    units: list[dict] = []
    block_effect = {f"B{i}": rng.gauss(0, 55) for i in range(1, 6)}
    cumulative_rain = {30: 128.0, 50: 266.0, 70: 398.0, 110: 514.0}
    treatment_codes = list(TREATMENTS)
    for rep in range(1, 6):
        block = f"B{rep}"
        allocation = treatment_codes[:]
        rng.shuffle(allocation)
        for position, treatment in enumerate(allocation, start=1):
            plot_id = f"{treatment}-R{rep}"
            field_position = f"{block}-P{position}"
            ph = round(rng.gauss(6.15, 0.23), 2)
            height_harvest = max(110.0, rng.gauss(151 + block_effect[block] * 0.08, 12))
            panicle_weight = max(12.0, rng.gauss(30, 5.5))
            panicle_len = max(18.0, rng.gauss(29, 3.3))
            # Equal expected response across treatments by design; treatment codes
            # do not enter the outcome-generating equation. Random variation is retained.
            yield_value = max(350.0, 690 + 2.3 * height_harvest + 12.0 * panicle_weight + block_effect[block] + rng.gauss(0, 135))
            units.append({
                "plot_id": plot_id, "block_id": block, "treatment": treatment,
                "replication": rep, "field_position": field_position,
                "randomization_note": f"Ordre de terrain aléatoire {position} dans {block}",
            })
            operator = f"OP-DEMO-{(rep + position) % 4 + 1:02d}"
            for day, stage in VISITS:
                visit_date = SOWING + timedelta(days=day)
                progress = {30: 0.28, 50: 0.58, 70: 0.88, 110: 1.0}[day]
                height = max(1, rng.gauss(height_harvest * progress, 4.2 + 4 * (1 - progress)))
                leaf_mean = {30: 5.3, 50: 8.7, 70: 11.6, 110: 12.2}[day]
                leaf_count = max(1, rng.gauss(leaf_mean, 0.8))
                diameter_mean = {30: 4.2, 50: 7.4, 70: 10.6, 110: 11.8}[day]
                diameter = max(1, rng.gauss(diameter_mean, 0.65))
                moisture_mean = {30: 19.5, 50: 16.4, 70: 12.8, 110: 9.1}[day]
                moisture = min(45, max(2, rng.gauss(moisture_mean, 2.2)))
                panicle = day == 110
                obs = {
                    "observation_id": f"{plot_id}-{visit_date:%Y%m%d}",
                    "project_id": PROJECT_ID,
                    "plot_id": plot_id,
                    "block_id": block,
                    "treatment": treatment,
                    "replication": rep,
                    "sowing_date": SOWING,
                    "observation_date": visit_date,
                    "plant_height_cm": round(height, 1),
                    "leaf_count": round(leaf_count, 1),
                    "stem_diameter_mm": round(diameter, 1),
                    "panicle_length_cm": round(panicle_len, 1) if panicle else None,
                    "panicle_weight_g": round(panicle_weight, 1) if panicle else None,
                    "grain_yield_kg_ha": round(yield_value, 1) if panicle else None,
                    "soil_ph": ph,
                    "soil_moisture_percent": round(moisture, 1),
                    "rainfall_mm": round(cumulative_rain[day] + rng.gauss(0, 0.8), 1),
                    "operator_id": operator,
                    "measurement_method": f"Fiche de terrain synthétique — {stage}",
                }
                rows.append(obs)
    rows.sort(key=lambda row: (row["observation_date"], row["block_id"], row["plot_id"]))
    units.sort(key=lambda row: (row["block_id"], row["field_position"]))
    return rows, units


def style_sheet(ws, widths: dict[str, float] | None = None) -> None:
    ws.freeze_panes = "A2"
    ws.sheet_view.showGridLines = False
    for cell in ws[1]:
        cell.font = Font(name="Aptos", bold=True, color="FFFFFF", size=10)
        cell.fill = PatternFill("solid", fgColor="174D3B")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 32
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font = Font(name="Aptos", size=9, color="23352D")
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    if widths:
        for col, width in widths.items():
            ws.column_dimensions[col].width = width
    # ExcelJS 4.4 cannot reliably ingest openpyxl structured-table relationships.
    # Keep the worksheet autofilter, but omit structured tables so the demo XLSX imports.
    ws.auto_filter.ref = ws.dimensions
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows, units = make_rows()
    csv_path = OUT / "ISRA-DEMO-MIL-001_donnees.csv"
    xlsx_path = OUT / "ISRA-DEMO-MIL-001_donnees.xlsx"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=HEADERS, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row[key].isoformat() if isinstance(row[key], date) else row[key] for key in HEADERS})

    wb = Workbook()
    meta = wb.active
    meta.title = "Métadonnées"
    meta.append(["Champ", "Valeur"])
    facts = [
        ("classification", "DÉMONSTRATION AGRICOLE — DONNÉES SYNTHÉTIQUES FICTIVES"),
        ("disclaimer", "Les données, observations, traitements et résultats présentés dans cette démonstration sont entièrement synthétiques. Ils ne proviennent pas de l’ISRA et ne constituent pas des résultats expérimentaux réels. Cette démonstration illustre les capacités techniques de la plateforme IMT."),
        ("project_id", PROJECT_ID), ("title", PROJECT_TITLE),
        ("discipline", "Agronomie — Productions végétales"), ("crop", "Mil (Pennisetum glaucum)"),
        ("site", "Centre du Sénégal — site fictif, coordonnées non réelles"), ("campaign", "2026"),
        ("responsible", "Dr Awa Fall — PERSONNE FICTIVE"),
        ("team", "Équipe pédagogique IMT — STRUCTURE FICTIVE; opérateurs OP-DEMO-01 à OP-DEMO-04 entièrement fictifs"),
        ("objective", "Évaluer, dans un dispositif expérimental fictif, l'effet de différentes stratégies de fertilisation sur la croissance, le développement et le rendement du mil."),
        ("specific_objectives", "Comparer croissance et rendement; décrire les différences; examiner les relations entre variables; calculer des indicateurs; documenter limites et incertitudes; produire un rapport reproductible."),
        ("start_date", SOWING.isoformat()), ("end_date", (SOWING + timedelta(days=110)).isoformat()),
        ("protocol", "Dispositif en blocs complets randomisés (BCRD), 4 traitements × 5 blocs = 20 unités expérimentales; affectation aléatoire des traitements dans chaque bloc."),
        ("collection", "Mesures synthétiques à J+30, J+50, J+70 et J+110; hauteur, feuilles et diamètre longitudinaux; panicules et rendement à la récolte."),
        ("data_source", "Générateur déterministe de démonstration IMT; aucune donnée terrain, institutionnelle ou ISRA."),
        ("expected_results", "Parcours de démonstration import → contrôle → analyse → indicateurs → rapport. Aucun effet de traitement n'est encodé dans le générateur des variables de rendement."),
        ("random_seed", "20261231"),
    ]
    for item in facts:
        meta.append(list(item))
    meta.append([])
    meta.append(["Unités expérimentales — liste maîtresse", "", "", "", "", ""])
    meta.append(["plot_id", "block_id", "treatment", "replication", "field_position", "randomization_note"])
    for unit in units:
        meta.append([unit[k] for k in ("plot_id", "block_id", "treatment", "replication", "field_position", "randomization_note")])
    style_sheet(meta, {"A": 27, "B": 66, "C": 18, "D": 15, "E": 22, "F": 44})
    meta.freeze_panes = "A2"

    data = wb.create_sheet("Données expérimentales")
    data.append(HEADERS)
    for row in rows:
        data.append([row[key] for key in HEADERS])
    widths = {"A": 28, "B": 21, "C": 13, "D": 12, "E": 12, "F": 12, "G": 15, "H": 17, "I": 18, "J": 14, "K": 20, "L": 19, "M": 19, "N": 20, "O": 12, "P": 22, "Q": 15, "R": 17, "S": 45}
    style_sheet(data, widths)
    data.freeze_panes = "A2"
    for row in data.iter_rows(min_row=2, min_col=7, max_col=8):
        for cell in row:
            cell.number_format = "yyyy-mm-dd"
    for row in data.iter_rows(min_row=2, min_col=9, max_col=17):
        for cell in row:
            cell.number_format = "0.0"

    dictionary = wb.create_sheet("Dictionnaire des variables")
    dictionary.append(["Nom", "Définition", "Type", "Unité", "Méthode de mesure", "Plage indicative", "Règle de validation"])
    for item in DICTIONARY:
        dictionary.append(list(item))
    style_sheet(dictionary, {"A": 26, "B": 42, "C": 18, "D": 16, "E": 46, "F": 42, "G": 48})
    log = wb.create_sheet("Journal des observations")
    log.append(["Date d'observation", "Jour après semis", "Phase", "Opérateur fictif", "Nombre de parcelles", "Provenance"])
    for day, stage in VISITS:
        log.append([SOWING + timedelta(days=day), day, stage, "OP-DEMO-01 à OP-DEMO-04 (fictifs)", 20, "Journal synthétique généré; aucune collecte terrain"])
    style_sheet(log, {"A": 21, "B": 20, "C": 33, "D": 42, "E": 22, "F": 60})
    for cell in log["A"][1:]:
        cell.number_format = "yyyy-mm-dd"
    protocol = wb.create_sheet("Protocole")
    protocol.append(["Rubrique", "Description"])
    protocol_rows = [
        ("Dispositif", "Blocs complets randomisés. Cinq blocs représentent un gradient spatial pédagogique. Chaque bloc contient les quatre traitements une fois."),
        ("Unités", "Vingt parcelles fictives indépendantes au niveau de l'assignation. Chaque parcelle porte un identifiant stable T0-R1 à T3-R5 et apparaît à quatre dates."),
        ("Randomisation", "Dans chaque bloc, ordre des quatre traitements tiré au sort avec la graine documentée 20261231. L'ordre de terrain est listé dans les métadonnées."),
        ("T0", TREATMENTS["T0"]), ("T1", TREATMENTS["T1"]), ("T2", TREATMENTS["T2"]), ("T3", TREATMENTS["T3"]),
        ("Mesures", "Hauteur, feuilles et diamètre mesurés aux jours 30, 50, 70 et 110; longueur/poids de panicule et rendement mesurés à la récolte uniquement."),
        ("Analyse primaire", "Comparaison du rendement final par ANOVA additive en blocs (traitement + bloc) si les observations sont équilibrées et les hypothèses raisonnables. Une observation finale par parcelle."),
        ("Hypothèses", "Aucune différence moyenne spécifique à un traitement n'est encodée par le générateur du rendement. La variation est aléatoire et les résultats observés découlent des valeurs produites."),
        ("Portée", "Exemple pédagogique synthétique. Ne représente aucun site, traitement, protocole, mesure ou résultat de l'ISRA."),
        ("Statut", "PENDING — aucune validation technique institutionnelle, validation statistique indépendante ou revue scientifique humaine n'est attribuée."),
    ]
    for item in protocol_rows:
        protocol.append(list(item))
    style_sheet(protocol, {"A": 26, "B": 120})
    wb.calculation.fullCalcOnLoad = True
    wb.calculation.forceFullCalc = True
    wb.calculation.calcMode = "auto"
    wb.save(xlsx_path)

    digest = sha256(xlsx_path)
    report = {
        "project_id": PROJECT_ID,
        "classification": "SYNTHETIC_DEMO_ONLY",
        "synthetic_disclaimer": facts[1][1],
        "csv_filename": csv_path.name,
        "csv_sha256": sha256(csv_path),
        "xlsx_filename": xlsx_path.name,
        "xlsx_sha256": digest,
        "rows": len(rows), "plots": len(units), "blocks": len({u['block_id'] for u in units}),
        "treatments": len(TREATMENTS), "dates": [(SOWING + timedelta(days=day)).isoformat() for day, _ in VISITS],
        "treatment_assignment_seed": 20261231,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": "PENDING",
        "note": "Le SHA-256 identifie les octets du fichier produit; il ne valide pas l'exactitude scientifique des mesures.",
    }
    (OUT / "provenance.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
