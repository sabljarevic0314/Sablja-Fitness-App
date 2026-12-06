"""Lifting: this week at a glance, today's workout to tick off, then program and exercise library."""

from __future__ import annotations

import json
from datetime import date, timedelta

import flet as ft

from .. import lifting as lf
from ..ui.common import AppContext
from . import kit, my_workouts

WEEKDAYS = ["M", "T", "W", "T", "F", "S", "S"]
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _plan_key(ctx: AppContext) -> str:
    s = ctx.settings
    level = s.get("lifting_level") if s.get("lifting_level") in lf.LEVELS else "Beginner"
    return f"{s.get('lifting_program') or 'full_body'}|{level}"


def current_plan(ctx: AppContext):
    """(program title, level, list of Day, schedule Mon..Sun or None for a single focus day).
    A week you shuffled by dragging (setting "lifting_week") replaces the program's own weekday layout."""
    from ..ui.lifting import FOCUS
    s = ctx.settings
    level = s.get("lifting_level") if s.get("lifting_level") in lf.LEVELS else "Beginner"
    key = s.get("lifting_program") or "full_body"
    if key == FOCUS:
        group = s.get("lifting_focus") if s.get("lifting_focus") in lf.GROUPS else "chest"
        return f"Single muscle group · {lf.GROUPS[group]}", level, [lf.focus_day(group)], None
    if key == my_workouts.CUSTOM:
        days, schedule = my_workouts.plan(ctx)
        return "My own workouts", level, days, schedule
    prog = lf.PROGRAM_BY_KEY.get(key) or lf.PROGRAM_BY_KEY["full_body"]
    days, schedule = prog.plan(level)
    try:
        saved = json.loads(s.get("lifting_week") or "{}")
        if saved.get("k") == _plan_key(ctx) and len(saved["s"]) == 7 and                 all(x is None or (isinstance(x, int) and 0 <= x < len(days)) for x in saved["s"]):
            schedule = tuple(saved["s"])
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return prog.title, level, list(days), schedule


def swap_days(ctx: AppContext, a: int, b: int) -> None:
    """Swap what you train on weekdays a and b (0 = Monday)."""
    if a == b:
        return
    if ctx.settings.get("lifting_program") == my_workouts.CUSTOM:
        my_workouts.swap_weekdays(ctx, a, b)
    else:
        schedule = list(current_plan(ctx)[3] or [])
        if len(schedule) != 7:
            return
        schedule[a], schedule[b] = schedule[b], schedule[a]
        ctx.db.set_setting("lifting_week", json.dumps({"k": _plan_key(ctx), "s": schedule}))
    ctx.data_changed()


def reset_week(ctx: AppContext) -> None:
    ctx.db.set_setting("lifting_week", "")
    ctx.data_changed()


