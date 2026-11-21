"""THL Fineli (Finland) open data 'basic package' - semicolon CSV files in a zip."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from ._util import ArchiveFiles, num

KJ_PER_KCAL = 4.184
COMPONENTS = {"ENERC": "energy", "PROT": "protein", "CHOAVL": "carbs", "FAT": "fat", "FIBC": "fiber",
              "SUGAR": "sugar", "NA": "sodium"}
TO_TARGET_UNIT = {  # (component, unit in file) -> factor to our unit
    ("sodium", "MG"): 1.0, ("sodium", "G"): 1000.0, ("sodium", "UG"): 0.001,
}


def parse(paths: list[Path], progress) -> Iterator[dict]:
    files = ArchiveFiles(paths)
    if not (files.has("component_value.csv") and files.has("foodname_EN.csv")):
        raise ValueError("Not a Fineli basic package (component_value.csv / foodname_EN.csv missing).")
    rows = lambda name: files.csv_rows(name, delimiter=";")  # noqa: E731

    units = {r["EUFDNAME"]: (r.get("COMPUNIT") or "").upper() for r in rows("component.csv")} \
        if files.has("component.csv") else {}
    classes = {r["THSCODE"]: r["DESCRIPT"] for r in rows("fuclass_EN.csv")} if files.has("fuclass_EN.csv") else {}
    food_class = {r["FOODID"]: classes.get(r.get("FUCLASS", "")) for r in rows("food.csv")} \
        if files.has("food.csv") else {}

    foods = {r["FOODID"]: {"code": r["FOODID"], "name": r["FOODNAME"], "category": food_class.get(r["FOODID"]),
                           "portions": []}
             for r in rows("foodname_EN.csv") if r.get("FOODID")}
    progress(f"Reading nutrients for {len(foods):,} foods ...")
    for r in rows("component_value.csv"):
        food, comp = foods.get(r["FOODID"]), COMPONENTS.get(r["EUFDNAME"])
        if food is None or comp is None or (v := num(r["BESTLOC"])) is None:
            continue
        unit = units.get(r["EUFDNAME"], "")
        if comp == "energy":
            food["kcal"] = v / KJ_PER_KCAL if unit in ("KJ", "") else v
        else:
            food[comp] = v * TO_TARGET_UNIT.get((comp, unit), 1.0)

    if files.has("foodaddunit.csv"):
        unit_names = {r["THSCODE"]: r["DESCRIPT"] for r in rows("foodunit_EN.csv")} \
            if files.has("foodunit_EN.csv") else {}
        for r in rows("foodaddunit.csv"):
            food, grams = foods.get(r["FOODID"]), num(r["MASS"])
            if food is not None and grams:
                food["portions"].append((unit_names.get(r["FOODUNIT"], r["FOODUNIT"]), grams))
    return iter(foods.values())
