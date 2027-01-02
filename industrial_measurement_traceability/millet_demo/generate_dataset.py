"""Générateur reproductible du jeu de données synthétique mil.

Graine fixe documentée (20261231). Le générateur n'encode AUCUNE différence
moyenne entre traitements : les codes de traitement n'entrent pas dans
l'équation des variables de résultat. Toute différence observée dans les
données provient uniquement de la variation aléatoire reproductible.

Les valeurs sont plausibles pour une démonstration informatique ; elles ne
sont pas des observations agronomiques réelles.
"""
from __future__ import annotations

import csv
import hashlib
import json
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .definitions import (
    BLOCKS, DATA_HEADERS, EXPERIMENT_CODE, PROJECT_CAMPAIGN, PROJECT_CODE,
    PROJECT_RESPONSIBLE, PROJECT_SITE, PROJECT_TITLE, PROTOCOL_DISPLAY_CODE,
    PROTOCOL_JSON, PROTOCOL_VERSION, SCHEMA_VARIABLES, SYNTHETIC_NOTICE,
    TREATMENTS, VISIT_DAYS,
)

SEED = 20261231
SOWING = date(2026, 7, 1)


def plot_id_for(block: int, treatment: str) -> str:
    return f"MIL-B{block:02d}-{treatment}"


def make_rows() -> tuple[list[dict], list[dict]]:
    rng = random.Random(SEED)
    rows: list[dict] = []
    units: list[dict] = []
    block_effect = {b: rng.gauss(0, 55) for b in BLOCKS}
    cumulative_rain = {30: 128.0, 50: 266.0, 70: 398.0, 110: 514.0}
    treatment_codes = list(TREATMENTS)
    for block in BLOCKS:
        allocation = treatment_codes[:]
        rng.shuffle(allocation)
        for position, treatment in enumerate(allocation, start=1):
            plot_id = plot_id_for(block, treatment)
            ph = round(rng.gauss(6.15, 0.23), 2)
            height_harvest = max(110.0, rng.gauss(151 + block_effect[block] * 0.08, 12))
            panicle_weight = max(12.0, rng.gauss(30, 5.5))
            panicle_len = max(18.0, rng.gauss(29, 3.3))
            # Aucun effet traitement dans l'équation : égalité d'espérance
            # entre traitements par construction du générateur.
            yield_value = max(
                350.0,
                690 + 2.3 * height_harvest + 12.0 * panicle_weight
                + block_effect[block] + rng.gauss(0, 135),
            )
            units.append({
                "plot_id": plot_id, "block_id": block, "treatment": treatment,
                "replication": block,
                "field_position": f"B{block}-P{position}",
                "randomization_note": f"Ordre de terrain aléatoire {position} dans le bloc {block} (graine {SEED})",
            })
            operator = f"OP-DEMO-{(block + position) % 4 + 1:02d}"
            for day in VISIT_DAYS:
                visit_date = SOWING + timedelta(days=day)
                progress = {30: 0.28, 50: 0.58, 70: 0.88, 110: 1.0}[day]
                height = max(1, rng.gauss(height_harvest * progress, 4.2 + 4 * (1 - progress)))
                leaf_mean = {30: 5.3, 50: 8.7, 70: 11.6, 110: 12.2}[day]
                leaf_count = max(1, rng.gauss(leaf_mean, 0.8))
                diameter_mean = {30: 4.2, 50: 7.4, 70: 10.6, 110: 11.8}[day]
                diameter = max(1, rng.gauss(diameter_mean, 0.65))
                moisture_mean = {30: 19.5, 50: 16.4, 70: 12.8, 110: 9.1}[day]
                moisture = min(45, max(2, rng.gauss(moisture_mean, 2.2)))
                harvest = day == 110
                rows.append({
                    "project_id": PROJECT_CODE,
                    "experiment_id": EXPERIMENT_CODE,
                    "plot_id": plot_id,
                    "block_id": block,
                    "treatment": treatment,
                    "replication": block,
                    "sowing_date": SOWING.isoformat(),
                    "observation_date": f"{visit_date.isoformat()}T00:00:00Z",
                    "plant_height_cm": round(height, 1),
                    "leaf_count": int(round(leaf_count)),
                    "stem_diameter_mm": round(diameter, 1),
                    "panicle_length_cm": round(panicle_len, 1) if harvest else "",
                    "panicle_weight_g": round(panicle_weight, 1) if harvest else "",
                    "grain_yield_kg_ha": round(yield_value, 1) if harvest else "",
                    "soil_ph": ph,
                    "soil_moisture_percent": round(moisture, 1),
                    "rainfall_mm": round(cumulative_rain[day] + rng.gauss(0, 0.8), 1),
                    "operator_id": operator,
                    "measurement_method": f"Fiche de terrain synthétique — J+{day}",
                })
    rows.sort(key=lambda r: (r["observation_date"], r["block_id"], r["plot_id"]))
    units.sort(key=lambda u: (u["block_id"], u["field_position"]))
    return rows, units


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_csv_bytes(rows: list[dict]) -> bytes:
    import io
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=DATA_HEADERS, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8")


