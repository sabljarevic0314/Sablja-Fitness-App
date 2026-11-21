"""Health Canada - Canadian Nutrient File 2015 (CSV zip)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from ._util import ArchiveFiles, num

NUTRIENTS = {"208": "kcal", "203": "protein", "205": "carbs", "204": "fat", "291": "fiber",
             "269": "sugar", "307": "sodium"}


def parse(paths: list[Path], progress) -> Iterator[dict]:
    files = ArchiveFiles(paths)
    if not files.has("FOOD NAME.csv"):
        raise ValueError("Not a Canadian Nutrient File CSV package (FOOD NAME.csv missing).")
    groups = {r["FoodGroupID"]: (r.get("FoodGroupName") or "").strip() for r in files.csv_rows("FOOD GROUP.csv")}
    foods = {
        r["FoodID"]: {"code": r["FoodID"], "name": r["FoodDescription"], "category": groups.get(r["FoodGroupID"]),
                      "portions": []}
        for r in files.csv_rows("FOOD NAME.csv") if r.get("FoodID")
    }
    progress(f"Reading nutrients for {len(foods):,} foods ...")
    for r in files.csv_rows("NUTRIENT AMOUNT.csv"):
        col, food = NUTRIENTS.get(r["NutrientID"]), foods.get(r["FoodID"])
        if col and food is not None and (v := num(r["NutrientValue"])) is not None:
            food[col] = v

    measures = {r["MeasureID"]: r["MeasureDescription"].strip() for r in files.csv_rows("MEASURE NAME.csv")
                if r.get("MeasureID")}
    for r in files.csv_rows("CONVERSION FACTOR.csv"):
        food, factor = foods.get(r["FoodID"]), num(r["ConversionFactorValue"])
        label = measures.get(r["MeasureID"])
        if food is not None and factor and label and label.lower() not in ("100g", "100 g"):
            food["portions"].append((label, round(factor * 100, 1)))  # factor is relative to 100 g
    return iter(foods.values())
