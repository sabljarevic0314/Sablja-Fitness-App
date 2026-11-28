"""Frida - the Danish Food Composition Database (DTU National Food Institute), version 5.5, CC BY 4.0.
Sheet 'Data_Table': rows 1-3 = parameter name DK / EN / unit, row 4 = parameter ids, then one row per food
(Danish name, English name, FoodID, values per 100 g). Food groups come from the 'Food' sheet."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import openpyxl

from ._util import num

PARAMS = {"kcal": "Energy (kcal)", "protein": "Protein", "carbs": "Available carbohydrates",
          "fiber": "Dietary fibre", "fat": "Fat", "sugar": "Sum sugars", "sodium": "Sodium"}


def parse(paths: list[Path], progress) -> Iterator[dict]:
    path = next((p for p in paths if p.suffix.lower() == ".xlsx"), None)
    if not path:
        raise ValueError("Choose the Frida dataset .xlsx file.")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if "Data_Table" not in wb.sheetnames:
        raise ValueError("Sheet 'Data_Table' not found - is this the Frida dataset?")
    groups: dict[str, str] = {}
    if "Food" in wb.sheetnames:
        frows = wb["Food"].iter_rows(values_only=True)
        fh = list(next(frows))
        id_i, grp_i = fh.index("FoodID"), fh.index("FoodGroup")
        groups = {str(r[id_i]): r[grp_i] for r in frows if r and r[id_i] is not None and r[grp_i]}
    rows = wb["Data_Table"].iter_rows(values_only=True)
    next(rows)                                  # Danish parameter names
    en = [str(c or "").strip() for c in next(rows)]
    next(rows), next(rows)                      # units, parameter ids
    col = {k: en.index(v) for k, v in PARAMS.items()}
    for r in rows:
        if not r or r[2] is None or not (r[1] or r[0]):
            continue
        code = str(r[2]).strip()
        yield {"code": code, "name": str(r[1] or r[0]), "category": groups.get(code),
               **{k: num(r[i]) for k, i in col.items()}}
