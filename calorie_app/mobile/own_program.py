"""Make your own program: name, weekly or every two weeks (week A / week B), and a named session with its
exercises for each day you train. Text fields are never rebuilt while you type."""

from __future__ import annotations

import copy
import re

import flet as ft

from .. import training
from ..ui.common import AppContext, confirm
from . import kit
from .my_workouts import ExercisePicker, exercise

DAY_NAMES = training.DAY_NAMES
NAMES = ["Legs", "Arms", "Chest", "Back", "Shoulders", "Push", "Pull", "Upper body", "Lower body", "Full body"]


class ProgramEditor:
    def __init__(self, ctx: AppContext, p: dict | None = None):
        self.ctx = ctx
        self.is_new = p is None
        self.p = copy.deepcopy(p) if p else training.new_program()
        self.week = 0
        self.name = ft.TextField(value=self.p["name"], label="Program name", hint_text="e.g. My split",
                                 dense=True, text_size=kit.HEAD, expand=True, on_change=self._on_name)
        self.box = ft.Column(spacing=kit.GAP, tight=True)
        self.save_btn = kit.primary_button("Save program", self._save)
        self.frame = kit.Frame()
        self.control = self.frame.control
        self._draw()
        actions = [] if self.is_new else [ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Delete program",
                                                        on_click=self._delete)]
        self.frame.show(kit.screen(
            kit.header("New program" if self.is_new else "Edit program", *actions, on_back=ctx.phone.pop),
            [kit.card(ft.Row([self.name])), self.box, ft.Container(height=8)], footer=self.save_btn))

    def _on_name(self, e) -> None:
        self.p["name"] = (e.control.value or "").strip()
        self._check()
        self.ctx.page.update()

    def _check(self) -> None:
        weeks = self.p["weeks"][:2 if self.p["biweekly"] else 1]
        self.save_btn.disabled = not self.p["name"] or not any(any(w) for w in weeks)

    def _draw(self) -> None:
        bi = self.p["biweekly"]
        repeat = ft.Row([kit.muted("Repeats", weight=ft.FontWeight.W_600, expand=True),
                         kit.segmented([("1", "Every week"), ("2", "Every 2 weeks")], "2" if bi else "1",
                                       self._set_biweekly)], vertical_alignment=ft.CrossAxisAlignment.CENTER)
        parts: list[ft.Control] = [repeat]
        if bi:
            parts += [ft.Row([kit.muted("Editing", weight=ft.FontWeight.W_600, expand=True),
                              kit.segmented([("0", "Week A"), ("1", "Week B")], str(self.week), self._set_week)],
                             vertical_alignment=ft.CrossAxisAlignment.CENTER),
                      kit.muted("Weeks A and B take turns, so you change exercises every other week.", kit.TINY)]
        rows = []
        for d in range(7):
            s = self.p["weeks"][self.week][d]
            n = len(s["items"]) if s else 0
            rows.append(kit.row(f"{DAY_NAMES[d]} · {s['name']}" if s else DAY_NAMES[d],
                                f"{n} exercise{'s' if n != 1 else ''}" if s else "Rest · tap to add a session",
                                on_click=lambda e, d=d: self._edit_day(d),
                                trailing=None if s else ft.Icon(ft.Icons.ADD, size=20, color=kit.ACCENT)))
        self.box.controls = [kit.card(*parts, spacing=8),
                             kit.list_card(rows, f"Week {'AB'[self.week]}" if bi else "Your week")]
        if bi:
            other = 1 - self.week
            self.box.controls.append(ft.Row([kit.soft_button(f"Copy week {'AB'[self.week]} to week {'AB'[other]}",
                                                             self._copy, ft.Icons.CONTENT_COPY)]))
        self._check()

    def _update(self) -> None:
        self._draw()
        self.ctx.page.update()

    def _set_biweekly(self, v: str) -> None:
        self.p["biweekly"] = v == "2"
        if not self.p["biweekly"]:
            self.week = 0
        elif not any(self.p["weeks"][1]):
            self.p["weeks"][1] = copy.deepcopy(self.p["weeks"][0])   # start week B as a copy to change
        self._update()

    def _set_week(self, v: str) -> None:
        self.week = int(v)
        self._update()

    def _copy(self, e=None) -> None:
        other = 1 - self.week
        self.p["weeks"][other] = copy.deepcopy(self.p["weeks"][self.week])
        self.ctx.toast(f"Copied to week {'AB'[other]}")
        self._update()

    def _edit_day(self, d: int) -> None:
        def done(session):
            self.p["weeks"][self.week][d] = session
            self._draw()
        self.ctx.phone.push(DayEditor(self.ctx, self.p["weeks"][self.week][d], d, done,
                                      f" · week {'AB'[self.week]}" if self.p["biweekly"] else ""))

    def _save(self, e=None) -> None:
        if self.save_btn.disabled:
            return
        training.save_program(self.ctx.db, self.p)
        self.ctx.db.set_setting("lifting_program", training.OWN + self.p["id"])
        self.ctx.toast(f"Saved '{self.p['name']}' - it's now your program")
        self.ctx.data_changed()
        self.ctx.phone.pop()

    def _delete(self, e=None) -> None:
        def yes():
            training.delete_program(self.ctx.db, self.p["id"])
            self.ctx.data_changed()
            self.ctx.phone.pop()
        confirm(self.ctx, f"Delete '{self.p['name']}'?", "Your logged sets stay; only this program goes.", yes)


