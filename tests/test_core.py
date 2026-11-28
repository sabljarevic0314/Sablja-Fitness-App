"""Core tests: nutrition math, DB (incl. migration), custom foods, journal, import/export, views."""
import json
import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from calorie_app import data_io, nutrition, units
from calorie_app.db import SOURCE_LABEL, SOURCE_RECIPE, Database

ROOT = Path(__file__).resolve().parent.parent
TODAY = date.today()


def _seed(d: Database) -> None:
    rows = [("1", "Egg, whole, raw, fresh", 143, 12.6, 0.7, 9.5), ("2", "Bananas, raw", 89, 1.1, 22.8, 0.3),
            ("3", "Rice, white, cooked", 130, 2.7, 28.2, 0.3), ("4", "Chicken breast, roasted", 165, 31, 0, 3.6)]
    for code, name, kcal, p, c, f in rows:
        d.execute("INSERT INTO foods(fdc_id, source_code, name, source, kcal, protein, carbs, fat) "
                  "VALUES (?, ?, ?, 'USDA SR Legacy', ?, ?, ?, ?)", (int(code), code, name, kcal, p, c, f))
    egg = d.search_foods("egg", 1)[0]
    d.execute("INSERT INTO portions(food_id, label, grams) VALUES (?, '1 large', 50)", (egg.id,))


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(data_io, "PHOTOS_DIR", tmp_path / "photos")
    d = Database(tmp_path / "app.db")
    _seed(d)
    yield d
    d.close()


# ---- nutrition / units ------------------------------------------------------------------
def test_bmr_and_targets():
    assert nutrition.bmr_mifflin("male", 80, 180, 30) == pytest.approx(1780)
    t = nutrition.compute_targets({"sex": "male", "weight_kg": "80", "height_cm": "180", "age": "30",
                                   "activity": "1.2", "rate_kg_per_week": "-0.5", "protein_pct": "30",
                                   "carbs_pct": "40", "fat_pct": "30", "water_goal_ml": "2500"})
    assert t.kcal == round(1780 * 1.2 - 550)
    low = nutrition.compute_targets({"sex": "female", "weight_kg": "45", "height_cm": "150", "age": "60",
                                     "activity": "1.2", "rate_kg_per_week": "-1"})
    assert low.kcal == 1200 and low.floored


def test_classify_day_diverging():
    yday = TODAY - timedelta(days=1)
    c = lambda kcal, entries=3, d=yday: nutrition.classify_day(kcal, 2000, entries, d)  # noqa: E731
    assert c(2100) == "on" and c(1850) == "on"
    assert c(2300) == "over" and c(2500) == "very_over"
    assert c(1700) == "under" and c(1300) == "very_under"
    assert c(0, entries=0) == "none"
    assert c(500, d=TODAY) == "today"            # never rated while in progress
    assert c(0, entries=0, d=TODAY + timedelta(days=1)) == "future"


def test_lifestyle_activity_and_units():
    assert nutrition.activity_from_lifestyle("desk", 0, 3000) == 1.2
    assert nutrition.activity_from_lifestyle("desk", 3, 9000) == 1.375
    assert nutrition.activity_from_lifestyle("physical", 6, 13000) in (1.725, 1.9)
    assert units.weight_input_to_kg(14, "st", 0) == pytest.approx(88.9, abs=0.1)
    assert units.kg_to_display(88.9, "st").startswith("14 st")
    assert units.ft_in_to_cm(5, 11) == pytest.approx(180.3, abs=0.1)
    assert units.cm_to_ft_in(180.34) == (5, 11.0)


def test_trend():
    start = date(2026, 1, 1)
    w = [((start + timedelta(days=i)).isoformat(), 90 - i * 0.1) for i in range(60)]
    tr = nutrition.weight_trend(w)
    assert tr[-1][2] > w[-1][1]
    assert -0.8 < nutrition.weekly_rate(tr) < -0.5


