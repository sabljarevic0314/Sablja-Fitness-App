"""Saved meals, lifting sets + progress, reminders, bundled seed database, today's date picker."""
import sys
from datetime import date, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from calorie_app import reminders as rem, sources
from calorie_app.db import Database

TODAY = date.today()


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "app.db")
    d.execute("INSERT INTO foods(name, source, source_code, kcal, protein, carbs, fat) "
              "VALUES ('Oats', 'USDA SR Legacy', '1', 380, 13, 67, 7)")
    yield d
    d.close()


def _ctx(db, width=1400):
    from calorie_app.ui.common import AppContext
    page = MagicMock()
    page.width = width
    return AppContext(page, db, MagicMock())


# ---- saved meals -----------------------------------------------------------------------------
def test_saved_meals_roundtrip(db):
    oats = db.search_foods("oats")[0]
    db.add_entry(TODAY, "breakfast", oats, 80)
    db.add_quick(TODAY, "breakfast", 120, label="coffee")
    mid = db.save_meal("My usual breakfast", db.entries_for_day(TODAY))
    meal = db.saved_meals()[0]
    assert meal["name"] == "My usual breakfast" and len(meal["items"]) == 2
    assert meal["kcal"] == pytest.approx(380 * 0.8 + 120)
    tomorrow = TODAY + timedelta(days=1)
    assert db.log_saved_meal(mid, tomorrow, "lunch") == 2
    logged = db.entries_for_day(tomorrow)
    assert {e["meal"] for e in logged} == {"lunch"}
    assert sum(e["kcal"] for e in logged) == pytest.approx(meal["kcal"])
    assert any(e["food_name"] == "Quick add: coffee" for e in logged)
    db.delete_saved_meal(mid)
    assert db.saved_meals() == []


def test_today_saved_meal_dialogs(db):
    from calorie_app.ui.today import TodayView
    oats = db.search_foods("oats")[0]
    db.add_entry(TODAY, "breakfast", oats, 80)
    tv = TodayView(_ctx(db))
    tv._save_meal("breakfast", "Breakfast", db.entries_for_day(TODAY))
    db.save_meal("Saved one", db.entries_for_day(TODAY))
    tv._pick_saved("lunch")
    tv.refresh()


# ---- lifting sets ----------------------------------------------------------------------------
def test_sets_and_progress(db):
    from calorie_app.ui.sets import SetsPanel, default_sets, e1rm, progress_overview, summary
    assert e1rm(100, 1) == 100 and e1rm(100, 10) == pytest.approx(133.33, abs=0.01)
    assert default_sets("4 × 6-10") == (4, 10) and default_sets("3 × as many as possible") == (3, 10)
    d1, d2 = TODAY - timedelta(days=7), TODAY
    db.save_sets(d1, "bench_press", [(60, 8), (60, 8), (60, 7)])
    db.save_sets(d2, "bench_press", [(65, 8), (65, 8), (0, 0)])  # reps 0 = ignored
    assert [r["set_no"] for r in db.sets_for("bench_press", d2)] == [1, 2]
    day, rows = db.last_session("bench_press", before=d2)
    assert day == d1.isoformat() and len(rows) == 3
    assert summary(rows, False) == "60×8, 60×8, 60×7 kg"
    assert summary(db.sets_for("bench_press", d2), False) == "2 × 8 @ 65 kg"
    ctx = _ctx(db)
    panel = SetsPanel(ctx, __import__("calorie_app.lifting", fromlist=["BY_KEY"]).BY_KEY["bench_press"], "3 × 8")
    assert [(w, r) for w, r in panel.values()] == [(65, 8), (65, 8)]  # prefilled from today's sets
    panel._add_row_ui()
    panel._save()
    assert len(db.sets_for("bench_press", d2)) == 3
    rows = progress_overview(ctx, lambda ex: None)
    assert rows and "+" in rows[0].trailing.value


def test_weights_view_with_sets(db):
    from calorie_app.lifting import BY_KEY
    from calorie_app.ui.lifting import WeightsView, open_exercise
    db.save_sets(TODAY, "back_squat", [(80, 5)] * 3)
    ctx = _ctx(db)
    w = WeightsView(ctx)
    w.refresh()
    open_exercise(ctx, BY_KEY["back_squat"], "4 × 5-8", w._saved)


# ---- reminders -------------------------------------------------------------------------------
def test_reminder_schedule(db):
    assert rem.valid_time("8:5") == "08:05" and rem.valid_time("0830") == "08:30" and rem.valid_time("25:00") is None
    assert rem.days_text("01234") == "weekdays" and rem.days_text("06") == "Mon, Sun"
    rid = db.save_reminder(None, "Log lunch", "13:00", "0123456", True)
    monday = datetime(2026, 11, 23, 13, 1)                       # a Monday
    due = rem.due(db.reminders(), monday, set())
    assert [r["id"] for r in due] == [rid]
    assert rem.due(db.reminders(), monday, {(rid, "2026-11-23")}) == []      # once per day
    assert rem.due(db.reminders(), datetime(2026, 11, 23, 13, 5), set()) == []  # missed by > 2 min
    db.save_reminder(rid, "Log lunch", "13:00", "56", True)                  # weekends only
    assert rem.due(db.reminders(), monday, set()) == []
    db.save_reminder(rid, "Log lunch", "13:00", "0", False)                  # disabled
    assert rem.due(db.reminders(), monday, set()) == []
    db.delete_reminder(rid)
    assert db.reminders() == []


