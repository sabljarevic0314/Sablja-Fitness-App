"""USDA FoodData Central CSV releases: SR Legacy, Foundation Foods, FNDDS (survey)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from ._util import ArchiveFiles, num

INCLUDED_TYPES = {"sr_legacy_food", "foundation_food", "survey_fndds_food"}

# Modern FDC nutrient ids and the legacy SR numbers used by FNDDS -> our columns.
NUTRIENTS = {
    "1008": "kcal", "208": "kcal",
    "1003": "protein", "203": "protein",
    "1005": "carbs", "205": "carbs",
    "1004": "fat", "204": "fat",
    "1079": "fiber", "291": "fiber",
    "2000": "sugar", "269": "sugar",
    "1093": "sodium", "307": "sodium",
}
# Foundation foods often report energy only as Atwater factors, fat as 'NLEA' and carbs by summation.
ENERGY_FALLBACKS = {"2048": 1, "2047": 2}  # specific factors preferred over general
SECONDARY = {"1085": "fat", "1050": "carbs", "1063": "sugar"}  # used only if the primary id is absent


def parse(paths: list[Path], progress) -> Iterator[dict]:
    files = ArchiveFiles(paths)
    if not (files.has("food.csv") and files.has("food_nutrient.csv")):
        raise ValueError("Not a FoodData Central CSV release (food.csv / food_nutrient.csv missing). "
                         "Some USDA releases are incomplete - try the previous release.")

    categories: dict[str, str] = {}
    if files.has("food_category.csv"):
        categories.update({r["id"]: r["description"] for r in files.csv_rows("food_category.csv")})
    if files.has("wweia_food_category.csv"):  # FNDDS uses WWEIA categories
        categories.update({r["wweia_food_category"]: r["wweia_food_category_description"]
                           for r in files.csv_rows("wweia_food_category.csv")})

    foods: dict[str, dict] = {}
    for r in files.csv_rows("food.csv"):
        if r.get("data_type") in INCLUDED_TYPES:
            foods[r["fdc_id"]] = {"code": r["fdc_id"], "fdc_id": int(r["fdc_id"]), "name": r["description"],
                                  "category": categories.get(r.get("food_category_id", "")), "portions": []}
    progress(f"Reading nutrients for {len(foods):,} foods ...")

    energy_alt: dict[str, tuple[int, float]] = {}
    secondary: dict[str, dict[str, float]] = {}
    for r in files.csv_rows("food_nutrient.csv"):
        food = foods.get(r["fdc_id"])
        if food is None:
            continue
        nid, amount = r["nutrient_id"], num(r["amount"])
        if amount is None:
            continue
        if col := NUTRIENTS.get(nid):
            food[col] = amount
        elif col := SECONDARY.get(nid):
            secondary.setdefault(r["fdc_id"], {})[col] = amount
        elif nid in ENERGY_FALLBACKS:
            rank = ENERGY_FALLBACKS[nid]
            if r["fdc_id"] not in energy_alt or rank < energy_alt[r["fdc_id"]][0]:
                energy_alt[r["fdc_id"]] = (rank, amount)
    for fid, (_, kcal) in energy_alt.items():
        foods[fid].setdefault("kcal", kcal)
    for fid, vals in secondary.items():
        for col, v in vals.items():
            foods[fid].setdefault(col, v)

    if files.has("food_portion.csv"):
        units = {r["id"]: r["name"] for r in files.csv_rows("measure_unit.csv")} if files.has("measure_unit.csv") else {}
        for r in files.csv_rows("food_portion.csv"):
            food = foods.get(r["fdc_id"])
            grams = num(r.get("gram_weight"))
            if food is None or not grams:
                continue
            food["portions"].append((portion_label(r, units), grams))
    return iter(foods.values())


def portion_label(r: dict, units: dict[str, str]) -> str:
    desc = (r.get("portion_description") or "").strip()
    modifier = (r.get("modifier") or "").strip()
    if modifier.isdigit():  # FNDDS stores numeric codes here
        modifier = ""
    if desc and desc.lower() != "quantity not specified":
        return " ".join(x for x in (desc, modifier) if x)
    amount = num(r.get("amount")) or 1
    unit = units.get(r.get("measure_unit_id", ""), "")
    unit = "" if unit == "undetermined" else unit
    return " ".join(x for x in (f"{amount:g}", unit, modifier) if x) or "1 portion"
