"""Phone app (calorie_app/mobile): builds every screen and step with a fake page and runs Flet's own checks."""

import asyncio
from datetime import date, timedelta
from unittest.mock import MagicMock

import flet as ft
import pytest

from calorie_app import config, data_io
from calorie_app.db import Database


class Page:
    width, height, platform_brightness, title, theme_mode = 400, 850, None, "t", None

    def __init__(self):
        self.controls, self.services, self.views = [], [], [ft.View(route="/")]
        self.navigation_bar = self.floating_action_button = None
        self.dialogs = []

    def add(self, *c):
        self.controls.extend(c)

    def update(self):  # what page.update() validates on the phone (the first APK crashed here)
        if self.navigation_bar is not None:
            self.navigation_bar._before_update_safe()
        for root in [*self.controls, *self.views]:
            check_tree(root)

    def show_dialog(self, d):
        self.dialogs.append(d)

    def pop_dialog(self):
        pass

    def run_task(self, fn, *args):
        return asyncio.run(fn(*args))


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    from calorie_app.ui.common import AppContext
    monkeypatch.setattr(data_io, "PHOTOS_DIR", tmp_path / "photos")
    db = Database(tmp_path / "app.db")
    from tests.test_core import _seed
    _seed(db)
    db.set_setting("onboarded", "1")
    yield AppContext(Page(), db, MagicMock())
    db.close()


@pytest.fixture
def shell(ctx):
    from calorie_app.mobile.app import PhoneShell
    s = PhoneShell(ctx.page, ctx)
    ctx.on_data_changed(s.refresh_all)
    s.build()
    return s


def walk(control, seen=None):
    """Yield every control in a tree (to look for things like misplaced expand)."""
    yield control
    for name in ("content", "controls", "actions", "title"):
        child = getattr(control, name, None)
        for c in child if isinstance(child, list) else [child] if child is not None else []:
            if isinstance(c, ft.BaseControl):
                yield from walk(c)


def check_tree(control):
    for c in walk(control):
        c._before_update_safe()   # Flet's own checks + field validation, as before sending to the phone
        if isinstance(c, ft.Row) and c.wrap:
            assert not any(getattr(k, "expand", None) for k in c.controls), "expand inside Row(wrap=True)"


def test_android_data_dir_is_app_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "IS_ANDROID", True)
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    assert config._default_data_dir() == tmp_path / config.APP_NAME


def test_every_tab_builds(shell, ctx):
    from calorie_app.mobile.app import TABS
    for i in range(len(TABS)):
        shell.select(i)
        assert isinstance(ctx.page.controls[0], ft.SafeArea)
        assert ctx.page.navigation_bar.selected_index == i
        check_tree(ctx.page.controls[0])
    assert all(isinstance(t, object) for t in shell.tabs)


def test_today_logs_and_weight(shell, ctx):
    today = shell.tab(0)
    egg = ctx.db.search_foods("egg", 1)[0]
    ctx.db.add_entry(date.today(), "breakfast", egg, 100)
    ctx.db.add_entry(date.today() - timedelta(days=1), "dinner", egg, 50)
    today.refresh()
    today._start_weight()
    today.weight_field.value = "81,4"
    today._save_weight()
    assert ctx.db.weights()[-1][1] == 81.4
    assert ctx.db.weights(date.today(), date.today())
    today._shift(-1)
    assert today.day == date.today() - timedelta(days=1)
    today.go_to(date.today())
    today._open_meal("breakfast", "Breakfast")
    assert len(ctx.page.views) == 2
    meal = shell.stack[-1]
    check_tree(meal.control)
    meal._save_meal()
    dlg = ctx.page.dialogs[-1]
    dlg.actions[-1].on_click(None)              # Save
    assert ctx.db.saved_meals()[0]["name"] == "My usual breakfast"
    from calorie_app.mobile.today import saved_meals_sheet
    saved_meals_sheet(ctx, date.today(), "lunch")
    ctx.page.dialogs[-1].content.content.controls[0].on_click(None)   # add the saved meal to lunch
    assert [e["meal"] for e in ctx.db.entries_for_day(date.today())].count("lunch") == 1
    entry = [e for e in ctx.db.entries_for_day(date.today()) if e["meal"] == "breakfast"][0]
    meal._edit(entry)                            # opens the amount step for that item
    edit = shell.stack[-1]
    assert edit.step == "amount" and edit.grams == 100
    edit.amount.value = "150"
    edit._on_amount(None)
    edit._pick_meal("dinner")                    # move it
    edit._log()
    rows = ctx.db.entries_for_day(date.today())
    assert any(r["meal"] == "dinner" and round(r["grams"]) == 150 for r in rows)
    assert not any(r["meal"] == "breakfast" for r in rows)
    shell.pop()
    assert len(ctx.page.views) == 1 and not shell.stack


