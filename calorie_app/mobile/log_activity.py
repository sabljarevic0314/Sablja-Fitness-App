"""Log an activity in steps: pick (search + categories) -> how long and how hard -> logged."""

from __future__ import annotations

from datetime import date, timedelta

import flet as ft

from .. import exercise as ex
from ..ui.common import AppContext
from . import kit

DURATIONS = (15, 30, 45, 60, 90)


class LogActivityScreen:
    def __init__(self, ctx: AppContext, day: date | None = None, activity_key: str | None = None):
        self.ctx = ctx
        self.day = day or date.today()
        self.step = "pick"
        self.query, self.category = "", None
        self.activity: ex.Activity | None = None
        self.minutes, self.level, self.value, self.incline = 30.0, 0, None, 0.0
        s = ctx.settings
        self.imperial = s.get("units") == "imperial"
        self.kg = float(s.get("weight_kg") or 75)
        self.in_budget = s.get("exercise_in_budget") == "1"
        self.search_field = kit.search_box("Search 100 activities", on_change=self._on_query)
        self.results = ft.Column(spacing=0, tight=True)
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.direct = activity_key in ex.BY_KEY
        if self.direct:   # 'Log again': straight to how long / how hard
            self._pick(ex.BY_KEY[activity_key], redraw=False)
        self.refresh()

    def refresh(self) -> None:
        build = {"pick": self._pick_step, "details": self._details_step}[self.step]
        layout = build()
        self.frame.show(layout, top=self.step != getattr(self, "_shown", None))
        self._shown = self.step

    def _redraw(self) -> None:
        self.refresh()
        self.ctx.page.update()
        self.frame.scroll_top(self.ctx.page)

    # ---- 1. pick ---------------------------------------------------------------------------
    def _pick_step(self) -> ft.Control:
        cats = kit.chips([kit.chip("All", self.category is None, lambda e: self._pick_cat(None))] +
                         [kit.chip(c, c == self.category, lambda e, c=c: self._pick_cat(c)) for c in ex.CATEGORIES])
        self._fill()
        return kit.screen(kit.header("Log activity", on_back=self.ctx.phone.pop),
                          [self.search_field, cats, kit.list_card([self.results]), ft.Container(height=8)])

    def _fill(self) -> None:
        found = ex.search(self.query, self.category)
        self.results.controls = [kit.row(a.name, a.category, on_click=lambda e, a=a: self._pick(a))
                                 for a in found] or [kit.empty_note("No activity found. Try another word or category.")]

    def _on_query(self, e) -> None:
        self.query = e.control.value or ""
        self._fill()
        self.ctx.page.update()

    def _pick_cat(self, c: str | None) -> None:
        self.category = c
        self._redraw()

    def _pick(self, a: ex.Activity, redraw: bool = True) -> None:
        self.activity = a
        self.level = int(a.default) if a.kind == "level" else 0
        self.value = a.default if a.kind != "level" else None
        self.incline = 0.0
        self.minutes = self._last_minutes(a.key)
        # typed amounts: these fields are never rebuilt while you type (the phone keyboard stays open)
        self.min_field = ft.TextField(value=f"{self.minutes:g}", keyboard_type=ft.KeyboardType.NUMBER, dense=True,
                                      text_size=kit.TITLE, text_align=ft.TextAlign.CENTER, width=96,
                                      on_change=self._on_minutes)
        self.steps_field = ft.TextField(value=f"{self.value:g}" if a.kind == "steps" else "",
                                        keyboard_type=ft.KeyboardType.NUMBER, dense=True, text_size=kit.TITLE,
                                        text_align=ft.TextAlign.CENTER, expand=True, suffix="steps",
                                        on_change=self._on_steps)
        self.kcal_text = kit.text("", 40, ft.FontWeight.W_700)
        self.steps_note = kit.muted("")
        self.durs_box = ft.Container()
        self.log_btn = kit.primary_button("", self._log)
        self.step = "details"
        self._update_numbers()
        if redraw:
            self._redraw()

    def _update_numbers(self, chips: bool = True) -> None:
        """Everything that depends on minutes / steps, updated in place. chips=False while typing: replacing
        the chip row next to a focused field breaks typing in Flutter web."""
        self.kcal_text.value = f"≈ {self.kcal:,.0f}"
        self.log_btn.content = f"Log {self._minutes:.0f} min · {self.kcal:,.0f} kcal"
        self.log_btn.disabled = self._minutes <= 0
        self.steps_note.value = f"about {self._minutes:.0f} min of walking"
        if not chips:
            return
        self.durs_box.content = ft.Row([ft.Container(kit.chip(str(m), self.minutes == m,
                                                              lambda e, m=m: self._set_min(m)), expand=True)
                                        for m in DURATIONS], spacing=6)

    @staticmethod
    def _parse(value: str | None) -> float:
        try:
            return max(0.0, float((value or "").replace(",", ".")))
        except ValueError:
            return 0.0

    def _on_minutes(self, e) -> None:
        self.minutes = min(1440.0, self._parse(e.control.value))
        self._update_numbers(chips=False)
        self.ctx.page.update()

    def _on_steps(self, e) -> None:
        self.value = min(200000.0, self._parse(e.control.value))
        self._update_numbers(chips=False)
        self.ctx.page.update()

    def _last_minutes(self, key: str) -> float:
        """Repeat what you did last time (30 min for a new activity)."""
        last = next((r for r in self.ctx.db.exercise_range(date.today() - timedelta(days=365), date.today())
                     if r["activity_key"] == key), None)
        return float(last["minutes"]) if last else 30.0

    # ---- 2. details ------------------------------------------------------------------------
    @property
    def _minutes(self) -> float:
        a = self.activity
        return ex.steps_minutes(self.value) if a.kind == "steps" else self.minutes

    @property
    def _met(self) -> float:
        return ex.met_for(self.activity, self.level, self.value, self.incline)

    @property
    def kcal(self) -> float:
        return ex.kcal_burned(self._met, self.kg, self._minutes)

    def _details_step(self) -> ft.Control:
        a = self.activity
        self._update_numbers()
        result = kit.card(
            ft.Column([self.kcal_text,
                       kit.muted(f"kcal burned · based on your weight, {self.kg:.1f} kg", text_align=ft.TextAlign.CENTER)],
                      spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER))
        result.content.horizontal_alignment = ft.CrossAxisAlignment.CENTER
        body: list[ft.Control] = [result]
        if a.kind != "steps":
            body.append(kit.card(
                kit.muted("How long? Tap a time or type the minutes", weight=ft.FontWeight.W_600), self.durs_box,
                ft.Row([kit.round_button(ft.Icons.REMOVE, lambda e: self._set_min(self.minutes - 5), tooltip="5 min less"),
                        ft.Row([self.min_field, kit.muted("min", kit.BODY)], spacing=8, expand=True,
                               alignment=ft.MainAxisAlignment.CENTER),
                        kit.round_button(ft.Icons.ADD, lambda e: self._set_min(self.minutes + 5), tooltip="5 min more")],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER)))
        body.append(self._intensity())
        body.append(ft.Row([kit.muted("Day", weight=ft.FontWeight.W_600, expand=True)] +
                           [kit.chip(lbl, self.day == d, lambda e, d=d: self._set_day(d)) for lbl, d in self._days()],
                           spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER))
        body.append(kit.card(ft.Row([
            ft.Column([kit.bold("Add to my calorie budget"),
                       kit.muted("Eat back what this workout burns (above resting)")], spacing=0, tight=True, expand=True),
            ft.Switch(value=self.in_budget, on_change=self._toggle_budget)], vertical_alignment=ft.CrossAxisAlignment.CENTER)))
        return kit.screen(kit.header(a.name, sub=a.category, on_back=self._back), body,
                          footer=self.log_btn)

    def _intensity(self) -> ft.Container:
        a = self.activity
        if a.kind == "level":
            rows = [kit.row(label, f"MET {met:g}", on_click=lambda e, i=i: self._set_level(i),
                            trailing=ft.Icon(ft.Icons.RADIO_BUTTON_CHECKED if i == self.level
                                             else ft.Icons.RADIO_BUTTON_UNCHECKED,
                                             color=kit.ACCENT if i == self.level else kit.MUTED))
                    for i, (label, met) in enumerate(a.levels)]
            return kit.list_card(rows, "How hard?")
        if a.kind == "steps":
            return kit.card(kit.muted("How many steps? (from your phone or watch)", weight=ft.FontWeight.W_600),
                            ft.Row([self.steps_field]), self.steps_note)
        if a.kind == "power":
            return kit.card(kit.muted("How hard? (watts on the machine)", weight=ft.FontWeight.W_600),
                            kit.stepper(f"{self.value:.0f} W", None, lambda e: self._set_value(-10),
                                        lambda e: self._set_value(10)))
        unit, factor = ("mph", ex.MPH) if self.imperial else ("km/h", 1.0)
        parts = [kit.muted("How fast?", weight=ft.FontWeight.W_600),
                 kit.stepper(f"{self.value / factor:.1f} {unit}", None,
                             lambda e: self._set_value(-0.5 * factor), lambda e: self._set_value(0.5 * factor))]
        if a.kind == "treadmill":
            parts += [kit.muted("Incline", weight=ft.FontWeight.W_600),
                      kit.stepper(f"{self.incline:g} %", None, lambda e: self._set_incline(-1),
                                  lambda e: self._set_incline(1))]
        return kit.card(*parts)

    def _days(self) -> list[tuple[str, date]]:
        today = date.today()
        out = [("Today", today), ("Yesterday", today - timedelta(days=1))]
        if self.day not in (d for _, d in out):
            out.append((self.day.strftime("%a %d %b"), self.day))
        return out

    def _set_min(self, m: float) -> None:
        self.minutes = max(1.0, min(1440.0, float(m)))
        self.min_field.value = f"{self.minutes:g}"
        self._update_numbers()
        self.ctx.page.update()

    def _set_level(self, i: int) -> None:
        self.level = i
        self._redraw()

    def _set_value(self, delta: float) -> None:
        lo = 500 if self.activity.kind == "steps" else 10 if self.activity.kind == "power" else 1.0
        self.value = max(lo, round((self.value or 0) + delta, 2))
        self._redraw()

    def _set_incline(self, delta: float) -> None:
        self.incline = max(0.0, min(15.0, self.incline + delta))
        self._redraw()

    def _set_day(self, d: date) -> None:
        self.day = d
        self._redraw()

    def _toggle_budget(self, e) -> None:
        self.in_budget = bool(e.control.value)
        self.ctx.db.set_setting("exercise_in_budget", "1" if self.in_budget else "0")  # remembered for next time
        self._redraw()

    def _back(self, e=None) -> None:
        if self.direct:   # opened via 'Log again': back leaves
            self.ctx.phone.pop()
            return
        self.step = "pick"
        self._redraw()

    def _log(self, e=None) -> None:
        a, minutes, met = self.activity, self._minutes, self._met
        detail = ex.describe(a, self.level, self.value, self.incline, self.imperial)
        self.ctx.db.add_exercise(self.day, a.key, a.name, detail, minutes, met, self.kg,
                                 ex.kcal_burned(met, self.kg, minutes), ex.net_kcal(met, self.kg, minutes),
                                 self.in_budget)
        when = "" if self.day == date.today() else f" on {self.day:%a} {self.day.day} {self.day:%b}"
        self.ctx.toast(f"Logged {a.name}: {minutes:.0f} min · {self.kcal:,.0f} kcal{when}")
        self.ctx.data_changed()
        self.ctx.phone.pop()
