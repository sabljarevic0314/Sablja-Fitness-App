"""Your own lifting workouts: name, weekdays, exercises (from the library or your own) with sets × reps.

Stored as JSON in the settings table ("my_workouts", "my_exercises"), so backups carry them and no database
change is needed. Choosing the program "My own workouts" puts them on the Lifting week strip and today's card.
The Windows app ignores these keys (an unknown program falls back to Full body there)."""

from __future__ import annotations

import json
import re
import uuid

import flet as ft

from .. import lifting as lf
from ..ui.common import AppContext
from . import kit

CUSTOM = "custom"                    # settings.lifting_program value for "My own workouts"
WORKOUTS, EXERCISES = "my_workouts", "my_exercises"
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DEFAULT_SETS = "3 × 8-12"


# ---- storage -------------------------------------------------------------------------------
def _load(ctx: AppContext, key: str) -> list[dict]:
    try:
        data = json.loads(ctx.settings.get(key) or "[]")
        return data if isinstance(data, list) else []
    except ValueError:
        return []


def _save(ctx: AppContext, key: str, data: list[dict]) -> None:
    ctx.db.set_setting(key, json.dumps(data, ensure_ascii=False))


def workouts(ctx: AppContext) -> list[dict]:
    return _load(ctx, WORKOUTS)


def save_workout(ctx: AppContext, w: dict) -> None:
    items = [x for x in workouts(ctx) if x["id"] != w["id"]]
    old = [x["id"] for x in workouts(ctx)]
    items.insert(old.index(w["id"]) if w["id"] in old else len(items), w)   # keep its place in the list
    _save(ctx, WORKOUTS, items)


def delete_workout(ctx: AppContext, wid: str) -> None:
    _save(ctx, WORKOUTS, [x for x in workouts(ctx) if x["id"] != wid])


def own_exercises(ctx: AppContext) -> list[lf.Exercise]:
    return [_as_exercise(x) for x in _load(ctx, EXERCISES)]


def add_own_exercise(ctx: AppContext, name: str, group: str, equipment: str) -> str:
    key = "my_" + uuid.uuid4().hex[:8]
    _save(ctx, EXERCISES, _load(ctx, EXERCISES) + [{"key": key, "name": name, "group": group, "equipment": equipment}])
    return key


def _as_exercise(x: dict) -> lf.Exercise:
    group = x.get("group") if x.get("group") in lf.GROUPS else "core"
    return lf.Exercise(key=x["key"], name=x.get("name") or "My exercise", group=group,
                       equipment=x.get("equipment") or "Bodyweight", primary=lf.GROUP_MUSCLES.get(group, ()),
                       secondary=(), steps=(), reps=DEFAULT_SETS)


def exercise(ctx: AppContext, key: str) -> lf.Exercise | None:
    """A library exercise or one of yours."""
    if key in lf.BY_KEY:
        return lf.BY_KEY[key]
    return next((e for e in own_exercises(ctx) if e.key == key), None)


def plan(ctx: AppContext) -> tuple[list[lf.Day], tuple[int | None, ...]]:
    """Your workouts as program days, and Mon..Sun -> which of them (the first one set for that day)."""
    ws = workouts(ctx)
    days = [lf.Day(w["name"], tuple((k, s) for k, s in w.get("items", []))) for w in ws]
    schedule = tuple(next((i for i, w in enumerate(ws) if d in w.get("days", [])), None) for d in range(7))
    return days, schedule


def swap_weekdays(ctx: AppContext, a: int, b: int) -> None:
    """Every workout that runs on weekday a now runs on b, and the other way round."""
    items = workouts(ctx)
    for w in items:
        days = set(w.get("days", []))
        if (a in days) != (b in days):
            days ^= {a, b}
        w["days"] = sorted(days)
    _save(ctx, WORKOUTS, items)


def workout_for(ctx: AppContext, weekday: int) -> dict | None:
    return next((w for w in workouts(ctx) if weekday in w.get("days", [])), None)


def summary(w: dict) -> str:
    days = " · ".join(WEEKDAYS[d] for d in sorted(w.get("days", []))) or "no days set"
    n = len(w.get("items", []))
    return f"{days} · {n} exercise{'s' if n != 1 else ''}"


