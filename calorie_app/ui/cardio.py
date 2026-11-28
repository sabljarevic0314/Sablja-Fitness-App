"""Cardio: calories-burned calculator (MET x weight x time) + workout log.

Used as the 'Cardio' tab of the Fitness page and as a dialog from Today.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Callable

import flet as ft

from .. import exercise as ex
from ..units import LB_PER_KG
from .common import ACCENT, AppContext, card, columns, hint, num, number_field, section_title

ALL = "All activities"


def _icon(name: str):
    return getattr(ft.Icons, name, ft.Icons.DIRECTIONS_RUN)


def exercise_tile(ctx: AppContext, r, on_change: Callable[[], None], show_day: bool = False) -> ft.ListTile:
    """One logged workout; tap to toggle 'counts toward budget' or delete."""
    def toggle(e):
        ctx.db.set_exercise_in_budget(r["id"], not r["in_budget"])
        ctx.page.pop_dialog()
        on_change()

    def delete(e):
        ctx.db.delete_exercise(r["id"])
        ctx.page.pop_dialog()
        on_change()

    def open_menu(e):
        ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text(r["name"]),
            content=ft.Column([
                ft.Text(f"{r['minutes']:g} min  ·  {r['detail']}  ·  MET {r['met']:.1f}"),
                ft.Text(f"{r['kcal']:.0f} kcal burned ({r['net_kcal']:.0f} kcal above resting)"),
                hint("Counts toward that day's calorie budget." if r["in_budget"]
                     else "Not added to that day's calorie budget."),
            ], tight=True, spacing=6),
            actions=[
                ft.TextButton("Delete", icon=ft.Icons.DELETE_OUTLINE, on_click=delete,
                              style=ft.ButtonStyle(color=ft.Colors.ERROR)),
                ft.TextButton("Remove from budget" if r["in_budget"] else "Add to budget", on_click=toggle),
                ft.FilledButton("Close", on_click=lambda e: ctx.page.pop_dialog()),
            ]))

    act = ex.BY_KEY.get(r["activity_key"])
    sub = f"{r['minutes']:g} min  ·  {r['detail']}"
    if show_day:
        sub = f"{date.fromisoformat(r['day']):%a %d %b}  ·  " + sub
    if r["in_budget"]:
        sub += "  ·  in budget"
    return ft.ListTile(
        leading=ft.Icon(_icon(act.icon) if act else ft.Icons.DIRECTIONS_RUN, color=ACCENT),
        title=ft.Text(r["name"], size=13, max_lines=1), subtitle=ft.Text(sub, size=11),
        trailing=ft.Text(f"{r['kcal']:.0f} kcal", size=13, weight=ft.FontWeight.W_500),
        dense=True, content_padding=ft.Padding.symmetric(horizontal=4), on_click=open_menu)


class CardioForm:
    """Activity picker + inputs + live result. `self.control` is a Column; `save()` logs it."""

    def __init__(self, ctx: AppContext, day: date, on_saved: Callable[[], None], compact: bool = False,
                 activity_key: str = "walk", minutes: float = 30, level: int | None = None):
        self.ctx, self.day, self.on_saved = ctx, day, on_saved
        self._initial_level = level
        s = ctx.settings
        self.sex = s.get("sex", "male")
        self.age = num(s.get("age"), 30) or 30
        self.imperial = s.get("units") == "imperial"
        self.weight_kg = num(s.get("weight_kg"), 75) or 75
        self.activity: ex.Activity = ex.BY_KEY.get(activity_key, ex.BY_KEY["walk"])

        self.search = ft.TextField(prefix_icon=ft.Icons.SEARCH, hint_text=f"Search {len(ex.ACTIVITIES)} activities ...",
                                   dense=True,
                                   on_change=lambda e: self._fill_list(), expand=True)
        self.category = ft.Dropdown(value=ALL, dense=True, width=210, on_select=lambda e: self._fill_list(),
                                    options=[ft.DropdownOption(c, c) for c in [ALL, *ex.CATEGORIES]])
        self.list = ft.Column(spacing=0, height=220 if compact else 320, scroll=ft.ScrollMode.AUTO)

        self.title = ft.Text(size=16, weight=ft.FontWeight.W_600)
        self.level = ft.Dropdown(label="Intensity", dense=True, on_select=lambda e: self._calc())
        self.speed = number_field("Speed", None, "mph" if self.imperial else "km/h", width=150,
                                  on_change=lambda e: self._calc())
        self.distance = number_field("or distance", None, "mi" if self.imperial else "km", width=150,
                                     on_change=lambda e: self._from_distance())
        self.power = number_field("Power", None, "W", width=150, on_change=lambda e: self._calc())
        self.incline = number_field("Incline", 0, "%", width=120, on_change=lambda e: self._calc())
        self.minutes = number_field("Duration", minutes, "min", width=150, on_change=lambda e: self._on_minutes())
        self.steps = number_field("Steps", 8000, "", width=150, on_change=lambda e: self._on_steps())
        self.hr = number_field("Avg heart rate (optional)", None, "bpm", width=200, on_change=lambda e: self._calc())
        days = [date.today() - timedelta(days=i) for i in range(8)]
        if day not in days:
            days.insert(0, day)
        names = {0: "Today", 1: "Yesterday"}
        self.day_pick = ft.Dropdown(label="Day", value=day.isoformat(), dense=True, width=170,
                                    options=[ft.DropdownOption(d.isoformat(), names.get((date.today() - d).days,
                                                                                         d.strftime("%a %d %b")))
                                             for d in days],
                                    on_select=self._on_day)
        recent = [r["activity_key"] for r in ctx.db.query(
            "SELECT activity_key, MAX(id) AS last FROM exercise_log GROUP BY activity_key ORDER BY last DESC LIMIT 6")
            if r["activity_key"] in ex.BY_KEY]
        self.recent = ft.Row([ft.Container(
            ft.Row([ft.Icon(_icon(ex.BY_KEY[k].icon), size=14), ft.Text(ex.BY_KEY[k].name, size=12)], spacing=4,
                   tight=True),
            padding=ft.Padding.symmetric(horizontal=10, vertical=5), border_radius=14,
            bgcolor=ft.Colors.with_opacity(0.08, ACCENT), ink=True,
            on_click=lambda e, k=k: self._pick(ex.BY_KEY[k])) for k in recent], wrap=True, spacing=6, run_spacing=6)
        w_disp = self.weight_kg * LB_PER_KG if self.imperial else self.weight_kg
        self.weight = number_field("Your weight", round(w_disp, 1), "lb" if self.imperial else "kg", width=150,
                                   on_change=lambda e: self._calc())
        self.inputs = ft.Row(wrap=True, spacing=10, run_spacing=10)
        self.result = ft.Text(size=30, weight=ft.FontWeight.BOLD, color=ACCENT)
        self.result_sub = hint("")
        self.in_budget = ft.Checkbox(label="Count it in my daily calorie budget",
                                     value=s.get("exercise_in_budget") == "1")
        self.save_btn = ft.FilledButton("Log workout", icon=ft.Icons.CHECK, on_click=self.save)

        self.control = ft.Column([
            *([hint("Recent"), self.recent] if recent else []),
            ft.Row([self.search, self.category], wrap=False, spacing=8),
            ft.Container(self.list, border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT), border_radius=10),
            ft.Container(height=4),
            self.title, self.inputs,
            ft.Row([self.result, ft.Text("kcal", size=14)], vertical_alignment=ft.CrossAxisAlignment.END, spacing=6),
            self.result_sub, self.in_budget,
        ], spacing=8, tight=True)
        self._fill_list()
        self.select(self.activity)

    # ---- picking --------------------------------------------------------------------------
    def _fill_list(self) -> None:
        cat = None if self.category.value in (None, ALL) else self.category.value
        acts = ex.search(self.search.value or "", cat)
        self.list.controls = [
            ft.ListTile(leading=ft.Icon(_icon(a.icon), size=20, color=ACCENT if a is self.activity else None),
                        title=ft.Text(a.name, size=13, weight=ft.FontWeight.W_600 if a is self.activity else None),
                        subtitle=ft.Text(a.category, size=11), dense=True, selected=a is self.activity,
                        on_click=lambda e, a=a: self._pick(a))
            for a in acts] or [hint("  Nothing found - try another word.")]
        self._update()

    def _pick(self, a: ex.Activity) -> None:
        self.select(a)
        self._fill_list()

    def select(self, a: ex.Activity) -> None:
        self.activity = a
        self.title.value = a.name
        if a.kind == "level":
            self.level.options = [ft.DropdownOption(str(i), f"{label}  (MET {met:g})")
                                  for i, (label, met) in enumerate(a.levels)]
            idx = self._initial_level if self._initial_level is not None and 0 <= self._initial_level < len(a.levels) \
                else (int(a.default) if a.default < len(a.levels) else 0)
            self._initial_level = None
            self.level.value = str(idx)
            fields = [self.level]
        elif a.kind == "power":
            self.power.value = f"{a.default:g}"
            fields = [self.power]
        else:
            v = a.default / ex.MPH if self.imperial else a.default
            self.speed.value = f"{v:.1f}"
            self.distance.value = ""
            fields = [self.speed, self.distance] + ([self.incline] if a.kind == "treadmill" else [])
        if a.kind == "steps":
            fields = [self.steps]
            self._on_steps(update=False)
        hr = [] if a.kind == "steps" else [self.hr]
        self.inputs.controls = [self.day_pick, *fields, self.minutes, self.weight, *hr]
        self._calc()

    # ---- maths ----------------------------------------------------------------------------
    def _speed_kmh(self) -> float | None:
        v = num(self.speed.value)
        if v is None or v <= 0:
            return None
        return v * ex.MPH if self.imperial else v

    def _from_distance(self) -> None:
        d, m = num(self.distance.value), num(self.minutes.value)
        if d and m and d > 0 and m > 0:
            self.speed.value = f"{d / (m / 60):.1f}"
        self._calc()

    def _on_steps(self, update: bool = True) -> None:
        st = num(self.steps.value)
        if st and st > 0:
            self.minutes.value = f"{ex.steps_minutes(st):.0f}"
        if update:
            self._calc()

    def _on_day(self, e) -> None:
        self.day = date.fromisoformat(e.control.value)

    def _hr(self) -> float | None:
        v = num(self.hr.value)
        return v if v and 60 <= v <= 220 and self.activity.kind != "steps" else None

    def _on_minutes(self) -> None:
        if (self.distance.value or "").strip():
            self._from_distance()
        else:
            self._calc()

    def _values(self):
        a = self.activity
        level = int(self.level.value or 0) if a.kind == "level" else 0
        value = None
        if a.kind in ("speed", "treadmill"):
            value = self._speed_kmh()
            if value is None:
                return None
        elif a.kind == "power":
            value = num(self.power.value)
            if not value or value <= 0:
                return None
        elif a.kind == "steps":
            value = num(self.steps.value)
            if not value or value <= 0:
                return None
        minutes = num(self.minutes.value)
        w = num(self.weight.value)
        if not minutes or minutes <= 0 or not w or w <= 0:
            return None
        kg = w / LB_PER_KG if self.imperial else w
        incline = num(self.incline.value, 0) or 0
        met = ex.met_for(a, level, value, incline)
        if (hr := self._hr()) is not None:   # heart-rate based estimate replaces the MET table
            met = max(1.0, ex.keytel_kcal_per_min(hr, kg, self.age, self.sex) * 60 / kg)
        return level, value, incline, minutes, kg, met

    def _calc(self) -> None:
        v = self._values()
        if v is None:
            self.result.value, self.result_sub.value = "-", "Fill in the fields above."
            self.save_btn.disabled = True
        else:
            level, value, incline, minutes, kg, met = v
            self.result.value = f"{ex.kcal_burned(met, kg, minutes):.0f}"
            basis = "from your heart rate (Keytel formula)" if self._hr() else f"MET {met:.1f}"
            self.result_sub.value = (f"{basis}  ·  {ex.net_kcal(met, kg, minutes):.0f} kcal above what you'd burn "
                                     f"resting  ·  {ex.kcal_burned(met, kg, 60):.0f} kcal per hour")
            self.save_btn.disabled = False
        self._update()

    def _update(self) -> None:
        try:
            self.ctx.page.update()
        except Exception:  # not mounted yet
            pass

    def save(self, e=None) -> bool:
        v = self._values()
        if v is None:
            return False
        level, value, incline, minutes, kg, met = v
        a = self.activity
        detail = ex.describe(a, level, value, incline, self.imperial)
        if (hr := self._hr()) is not None:
            detail += f", avg HR {hr:.0f}"
        self.ctx.db.add_exercise(self.day, a.key, a.name, detail,
                                 minutes, met, kg, ex.kcal_burned(met, kg, minutes), ex.net_kcal(met, kg, minutes),
                                 bool(self.in_budget.value))
        self.ctx.toast(f"Logged {a.name}: {ex.kcal_burned(met, kg, minutes):.0f} kcal")
        self.on_saved()
        return True


class CardioDialog:
    def __init__(self, ctx: AppContext, day: date, on_saved: Callable[[], None], activity_key: str = "walk",
                 minutes: float = 30, title: str | None = None, level: int | None = None):
        self.ctx, self.day, self.title = ctx, day, title
        self.form = CardioForm(ctx, day, on_saved, compact=True, activity_key=activity_key, minutes=minutes,
                               level=level)
        self.on_saved = on_saved

    def open(self) -> None:
        def save(e):
            if self.form.save():
                self.ctx.page.pop_dialog()

        self.form.save_btn.on_click = save
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text(self.title or "Log activity"),
            content=ft.Container(ft.Column([self.form.control], scroll=ft.ScrollMode.AUTO), width=560),
            actions=[ft.TextButton("Cancel", on_click=lambda e: self.ctx.page.pop_dialog()), self.form.save_btn]))


class CardioView:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.body = ft.Column(spacing=12)
        self.control = self.body
        self.refresh()

    def _changed(self) -> None:
        self.refresh()
        self.ctx.data_changed()
        self.ctx.page.update()

    def refresh(self) -> None:
        self.form = CardioForm(self.ctx, date.today(), self._changed)
        calc = card(section_title("Calories burned calculator", ft.Icons.LOCAL_FIRE_DEPARTMENT),
                    self.form.control,
                    ft.Row([self.form.save_btn], alignment=ft.MainAxisAlignment.END),
                    hint("Estimates use MET values from the Compendium of Physical Activities (2024) and ACSM "
                         "equations for treadmill incline: kcal = MET × body weight × hours. Real burn varies "
                         "about ±20 % between people."))
        self.body.controls = [columns(self.ctx.wide, [calc], [self._history_card(), self._budget_card()], 3, 2)]

    def _history_card(self) -> ft.Container:
        db = self.ctx.db
        end = date.today()
        rows = db.exercise_range(end - timedelta(days=29), end)
        week = [r for r in rows if r["day"] >= (end - timedelta(days=6)).isoformat()]
        stats = ft.Row([
            _stat(f"{sum(r['kcal'] for r in week):.0f}", "kcal, last 7 days"),
            _stat(f"{sum(r['minutes'] for r in week):.0f}", "minutes, last 7 days"),
            _stat(str(len({r['day'] for r in week})), "active days"),
        ], alignment=ft.MainAxisAlignment.SPACE_AROUND)
        tiles = [exercise_tile(self.ctx, r, self._changed, show_day=True) for r in rows[:40]]
        return card(section_title("Recent workouts", ft.Icons.HISTORY), stats,
                    *(tiles or [hint("No workouts logged in the last 30 days.")]),
                    hint("WHO recommends 150-300 min of moderate (or 75-150 min of vigorous) activity per week."))

    def _budget_card(self) -> ft.Container:
        sw = ft.Switch(label="Add exercise to my daily calorie budget",
                       value=self.ctx.settings.get("exercise_in_budget") == "1",
                       on_change=lambda e: self.ctx.db.set_setting("exercise_in_budget",
                                                                  "1" if e.control.value else "0"))
        return card(section_title("Eat back exercise calories?", ft.Icons.BALANCE), sw,
                    hint("Off: workouts are tracked separately and your calorie goal stays the same. "
                         "On: new workouts add the calories burned above resting to that day's goal. "
                         "Your goal already includes the training days you entered under Goals - if you count "
                         "workouts here as well, consider lowering the activity level there to avoid counting "
                         "them twice. You can change this per workout by tapping it."))


def _stat(value: str, label: str) -> ft.Column:
    return ft.Column([ft.Text(value, size=20, weight=ft.FontWeight.W_600), hint(label)], spacing=0,
                     horizontal_alignment=ft.CrossAxisAlignment.CENTER)
