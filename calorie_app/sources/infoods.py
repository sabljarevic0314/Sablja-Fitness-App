"""FAO/INFOODS-style Excel tables: West Africa 2019, Bangladesh 2013, SMILING (Cambodia, Indonesia,
Laos, Thailand, Vietnam). Every table has its own sheet/columns, so each gets an explicit mapping -
some sheets also contain broken 'original' columns that a heuristic would pick up by mistake."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

import openpyxl

from ._util import num


@dataclass
class Table:
    name: str                      # used in codes/categories, e.g. 'Laos'
    file_match: str                # substring of the file name
    sheet: str
    header_row: int                # 0-based row holding the column names
    code: list[str]
    food_name: list[str]
    cols: dict[str, list[str]]     # our column -> accepted header names (normalised, first found wins)
    category: list[str] = field(default_factory=list)  # header of a category column, if any
    group_rows: bool = False       # category given by rows that only have text in column A
    code_re: str = r".+"


def _norm(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


TABLES = [
    Table("West Africa", "WAFCT", "03 NV_sum_39 (per 100g EP)", 0, ["code"], ["food name in english"],
          {"kcal": ["energy (kcal)"], "protein": ["protein, total (g)"],
           "fat": ["fat, total or [fat, derived by analysis using other/unknown method] (g)", "fat, total"],
           "carbs": ["carbohydrate, available; calculated by difference (g)"],
           "fiber": ["fibre, total dietary or [fibre, crude] (g)"], "sodium": ["sodium (mg)"]},
          group_rows=True, code_re=r"^\d{2}_\d+$"),
    Table("Bangladesh", "FCDB_7_4_14", "UserDB_Main_table", 0, ["code"], ["foodname in english"],
          {"kcal_bd": ["enerc (kcal) kj"], "protein": ["prot (g)"], "fat": ["fatce (g)"],
           "carbs": ["choavldf (g)"], "fiber": ["fibtg or [fibc] (g)"], "sodium": ["na (mg)"]},
          group_rows=True, code_re=r"^\d{2}_\d+$"),
    Table("Cambodia", "Cambodia", "User FCT", 1, ["id code"], ["food name in english"],
          {"kcal": ["enerc (kcal)"], "protein": ["protcnt (g)"], "fat": ["fat (g)"], "carbs": ["choavldf (g)"],
           "fiber": ["fibtg (g)", "fibtg(g)", "fibc(g)"], "sugar": ["sugar(g)"], "sodium": ["na (mg)", "na(mg)"]},
          code_re=r"^[A-Z]\d{4}$"),
    Table("Thailand", "Thailand", "user FCT", 1, ["code"], ["corrected food name"],
          {"kcal": ["enerc"], "protein": ["prot"], "fat": ["fat"], "carbs": ["choavldf"], "fiber": ["fibtg"]},
          category=["group"], code_re=r"^\d{4,6}$"),
    Table("Indonesia", "Indonesia", "FCT_INA_05082013_FINAL", 0, ["food code"], ["food_name_english"],
          {"kcal": ["enerc"], "protein": ["protcnt"], "fat": ["fat"], "carbs": ["choavldf"], "fiber": ["fibtg"]},
          category=["food_grp_optifood"]),
    Table("Laos", "Laos", "FCTB", 0, ["lao_food_code"], ["food_name_english"],
          {"kcal": ["energy (kcal)"], "protein": ["protein (g)"], "fat": ["fat (g)"], "carbs": ["chocdf (g)"],
           "fiber": ["fibtg (g)"]},
          category=["food_group"]),
    Table("Vietnam", "Vietnam", "WP3 FCT", 1, ["code"], ["food_name_english"],
          {"kcal": ["energy"], "protein": ["protcnt(g)"], "fat": ["fat(g)"], "carbs": ["chocdf(g)"], "fiber": ["fibc(g)"]},
          category=["food_group"]),
]


STAT_ROW = re.compile(r"^(n|sd|min|max)(\W.*)?$", re.I)  # statistics rows under a food


def _energy_bd(value) -> float | None:
    """Bangladesh stores energy as '(324)1360' = (kcal) kJ."""
    if value is None:
        return None
    m = re.match(r"^\s*\(?\s*([\d.]+)\s*\)", str(value))
    if m:
        return float(m.group(1))
    v = num(value)
    return v / 4.184 if v and v > 950 else v  # kJ only


def parse_table(path: Path, t: Table, prefix: bool) -> Iterator[dict]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if t.sheet not in wb.sheetnames:
        raise ValueError(f"{path.name}: sheet '{t.sheet}' not found")
    rows = wb[t.sheet].iter_rows(values_only=True)
    for _ in range(t.header_row):
        next(rows)
    header = [_norm(h) for h in next(rows)]

    def find(names: list[str]) -> int | None:
        for n in names:
            if n in header:
                return header.index(n)
        for n in names:  # allow prefix match for long descriptive headers
            for i, h in enumerate(header):
                if h.startswith(n):
                    return i
        return None

    code_i, name_i = find(t.code), find(t.food_name)
    if code_i is None or name_i is None:
        raise ValueError(f"{path.name}: code/name columns not found")
    cat_i = find(t.category) if t.category else None
    cols = {k: i for k, names in t.cols.items() if (i := find(names)) is not None}
    group = None
    for row in rows:
        if not row or len(row) <= max(code_i, name_i):
            continue
        code, name = row[code_i], row[name_i]
        is_heading = t.group_rows and row[0] and all(c in (None, "") for c in row[1:])
        if is_heading and not STAT_ROW.match(str(row[0]).strip()):  # e.g. '01 Cereals and their products'
            group = str(row[0]).split("/")[0].strip()
            group = re.sub(r"^\d+\s+", "", group)
            continue
        if code is None or not name or not re.match(t.code_re, str(code).strip()):
            continue
        rec = {k: (_energy_bd(row[i]) if k == "kcal_bd" else num(row[i])) for k, i in cols.items()}
        if "kcal_bd" in rec:
            rec["kcal"] = rec.pop("kcal_bd")
        category = (str(row[cat_i]).strip() if cat_i is not None and row[cat_i] else group)
        yield {
            "code": f"{t.name}:{str(code).strip()}" if prefix else str(code).strip(),
            "name": " ".join(str(name).split()),
            "category": f"{t.name} · {category}" if prefix and category else (category or None),
            **rec,
        }


def parse(paths: list[Path], progress) -> Iterator[dict]:
    """Parse every recognised table among `paths` (one source may bundle several tables)."""
    found = 0
    tables_in_paths = [(p, t) for p in paths for t in TABLES if t.file_match.lower() in p.name.lower()]
    prefix = len(tables_in_paths) > 1 or any(t.name not in ("West Africa", "Bangladesh") for _, t in tables_in_paths)
    for p, t in tables_in_paths:
        progress(f"Reading {t.name} ...")
        for rec in parse_table(p, t, prefix):
            found += 1
            yield rec
    if not tables_in_paths:
        raise ValueError("No recognised FAO/INFOODS table among the chosen files.")
