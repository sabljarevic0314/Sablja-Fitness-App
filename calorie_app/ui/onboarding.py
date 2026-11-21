"""First-run setup wizard: units -> body -> lifestyle -> goal -> water -> summary."""

from __future__ import annotations

from typing import Callable

import flet as ft

from ..config import PROJECT_ROOT
from ..units import kg_to_display
from .common import ACCENT, AppContext, hint, num
from .goals import targets_summary
from .profile_form import ProfileForm


class OnboardingView:
    def __init__(self, ctx: AppContext, on_done: Callable[[], None]):
        self.ctx, self.on_done = ctx, on_done
        self.step = 0
        self.form = ProfileForm(ctx.settings, self._changed)
        self.summary = ft.Column(spacing=6)
        self.error = ft.Text(color=ft.Colors.ERROR)
        self.steps: list[tuple[str, str, Callable[[], list[ft.Control]]]] = [
            ("Welcome", "Let's set up your personal targets. It takes about a minute.", self._welcome),
            ("Units", "How do you like to measure?", lambda: [self.form.units_box]),
            ("About you", "Used to estimate how much energy your body uses.", lambda: [self.form.body_box]),
            ("Lifestyle", "How active is a normal week?", lambda: [self.form.lifestyle_box]),
            ("Your goal", "Slow and steady works best and is easiest to keep.", lambda: [self.form.goal_box]),
            ("Water", "Set a daily water goal.", self._water),
            ("All set", "Here are your daily targets. You can change everything later under Goals.", self._summary),
        ]
        self.title = ft.Text(size=26, weight=ft.FontWeight.BOLD)
        self.subtitle = ft.Text(size=14, color=ft.Colors.ON_SURFACE_VARIANT)
        self.content = ft.Column(spacing=12)
        self.progress = ft.ProgressBar(value=0, color=ACCENT, bar_height=6, border_radius=3)
        self.back_btn = ft.TextButton("Back", icon=ft.Icons.CHEVRON_LEFT, on_click=lambda e: self._go(-1))
        self.next_btn = ft.FilledButton("Next", icon=ft.Icons.CHEVRON_RIGHT, on_click=lambda e: self._go(1))
        self.control = ft.Column([
            ft.ResponsiveRow([ft.Container(
                ft.Column([
                    self.progress, ft.Container(height=8), self.title, self.subtitle, ft.Container(height=8),
                    self.content, self.error, ft.Container(height=12),
                    ft.Row([self.back_btn, self.next_btn], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ], spacing=6),
                padding=24, border_radius=20, bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                col={"xs": 12, "md": 9, "lg": 6, "xl": 5},
            )], alignment=ft.MainAxisAlignment.CENTER),
        ], scroll=ft.ScrollMode.AUTO, expand=True, alignment=ft.MainAxisAlignment.CENTER)
        self._render()

    def _changed(self) -> None:
        if self.step == len(self.steps) - 1:
            self._fill_summary()

    # ---- steps ----------------------------------------------------------------------------
    def _welcome(self) -> list[ft.Control]:
        return [
            ft.Image(src=(PROJECT_ROOT / "assets" / "icon.png").read_bytes(), width=120, height=120),
            ft.Text("Sablja Calorie Counter uses official food databases (USDA, Health Canada, Anses, "
                    "UK CoFID, Japan MEXT ...) so the numbers you log are trustworthy."),
            hint("Your data stays on this computer."),
        ]

    def _water(self) -> list[ft.Control]:
        w = num(self.form.state.get("weight_kg"))
        if w and not num(self.form.state.get("water_goal_ml")):
            self.form.state["water_goal_ml"] = str(int(round(w * 33 / 250) * 250))
            self.form.build_all()
        return [self.form.water_box]

    def _summary(self) -> list[ft.Control]:
        self._fill_summary()
        return [self.summary]

    def _fill_summary(self) -> None:
        v = self.form.values()
        unit = v.get("body_weight_unit", "kg")
        self.summary.controls = targets_summary(v) + [
            hint(f"Now {kg_to_display(num(v['weight_kg']), unit)}  ->  goal "
                 f"{kg_to_display(num(v.get('goal_weight_kg')), unit) or '-'}"),
        ]

    # ---- navigation -----------------------------------------------------------------------
    def _validate(self) -> str:
        v = self.form.values()
        if self.step == 2:
            if not (10 <= (num(v["age"], 0) or 0) <= 110):
                return "Please enter your age."
            if not (100 <= (num(v["height_cm"], 0) or 0) <= 250):
                return "Please enter your height."
            if not (25 <= (num(v["weight_kg"], 0) or 0) <= 400):
                return "Please enter your weight."
        return ""

    def _go(self, delta: int) -> None:
        if delta > 0 and (err := self._validate()):
            self.error.value = err
            self.ctx.page.update()
            return
        self.error.value = ""
        if delta > 0 and self.step == len(self.steps) - 1:
            self._finish()
            return
        self.step = max(0, min(len(self.steps) - 1, self.step + delta))
        self._render()
        self.ctx.page.update()

    def _render(self) -> None:
        title, subtitle, builder = self.steps[self.step]
        self.title.value, self.subtitle.value = title, subtitle
        self.content.controls = builder()
        self.progress.value = self.step / (len(self.steps) - 1)
        self.back_btn.visible = self.step > 0
        last = self.step == len(self.steps) - 1
        self.next_btn.content = "Start tracking" if last else ("Let's go" if self.step == 0 else "Next")
        self.next_btn.icon = ft.Icons.CHECK if last else ft.Icons.CHEVRON_RIGHT

    def _finish(self) -> None:
        db = self.ctx.db
        for k, v in self.form.values().items():
            db.set_setting(k, v)
        db.set_setting("onboarded", "1")
        self.ctx.current_targets()
        self.on_done()