# ---- database ---------------------------------------------------------------------------
def test_migration_from_v1(tmp_path):
    """A database created by app v0.1 (no user_version, no new tables) upgrades in place."""
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.executescript("""CREATE TABLE foods (id INTEGER PRIMARY KEY, fdc_id INTEGER UNIQUE, name TEXT NOT NULL,
        category TEXT, source TEXT NOT NULL, kcal REAL NOT NULL DEFAULT 0, protein REAL NOT NULL DEFAULT 0,
        carbs REAL NOT NULL DEFAULT 0, fat REAL NOT NULL DEFAULT 0, fiber REAL, sugar REAL, sodium REAL);
        INSERT INTO foods(fdc_id, name, source, kcal) VALUES (42, 'Old food', 'USDA SR Legacy', 100);""")
    con.close()
    d = Database(path)
    assert d.query("PRAGMA user_version")[0][0] == 4
    f = d.search_foods("old", 1)[0]
    assert f.source_code == "42"
    d.close()
    assert Database(path).query("PRAGMA user_version")[0][0] == 4  # idempotent


def test_log_water_weight_quickadd(db):
    egg = db.search_foods("egg whole raw", 1)[0]
    eid = db.add_entry(TODAY, "breakfast", egg, 100)
    db.update_entry_grams(eid, 50)
    assert db.entries_for_day(TODAY)[0]["kcal"] == pytest.approx(egg.kcal / 2)
    assert db.copy_meal(TODAY, TODAY + timedelta(days=1), "breakfast") == 1
    assert db.add_water(TODAY, 250) == 250 and db.add_water(TODAY, -1000) == 0
    qid = db.add_quick(TODAY, "lunch", 650, 30, 60, 25, "Restaurant")
    db.update_quick(qid, 700, 30, 60, 25)
    q = [e for e in db.entries_for_day(TODAY) if e["id"] == qid][0]
    assert q["kcal"] == 700 and q["grams"] == 0 and q["food_name"] == "Quick add: Restaurant"
    with pytest.raises(ValueError):
        db.add_entry(TODAY, "brunch", egg, 10)


def test_targets_snapshots(db):
    db.snapshot_target(TODAY - timedelta(days=10), 2000, 150, 200, 60, 2500)
    db.snapshot_target(TODAY - timedelta(days=3), 1800, 140, 180, 55, 2500)
    r = db.targets_for_range(TODAY - timedelta(days=12), TODAY)
    assert (TODAY - timedelta(days=11)).isoformat() not in r          # before the first snapshot
    assert r[(TODAY - timedelta(days=5)).isoformat()]["kcal"] == 2000  # carried forward
    assert r[TODAY.isoformat()]["kcal"] == 1800
    assert db.targets_for_range(TODAY, TODAY)[TODAY.isoformat()]["kcal"] == 1800  # looks back before range


def test_label_food_and_recipe(db):
    fid = db.save_label_food(None, "Protein bar", "Acme", {"kcal": 380, "protein": 30, "carbs": 35, "fat": 12,
                                                           "sugar": 5, "fiber": 8, "sodium": 200}, 60)
    bar = db.get_food(fid)
    assert bar.source == SOURCE_LABEL and bar.display_name == "Protein bar (Acme)"
    assert db.portions_for(fid) == [("1 serving", 60)]
    assert db.search_foods("acme", 1)[0].id == fid  # brand is searchable

    rice, chicken = db.search_foods("rice", 1)[0], db.search_foods("chicken", 1)[0]
    rid = db.save_recipe(None, "Chicken rice", 2, None, [(rice, 300), (chicken, 200)])
    r = db.get_food(rid)
    assert r.source == SOURCE_RECIPE
    expected_kcal = (130 * 3 + 165 * 2) / 500 * 100
    assert r.kcal == pytest.approx(expected_kcal)
    assert dict(db.portions_for(rid))["1 serving"] == pytest.approx(250)
    # cooked weight changes density, not totals
    db.save_recipe(rid, "Chicken rice", 2, 400, [(rice, 300), (chicken, 200)])
    assert db.get_food(rid).kcal == pytest.approx((130 * 3 + 165 * 2) / 400 * 100)
    assert len(db.get_recipe(rid)["items"]) == 2
    db.delete_food(rid)
    assert db.get_food(rid) is None
    db.delete_food(rice.id)  # official foods can't be deleted
    assert db.get_food(rice.id) is not None


def test_journal(db):
    db.save_journal(TODAY, 4, 3, 2, 7.5, "Felt good")
    assert db.get_journal(TODAY)["mood"] == 4
    pid = db.add_photo(TODAY, "2026-11/x.jpg", "progress")
    assert db.photo_counts(TODAY, TODAY) == {TODAY.isoformat(): 1}
    assert db.delete_photo(pid) == "2026-11/x.jpg"


