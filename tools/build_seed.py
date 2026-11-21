"""Build seed/foods_seed.db: every openly licensed, downloadable food database, pre-imported.

The installer ships this file so a fresh install has ~30,000 foods instantly and offline. Sources with a
non-commercial licence (the FAO/INFOODS tables) are left out - the app downloads those on first start.

    .venv/Scripts/python tools/build_seed.py          # uses the cached files in data/raw (downloads if missing)
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from calorie_app import sources  # noqa: E402
from calorie_app.config import SEED_PATH  # noqa: E402
from calorie_app.db import Database  # noqa: E402


def main() -> int:
    SEED_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = SEED_PATH.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = Database(tmp)
    for src in sources.SOURCES:
        if not (src.downloadable and src.redistributable):
            print(f"skip   {src.label:26} ({'manual download' if not src.downloadable else src.license})")
            continue
        paths = sources.local_paths(src)
        if not all(p.exists() for p in paths):
            paths = sources.download(src)
        n = sources.import_source(db, src.key, paths, progress=lambda m: None)
        print(f"added  {src.label:26} {n:>6,} foods")
    total = db.food_count()
    db.close()
    con = sqlite3.connect(tmp)
    # keep only what the app copies: foods + portions (drop logs, settings, ... tables' empty pages)
    con.execute("VACUUM")
    con.close()
    tmp.replace(SEED_PATH)
    print(f"\n{SEED_PATH} - {total:,} foods, {SEED_PATH.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