class DayEditor:
    """One day's session: name and exercises with sets × reps. 'Done' hands it back; 'Rest day' clears it."""

    def __init__(self, ctx: AppContext, session: dict | None, d: int, on_done, week_label: str = ""):
        self.ctx, self.on_done = ctx, on_done
        self.s = copy.deepcopy(session) if session else {"name": "", "items": []}
        self.name = ft.TextField(value=self.s["name"], label="Session name", hint_text="e.g. Legs",
                                 dense=True, text_size=kit.HEAD, expand=True, on_change=self._on_name)
        self.list_box = ft.Container()
        self.done_btn = kit.primary_button("Done", self._done)
        self.frame = kit.Frame()
        self.control = self.frame.control
        self._draw()
        actions = [ft.TextButton("Rest day", on_click=self._rest)] if session else []
        self.frame.show(kit.screen(
            kit.header(DAY_NAMES[d] + week_label, *actions, on_back=ctx.phone.pop),
            [kit.card(ft.Row([self.name]), kit.chips([kit.chip(n, on_click=lambda e, n=n: self._set_name(n))
                                                      for n in NAMES])),
             self.list_box,
             ft.Row([kit.soft_button("Add exercise", self._add, ft.Icons.ADD)]),
             kit.muted("Tap an exercise to change its sets × reps. Arrows change the order.", kit.TINY),
             ft.Container(height=8)],
            footer=self.done_btn))

    def _on_name(self, e) -> None:
        self.s["name"] = (e.control.value or "").strip()
        self._check()
        self.ctx.page.update()

    def _set_name(self, n: str) -> None:
        self.s["name"] = self.name.value = n
        self._check()
        self.ctx.page.update()

    def _check(self) -> None:
        self.done_btn.disabled = not self.s["name"] or not self.s["items"]

    def _draw(self) -> None:
        rows = []
        n = len(self.s["items"])
        for i, (key, sets) in enumerate(self.s["items"]):
            e = exercise(self.ctx, key)
            rows.append(ft.Container(ft.Row([
                ft.Column([kit.bold(e.name if e else "(removed exercise)", max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS), kit.muted(sets)],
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
        self._check()

    def _update(self) -> None:
        self._draw()
        self.ctx.page.update()

    def _move(self, i: int, d: int) -> None:
        items = self.s["items"]
        items[i], items[i + d] = items[i + d], items[i]
        self._update()

    def _remove(self, i: int) -> None:
        self.s["items"].pop(i)
        self._update()

    def _add(self, e=None) -> None:
        self.ctx.phone.push(ExercisePicker(self.ctx, self._added))

    def _added(self, key: str) -> None:
        e = exercise(self.ctx, key)
        self.s["items"].append([key, e.reps if e else "3 × 8-12"])
        self._draw()

    def _edit_sets(self, i: int) -> None:
        key, sets = self.s["items"][i]
        field = ft.TextField(value=sets, label="Sets × reps", hint_text="e.g. 3 × 10, 4 × 6-8, 3 × 30 s",
                             autofocus=True)

        def save(ev):
            value = (field.value or "").strip()
            if value:
                self.s["items"][i][1] = re.sub(r"(\d)\s*[xX]\s*(\d)", r"\1 × \2", value)   # 3x10 -> 3 × 10
                self.ctx.page.pop_dialog()
                self._update()
        field.on_submit = save
        e = exercise(self.ctx, key)
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text(e.name if e else "Exercise"), content=field,
            actions=[ft.TextButton("Cancel", on_click=lambda ev: self.ctx.page.pop_dialog()),
                     ft.FilledButton("Save", on_click=save)]))

    def _done(self, e=None) -> None:
        if self.done_btn.disabled:
            return
        self.on_done(self.s)
        self.ctx.phone.pop()

    def _rest(self, e=None) -> None:
        self.on_done(None)
        self.ctx.phone.pop()
