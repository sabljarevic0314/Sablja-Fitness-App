"""SQLite storage: schema, food search, daily log, water, weight, settings."""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

from .config import DB_PATH, MEAL_KEYS

SCHEMA = """
CREATE TABLE IF NOT EXISTS foods (
    id          INTEGER PRIMARY KEY,
    fdc_id      INTEGER UNIQUE,          -- USDA FoodData Central id (NULL for non-USDA foods)
    name        TEXT NOT NULL,
    category    TEXT,
    source      TEXT NOT NULL,           -- dataset label, e.g. 'USDA SR Legacy'
    kcal        REAL NOT NULL DEFAULT 0, -- all nutrient values are per 100 g
    protein     REAL NOT NULL DEFAULT 0,
    carbs       REAL NOT NULL DEFAULT 0,
    fat         REAL NOT NULL DEFAULT 0,
    fiber       REAL,
    sugar       REAL,
    sodium      REAL                     -- mg
);
CREATE INDEX IF NOT EXISTS idx_foods_name ON foods(name);

CREATE TABLE IF NOT EXISTS portions (
    id       INTEGER PRIMARY KEY,
    food_id  INTEGER NOT NULL REFERENCES foods(id) ON DELETE CASCADE,
    label    TEXT NOT NULL,              -- e.g. '1 cup, chopped'
    grams    REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_portions_food ON portions(food_id);

-- Log rows snapshot the nutrient values so history never changes if the food table is re-imported.
CREATE TABLE IF NOT EXISTS log_entries (
    id         INTEGER PRIMARY KEY,
    day        TEXT NOT NULL,            -- ISO date
    meal       TEXT NOT NULL,            -- one of config.MEAL_KEYS
    food_id    INTEGER REFERENCES foods(id) ON DELETE SET NULL,
    food_name  TEXT NOT NULL,
    grams      REAL NOT NULL,
    kcal       REAL NOT NULL,
    protein    REAL NOT NULL,
    carbs      REAL NOT NULL,
    fat        REAL NOT NULL,
    via_ai     INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_log_day ON log_entries(day);

CREATE TABLE IF NOT EXISTS water_log (
    day TEXT PRIMARY KEY,
    ml  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS weight_log (
    day TEXT PRIMARY KEY,
    kg  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS favorites (
    food_id INTEGER PRIMARY KEY REFERENCES foods(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""

# Each entry upgrades the schema by one version (PRAGMA user_version). Never edit a shipped entry -
# append a new one instead.
MIGRATIONS: list[str] = [
    # v1 -> v2: multi-source foods, per-day targets, recipes, journal
    """
    ALTER TABLE foods ADD COLUMN source_code TEXT;   -- id of the food inside its source dataset
    ALTER TABLE foods ADD COLUMN brand TEXT;         -- label foods only
    UPDATE foods SET source_code = CAST(fdc_id AS TEXT) WHERE fdc_id IS NOT NULL;
    CREATE UNIQUE INDEX IF NOT EXISTS idx_foods_source_code ON foods(source, source_code);

    CREATE TABLE IF NOT EXISTS daily_targets (
        day      TEXT PRIMARY KEY,
        kcal     REAL NOT NULL,
        protein  REAL NOT NULL,
        carbs    REAL NOT NULL,
        fat      REAL NOT NULL,
        water_ml INTEGER NOT NULL
    );

    CREATE TABLE IF NOT EXISTS recipes (
        id           INTEGER PRIMARY KEY,
        food_id      INTEGER NOT NULL UNIQUE REFERENCES foods(id) ON DELETE CASCADE,
        servings     REAL NOT NULL DEFAULT 1,
        cooked_grams REAL,                 -- weight after cooking; NULL = sum of ingredients
        notes        TEXT
    );
    CREATE TABLE IF NOT EXISTS recipe_items (
        id        INTEGER PRIMARY KEY,
        recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
        food_id   INTEGER REFERENCES foods(id) ON DELETE SET NULL,
        food_name TEXT NOT NULL,
        grams     REAL NOT NULL
    );

    CREATE TABLE IF NOT EXISTS journal (
        day        TEXT PRIMARY KEY,
        mood       INTEGER,                -- 1..5
        energy     INTEGER,                -- 1..5
        hunger     INTEGER,                -- 1..5
        sleep_h    REAL,
        notes      TEXT,
        updated_at TEXT
    );
    CREATE TABLE IF NOT EXISTS journal_photos (
        id         INTEGER PRIMARY KEY,
        day        TEXT NOT NULL,
        file       TEXT NOT NULL,          -- path relative to config.PHOTOS_DIR
        kind       TEXT NOT NULL DEFAULT 'other',  -- 'progress' | 'meal' | 'other'
        caption    TEXT,
        created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_journal_photos_day ON journal_photos(day);
    """,
    # v2 -> v3: cardio / activity log. kcal values are snapshotted like food log rows.
    """
    CREATE TABLE IF NOT EXISTS exercise_log (
        id           INTEGER PRIMARY KEY,
        day          TEXT NOT NULL,
        activity_key TEXT NOT NULL,        -- exercise.ACTIVITIES key
        name         TEXT NOT NULL,
        detail       TEXT,                 -- e.g. '10.0 km/h' or 'Vigorous'
        minutes      REAL NOT NULL,
        met          REAL NOT NULL,
        weight_kg    REAL NOT NULL,        -- body weight used for the calculation
        kcal         REAL NOT NULL,        -- gross: MET x kg x h
        net_kcal     REAL NOT NULL,        -- (MET - 1) x kg x h
        in_budget    INTEGER NOT NULL DEFAULT 0,  -- 1 = net_kcal raises that day's calorie target
        created_at   TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_exercise_log_day ON exercise_log(day);
    """,
    # v3 -> v4: saved meals, lifting sets (progress tracking), reminders
    """
    CREATE TABLE IF NOT EXISTS saved_meals (
        id         INTEGER PRIMARY KEY,
        name       TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS saved_meal_items (
        id        INTEGER PRIMARY KEY,
        meal_id   INTEGER NOT NULL REFERENCES saved_meals(id) ON DELETE CASCADE,
        food_id   INTEGER REFERENCES foods(id) ON DELETE SET NULL,
        food_name TEXT NOT NULL,
        grams     REAL NOT NULL,           -- 0 = quick add (kcal only)
        kcal      REAL NOT NULL            -- used for quick adds / when the food was deleted
    );
    CREATE TABLE IF NOT EXISTS workout_sets (
        id           INTEGER PRIMARY KEY,
        day          TEXT NOT NULL,
        exercise_key TEXT NOT NULL,        -- lifting.EXERCISES key
        set_no       INTEGER NOT NULL,
        weight_kg    REAL NOT NULL,        -- 0 = bodyweight
        reps         INTEGER NOT NULL,
        created_at   TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_workout_sets ON workout_sets(exercise_key, day);
    CREATE TABLE IF NOT EXISTS reminders (
        id      INTEGER PRIMARY KEY,
        title   TEXT NOT NULL,
        time    TEXT NOT NULL,             -- 'HH:MM'
        days    TEXT NOT NULL DEFAULT '0123456',  -- weekdays (Mon=0) it fires on
        enabled INTEGER NOT NULL DEFAULT 1
    );
    """,
]

# Sources that are created by the user rather than imported from an official table.
SOURCE_LABEL = "Label (user-entered)"
SOURCE_RECIPE = "Recipe"
QUICK_ADD_NAME = "Quick add"

DEFAULT_SETTINGS: dict[str, str] = {
    "sex": "male",
    "age": "30",
    "height_cm": "180",
    "weight_kg": "80",
    "activity": "1.375",
    "goal_weight_kg": "75",
    "rate_kg_per_week": "-0.5",   # negative = lose, positive = gain
    "protein_pct": "30",
    "carbs_pct": "40",
    "fat_pct": "30",
    "water_goal_ml": "2500",
    "water_step_ml": "250",
    "calorie_target_override": "",  # empty = use calculated target
    "theme": "light",
    "exercise_in_budget": "0",      # default for new workouts: add their net kcal to the day's target
    "lifting_program": "full_body", # weight-lifting guide: selected plan
    "lifting_level": "Beginner",    # Beginner | Intermediate | Advanced (weight-lifting plan level)
    # v2
    "onboarded": "0",
    "units": "metric",              # 'metric' | 'imperial' (lb, ft/in, oz)
    "body_weight_unit": "kg",       # 'kg' | 'lb' | 'st' (stone + lb)
    "job_type": "desk",             # 'desk' | 'mixed' | 'physical'
    "training_days": "2",
    "daily_steps": "5000",
    "window_mode": "normal",        # 'mini' | 'normal' | 'borderless' | 'fullscreen'
    "always_on_top": "0",
    "search_source": "",            # '' = all sources
    "preferred_source": "USDA SR Legacy",
}


@dataclass
class Food:
    id: int
    name: str
    source: str
    kcal: float
    protein: float
    carbs: float
    fat: float
    category: str | None = None
    fdc_id: int | None = None
    fiber: float | None = None
    sugar: float | None = None
    sodium: float | None = None
    source_code: str | None = None
    brand: str | None = None

    @property
    def display_name(self) -> str:
        return f"{self.name} ({self.brand})" if self.brand else self.name

    def scaled(self, grams: float) -> dict[str, float]:
        f = grams / 100.0
        return {
            "kcal": self.kcal * f,
            "protein": self.protein * f,
            "carbs": self.carbs * f,
            "fat": self.fat * f,
        }


def _iso(d: date | str) -> str:
    return d if isinstance(d, str) else d.isoformat()


def bootstrap_from_seed(db_path: Path = DB_PATH, seed_path: Path | None = None) -> bool:
    """On a fresh install (no app.db yet), copy the pre-built seed DB directly into place.
    Avoids creating an empty DB, copying the seed to %TEMP%, and inserting ~48,500 foods row by row."""
    import os
    import shutil

    from .config import SEED_PATH

    seed = Path(seed_path) if seed_path is not None else SEED_PATH
    if db_path.exists() or not seed.is_file():
        return False
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = db_path.with_suffix(db_path.suffix + ".init")
    try:
        shutil.copyfile(seed, tmp)
        os.replace(tmp, db_path)
        return True
    except OSError:
        tmp.unlink(missing_ok=True)
        return False


class Database:
    """Thin wrapper around one SQLite connection. Safe to share between Flet handler threads."""

    def __init__(self, path: Path = DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)
        self._migrate()
        with self.conn:
            self.conn.executemany(
                "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", DEFAULT_SETTINGS.items()
            )

    def _migrate(self) -> None:
        """Schema version = 1 + number of applied migrations. user_version 0 (never set) means v1:
        both brand-new DBs (just created from SCHEMA) and DBs from app v0.1."""
        version = max(1, self.conn.execute("PRAGMA user_version").fetchone()[0])
        for i in range(version - 1, len(MIGRATIONS)):
            # one transaction per migration; on failure nothing (incl. user_version) changes
            try:
                self.conn.executescript(f"BEGIN;\n{MIGRATIONS[i]}\nPRAGMA user_version = {i + 2};\nCOMMIT;")
            except Exception:
                if self.conn.in_transaction:
                    self.conn.rollback()
                raise

    # ---- low level -------------------------------------------------------------------------
    def query(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self.conn.execute(sql, tuple(params)).fetchall()

    def execute(self, sql: str, params: Iterable[Any] = ()) -> int:
        with self._lock, self.conn:
            cur = self.conn.execute(sql, tuple(params))
            return cur.lastrowid or 0

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    # ---- settings --------------------------------------------------------------------------
    def get_settings(self) -> dict[str, str]:
        return {r["key"]: r["value"] for r in self.query("SELECT key, value FROM settings")}

    def set_setting(self, key: str, value: Any) -> None:
        self.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, "" if value is None else str(value)),
        )

    # ---- foods -----------------------------------------------------------------------------
    @staticmethod
    def _row_to_food(r: sqlite3.Row) -> Food:
        return Food(
            id=r["id"], name=r["name"], source=r["source"], kcal=r["kcal"], protein=r["protein"],
            carbs=r["carbs"], fat=r["fat"], category=r["category"], fdc_id=r["fdc_id"],
            fiber=r["fiber"], sugar=r["sugar"], sodium=r["sodium"],
            source_code=r["source_code"], brand=r["brand"],
        )

    def food_count(self) -> int:
        return self.query("SELECT COUNT(*) AS n FROM foods")[0]["n"]

    def get_food(self, food_id: int) -> Food | None:
        rows = self.query("SELECT * FROM foods WHERE id = ?", (food_id,))
        return self._row_to_food(rows[0]) if rows else None

    def search_foods(self, text: str, limit: int = 40, source: str | None = None,
                     preferred_source: str | None = None) -> list[Food]:
        """Every word must appear in the name (or brand). Ranking: favorites, frequently used,
        the user's own foods/recipes, the preferred source, names starting with the first word,
        then shorter (more generic) names."""
        words = [w for w in text.lower().replace(",", " ").split() if w]
        if not words:
            return []
        where = " AND ".join("LOWER(f.name || ' ' || COALESCE(f.brand, '')) LIKE ?" for _ in words)
        params: list[Any] = [f"%{w}%" for w in words]
        if source:
            where += " AND f.source = ?"
            params.append(source)
        elif disabled := sorted(self.disabled_sources()):
            where += f" AND f.source NOT IN ({','.join('?' for _ in disabled)})"
            params += disabled
        sql = f"""
            SELECT f.*,
                   (fav.food_id IS NOT NULL) AS is_fav,
                   (SELECT COUNT(*) FROM log_entries l WHERE l.food_id = f.id) AS uses,
                   (f.source IN (?, ?)) AS own,
                   (f.source = ?) AS preferred,
                   (LOWER(f.name) LIKE ?) AS starts
            FROM foods f
            LEFT JOIN favorites fav ON fav.food_id = f.id
            WHERE {where}
            ORDER BY is_fav DESC, uses DESC, own DESC, preferred DESC, starts DESC, LENGTH(f.name) ASC
            LIMIT ?
        """
        rows = self.query(sql, [SOURCE_LABEL, SOURCE_RECIPE, preferred_source or "", f"{words[0]}%",
                                *params, limit])
        return [self._row_to_food(r) for r in rows]

    def foods_by_ids(self, ids: Iterable[int]) -> list[Food]:
        ids = list(ids)
        if not ids:
            return []
        rows = self.query(f"SELECT * FROM foods WHERE id IN ({','.join('?' for _ in ids)})", ids)
        by_id = {r["id"]: self._row_to_food(r) for r in rows}
        return [by_id[i] for i in ids if i in by_id]

    def own_foods(self, source: str) -> list[Food]:
        """User-created foods: SOURCE_LABEL or SOURCE_RECIPE."""
        return [self._row_to_food(r) for r in
                self.query("SELECT * FROM foods WHERE source = ? ORDER BY name COLLATE NOCASE", (source,))]

    def delete_food(self, food_id: int) -> None:
        """Only user-created foods may be deleted; log history keeps its snapshot."""
        self.execute("DELETE FROM foods WHERE id = ? AND source IN (?, ?)", (food_id, SOURCE_LABEL, SOURCE_RECIPE))

    def save_label_food(self, food_id: int | None, name: str, brand: str | None, per100: dict[str, float | None],
                        serving_g: float | None) -> int:
        """Create/update a food typed in from a package label. Values are per 100 g."""
        vals = (name.strip(), (brand or "").strip() or None, per100["kcal"] or 0, per100["protein"] or 0,
                per100["carbs"] or 0, per100["fat"] or 0, per100.get("fiber"), per100.get("sugar"),
                per100.get("sodium"))
        with self._lock, self.conn:
            if food_id:
                self.conn.execute(
                    """UPDATE foods SET name=?, brand=?, kcal=?, protein=?, carbs=?, fat=?, fiber=?, sugar=?, sodium=?
                       WHERE id=? AND source=?""", (*vals, food_id, SOURCE_LABEL))
            else:
                food_id = self.conn.execute(
                    """INSERT INTO foods(name, brand, kcal, protein, carbs, fat, fiber, sugar, sodium, source, category)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'My foods')""", (*vals, SOURCE_LABEL)).lastrowid
            self.conn.execute("DELETE FROM portions WHERE food_id = ?", (food_id,))
            if serving_g:
                self.conn.execute("INSERT INTO portions(food_id, label, grams) VALUES (?, '1 serving', ?)",
                                  (food_id, serving_g))
        return food_id

    # ---- recipes ---------------------------------------------------------------------------
    def save_recipe(self, food_id: int | None, name: str, servings: float, cooked_grams: float | None,
                    items: list[tuple[Food, float]], notes: str = "") -> int:
        """Recipe values are computed from its (official) ingredients and stored per 100 g of the
        finished dish, so a recipe behaves like any other food in search and logging."""
        if not items:
            raise ValueError("A recipe needs at least one ingredient.")
        raw_total = sum(g for _, g in items)
        total_g = cooked_grams or raw_total
        if total_g <= 0 or servings <= 0:
            raise ValueError("Weights and servings must be positive.")
        sums = {k: 0.0 for k in ("kcal", "protein", "carbs", "fat", "fiber", "sugar", "sodium")}
        for f, g in items:
            for k in sums:
                v = getattr(f, k)
                sums[k] += (v or 0) * g / 100
        per100 = {k: v * 100 / total_g for k, v in sums.items()}
        with self._lock, self.conn:
            values = (name.strip(), per100["kcal"], per100["protein"], per100["carbs"], per100["fat"],
                      per100["fiber"], per100["sugar"], per100["sodium"])
            if food_id:
                self.conn.execute(
                    """UPDATE foods SET name=?, kcal=?, protein=?, carbs=?, fat=?, fiber=?, sugar=?, sodium=?
                       WHERE id=? AND source=?""", (*values, food_id, SOURCE_RECIPE))
                recipe_id = self.conn.execute("SELECT id FROM recipes WHERE food_id=?", (food_id,)).fetchone()[0]
                self.conn.execute("UPDATE recipes SET servings=?, cooked_grams=?, notes=? WHERE id=?",
                                  (servings, cooked_grams, notes, recipe_id))
                self.conn.execute("DELETE FROM recipe_items WHERE recipe_id=?", (recipe_id,))
            else:
                food_id = self.conn.execute(
                    """INSERT INTO foods(name, kcal, protein, carbs, fat, fiber, sugar, sodium, source, category)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'My recipes')""", (*values, SOURCE_RECIPE)).lastrowid
                recipe_id = self.conn.execute(
                    "INSERT INTO recipes(food_id, servings, cooked_grams, notes) VALUES (?, ?, ?, ?)",
                    (food_id, servings, cooked_grams, notes)).lastrowid
            self.conn.executemany(
                "INSERT INTO recipe_items(recipe_id, food_id, food_name, grams) VALUES (?, ?, ?, ?)",
                [(recipe_id, f.id, f.display_name, g) for f, g in items])
            self.conn.execute("DELETE FROM portions WHERE food_id = ?", (food_id,))
            self.conn.execute("INSERT INTO portions(food_id, label, grams) VALUES (?, ?, ?)",
                              (food_id, "1 serving", total_g / servings))
            self.conn.execute("INSERT INTO portions(food_id, label, grams) VALUES (?, ?, ?)",
                              (food_id, "whole recipe", total_g))
        return food_id

    def get_recipe(self, food_id: int) -> dict | None:
        r = self.query("SELECT * FROM recipes WHERE food_id = ?", (food_id,))
        if not r:
            return None
        items = self.query("SELECT food_id, food_name, grams FROM recipe_items WHERE recipe_id = ? ORDER BY id",
                           (r[0]["id"],))
        foods = {f.id: f for f in self.foods_by_ids([i["food_id"] for i in items if i["food_id"]])}
        return {
            "servings": r[0]["servings"], "cooked_grams": r[0]["cooked_grams"], "notes": r[0]["notes"] or "",
            "items": [(foods.get(i["food_id"]), i["food_name"], i["grams"]) for i in items],
        }

    def recent_foods(self, limit: int = 15) -> list[Food]:
        rows = self.query(
            """SELECT f.* FROM foods f
               JOIN (SELECT food_id, MAX(created_at) AS last FROM log_entries
                     WHERE food_id IS NOT NULL GROUP BY food_id) r ON r.food_id = f.id
               ORDER BY r.last DESC LIMIT ?""",
            (limit,),
        )
        return [self._row_to_food(r) for r in rows]

    def favorite_foods(self) -> list[Food]:
        rows = self.query(
            "SELECT f.* FROM foods f JOIN favorites fav ON fav.food_id = f.id ORDER BY f.name"
        )
        return [self._row_to_food(r) for r in rows]

    def is_favorite(self, food_id: int) -> bool:
        return bool(self.query("SELECT 1 FROM favorites WHERE food_id = ?", (food_id,)))

    def toggle_favorite(self, food_id: int) -> bool:
        if self.is_favorite(food_id):
            self.execute("DELETE FROM favorites WHERE food_id = ?", (food_id,))
            return False
        self.execute("INSERT INTO favorites(food_id) VALUES (?)", (food_id,))
        return True

    def portions_for(self, food_id: int) -> list[tuple[str, float]]:
        rows = self.query(
            "SELECT label, grams FROM portions WHERE food_id = ? ORDER BY grams", (food_id,)
        )
        return [(r["label"], r["grams"]) for r in rows]

    # ---- food sources (on/off) -----------------------------------------------------------
    def disabled_sources(self) -> set[str]:
        """Source labels the user switched off - excluded from food search."""
        raw = self.get_settings().get("disabled_sources") or "[]"
        try:
            return set(json.loads(raw))
        except ValueError:
            return set()

    def set_source_enabled(self, label: str, enabled: bool) -> None:
        off = self.disabled_sources()
        (off.discard if enabled else off.add)(label)
        self.set_setting("disabled_sources", json.dumps(sorted(off)))

    def delete_source(self, label: str) -> int:
        """Delete every food of one source (user imports). Log rows keep their snapshot values."""
        with self._lock, self.conn:
            n = self.conn.execute("DELETE FROM foods WHERE source = ?", (label,)).rowcount
        self.set_source_enabled(label, True)
        return n

    def foods_by_source(self) -> list[tuple[str, int]]:
        rows = self.query("SELECT source, COUNT(*) AS n FROM foods GROUP BY source ORDER BY n DESC")
        return [(r["source"], r["n"]) for r in rows]

    # ---- daily log -------------------------------------------------------------------------
    def add_entry(self, day: date | str, meal: str, food: Food, grams: float, via_ai: bool = False) -> int:
        if meal not in MEAL_KEYS:
            raise ValueError(f"unknown meal {meal!r}")
        v = food.scaled(grams)
        return self.execute(
            """INSERT INTO log_entries(day, meal, food_id, food_name, grams, kcal, protein, carbs, fat,
                                       via_ai, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (_iso(day), meal, food.id, food.name, grams, v["kcal"], v["protein"], v["carbs"],
             v["fat"], int(via_ai), datetime.now().isoformat(timespec="seconds")),
        )

    def update_entry_grams(self, entry_id: int, grams: float) -> None:
        row = self.query("SELECT * FROM log_entries WHERE id = ?", (entry_id,))
        if not row or row[0]["grams"] <= 0:
            return
        f = grams / row[0]["grams"]
        self.execute(
            """UPDATE log_entries SET grams = ?, kcal = kcal * ?, protein = protein * ?,
                      carbs = carbs * ?, fat = fat * ? WHERE id = ?""",
            (grams, f, f, f, f, entry_id),
        )

    def delete_entry(self, entry_id: int) -> None:
        self.execute("DELETE FROM log_entries WHERE id = ?", (entry_id,))

    def entries_for_day(self, day: date | str) -> list[sqlite3.Row]:
        return self.query(
            "SELECT * FROM log_entries WHERE day = ? ORDER BY created_at, id", (_iso(day),)
        )

    def copy_meal(self, from_day: date | str, to_day: date | str, meal: str) -> int:
        with self._lock, self.conn:
            cur = self.conn.execute(
                """INSERT INTO log_entries(day, meal, food_id, food_name, grams, kcal, protein, carbs,
                                           fat, via_ai, created_at)
                   SELECT ?, meal, food_id, food_name, grams, kcal, protein, carbs, fat, 0, ?
                   FROM log_entries WHERE day = ? AND meal = ?""",
                (_iso(to_day), datetime.now().isoformat(timespec="seconds"), _iso(from_day), meal),
            )
            return cur.rowcount

    def copy_day(self, from_day: date | str, to_day: date | str) -> int:
        """Copy all meal entries from `from_day` to `to_day`."""
        with self._lock, self.conn:
            cur = self.conn.execute(
                """INSERT INTO log_entries(day, meal, food_id, food_name, grams, kcal, protein, carbs,
                                           fat, via_ai, created_at)
                   SELECT ?, meal, food_id, food_name, grams, kcal, protein, carbs, fat, 0, ?
                   FROM log_entries WHERE day = ?""",
                (_iso(to_day), datetime.now().isoformat(timespec="seconds"), _iso(from_day)),
            )
            return cur.rowcount

    def daily_totals(self, start: date | str, end: date | str) -> dict[str, dict[str, float]]:
        """{iso_day: {kcal, protein, carbs, fat, entries}} for days with at least one entry."""
        rows = self.query(
            """SELECT day, SUM(kcal) AS kcal, SUM(protein) AS protein, SUM(carbs) AS carbs,
                      SUM(fat) AS fat, COUNT(*) AS entries
               FROM log_entries WHERE day BETWEEN ? AND ? GROUP BY day""",
            (_iso(start), _iso(end)),
        )
        return {r["day"]: dict(r) for r in rows}

    # ---- exercise --------------------------------------------------------------------------
    def add_exercise(self, day: date | str, activity_key: str, name: str, detail: str, minutes: float,
                     met: float, weight_kg: float, kcal: float, net_kcal: float, in_budget: bool) -> int:
        return self.execute(
            """INSERT INTO exercise_log(day, activity_key, name, detail, minutes, met, weight_kg, kcal, net_kcal,
                                        in_budget, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (_iso(day), activity_key, name, detail, minutes, met, weight_kg, kcal, net_kcal, int(in_budget),
             datetime.now().isoformat(timespec="seconds")))

    def exercises_for_day(self, day: date | str) -> list[sqlite3.Row]:
        return self.query("SELECT * FROM exercise_log WHERE day = ? ORDER BY id", (_iso(day),))

    def exercise_range(self, start: date | str, end: date | str) -> list[sqlite3.Row]:
        return self.query("SELECT * FROM exercise_log WHERE day BETWEEN ? AND ? ORDER BY day DESC, id DESC",
                          (_iso(start), _iso(end)))

    def delete_exercise(self, exercise_id: int) -> None:
        self.execute("DELETE FROM exercise_log WHERE id = ?", (exercise_id,))

    def set_exercise_in_budget(self, exercise_id: int, in_budget: bool) -> None:
        self.execute("UPDATE exercise_log SET in_budget = ? WHERE id = ?", (int(in_budget), exercise_id))

    def exercise_totals(self, start: date | str, end: date | str) -> dict[str, dict]:
        """{iso_day: {kcal, minutes, count}} of all logged workouts."""
        rows = self.query("""SELECT day, SUM(kcal) AS kcal, SUM(minutes) AS minutes, COUNT(*) AS count
                             FROM exercise_log WHERE day BETWEEN ? AND ? GROUP BY day""", (_iso(start), _iso(end)))
        return {r["day"]: dict(r) for r in rows}

    def exercise_credit(self, start: date | str, end: date | str) -> dict[str, float]:
        """{iso_day: net kcal} of workouts marked 'counts toward my budget' - added to that day's target."""
        rows = self.query("""SELECT day, SUM(net_kcal) AS kcal FROM exercise_log
                             WHERE in_budget = 1 AND day BETWEEN ? AND ? GROUP BY day""", (_iso(start), _iso(end)))
        return {r["day"]: r["kcal"] for r in rows}

    # ---- saved meals -------------------------------------------------------------------------
    def save_meal(self, name: str, entries) -> int:
        """Store log entries (rows of log_entries) as a reusable meal."""
        with self._lock, self.conn:
            mid = self.conn.execute("INSERT INTO saved_meals(name, created_at) VALUES (?, ?)",
                                    (name, datetime.now().isoformat(timespec="seconds"))).lastrowid
            self.conn.executemany(
                "INSERT INTO saved_meal_items(meal_id, food_id, food_name, grams, kcal) VALUES (?, ?, ?, ?, ?)",
                [(mid, e["food_id"], e["food_name"], e["grams"], e["kcal"]) for e in entries])
        return mid

    def saved_meals(self) -> list[dict]:
        meals = [dict(r) for r in self.query("SELECT * FROM saved_meals ORDER BY name COLLATE NOCASE")]
        items = self.query("SELECT * FROM saved_meal_items ORDER BY id")
        for m in meals:
            m["items"] = [dict(i) for i in items if i["meal_id"] == m["id"]]
            m["kcal"] = sum(i["kcal"] for i in m["items"])
        return meals

    def delete_saved_meal(self, meal_id: int) -> None:
        self.execute("DELETE FROM saved_meals WHERE id = ?", (meal_id,))

    def log_saved_meal(self, meal_id: int, day: date | str, meal: str) -> int:
        """Add every item of a saved meal to the log (values recomputed from the food when it still exists)."""
        items = self.query("SELECT * FROM saved_meal_items WHERE meal_id = ? ORDER BY id", (meal_id,))
        foods = {f.id: f for f in self.foods_by_ids([i["food_id"] for i in items if i["food_id"]])}
        n = 0
        for i in items:
            f = foods.get(i["food_id"]) if i["food_id"] else None
            if f is not None and i["grams"] > 0:
                self.add_entry(day, meal, f, i["grams"])
            else:
                label = i["food_name"].removeprefix(QUICK_ADD_NAME).lstrip(": ")
                self.add_quick(day, meal, i["kcal"], label=label)
            n += 1
        return n

    # ---- lifting sets ------------------------------------------------------------------------
    def save_sets(self, day: date | str, exercise_key: str, sets: list[tuple[float, int]]) -> None:
        """Replace that day's sets of one exercise with (weight_kg, reps) pairs."""
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM workout_sets WHERE day = ? AND exercise_key = ?", (_iso(day), exercise_key))
            self.conn.executemany(
                "INSERT INTO workout_sets(day, exercise_key, set_no, weight_kg, reps, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                [(_iso(day), exercise_key, i, w, r, now) for i, (w, r) in enumerate(sets, 1) if r > 0])

    def sets_for(self, exercise_key: str, day: date | str | None = None) -> list[sqlite3.Row]:
        if day is not None:
            return self.query("SELECT * FROM workout_sets WHERE exercise_key = ? AND day = ? ORDER BY set_no",
                              (exercise_key, _iso(day)))
        return self.query("SELECT * FROM workout_sets WHERE exercise_key = ? ORDER BY day, set_no", (exercise_key,))

    def sets_for_day(self, day: date | str) -> list[sqlite3.Row]:
        return self.query("SELECT * FROM workout_sets WHERE day = ? ORDER BY id", (_iso(day),))

    def last_session(self, exercise_key: str, before: date | str | None = None) -> tuple[str | None, list]:
        """(day, sets) of the most recent session of an exercise (optionally strictly before a day)."""
        sql = "SELECT MAX(day) AS d FROM workout_sets WHERE exercise_key = ?"
        params: list[Any] = [exercise_key]
        if before is not None:
            sql += " AND day < ?"
            params.append(_iso(before))
        d = self.query(sql, params)[0]["d"]
        return (d, list(self.sets_for(exercise_key, d))) if d else (None, [])

    def lifting_days(self, start: date | str, end: date | str) -> dict[str, int]:
        rows = self.query("SELECT day, COUNT(*) AS n FROM workout_sets WHERE day BETWEEN ? AND ? GROUP BY day",
                          (_iso(start), _iso(end)))
        return {r["day"]: r["n"] for r in rows}

    def trained_exercises(self) -> list[str]:
        return [r["exercise_key"] for r in self.query(
            "SELECT exercise_key, MAX(day) AS d FROM workout_sets GROUP BY exercise_key ORDER BY d DESC")]

    # ---- reminders ---------------------------------------------------------------------------
    def reminders(self) -> list[dict]:
        return [dict(r) for r in self.query("SELECT * FROM reminders ORDER BY time, id")]

    def save_reminder(self, rid: int | None, title: str, time: str, days: str, enabled: bool) -> int:
        if rid:
            self.execute("UPDATE reminders SET title = ?, time = ?, days = ?, enabled = ? WHERE id = ?",
                         (title, time, days, int(enabled), rid))
            return rid
        return self.execute("INSERT INTO reminders(title, time, days, enabled) VALUES (?, ?, ?, ?)",
                            (title, time, days, int(enabled)))

    def delete_reminder(self, rid: int) -> None:
        self.execute("DELETE FROM reminders WHERE id = ?", (rid,))

    # ---- water -----------------------------------------------------------------------------
    def get_water(self, day: date | str) -> int:
        rows = self.query("SELECT ml FROM water_log WHERE day = ?", (_iso(day),))
        return rows[0]["ml"] if rows else 0

    def add_water(self, day: date | str, ml: int) -> int:
        self.execute(
            "INSERT INTO water_log(day, ml) VALUES (?, MAX(0, ?)) "
            "ON CONFLICT(day) DO UPDATE SET ml = MAX(0, ml + ?)",
            (_iso(day), ml, ml),
        )
        return self.get_water(day)

    def water_range(self, start: date | str, end: date | str) -> dict[str, int]:
        rows = self.query(
            "SELECT day, ml FROM water_log WHERE day BETWEEN ? AND ?", (_iso(start), _iso(end))
        )
        return {r["day"]: r["ml"] for r in rows}

    # ---- weight ----------------------------------------------------------------------------
    def set_weight(self, day: date | str, kg: float) -> None:
        self.execute(
            "INSERT INTO weight_log(day, kg) VALUES (?, ?) "
            "ON CONFLICT(day) DO UPDATE SET kg = excluded.kg",
            (_iso(day), kg),
        )

    def delete_weight(self, day: date | str) -> None:
        self.execute("DELETE FROM weight_log WHERE day = ?", (_iso(day),))

    def weights(self, start: date | str | None = None, end: date | str | None = None) -> list[tuple[str, float]]:
        if start and end:
            rows = self.query(
                "SELECT day, kg FROM weight_log WHERE day BETWEEN ? AND ? ORDER BY day",
                (_iso(start), _iso(end)),
            )
        else:
            rows = self.query("SELECT day, kg FROM weight_log ORDER BY day")
        return [(r["day"], r["kg"]) for r in rows]

    # ---- quick add -------------------------------------------------------------------------
    def add_quick(self, day: date | str, meal: str, kcal: float, protein: float = 0, carbs: float = 0,
                  fat: float = 0, label: str = "") -> int:
        """Log calories without a food (e.g. a restaurant meal). grams = 0 marks a quick-add row."""
        if meal not in MEAL_KEYS:
            raise ValueError(f"unknown meal {meal!r}")
        name = f"{QUICK_ADD_NAME}: {label.strip()}" if label.strip() else QUICK_ADD_NAME
        return self.execute(
            """INSERT INTO log_entries(day, meal, food_id, food_name, grams, kcal, protein, carbs, fat, via_ai, created_at)
               VALUES (?, ?, NULL, ?, 0, ?, ?, ?, ?, 0, ?)""",
            (_iso(day), meal, name, kcal, protein, carbs, fat, datetime.now().isoformat(timespec="seconds")),
        )

    def update_quick(self, entry_id: int, kcal: float, protein: float, carbs: float, fat: float) -> None:
        self.execute("UPDATE log_entries SET kcal=?, protein=?, carbs=?, fat=? WHERE id=? AND grams = 0",
                     (kcal, protein, carbs, fat, entry_id))

    # ---- per-day targets -------------------------------------------------------------------
    def snapshot_target(self, day: date | str, kcal: float, protein: float, carbs: float, fat: float,
                        water_ml: int) -> None:
        """Remember the target that applies on `day` (called for today on startup and on goal changes)."""
        self.execute(
            """INSERT INTO daily_targets(day, kcal, protein, carbs, fat, water_ml) VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(day) DO UPDATE SET kcal=excluded.kcal, protein=excluded.protein,
                 carbs=excluded.carbs, fat=excluded.fat, water_ml=excluded.water_ml""",
            (_iso(day), kcal, protein, carbs, fat, water_ml),
        )

    def targets_for_range(self, start: date | str, end: date | str) -> dict[str, dict]:
        """{iso_day: target} for every day in [start, end] that is covered by a snapshot: each day uses
        the latest snapshot on or before it. Days before the first snapshot are absent."""
        start_s, end_s = _iso(start), _iso(end)
        rows = self.query(
            """SELECT * FROM daily_targets WHERE day BETWEEN ? AND ?
               UNION SELECT * FROM (SELECT * FROM daily_targets WHERE day < ? ORDER BY day DESC LIMIT 1)
               ORDER BY day""", (start_s, end_s, start_s))
        out: dict[str, dict] = {}
        if not rows:
            return out
        d, last = date.fromisoformat(start_s), date.fromisoformat(end_s)
        i, current = 0, None
        while d <= last:
            iso = d.isoformat()
            while i < len(rows) and rows[i]["day"] <= iso:
                current = dict(rows[i])
                i += 1
            if current:
                out[iso] = current
            d = date.fromordinal(d.toordinal() + 1)
        return out

    # ---- journal ---------------------------------------------------------------------------
    def get_journal(self, day: date | str) -> dict:
        rows = self.query("SELECT * FROM journal WHERE day = ?", (_iso(day),))
        return dict(rows[0]) if rows else {"day": _iso(day), "mood": None, "energy": None, "hunger": None,
                                           "sleep_h": None, "notes": ""}

    def save_journal(self, day: date | str, mood: int | None, energy: int | None, hunger: int | None,
                     sleep_h: float | None, notes: str) -> None:
        self.execute(
            """INSERT INTO journal(day, mood, energy, hunger, sleep_h, notes, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(day) DO UPDATE SET mood=excluded.mood, energy=excluded.energy, hunger=excluded.hunger,
                 sleep_h=excluded.sleep_h, notes=excluded.notes, updated_at=excluded.updated_at""",
            (_iso(day), mood, energy, hunger, sleep_h, notes, datetime.now().isoformat(timespec="seconds")),
        )

    def journal_range(self, start: date | str, end: date | str) -> dict[str, dict]:
        rows = self.query("SELECT * FROM journal WHERE day BETWEEN ? AND ?", (_iso(start), _iso(end)))
        return {r["day"]: dict(r) for r in rows}

    def add_photo(self, day: date | str, file: str, kind: str, caption: str = "") -> int:
        return self.execute(
            "INSERT INTO journal_photos(day, file, kind, caption, created_at) VALUES (?, ?, ?, ?, ?)",
            (_iso(day), file, kind, caption, datetime.now().isoformat(timespec="seconds")))

    def photos(self, day: date | str | None = None, kind: str | None = None) -> list[dict]:
        sql, params = "SELECT * FROM journal_photos WHERE 1=1", []
        if day:
            sql += " AND day = ?"; params.append(_iso(day))
        if kind:
            sql += " AND kind = ?"; params.append(kind)
        return [dict(r) for r in self.query(sql + " ORDER BY day, id", params)]

    def photo_counts(self, start: date | str, end: date | str) -> dict[str, int]:
        rows = self.query("SELECT day, COUNT(*) AS n FROM journal_photos WHERE day BETWEEN ? AND ? GROUP BY day",
                          (_iso(start), _iso(end)))
        return {r["day"]: r["n"] for r in rows}

    def delete_photo(self, photo_id: int) -> str | None:
        rows = self.query("SELECT file FROM journal_photos WHERE id = ?", (photo_id,))
        self.execute("DELETE FROM journal_photos WHERE id = ?", (photo_id,))
        return rows[0]["file"] if rows else None