def build_workbook_bytes(rows: list[dict], units: list[dict], *, generated_on: date | None = None) -> bytes:
    """Construit le classeur .xlsx en mémoire (5 feuilles de la spec §8)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    generated = generated_on or datetime.now(timezone.utc).date()
    wb = Workbook()

    def style(ws, widths):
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
        for col, width in widths.items():
            ws.column_dimensions[col].width = width
        ws.auto_filter.ref = ws.dimensions
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True

    # Feuille 1 : METADATA
    meta = wb.active
    meta.title = "METADATA"
    meta.append(["Champ", "Valeur"])
    facts = [
        ("synthetic_notice", SYNTHETIC_NOTICE),
        ("project_code", PROJECT_CODE),
        ("project_title", PROJECT_TITLE),
        ("site", PROJECT_SITE),
        ("campaign", PROJECT_CAMPAIGN),
        ("experiment_code", EXPERIMENT_CODE),
        ("protocol_code", PROTOCOL_DISPLAY_CODE),
        ("protocol_version", PROTOCOL_VERSION),
        ("responsible", PROJECT_RESPONSIBLE),
        ("generated_on", generated.isoformat()),
        ("random_seed", str(SEED)),
        ("description", (
            "Jeu de données synthétique généré par script reproductible "
            "(graine fixe). Aucun effet moyen de traitement n'est encodé "
            "dans le générateur. Données fictives de démonstration "
            "technique uniquement."
        )),
    ]
    for item in facts:
        meta.append(list(item))
    meta.append([])
    meta.append(["Unités expérimentales — liste maîtresse", "", "", "", "", ""])
    meta.append(["plot_id", "block_id", "treatment", "replication", "field_position", "randomization_note"])
    for unit in units:
        meta.append([unit["plot_id"], unit["block_id"], unit["treatment"], unit["replication"],
                     unit["field_position"], unit["randomization_note"]])
    style(meta, {"A": 27, "B": 70, "C": 18, "D": 15, "E": 22, "F": 52})

    # Feuille 2 : EXPERIMENTAL_DATA
    data = wb.create_sheet("EXPERIMENTAL_DATA")
    data.append(DATA_HEADERS)
    for row in rows:
        out = []
        for key in DATA_HEADERS:
            value = row[key]
            if key in {"sowing_date"}:
                out.append(date.fromisoformat(value))
            elif key == "observation_date":
                out.append(datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None))
            elif value == "":
                out.append(None)
            else:
                out.append(value)
        data.append(out)
    style(data, {"A": 21, "B": 16, "C": 15, "D": 11, "E": 12, "F": 13, "G": 14, "H": 19,
                 "I": 17, "J": 12, "K": 19, "L": 20, "M": 19, "N": 20, "O": 11, "P": 21,
                 "Q": 14, "R": 15, "S": 38})
    for row in data.iter_rows(min_row=2, min_col=7, max_col=8):
        for cell in row:
            cell.number_format = "yyyy-mm-dd" if cell.column_letter == "G" else "yyyy-mm-ddThh:mm:ss"
    for row in data.iter_rows(min_row=2, min_col=9, max_col=17):
        for cell in row:
            if cell.value is not None:
                cell.number_format = "0.0"

    # Feuille 3 : VARIABLE_DICTIONARY
    dictionary = wb.create_sheet("VARIABLE_DICTIONARY")
    dictionary.append(["variable", "definition", "type", "unit", "validation_rule",
                       "minimum", "maximum", "source"])
    bounds = {
        "plant_height_cm": "0 à 350 cm (plausibilité démo)", "leaf_count": "0 à 40",
        "stem_diameter_mm": "0 à 50 mm", "panicle_length_cm": "0 à 100 cm, récolte seulement",
        "panicle_weight_g": "0 à 500 g, récolte seulement", "grain_yield_kg_ha": "0 à 10000 kg/ha, final seulement",
        "soil_ph": "3.5 à 9.5", "soil_moisture_percent": "0 à 100 %", "rainfall_mm": "0 à 2000 mm, cumulée",
        "block_id": "1 à 5", "replication": "1 à 5", "treatment": "T0, T1, T2 ou T3",
    }
    sources = {
        "project_id": "Métadonnée du projet démo", "experiment_id": "Métadonnée de l'expérimentation",
        "plot_id": "Plan de randomisation du générateur", "block_id": "Plan expérimental BCR",
        "treatment": "Plan expérimental BCR", "replication": "Numéro de bloc (1 répétition/bloc)",
        "sowing_date": "Calendrier fictif du générateur", "observation_date": "Calendrier fictif du générateur",
        "operator_id": "Journal synthétique (opérateurs fictifs)", "measurement_method": "Protocole pédagogique fictif",
    }
    default_source = "Mesure synthétique générée (script reproductible)"
    for var in SCHEMA_VARIABLES:
        unit = var.get("unit") or "—"
        rule = "Obligatoire" if var["required"] else "Facultatif (vide = non applicable)"
        if var["key"] in bounds:
            rule += " ; " + bounds[var["key"]]
        dictionary.append([
            var["key"], var["label"], var["value_type"], unit, rule,
            var.get("minimum") if var.get("minimum") is not None else "",
            var.get("maximum") if var.get("maximum") is not None else "",
            sources.get(var["key"], default_source),
        ])
    style(dictionary, {"A": 26, "B": 42, "C": 14, "D": 10, "E": 52, "F": 12, "G": 12, "H": 44})

    # Feuille 4 : OBSERVATION_LOG
    log = wb.create_sheet("OBSERVATION_LOG")
    log.append(["observation_date", "day_after_sowing", "stage", "operator_id", "plot_count", "provenance"])
    for day in VISIT_DAYS:
        stage = "Récolte" if day == 110 else "Croissance"
        log.append([SOWING + timedelta(days=day), day, stage,
                    "OP-DEMO-01 à OP-DEMO-04 (fictifs)", 20,
                    "Journal synthétique généré ; aucune collecte terrain"])
    style(log, {"A": 18, "B": 18, "C": 16, "D": 34, "E": 13, "F": 52})
    for cell in log["A"][1:]:
        cell.number_format = "yyyy-mm-dd"

    # Feuille 5 : PROTOCOL_REFERENCE
    protocol = wb.create_sheet("PROTOCOL_REFERENCE")
    protocol.append(["Rubrique", "Description"])
    protocol_rows = [
        ("synthetic_notice", SYNTHETIC_NOTICE),
        ("protocol_code", PROTOCOL_DISPLAY_CODE),
        ("protocol_version", PROTOCOL_VERSION),
        ("design", PROTOCOL_JSON["design"]["type"] + " — 5 blocs × 4 traitements = 20 unités expérimentales"),
        ("randomization", PROTOCOL_JSON["design"]["randomization"]),
        ("T0", TREATMENTS["T0"]), ("T1", TREATMENTS["T1"]),
        ("T2", TREATMENTS["T2"]), ("T3", TREATMENTS["T3"]),
        ("measurement_methods", json.dumps(PROTOCOL_JSON["measurement_methods"], ensure_ascii=False)),
        ("planned_analyses", PROTOCOL_JSON["planned_analyses"]),
        ("experiment_code", EXPERIMENT_CODE),
        ("experiment_title", "Expérimentation comparative des stratégies de fertilisation du mil — campagne 2026"),
        ("status", "Démonstration technique synthétique — aucune validation scientifique réelle n'est revendiquée."),
    ]
    for item in protocol_rows:
        protocol.append(list(item))
    style(protocol, {"A": 26, "B": 120})

    wb.calculation.fullCalcOnLoad = True
    import io
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_dataset(*, generated_on: date | None = None) -> dict:
    """Retourne les octets xlsx/csv et la provenance (sans écrire de fichier)."""
    rows, units = make_rows()
    csv_bytes = build_csv_bytes(rows)
    xlsx_bytes = build_workbook_bytes(rows, units, generated_on=generated_on)
    provenance = {
        "project_code": PROJECT_CODE,
        "classification": "SYNTHETIC_DEMO_ONLY",
        "synthetic_notice": SYNTHETIC_NOTICE,
        "seed": SEED,
        "rows": len(rows),
        "plots": len(units),
        "blocks": len({u["block_id"] for u in units}),
        "treatments": sorted(TREATMENTS),
        "csv_sha256": sha256_bytes(csv_bytes),
        "xlsx_sha256": sha256_bytes(xlsx_bytes),
        "csv_bytes": len(csv_bytes),
        "xlsx_bytes": len(xlsx_bytes),
        "sheets": ["METADATA", "EXPERIMENTAL_DATA", "VARIABLE_DICTIONARY",
                   "OBSERVATION_LOG", "PROTOCOL_REFERENCE"],
        "data_sheet": "EXPERIMENTAL_DATA",
        "generated_on": (generated_on or datetime.now(timezone.utc).date()).isoformat(),
        "note": (
            "Le générateur n'encode aucune différence moyenne entre "
            "traitements. Les empreintes identifient les octets produits ; "
            "elles ne valident pas l'exactitude scientifique des mesures."
        ),
    }
    return {"rows": rows, "units": units, "csv_bytes": csv_bytes,
            "xlsx_bytes": xlsx_bytes, "provenance": provenance}


def main() -> None:  # pragma: no cover - CLI helper
    out = Path(__file__).resolve().parents[2] / "artifacts" / "millet-demo"
    out.mkdir(parents=True, exist_ok=True)
    result = generate_dataset()
    (out / "ISRA-DEMO-MIL-001_donnees.xlsx").write_bytes(result["xlsx_bytes"])
    (out / "ISRA-DEMO-MIL-001_donnees.csv").write_bytes(result["csv_bytes"])
    (out / "provenance.json").write_text(
        json.dumps(result["provenance"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["provenance"], ensure_ascii=False, indent=2))


if __name__ == "__main__":  # pragma: no cover
    main()