def test_reminder_settings_card(db, monkeypatch):
    from calorie_app.ui.settings import SettingsView
    monkeypatch.setattr(rem, "notify", lambda *a: True)
    db.save_reminder(None, "Drink water", "11:00", "0123456", True)
    sv = SettingsView(_ctx(db))
    sv.refresh()
    sv._edit_reminder(None)
    sv._edit_reminder(db.reminders()[0])


# ---- seed database ---------------------------------------------------------------------------
def test_load_seed(tmp_path, monkeypatch):
    seed = Database(tmp_path / "seed.db")
    seed.execute("INSERT INTO foods(name, source, source_code, kcal, protein, carbs, fat) "
                 "VALUES ('Banana, raw', 'USDA SR Legacy', '9040', 89, 1.1, 22.8, 0.3)")
    fid = seed.search_foods("banana")[0].id
    seed.execute("INSERT INTO portions(food_id, label, grams) VALUES (?, '1 medium', 118)", (fid,))
    seed.close()
    db = Database(tmp_path / "app.db")
    assert sources.load_seed(db, tmp_path / "seed.db", lambda m: None) == 1
    f = db.search_foods("banana")[0]
    assert f.source == "USDA SR Legacy" and db.query("SELECT grams FROM portions WHERE food_id = ?", (f.id,))[0][0] == 118
    assert all(s.redistributable for s in sources.SOURCES if s.key in ("usda_sr", "cnf", "ciqual", "taiwan"))
    assert all(s.redistributable for s in sources.SOURCES)  # no non-commercial licences (the app is sold)
    assert not set(sources.REMOVED_SOURCES) & set(sources.BY_KEY)
    db.close()


def test_today_date_picker(db):
    from calorie_app.ui.common import pick_date
    from calorie_app.ui.today import TodayView
    ctx = _ctx(db)
    tv = TodayView(ctx)
    picked = []
    pick_date(ctx, TODAY, picked.append)
    dlg = ctx.page.show_dialog.call_args[0][0]
    dlg.on_change(MagicMock(control=MagicMock(value=datetime(2026, 1, 5))))
    assert picked == [date(2026, 1, 5)]
    tv.go_to(date(2026, 1, 5))
    assert tv.today_btn.visible


