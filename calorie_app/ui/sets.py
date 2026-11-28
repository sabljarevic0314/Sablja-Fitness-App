"""Logging lifting sets (weight × reps) and showing progress (estimated 1-rep max per session)."""

from __future__ import annotations

import asyncio
import re
from datetime import date
from typing import Callable

import flet as ft

from .. import exercise as ex_mod
from .. import lifting as lf
from ..units import LB_PER_KG
from .common import ACCENT, AppContext, hint, num, number_field

ORANGE = "#FF7A1A"


def e1rm(weight: float, reps: int) -> float:
    """Estimated one-rep max (Epley): w × (1 + reps / 30); a single is the weight itself."""
    return weight if reps <= 1 else weight * (1 + reps / 30)


def session_best(rows) -> float:
    return max((e1rm(r["weight_kg"], r["reps"]) for r in rows), default=0.0)


def default_sets(scheme: str) -> tuple[int, int]:
    """'4 × 6-10' -> (4 sets, 10 reps); '3 × as many as possible' -> (3, 10)."""
    m = re.match(r"\s*(\d+)\s*[×x]\s*(\d+)(?:\s*-\s*(\d+))?", scheme or "")
    if not m:
        return 3, 10
    return int(m.group(1)), int(m.group(3) or m.group(2))


def progression_suggestion(last_rows, scheme: str | None, equipment: str, imperial: bool) -> tuple[float, str] | None:
    """If every set in the last session hit the top of the rep range with weight > 0, suggest a small weight bump."""
    if not last_rows:
        return None
    weights = [r["weight_kg"] for r in last_rows]
    reps = [r["reps"] for r in last_rows]
    if not any(w > 0 for w in weights):
        return None
    _, target_reps = default_sets(scheme or "")
    if all(r >= target_reps for r in reps):
        top_w = max(weights)
        heavy = equipment in ("Barbell", "Machine", "Smith machine")
        if imperial:
            step_lb = 5.0 if heavy else 2.5
            step_kg = round(step_lb / LB_PER_KG, 2)
            next_kg = round(top_w + step_kg, 2)
            return next_kg, f"Hit all {target_reps} reps last time — try +{step_lb:g} lb ({next_kg * LB_PER_KG:.1f} lb)"
        step_kg = 2.5 if heavy else 1.5
        next_kg = round(top_w + step_kg, 2)
        return next_kg, f"Hit all {target_reps} reps last time — try +{step_kg:g} kg ({next_kg:g} kg)"
    return None


def summary(rows, imperial: bool) -> str:
    """'3 × 10 @ 40 kg' or a list when the sets differ."""
    if not rows:
        return ""
    unit = "lb" if imperial else "kg"

    def w(kg):
        return f"{kg * LB_PER_KG:g}" if imperial else f"{kg:g}"
    pairs = [(r["weight_kg"], r["reps"]) for r in rows]
    if len(set(pairs)) == 1:
        kg, reps = pairs[0]
        return f"{len(pairs)} × {reps}" + (f" @ {w(kg)} {unit}" if kg else " (bodyweight)")
    return ", ".join(f"{w(kg)}×{reps}" if kg else f"BW×{reps}" for kg, reps in pairs) + (f" {unit}" if any(k for k, _ in pairs) else "")


