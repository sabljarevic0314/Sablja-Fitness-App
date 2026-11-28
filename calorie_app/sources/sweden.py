"""Livsmedelsverket (Swedish Food Agency) food composition database, CC BY 4.0. Read from the single JSON file
tools/fetch_sweden.py builds from the open API (no bulk download exists): {"foods": {nummer: {namn, ...,
"naringsvarden": [{euroFIRkod, varde, enhet}], "klassificeringar": [{typ: "Main group", kod}]}}}."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

CODES = {"protein": ("PROT", "g"), "fat": ("FAT", "g"), "carbs": ("CHO", "g"), "fiber": ("FIBT", "g"),
         "sugar": ("SUGAR", "g"), "sodium": ("NA", "mg")}


def parse(paths: list[Path], progress) -> Iterator[dict]:
    path = next((Path(p) for p in paths if Path(p).suffix.lower() == ".json"), None)
    if not path:
        raise ValueError("livsmedel_en.json not found - build it with tools/fetch_sweden.py.")
    data = json.loads(path.read_text(encoding="utf-8"))
    for code, f in data["foods"].items():
        values = {(n.get("euroFIRkod"), n.get("enhet")): n.get("varde") for n in f.get("naringsvarden", [])}
        group = next((c.get("kod") for c in f.get("klassificeringar", []) if c.get("typ") == "Main group"), None)
        kcal = values.get(("ENERC", "kcal"))
        yield {"code": code, "name": f.get("namn") or "", "category": group,
               "kcal": float(kcal) if kcal is not None else None,
               **{k: (float(values[c]) if values.get(c) is not None else None) for k, c in CODES.items()}}
