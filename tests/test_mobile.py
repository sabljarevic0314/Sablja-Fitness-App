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
    assert config._default_data_dir() == tmp_path / "Sablja Fitness App"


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
    FOCUS = "focus"   # the single-muscle-group program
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
    from calorie_app import training
    assert training.this_week(ctx.db, date.today())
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


def test_personal_records(shell, ctx):
    from calorie_app import records
    from calorie_app.mobile.records_screen import RecordForm, RecordsScreen
    for weight, reps in (("80", "3"), ("85,5", "1"), ("", "20")):
        form = RecordForm(ctx)
        shell.push(form)
        form._chosen("bench_press")
        form.weight.value, form.reps.value = weight, reps
        check_tree(form.control)
        form._save()
    assert not shell.stack and len(records.load(ctx.db)) == 3
    best, n = records.best(records.load(ctx.db))[0]
    assert n == 3 and records.value_text(best, False) == "85.5 kg × 1"
    bad = RecordForm(ctx, "bench_press")
    bad._save()
    assert bad.error.value and len(records.load(ctx.db)) == 3
    check_tree(RecordsScreen(ctx).control)
    detail = RecordsScreen(ctx, "bench_press")
    check_tree(detail.control)
    detail._delete(best)
    ctx.page.dialogs[-1].actions[-1].on_click(None)
    assert len(records.load(ctx.db)) == 2


def test_phone_reminders(shell, ctx):
    from datetime import datetime
    from unittest.mock import AsyncMock
    from calorie_app.mobile import notify
    from calorie_app.mobile.reminders_card import ReminderForm, reminders_card
    now = datetime(2026, 12, 17, 18, 0)                   # a Thursday
    assert notify.next_time(3, "18:00", now) == datetime(2026, 12, 24, 18, 0)
    assert notify.next_time(4, "07:30", now) == datetime(2026, 12, 18, 7, 30)
    form = ReminderForm(ctx)
    shell.push(form)
    check_tree(form.control)
    form._save()
    r = ctx.db.reminders()[0]
    assert r["title"] == "Cardio time" and r["days"] == "024" and not shell.stack
    check_tree(reminders_card(ctx))
    ctx.page.platform, ctx.page.web = ft.PagePlatform.ANDROID, False
    ctx.notifications = AsyncMock()
    pytest.importorskip("flet_notifications")
    asyncio.run(notify.sync(ctx, ask=True))
    assert ctx.notifications.schedule.await_count == 3
    ctx.db.save_reminder(r["id"], r["title"], r["time"], r["days"], False)
    ctx.notifications.schedule.reset_mock()
    asyncio.run(notify.sync(ctx))
    assert ctx.notifications.schedule.await_count == 0
    assert ctx.notifications.cancel_all_pending.await_count == 2


def test_builtin_program_weeks_and_swaps(shell, ctx):
    from datetime import date as _d
    from calorie_app import training
    ctx.db.set_setting("lifting_program", "full_body")
    a = training.program_week(ctx.db, "A")
    b = training.program_week(ctx.db, "B")
    assert [x is None for x in a] == [x is None for x in b]
    day = next(i for i, x in enumerate(a) if x)
    assert [k for k, _ in a[day].items] != [k for k, _ in b[day].items]          # week B rotates exercises
    assert training.week_letter(_d(2024, 1, 8)) != training.week_letter(_d(2024, 1, 15))
    monday = training.monday_of(_d.today())
    d = monday + timedelta(days=day)
    letter_week = training.program_week(ctx.db, training.week_letter(d))
    training.swap_exercise(ctx.db, d, day, 0, "push_up")
    assert training.program_week(ctx.db, training.week_letter(d))[day].items[0][0] == "push_up"
    assert training.swap_count(ctx.db) == 1
    training.reset_swaps(ctx.db)
    assert training.program_week(ctx.db, training.week_letter(d)) == letter_week
    rest = next(i for i, x in enumerate(a) if x is None)
    training.swap_days(ctx.db, _d.today(), day, rest)                           # this week only
    plan = training.week_plan(ctx.db, _d.today())
    assert plan[rest][0] == day and plan[day][1] is None
    assert training.week_plan(ctx.db, _d.today() + timedelta(days=7))[day][0] == day


