"""Personal records: the best per exercise, each exercise's history, and the form to add one."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import flet as ft

from .. import records
from ..ui.common import AppContext, confirm
from ..units import weight_input_to_kg
from . import kit, my_workouts


def _imperial(ctx: AppContext) -> bool:
    return ctx.settings.get("units") == "imperial"


def _when(day: str) -> str:
    d = date.fromisoformat(day)
    return f"{d.day} {d:%b %Y}"


def _rows(ctx: AppContext, limit: int | None = None) -> list[ft.Control]:
    return [kit.row(r["name"], f"{_when(r['date'])} · {n} entr{'ies' if n != 1 else 'y'}",
                    trailing=kit.bold(records.value_text(r, _imperial(ctx)), kit.SMALL),
                    on_click=lambda e, k=r["exercise"]: ctx.phone.push(RecordsScreen(ctx, k)))
            for r, n in records.best(records.load(ctx.db))[:limit]]


class RecordsScreen:
    """All exercises with their best, or (key given) one exercise's entries."""

    def __init__(self, ctx: AppContext, key: str | None = None):
        self.ctx, self.key = ctx, key
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def refresh_on_data(self) -> None:
        self.refresh()
        self.ctx.page.update()

    def refresh(self) -> None:
        ctx = self.ctx
        title, sub = "Personal records", None
        if self.key is None:
            rows = _rows(ctx)
        else:
            mine = [r for r in records.load(ctx.db) if r["exercise"] == self.key]
            if mine:
                title, sub = mine[0]["name"], "Personal records"
            rows = [kit.row(records.value_text(r, _imperial(ctx)),
                            _when(r["date"]) + (f" · {r['note']}" if r["note"] else ""),
                            trailing=ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=20, tooltip="Delete",
                                                   on_click=lambda e, r=r: self._delete(r))) for r in mine]
        self.frame.show(kit.screen(
            kit.header(title, sub=sub, on_back=ctx.phone.pop),
            [kit.list_card(rows) if rows else kit.card(kit.empty_note("No records yet.")), ft.Container(height=8)],
            footer=kit.primary_button("Add record", lambda e: ctx.phone.push(RecordForm(ctx, self.key)))))

    def _delete(self, r: dict) -> None:
        def yes():
            records.delete(self.ctx.db, r["id"])
            self.ctx.data_changed()
            self.ctx.page.update()
        confirm(self.ctx, "Delete this record?",
                f"{r['name']}: {records.value_text(r, _imperial(self.ctx))}, {_when(r['date'])}", yes)


class RecordForm:
    """Exercise, weight and/or reps, date, note. The text fields are never rebuilt while you type."""

    def __init__(self, ctx: AppContext, key: str | None = None):
        self.ctx, self.key = ctx, key
        self.day = date.today()
        self.unit = "lb" if _imperial(ctx) else "kg"
        number = dict(dense=True, text_size=kit.HEAD, keyboard_type=ft.KeyboardType.NUMBER, expand=True)
        self.weight = ft.TextField(label=f"Weight ({self.unit})", **number)
        self.reps = ft.TextField(label="Reps", hint_text="1", **number)
        self.note = ft.TextField(label="Note (optional)", dense=True, expand=True)
        self.error = ft.Text("", color=ft.Colors.ERROR, size=12)
        self.ex_box, self.day_box = ft.Container(), ft.Container()
        self.frame = kit.Frame()
        self.control = self.frame.control
        self._draw_exercise()
        self._draw_day()
        self.frame.show(kit.screen(
            kit.header("Add record", on_back=ctx.phone.pop),
            [self.ex_box, kit.card(ft.Row([self.weight, self.reps], spacing=8),
                                   kit.muted("Leave the weight empty for bodyweight records.", kit.TINY),
                                   self.day_box, ft.Row([self.note]), self.error)],
            footer=kit.primary_button("Save record", self._save)))

    def _draw_exercise(self) -> None:
        e = my_workouts.exercise(self.ctx, self.key) if self.key else None
        self.ex_box.content = kit.list_card([kit.row(e.name if e else "Choose exercise", "Exercise",
                                                     on_click=self._choose)])

    def _choose(self, e=None) -> None:
        self.ctx.phone.push(my_workouts.ExercisePicker(self.ctx, self._chosen))

    def _chosen(self, key: str) -> None:
        self.key = key
        self._draw_exercise()

    def _draw_day(self) -> None:
        today = date.today()
        quick = [("Today", today), ("Yesterday", today - timedelta(days=1))]
        chips = [kit.chip(label, self.day == d, lambda e, d=d: self._set_day(d)) for label, d in quick]
        other = self.day not in [d for _, d in quick]
        chips.append(kit.chip(f"{self.day.day} {self.day:%b %Y}" if other else "Other date", other, self._pick_day,
                              icon=ft.Icons.CALENDAR_MONTH))
        self.day_box.content = kit.chips(chips)

    def _set_day(self, d: date) -> None:
        self.day = d
        self._draw_day()
        self.ctx.page.update()

    def _pick_day(self, e=None) -> None:
        def changed(ev):
            v = ev.control.value
            if v is not None:
                self._set_day((v.astimezone() if v.tzinfo else v).date() if isinstance(v, datetime) else v)
        self.ctx.page.show_dialog(ft.DatePicker(
            value=datetime(self.day.year, self.day.month, self.day.day), first_date=datetime(1990, 1, 1),
            last_date=datetime.now(), help_text="Date of the record", on_change=changed))

    def _save(self, e=None) -> None:
        ex = my_workouts.exercise(self.ctx, self.key) if self.key else None
        try:
            weight = float((self.weight.value or "0").replace(",", "."))
            reps = int((self.reps.value or "0").strip())
            if not 0 <= weight < 2000 or not 0 <= reps < 10000:
                raise ValueError
        except ValueError:
            weight = reps = -1
        if not ex:
            self.error.value = "Choose an exercise first."
        elif weight < 0:
            self.error.value = "Weight and reps must be numbers."
        elif not weight and not reps:
            self.error.value = "Enter a weight, reps or both."
        else:
            kg = weight_input_to_kg(weight, self.unit) if weight else None
            records.add(self.ctx.db, ex.key, ex.name, kg, reps or None, self.day.isoformat(),
                        (self.note.value or "").strip())
            self.ctx.toast(f"Record saved: {ex.name}")
            self.ctx.data_changed()
            self.ctx.phone.pop()
            return
        self.ctx.page.update()
