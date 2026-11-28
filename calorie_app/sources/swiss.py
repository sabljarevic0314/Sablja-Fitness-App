"""Swiss Food Composition Database (FSVO / BLV, naehrwertdaten.ch). Free; commercial use (incl. nutrition diary
apps) explicitly allowed with source acknowledgement. Sheet 'Generic Foods' only (branded products skipped),
header in row 3; each nutrient column is followed by 'Derivation of value' + 'Source'; 'n.d.' = not determined."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import openpyxl

from ._util import num

COLUMNS = {"kcal": "Energy, kilocalories (kcal)", "fat": "Fat, total (g)", "carbs": "Carbohydrates, available (g)",
           "sugar": "Sugars (g)", "fiber": "Dietary fibres (g)", "protein": "Protein (g)", "sodium": "Sodium (Na) (mg)"}


def parse(paths: list[Path], progress) -> Iterator[dict]:
    path = next((p for p in paths if p.suffix.lower() == ".xlsx"), None)
    if not path:
        raise ValueError("Choose the Swiss food composition database .xlsx file.")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if "Generic Foods" not in wb.sheetnames:
        raise ValueError("Sheet 'Generic Foods' not found - is this the Swiss food composition database?")
    rows = wb["Generic Foods"].iter_rows(values_only=True)
    header = list(next(h for h in rows if h and h[0] == "ID"))
    col = {k: header.index(v) for k, v in COLUMNS.items()}
    name_i, cat_i = header.index("Name"), header.index("Category")
    for r in rows:
        if not r or r[0] is None or not r[name_i]:
            continue
        cat = str(r[cat_i] or "").split("/")[0].strip().replace("alternaives", "alternatives")
        yield {"code": str(r[0]).strip(), "name": str(r[name_i]), "category": cat or None,
               **{k: num(r[i]) for k, i in col.items()}}
