"""Import any food table (CSV / Excel / JSON) through a column mapping.

The user's own data is stored under its own source label ("My import: <name>"), always shown as such and
switchable like any other database (ground rule: official values stay distinguishable from user data).
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from . import sources
from .db import Database

IMPORT_PREFIX = "My import: "


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    required: bool
    guesses: tuple[str, ...]


FIELDS = [
    Field("name", "Food name", True, ("name", "food", "description", "product", "item")),
    Field("brand", "Brand", False, ("brand", "manufacturer", "producer")),
    Field("category", "Category / group", False, ("category", "group", "type")),
    Field("kcal", "Energy (kcal)", False, ("kcal", "calorie", "energy")),
    Field("kj", "Energy (kJ)", False, ("kj", "kilojoule")),
    Field("protein", "Protein (g)", True, ("protein",)),
    Field("carbs", "Carbohydrates (g)", True, ("carbohydrate", "carbs", "carb", "cho")),
    Field("fat", "Fat (g)", True, ("fat", "lipid")),
    Field("fiber", "Fibre (g)", False, ("fiber", "fibre")),
    Field("sugar", "Sugars (g)", False, ("sugar",)),
    Field("sodium", "Sodium", False, ("sodium",)),
    Field("salt", "Salt (g)", False, ("salt",)),
    Field("serving", "Serving size (g)", False, ("serving",)),
    Field("package", "Package size (g)", False, ("package",)),
]
FIELD_BY_KEY = {f.key: f for f in FIELDS}
# headers containing these words are sub-types, never the main nutrient (e.g. "Saturated Fats (g)")
_SUBTYPES = ("saturat", "trans", "mono", "poly", "omega", "added", "soluble", "insoluble", "fatty", "kj", "kcal",
             "per serving")
UNIT_FACTORS_TO_MG = {"mg": 1.0, "g": 1000.0, "µg": 0.001, "ug": 0.001, "mcg": 0.001}


# ---- reading -------------------------------------------------------------------------------
def read_table(path: Path) -> tuple[list[str], list[dict]]:
    """Headers + rows (dicts of strings) from .csv/.tsv/.txt, .xlsx or .json."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        rows = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
        rows = [r for r in rows if any(c not in (None, "") for c in r)]
        if not rows:
            return [], []
        headers = [str(h).strip() if h is not None else f"Column {i + 1}" for i, h in enumerate(rows[0])]
        return headers, [{h: ("" if v is None else str(v)) for h, v in zip(headers, r)} for r in rows[1:]]
    if ext == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data.get("foods") if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise ValueError("JSON must be a list of objects or {\"foods\": [...]}")
        items = [i for i in items if isinstance(i, dict)]
        headers: list[str] = []
        for i in items:
            for k in i:
                if k not in headers and not isinstance(i[k], (list, dict)):
                    headers.append(k)
        return headers, [{h: ("" if i.get(h) is None else str(i.get(h))) for h in headers} for i in items]
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:20000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    rows = [r for r in reader if any(c.strip() for c in r)]
    if not rows:
        return [], []
    headers = [h.strip() or f"Column {i + 1}" for i, h in enumerate(rows[0])]
    return headers, [dict(zip(headers, r)) for r in rows[1:]]


def header_unit(header: str) -> str | None:
    m = re.search(r"\(([^)]*)\)\s*$", header or "")
    return m.group(1).strip().lower() if m else None


def guess_mapping(headers: list[str]) -> dict[str, str | None]:
    """Best header for every field, by name (e.g. 'Proteins (g)' -> protein, not 'Saturated Fats (g)' -> fat)."""
    out: dict[str, str | None] = {}
    used: set[str] = set()
    for f in FIELDS:
        best, best_score = None, -1.0
        for h in headers:
            if h in used:
                continue
            low = h.lower()
            for i, g in enumerate(f.guesses):
                if g not in low:
                    continue
                if f.key in ("kcal", "kj"):
                    other = "kj" if f.key == "kcal" else "kcal"
                    if other in low and g not in ("kcal", "kj"):
                        continue
                elif any(s in low for s in _SUBTYPES if s not in g):
                    continue
                score = 10 - i - len(low) / 100            # earlier guess + shorter header wins
                if low.split("(")[0].strip() in (g, g + "s"):
                    score += 5                              # exact word
                if score > best_score:
                    best, best_score = h, score
        out[f.key] = best
        if best:
            used.add(best)
    if out.get("kcal") and out.get("kj") == out.get("kcal"):
        out["kj"] = None
    return out


