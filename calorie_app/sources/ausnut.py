"""AUSNUT 2023, Australia (Food Standards Australia New Zealand), CC BY 4.0 (FSANZ website default licence).
Workbooks 'Food nutrient profiles' (energy in kJ), 'Food details' (food groups) and 'Food measures' (portions);
header in row 3 of each data sheet. Not the AFCD: its ShareAlike-style licence doesn't suit a paid app."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import openpyxl

from ._util import num

KJ_PER_KCAL = 4.184
COLUMNS = {"kj": "Energy with dietary fibre (kJ)", "protein": "Protein (g)", "fat": "Total fat (g)",
           "carbs": "Available carbohydrate, with sugar alcohols (g)", "sugar": "Total sugars (g)",
           "fiber": "Dietary fibre (g)", "sodium": "Sodium (Na) (mg)"}
MAX_PORTIONS = 8


def _sheet(path: Path):
    """(header, remaining rows) of the data sheet (the one that isn't 'Contents')."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = next(ws for ws in wb.worksheets if ws.title != "Contents")
    rows = ws.iter_rows(values_only=True)
    header = next(h for h in rows if h and h[0] == "Survey ID")
    return [str(h or "").strip() for h in header], rows


def _groups(path: Path) -> dict[str, str]:
    header, rows = _sheet(path)
    sub = [str(h or "").strip() for h in next(rows)]  # 2nd header row: 'Code', 'Food group name', ...
    key_i, grp_i = header.index("Public food key"), sub.index("Food group name")
    return {str(r[key_i]): str(r[grp_i]) for r in rows if r and r[key_i] and r[grp_i]}


def _portions(path: Path) -> dict[str, list[tuple[str, float]]]:
    header, rows = _sheet(path)
    key_i, qty_i, g_i = header.index("Public food key"), header.index("Quantity"), header.index("Gram amount")
    desc = [i for i, h in enumerate(header) if h.startswith("Descriptor")]
    out: dict[str, list[tuple[str, float]]] = {}
    for r in rows:
        grams = num(r[g_i]) if r else None
        if not r or not r[key_i] or not grams or str(r[desc[0]] or "").lower() == "density":
            continue
        label = " ".join(str(r[i]).strip() for i in desc if r[i])
        lst = out.setdefault(str(r[key_i]), [])
        if len(lst) < MAX_PORTIONS:
            lst.append((f"{num(r[qty_i]) or 1:g} {label}", grams))
    return out


def parse(paths: list[Path], progress) -> Iterator[dict]:
    def find(word: str) -> Path | None:
        return next((Path(p) for p in paths if word in Path(p).name.lower()), None)

    profiles, details, measures = find("nutrient profiles"), find("food details"), find("measures")
    if not profiles:
        raise ValueError("'AUSNUT 2023 - Food nutrient profiles.xlsx' not found.")
    groups = _groups(details) if details else {}
    portions = _portions(measures) if measures else {}
    header, rows = _sheet(profiles)
    col = {k: header.index(v) for k, v in COLUMNS.items()}
    key_i, name_i = header.index("Public food key"), header.index("Food name")
    for r in rows:
        if not r or not r[key_i] or not r[name_i]:
            continue
        key = str(r[key_i]).strip()
        kj = num(r[col["kj"]])
        yield {"code": key, "name": str(r[name_i]), "category": groups.get(key),
               "kcal": kj / KJ_PER_KCAL if kj is not None else None,
               **{k: num(r[i]) for k, i in col.items() if k != "kj"}, "portions": portions.get(key, [])}
