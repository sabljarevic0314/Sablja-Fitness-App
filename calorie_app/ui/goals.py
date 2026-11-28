"""Goals: profile, lifestyle, weight goal, macros, water."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Callable

import flet as ft

from ..nutrition import MIN_KCAL, adaptive_tdee, compute_targets, eta_to_goal
from ..units import kg_to_display
from .common import ACCENT, AppContext, card, columns, hint, num, page_body, section_title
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
            self._adaptive_card(s),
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

    def _adaptive_card(self, s: dict[str, str]) -> ft.Container:
        end = date.today()
        start = end - timedelta(days=35)
        totals = self.ctx.db.daily_totals(start, end)
        weights = self.ctx.db.weights(start, end)
        rate = float(s.get("rate_kg_per_week") or 0)
        sex = s.get("sex", "male")
        est = adaptive_tdee(totals, weights, rate, sex)
        override = (s.get("calorie_target_override") or "").strip()
        if not est:
            return card(
                section_title("Adaptive TDEE check-in", ft.Icons.AUTO_AWESOME),
                hint("Calculates your real daily burn from what you actually eat and how your weight trend moves. "
                     "Log at least 7 days of food and 3 weigh-ins over 2+ weeks to unlock."),
            )
        t = compute_targets(s)
        diff = est["suggested_kcal"] - t.kcal
        unit = s.get("body_weight_unit", "kg")
        trend_txt = f"{est['weekly_kg']:+.2f} kg/wk" if unit == "kg" else f"{est['weekly_kg'] * 2.2046:+.2f} lb/wk"

        def apply_suggested(e):
            self.ctx.db.set_setting("calorie_target_override", str(est["suggested_kcal"]))
            self.ctx.current_targets()
            self.ctx.toast(f"Applied adaptive target: {est['suggested_kcal']} kcal/day")
            self.refresh()
            self.ctx.data_changed()
            self.ctx.page.update()

        def clear_override(e):
            self.ctx.db.set_setting("calorie_target_override", "")
            self.ctx.current_targets()
            self.ctx.toast("Returned to formula target")
            self.refresh()
            self.ctx.data_changed()
            self.ctx.page.update()

        btns: list[ft.Control] = [ft.FilledButton(f"Apply {est['suggested_kcal']} kcal/day",
                                                  icon=ft.Icons.CHECK, on_click=apply_suggested)]
        if override:
            btns.append(ft.OutlinedButton("Reset to formula", on_click=clear_override))
        return card(
            section_title("Adaptive TDEE check-in", ft.Icons.AUTO_AWESOME,
                          ft.Text(f"Real TDEE ~{est['tdee']} kcal", size=13, weight=ft.FontWeight.W_600, color=ACCENT)),
            ft.Text(f"Suggested target: {est['suggested_kcal']} kcal/day"
                    + (f" ({diff:+.0f} vs current)" if abs(diff) >= 10 else " (matches your current target)"),
                    size=14, weight=ft.FontWeight.W_600),
            hint(f"Based on {est['logged_days']} logged days (avg {est['avg_kcal']} kcal/day) and "
                 f"{est['weigh_ins']} weigh-ins over {est['span_days']} days (trend {trend_txt})."),
            ft.Row(btns, wrap=True, spacing=8),
        )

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