class SetsPanel:
    """Set rows for one exercise on one day + last session + progress chart."""

    def __init__(self, ctx: AppContext, ex: lf.Exercise, scheme: str | None, on_saved: Callable[[], None] | None = None,
                 day: date | None = None):
        self.ctx, self.ex, self.on_saved = ctx, ex, on_saved
        self.day = day or date.today()
        self.imperial = ctx.settings.get("units") == "imperial"
        self.unit = "lb" if self.imperial else "kg"
        db = ctx.db
        today_rows = list(db.sets_for(ex.key, self.day))
        last_day, last_rows = db.last_session(ex.key, before=self.day)
        n_sets, reps = default_sets(scheme or ex.reps)
        if today_rows:
            start = [(r["weight_kg"], r["reps"]) for r in today_rows]
        elif last_rows:
            start = [(r["weight_kg"], r["reps"]) for r in last_rows]
        else:
            start = [(0.0, reps)] * n_sets
        self.rows = ft.Column(spacing=6)
        for kg, r in start:
            self._add_row(kg, r)
        self.status = hint("")
        self._timer_id = 0
        self._timer_text = ft.Text("", size=13, weight=ft.FontWeight.W_600, color=ACCENT)
        self._timer_stop = ft.IconButton(ft.Icons.STOP_CIRCLE_OUTLINED, icon_size=18, tooltip="Stop rest timer",
                                         visible=False, on_click=lambda e: self._stop_timer())
        last = (f"Last time ({date.fromisoformat(last_day):%d %b}): {summary(last_rows, self.imperial)}"
                if last_day else "First time - start light and focus on form.")
        prog = progression_suggestion(last_rows, scheme or ex.reps, ex.equipment, self.imperial) if not today_rows else None
        prog_row: list[ft.Control] = []
        if prog:
            next_kg, prog_msg = prog
            prog_row = [ft.Container(
                ft.Row([
                    ft.Icon(ft.Icons.TRENDING_UP, size=16, color=ft.Colors.GREEN_700),
                    ft.Text(prog_msg, size=12, color=ft.Colors.GREEN_700, weight=ft.FontWeight.W_500, expand=True),
                    ft.TextButton("Apply", on_click=lambda e, kg=next_kg: self._apply_weight(kg)),
                ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=8, vertical=4), border_radius=8,
                bgcolor=ft.Colors.with_opacity(0.08, ft.Colors.GREEN_600),
            )]
        rest_row = ft.Row([
            ft.Icon(ft.Icons.TIMER_OUTLINED, size=16, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Text("Rest:", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            *[ft.OutlinedButton(f"{s}s", on_click=lambda e, s=s: self._start_timer(s),
                                style=ft.ButtonStyle(padding=ft.Padding.symmetric(horizontal=8, vertical=2)))
              for s in (60, 90, 120, 180)],
            self._timer_text, self._timer_stop,
        ], wrap=True, spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.control = ft.Column([
            ft.Row([ft.Text("Log your sets" + (" today" if self.day == date.today() else f" - {self.day:%d %b}"),
                            weight=ft.FontWeight.W_600, expand=True),
                    ft.Icon(ft.Icons.CHECK_CIRCLE, color=ft.Colors.GREEN_600, size=18, visible=bool(today_rows))]),
            hint(last),
            *prog_row,
            self.rows,
            ft.Row([ft.TextButton("Add set", icon=ft.Icons.ADD, on_click=lambda e: self._add_row_ui()),
                    ft.FilledButton("Save sets", icon=ft.Icons.CHECK, on_click=self._save), self.status],
                   wrap=True, spacing=8),
            rest_row,
            *self._progress(),
        ], spacing=8, tight=True)

    def _add_row(self, kg: float, reps: int) -> None:
        shown = round(kg * LB_PER_KG, 1) if self.imperial else kg
        weight = number_field(self.unit if self.ex.equipment != "Bodyweight" else f"extra {self.unit}",
                              shown or None, self.unit, width=120)
        rep = number_field("reps", reps, "", width=90)
        label = ft.Text(f"Set {len(self.rows.controls) + 1}", width=48, size=12)
        row = ft.Row([label, weight, ft.Text("×"), rep], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8)
        row.data = (weight, rep)
        row.controls.append(ft.IconButton(ft.Icons.CLOSE, icon_size=16, tooltip="Remove set",
                                          on_click=lambda e, row=row: self._remove(row)))
        self.rows.controls.append(row)

    def _add_row_ui(self) -> None:
        prev = self.rows.controls[-1].data if self.rows.controls else None
        kg = (num(prev[0].value, 0) or 0) / (LB_PER_KG if self.imperial else 1) if prev else 0
        reps = int(num(prev[1].value, 10) or 10) if prev else 10
        self._add_row(kg, reps)
        self.ctx.page.update()

    def _remove(self, row) -> None:
        self.rows.controls.remove(row)
        for i, r in enumerate(self.rows.controls, 1):
            r.controls[0].value = f"Set {i}"
        self.ctx.page.update()

    def values(self) -> list[tuple[float, int]]:
        out = []
        for row in self.rows.controls:
            w, r = row.data
            kg = (num(w.value, 0) or 0) / (LB_PER_KG if self.imperial else 1)
            reps = int(num(r.value, 0) or 0)
            if reps > 0:
                out.append((round(kg, 2), reps))
        return out

    def _apply_weight(self, kg: float) -> None:
        shown = round(kg * LB_PER_KG, 1) if self.imperial else kg
        for row in self.rows.controls:
            w, _ = row.data
            w.value = f"{shown:g}"
        self.ctx.page.update()

    def _start_timer(self, seconds: int) -> None:
        self._timer_id += 1
        tid = self._timer_id
        self._timer_stop.visible = True
        self._timer_text.value = f"{seconds // 60}:{seconds % 60:02d}"
        self.ctx.page.update()

        async def run():
            left = seconds
            while left > 0 and self._timer_id == tid:
                await asyncio.sleep(1)
                if self._timer_id != tid:
                    return
                left -= 1
                self._timer_text.value = f"{left // 60}:{left % 60:02d}" if left else "Done!"
                try:
                    self.ctx.page.update()
                except Exception:
                    return
            if self._timer_id == tid:
                self._timer_stop.visible = False
                try:
                    self.ctx.toast(f"Rest over ({seconds}s) — time for your next set!")
                    self.ctx.page.update()
                except Exception:
                    pass

        self.ctx.page.run_task(run)

    def _stop_timer(self) -> None:
        self._timer_id += 1
        self._timer_text.value = ""
        self._timer_stop.visible = False
        self.ctx.page.update()

    def _save(self, e=None) -> None:
        sets = self.values()
        best_before = session_best(self.ctx.db.sets_for(self.ex.key))
        self.ctx.db.save_sets(self.day, self.ex.key, sets)
        best_now = max((e1rm(w, r) for w, r in sets), default=0)
        pr = best_now > best_before > 0 and any(w for w, _ in sets)
        wt = num(self.ctx.settings.get("weight_kg"), 75) or 75
        fake_rows = [{"exercise_key": self.ex.key, "weight_kg": w} for w, _ in sets]
        comp = {self.ex.key} if self.ex.mechanic == "Compound" else set()
        est = ex_mod.lifting_session_estimate(fake_rows, wt, comp)
        kcal_note = f" · ~{est['kcal']} kcal" if est["kcal"] else ""
        self.status.value = ("New personal record!" if pr else f"Saved {len(sets)} set(s).") + kcal_note
        self.status.color = ft.Colors.GREEN_700 if pr else None
        self.ctx.toast(f"{self.ex.name}: {len(sets)} set(s) saved{kcal_note}" + (" - new personal record!" if pr else ""))
        if self.on_saved:
            self.on_saved()
        self.ctx.page.update()

    def _progress(self) -> list[ft.Control]:
        rows = self.ctx.db.sets_for(self.ex.key)
        by_day: dict[str, list] = {}
        for r in rows:
            by_day.setdefault(r["day"], []).append(r)
        if len(by_day) < 2 or not any(r["weight_kg"] for r in rows):
            return [hint("Your progress chart appears after two sessions with weight.")] if by_day else []
        days = sorted(by_day)[-12:]
        best = [session_best(by_day[d]) for d in days]
        top = max(best) or 1
        factor = LB_PER_KG if self.imperial else 1
        bars = [ft.Column([
            ft.Text(f"{b * factor:.0f}", size=9, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Container(width=18, height=max(4, 70 * b / top), border_radius=3,
                         bgcolor=ORANGE if b == top else ACCENT),
            ft.Text(date.fromisoformat(d).strftime("%d.%m"), size=9)],
            spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.END)
            for d, b in zip(days, best)]
        pr_row = max(rows, key=lambda r: e1rm(r["weight_kg"], r["reps"]))
        change = (best[-1] - best[0]) / best[0] * 100 if best[0] else 0
        return [
            ft.Text("Progress - estimated 1-rep max per session", weight=ft.FontWeight.W_500, size=13),
            ft.Container(ft.Row(bars, spacing=6, vertical_alignment=ft.CrossAxisAlignment.END,
                                scroll=ft.ScrollMode.AUTO), height=110),
            hint(f"Best set: {pr_row['weight_kg'] * factor:g} {self.unit} × {pr_row['reps']} "
                 f"({date.fromisoformat(pr_row['day']):%d %b %Y})  ·  {change:+.0f} % since "
                 f"{date.fromisoformat(days[0]):%d %b}  ·  1RM estimated with the Epley formula."),
        ]


def progress_overview(ctx: AppContext, open_ex) -> list[ft.Control]:
    """Rows for every trained exercise: last session + change in estimated 1RM."""
    db = ctx.db
    imperial = ctx.settings.get("units") == "imperial"
    out = []
    for key in db.trained_exercises()[:12]:
        ex = lf.BY_KEY.get(key)
        if not ex:
            continue
        rows = db.sets_for(key)
        by_day: dict[str, list] = {}
        for r in rows:
            by_day.setdefault(r["day"], []).append(r)
        days = sorted(by_day)
        first, last = session_best(by_day[days[0]]), session_best(by_day[days[-1]])
        trend = f"{(last - first) / first * 100:+.0f} %" if first and len(days) > 1 else "new"
        out.append(ft.ListTile(
            title=ft.Text(ex.name, size=13, weight=ft.FontWeight.W_600),
            subtitle=ft.Text(f"{date.fromisoformat(days[-1]):%d %b}: {summary(by_day[days[-1]], imperial)}"
                             f"  ·  {len(days)} session(s)", size=11),
            trailing=ft.Text(trend, size=13, weight=ft.FontWeight.W_600,
                             color=ft.Colors.GREEN_700 if trend.startswith("+") and trend != "+0 %" else None),
            dense=True, on_click=lambda e, ex=ex: open_ex(ex)))
    return out