def my_workouts_card(ctx: AppContext) -> ft.Container:
    rows = [kit.row(w["name"], summary(w), on_click=lambda e, w=w: ctx.phone.push(WorkoutEditor(ctx, w)))
            for w in workouts(ctx)]
    head = ft.Container(ft.Row([kit.muted("My workouts", weight=ft.FontWeight.W_600, expand=True),
                                kit.soft_button("New", lambda e: ctx.phone.push(WorkoutEditor(ctx)), ft.Icons.ADD)],
                               vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        padding=ft.Padding.only(left=14, top=6, right=8, bottom=2))
    if not rows:
        rows = [kit.empty_note("Build your own: pick exercises (or add your own), sets × reps and the days. "
                               "Then choose 'My own workouts' under My program.")]
    return ft.Container(ft.Column([head, *rows], spacing=0, tight=True), border_radius=16, bgcolor=kit.CARD,
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS)


# ---- editor ----------------------------------------------------------------------------------
class WorkoutEditor:
    """Name, days and exercises of one workout. The name field is never rebuilt while you type."""

    def __init__(self, ctx: AppContext, w: dict | None = None, days: list[int] | None = None, name: str = ""):
        self.ctx = ctx
        self.is_new = w is None
        self.w = json.loads(json.dumps(w)) if w else {"id": uuid.uuid4().hex[:10], "name": name, "days": list(days or []),
                                                          "items": []}
        self.name = ft.TextField(value=self.w["name"], label="Workout name", hint_text="e.g. Push day, Legs & core",
                                 dense=True, text_size=kit.HEAD, on_change=self._on_name, autofocus=self.is_new)
        self.days_box = ft.Container()
        self.list_box = ft.Container()
        self.save_btn = kit.primary_button("Save workout", self._save)
        self.frame = kit.Frame()
        self.control = self.frame.control
        self._draw_days()
        self._draw_list()
        actions = [] if self.is_new else [ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Delete workout",
                                                        on_click=self._delete)]
        self.frame.show(kit.screen(
            kit.header("New workout" if self.is_new else "Edit workout", *actions, on_back=ctx.phone.pop),
            [kit.card(self.name, kit.muted("Days", weight=ft.FontWeight.W_600), self.days_box),
             self.list_box,
             ft.Row([kit.soft_button("Add exercise", self._add, ft.Icons.ADD)]),
             kit.muted("Tap an exercise to change its sets × reps. Arrows change the order.", kit.TINY),
             ft.Container(height=8)],
            footer=self.save_btn))
        self._check()

    def _on_name(self, e) -> None:
        self.w["name"] = (e.control.value or "").strip()
        self._check()
        self.ctx.page.update()

    def _check(self) -> None:
        self.save_btn.disabled = not self.w["name"] or not self.w["items"]

    def _update(self) -> None:
        self._check()
        self.ctx.page.update()

    def _draw_days(self) -> None:
        cells = [ft.Container(kit.text(d[:2], 12, ft.FontWeight.W_600, kit.ON_ACCENT if i in self.w["days"] else None),
                              expand=True, height=36, alignment=ft.Alignment.CENTER, border_radius=10, ink=True,
                              bgcolor=kit.ACCENT if i in self.w["days"] else None,
                              on_click=lambda e, i=i: self._toggle_day(i)) for i, d in enumerate(WEEKDAYS)]
        self.days_box.content = ft.Container(ft.Row(cells, spacing=2), padding=3, border_radius=13,
                                             bgcolor=ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE))

    def _toggle_day(self, i: int) -> None:
        days = set(self.w["days"])
        days ^= {i}
        self.w["days"] = sorted(days)
        self._draw_days()
        self._update()

    def _draw_list(self) -> None:
        rows = []
        n = len(self.w["items"])
        for i, (key, sets) in enumerate(self.w["items"]):
            e = exercise(self.ctx, key)
            name = e.name if e else "(removed exercise)"
            rows.append(ft.Container(ft.Row([
                ft.Column([kit.bold(name, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), kit.muted(sets)],
                          spacing=0, tight=True, expand=True),
                ft.IconButton(ft.Icons.ARROW_UPWARD, icon_size=18, tooltip="Move up", disabled=i == 0,
                              on_click=lambda ev, i=i: self._move(i, -1)),
                ft.IconButton(ft.Icons.ARROW_DOWNWARD, icon_size=18, tooltip="Move down", disabled=i == n - 1,
                              on_click=lambda ev, i=i: self._move(i, 1)),
                ft.IconButton(ft.Icons.CLOSE, icon_size=18, tooltip="Remove", on_click=lambda ev, i=i: self._remove(i)),
            ], spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.only(left=14, top=4, right=2, bottom=4), ink=True,
                on_click=lambda ev, i=i: self._edit_sets(i)))
        self.list_box.content = kit.list_card(rows, "Exercises") if rows else \
            kit.card(kit.empty_note("No exercises yet - tap 'Add exercise'."))

    def _move(self, i: int, d: int) -> None:
        items = self.w["items"]
        items[i], items[i + d] = items[i + d], items[i]
        self._draw_list()
        self._update()

    def _remove(self, i: int) -> None:
        self.w["items"].pop(i)
        self._draw_list()
        self._update()

    def _add(self, e=None) -> None:
        self.ctx.phone.push(ExercisePicker(self.ctx, self._added))

    def _added(self, key: str) -> None:
        e = exercise(self.ctx, key)
        self.w["items"].append([key, e.reps if e else DEFAULT_SETS])
        self._draw_list()
        self._check()

    def _edit_sets(self, i: int) -> None:
        key, sets = self.w["items"][i]
        field = ft.TextField(value=sets, label="Sets × reps", hint_text="e.g. 3 × 10, 4 × 6-8, 3 × 30 s",
                             autofocus=True)

        def save(ev):
            value = (field.value or "").strip()
            if value:
                self.w["items"][i][1] = re.sub(r"(\d)\s*[xX]\s*(\d)", r"\1 × \2", value)   # 3x10 -> 3 × 10
                self.ctx.page.pop_dialog()
                self._draw_list()
                self._update()
        field.on_submit = save
        e = exercise(self.ctx, key)
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text(e.name if e else "Exercise"), content=field,
            actions=[ft.TextButton("Cancel", on_click=lambda ev: self.ctx.page.pop_dialog()),
                     ft.FilledButton("Save", on_click=save)]))

    def _save(self, e=None) -> None:
        if not self.w["name"] or not self.w["items"]:
            return
        save_workout(self.ctx, self.w)
        tip = "" if self.ctx.settings.get("lifting_program") == CUSTOM else \
            " - choose 'My own workouts' under My program to train it"
        self.ctx.toast(f"Saved '{self.w['name']}'{tip}")
        self.ctx.data_changed()
        self.ctx.phone.pop()

    def _delete(self, e=None) -> None:
        from ..ui.common import confirm

        def yes():
            delete_workout(self.ctx, self.w["id"])
            self.ctx.data_changed()
            self.ctx.phone.pop()
        confirm(self.ctx, f"Delete '{self.w['name']}'?", "Your logged sets stay; only this workout plan goes.", yes)


