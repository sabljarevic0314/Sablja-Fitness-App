"""Food import with column mapping, source on/off, calendar day details, insights analysis, cardio extras."""
import asyncio
from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest

from calorie_app import exercise as ex, food_import as fi, insights as ins
from calorie_app.db import Database

TODAY = date.today()

FOOD_YOU_CSV = (
    '"Name","Brand","Proteins (g)","Carbohydrates (g)","Energy (kcal)","Fats (g)","Saturated Fats (g)",'
    '"Sugars (g)","Dietary Fiber (g)","Salt (g)","Sodium (g)","Serving Weight (g)"\n'
    '"Almond",,25.6,7.8,624.0,52.1,4.3,6.6,10.6,0.0,0.0011,\n'
    '"Protein bar","Acme",30,40,350,10,5,20,5,0.5,0.2,60\n'
    '"Bad row",,500,0,100,0,0,0,0,0,0,\n'
    ',,1,1,1,1,1,1,1,1,1,\n'
)


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "app.db")
    yield d
    d.close()


# ---- import ------------------------------------------------------------------------------
def test_mapping_and_conversion(tmp_path):
    path = tmp_path / "Food You 3.4.9-products-2026.csv"
    path.write_text(FOOD_YOU_CSV, encoding="utf-8")
    headers, rows = fi.read_table(path)
    m = fi.guess_mapping(headers)
    assert m["fat"] == "Fats (g)" and m["protein"] == "Proteins (g)" and m["kcal"] == "Energy (kcal)"
    assert m["sodium"] == "Sodium (g)" and fi.header_unit(m["sodium"]) == "g"
    assert fi.default_source_name(path) == "My import: Food You"
    recs, problems = fi.convert(rows, m, fi.Options(sodium_unit="g"))
    assert [r["name"] for r in recs] == ["Almond", "Protein bar", "Bad row"]  # impossible rows: dropped in write()
    assert recs[0]["sodium"] == pytest.approx(1.1) and recs[1]["portions"] == [("1 serving", 60.0)]
    assert len(problems) == 1                                                  # the row without a name
    per_serving, _ = fi.convert(rows[1:2], m, fi.Options(per="serving", sodium_unit="g"))
    assert per_serving[0]["kcal"] == pytest.approx(350 * 100 / 60)


def test_semicolon_decimal_comma_and_kj(tmp_path):
    path = tmp_path / "table.csv"
    path.write_text("Food;Energy (kJ);Protein;Carbs;Fat\nBread;1046,0;8,5;45;3\n", encoding="cp1252")
    headers, rows = fi.read_table(path)
    m = fi.guess_mapping(headers)
    assert m["name"] == "Food" and m["kj"] == "Energy (kJ)" and m["kcal"] is None
    recs, _ = fi.convert(rows, m, fi.Options())
    assert recs[0]["kcal"] == pytest.approx(250, abs=0.5) and recs[0]["protein"] == 8.5


def test_import_toggle_and_delete(db, tmp_path):
    path = tmp_path / "mine.csv"
    path.write_text(FOOD_YOU_CSV, encoding="utf-8")
    headers, rows = fi.read_table(path)
    recs, _ = fi.convert(rows, fi.guess_mapping(headers), fi.Options(sodium_unit="g"))
    n = fi.import_records(db, recs, "Mine", progress=lambda m: None)
    assert n == 2                                            # "Bad row" (500 g protein) rejected as impossible
    assert fi.import_records(db, recs, "Mine", progress=lambda m: None) == 2  # re-import updates in place
    assert db.food_count() == 2
    bar = db.search_foods("protein bar")[0]
    assert bar.source == "My import: Mine" and bar.brand == "Acme"
    db.set_source_enabled("My import: Mine", False)
    assert db.search_foods("almond") == []
    assert db.search_foods("almond", source="My import: Mine")  # explicit source filter still works
    db.set_source_enabled("My import: Mine", True)
    assert db.search_foods("almond")
    assert db.delete_source("My import: Mine") == 2 and db.food_count() == 0


def test_import_dialog_builds(db, tmp_path):
    from calorie_app.ui.common import AppContext
    from calorie_app.ui.import_dialog import ImportDialog
    path = tmp_path / "mine.csv"
    path.write_text(FOOD_YOU_CSV, encoding="utf-8")
    page = MagicMock()
    page.width = 1400
    done = []
    dlg = ImportDialog(AppContext(page, db, MagicMock()), path, lambda n, label: done.append((n, label)))
    dlg.open()
    assert not dlg.import_btn.disabled and "3 of 4 rows" in dlg.summary.value
    dlg.pickers["name"].value = "__none__"
    dlg._changed()
    assert dlg.import_btn.disabled
    dlg.pickers["name"].value = "Name"
    dlg._changed()
    asyncio.run(dlg._import(None))
    assert done == [(2, "My import: mine")]