def test_lifting_tab_ticks_and_prs(shell, ctx):
    from datetime import date as _d
    from calorie_app import training
    ctx.db.set_setting("lifting_program", "full_body")
    plan = training.week_plan(ctx.db, _d.today())
    lift = shell.tab(1)
    today = _d.today().weekday()
    i = today if plan[today][1] else next(n for n, (_, x) in enumerate(plan) if x)
    if plan[today][1] is None:                     # make today a training day for the test
        lift._swap(i, today)
    lift._select(today)
    check_tree(lift.control)
    key = training.week_plan(ctx.db, _d.today())[today][1].items[0][0]
    old = _d.today() - timedelta(days=8)
    ctx.db.save_sets(old, key, [(50, 5)])
    from calorie_app import lifting as lf
    e = lf.BY_KEY[key]
    dr = lift._draft(_d.today(), e, "3 × 5")
    dr["sets"], dr["reps"], dr["kg"] = "3", "5", "60"
    lift._tick(_d.today(), e, "3 × 5", False)
    assert len(ctx.db.sets_for(key, _d.today())) == 3
    week = training.this_week(ctx.db, _d.today())
    assert week[0]["key"] == key and week[0]["pr"] and week[0]["sets"] == 3
    check_tree(lift.control)
    lift._tick(_d.today(), e, "3 × 5", True)        # untick removes the sets
    assert not ctx.db.sets_for(key, _d.today())
    day = training.week_plan(ctx.db, _d.today())[today][1]
    items = [(i, lf.BY_KEY[k], s) for i, (k, s) in enumerate(day.items) if k in lf.BY_KEY]
    assert _d.today().isoformat() not in training.done_days(ctx.db)   # logging sets doesn't mark the day
    lift._mark_day(_d.today(), items, False)                      # Mark day done
    assert all(ctx.db.sets_for(e.key, _d.today()) for _, e, _ in items)
    assert _d.today().isoformat() in training.done_days(ctx.db)
    check_tree(lift.control)
    lift._mark_day(_d.today(), items, True)                       # undo: mark off, sets kept
    assert _d.today().isoformat() not in training.done_days(ctx.db) and ctx.db.sets_for_day(_d.today())
    lift._swap_day()
    ctx.page.dialogs[-1].content.controls[0].on_click(None)
    lift._swap_exercise(_d.today(), 0, 0, e)
    picker = shell.stack[-1]
    assert picker.group == e.group
    check_tree(picker.control)
    shell.close_all()


def test_own_program_editor(shell, ctx):
    from datetime import date as _d
    from calorie_app import training
    from calorie_app.mobile.own_program import DayEditor, ProgramEditor
    ctx.db.set_setting("my_workouts", '[{"id":"x","name":"Old","days":[2],"items":[["bench_press","3 × 8"]]}]')
    ctx.db.set_setting("lifting_program", "custom")
    assert training.title(ctx.db) == "My workouts"                          # earlier workouts carried over
    ed = ProgramEditor(ctx)
    shell.push(ed)
    ed.name.value = "Split"
    ed._on_name(type("E", (), {"control": ed.name})())
    ed._edit_day(0)
    day = shell.stack[-1]
    assert isinstance(day, DayEditor)
    day._set_name("Legs")
    day._added("back_squat")
    day._done()
    ed._set_biweekly("2")
    assert ed.p["weeks"][1][0]["name"] == "Legs"                            # week B starts as a copy
    ed._set_week("1")
    ed._edit_day(4)
    day = shell.stack[-1]
    day._set_name("Arms")
    day._added("db_curl")
    check_tree(day.control)
    day._done()
    check_tree(ed.control)
    ed._save()
    assert training.title(ctx.db) == "Split" and not shell.stack
    b = training.program_week(ctx.db, "B")
    assert b[0].name == "Legs" and b[4].name == "Arms" and training.program_week(ctx.db, "A")[4] is None
    shell.tab(1).refresh()
    check_tree(shell.tab(1).control)
    from calorie_app.mobile.program_screen import LibraryScreen, ProgramScreen
    prog = ProgramScreen(ctx)
    check_tree(prog.control)
    check_tree(LibraryScreen(ctx).control)


def test_update_check(tmp_path, monkeypatch):
    from calorie_app import updates
    from calorie_app.mobile import more, views
    from calorie_app.ui.common import AppContext
    page, opened = Page(), []
    ctx = AppContext(page, Database(tmp_path / "u.db"), MagicMock())
    info = {"tag": "v99.0", "notes": "New", "apk": f"{config.REPO_URL}/releases/download/v99.0/a.apk"}
    monkeypatch.setattr(updates, "fetch_latest_release", lambda: info)
    monkeypatch.setattr(views, "open_url", lambda p, url: opened.append(url))
    asyncio.run(more.check_updates(ctx))
    asyncio.run(more.check_updates(ctx))                       # the same day: not asked again
    assert len(page.dialogs) == 1 and "99.0" in page.dialogs[0].title.value
    page.dialogs[0].actions[1].on_click(None)
    assert opened == [info["apk"]]
    page.dialogs[0].actions[0].on_click(None)                  # Later: only a manual check shows it again
    ctx.db.set_setting("update_checked", "0")
    asyncio.run(more.check_updates(ctx))
    assert len(page.dialogs) == 1
    asyncio.run(more.check_updates(ctx, manual=True))
    assert len(page.dialogs) == 2
