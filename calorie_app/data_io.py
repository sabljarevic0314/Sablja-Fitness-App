"""Import / export of foods and logs, plus full database backup & restore."""

from __future__ import annotations

import csv
import json
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path, PurePosixPath

from .config import PHOTOS_DIR
from .db import Database

FOOD_COLUMNS = ["fdc_id", "name", "brand", "category", "source", "kcal", "protein", "carbs", "fat", "fiber", "sugar", "sodium"]
REQUIRED_FOOD_COLUMNS = {"name", "source", "kcal", "protein", "carbs", "fat"}
LOG_COLUMNS = ["day", "meal", "food_name", "grams", "kcal", "protein", "carbs", "fat"]


# ---- foods --------------------------------------------------------------------------------
def export_foods(db: Database, path: Path) -> int:
    """Export the food table (values per 100 g) to .csv or .json, including portions in JSON."""
    rows = [dict(r) for r in db.query(f"SELECT id, {', '.join(FOOD_COLUMNS)} FROM foods ORDER BY name")]
    path = Path(path)
    if path.suffix.lower() == ".json":
        portions: dict[int, list] = {}
        for r in db.query("SELECT food_id, label, grams FROM portions"):
            portions.setdefault(r["food_id"], []).append({"label": r["label"], "grams": r["grams"]})
        for r in rows:
            r["portions"] = portions.get(r["id"], [])
        payload = {"format": "sablja-foods", "version": 1, "unit": "per 100 g",
                   "exported": datetime.now().isoformat(timespec="seconds"),
                   "foods": [{k: v for k, v in r.items() if k != "id"} for r in rows]}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FOOD_COLUMNS, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
    return len(rows)


