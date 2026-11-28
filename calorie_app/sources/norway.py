"""Norwegian Food Composition Table (Matvaretabellen, Norwegian Food Safety Authority), CC BY 4.0.
English JSON API: foods.json (all foods; nutrients as 'constituents') + food-groups.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

IDS = {"protein": "Protein", "fat": "Fett", "carbs": "Karbo", "fiber": "Fiber", "sugar": "Mono+Di", "sodium": "Na"}
UNIT = {"protein": "g", "fat": "g", "carbs": "g", "fiber": "g", "sugar": "g", "sodium": "mg"}
SCALE = {("g", "g"): 1.0, ("mg", "mg"): 1.0, ("g", "mg"): 1000.0, ("mg", "g"): 0.001, ("µg", "mg"): 0.001}


def _value(c: dict | None, want: str) -> float | None:
    if not c or c.get("quantity") is None:
        return None
    factor = SCALE.get((c.get("unit", want), want))
    return float(c["quantity"]) * factor if factor is not None else None


def parse(paths: list[Path], progress) -> Iterator[dict]:
    by_name = {Path(p).name.lower(): Path(p) for p in paths}
    foods_p, groups_p = by_name.get("foods_en.json"), by_name.get("food-groups_en.json")
    if not foods_p:
        raise ValueError("foods_en.json (matvaretabellen.no/api/en/foods.json) not found.")
    groups = {}
    if groups_p:
        groups = {g["foodGroupId"]: g["name"] for g in json.loads(groups_p.read_text(encoding="utf-8"))["foodGroups"]}
    for f in json.loads(foods_p.read_text(encoding="utf-8"))["foods"]:
        cons = {c["nutrientId"]: c for c in f.get("constituents", [])}
        cal = f.get("calories") or {}
        yield {
            "code": f["foodId"], "name": f["foodName"],
            "category": groups.get(str(f.get("foodGroupId", "")).split(".")[0]),
            "kcal": float(cal["quantity"]) if cal.get("unit") == "kcal" and cal.get("quantity") is not None else None,
            **{key: _value(cons.get(nid), UNIT[key]) for key, nid in IDS.items()},
            "portions": [(f"1 {p['portionName']}", float(p["quantity"])) for p in f.get("portions", [])
                         if p.get("unit") == "g" and p.get("quantity")],
        }
