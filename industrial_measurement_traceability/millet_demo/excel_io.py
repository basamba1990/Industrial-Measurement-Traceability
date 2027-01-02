"""Lecture Excel réelle (.xlsx) pour l'import IMT.

Stratégie : la feuille choisie est convertie en CSV texte (dates ISO,
nombres en représentation décimale avec point, cellules vides = champ vide)
puis soumise au pipeline d'ingestion existant inchangé. Le fichier source
original n'est jamais modifié ; son empreinte SHA-256 reste celle du .xlsx
fourni par l'utilisateur. La feuille importée est tracée dans les métadonnées.
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime
from typing import Any


class ExcelImportError(ValueError):
    """Fichier Excel illisible, feuille absente ou structure inexploitable."""


def _open_workbook(content: bytes):
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover
        raise ExcelImportError("openpyxl is not installed on the server") from exc
    try:
        # data_only=True : lit les valeurs calculées stockées pour les
        # formules (None si le fichier n'a jamais été calculé par Excel).
        return load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except Exception as exc:
        raise ExcelImportError(f"invalid Excel workbook: {exc}") from exc


def inspect_workbook(content: bytes, *, preview_rows: int = 5) -> dict[str, Any]:
    """Liste les feuilles et un aperçu borné de la première feuille de données."""
    wb = _open_workbook(content)
    sheets = []
    for name in wb.sheetnames:
        ws = wb[name]
        headers: list[str] = []
        preview: list[list[Any]] = []
        for index, row in enumerate(ws.iter_rows(values_only=True)):
            if index == 0:
                headers = ["" if c is None else str(c) for c in row]
                continue
            if len(preview) >= preview_rows:
                break
            preview.append([_jsonable(c) for c in row])
        sheets.append({
            "name": name,
            "headers": headers,
            "preview": preview,
            "max_row": ws.max_row,
            "max_column": ws.max_column,
        })
    return {"sheets": sheets}


def _jsonable(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        # Dates Excel -> ISO avec heure ; minuit -> T00:00:00 (pas de Z :
        # le pipeline CSV attend un horodatage explicite côté mapping,
        # converti par l'appelant selon le type de colonne).
        return value.strftime("%Y-%m-%dT%H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if value == int(value) and abs(value) < 1e15:
            return str(int(value))
        return repr(value)
    return str(value)


def sheet_to_csv_bytes(content: bytes, sheet_name: str, *, max_rows: int = 100000) -> bytes:
    """Convertit une feuille en CSV UTF-8 (en-têtes + lignes, vides conservés)."""
    wb = _open_workbook(content)
    if sheet_name not in wb.sheetnames:
        raise ExcelImportError(
            f"sheet {sheet_name!r} not found; available: {', '.join(wb.sheetnames)}"
        )
    ws = wb[sheet_name]
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    count = 0
    for row in ws.iter_rows(values_only=True):
        writer.writerow([_cell_text(c) for c in row])
        count += 1
        if count > max_rows + 1:
            raise ExcelImportError("worksheet exceeds the maximum importable rows")
    return buf.getvalue().encode("utf-8")
