"""McCance & Widdowson's Composition of Foods Integrated Dataset (CoFID) 2021, UK."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import openpyxl

from ._util import num

# CoFID food group codes (first letter = main group) -> readable names
GROUPS = {
    "A": "Cereals and cereal products", "B": "Milk and milk products", "C": "Eggs",
    "D": "Vegetables", "F": "Fruit", "G": "Nuts and seeds", "H": "Herbs and spices",
    "J": "Fish and fish products", "M": "Meat and meat products", "O": "Fats and oils",
    "P": "Beverages", "Q": "Alcoholic beverages", "S": "Sugars, preserves and snacks",
    "W": "Soups, sauces and miscellaneous foods",
}


def _sheet_rows(wb, prefix: str):
    name = next((n for n in wb.sheetnames if n.startswith(prefix)), None)
    if name is None:
        raise ValueError(f"CoFID sheet '{prefix}' not found - is this the CoFID 2021 xlsx?")
    rows = wb[name].iter_rows(values_only=True)
    header = [str(h or "").strip() for h in next(rows)]
    for _ in range(2):  # two rows of tag names / descriptions
        next(rows)
    return header, rows


def parse(paths: list[Path], progress) -> Iterator[dict]:
    path = next((p for p in paths if p.suffix.lower() == ".xlsx"), None)
    if not path:
        raise ValueError("Choose the CoFID .xlsx file.")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)

    header, rows = _sheet_rows(wb, "1.4 Inorganics")
    na_col = header.index("Sodium (mg)")
    sodium = {str(r[0]).strip(): num(r[na_col]) for r in rows if r and r[0]}

    header, rows = _sheet_rows(wb, "1.3 Proximates")
    col = {h: i for i, h in enumerate(header)}
    fibre_col = col.get("AOAC fibre (g)")
    nsp_col = col.get("NSP (g)")
    for r in rows:
        if not r or not r[0] or not r[col["Food Name"]]:
            continue
        code = str(r[0]).strip()
        fiber = num(r[fibre_col]) if fibre_col is not None else None
        if fiber is None and nsp_col is not None:
            fiber = num(r[nsp_col])
        group = str(r[col["Group"]] or "")
        yield {
            "code": code, "name": str(r[col["Food Name"]]),
            "category": GROUPS.get(group[:1], group or None),
            "kcal": num(r[col["Energy (kcal) (kcal)"]]), "protein": num(r[col["Protein (g)"]]),
            "carbs": num(r[col["Carbohydrate (g)"]]), "fat": num(r[col["Fat (g)"]]),
            "sugar": num(r[col["Total sugars (g)"]]), "fiber": fiber, "sodium": sodium.get(code),
        }
