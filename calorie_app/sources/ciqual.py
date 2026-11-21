"""Anses Ciqual French food composition table (English xlsx)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator

import openpyxl

from ._util import num

# normalised header -> our column (first match wins)
COLUMNS = [
    ("kcal", r"^Energy, Regulation EU No 1169 2011 \(kcal"),
    ("kcal_jones", r"^Energy, N x Jones' factor, with fibres \(kcal"),
    ("protein", r"^Protein \(g"),
    ("carbs", r"^Carbohydrate \(g"),
    ("fat", r"^Fat \(g"),
    ("sugar", r"^Sugars \(g"),
    ("fiber", r"^Fibres \(g"),
    ("sodium", r"^Sodium \(mg"),
    ("salt", r"^Salt \(g"),
]


def parse(paths: list[Path], progress) -> Iterator[dict]:
    path = next((p for p in paths if p.suffix.lower() == ".xlsx"), None)
    if not path:
        raise ValueError("Choose the Ciqual .xlsx file (English version).")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb["food composition"] if "food composition" in wb.sheetnames else wb[wb.sheetnames[0]]
    rows = ws.iter_rows(values_only=True)
    header = [re.sub(r"\s+", " ", str(h or "")).strip() for h in next(rows)]
    if "alim_nom_eng" not in header:
        raise ValueError("This Ciqual file has no English names (alim_nom_eng). Use the _ENG_ xlsx.")
    idx = {name: header.index(name) for name in ("alim_code", "alim_nom_eng", "alim_ssgrp_nom_eng", "alim_grp_nom_eng")}
    cols: dict[str, int] = {}
    for key, pattern in COLUMNS:
        for i, h in enumerate(header):
            if re.match(pattern, h):
                cols.setdefault(key, i)
                break

    for row in rows:
        code, name = row[idx["alim_code"]], row[idx["alim_nom_eng"]]
        if not code or not name:
            continue
        v = {k: num(row[i]) for k, i in cols.items()}
        sub, grp = row[idx["alim_ssgrp_nom_eng"]], row[idx["alim_grp_nom_eng"]]
        sodium = v.get("sodium")
        if sodium is None and v.get("salt") is not None:
            sodium = v["salt"] * 400  # salt (g) -> sodium (mg)
        yield {
            "code": str(code), "name": str(name),
            "category": str(sub if sub and sub != "-" else grp or "") or None,
            "kcal": v.get("kcal") if v.get("kcal") is not None else v.get("kcal_jones"),
            "protein": v.get("protein"), "carbs": v.get("carbs"), "fat": v.get("fat"),
            "sugar": v.get("sugar"), "fiber": v.get("fiber"), "sodium": sodium,
        }
