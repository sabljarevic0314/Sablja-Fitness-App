"""Fitness: MET maths, exercise log + budget credit, lifting library / figures / programs, views."""
import math
from datetime import date, timedelta
from unittest.mock import MagicMock

import flet as ft
import pytest

from calorie_app import bodymap, exercise as ex, figure, figure_png, lifting
from calorie_app.db import Database

TODAY = date.today()


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "app.db")
    yield d
    d.close()


# ---- cardio maths -----------------------------------------------------------------------
def test_met_and_kcal():
    run = ex.BY_KEY["run"]
    assert ex.met_for(run, value=8 * ex.MPH) == pytest.approx(11.8, abs=0.05)   # Compendium: 8 mph = 11.8
    assert ex.met_for(run, value=9) < ex.met_for(run, value=10) < ex.met_for(run, value=12)  # monotonic
    assert ex.kcal_burned(10, 80, 30) == pytest.approx(400)
    assert ex.net_kcal(10, 80, 30) == pytest.approx(360)
    assert ex.acsm_met(10, 0) == pytest.approx((0.2 * 10000 / 60 + 3.5) / 3.5)
    assert ex.acsm_met(5, 10) > ex.acsm_met(5, 0)                                  # incline costs more
    assert ex.met_for(ex.BY_KEY["rower"], value=100) == pytest.approx(7.0)
    assert ex.met_for(ex.BY_KEY["tennis"], level=2) == 8.0


def test_activity_table_sane():
    assert len(ex.ACTIVITIES) >= 100 and len(ex.BY_KEY) == len(ex.ACTIVITIES)
    for a in ex.ACTIVITIES:
        assert a.category in ex.CATEGORIES and hasattr(ft.Icons, a.icon), a.key
        if a.kind == "level":
            assert a.levels and all(1 < met < 25 for _, met in a.levels), a.key
        elif a.kind in ("speed", "power"):
            xs = [x for x, _ in a.table]
            assert xs == sorted(xs), a.key
    assert [a.key for a in ex.search("ping pong")] == ["table_tennis"]
    assert ex.describe(ex.BY_KEY["treadmill"], 0, 5.0, 8, imperial=False) == "5.0 km/h, 8 % incline"


def test_exercise_log_and_budget_credit(db):
    a = db.add_exercise(TODAY, "run", "Running", "10 km/h", 30, 10, 80, 400, 360, in_budget=True)
    db.add_exercise(TODAY, "walk", "Walking", "5 km/h", 20, 3.5, 80, 93, 67, in_budget=False)
    assert len(db.exercises_for_day(TODAY)) == 2
    assert db.exercise_credit(TODAY, TODAY) == {TODAY.isoformat(): 360}
    db.set_exercise_in_budget(a, False)
    assert db.exercise_credit(TODAY, TODAY) == {}
    db.delete_exercise(a)
    assert len(db.exercise_range(TODAY - timedelta(days=7), TODAY)) == 1


# ---- lifting library / figures ----------------------------------------------------------
def test_library_integrity():
    assert len(lifting.EXERCISES) >= 100 and len(lifting.BY_KEY) == len(lifting.EXERCISES)
    for e in lifting.EXERCISES:
        assert e.group in lifting.GROUPS and e.equipment in lifting.EQUIPMENT, e.key
        assert set(e.primary) <= set(lifting.MUSCLES) and set(e.secondary) <= set(lifting.MUSCLES), e.key
        assert len(e.steps) >= 3 and all(c.strip() for c, _ in e.steps), e.key
    for p in lifting.PROGRAMS:
        assert p.who and p.why and p.benefits and all(d.why for d in p.plans), p.key
        for level in lifting.LEVELS:
            days, schedule = p.plan(level)
            assert len(schedule) == 7, (p.key, level)
            assert all(i is None or 0 <= i < len(days) for i in schedule), (p.key, level)
            assert all(len(days[i].items) >= 3 for i in schedule if i is not None), (p.key, level)
            assert all(k in lifting.BY_KEY and s.strip() for d in days for k, s in d.items), (p.key, level)
    for g in lifting.GROUPS:
        assert len(lifting.focus_day(g).items) >= 3, g


