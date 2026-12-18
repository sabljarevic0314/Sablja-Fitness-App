"""Lifting: the week (tap a day; tick exercises off with sets, reps and weight), My program, the exercise
library, and what you lifted this week with your personal records."""

from __future__ import annotations

from datetime import date, timedelta

import flet as ft

from .. import lifting as lf
from .. import records, training
from ..ui.common import AppContext
from ..ui.sets import default_sets
from ..units import LB_PER_KG
from . import kit, my_workouts

LETTERS = ["M", "T", "W", "T", "F", "S", "S"]
DAY_NAMES = training.DAY_NAMES


def _num(value: str | None) -> float:
    try:
        return float((value or "").replace(",", "."))
    except ValueError:
        return 0.0


class FitnessScreen:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.selected = date.today().weekday()
        self.drafts: dict[tuple[str, str], dict] = {}   # (day, exercise) -> typed sets / reps / weight
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    @property
    def imperial(self) -> bool:
        return self.ctx.settings.get("units") == "imperial"

    # ---- rendering -------------------------------------------------------------------------
    def refresh(self) -> None:
        db, today = self.ctx.db, date.today()
        plan = training.week_plan(db, today)
        monday = training.monday_of(today)
        marked = training.done_days(db)   # only days you marked yourself
        trained = {i for i in range(7) if (monday + timedelta(days=i)).isoformat() in marked}
        week = "Week " + training.week_letter(today) if training.biweekly(db) else "Every week"
        strip = self._strip_wide(plan, monday, trained) if self.frame.wide else self._strip(plan, monday, trained)
        body: list[ft.Control] = [
            strip,
            self._day_card(plan, monday + timedelta(days=self.selected)),
            kit.list_card([
                kit.row("My program", f"{training.title(db)} · {week}", on_click=self._open_program),
                kit.row("Exercise library", "100 exercises with pictures and your PRs", on_click=self._open_library),
            ]),
            self._week_card(),
            ft.Container(height=8)]
        self.frame.show(kit.screen(kit.header("Lifting"), body, side=body[2:4], top=[strip]))

    def _strip(self, plan, monday: date, trained: set[int]) -> ft.Container:
        cells = []
        today = date.today().weekday()
        for i, (_, day) in enumerate(plan):
            sel, did = i == self.selected, i in trained
            dot = ft.Container(
                ft.Icon(ft.Icons.CHECK, size=16, color=kit.ON_ACCENT if sel else kit.ON_SOFT) if did else
                kit.text(str((monday + timedelta(days=i)).day), 13, ft.FontWeight.W_700, kit.ON_ACCENT if sel else None),
                width=36, height=36, border_radius=18, alignment=ft.Alignment.CENTER,
                bgcolor=kit.ACCENT if sel else kit.SOFT if did else None,
                border=ft.Border.all(2, kit.ACCENT if sel or i == today else
                                     ft.Colors.with_opacity(0.6, kit.ACCENT) if day else kit.LINE))
            label = kit.text(day.name if day else "Rest", 10, ft.FontWeight.W_600 if day else None,
                             None if day else kit.MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                             text_align=ft.TextAlign.CENTER)
            cell = ft.Column([kit.muted(LETTERS[i], kit.TINY, weight=ft.FontWeight.W_700 if i == today else None),
                              dot, label], spacing=3, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
            tap = ft.Container(cell, ink=True, border_radius=12, padding=ft.Padding.symmetric(vertical=4, horizontal=1),
                               on_click=lambda e, i=i: self._select(i))
            drag = ft.Draggable(group="week", data=i, content=tap, content_feedback=ft.Container(dot, opacity=0.9))
            cells.append(ft.Container(ft.DragTarget(group="week", content=drag, data=i, on_accept=self._dropped),
                                      expand=True))
        return ft.Container(ft.Row(cells, spacing=0), padding=ft.Padding.symmetric(horizontal=6, vertical=10),
                            border_radius=16, bgcolor=kit.CARD)

    def _strip_wide(self, plan, monday: date, trained: set[int]) -> ft.Container:
        """PC: the week as seven equal tiles across the full width (weekday, date, session, done mark)."""
        today = date.today().weekday()
        tiles = []
        for i, (_, day) in enumerate(plan):
            sel, did = i == self.selected, i in trained
            fg = kit.ON_ACCENT if sel else None
            mute = kit.ON_ACCENT if sel else kit.MUTED
            status = "Done" if did else "Today" if i == today else ""
            cell = ft.Column([
                kit.text(DAY_NAMES[i][:3].upper(), 12, ft.FontWeight.W_700, mute),
                kit.text(str((monday + timedelta(days=i)).day), 26, ft.FontWeight.W_700, fg),
                kit.text(day.name if day else "Rest", 14, ft.FontWeight.W_600 if day else None,
                         fg if day or sel else kit.MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                         text_align=ft.TextAlign.CENTER),
                kit.text(status or " ", 12, ft.FontWeight.W_600, mute, text_align=ft.TextAlign.CENTER),
            ], spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
            tile = ft.Container(cell, ink=True, border_radius=14, alignment=ft.Alignment.CENTER,
                                padding=ft.Padding.symmetric(vertical=14, horizontal=6),
                                bgcolor=kit.ACCENT if sel else ft.Colors.SURFACE,
                                border=ft.Border.all(1.5 if i == today else 1, kit.ACCENT if sel or i == today else kit.LINE),
                                on_click=lambda e, i=i: self._select(i))
            ghost = ft.Container(kit.text(f"{DAY_NAMES[i][:3]} · {day.name if day else 'Rest'}", kit.SMALL,
                                          ft.FontWeight.W_700, kit.ON_ACCENT), bgcolor=kit.ACCENT, border_radius=12,
                                 padding=ft.Padding.symmetric(horizontal=14, vertical=8), opacity=0.9)
            drag = ft.Draggable(group="week", data=i, content=tile, content_feedback=ghost)
            tiles.append(ft.Container(ft.DragTarget(group="week", content=drag, data=i, on_accept=self._dropped),
                                      expand=True))
        return ft.Container(ft.Row(tiles, spacing=8), padding=10, border_radius=16, bgcolor=kit.CARD)

    def _up_next(self, plan) -> ft.Control | None:
        """PC, on a rest day: the next training day of this week, so the page isn't empty."""
        for j in range(self.selected + 1, 7):
            day = plan[j][1]
            if day:
                rows = []
                for key, scheme in day.items:
                    e = my_workouts.exercise(self.ctx, key)
                    if e:
                        rows.append(kit.row(e.name, f"{scheme} · {e.equipment}", on_click=lambda ev, j=j: self._select(j)))
                if rows:
                    return kit.list_card(rows, f"Up next · {DAY_NAMES[j]} · {day.name}")
        return None

    def _day_card(self, plan, d: date) -> ft.Control:
        src, day = plan[self.selected]
        today = date.today()
        when = DAY_NAMES[d.weekday()].upper()
        when = f"TODAY · {when}" if d == today else f"{when} · {d.day} {d:%b}".upper()
        head: list[ft.Control] = [kit.text(when, 12, ft.FontWeight.W_600, kit.ACCENT)]
        swap = kit.soft_button("Swap day", self._swap_day, ft.Icons.SWAP_HORIZ)
        if day is None:
            head += [kit.text("Rest day", 18, ft.FontWeight.W_700),
                     kit.muted("Nothing planned. A walk, mobility work or light cardio is great today.")]
            rest = kit.card(*head, ft.Row([swap]), spacing=6)
            nxt = self._up_next(plan) if self.frame.wide else None
            return ft.Column([rest, nxt], spacing=kit.GAP) if nxt else rest
        done = {r["exercise_key"] for r in self.ctx.db.sets_for_day(d)}
        items = [(i, e, s) for i, (k, s) in enumerate(day.items) if (e := my_workouts.exercise(self.ctx, k))]
        n_done = sum(1 for _, e, _ in items if e.key in done)
        head += [kit.text(day.name, 18, ft.FontWeight.W_700),
                 kit.muted(f"{n_done} of {len(items)} done · tick each exercise when finished" if d <= today else
                           f"{len(items)} exercises · tick them off on the day")]
        blocks: list[ft.Control] = [ft.Container(ft.Column(head, spacing=2, tight=True),
                                                 padding=ft.Padding.only(left=14, top=14, right=14, bottom=6))]
        for i, e, scheme in items:
            blocks += [ft.Divider(height=1, color=kit.LINE), self._exercise(d, src, i, e, scheme, e.key in done)]
        buttons: list[ft.Control] = [swap]
        if d <= today and items:
            marked = d.isoformat() in training.done_days(self.ctx.db)
            buttons.insert(0, kit.soft_button("Day done · undo" if marked else "Mark day done",
                                              lambda e: self._mark_day(d, items, marked),
                                              ft.Icons.UNDO if marked else ft.Icons.DONE_ALL))
        blocks.append(ft.Container(ft.Row(buttons, spacing=8, wrap=True, run_spacing=8),
                                   padding=ft.Padding.only(left=14, top=8, right=14, bottom=14)))
        return ft.Container(ft.Column(blocks, spacing=0, tight=True), border_radius=16, bgcolor=kit.CARD,
                            clip_behavior=ft.ClipBehavior.ANTI_ALIAS)

    def _draft(self, d: date, e: lf.Exercise, scheme: str) -> dict:
        k = (d.isoformat(), e.key)
        if k not in self.drafts:
            db = self.ctx.db
            logged = list(db.sets_for(e.key, d))
            rows = logged or db.last_session(e.key, before=d)[1]
            n, reps = default_sets(scheme)
            if logged:
                n, reps = len(logged), logged[0]["reps"]
            kg = max((r["weight_kg"] for r in rows), default=0.0)
            shown = round(kg * LB_PER_KG, 1) if self.imperial else kg
            self.drafts[k] = {"sets": str(n), "reps": str(reps), "kg": f"{shown:g}" if shown else ""}
        return self.drafts[k]

    def _exercise(self, d: date, src: int, i: int, e: lf.Exercise, scheme: str, is_done: bool) -> ft.Control:
        can_log = d <= date.today()
        tick = ft.Container(ft.Icon(ft.Icons.CHECK, size=16, color=kit.ON_ACCENT) if is_done else None,
                            width=30, height=30, border_radius=15, alignment=ft.Alignment.CENTER,
                            bgcolor=kit.ACCENT if is_done else None, ink=can_log,
                            border=ft.Border.all(2, kit.ACCENT if is_done else kit.LINE),
                            on_click=(lambda ev: self._tick(d, e, scheme, is_done)) if can_log else None)
        top = ft.Row([
            tick,
            ft.Container(ft.Column([kit.bold(e.name, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                    kit.muted(f"{scheme} · {e.equipment}", max_lines=1)], spacing=0, tight=True),
                         expand=True, ink=True, on_click=lambda ev: self._open(e, scheme, d)),
            ft.IconButton(ft.Icons.SWAP_HORIZ, icon_size=20, tooltip="Swap for another exercise",
                          on_click=lambda ev: self._swap_exercise(d, src, i, e)),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        parts: list[ft.Control] = [top]
        if can_log:
            dr = self._draft(d, e, scheme)

            def field(name, suffix, width=None):
                def changed(ev):
                    dr[name] = ev.control.value or ""
                return ft.TextField(value=dr[name], suffix=suffix, hint_text=suffix, dense=True, width=width, expand=width is None,
                                    keyboard_type=ft.KeyboardType.NUMBER, text_align=ft.TextAlign.RIGHT,
                                    text_size=kit.BODY, on_change=changed, disabled=is_done,
                                    content_padding=ft.Padding.symmetric(horizontal=8, vertical=8))
            unit = "lb" if self.imperial else "kg"
            parts.append(ft.Row([ft.Container(width=30), field("sets", "sets", 74), kit.muted("×", kit.BODY),
                                 field("reps", "reps", 78), kit.muted("@", kit.BODY),
                                 field("kg", unit, 130 if kit.MOUSE else None)],
                                spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER))
        return ft.Container(ft.Column(parts, spacing=6, tight=True),
                            padding=ft.Padding.only(left=14, top=8, right=4, bottom=10))

    def _week_card(self) -> ft.Container:
        imperial = self.imperial
        rows: list[ft.Control] = []
        for w in training.this_week(self.ctx.db, date.today()):
            e = my_workouts.exercise(self.ctx, w["key"])
            if not e:
                continue
            d = date.fromisoformat(w["date"])
            sub = f"{d:%a} · " + (f"{w['sets']} set{'s' if w['sets'] != 1 else ''} · best " if w["sets"] else "entered · ")
            badge = (ft.Container(kit.text("PR", 11, ft.FontWeight.W_700, kit.ON_ACCENT), bgcolor=kit.ACCENT,
                                  padding=ft.Padding.symmetric(horizontal=8, vertical=2), border_radius=10)
                     if w["pr"] else kit.muted("first time", kit.TINY) if w["first"] else None)
            value = records.value_text({"kg": w["kg"], "reps": w["reps"]}, imperial)
            rows.append(kit.row(e.name, sub + value, trailing=badge,
                                on_click=lambda ev, e=e: self._open(e, e.reps, date.today())))
        head = ft.Container(ft.Row([kit.muted("This week · personal records", weight=ft.FontWeight.W_600, expand=True),
                                    kit.soft_button("Add PR", self._add_pr, ft.Icons.ADD)],
                                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
                            padding=ft.Padding.only(left=14, top=6, right=8, bottom=2))
        if not rows:
            rows = [kit.empty_note("Tick off exercises and your best set of each shows here. Beat your best and "
                                   "it's marked PR.")]
        rows.append(kit.row("All personal records", on_click=self._all_records))
        items: list[ft.Control] = [head]
        for i, r in enumerate(rows):
            if i:
                items.append(ft.Divider(height=1, color=kit.LINE))
            items.append(r)
        return ft.Container(ft.Column(items, spacing=0, tight=True), border_radius=16, bgcolor=kit.CARD,
                            clip_behavior=ft.ClipBehavior.ANTI_ALIAS)

    # ---- actions ---------------------------------------------------------------------------
    def _select(self, i: int) -> None:
        self.selected = i
        self.refresh()
        self.ctx.page.update()

    def _mark_day(self, d: date, items, marked: bool) -> None:
        """Mark the day done (also ticks the exercises not ticked yet, with their sets, reps and weight),
        or take the mark off again. Taking it off keeps your logged sets."""
        db = self.ctx.db
        if marked:
            training.set_day_done(db, d, False)
            self.ctx.toast("Day no longer marked as done")
        else:
            done = {r["exercise_key"] for r in db.sets_for_day(d)}
            for _, e, scheme in items:
                if e.key in done:
                    continue
                dr = self._draft(d, e, scheme)
                n, reps = int(_num(dr["sets"])), int(_num(dr["reps"]))
                kg = _num(dr["kg"]) / (LB_PER_KG if self.imperial else 1)
                if not 0 < n <= 20 or not 0 < reps < 1000 or not 0 <= kg < 2000:
                    n, reps, kg = *default_sets(scheme), 0.0        # unreadable entry: the plan's sets × reps
                db.save_sets(d, e.key, [(round(kg, 2), reps)] * n)
            training.set_day_done(db, d, True)
            self.ctx.toast("Day marked as done - nice work")
        self.ctx.data_changed()
        self.ctx.page.update()

    def _tick(self, d: date, e: lf.Exercise, scheme: str, is_done: bool) -> None:
        db = self.ctx.db
        if is_done:
            db.save_sets(d, e.key, [])
            self.drafts.pop((d.isoformat(), e.key), None)
            self.ctx.data_changed()
            self.ctx.page.update()
            return
        dr = self._draft(d, e, scheme)
        n, reps = int(_num(dr["sets"])), int(_num(dr["reps"]))
        kg = _num(dr["kg"]) / (LB_PER_KG if self.imperial else 1)
        if not 0 < n <= 20 or not 0 < reps < 1000 or not 0 <= kg < 2000:
            self.ctx.toast("Enter the sets and reps first.", error=True)
            return
        before = training.bests(db).get(e.key)
        db.save_sets(d, e.key, [(round(kg, 2), reps)] * n)
        beat = bool(before) and training.e1rm(kg, reps) > training.e1rm(before["kg"], before["reps"]) > 0
        self.ctx.toast(f"{e.name} done" + (" · new personal record!" if beat else ""))
        self.ctx.data_changed()
        self.ctx.page.update()

    def _dropped(self, e) -> None:
        src = getattr(e, "src", None)
        a, b = getattr(src, "data", None), e.control.data
        if isinstance(a, int) and isinstance(b, int) and a != b:
            self.selected = b          # follow the session you dragged
            self._swap(a, b)

    def _swap(self, a: int, b: int) -> None:
        training.swap_days(self.ctx.db, date.today(), a, b)
        self.ctx.toast(f"Swapped {DAY_NAMES[a]} and {DAY_NAMES[b]} for this week")
        self.ctx.data_changed()
        self.ctx.page.update()

    def _swap_day(self, e=None) -> None:
        plan = training.week_plan(self.ctx.db, date.today())
        a = self.selected

        def pick(b):
            self.ctx.page.pop_dialog()
            self._swap(a, b)
        rows = [kit.row(DAY_NAMES[b], day.name if day else "Rest", on_click=lambda ev, b=b: pick(b))
                for b, (_, day) in enumerate(plan) if b != a]
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text(f"Swap {DAY_NAMES[a]} with"),
            content=ft.Column([*rows, kit.muted("This week only. Next week follows your program again.", kit.TINY)],
                              tight=True, spacing=0, width=360),
            actions=[ft.TextButton("Cancel", on_click=lambda ev: self.ctx.page.pop_dialog())]))

    def _swap_exercise(self, d: date, src: int, i: int, e: lf.Exercise) -> None:
        def picked(key: str) -> None:
            training.swap_exercise(self.ctx.db, d, src, i, key)
            new = my_workouts.exercise(self.ctx, key)
            letter = f" in week {training.week_letter(d)}" if training.biweekly(self.ctx.db) else ""
            self.ctx.toast(f"{e.name} swapped for {new.name if new else key}{letter}")
            self.ctx.data_changed()
        self.ctx.phone.push(my_workouts.ExercisePicker(self.ctx, picked, group=e.group, title=f"Swap {e.name}"))

    def _open(self, e: lf.Exercise, scheme: str, d: date | None = None) -> None:
        from .exercise_screen import ExerciseScreen
        self.ctx.phone.push(ExerciseScreen(self.ctx, e, scheme, day=d))

    def _open_program(self, e=None) -> None:
        from .program_screen import ProgramScreen
        self.ctx.phone.push(ProgramScreen(self.ctx))

    def _open_library(self, e=None) -> None:
        from .program_screen import LibraryScreen
        self.ctx.phone.push(LibraryScreen(self.ctx))

    def _add_pr(self, e=None) -> None:
        from .records_screen import RecordForm
        self.ctx.phone.push(RecordForm(self.ctx))

    def _all_records(self, e=None) -> None:
        from .records_screen import RecordsScreen
        self.ctx.phone.push(RecordsScreen(self.ctx))
