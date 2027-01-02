"""Rapport PDF du démonstrateur mil, généré depuis les données stockées.

Structure en 9 parties (spec §13). Le PDF ne contient que des valeurs
calculées depuis l'import, le contrôle qualité et l'analyse fournis par
l'appelant (backend). L'empreinte SHA-256 du PDF lui-même ne peut pas être
incluse dans le document : elle est calculée par le backend après
génération et retournée dans l'en-tête de réponse.
"""
from __future__ import annotations

import hashlib
import io
from datetime import datetime, timezone
from typing import Any

from .definitions import SYNTHETIC_NOTICE

_GREEN = "#174D3B"


def _fmt(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.3f}".rstrip("0").rstrip(".")
    return str(value)


def build_report_pdf(*, project: dict[str, Any], protocol: dict[str, Any] | None,
                     experiment: dict[str, Any] | None, schema: dict[str, Any] | None,
                     import_row: dict[str, Any], quality: dict[str, Any],
                     analysis: dict[str, Any], indicators: dict[str, Any] | None = None) -> tuple[bytes, dict[str, Any]]:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer,
                                    Table, TableStyle)
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.shapes import Drawing
    from reportlab.graphics.charts.textlabels import Label

    buf = io.BytesIO()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("DemoTitle", parent=styles["Title"], fontSize=19, leading=24, textColor=colors.HexColor(_GREEN))
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=14, leading=17, textColor=colors.HexColor(_GREEN), spaceBefore=14)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11.5, leading=14)
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=9.5, leading=13.5)
    small = ParagraphStyle("Small", parent=body, fontSize=8, leading=10.5)
    center = ParagraphStyle("Center", parent=body, alignment=TA_CENTER)

    def table(data: list[list[Any]], widths: list[float] | None = None) -> Table:
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(_GREEN)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B9C4BE")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EDF2EF")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        return t

    story: list[Any] = []
    # 1. Couverture
    story.append(Spacer(1, 2.2 * cm))
    story.append(Paragraph("Démonstrateur scientifique IMT — Mil au Sénégal", title_style))
    story.append(Spacer(1, 0.5 * cm))
    story.append(Paragraph(f"<b>{SYNTHETIC_NOTICE}</b>", center))
    story.append(Spacer(1, 0.5 * cm))
    story.append(Paragraph("Rapport généré automatiquement depuis les données enregistrées dans IMT. "
                           "Les empreintes SHA-256 prouvent l'intégrité du contenu stocké ; elles ne valent "
                           "ni signature ni validation scientifique.", center))
    story.append(Spacer(1, 0.8 * cm))
    story.append(table([
        ["Champ", "Valeur"],
        ["Projet", f"{project.get('code') or ''} — {project.get('name') or project.get('title') or ''}"],
        ["Généré le (UTC)", datetime.now(timezone.utc).isoformat()],
        ["Import", str(import_row.get("id"))],
        ["Empreinte source (fichier importé)", str(import_row.get("source_sha256_initial") or "—")],
        ["Classification", "SYNTHETIC_DEMO_ONLY"],
    ], [5 * cm, 11 * cm]))
    story.append(Spacer(1, 0.6 * cm))

    # 2. Présentation
    story.append(Paragraph("2. Présentation du projet", h1))
    story.append(Paragraph(str(project.get("description") or "Projet pédagogique fictif de démonstration technique."), body))
    if indicators:
        story.append(Paragraph("<b>Objectif général :</b> " + str(indicators.get("objectives", {}).get("general", "—")), body))

    # 3. Protocole
    story.append(Paragraph("3. Protocole", h1))
    if protocol:
        pdata = protocol.get("protocol") or protocol.get("protocol_json") or {}
        story.append(table([
            ["Élément", "Valeur"],
            ["Code", str(protocol.get("code") or "prot-mil-fert-001 (affiché PROT-MIL-FERT-001)")],
            ["Version", str(protocol.get("version") or "1.0.0")],
            ["SHA-256 du protocole", str(protocol.get("protocol_sha256") or "—")],
            ["Objectif", str(pdata.get("objective", "—"))],
            ["Hypothèse", str(pdata.get("hypothesis", "—"))],
            ["Dispositif", str(pdata.get("design", "—"))],
            ["Analyses prévues", str(pdata.get("planned_analyses", "—"))],
        ], [4.5 * cm, 11.5 * cm]))
    else:
        story.append(Paragraph("Aucun protocole lié à cet import.", body))

    # 4. Expérimentation
    story.append(Paragraph("4. Expérimentation", h1))
    if experiment:
        story.append(table([
            ["Élément", "Valeur"],
            ["Code", str(experiment.get("code") or "EXP-MIL-001")],
            ["Titre", str(experiment.get("title") or "—")],
            ["Protocole lié", str(experiment.get("protocol_id") or "—")],
            ["Version du protocole", str(experiment.get("protocol_version") or "—")],
            ["Statut", str(experiment.get("status") or "—")],
        ], [4.5 * cm, 11.5 * cm]))
    else:
        story.append(Paragraph("Aucune expérimentation liée à cet import (import historique ou non lié).", body))

    # 5. Provenance
    story.append(Paragraph("5. Provenance et traçabilité de l'import", h1))
    meta = import_row.get("metadata") or {}
    story.append(table([
        ["Élément", "Valeur"],
        ["Import (id)", str(import_row.get("id"))],
        ["Fichier source", str(import_row.get("source_filename") or "—")],
        ["Format source", str(meta.get("source_format") or "csv")],
        ["Feuille Excel importée", str(meta.get("excel_sheet") or "—")],
        ["SHA-256 source xlsx (si Excel)", str(meta.get("source_file_sha256") or "—")],
        ["SHA-256 pipeline (CSV converti ou source)", str(import_row.get("source_sha256_initial") or "—")],
        ["SHA-256 du rapport d'ingestion", str(import_row.get("report_sha256") or "—")],
        ["Schéma scientifique", str(import_row.get("scientific_schema_id") or "—")],
        ["Version du schéma", str(import_row.get("scientific_schema_version") or "—")],
        ["SHA-256 du schéma", str(import_row.get("scientific_schema_sha256") or "—")],
        ["Lignes / acceptées / rejetées", f"{import_row.get('row_count')} / {import_row.get('accepted_count')} / {import_row.get('rejected_count')}"],
        ["Créé le (UTC)", str(import_row.get("created_at") or "—")],
    ], [5.5 * cm, 10.5 * cm]))

    # 6. Qualité
    story.append(Paragraph("6. Contrôle qualité", h1))
    qc_counts = quality.get("counts", {})
    story.append(Paragraph(f"Statut global du contrôle : <b>{quality.get('status')}</b>. "
                           f"Lignes : {qc_counts.get('rows')} ; manquantes requises : {qc_counts.get('missing_required_values')} ; "
                           f"doublons parcelle×date : {qc_counts.get('duplicates')} ; hors bornes documentées : {qc_counts.get('out_of_documented_bounds')} ; "
                           f"atypiques IQR signalées (conservées) : {qc_counts.get('iqr_outliers')} ; "
                           f"contrôles réussis : {qc_counts.get('checks_passed')}/{qc_counts.get('checks_total')}.", body))
    qc_rows = [["Catégorie", "Code", "Statut", "Détail"]]
    for c in (quality.get("checks") or [])[:40]:
        qc_rows.append([str(c.get("category")), str(c.get("code")), str(c.get("status")), str(c.get("detail"))])
    story.append(table(qc_rows, [2.6 * cm, 3.8 * cm, 2.2 * cm, 7.4 * cm]))
    story.append(Paragraph("Aucune correction automatique n'a été appliquée et aucun enregistrement n'a été supprimé par le contrôle qualité.", small))

    # 7. Statistiques
    story.append(Paragraph("7. Analyse statistique", h1))
    ybt = analysis.get("yield_final", {}).get("by_treatment", {}) or {}
    if ybt:
        rows = [["Traitement", "n", "Moyenne (kg/ha)", "Écart-type", "Médiane", "IC95 moyenne"]]
        for t in sorted(ybt):
            d = ybt[t] or {}
            ci = d.get("mean_ci95") or [None, None]
            rows.append([t, _fmt(d.get("n")), _fmt(d.get("mean")), _fmt(d.get("sd")), _fmt(d.get("median")),
                         f"[{_fmt(ci[0])}, {_fmt(ci[1])}]"])
        story.append(table(rows, [2.6 * cm, 1.4 * cm, 3.4 * cm, 2.8 * cm, 2.6 * cm, 3.2 * cm]))
        # Graphique à barres construit depuis les moyennes calculées.
        try:
            drawing = Drawing(430, 210)
            chart = VerticalBarChart()
            chart.x = 45
            chart.y = 35
            chart.height = 130
            chart.width = 350
            labels = sorted(ybt)
            chart.data = [[(ybt[t] or {}).get("mean") or 0 for t in labels]]
            chart.categoryAxis.categoryNames = labels
            chart.categoryAxis.labels.fontSize = 9
            chart.bars[0].fillColor = colors.HexColor(_GREEN)
            chart.valueAxis.valueMin = 0
            chart.valueAxis.valueMax = max((ybt[t] or {}).get("mean") or 0 for t in labels) * 1.15
            chart.valueAxis.labels.fontSize = 8
            drawing.add(chart)
            drawing.add(Label(215, 195, "Rendement final moyen par traitement (kg/ha) — données synthétiques", fontSize=9, textAnchor="middle"))
            story.append(Spacer(1, 0.3 * cm))
            story.append(drawing)
        except Exception:
            story.append(Paragraph("Graphique non généré (données insuffisantes).", small))
    anova = analysis.get("anova") or {}
    story.append(Paragraph("<b>ANOVA bloc + traitement :</b>", h2))
    if anova.get("status") == "OK" or "F_treatment" in anova:
        story.append(Paragraph(
            f"Statut : {anova.get('status')} ; F({anova.get('df_treatment')}, {anova.get('df_residual')}) = {_fmt(anova.get('F_treatment'))} ; "
            f"p = {_fmt(anova.get('p_treatment'))} ; eta² partiel traitement = {_fmt(anova.get('eta2_partial_treatment'))}. "
            f"Hypothèses : Shapiro résidus p = {_fmt((anova.get('assumptions') or {}).get('shapiro_residuals', {}).get('p_value'))} ; "
            f"Levene p = {_fmt((anova.get('assumptions') or {}).get('levene_residuals_by_treatment', {}).get('p_value'))}.", body))
    else:
        story.append(Paragraph(f"Statut : {anova.get('status', 'INCONCLUSIVE')} — {anova.get('reason', 'Analyse non concluante avec les données disponibles.')}", body))
    pairwise = analysis.get("pairwise") or {}
    if pairwise.get("pairs"):
        rows = [["Comparaison", "Différence", "IC95 Tukey", "p ajustée"]]
        for pr in pairwise["pairs"]:
            ci = pr.get("tukey_ci95") or [None, None]
            rows.append([f"{pr.get('b')} − {pr.get('a')}", _fmt(pr.get("difference_b_minus_a")),
                         f"[{_fmt(ci[0])}, {_fmt(ci[1])}]", _fmt(pr.get("p_adj_tukey"))])
        story.append(table(rows, [4 * cm, 3.4 * cm, 4.4 * cm, 3 * cm]))
    for limit in analysis.get("limits", []):
        story.append(Paragraph(f"Limite : {limit}", small))
    prov = analysis.get("provenance", {})
    story.append(Paragraph(f"Provenance de l'analyse : méthode « {prov.get('method')} », exécutée le {prov.get('executed_at')}, "
                           f"versions : {prov.get('library_versions')}.", small))

    # 8. Suivi-évaluation
    story.append(Paragraph("8. Suivi-évaluation", h1))
    if indicators:
        rows = [["Code", "Indicateur", "Cible", "Réalisation", "Origine"]]
        for ind in indicators.get("indicators", []):
            rows.append([str(ind.get("code")), str(ind.get("name")), _fmt(ind.get("target")), _fmt(ind.get("actual")), str(ind.get("value_origin"))])
        story.append(table(rows, [3 * cm, 6 * cm, 2.2 * cm, 2.6 * cm, 2.2 * cm]))
    else:
        story.append(Paragraph("Indicateurs non demandés pour ce rapport.", body))

    # 9. Conclusion + traçabilité complète
    story.append(Paragraph("9. Conclusion et traçabilité complète", h1))
    story.append(Paragraph(
        "Conclusion strictement limitée aux données importées et aux contrôles ci-dessus. "
        + SYNTHETIC_NOTICE + " "
        "Aucun résultat présenté ici ne constitue un résultat expérimental réel de l'ISRA, et aucun statut "
        "informatique (par exemple VERIFIED pour l'intégrité des empreintes) ne vaut validation scientifique.", body))
    story.append(table([
        ["Référence", "Valeur"],
        ["Projet (id)", str(project.get("id") or "—")],
        ["Protocole (id)", str((protocol or {}).get("id") or import_row.get("protocol_id") or "—")],
        ["Expérimentation (id)", str((experiment or {}).get("id") or import_row.get("experiment_id") or "—")],
        ["Schéma (id / version)", f"{import_row.get('scientific_schema_id') or '—'} / {import_row.get('scientific_schema_version') or '—'}"],
        ["Import (id)", str(import_row.get("id"))],
        ["Trace (id)", str(import_row.get("trace_id") or "—")],
    ], [5 * cm, 11 * cm]))

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.7 * cm, rightMargin=1.7 * cm,
                            topMargin=1.6 * cm, bottomMargin=1.6 * cm,
                            title="IMT — Démonstrateur mil (données synthétiques fictives)",
                            author="IMT démo technique")
    doc.build(story)
    pdf_bytes = buf.getvalue()
    metadata = {
        "report_sha256": hashlib.sha256(pdf_bytes).hexdigest(),
        "report_bytes": len(pdf_bytes),
        "synthetic_notice": SYNTHETIC_NOTICE,
        "note": "Empreinte du PDF calculée après génération (en-tête X-Report-SHA256) ; elle ne peut pas figurer dans le document lui-même.",
    }
    return pdf_bytes, metadata
