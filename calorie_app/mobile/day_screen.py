"""One weekday of your lifting week: what to do that day, plus swapping it with another day."""

from __future__ import annotations

import flet as ft

from . import kit, my_workouts
from .fitness import DAY_NAMES, current_plan, reset_week, swap_days
from ..ui.common import AppContext


class DayScreen:
    def __init__(self, ctx: AppContext, weekday: int):
        self.ctx, self.weekday = ctx, weekday
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def refresh_on_data(self) -> None:   # called by the shell after any data change
        self.refresh()
        self.ctx.page.update()

    def refresh(self) -> None:
        ctx, d = self.ctx, self.weekday
        title, level, days, schedule = current_plan(ctx)
        custom = ctx.settings.get("lifting_program") == my_workouts.CUSTOM
        idx = schedule[d] if schedule else 0
        day = days[idx] if idx is not None and idx < len(days) else None
        body: list[ft.Control] = []
        if day is None:
            body.append(kit.card(kit.text("Rest day", 18, ft.FontWeight.W_700),
                                 kit.muted("Nothing planned. Muscles grow while they rest.")))
        else:
            rows = []
            for k, sets in day.items:
                e = my_workouts.exercise(ctx, k)
                if e:
                    rows.append(kit.row(e.name, f"{sets} · {e.equipment}",
                                        on_click=lambda ev, e=e, s=sets: self._open(e, s)))
            body.append(kit.list_card(rows, f"{day.name} · {len(rows)} exercises") if rows else
                        kit.card(kit.empty_note("No exercises in this workout yet.")))
        if custom:
            w = my_workouts.workout_for(ctx, d)
            if w:
                body.append(ft.Row([kit.soft_button("Edit exercises", lambda e, w=w: ctx.phone.push(
                    my_workouts.WorkoutEditor(ctx, w)), ft.Icons.EDIT)]))
            else:
                body.append(ft.Row([kit.soft_button(f"Add exercises for {DAY_NAMES[d]}", lambda e: ctx.phone.push(
                    my_workouts.WorkoutEditor(ctx, days=[d], name=DAY_NAMES[d])), ft.Icons.ADD)]))
        if schedule is not None:
            chips = kit.chips([kit.chip(DAY_NAMES[i][:3], False, lambda e, i=i: self._swap(i))
                               for i in range(7) if i != d])
            body += [kit.muted("Swap this day with", weight=ft.FontWeight.W_600), chips]
            if not custom and ctx.settings.get("lifting_week"):
                body.append(ft.Row([kit.soft_button("Reset week to the program's order", self._reset, ft.Icons.RESTORE)]))
        body.append(ft.Container(height=8))
        self.frame.show(kit.screen(kit.header(DAY_NAMES[d], sub=title, on_back=ctx.phone.pop), body))

    def _swap(self, other: int) -> None:
        swap_days(self.ctx, self.weekday, other)
        self.ctx.phone.pop()
        self.ctx.toast(f"Swapped {DAY_NAMES[self.weekday]} and {DAY_NAMES[other]}")

    def _reset(self, e=None) -> None:
        reset_week(self.ctx)

    def _open(self, e, sets: str) -> None:
        from .exercise_screen import ExerciseScreen
        self.ctx.phone.push(ExerciseScreen(self.ctx, e, sets))
