"""Goals: profile, lifestyle, weight goal, macros, water."""

from __future__ import annotations

from datetime import date
from typing import Callable

import flet as ft

from ..nutrition import MIN_KCAL, compute_targets, eta_to_goal
from ..units import kg_to_display
from .common import AppContext, card, columns, hint, num, page_body, section_title
from .profile_form import ProfileForm


def targets_summary(values: dict[str, str]) -> list[ft.Control]:
    t = compute_targets(values)
    unit = values.get("body_weight_unit", "kg")
    pct_sum = sum(num(values.get(k), 0) or 0 for k in ("protein_pct", "carbs_pct", "fat_pct"))
    lines: list[ft.Control] = [
        ft.Text(f"{t.kcal:.0f} kcal / day", size=26, weight=ft.FontWeight.BOLD),
        ft.Text(f"Protein {t.protein_g} g  ·  Carbs {t.carbs_g} g  ·  Fat {t.fat_g} g  ·  Water {t.water_ml} ml"),
        hint(f"Resting (BMR) {t.bmr:.0f} kcal  ·  Daily burn (TDEE) {t.tdee:.0f} kcal"),
    ]
    goal, weight, rate = num(values.get("goal_weight_kg")), num(values.get("weight_kg")), num(values.get("rate_kg_per_week"), 0)
    if goal and weight and (eta := eta_to_goal(weight, goal, rate)):
        weeks = (eta - date.today()).days / 7
        lines.append(ft.Text(f"At this pace you reach {kg_to_display(goal, unit)} around {eta.strftime('%d %b %Y')} "
                             f"(~{weeks:.0f} weeks).", size=12))
    elif goal and weight and abs(goal - weight) > 0.5 and (rate or 0) != 0:
        lines.append(ft.Text("Pace direction doesn't match your goal weight.", size=12, color=ft.Colors.ERROR))
    if t.floored:
        lines.append(ft.Text(f"Raised to the {MIN_KCAL[values.get('sex', 'male')]} kcal safety minimum - "
                             "consider a slower pace.", size=12, color=ft.Colors.ORANGE_700))
    if abs(pct_sum - 100) > 0.5:
        lines.append(ft.Text(f"Macro split adds up to {pct_sum:g}% (should be 100%).", size=12, color=ft.Colors.ERROR))
    return lines


class GoalsView:
    def __init__(self, ctx: AppContext, rerun_setup: Callable[[], None]):
        self.ctx, self.rerun_setup = ctx, rerun_setup
        self.result = ft.Column(spacing=4)
        self.body = ft.Column(spacing=12)
        self.control = page_body(self.body)
        self.refresh()

    def refresh(self) -> None:
        s = self.ctx.settings
        self.form = ProfileForm(s, self._recalc)
        left = [
            card(section_title("Your targets", ft.Icons.FLAG), self.result),
            card(section_title("Body", ft.Icons.MONITOR_WEIGHT), self.form.body_box),
            card(section_title("Lifestyle", ft.Icons.DIRECTIONS_WALK), self.form.lifestyle_box),
            card(section_title("Weight goal", ft.Icons.FLAG), self.form.goal_box),
        ]
        right = [
            card(section_title("Macro split", ft.Icons.RESTAURANT_MENU), self.form.macro_box),
            card(section_title("Water", ft.Icons.WATER_DROP), self.form.water_box),
            card(section_title("Units", ft.Icons.STRAIGHTEN), self.form.units_box),
            ft.Row([ft.OutlinedButton("Run setup wizard again", icon=ft.Icons.RESTART_ALT,
                                      on_click=lambda e: self.rerun_setup()),
                    ft.FilledButton("Save goals", icon=ft.Icons.CHECK, on_click=self._save)],
                   alignment=ft.MainAxisAlignment.END, wrap=True),
        ]
        self.body.controls = [columns(self.ctx.wide, left, right, left_flex=1, right_flex=1), ft.Container(height=20)]
        self._recalc()

    def _recalc(self) -> None:
        if not hasattr(self, "form"):
            return  # form still being built
        self.result.controls = targets_summary(self.form.values())

    def _save(self, e) -> None:
        for k, v in self.form.values().items():
            self.ctx.db.set_setting(k, v)
        self.ctx.current_targets()  # snapshot today's target
        self.ctx.toast("Goals saved")
        self.ctx.data_changed()
