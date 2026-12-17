"""Exercises you add yourself (settings "my_exercises", JSON) and the page for picking an exercise.
Your own programs live in calorie_app/training.py; the editor is mobile/own_program.py."""

from __future__ import annotations

import json
import uuid

import flet as ft

from .. import lifting as lf
from ..ui.common import AppContext
from . import kit

EXERCISES = "my_exercises"
DEFAULT_SETS = "3 × 8-12"


def _load(ctx: AppContext) -> list[dict]:
    try:
        data = json.loads(ctx.settings.get(EXERCISES) or "[]")
        return data if isinstance(data, list) else []
    except ValueError:
        return []


def own_exercises(ctx: AppContext) -> list[lf.Exercise]:
    return [_as_exercise(x) for x in _load(ctx)]


def add_own_exercise(ctx: AppContext, name: str, group: str, equipment: str) -> str:
    key = "my_" + uuid.uuid4().hex[:8]
    ctx.db.set_setting(EXERCISES, json.dumps(_load(ctx) + [{"key": key, "name": name, "group": group,
                                                            "equipment": equipment}], ensure_ascii=False))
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


class ExercisePicker:
    """Search the library or create your own exercise; the choice goes to on_pick and the page closes."""

    def __init__(self, ctx: AppContext, on_pick, group: str | None = None, title: str = "Add exercise"):
        self.ctx, self.on_pick, self.title = ctx, on_pick, title
        self.query, self.group = "", group
        self.search_field = kit.search_box("Search exercises or muscles", on_change=self._on_query)
        self.results = ft.Column(spacing=0, tight=True)
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def refresh(self) -> None:
        groups = kit.chips([kit.chip("All", self.group is None, lambda e: self._group(None))] +
                           [kit.chip(n, g == self.group, lambda e, g=g: self._group(g)) for g, n in lf.GROUPS.items()])
        self._fill()
        self.frame.show(kit.screen(kit.header(self.title, on_back=self.ctx.phone.pop), [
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