# ---- reset progress --------------------------------------------------------------------------
def test_reset_progress(db, tmp_path, monkeypatch):
    import zipfile
    from calorie_app import data_io
    photos = tmp_path / "photos"
    (photos / "2026-11").mkdir(parents=True)
    (photos / "2026-11" / "a.jpg").write_bytes(b"jpg")
    monkeypatch.setattr(data_io, "PHOTOS_DIR", photos)
    day = TODAY.isoformat()
    db.execute("INSERT INTO log_entries(day, meal, food_id, food_name, grams, kcal, protein, carbs, fat, created_at) "
               "VALUES (?, 'breakfast', 1, 'Oats', 50, 190, 6, 33, 3, ?)", (day, day))
    db.execute("INSERT INTO weight_log(day, kg) VALUES (?, 80)", (day,))
    db.execute("INSERT INTO workout_sets(day, exercise_key, set_no, weight_kg, reps, created_at) "
               "VALUES (?, 'bench_press', 1, 60, 8, ?)", (day, day))
    db.execute("INSERT INTO favorites(food_id) VALUES (1)")
    db.set_setting("age", "41")
    db.set_setting("onboarded", "1")
    db.set_setting("window_mode", "mini")

    backup = data_io.reset_progress(db, backup_dir=tmp_path / "backups")
    assert backup.exists() and "photos/2026-11/a.jpg" in zipfile.ZipFile(backup).namelist()
    for table in data_io.PROGRESS_TABLES:
        assert db.query(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"] == 0
    assert not photos.exists()
    assert db.query("SELECT COUNT(*) AS n FROM favorites")[0]["n"] == 1  # foods/favorites kept
    s = db.get_settings()
    assert s["age"] == "41" and s["onboarded"] == "1" and s["window_mode"] == "mini"

    data_io.reset_progress(db, include_profile=True, backup_dir=tmp_path / "backups")
    s = db.get_settings()
    assert s["age"] == "30" and s["onboarded"] == "0" and s["window_mode"] == "mini"

    data_io.restore(db, backup)  # the automatic backup brings everything back
    assert db.query("SELECT COUNT(*) AS n FROM log_entries")[0]["n"] == 1


def test_reset_dialog_builds(db):
    from calorie_app.ui.settings import SettingsView
    ctx = _ctx(db)
    sv = SettingsView(ctx)
    sv._ask_reset()
    assert ctx.page.show_dialog.called


def test_purge_removed_fao_sources(db, tmp_path, monkeypatch):
    """Older versions downloaded the FAO tables (non-commercial); they are removed on start, history stays."""
    monkeypatch.setattr(sources, "RAW_DIR", tmp_path / "raw")
    (tmp_path / "raw" / "wafct").mkdir(parents=True)
    db.execute("INSERT INTO foods(name, source, source_code, kcal, protein, carbs, fat) "
               "VALUES ('Fufu', 'FAO/INFOODS West Africa', 'x1', 150, 1, 35, 0.2)")
    fufu = db.search_foods("fufu", 1)[0]
    db.add_entry(TODAY, "lunch", fufu, 200)
    db.set_source_enabled("FAO/INFOODS West Africa", False)
    before = db.food_count()
    assert sources.purge_removed_sources(db) == 1
    assert db.food_count() == before - 1 and not db.search_foods("fufu", 1)
    assert "FAO/INFOODS West Africa" not in db.disabled_sources()
    assert db.query("SELECT kcal FROM log_entries WHERE food_id IS NULL")[0][0] == 300  # snapshot kept
    assert not (tmp_path / "raw" / "wafct").exists()
    assert sources.purge_removed_sources(db) == 0


def test_sync_seed_adds_new_databases_on_upgrade(db, tmp_path):
    """An update ships new databases in the seed: existing installs get them from it (not by downloading)."""
    seed = Database(tmp_path / "seed.db")
    seed.execute("INSERT INTO foods(name, source, source_code, kcal, protein, carbs, fat) "
                 "VALUES ('Oats', 'USDA SR Legacy', '1', 380, 13, 67, 7)")
    seed.execute("INSERT INTO foods(name, source, source_code, kcal, protein, carbs, fat) "
                 "VALUES ('Rye roll', 'BLS (Germany)', 'B1', 250, 8, 45, 2)")
    rid = seed.search_foods("rye roll")[0].id
    seed.execute("INSERT INTO portions(food_id, label, grams) VALUES (?, '1 roll', 60)", (rid,))
    seed.close()
    assert sources.sync_seed(db, tmp_path / "seed.db") == ["BLS (Germany)"]
    roll = db.search_foods("rye roll")[0]
    assert roll.source == "BLS (Germany)" and db.portions_for(roll.id) == [("1 roll", 60)]
    assert db.food_count() == 2  # oats not duplicated
    assert sources.sync_seed(db, tmp_path / "seed.db") == []
    assert len(db.portions_for(roll.id)) == 1


@pytest.mark.skipif(sys.platform != "win32", reason="uses icacls to deny file creation")
def test_seed_readable_from_write_protected_folder(db, tmp_path):
    """v1.1.0 crashed on start when installed to C:/Program Files: the WAL-mode seed couldn't be opened where
    SQLite may not create its -shm file. The seed must be read from a temporary copy."""
    import getpass
    import subprocess

    folder = tmp_path / "Program Files"
    folder.mkdir()
    seed = Database(folder / "seed.db")  # Database() switches to WAL, like the shipped v1.1.0 seed
    seed.execute("INSERT INTO foods(name, source, source_code, kcal, protein, carbs, fat) "
                 "VALUES ('Rye roll', 'BLS (Germany)', 'B1', 250, 8, 45, 2)")
    seed.close()
    user = getpass.getuser()
    subprocess.run(["icacls", str(folder), "/deny", f"{user}:(WD,AD)"], check=True, capture_output=True)
    try:
        assert sources.sync_seed(db, folder / "seed.db") == ["BLS (Germany)"]
        fresh = Database(tmp_path / "fresh.db")
        assert sources.load_seed(fresh, folder / "seed.db", lambda m: None) == 1
        fresh.close()
    finally:
        subprocess.run(["icacls", str(folder), "/remove:d", user], capture_output=True)


def test_bootstrap_from_seed(tmp_path):
    from calorie_app.db import bootstrap_from_seed

    seed_path = tmp_path / "seed.db"
    seed = Database(seed_path)
    seed.execute("INSERT INTO foods(name, source, source_code, kcal, protein, carbs, fat) "
                 "VALUES ('Oats', 'USDA SR Legacy', 'U1', 389, 17, 66, 7)")
    seed.close()
    # Clean rollback-journal seed like tools/build_seed.py produces
    import sqlite3
    con = sqlite3.connect(seed_path)
    con.execute("PRAGMA journal_mode = DELETE")
    con.close()

    target = tmp_path / "user" / "app.db"
    assert bootstrap_from_seed(target, seed_path) is True
    app_db = Database(target)
    assert app_db.food_count() == 1
    assert app_db.search_foods("Oats")[0].name == "Oats"
    # Existing DB must never be overwritten
    assert bootstrap_from_seed(target, seed_path) is False
    app_db.close()