# ---- converting ----------------------------------------------------------------------------
def to_num(v) -> float | None:
    if v is None:
        return None
    s = str(v).strip().replace(" ", "").replace(" ", "")
    if s in ("", "-", "—", "n/a", "NA", "N", "nan", "None"):
        return None
    if s.lower() in ("tr", "trace", "traces"):
        return 0.0
    s = s.lstrip("<~≈")
    if "," in s and "." not in s:
        s = s.replace(",", ".")
    elif "," in s:
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


@dataclass
class Options:
    per: str = "100g"            # "100g" | "serving" (values per serving; needs the serving column)
    sodium_unit: str = "mg"      # unit of the sodium column


def convert(rows: list[dict], mapping: dict[str, str | None], opts: Options) -> tuple[list[dict], list[str]]:
    """Rows -> food records per 100 g (+ problems). Missing required values skip the row."""
    records, problems = [], []
    seen: dict[str, int] = {}
    for n, row in enumerate(rows, 2):
        def col(key):
            h = mapping.get(key)
            return row.get(h) if h else None
        name = " ".join(str(col("name") or "").split())
        if not name:
            problems.append(f"Row {n}: no name")
            continue
        vals = {k: to_num(col(k)) for k in ("kcal", "kj", "protein", "carbs", "fat", "fiber", "sugar", "sodium",
                                             "salt", "serving", "package")}
        scale = 1.0
        if opts.per == "serving":
            if not vals["serving"]:
                problems.append(f"Row {n} ({name}): no serving size")
                continue
            scale = 100.0 / vals["serving"]
        kcal = vals["kcal"]
        if kcal is None and vals["kj"] is not None:
            kcal = vals["kj"] / 4.184
        if kcal is None and any(vals[k] is None for k in ("protein", "carbs", "fat")):
            problems.append(f"Row {n} ({name}): no energy and incomplete macros")
            continue
        sodium = vals["sodium"] * UNIT_FACTORS_TO_MG.get(opts.sodium_unit, 1.0) if vals["sodium"] is not None else None
        if sodium is None and vals["salt"] is not None:
            sodium = vals["salt"] * 400.0          # 1 g salt = 400 mg sodium
        brand = " ".join(str(col("brand") or "").split()) or None
        code = f"{name}|{brand or ''}".lower()
        if code in seen:                           # same name twice: keep both, distinguish the code
            seen[code] += 1
            code = f"{code}#{seen[code]}"
        else:
            seen[code] = 1
        portions = []
        if vals["serving"]:
            portions.append(("1 serving", vals["serving"]))
        if vals["package"]:
            portions.append(("1 package", vals["package"]))
        records.append({
            "code": code, "name": name, "brand": brand, "category": (str(col("category") or "").strip() or None),
            "kcal": kcal * scale if kcal is not None else None,
            **{k: (vals[k] * scale if vals[k] is not None else None) for k in ("protein", "carbs", "fat", "fiber", "sugar")},
            "sodium": sodium * scale if sodium is not None else None,
            "portions": portions,
        })
    return records, problems


def import_records(db: Database, records: list[dict], source_label: str, progress=print) -> int:
    """Write converted records under `source_label` (re-importing updates in place)."""
    if not source_label.startswith(IMPORT_PREFIX):
        source_label = IMPORT_PREFIX + source_label
    n = sources.write(db, SimpleNamespace(label=source_label), [dict(r) for r in records], progress)
    with db._lock, db.conn:
        db.conn.executemany("UPDATE foods SET brand = ? WHERE source = ? AND source_code = ?",
                            [(r.get("brand"), source_label, r["code"]) for r in records])
    return n


def default_source_name(path: Path) -> str:
    stem = re.split(r"[-_ ]\d", Path(path).stem)[0].strip() or Path(path).stem
    return IMPORT_PREFIX + stem[:40]