def test_all_figures_render_inside_canvas():
    """Every pose resolves to finite coordinates and the body stays (almost) inside the drawing."""
    for e in lifting.EXERCISES:
        for i, (_, pose) in enumerate(e.steps):
            prims = figure.render(pose, e.primary, e.secondary)
            assert prims, (e.key, i)
            j = figure.resolve(pose)
            for name, (x, y) in j.items():
                assert math.isfinite(x) and math.isfinite(y), (e.key, i, name)
                assert -15 <= x <= figure.W + 15 and -figure.TOP - 15 <= y <= figure.H - figure.TOP + 15, \
                    (e.key, i, name, round(x), round(y))
    assert figure_png.step_png("bench_press", 0, 0.5)[:4] == b"\x89PNG"
    assert figure_png.bodymap_png(("chest",), ("triceps",), 300)[:4] == b"\x89PNG"
    # every muscle the exercises use is drawn somewhere on the chart
    from calorie_app.bodymap_regions import REGION_MUSCLES
    mapped = {m for ms in REGION_MUSCLES.values() for m in ms}
    assert set(lifting.MUSCLES) <= mapped, set(lifting.MUSCLES) - mapped
    assert bodymap.image(["lats"], []).getbbox()


def test_search():
    assert any(e.key == "romanian_deadlift" for e in lifting.search("rdl"))
    assert all(e.equipment == "Cable" for e in lifting.search(equipment="Cable"))
    assert {e.group for e in lifting.search(group="chest")} >= {"chest"}


# ---- views ------------------------------------------------------------------------------
@pytest.mark.parametrize("width", [460, 1400])
def test_fitness_views_construct(db, width):
    from calorie_app.ui.cardio import CardioDialog, CardioForm
    from calorie_app.ui.common import AppContext
    from calorie_app.ui.fitness import FitnessView
    from calorie_app.ui.lifting import open_exercise
    from calorie_app.ui.today import TodayView

    page = MagicMock()
    page.width = width
    ctx = AppContext(page, db, MagicMock())
    fv = FitnessView(ctx)
    for tab in ("weights", "cardio"):
        fv._on_tab(MagicMock(control=MagicMock(selected=[tab])))
    form = CardioForm(ctx, TODAY, lambda: None)
    for a in ex.ACTIVITIES:  # every input kind builds and calculates
        form.select(a)
        assert form.result.value != "-", a.key
    form.select(ex.BY_KEY["run"])
    form.distance.value, form.minutes.value = "5", "25"
    form._from_distance()
    assert form.speed.value == "12.0"
    form.in_budget.value = True
    assert form.save()
    assert db.exercise_credit(TODAY, TODAY)[TODAY.isoformat()] > 0
    TodayView(ctx).refresh()  # shows the workout and the raised goal
    CardioDialog(ctx, TODAY, lambda: None, activity_key="weights").open()

    w = fv.weights
    for key in [p.key for p in lifting.PROGRAMS] + ["focus"]:
        db.set_setting("lifting_program", key)
        for level in lifting.LEVELS:
            db.set_setting("lifting_level", level)
            for d in range(7):
                w._pick_day(d)
    w._on_group("back")
    w._on_equipment(MagicMock(control=MagicMock(value="Barbell")))
    w._on_search(MagicMock(control=MagicMock(value="row")))
    w._more(None)
    for e in lifting.EXERCISES[:5]:
        open_exercise(ctx, e)


def test_split_generated_art_into_steps():
    """A 3-panel strip (like a generated exercise image) is cut at the gaps and trimmed to each figure."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (900, 400), "white")
    d = ImageDraw.Draw(img)
    for x in (60, 380, 640):   # uneven spacing on purpose
        d.rectangle([x, 80, x + 180, 320], fill="black")
    panels = figure_png.split_panels(img)
    assert len(panels) == 3
    for p in panels:
        assert 180 <= p.width <= 240 and 240 <= p.height <= 300, p.size


def test_3d_body_renders_cover_every_step():
    """tools/blender/render_exercises.py output: every step has a rendered 3D scene and composes on white."""
    from calorie_app.figure_png import BODY3D, _compose_3d
    missing = [f"{e.key}_{i}" for e in lifting.EXERCISES for i in range(len(e.steps))
               if not (BODY3D / f"{e.key}_{i}.png").exists()]
    assert not missing, missing[:10]
    img = _compose_3d("bench_press", 0, 1.0)
    assert img is not None and img.size == (figure.W, figure.H)
