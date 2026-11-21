"""Profile/goal form shared by the setup wizard and the Goals tab.

State is kept in metric (`self.state`, same keys as settings); fields convert for display."""

from __future__ import annotations

from typing import Callable

import flet as ft

from ..nutrition import ACTIVITY_LEVELS, JOB_TYPES, activity_from_lifestyle
from ..units import cm_to_ft_in, ft_in_to_cm, kg_to_unit_parts, weight_input_to_kg
from .common import hint, num, number_field

STEP_OPTIONS = [(3000, "Under 5,000 steps"), (6500, "5,000 - 8,000"), (10000, "8,000 - 12,000"),
                (13000, "Over 12,000")]
PACES = {
    "lose": [(-0.25, "Slow: 0.25 kg / week"), (-0.5, "Steady: 0.5 kg / week (recommended)"),
             (-0.75, "Fast: 0.75 kg / week"), (-1.0, "Very fast: 1 kg / week")],
    "maintain": [(0.0, "Maintain weight")],
    "gain": [(0.25, "Lean gain: 0.25 kg / week (recommended)"), (0.5, "Faster gain: 0.5 kg / week")],
}
KEYS = ["units", "body_weight_unit", "sex", "age", "height_cm", "weight_kg", "job_type", "training_days",
        "daily_steps", "activity", "goal_weight_kg", "rate_kg_per_week", "protein_pct", "carbs_pct", "fat_pct",
        "water_goal_ml", "water_step_ml", "calorie_target_override"]