def test_log_food_flow(shell, ctx):
    from calorie_app.mobile.log_food import LogFoodScreen
    s = LogFoodScreen(ctx, meal="lunch")
    shell.push(s)
    s.query = "egg"
    s._fill_results()
    assert len(s.results.controls) > 1
    s._pick_food(ctx.db.search_foods("egg", 1)[0])
    assert s.step == "amount"
    field = s.amount
    s.amount.value = "2"
    s._on_amount(None)
    assert s.amount is field                     # typing never rebuilds the field (the keyboard stays open)
    for direction in (1, 1, -1, -1, -1, -1):    # whole portions or a half, never 1.25
        s._step(direction)
        assert s.amount.value == "0.5" or float(s.amount.value).is_integer()
    g_index = [u[0] for u in s.units].index("g")
    s.unit_pick.value = str(g_index)
    s._on_unit(type("E", (), {"control": s.unit_pick})())
    s._step(1)
    s._pick_meal("dinner")
    check_tree(s.control)
    s._log()
    check_tree(s.control)
    assert s.step == "search" and "Added" in ctx.page.dialogs[-1].content.value
    assert [e["meal"] for e in ctx.db.entries_for_day(date.today())] == ["dinner"]
    shell.pop()
    assert not shell.stack


def test_search_ranks_whole_words_first(ctx):
    from calorie_app.mobile.log_food import rank_portions, whole_words_first
    names = [f.name for f in whole_words_first(ctx.db.search_foods("egg", 40), "egg")]
    assert names and "nog" not in names[0].lower()
    assert rank_portions([("1 linear inch", 15), ("1 slice", 6), ("1 medium", 118)])[0][0] == "1 medium"


def test_log_activity_every_kind(shell, ctx):
    from calorie_app import exercise as ex
    from calorie_app.mobile.log_activity import LogActivityScreen
    s = LogActivityScreen(ctx)
    shell.push(s)
    for kind in ("level", "speed", "power", "treadmill", "steps"):
        a = next(a for a in ex.ACTIVITIES if a.kind == kind)
        s._pick(a)
        s._set_value(1) if kind != "level" else s._set_level(len(a.levels) - 1)
        if kind == "treadmill":
            s._set_incline(2)
        s._set_min(45)
        assert s.kcal > 0
        check_tree(s.control)
        s._back()
    s._pick(ex.BY_KEY["run"])
    field = s.min_field
    s.min_field.value = "37"
    s._on_minutes(type("E", (), {"control": s.min_field})())
    assert s.minutes == 37 and s.min_field is field and "37 min" in s.log_btn.content
    s._set_level(0)
    assert "37 min" in s.log_btn.content
    s._log()
    assert not shell.stack and ctx.db.exercises_for_day(date.today())[0]["name"] == "Running"
    cardio = shell.tab(2)
    cardio.refresh()
    check_tree(cardio.control)
    cardio._log("run")                           # 'Log again': straight to the details
    again = shell.stack[-1]
    assert again.step == "details" and again.minutes == 37   # repeats your last duration
    again._back()
    assert not shell.stack
    r = ctx.db.exercises_for_day(date.today())[0]
    cardio._open(r)
    ctx.page.dialogs[-1].actions[1].on_click(None)   # add to / remove from budget
    assert ctx.db.exercises_for_day(date.today())[0]["in_budget"] != r["in_budget"]


def test_fitness_progress_more(shell, ctx):
    from calorie_app.ui.lifting import FOCUS
    for program in ("full_body", FOCUS, "ppl"):
        ctx.db.set_setting("lifting_program", program)
        shell.tab(1).refresh()
    for i in range(20):
        ctx.db.set_weight(date.today() - timedelta(days=i), 80 + i * 0.1)
    p = shell.tab(3)
    for r in ("7", "30", "90"):
        p._set_range(r)
    p._set_month((date.today().replace(day=1) - timedelta(days=1)).replace(day=1))
    ctx.db.save_journal(date.today() - timedelta(days=1), 4, 3, 3, 7.5, "good day")
    p._set_month(date.today().replace(day=1))
    p._day_sheet(date.today() - timedelta(days=1))
    assert ctx.page.dialogs[-1].title.value
    egg = ctx.db.search_foods("egg", 1)[0]
    two_days = date.today() - timedelta(days=2)
    ctx.db.add_entry(two_days, "lunch", egg, 100)      # far under target, no saved target for that day
    assert p._day_status(two_days, two_days)[two_days.isoformat()] == "very_under"
    more = shell.tab(4)
    more._units("imperial")
    more._units("metric")
    more._open_goals()
    more._open_foods()
    more._open_own()
    more._open_settings("report")
    more._open_settings("about")
    from calorie_app.mobile.more import reset_rows
    reset_rows(ctx)[-1].on_click(None)
    assert "Reset" in ctx.page.dialogs[-1].title.value
    p._journal()
    p._insights()
    fit = shell.tab(1)
    fit._open_program()
    shell.stack[-1]._set("lifting_level", "Advanced")
    shell.stack[-1]._toggle_why()
    fit._open_library()
    lib = shell.stack[-1]
    lib._pick("chest")
    lib.query = "press"
    lib._fill()
    from calorie_app import lifting as lf
    fit._open(lf.BY_KEY["bench_press"], "3 × 8-10")
    ex = shell.stack[-1]
    ex.sets[0][0].value = "40"
    ex._add_set()
    ex._apply(42.5)
    for scr in shell.stack:
        check_tree(scr.control)
    ex._save()
    assert ctx.db.sets_for("bench_press")
    fit.refresh()
    assert fit._progress() is not None
    shell.tab(0)._pick_day()
    assert p._streak() >= 0
    assert len(shell.stack) == 9
    for scr in shell.stack:
        check_tree(scr.control)
    shell.open_day(date.today() - timedelta(days=3))
    assert not shell.stack and shell.index == 0


