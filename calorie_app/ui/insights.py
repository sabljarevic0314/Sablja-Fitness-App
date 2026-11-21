"""Insights: what can I eat now, rule-based tips."""

from __future__ import annotations

from datetime import date

import flet as ft

from ..config import MEALS, MEAL_LABELS
from ..insights import build_insights, what_can_i_eat
from .common import AppContext, card, columns, hint, meal_for_now, page_body, section_title

KIND_STYLE = {"good": (ft.Icons.CHECK_CIRCLE, ft.Colors.GREEN_600), "tip": (ft.Icons.LIGHTBULB, ft.Colors.AMBER_700),
              "warn": (ft.Icons.WARNING_AMBER, ft.Colors.RED_600)}


class InsightsView:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.body = ft.Column(spacing=12)
        self.control = page_body(self.body)
        self.refresh()

    def _left_today(self) -> tuple[float, float]:
        t = self.ctx.current_targets()
        entries = self.ctx.db.entries_for_day(date.today())
        t.kcal += self.ctx.db.exercise_credit(date.today(), date.today()).get(date.today().isoformat(), 0)
        return t.kcal - sum(e["kcal"] for e in entries), t.protein_g - sum(e["protein"] for e in entries)

    def refresh(self) -> None:
        kcal_left, protein_left = self._left_today()
        left = [self._eat_card(kcal_left, protein_left)]
        right = [self._insights_card()]
        self.body.controls = [columns(self.ctx.wide, left, right, left_flex=1, right_flex=1), ft.Container(height=20)]

    # ---- what can I eat -------------------------------------------------------------------
    def _eat_card(self, kcal_left: float, protein_left: float) -> ft.Container:
        sugg = what_can_i_eat(self.ctx.db, kcal_left, protein_left)
        head = (f"{kcal_left:.0f} kcal and {max(0, protein_left):.0f} g protein left today"
                if kcal_left > 0 else "You've reached today's calorie target.")
        rows: list[ft.Control] = []
        for s in sugg:
            rows.append(ft.ListTile(
                title=ft.Text(s.food.display_name, size=13, max_lines=1),
                subtitle=ft.Text(f"{s.label} ({s.grams:g} g)  ·  {s.kcal:.0f} kcal  ·  P {s.protein:.0f} g  ·  "
                                 f"{s.food.source}", size=11),
                trailing=ft.IconButton(ft.Icons.ADD_CIRCLE_OUTLINE, tooltip="Add to today",
                                       on_click=lambda e, s=s: self._add_items([(s.food, s.grams)])),
                dense=True))
        if not rows and kcal_left > 50:
            rows.append(hint("Favourite some foods or log a few days - suggestions come from foods you actually eat."))
        return card(section_title("What can I eat?", ft.Icons.RESTAURANT), ft.Text(head, weight=ft.FontWeight.W_500),
                    *rows, hint("From your favourites, recent foods and recipes; one typical portion each."))

    def _add_items(self, items, meal: str | None = None) -> None:
        dd = ft.Dropdown(label="Meal", value=meal or meal_for_now(),
                         options=[ft.DropdownOption(key=k, text=t) for k, t, _ in MEALS])

        def add(e):
            for f, g in items:
                self.ctx.db.add_entry(date.today(), dd.value, f, g)
            self.ctx.page.pop_dialog()
            self.ctx.toast(f"Added {len(items)} item(s) to {MEAL_LABELS[dd.value]}")
            self.ctx.data_changed()
            self.ctx.page.update()

        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Add to today"),
            content=ft.Column([dd, *[ft.Text(f"• {f.display_name} - {g:g} g", size=13) for f, g in items]],
                              tight=True, width=420),
            actions=[ft.TextButton("Cancel", on_click=lambda e: self.ctx.page.pop_dialog()),
                     ft.FilledButton("Add", on_click=add)]))

    # ---- rule-based insights --------------------------------------------------------------
    def _insights_card(self) -> ft.Container:
        items = build_insights(self.ctx.db)
        rows = []
        for i in items:
            icon, color = KIND_STYLE[i.kind]
            rows.append(ft.Row([ft.Icon(icon, color=color, size=22),
                                ft.Column([ft.Text(i.title, weight=ft.FontWeight.W_600, size=14),
                                           ft.Text(i.detail, size=12)], spacing=2, expand=True)],
                               vertical_alignment=ft.CrossAxisAlignment.START))
        return card(section_title("Insights (last 14 days)", ft.Icons.INSIGHTS), *rows)