def test_export_import_backup(db, tmp_path):
    egg = db.search_foods("egg", 1)[0]
    db.add_entry(TODAY, "lunch", egg, 120)
    for ext in ("csv", "json"):
        n = data_io.export_foods(db, tmp_path / f"foods.{ext}")
        before = db.food_count()
        assert data_io.import_foods(db, tmp_path / f"foods.{ext}") == n
        assert db.food_count() == before
        assert data_io.export_log(db, tmp_path / f"log.{ext}") == 1
    assert json.loads((tmp_path / "log.json").read_text())["days"][0]["entries"][0]["grams"] == 120

    photos_dir = data_io.PHOTOS_DIR
    (photos_dir / "2026-11").mkdir(parents=True)
    (photos_dir / "2026-11" / "a.jpg").write_bytes(b"jpgdata")
    data_io.backup(db, tmp_path / "b.zip")
    db.execute("DELETE FROM log_entries")
    shutil.rmtree(photos_dir)
    data_io.restore(db, tmp_path / "b.zip")
    assert len(db.entries_for_day(TODAY)) == 1
    assert (photos_dir / "2026-11" / "a.jpg").read_bytes() == b"jpgdata"


# ---- insights ---------------------------------------------------------------------------
def test_insights_and_suggestions(db):
    from calorie_app import insights
    egg, chicken = db.search_foods("egg", 1)[0], db.search_foods("chicken", 1)[0]
    for i in range(1, 11):
        d = TODAY - timedelta(days=i)
        db.add_entry(d, "dinner", chicken, 300)
        db.add_water(d, 3000)
    db.toggle_favorite(egg.id)
    out = insights.build_insights(db)
    assert any(i.title == "Well hydrated" for i in out)
    sugg = insights.what_can_i_eat(db, 600, 50)
    assert sugg and all(s.kcal <= 600 for s in sugg)
    assert insights.what_can_i_eat(db, 20, 10) == []


def test_own_food_dialog(db):
    """Own food: name + calories are enough; per serving without a weight keeps the typed values."""
    from calorie_app.ui.common import AppContext
    from calorie_app.ui.custom_foods import LabelFoodDialog
    saved = []
    ctx = AppContext(MagicMock(), db, MagicMock())
    d = LabelFoodDialog(ctx, saved.append)
    d.name.value, d.energy.value = "Grandma's pita", "1200"
    d.basis.selected = ["serving"]
    d._save(None)
    f = db.get_food(saved[0])
    assert (f.kcal, f.protein, f.carbs, f.fat) == (1200, 0, 0, 0)
    assert db.portions_for(f.id) == [("1 serving", 100)]

    d = LabelFoodDialog(ctx, saved.append)
    d.name.value, d.energy.value, d.protein.value = "Shake", "250", "40"
    d.basis.selected, d.serving.value = ["serving"], "500"
    d._save(None)
    f = db.get_food(saved[1])
    assert f.kcal == 50 and f.protein == 8 and f.sugar is None

    d = LabelFoodDialog(ctx, saved.append)
    d.name.value = "No calories"
    d._save(None)
    assert len(saved) == 2 and "required" in d.error.value