class FitnessScreen:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def _plan(self):
        return current_plan(self.ctx)

    # ---- rendering -------------------------------------------------------------------------
    def refresh(self) -> None:
        title, level, days, schedule = self._plan()
        today = date.today().weekday()
        idx = 0 if schedule is None else schedule[today]
        day = days[idx] if idx is not None else None
        done = {r["exercise_key"] for r in self.ctx.db.sets_for_day(date.today())}
        body: list[ft.Control] = []
        if schedule is not None:
            monday = date.today() - timedelta(days=today)
            trained = {(date.fromisoformat(d) - monday).days for d in self.ctx.db.lifting_days(monday, date.today())}
            body.append(self._week(schedule, today, trained))
            body.append(kit.muted("Tap a day to see or edit it · hold and drag a day onto another to swap", kit.TINY))
        custom = self.ctx.settings.get("lifting_program") == my_workouts.CUSTOM
        if custom and not days:
            body.append(kit.card(kit.text("No workouts yet", 18, ft.FontWeight.W_700),
                                 kit.muted("Create your first workout below: name it, pick the days and exercises.")))
        else:
            body.append(self._today_card(day, level, done))
        body.append(my_workouts.my_workouts_card(self.ctx))
        body.append(kit.list_card([
            kit.row("My program", title if custom else f"{title} · {level}", on_click=self._open_program),
            kit.row("Exercise library", "100 exercises with step-by-step pictures", on_click=self._open_library),
        ]))
        progress = self._progress()
        if progress:
            body.append(progress)
        body.append(ft.Container(height=8))
        self.frame.show(kit.screen(kit.header("Lifting"), body))

    def _week(self, schedule, today: int, trained: set[int]) -> ft.Container:
        cells = []
        for i, idx in enumerate(schedule):
            is_today, train, did = i == today, idx is not None, i in trained
            dot = ft.Container(kit.text(chr(65 + idx) if train else "·", 12, ft.FontWeight.W_700,
                                        kit.ON_ACCENT if is_today else None),
                               width=34, height=34, border_radius=17, alignment=ft.Alignment.CENTER,
                               bgcolor=kit.ACCENT if is_today else kit.SOFT if did else None,
                               border=ft.Border.all(2, kit.ACCENT if is_today or did else kit.LINE if not train
                                                    else ft.Colors.with_opacity(0.5, kit.ACCENT)))
            cell = ft.Column([kit.muted(WEEKDAYS[i], kit.TINY), dot], spacing=4, tight=True,
                             horizontal_alignment=ft.CrossAxisAlignment.CENTER)
            tap = ft.Container(cell, ink=True, border_radius=12, padding=ft.Padding.symmetric(vertical=2),
                               on_click=lambda e, i=i: self._open_day(i))
            drag = ft.Draggable(group="week", data=i, content=tap, content_feedback=ft.Container(
                dot, opacity=0.9))
            cells.append(ft.Container(ft.DragTarget(group="week", content=drag, data=i,
                                                    on_accept=self._dropped), expand=True,
                                      alignment=ft.Alignment.CENTER))
        return ft.Container(ft.Row(cells, spacing=0), padding=ft.Padding.symmetric(horizontal=8, vertical=12),
                            border_radius=16, bgcolor=kit.CARD)

    def _dropped(self, e) -> None:
        src = getattr(e, "src", None)
        a, b = getattr(src, "data", None), e.control.data
        if isinstance(a, int) and isinstance(b, int) and a != b:
            swap_days(self.ctx, a, b)
            self.ctx.page.update()
            self.ctx.toast(f"Swapped {DAY_NAMES[a]} and {DAY_NAMES[b]}")

    def _open_day(self, i: int) -> None:
        from .day_screen import DayScreen
        self.ctx.phone.push(DayScreen(self.ctx, i))

    def _today_card(self, day, level: str, done: set[str]) -> ft.Container:
        weekday = DAY_NAMES[date.today().weekday()].upper()
        if day is None:
            return kit.card(kit.text(f"TODAY · {weekday}", 12, ft.FontWeight.W_600, kit.ACCENT),
                            kit.text("Rest day", 18, ft.FontWeight.W_700),
                            kit.muted("Muscles repair and grow on rest days. A walk, mobility work or light cardio "
                                      "is great today."))
        items = [(e, sets) for k, sets in day.items if (e := my_workouts.exercise(self.ctx, k))]
        n_done = sum(1 for e, _ in items if e.key in done)
        rows = []
        for e, sets in items:
            is_done = e.key in done
            tick = ft.Container(ft.Icon(ft.Icons.CHECK, size=14, color=kit.ON_ACCENT) if is_done else None,
                                width=26, height=26, border_radius=13, alignment=ft.Alignment.CENTER,
                                bgcolor=kit.ACCENT if is_done else None,
                                border=ft.Border.all(2, kit.ACCENT if is_done else kit.LINE))
            rows.append(kit.row(e.name, f"{sets} · {e.equipment}", trailing=tick, chevron=False,
                                on_click=lambda ev, e=e, s=sets: self._open(e, s)))
        if n_done == 0:
            label = "Start workout"
        elif n_done == len(items):
            label = "Workout done - nice work"
        else:
            label = f"Continue · {n_done} of {len(items)} done"
        nxt = next(((e, s) for e, s in items if e.key not in done), None)
        head = ft.Container(ft.Column([
            kit.text(f"TODAY · {weekday}", 12, ft.FontWeight.W_600, kit.ACCENT),
            kit.text(day.name, 18, ft.FontWeight.W_700),
            kit.muted(f"{len(items)} exercises · {level} · tap one to log your sets"),
        ], spacing=2, tight=True), padding=ft.Padding.only(left=14, top=14, right=14, bottom=6))
        start = ft.Container(kit.primary_button(label, (lambda e: self._open(*nxt)) if nxt else None,
                                                disabled=nxt is None),
                             padding=ft.Padding.only(left=14, top=8, right=14, bottom=14))
        return ft.Container(ft.Column([head, *[ft.Column([ft.Divider(height=1, color=kit.LINE), r], spacing=0)
                                               for r in rows], start], spacing=0, tight=True),
                            border_radius=16, bgcolor=kit.CARD, clip_behavior=ft.ClipBehavior.ANTI_ALIAS)

    # ---- actions ---------------------------------------------------------------------------
    def _open(self, e: lf.Exercise, sets: str) -> None:
        from .exercise_screen import ExerciseScreen
        self.ctx.phone.push(ExerciseScreen(self.ctx, e, sets))

    def _progress(self) -> ft.Container | None:
        """Every exercise you trained: last session and how much stronger (estimated 1-rep max)."""
        from ..ui.sets import session_best, summary
        db, imperial = self.ctx.db, self.ctx.settings.get("units") == "imperial"
        rows = []
        for key in db.trained_exercises()[:12]:
            e = my_workouts.exercise(self.ctx, key)
            if not e:
                continue
            by_day: dict[str, list] = {}
            for r in db.sets_for(key):
                by_day.setdefault(r["day"], []).append(r)
            days = sorted(by_day)
            first, last = session_best(by_day[days[0]]), session_best(by_day[days[-1]])
            trend = f"{(last - first) / first * 100:+.0f} %" if first and len(days) > 1 else "new"
            rows.append(kit.row(e.name, f"{date.fromisoformat(days[-1]):%d %b}: {summary(by_day[days[-1]], imperial)}"
                                        f" · {len(days)} session(s)",
                                trailing=kit.bold(trend, kit.SMALL, color=ft.Colors.GREEN_600
                                                  if trend.startswith("+") and trend != "+0 %" else None),
                                on_click=lambda ev, e=e: self._open(e, e.reps)))
        return kit.list_card(rows, "Your progress") if rows else None

    def _open_program(self, e=None) -> None:
        from .program_screen import ProgramScreen
        self.ctx.phone.push(ProgramScreen(self.ctx))

    def _open_library(self, e=None) -> None:
        from .program_screen import LibraryScreen
        self.ctx.phone.push(LibraryScreen(self.ctx))
