"""MEXT Standard Tables of Food Composition in Japan.

Values: 8th revised edition 2023 (Japanese xlsx, sheet 表全体 = whole table).
English names: 2015 7th edition English xlsx, matched by food number (食品番号, e.g. '01001').
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator

import openpyxl

from ._util import num

GROUPS_EN = {
    "01": "Cereals", "02": "Potatoes and starches", "03": "Sugars and sweeteners", "04": "Pulses",
    "05": "Nuts and seeds", "06": "Vegetables", "07": "Fruits", "08": "Mushrooms", "09": "Algae",
    "10": "Fish and shellfish", "11": "Meat", "12": "Eggs", "13": "Milk and milk products",
    "14": "Fats and oils", "15": "Confectionery", "16": "Beverages", "17": "Seasonings and spices",
    "18": "Prepared foods",
}
# component identifier (INFOODS tag in the tag row) -> our column, in order of preference
TAGS = {
    "kcal": ["ENERC_KCAL"],
    "protein": ["PROT-", "PROTCAA"],
    "fat": ["FAT-", "FATNLEA"],
    "carbs": ["CHOCDF-", "CHOAVLDF-"],  # total carbohydrate by difference (same basis as USDA)
    "fiber": ["FIB-"],
    "sodium": ["NA"],
}


def _english_names(path: Path) -> dict[str, str]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    names = {}
    for row in wb[wb.sheetnames[0]].iter_rows(values_only=True):
        code, name = (row[1], row[3]) if len(row) > 3 else (None, None)
        if isinstance(code, str) and re.fullmatch(r"\d{5}", code.strip()) and name:
            clean = re.sub(r"\s*［.*?］", "", str(name)).replace("*", "")
            names[code.strip()] = " ".join(clean.split())
    return names


def parse(paths: list[Path], progress) -> Iterator[dict]:
    values_file = english_file = None
    for p in paths:
        wb = openpyxl.load_workbook(p, read_only=True)
        if "表全体" in wb.sheetnames:
            values_file = p
        elif "Table" in wb.sheetnames:
            english_file = p
        wb.close()
    if values_file is None:
        raise ValueError("MEXT 2023 data file (sheet 表全体) not found.")
    english = _english_names(english_file) if english_file else {}
    progress(f"English names available for {len(english):,} foods")

    wb = openpyxl.load_workbook(values_file, read_only=True, data_only=True)
    rows = wb["表全体"].iter_rows(values_only=True)
    cols: dict[str, int] = {}
    for row in rows:  # header block: find the row of INFOODS tags
        tags = [str(c).strip() if c is not None else "" for c in row]
        if "ENERC_KCAL" in tags:
            for key, options in TAGS.items():
                for tag in options:
                    if tag in tags:
                        cols[key] = tags.index(tag)
                        break
            break
    if "kcal" not in cols:
        raise ValueError("Couldn't find the component identifier row in the MEXT table.")

    for row in rows:
        code = str(row[1]).strip() if row[1] is not None else ""
        if not re.fullmatch(r"\d{5}", code):
            continue
        jp_name = " ".join(str(row[3] or "").replace("　", " ").split())
        yield {
            "code": code,
            "name": english.get(code) or jp_name,
            "category": GROUPS_EN.get(code[:2]),
            **{k: num(row[i]) for k, i in cols.items()},
        }