# ---- views ------------------------------------------------------------------------------
@pytest.mark.parametrize("width", [460, 1400])
def test_views_construct(db, width):
    """Building every view (narrow and wide) validates all Flet control arguments without a window."""
    from calorie_app.ui.common import AppContext
    from calorie_app.ui.today import TodayView
    from calorie_app.ui.calendar_view import CalendarView
    from calorie_app.ui.journal import JournalView
    from calorie_app.ui.insights import InsightsView
    from calorie_app.ui.goals import GoalsView
    from calorie_app.ui.foods import FoodsView
    from calorie_app.ui.onboarding import OnboardingView
    from calorie_app.ui.add_food import AddFoodDialog
    from calorie_app.ui.custom_foods import LabelFoodDialog, QuickAddDialog, RecipeDialog

    egg = db.search_foods("egg", 1)[0]
    db.add_entry(TODAY, "breakfast", egg, 100)
    db.add_quick(TODAY, "lunch", 500)
    db.add_entry(TODAY - timedelta(days=2), "dinner", egg, 900)
    db.add_water(TODAY, 500)
    db.save_journal(TODAY - timedelta(days=1), 5, 4, 2, 8, "Great day")
    db.set_setting("body_weight_unit", "st")
    for i in range(20):
        db.set_weight(TODAY - timedelta(days=i), 80 + i * 0.1)

    page = MagicMock()
    page.width = width
    ctx = AppContext(page, db, MagicMock())
    TodayView(ctx).refresh()
    CalendarView(ctx, lambda d: None, lambda d: None).refresh()
    JournalView(ctx).refresh()
    InsightsView(ctx).refresh()
    g = GoalsView(ctx, lambda: None)
    g.form.state["units"] = "imperial"
    g.form.build_all()
    fv = FoodsView(ctx)
    fv.search.value = "banana"
    fv._search()
    ob = OnboardingView(ctx, lambda: None)
    for _ in range(len(ob.steps) - 1):
        ob._go(1)
    assert ob.step == len(ob.steps) - 1

    d = AddFoodDialog(ctx, TODAY, "lunch", lambda: None)
    d.search.value = "egg"
    d._on_search()
    d._select(egg)
    d.unit.value = "oz"
    d._on_unit(None)
    assert abs(d._grams() - 50) < 0.5  # '1 large' portion survives the unit switch
    LabelFoodDialog(ctx, lambda i: None)
    rd = RecipeDialog(ctx, lambda i: None)
    rd._add(egg)
    assert rd.totals.value
    QuickAddDialog(ctx, TODAY, lambda: None)

    from calorie_app.ui.settings import SettingsView
    from calorie_app.ui.app import Shell
    sv = SettingsView(ctx)
    sv.title.value = "Calendar colour wrong"
    with patch("calorie_app.ui.settings._open") as opened, patch("calorie_app.ui.settings._copy_clipboard") as copied:
        sv._report(None)
    assert "itch.io" in opened.call_args[0][0] and "Calendar colour wrong" in copied.call_args[0][0]
    sv._show_update({"tag": "v9.9.9", "page": "https://example.invalid", "notes": "- new stuff",
                     "asset": {"browser_download_url": "x"}})
    shell = Shell(page, ctx)
    shell.create_views()
    for i in range(len(shell.views)):  # incl. Settings (index past the nav items)
        shell.select(i)


# ---- updates / reports ------------------------------------------------------------------
def test_updates_helpers(db):
    from urllib.parse import parse_qs, urlparse
    from calorie_app import updates
    assert updates.is_newer("v0.10.0", "0.9.9") and not updates.is_newer("v0.2.0", "0.2.0")
    assert updates.version_key("garbage") == (0,)
    diag = updates.diagnostics(db)
    assert "App version" in diag and "USDA" in diag
    q = parse_qs(urlparse(updates.issue_url("Bug", "Crash", "It crashed", diag)).query)
    assert q["title"] == ["[Bug] Crash"] and "It crashed" in q["body"][0] and "App version" in q["body"][0]
    with pytest.raises(RuntimeError):  # never downloads from anywhere but our releases
        updates.download_installer({"asset": {"browser_download_url": "https://evil.example/x.exe",
                                              "digest": "sha256:00"}})


def test_toast_script_quoting():
    """The toast XML lives in a single-quoted PowerShell string: no bare ' may end it early."""
    import re
    from calorie_app import reminders
    script = reminders.toast_script("It's time", "Ćevapi & <rice>")
    xml = re.search(r"LoadXml\('(.*?)'\);", script).group(1)
    assert "''" in xml and not re.search(r"(?<!')'(?!')", xml)
    assert 'template="ToastGeneric"' in xml and "&amp;" in xml and "&lt;rice&gt;" in xml


def test_night_mode(db):
    """Theme setting -> page theme mode; Settings' Appearance card switches it; night palette is orange on near-black."""
    import flet as ft
    from calorie_app.ui.common import AppContext, apply_theme, night_theme
    from calorie_app.ui.settings import SettingsView

    page = MagicMock()
    page.width, page.title = 1400, "no such window"
    ctx = AppContext(page, db, MagicMock())
    for mode, want in (("light", ft.ThemeMode.LIGHT), ("dark", ft.ThemeMode.DARK), ("system", ft.ThemeMode.SYSTEM),
                       (None, ft.ThemeMode.LIGHT)):
        apply_theme(page, mode)
        assert page.theme_mode == want
    scheme = night_theme().color_scheme
    assert scheme.primary == "#FF8A1F" and scheme.surface == "#101010" and scheme.on_surface == "#EDEDED"

    sv = SettingsView(ctx)
    sv._set_theme("dark")
    assert db.get_settings()["theme"] == "dark" and ctx.is_dark and page.theme_mode == ft.ThemeMode.DARK
    sv._set_theme("light")
    assert not ctx.is_dark
