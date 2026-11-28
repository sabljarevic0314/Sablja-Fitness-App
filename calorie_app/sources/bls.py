"""Bundeslebensmittelschlüssel (BLS) 4.0, Germany - Max Rubner-Institut, CC BY 4.0. One xlsx (in a zip) with
German + English names; every nutrient has value / origin / reference columns named 'CODE Name [unit/100g]'."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Iterator

import openpyxl

from ._util import ArchiveFiles, num

# leading letter of the BLS code = main food group (named after the foods in each group)
GROUPS = {
    "B": "Bread and rolls", "C": "Cereals and grains", "D": "Cakes, pastries and biscuits",
    "E": "Eggs, pasta and dumplings", "F": "Fruit", "G": "Vegetables", "H": "Legumes, nuts and seeds",
    "K": "Potatoes and mushrooms", "M": "Milk and dairy products", "N": "Non-alcoholic beverages",
    "P": "Alcoholic beverages", "Q": "Fats and oils", "R": "Spices, sauces and fillings",
    "S": "Sugar, sweets and ice cream", "T": "Fish and seafood", "U": "Meat", "V": "Poultry, game and offal",
    "W": "Sausages and cured meat", "X": "Dishes, soups and salads", "Y": "Prepared dishes",
}
CODES = {"kcal": "ENERCC", "protein": "PROT625", "fat": "FAT", "carbs": "CHO", "fiber": "FIBT",
         "sugar": "SUGAR", "sodium": "NA"}


def parse(paths: list[Path], progress) -> Iterator[dict]:
    files = ArchiveFiles(paths)
    name = next((n for n in files.names() if n.startswith("bls_") and "daten" in n and n.endswith(".xlsx")), None)
    if name is None:
        raise ValueError("BLS_4_0_Daten_*.xlsx not found - choose the BLS 4.0 zip from blsdb.de.")
    wb = openpyxl.load_workbook(io.BytesIO(files.read_bytes(name)), read_only=True, data_only=True)
    rows = wb.worksheets[0].iter_rows(values_only=True)
    header = [str(h or "") for h in next(rows)]
    # value column = 'CODE Name [unit/100g]' (not 'CODE Datenherkunft' / 'CODE Referenz')
    col = {key: next(i for i, h in enumerate(header) if h.split(" ")[0] == code and "[" in h)
           for key, code in CODES.items()}
    for r in rows:
        code = str(r[0] or "").strip()
        if not code:
            continue
        yield {"code": code, "name": str(r[2] or r[1]), "category": GROUPS.get(code[:1]),
               **{k: num(r[i]) for k, i in col.items()}}