class ProfileForm:
    def __init__(self, settings: dict[str, str], on_change: Callable[[], None]):
        self.state = {k: settings.get(k, "") for k in KEYS}
        self._on_change = on_change
        self._building = False
        self.units_box = ft.Column(spacing=10)
        self.body_box = ft.Column(spacing=10)
        self.lifestyle_box = ft.Column(spacing=10)
        self.goal_box = ft.Column(spacing=10)
        self.macro_box = ft.Column(spacing=10)
        self.water_box = ft.Column(spacing=10)
        self.build_all()

    # ---- helpers --------------------------------------------------------------------------
    def on_change(self) -> None:
        if not self._building:  # building the fields sets defaults - don't notify the parent then
            self._on_change()

    def _set(self, key: str, value) -> None:
        self.state[key] = "" if value is None else (f"{value:g}" if isinstance(value, float) else str(value))
        self.on_change()

    def _weight_fields(self, key: str, label: str) -> list[ft.Control]:
        unit = self.state["body_weight_unit"] or "kg"
        kg = num(self.state.get(key))
        main_v, extra_v = kg_to_unit_parts(kg, unit) if kg else (None, None)
        main = number_field(label, main_v, suffix=unit, width=130)
        extra = number_field("", extra_v, suffix="lb", width=95) if unit == "st" else None

        def changed(e):
            v = num(main.value)
            self._set(key, None if v is None else round(weight_input_to_kg(v, unit, num(extra.value, 0) if extra else 0), 2))
        main.on_change = changed
        if extra:
            extra.on_change = changed
        return [main, extra] if extra else [main]

    def _height_fields(self) -> list[ft.Control]:
        cm = num(self.state["height_cm"], 175) or 175
        if self.state["units"] == "imperial":
            ft_v, in_v = cm_to_ft_in(cm)
            f_ft = number_field("Height", ft_v, suffix="ft", width=95)
            f_in = number_field("", in_v, suffix="in", width=95)

            def changed(e):
                self._set("height_cm", round(ft_in_to_cm(num(f_ft.value, 0) or 0, num(f_in.value, 0) or 0), 1))
            f_ft.on_change = f_in.on_change = changed
            return [f_ft, f_in]
        f = number_field("Height", cm, suffix="cm", width=120)
        f.on_change = lambda e: self._set("height_cm", num(f.value))
        return [f]

    # ---- sections -------------------------------------------------------------------------
    def build_all(self) -> None:
        self._building = True
        try:
            self._build_all()
        finally:
            self._building = False

    def _build_all(self) -> None:
        s = self.state

        def units_changed(e):
            self.state["units"] = e.control.selected[0]
            self.state["body_weight_unit"] = "lb" if self.state["units"] == "imperial" else "kg"
            self.build_all()
            self.on_change()

        def weight_unit_changed(e):
            self.state["body_weight_unit"] = e.control.selected[0]
            self.build_all()
            self.on_change()

        self.units_box.controls = [
            ft.Text("Measurements"),
            ft.SegmentedButton(segments=[ft.Segment(value="metric", label=ft.Text("Metric (kg, cm, g)")),
                                         ft.Segment(value="imperial", label=ft.Text("Imperial (lb, ft, oz)"))],
                               selected=[s["units"] or "metric"], on_change=units_changed),
            ft.Text("Body weight in"),
            ft.SegmentedButton(segments=[ft.Segment(value="kg", label=ft.Text("kg")),
                                         ft.Segment(value="lb", label=ft.Text("lb")),
                                         ft.Segment(value="st", label=ft.Text("stone"))],
                               selected=[s["body_weight_unit"] or "kg"], on_change=weight_unit_changed),
        ]

        age = number_field("Age", s["age"], suffix="years", width=120)
        age.on_change = lambda e: self._set("age", num(age.value))
        self.body_box.controls = [
            ft.SegmentedButton(segments=[ft.Segment(value="male", label=ft.Text("Male")),
                                         ft.Segment(value="female", label=ft.Text("Female"))],
                               selected=[s["sex"] or "male"],
                               on_change=lambda e: self._set("sex", e.control.selected[0])),
            hint("Used only for the energy formula (Mifflin-St Jeor)."),
            ft.Row([age, *self._height_fields()], wrap=True),
            ft.Row(self._weight_fields("weight_kg", "Current weight"), wrap=True),
        ]

        job = ft.Dropdown(label="Work / daily life", dense=True, expand=True, value=s["job_type"] or "desk",
                          options=[ft.DropdownOption(key=k, text=t) for k, t in JOB_TYPES])
        days_label = ft.Text()
        training = ft.Slider(min=0, max=7, divisions=7, value=num(s["training_days"], 2) or 0, label="{value} days")
        steps = ft.Dropdown(label="Typical daily steps", dense=True, expand=True,
                            value=str(min(STEP_OPTIONS, key=lambda o: abs(o[0] - (num(s["daily_steps"], 5000) or 0)))[0]),
                            options=[ft.DropdownOption(key=str(v), text=t) for v, t in STEP_OPTIONS])
        activity = ft.Dropdown(label="Activity level (set from your answers - adjust if needed)", dense=True,
                               expand=True, value=str(float(num(s["activity"], 1.375) or 1.375)),
                               options=[ft.DropdownOption(key=str(v), text=t) for v, t in ACTIVITY_LEVELS])

        def lifestyle_changed(e=None):
            days_label.value = f"Training / sport: {int(training.value)} day(s) per week"
            self.state["job_type"], self.state["training_days"] = job.value, str(int(training.value))
            self.state["daily_steps"] = steps.value
            a = activity_from_lifestyle(job.value, training.value, float(steps.value))
            activity.value = str(a)
            self._set("activity", a)

        job.on_select = steps.on_select = training.on_change = lifestyle_changed
        activity.on_select = lambda e: self._set("activity", float(activity.value))
        days_label.value = f"Training / sport: {int(training.value)} day(s) per week"
        self.lifestyle_box.controls = [ft.Row([job]), days_label, training, ft.Row([steps]), ft.Row([activity])]

        rate = num(s["rate_kg_per_week"], -0.5) or 0.0
        direction = "lose" if rate < 0 else "gain" if rate > 0 else "maintain"
        pace = ft.Dropdown(label="Pace", dense=True, expand=True)
        weekly_hint = hint("")

        def set_direction(d: str, keep: bool = False):
            pace.options = [ft.DropdownOption(key=str(v), text=t) for v, t in PACES[d]]
            values = [v for v, _ in PACES[d]]
            pace.value = str(rate if keep and rate in values else values[1 if len(values) > 2 else 0])
            self._set("rate_kg_per_week", float(pace.value))
            pace_changed()

        def pace_changed(e=None):
            self._set("rate_kg_per_week", float(pace.value))
            w = num(self.state["weight_kg"])
            r = abs(float(pace.value))
            weekly_hint.value = ("This is more than 1% of your body weight per week - consider a slower pace."
                                 if w and r > 0.01 * w else "")
            if e is not None:
                self.on_change()
        pace.on_select = pace_changed
        set_direction(direction, keep=True)
        self.goal_box.controls = [
            ft.SegmentedButton(segments=[ft.Segment(value="lose", label=ft.Text("Lose")),
                                         ft.Segment(value="maintain", label=ft.Text("Maintain")),
                                         ft.Segment(value="gain", label=ft.Text("Gain"))],
                               selected=[direction], on_change=lambda e: set_direction(e.control.selected[0])),
            ft.Row(self._weight_fields("goal_weight_kg", "Goal weight"), wrap=True),
            ft.Row([pace]), weekly_hint,
        ]

        fields = {}
        for key, label in (("protein_pct", "Protein"), ("carbs_pct", "Carbs"), ("fat_pct", "Fat")):
            f = number_field(label, s[key], suffix="%", width=105)
            f.on_change = lambda e, key=key: self._set(key, num(e.control.value))
            fields[key] = f
        override = number_field("Manual kcal target (optional)", s["calorie_target_override"], suffix="kcal", expand=True)
        override.on_change = lambda e: self._set("calorie_target_override", num(override.value))
        self.macro_box.controls = [ft.Row(list(fields.values()), wrap=True), ft.Row([override]),
                                   hint("Leave the manual target empty to use the calculated one.")]

        water = number_field("Water goal", s["water_goal_ml"], suffix="ml", width=140)
        water.on_change = lambda e: self._set("water_goal_ml", num(water.value))
        glass = number_field("Glass size", s["water_step_ml"], suffix="ml", width=130)
        glass.on_change = lambda e: self._set("water_step_ml", num(glass.value))
        self.water_box.controls = [ft.Row([water, glass], wrap=True),
                                   hint("A common guide is about 30-35 ml per kg of body weight per day.")]

    def values(self) -> dict[str, str]:
        return dict(self.state)