# ---- cardio extras -----------------------------------------------------------------------
def test_keytel_and_steps():
    # 30-year-old 80 kg man at 140 bpm: (-55.0969 + 0.6309*140 + 0.1988*80 + 0.2017*30) / 4.184 = 13.2 kcal/min
    assert ex.keytel_kcal_per_min(140, 80, 30, "male") == pytest.approx(13.19, abs=0.01)
    assert ex.keytel_kcal_per_min(140, 60, 30, "female") < ex.keytel_kcal_per_min(140, 80, 30, "male")
    steps = ex.BY_KEY["steps"]
    assert ex.steps_minutes(8000) == 80 and 3 < ex.met_for(steps, value=8000) < 4
    assert ex.describe(steps, 0, 8000, 0, False) == "8,000 steps"


def test_cardio_form_hr_steps_and_day(db):
    from calorie_app.ui.cardio import CardioForm
    from calorie_app.ui.common import AppContext
    page = MagicMock()
    page.width = 1400
    ctx = AppContext(page, db, MagicMock())
    f = CardioForm(ctx, TODAY, lambda: None, activity_key="steps")
    f.steps.value = "10000"
    f._on_steps()
    assert f.minutes.value == "100" and f.save()
    f = CardioForm(ctx, TODAY, lambda: None, activity_key="run")
    plain = float(f.result.value)
    f.hr.value = "170"
    f._calc()
    assert float(f.result.value) != plain and "heart rate" in f.result_sub.value
    f._on_day(MagicMock(control=MagicMock(value=(TODAY - timedelta(days=1)).isoformat())))
    assert f.save()
    rows = db.exercise_range(TODAY - timedelta(days=2), TODAY)
    assert {r["day"] for r in rows} == {TODAY.isoformat(), (TODAY - timedelta(days=1)).isoformat()}
    assert any("avg HR 170" in r["detail"] for r in rows)
    assert CardioForm(ctx, TODAY, lambda: None).recent.controls  # recent activities show up


# ---- calendar day details ----------------------------------------------------------------
def test_calendar_day_card_shows_everything(db, tmp_path, monkeypatch):
    from calorie_app import photos
    from calorie_app.ui.calendar_view import CalendarView
    from calorie_app.ui.common import AppContext
    monkeypatch.setattr(photos, "read_thumb", lambda rel: None)
    db.add_exercise(TODAY, "run", "Running", "10 km/h", 30, 10, 80, 400, 360, in_budget=False)
    db.save_journal(TODAY, 4, 3, 2, 7.5, "Felt strong today")
    db.add_photo(TODAY, "2026-11/a.jpg", "progress", "")
    db.add_photo(TODAY - timedelta(days=30), "2026-10/b.jpg", "progress", "")
    page = MagicMock()
    page.width = 1400
    cv = CalendarView(AppContext(page, db, MagicMock()), lambda d: None, lambda d: None)
    cv._select(TODAY)
    texts = []

    def walk(c):
        for attr in ("value",):
            v = getattr(c, attr, None)
            if isinstance(v, str):
                texts.append(v)
        for child in (getattr(c, "controls", None) or []) + [getattr(c, "content", None)]:
            if child is not None and not isinstance(child, str):
                walk(child)
    walk(cv.body)
    blob = " | ".join(texts)
    assert "Exercise: 30 min" in blob and "Running" in blob
    assert "Energy 3/5" in blob and "Sleep 7.5 h" in blob and "Felt strong today" in blob
    assert "2 photo(s)" not in blob and "1 photo(s)" in blob