def import_foods(db: Database, path: Path) -> int:
    """Import foods from a CSV/JSON in the export format above. Every row must name its `source`
    (the official dataset it came from). Rows with an fdc_id update the existing USDA entry."""
    path = Path(path)
    portions_by_index: dict[int, list] = {}
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        foods = data.get("foods") if isinstance(data, dict) else data
        if not isinstance(foods, list):
            raise ValueError("JSON must be a list of foods or {\"foods\": [...]}")
        for i, f in enumerate(foods):
            if isinstance(f, dict) and isinstance(f.get("portions"), list):
                portions_by_index[i] = f["portions"]
    else:
        with open(path, encoding="utf-8-sig", newline="") as f:
            foods = list(csv.DictReader(f))

    if not foods:
        return 0
    missing = REQUIRED_FOOD_COLUMNS - set(foods[0].keys())
    if missing:
        raise ValueError(f"Missing columns: {', '.join(sorted(missing))}")

    def num(v):
        return None if v in (None, "") else float(v)

    count = 0
    with db._lock, db.conn:
        for i, f in enumerate(foods):
            name, source = str(f.get("name") or "").strip(), str(f.get("source") or "").strip()
            if not name or not source:
                continue
            vals = (name, f.get("category") or None, source,
                    num(f.get("kcal")) or 0, num(f.get("protein")) or 0, num(f.get("carbs")) or 0,
                    num(f.get("fat")) or 0, num(f.get("fiber")), num(f.get("sugar")), num(f.get("sodium")))
            fdc = f.get("fdc_id")
            fdc = int(float(fdc)) if fdc not in (None, "") else None
            if fdc is not None:
                db.conn.execute(
                    """INSERT INTO foods(fdc_id, name, category, source, kcal, protein, carbs, fat, fiber, sugar, sodium)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(fdc_id) DO UPDATE SET name=excluded.name, category=excluded.category,
                         source=excluded.source, kcal=excluded.kcal, protein=excluded.protein,
                         carbs=excluded.carbs, fat=excluded.fat, fiber=excluded.fiber,
                         sugar=excluded.sugar, sodium=excluded.sodium""",
                    (fdc, *vals),
                )
                food_id = db.conn.execute("SELECT id FROM foods WHERE fdc_id = ?", (fdc,)).fetchone()[0]
            else:
                existing = db.conn.execute(
                    "SELECT id FROM foods WHERE fdc_id IS NULL AND name = ? AND source = ?", (name, source)
                ).fetchone()
                if existing:
                    food_id = existing[0]
                    db.conn.execute(
                        """UPDATE foods SET name=?, category=?, source=?, kcal=?, protein=?, carbs=?, fat=?,
                           fiber=?, sugar=?, sodium=? WHERE id=?""", (*vals, food_id))
                else:
                    food_id = db.conn.execute(
                        """INSERT INTO foods(name, category, source, kcal, protein, carbs, fat, fiber, sugar, sodium)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", vals).lastrowid
            db.conn.execute("UPDATE foods SET brand = ? WHERE id = ?", ((f.get("brand") or None), food_id))
            if i in portions_by_index:
                db.conn.execute("DELETE FROM portions WHERE food_id = ?", (food_id,))
                db.conn.executemany(
                    "INSERT INTO portions(food_id, label, grams) VALUES (?, ?, ?)",
                    [(food_id, str(p["label"]), float(p["grams"])) for p in portions_by_index[i]
                     if p.get("label") and p.get("grams")],
                )
            count += 1
    return count


# ---- log ----------------------------------------------------------------------------------
def export_log(db: Database, path: Path, start: date | None = None, end: date | None = None) -> int:
    """Export food log + daily water/weight to CSV (one row per food) or JSON (grouped by day)."""
    start_s = (start or date(1900, 1, 1)).isoformat()
    end_s = (end or date(9999, 12, 31)).isoformat()
    entries = [dict(r) for r in db.query(
        f"SELECT {', '.join(LOG_COLUMNS)} FROM log_entries WHERE day BETWEEN ? AND ? ORDER BY day, id",
        (start_s, end_s))]
    path = Path(path)
    if path.suffix.lower() == ".json":
        water = db.water_range(start_s, end_s)
        weights = dict(db.weights(start_s, end_s))
        days = sorted({e["day"] for e in entries} | set(water) | set(weights))
        payload = {"format": "sablja-log", "version": 1, "days": [
            {"day": d, "water_ml": water.get(d, 0), "weight_kg": weights.get(d),
             "entries": [{k: v for k, v in e.items() if k != "day"} for e in entries if e["day"] == d]}
            for d in days]}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=LOG_COLUMNS)
            w.writeheader()
            for e in entries:
                w.writerow({k: (round(v, 1) if isinstance(v, float) else v) for k, v in e.items()})
    return len(entries)


# ---- full backup --------------------------------------------------------------------------
def backup(db: Database, path: Path) -> None:
    """Full backup. .zip (default): database + journal photos. .db: database only.
    The database holds everything (foods, log, workouts, settings, journal); photos are files next to it."""
    path = Path(path)
    if path.suffix.lower() != ".zip":
        _backup_db(db, path)
        return
    with tempfile.TemporaryDirectory() as tmp:
        db_copy = Path(tmp) / "app.db"
        _backup_db(db, db_copy)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(db_copy, "app.db")
            if PHOTOS_DIR.exists():
                for f in PHOTOS_DIR.rglob("*"):
                    if f.is_file():
                        z.write(f, "photos/" + f.relative_to(PHOTOS_DIR).as_posix())


def _backup_db(db: Database, path: Path) -> None:
    dest = sqlite3.connect(path)
    try:
        with db._lock:
            db.conn.backup(dest)
    finally:
        dest.close()


def restore(db: Database, path: Path) -> None:
    """Replace all app data with the contents of a backup (.zip from backup(), or a bare .db)."""
    path = Path(path)
    if path.suffix.lower() == ".zip":
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(path) as z:
            names = z.namelist()
            if "app.db" not in names:
                raise ValueError("That zip is not a Sablja Fitness App backup (app.db missing).")
            z.extract("app.db", tmp)
            _restore_db(db, Path(tmp) / "app.db")
            for name in names:  # photos: only plain relative paths under photos/
                rel = PurePosixPath(name)
                if rel.parts[:1] != ("photos",) or name.endswith("/") or ".." in rel.parts or rel.is_absolute():
                    continue
                dest = PHOTOS_DIR.joinpath(*rel.parts[1:])
                dest.parent.mkdir(parents=True, exist_ok=True)
                with z.open(name) as src, open(dest, "wb") as out:
                    shutil.copyfileobj(src, out)
        return
    _restore_db(db, path)


def _restore_db(db: Database, path: Path) -> None:
    src = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
    try:
        tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"foods", "log_entries", "settings"} <= tables:
            raise ValueError("That file is not a Sablja Fitness App backup.")
        with db._lock:
            src.backup(db.conn)
    finally:
        src.close()
    db._migrate()  # an older backup gets upgraded to the current schema


# ---- reset progress -----------------------------------------------------------------------
# Everything the user has tracked. Foods, recipes, favorites, saved meals, reminders and app settings stay.
PROGRESS_TABLES = ["log_entries", "water_log", "weight_log", "daily_targets", "journal", "journal_photos",
                   "exercise_log", "workout_sets"]
# Body data + goals (asked again by the setup wizard when the profile is reset too).
PROFILE_SETTINGS = ["sex", "age", "height_cm", "weight_kg", "activity", "goal_weight_kg", "rate_kg_per_week",
                    "protein_pct", "carbs_pct", "fat_pct", "water_goal_ml", "water_step_ml",
                    "calorie_target_override", "job_type", "training_days", "daily_steps", "lifting_program",
                    "lifting_level", "onboarded"]


def reset_progress(db: Database, include_profile: bool = False, backup_dir: Path | None = None) -> Path:
    """Delete all tracked progress (food log, water, weigh-ins, journal + photos, workouts, day ratings).
    A full backup (.zip) is written first so the reset can be undone with 'Restore backup'; returns its path.
    include_profile=True also resets body data + goals to defaults (the setup wizard runs again)."""
    from .config import DATA_DIR
    from .db import DEFAULT_SETTINGS
    backup_dir = Path(backup_dir or DATA_DIR / "backups")
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp, n = f"{datetime.now():%Y-%m-%d_%H%M%S}", 1
    dest = backup_dir / f"before-reset-{stamp}.zip"
    while dest.exists():  # never overwrite an earlier reset's backup
        n += 1
        dest = backup_dir / f"before-reset-{stamp}-{n}.zip"
    backup(db, dest)
    with db._lock, db.conn:
        for table in PROGRESS_TABLES:
            db.conn.execute(f"DELETE FROM {table}")
        if include_profile:
            for key in PROFILE_SETTINGS:
                db.conn.execute("INSERT INTO settings(key, value) VALUES (?, ?) "
                                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                                (key, DEFAULT_SETTINGS.get(key, "")))
    if PHOTOS_DIR.exists():
        shutil.rmtree(PHOTOS_DIR, ignore_errors=True)
    return dest
