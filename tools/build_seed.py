"""Build seed/foods_seed.db: every openly licensed food database, pre-imported.

The installer ships this file so a fresh install has ~48,000 foods instantly and offline. Every source in
the registry is openly licensed (non-commercial tables such as FAO/INFOODS were removed on 2026-11-28).

    .venv/Scripts/python tools/build_seed.py          # uses the cached files in data/raw (downloads if missing)

Sources without a download URL are included when their files are in data/raw/<key>/ (Sweden: run
tools/fetch_sweden.py first; Fineli: put the manually downloaded zip there).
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
        if not src.redistributable:
            print(f"skip   {src.label:26} ({src.license})")
            continue
        paths = sources.local_paths(src)
        if not paths or not all(p.exists() for p in paths):
            if not src.downloadable:
                print(f"skip   {src.label:26} (no files in data/raw/{src.key}/ - {src.manual[:60]}...)")
                continue
            paths = sources.download(src)
        n = sources.import_source(db, src.key, paths, progress=lambda m: None)
        print(f"added  {src.label:26} {n:>6,} foods")
    total = db.food_count()
    db.close()
    con = sqlite3.connect(tmp)
    # keep only what the app copies: foods + portions (drop logs, settings, ... tables' empty pages)
    con.execute("VACUUM")
    # Rollback journal, not WAL: a WAL database can't even be read where SQLite may not create the -shm file
    # (an all-users install in C:/Program Files) - that crashed v1.1.0 on start.
    con.execute("PRAGMA journal_mode = DELETE")
    con.close()
    tmp.replace(SEED_PATH)
    print(f"\n{SEED_PATH} - {total:,} foods, {SEED_PATH.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
