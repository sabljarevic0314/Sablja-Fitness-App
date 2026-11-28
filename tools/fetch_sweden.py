"""Fetch the Swedish Food Agency's food composition database (Livsmedelsverket, CC BY 4.0) via its open API
into data/raw/sweden/livsmedel_en.json - one file the `sweden` parser reads. Build-time only: the API has no
bulk download (one request per food, ~2,600 foods, ~10 min), so the app ships Sweden pre-imported in the seed.

    .venv/Scripts/python tools/fetch_sweden.py      # resumes: foods already fetched are kept
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from calorie_app.sources import USER_AGENT  # noqa: E402

API = "https://dataportal.livsmedelsverket.se/livsmedel/api/v1"
OUT = ROOT / "data" / "raw" / "sweden" / "livsmedel_en.json"


def get(url: str, attempts: int = 4):
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as err:  # flaky network: back off and retry
            if i == attempts - 1:
                raise
            print(f"  retry {url}: {err}")
            time.sleep(3 * (i + 1))


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"foods": {}}
    foods: list[dict] = []
    offset = 0
    while True:
        page = get(f"{API}/livsmedel?offset={offset}&limit=500&sprak=2")
        foods += page["livsmedel"]
        offset += page["_meta"]["count"]
        if not page["_meta"]["count"] or offset >= page["_meta"]["totalRecords"]:
            break
    print(f"{len(foods)} foods listed")
    for i, f in enumerate(foods, 1):
        key = str(f["nummer"])
        if key in data["foods"] and data["foods"][key].get("version") == f.get("version"):
            continue
        f["naringsvarden"] = get(f"{API}/livsmedel/{key}/naringsvarden?sprak=2")
        f["klassificeringar"] = get(f"{API}/livsmedel/{key}/klassificeringar?sprak=2")
        data["foods"][key] = f
        if i % 100 == 0:
            print(f"{i}/{len(foods)}")
            OUT.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        time.sleep(0.1)  # be polite to the public API
    data["fetched"] = time.strftime("%Y-%m-%d")
    OUT.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(data['foods'])} foods -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