def test_backup_hands_bytes_to_save_dialog(ctx):
    from calorie_app.mobile.views import PhoneFoodsView, PhonePicker
    saved = {}

    class Picker:
        async def save_file(self, **kw):
            saved.update(kw)
            return "content://saved"

    ctx.file_picker = PhonePicker(Picker())
    asyncio.run(PhoneFoodsView(ctx)._backup(None))
    assert saved["src_bytes"][:2] == b"PK"


def test_photo_pick_opens_gallery():
    from calorie_app.mobile.views import PhonePicker
    seen = {}

    class Picker:
        async def pick_files(self, **kw):
            seen.update(kw)

    asyncio.run(PhonePicker(Picker()).pick_files(allowed_extensions=["jpg", "png"], dialog_title="x"))
    assert seen["file_type"] == ft.FilePickerFileType.IMAGE and "allowed_extensions" not in seen


def test_my_own_workouts(shell, ctx):
    from datetime import date as _d
    from calorie_app.mobile import my_workouts as mw
    from calorie_app.mobile.my_workouts import ExercisePicker, WorkoutEditor
    ed = WorkoutEditor(ctx)
    shell.push(ed)
    ed.name.value = "Push day"
    ed._on_name(type("E", (), {"control": ed.name})())
    ed._toggle_day(_d.today().weekday())
    ed._add()
    picker = shell.stack[-1]
    assert isinstance(picker, ExercisePicker)
    picker.query = "bench"
    picker._fill()
    picker._pick("bench_press")
    assert shell.stack[-1] is ed and ed.w["items"][0][0] == "bench_press"
    ed._add()
    shell.stack[-1]._create()
    dlg = ctx.page.dialogs[-1]
    dlg.content.controls[0].value = "Landmine press"
    dlg.actions[-1].on_click(None)          # Add -> picked straight into the workout
    assert len(ed.w["items"]) == 2 and ed.w["items"][1][0].startswith("my_")
    ed._edit_sets(1)
    ctx.page.dialogs[-1].content.value = "4x8"
    ctx.page.dialogs[-1].actions[-1].on_click(None)
    assert ed.w["items"][1][1] == "4 × 8"
    ed._move(1, -1)
    assert ed.w["items"][0][0].startswith("my_")
    check_tree(ed.control)
    ed._save()
    assert mw.workouts(ctx)[0]["name"] == "Push day" and not shell.stack
    ctx.db.set_setting("lifting_program", mw.CUSTOM)
    lift = shell.tab(1)
    lift.refresh()
    check_tree(lift.control)
    title, _, days, schedule = lift._plan()
    assert title == "My own workouts" and schedule[_d.today().weekday()] == 0
    own = mw.exercise(ctx, ed.w["items"][0][0])
    lift._open(own, "4 × 8")                 # your own exercise: sets screen without pictures
    ex = shell.stack[-1]
    check_tree(ex.control)
    ex.sets[0][0].value = "20"
    ex._save()
    assert ctx.db.sets_for(own.key)
    lift.refresh()
    assert lift._progress() is not None


def test_week_day_screen_and_swap(shell, ctx):
    from calorie_app.mobile import my_workouts as mw
    from calorie_app.mobile.day_screen import DayScreen
    from calorie_app.mobile.fitness import current_plan, swap_days
    ctx.db.set_setting("lifting_program", "push_pull_legs")
    lift = shell.tab(1)
    lift.refresh()
    check_tree(lift.control)
    before = current_plan(ctx)[3]
    a, b = next(i for i, x in enumerate(before) if x is not None), next(i for i, x in enumerate(before) if x is None)
    shell.push(DayScreen(ctx, a))
    check_tree(shell.stack[-1].control)
    swap_days(ctx, a, b)
    after = current_plan(ctx)[3]
    assert after[b] == before[a] and after[a] is None
    ctx.db.set_setting("lifting_program", mw.CUSTOM)   # custom: an empty day offers to add exercises
    shell.stack[-1].refresh()
    check_tree(shell.stack[-1].control)
    swap_days(ctx, 0, 1)
    shell.close_all()
