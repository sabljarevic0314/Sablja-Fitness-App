"""Fitness tab: Cardio (calories burned + workout log) and Weights (plans + exercise guide)."""

from __future__ import annotations

import flet as ft

from .cardio import CardioView
from .common import AppContext, page_body
from .lifting import WeightsView


class FitnessView:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.tab = "cardio"
        self.cardio = CardioView(ctx)
        self.weights = WeightsView(ctx)
        self.switch = ft.SegmentedButton(
            segments=[ft.Segment(value="cardio", label=ft.Text("Cardio"), icon=ft.Icon(ft.Icons.DIRECTIONS_RUN)),
                      ft.Segment(value="weights", label=ft.Text("Weight training"),
                                 icon=ft.Icon(ft.Icons.FITNESS_CENTER))],
            selected=[self.tab], on_change=self._on_tab)
        self.holder = ft.Container()
        self.control = page_body(ft.Column([ft.Row([self.switch], alignment=ft.MainAxisAlignment.CENTER),
                                            self.holder], spacing=12))
        self.refresh()

    def _on_tab(self, e) -> None:
        self.tab = e.control.selected[0]
        self.refresh()
        self.ctx.page.update()

    def refresh(self) -> None:
        view = self.cardio if self.tab == "cardio" else self.weights
        view.refresh()
        self.switch.selected = [self.tab]
        self.holder.content = view.control
