"""Taiwan FDA Food Nutrition Database (open data set 20). Long format: one CSV row per food x nutrient."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator

from ._util import ArchiveFiles, num

CATEGORIES = {
    "魚貝類": "Fish and shellfish", "加工調理食品及其他類": "Prepared and processed foods", "蔬菜類": "Vegetables",
    "水果類": "Fruits", "肉類": "Meat", "調味料及香辛料類": "Seasonings and spices", "糕餅點心類": "Pastries and snacks",
    "穀物類": "Grains", "乳品類": "Dairy", "飲料類": "Beverages", "蛋類": "Eggs", "菇類": "Mushrooms",
    "澱粉類": "Starchy foods", "豆類": "Legumes and soy", "油脂類": "Fats and oils", "堅果及種子類": "Nuts and seeds",
    "藻類": "Algae", "糖類": "Sugars",
}
# 分析項 (nutrient name) -> our column. Energy: prefer 熱量 (kcal); fall back to 修正熱量 (corrected).
NUTRIENTS = {"熱量": "kcal", "修正熱量": "kcal_corr", "粗蛋白": "protein", "粗脂肪": "fat",
             "總碳水化合物": "carbs", "膳食纖維": "fiber", "糖質總量": "sugar", "鈉": "sodium"}


def parse(paths: list[Path], progress) -> Iterator[dict]:
    files = ArchiveFiles(paths)
    csv_name = next((n for n in files.names() if n.endswith(".csv")), None)
    if csv_name is None:
        raise ValueError("No CSV found - download the CSV export of Taiwan FDA open data set 20.")
    foods: dict[str, dict] = {}
    for r in files.csv_rows(csv_name):
        code = (r.get("整合編號") or "").strip()
        if not code:
            continue
        f = foods.get(code)
        if f is None:
            english = (r.get("樣品英文名稱") or "").split(";")[0].strip()
            chinese = (r.get("樣品名稱") or "").strip()
            # both names: makes samples with the same English name distinguishable and Chinese searchable
            name = f"{english} ({chinese})" if english and chinese else english or chinese
            cat = (r.get("食品分類") or "").strip()
            f = foods[code] = {"code": code, "name": name, "category": CATEGORIES.get(cat, cat) or None,
                               "portions": []}
            unit_w = re.match(r"\s*([\d.]+)", r.get("每單位重") or "")
            if unit_w and float(unit_w.group(1)) > 0:
                f["portions"].append(("1 unit", float(unit_w.group(1))))
        col = NUTRIENTS.get((r.get("分析項") or "").strip())
        if col and (v := num((r.get("每100克含量") or "").strip())) is not None:
            f[col] = v
    for f in foods.values():
        corr = f.pop("kcal_corr", None)
        if f.get("kcal") is None:
            f["kcal"] = corr
    progress(f"{len(foods):,} foods read")
    return iter(foods.values())