# ---- picking an exercise -------------------------------------------------------------------
class ExercisePicker:
    """Search the library or create your own exercise; the choice goes to on_pick and the page closes."""

    def __init__(self, ctx: AppContext, on_pick):
        self.ctx, self.on_pick = ctx, on_pick
        self.query, self.group = "", None
        self.search_field = kit.search_box("Search exercises or muscles", on_change=self._on_query)
        self.results = ft.Column(spacing=0, tight=True)
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def refresh(self) -> None:
        groups = kit.chips([kit.chip("All", self.group is None, lambda e: self._group(None))] +
                           [kit.chip(n, g == self.group, lambda e, g=g: self._group(g)) for g, n in lf.GROUPS.items()])
        self._fill()
        self.frame.show(kit.screen(kit.header("Add exercise", on_back=self.ctx.phone.pop), [
            self.search_field, groups,
            ft.Row([kit.soft_button("Create my own exercise", self._create, ft.Icons.ADD)]),
            kit.list_card([self.results]), ft.Container(height=8)]))

    def _fill(self) -> None:
        q = self.query.lower().split()
        mine = [e for e in own_exercises(self.ctx) if (not self.group or e.group == self.group)
                and all(w in e.name.lower() for w in q)]
        rows: list[ft.Control] = []
        if mine:
            rows.append(ft.Container(kit.muted("Your exercises", weight=ft.FontWeight.W_600),
                                     padding=ft.Padding.only(left=14, top=10, right=14, bottom=2)))
            rows += [kit.row(e.name, f"{lf.GROUPS[e.group]} · {e.equipment}", on_click=lambda ev, e=e: self._pick(e.key))
                     for e in mine]
        found = lf.search(self.query, self.group)
        if found:
            rows.append(ft.Container(kit.muted("Library", weight=ft.FontWeight.W_600),
                                     padding=ft.Padding.only(left=14, top=10, right=14, bottom=2)))
            rows += [kit.row(e.name, f"{lf.GROUPS[e.group]} · {e.equipment} · {e.level}",
                             on_click=lambda ev, e=e: self._pick(e.key)) for e in found]
        self.results.controls = rows or [kit.empty_note("Nothing found - create your own exercise above.")]

    def _on_query(self, e) -> None:
        self.query = e.control.value or ""
        self._fill()
        self.ctx.page.update()

    def _group(self, g) -> None:
        self.group = g
        self.refresh()
        self.ctx.page.update()

    def _pick(self, key: str) -> None:
        self.ctx.phone.pop()
        self.on_pick(key)
        self.ctx.page.update()

    def _create(self, e=None) -> None:
        name = ft.TextField(label="Name", value=self.query.strip().capitalize(), autofocus=True,
                            hint_text="e.g. Landmine press")
        group = ft.Dropdown(label="Main muscle group", value=self.group or "chest", dense=True,
                            options=[ft.DropdownOption(g, n) for g, n in lf.GROUPS.items()])
        equip = ft.Dropdown(label="Equipment", value="Dumbbell", dense=True,
                            options=[ft.DropdownOption(x, x) for x in lf.EQUIPMENT])
        error = ft.Text("", color=ft.Colors.ERROR, size=12)

        def save(ev):
            if not (name.value or "").strip():
                error.value = "Give it a name."
                self.ctx.page.update()
                return
            key = add_own_exercise(self.ctx, name.value.strip(), group.value, equip.value)
            self.ctx.page.pop_dialog()
            self._pick(key)
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Your own exercise"),
            content=ft.Column([name, group, equip, error], tight=True, spacing=10, width=360),
            actions=[ft.TextButton("Cancel", on_click=lambda ev: self.ctx.page.pop_dialog()),
                     ft.FilledButton("Add", on_click=save)]))
