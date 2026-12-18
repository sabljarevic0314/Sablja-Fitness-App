"""One exercise, full screen: log today's sets (weight × reps), rest timer, how-to pictures, muscles, progress."""

from __future__ import annotations

import asyncio
from datetime import date

import flet as ft

from .. import exercise as ex_mod
from .. import lifting as lf
from .. import records, training
from ..bodymap import H as BODY_H, W as BODY_W
from ..ui.common import PAPER_TEXT, AppContext
from ..ui.sets import default_sets, e1rm, progression_suggestion, session_best, summary
from ..units import LB_PER_KG
from . import kit

ORANGE = "#FF7A00"
RESTS = (60, 90, 120, 180)


def _num(value: str | None) -> float:
    try:
        return float((value or "").replace(",", "."))
    except ValueError:
        return 0.0


class ExerciseScreen:
    def __init__(self, ctx: AppContext, e: lf.Exercise, scheme: str | None = None, on_saved=None,
                 day: date | None = None):
        self.ctx, self.e, self.on_saved = ctx, e, on_saved
        self.scheme = scheme or e.reps
        self.day = day if day and day <= date.today() else date.today()
        self.imperial = ctx.settings.get("units") == "imperial"
        self.unit = "lb" if self.imperial else "kg"
        db = ctx.db
        today_rows = list(db.sets_for(e.key, self.day))
        self.saved_today = bool(today_rows)
        self.last_day, self.last_rows = db.last_session(e.key, before=self.day)
        n, reps = default_sets(self.scheme)
        start = ([(r["weight_kg"], r["reps"]) for r in today_rows] or [(r["weight_kg"], r["reps"]) for r in self.last_rows]
                 or [(0.0, reps)] * n)
        self.sets: list[tuple[ft.TextField, ft.TextField]] = [self._fields(kg, r) for kg, r in start]
        self.suggestion = None if today_rows else progression_suggestion(self.last_rows, self.scheme, e.equipment,
                                                                         self.imperial)
        self.timer = ft.Text("", size=kit.SMALL, weight=ft.FontWeight.W_700, color=kit.ACCENT)
        self._timer_id = 0
        self._pics: list[ft.Control] | None = None
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    # ---- set rows ------------------------------------------------------------------------------
    def _fields(self, kg: float, reps: int) -> tuple[ft.TextField, ft.TextField]:
        shown = round(kg * LB_PER_KG, 1) if self.imperial else kg
        weight = ft.TextField(value=f"{shown:g}" if shown else "", hint_text="0", suffix=self.unit, dense=True,
                              keyboard_type=ft.KeyboardType.NUMBER, expand=True, text_size=kit.HEAD,
                              text_align=ft.TextAlign.RIGHT)
        rep = ft.TextField(value=str(reps), suffix="reps", dense=True, width=104, text_size=kit.HEAD,
                           keyboard_type=ft.KeyboardType.NUMBER, text_align=ft.TextAlign.RIGHT)
        return weight, rep

    def values(self) -> list[tuple[float, int]]:
        out = []
        for w, r in self.sets:
            reps = int(_num(r.value))
            if reps > 0:
                out.append((round(_num(w.value) / (LB_PER_KG if self.imperial else 1), 2), reps))
        return out

    def _add_set(self, e=None) -> None:
        w, r = self.sets[-1] if self.sets else (None, None)
        kg = _num(w.value) / (LB_PER_KG if self.imperial else 1) if w else 0
        self.sets.append(self._fields(kg, int(_num(r.value)) if r else 10))
        self._redraw()

    def _remove(self, i: int) -> None:
        if len(self.sets) > 1:
            self.sets.pop(i)
            self._redraw()

    def _apply(self, kg: float) -> None:
        shown = round(kg * LB_PER_KG, 1) if self.imperial else kg
        for w, _ in self.sets:
            w.value = f"{shown:g}"
        self.suggestion = None
        self._redraw()

    # ---- rendering -----------------------------------------------------------------------------
    def _redraw(self) -> None:
        self.refresh()
        self.ctx.page.update()

    def refresh(self) -> None:
        e = self.e
        body: list[ft.Control] = []
        last = (f"Last time ({date.fromisoformat(self.last_day):%d %b}): {summary(self.last_rows, self.imperial)}"
                if self.last_day else "First time: start light and focus on form.")
        if self.saved_today:
            last = ("Saved today" if self.day == date.today() else f"Saved for {self.day:%a %d %b}") + \
                " ✓ · change and save again to update"
        info: list[ft.Control] = [kit.muted(last)]
        if self.suggestion:
            next_kg, msg = self.suggestion
            info.append(ft.Container(ft.Row([
                ft.Icon(ft.Icons.TRENDING_UP, size=18, color=ft.Colors.GREEN_700),
                kit.text(msg, kit.SMALL, ft.FontWeight.W_500, ft.Colors.GREEN_700, expand=True),
                ft.TextButton("Apply", on_click=lambda ev, kg=next_kg: self._apply(kg)),
            ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.only(left=10, right=4), border_radius=10,
                bgcolor=ft.Colors.with_opacity(0.08, ft.Colors.GREEN_600)))
        weight_label = f"Extra weight ({self.unit})" if self.e.equipment == "Bodyweight" else f"Weight ({self.unit})"
        rows: list[ft.Control] = [ft.Row([ft.Container(width=18), kit.muted(weight_label, kit.TINY, expand=True),
                                          kit.muted("Reps", kit.TINY, width=104 + 40)], spacing=6)]
        for i, (w, r) in enumerate(self.sets):
            rows.append(ft.Row([
                kit.muted(str(i + 1), kit.BODY, width=18, weight=ft.FontWeight.W_700),
                w, kit.muted("×", kit.BODY), r,
                ft.IconButton(ft.Icons.CLOSE, icon_size=18, tooltip="Remove set", disabled=len(self.sets) == 1,
                              on_click=lambda ev, i=i: self._remove(i)),
            ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER))
        rest = kit.chips([kit.chip(f"{s // 60}:{s % 60:02d}", on_click=lambda ev, s=s: self._start_timer(s),
                                   icon=ft.Icons.TIMER_OUTLINED) for s in RESTS] + [self.timer])
        sets_title = "Today's sets" if self.day == date.today() else f"Sets on {self.day:%a %d %b}"
        body.append(kit.card(kit.bold(f"{sets_title} · {self.scheme}"), *info, *rows,
                             ft.Row([ft.TextButton("Add set", icon=ft.Icons.ADD, on_click=self._add_set)]),
                             kit.muted("Rest timer", weight=ft.FontWeight.W_600), rest))
        body.append(self._pr())
        if e.steps:                 # your own exercises have no how-to pictures
            body.append(self._how_to())
        if e.primary:
            body.append(self._muscles())
        prog = self._progress()
        if prog:
            body.append(prog)
        if e.steps:
            body.append(kit.muted("Figures are simplified guides. Learn heavy lifts with light weight first, and stop "
                              "if anything hurts.", kit.TINY))
        body.append(ft.Container(height=8))
        self.frame.show(kit.screen(
            kit.header(e.name, sub=f"{e.equipment} · {e.level} · {e.mechanic}", on_back=self.ctx.phone.pop),
            body, footer=kit.primary_button("Save sets", self._save)))

    def refresh_on_data(self) -> None:   # a PR added from here
        self.refresh()
        self.ctx.page.update()

    def _pr(self) -> ft.Container:
        best = training.bests(self.ctx.db).get(self.e.key)
        text = (f"{records.value_text(best, self.imperial)} · {date.fromisoformat(best['date']):%d %b %Y}"
                if best else "No record yet")
        return kit.card(ft.Row([
            ft.Column([kit.muted("My PR", weight=ft.FontWeight.W_600), kit.bold(text, kit.HEAD)],
                      spacing=2, tight=True, expand=True),
            kit.soft_button("Add PR", self._add_pr, ft.Icons.EMOJI_EVENTS_OUTLINED),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER))

    def _add_pr(self, e=None) -> None:
        from .records_screen import RecordForm
        self.ctx.phone.push(RecordForm(self.ctx, self.e.key))

    def _how_to(self) -> ft.Container:
        if self._pics is None:   # drawing the pictures is the slow part: once per screen
            from ..figure_png import step_png
            self._pics = []
            for i, (caption, _) in enumerate(self.e.steps):
                self._pics.append(ft.Container(ft.Column([
                    ft.Stack([ft.Image(src=step_png(self.e.key, i, 1.2), width=200, height=198),
                              ft.Container(ft.Text(str(i + 1), color=ft.Colors.WHITE, weight=ft.FontWeight.BOLD, size=12),
                                           bgcolor=ORANGE, width=22, height=22, border_radius=11,
                                           alignment=ft.Alignment.CENTER, left=4, top=4)]),
                    ft.Text(caption, size=12, color=PAPER_TEXT, width=200),
                ], spacing=4, tight=True), padding=6, border_radius=12, bgcolor=ft.Colors.WHITE))
        tips = [ft.Row([ft.Icon(ft.Icons.LIGHTBULB_OUTLINE, size=16, color=ft.Colors.AMBER_700),
                        kit.text(t, kit.SMALL, expand=True)], vertical_alignment=ft.CrossAxisAlignment.START)
                for t in self.e.tips]
        pics = ft.Row(self._pics, spacing=8, run_spacing=8, wrap=True) if kit.MOUSE else \
            ft.Row(self._pics, spacing=8, scroll=ft.ScrollMode.HIDDEN, vertical_alignment=ft.CrossAxisAlignment.START)
        return kit.card(kit.bold("How to do it"), kit.muted("Each step" if kit.MOUSE else "Swipe for each step",
                                                            kit.TINY), pics, *tips)

    def _muscles(self) -> ft.Container:
        from ..figure_png import bodymap_png
        e = self.e
        legend = [ft.Row([ft.Container(width=12, height=12, bgcolor=ORANGE, border_radius=6),
                          kit.text("Main: " + ", ".join(lf.MUSCLES[m] for m in e.primary), kit.SMALL, expand=True)])]
        if e.secondary:
            legend.append(ft.Row([ft.Container(width=12, height=12, bgcolor="#FFC08A", border_radius=6),
                                  kit.text("Also: " + ", ".join(lf.MUSCLES[m] for m in e.secondary), kit.SMALL,
                                           expand=True)]))
        width = 330
        return kit.card(kit.bold("Muscles worked"),
                        ft.Container(ft.Image(src=bodymap_png(e.primary, e.secondary, 660), width=width,
                                              height=round(width * BODY_H / BODY_W)),
                                     bgcolor=ft.Colors.WHITE, border_radius=12, padding=6,
                                     alignment=ft.Alignment.CENTER),
                        *legend)

    def _progress(self) -> ft.Container | None:
        rows = self.ctx.db.sets_for(self.e.key)
        by_day: dict[str, list] = {}
        for r in rows:
            by_day.setdefault(r["day"], []).append(r)
        if len(by_day) < 2 or not any(r["weight_kg"] for r in rows):
            return None
        days = sorted(by_day)[-10:]
        best = [session_best(by_day[d]) for d in days]
        top = max(best) or 1
        factor = LB_PER_KG if self.imperial else 1
        bars = [ft.Column([kit.muted(f"{b * factor:.0f}", 10),
                           ft.Container(width=20, height=max(4, 70 * b / top), border_radius=4,
                                        bgcolor=ORANGE if b == top else kit.ACCENT),
                           kit.muted(date.fromisoformat(d).strftime("%d.%m"), 10)],
                          spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                          alignment=ft.MainAxisAlignment.END) for d, b in zip(days, best)]
        change = (best[-1] - best[0]) / best[0] * 100 if best[0] else 0
        return kit.card(kit.bold("Progress"), kit.muted(f"Estimated 1-rep max per session · {change:+.0f} % since "
                                                        f"{date.fromisoformat(days[0]):%d %b}"),
                        ft.Row(bars, spacing=8, height=110, scroll=kit.side_scroll(),
                               vertical_alignment=ft.CrossAxisAlignment.END))

    # ---- actions -------------------------------------------------------------------------------
    def _save(self, e=None) -> None:
        sets = self.values()
        if not sets:
            self.ctx.toast("Enter the reps for at least one set.", error=True)
            return
        best_before = session_best(self.ctx.db.sets_for(self.e.key))
        self.ctx.db.save_sets(self.day, self.e.key, sets)
        best_now = max((e1rm(w, r) for w, r in sets), default=0)
        pr = best_now > best_before > 0 and any(w for w, _ in sets)
        kg = float(self.ctx.settings.get("weight_kg") or 75)
        comp = {self.e.key} if self.e.mechanic == "Compound" else set()
        est = ex_mod.lifting_session_estimate([{"exercise_key": self.e.key, "weight_kg": w} for w, _ in sets], kg, comp)
        note = f" · ~{est['kcal']} kcal" if est["kcal"] else ""
        self.ctx.toast(f"{self.e.name}: {len(sets)} set(s) saved{note}" + (" · new personal record!" if pr else ""))
        self.ctx.data_changed()
        if self.on_saved:
            self.on_saved()
        self.ctx.phone.pop()   # back to the workout: the exercise is ticked off

    def _start_timer(self, seconds: int) -> None:
        self._timer_id += 1
        tid = self._timer_id
        self.timer.value = f"{seconds // 60}:{seconds % 60:02d}"
        self.ctx.page.update()

        async def run():
            left = seconds
            while left > 0 and self._timer_id == tid:
                await asyncio.sleep(1)
                if self._timer_id != tid:
                    return
                left -= 1
                self.timer.value = f"Rest {left // 60}:{left % 60:02d}" if left else "Go!"
                try:
                    self.ctx.page.update()
                except Exception:
                    return
            if self._timer_id == tid:
                try:
                    self.ctx.toast("Rest over - time for your next set!")
                except Exception:
                    pass
        self.ctx.page.run_task(run)