# ---- insights ----------------------------------------------------------------------------
def test_insight_analysis(db):
    db.execute("INSERT INTO foods(name, source, kcal, protein, carbs, fat, fiber, sugar, sodium) "
               "VALUES ('Oats', 'USDA SR Legacy', 380, 13, 67, 7, 10, 1, 6)")
    oats = db.search_foods("oats")[0]
    end = TODAY - timedelta(days=1)
    for i in range(14):
        d = end - timedelta(days=i)
        db.add_entry(d, "breakfast", oats, 100)
        db.add_quick(d, "dinner", 900 if d.weekday() >= 5 else 500)
        db.save_journal(d, 2 if i % 2 else 4, 3, 3, 6 if i % 2 else 8, "")
    db.add_exercise(end, "run", "Running", "10 km/h", 30, 10, 80, 400, 360, in_budget=False)
    st = ins.period_stats(db, end - timedelta(days=6), end)
    assert st["logged"] == 7 and st["workouts"] == 1 and st["active_min"] == 30
    top = ins.top_foods(db, end - timedelta(days=13), end)
    assert top[0]["name"] == "Quick add" and abs(sum(f["share"] for f in top) - 1) < 1e-6
    assert set(ins.by_meal(db, end - timedelta(days=13), end)) == {"breakfast", "dinner"}
    q = ins.nutrient_quality(db, end - timedelta(days=13), end)
    assert q["fiber"] == pytest.approx(10) and 0 < q["coverage"] < 1
    pattern = ins.weekday_pattern(db, end)
    assert pattern[5] > pattern[0]                     # weekends higher
    assert isinstance(ins.journal_links(db, end), list)


@pytest.mark.parametrize("width", [460, 1400])
def test_insights_and_foods_views_build(db, width):
    from calorie_app.ui.common import AppContext
    from calorie_app.ui.foods import FoodsView
    from calorie_app.ui.insights import InsightsView
    page = MagicMock()
    page.width = width
    ctx = AppContext(page, db, MagicMock())
    InsightsView(ctx).refresh()
    ctx.import_status = "Downloading food databases 1/10: Ciqual ..."
    FoodsView(ctx).refresh()


def test_background_download_loop(db, monkeypatch):
    from calorie_app import sources
    from calorie_app.ui import app as app_mod
    from calorie_app.ui.common import AppContext
    calls = []

    def fake_import(d, key, paths=None, progress=None):
        calls.append(key)
        if key == "ciqual":
            raise OSError("offline")
        return 1
    monkeypatch.setattr(sources, "import_source", fake_import)
    monkeypatch.delenv("SABLJA_NO_AUTO_DOWNLOAD", raising=False)
    page = MagicMock()
    ctx = AppContext(page, db, MagicMock())
    shell = MagicMock(views=[])
    asyncio.run(app_mod.download_missing_sources(ctx, shell))
    assert set(calls) == {s.key for s in sources.SOURCES if s.downloadable}
    assert ctx.import_status == ""


# ---- adaptive TDEE, lifting calories, progression, copy_day ------------------------------
def test_adaptive_tdee():
    from calorie_app.nutrition import adaptive_tdee
    assert adaptive_tdee({}, [], 0.0, "male") is None
    # 21 days eating 2000 kcal/day while dropping ~1.5 kg (~0.5 kg/week) -> real TDEE ~ 2550 kcal
    totals = {(TODAY - timedelta(days=i)).isoformat(): {"kcal": 2000.0} for i in range(21)}
    weights = [((TODAY - timedelta(days=20 - i)).isoformat(), 80.0 - 0.075 * i) for i in range(21)]
    res = adaptive_tdee(totals, weights, rate_kg_per_week=-0.5, sex="male")
    assert res is not None
    assert 2300 <= res["tdee"] <= 2750
    assert res["suggested_kcal"] < res["tdee"]
    assert res["logged_days"] == 21


def test_lifting_calories_and_progression(db):
    from calorie_app.ui.sets import progression_suggestion
    assert ex.lifting_session_estimate([], 80)["kcal"] == 0
    rows = [{"exercise_key": "bench_press", "weight_kg": 60.0, "reps": 10} for _ in range(12)]
    est = ex.lifting_session_estimate(rows, 80, {"bench_press"})
    assert est["sets"] == 12 and est["minutes"] == 35 and est["met"] == 5.0
    assert est["kcal"] == round(5.0 * 80 * 35 / 60)
    assert est["net_kcal"] == round(4.0 * 80 * 35 / 60)
    prog = progression_suggestion(rows[:3], "3 × 8-10", "Barbell", False)
    assert prog is not None and prog[0] == 62.5
    assert progression_suggestion([{"weight_kg": 60.0, "reps": 8}], "3 × 8-10", "Barbell", False) is None


def test_copy_day(db):
    y = TODAY - timedelta(days=1)
    db.add_quick(y, "breakfast", 400, label="Eggs")
    db.add_quick(y, "dinner", 700, label="Steak")
    assert db.copy_day(y, TODAY) == 2
    assert len(db.entries_for_day(TODAY)) == 2
