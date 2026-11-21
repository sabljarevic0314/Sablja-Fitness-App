"""Search the food tables and add an item to a meal."""

from __future__ import annotations

from datetime import date
from typing import Callable

import flet as ft

from ..config import MEAL_LABELS
from ..db import SOURCE_LABEL, SOURCE_RECIPE, Food
from ..units import G_PER_OZ
from .common import ACCENT, AppContext, num, number_field


def food_subtitle(f: Food) -> str:
    tag = "  ⚠ user-entered" if f.source == SOURCE_LABEL else ""
    return (f"{f.kcal:.0f} kcal · P {f.protein:.1f} · C {f.carbs:.1f} · F {f.fat:.1f}  per 100 g  ·  "
            f"{f.source}{tag}")


def source_dropdown(ctx: AppContext, value: str, on_select, width: int = 220) -> ft.Dropdown:
    sources = [s for s, _ in ctx.db.foods_by_source()]
    return ft.Dropdown(
        label="Source", dense=True, width=width, value=value if value in sources else "",
        options=[ft.DropdownOption(key="", text="All sources")] +
                [ft.DropdownOption(key=s, text=s) for s in sources],
        on_select=on_select,
    )


class AddFoodDialog:
    def __init__(self, ctx: AppContext, day: date, meal: str, on_added: Callable[[], None]):
        self.ctx, self.day, self.meal, self.on_added = ctx, day, meal, on_added
        self.selected: Food | None = None
        settings = ctx.settings
        self.preferred = settings.get("preferred_source") or None
        self.imperial = settings.get("units") == "imperial"

        self.search = ft.TextField(
            hint_text="Search foods, e.g. 'oats', 'chicken breast roasted', 'pizza'",
            prefix_icon=ft.Icons.SEARCH, autofocus=True, dense=True, on_change=self._on_search, expand=True,
        )
        self.source = source_dropdown(ctx, settings.get("search_source", ""), self._on_source)
        self.results = ft.ListView(spacing=0, height=380)
        self.create_row = ft.Row([
            ft.TextButton("Food from label", icon=ft.Icons.RECEIPT_LONG, on_click=self._new_label),
            ft.TextButton("New recipe", icon=ft.Icons.MENU_BOOK, on_click=self._new_recipe),
        ], wrap=True, spacing=0)
        self.list_panel = ft.Column([ft.Row([self.search, self.source]), self.results, self.create_row],
                                    spacing=8, tight=True)

        # detail panel
        self.detail_title = ft.Text(size=15, weight=ft.FontWeight.W_600)
        self.detail_source = ft.Text(size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.portion = ft.Dropdown(label="Portion", dense=True, expand=True, on_select=self._on_portion)
        self.amount = number_field("Amount", 100, width=110, on_change=lambda e: self._update_preview())
        self.unit = ft.Dropdown(dense=True, width=90, value="oz" if self.imperial else "g",
                                options=[ft.DropdownOption(key="g", text="g"), ft.DropdownOption(key="oz", text="oz")],
                                on_select=self._on_unit)
        self.preview = ft.Text(size=14)
        self.fav_btn = ft.IconButton(ft.Icons.STAR_BORDER, tooltip="Favorite", on_click=self._toggle_fav)
        self.detail_panel = ft.Column(
            [
                ft.Row([ft.IconButton(ft.Icons.CHEVRON_LEFT, on_click=self._back),
                        ft.Column([self.detail_title, self.detail_source], spacing=2, expand=True),
                        self.fav_btn]),
                ft.Row([self.portion, self.amount, self.unit]),
                self.preview,
            ],
            spacing=12, tight=True, visible=False,
        )

        self.add_btn = ft.FilledButton("Add", icon=ft.Icons.ADD, disabled=True, on_click=self._add)
        self.dialog = ft.AlertDialog(
            title=ft.Text(f"Add to {MEAL_LABELS[meal]}"),
            content=ft.Container(ft.Column([self.list_panel, self.detail_panel], tight=True), width=620),
            actions=[ft.TextButton("Cancel", on_click=lambda e: ctx.page.pop_dialog()), self.add_btn],
        )
        self._show_list(self._default_foods())

    def open(self) -> None:
        self.ctx.page.show_dialog(self.dialog)

    # ---- list -----------------------------------------------------------------------------
    def _default_foods(self) -> list[tuple[str, list[Food]]]:
        db = self.ctx.db
        groups = []
        favs = db.favorite_foods()
        if favs:
            groups.append(("Favorites", favs))
        fav_ids = {f.id for f in favs}
        if recent := [f for f in db.recent_foods() if f.id not in fav_ids]:
            groups.append(("Recent", recent))
        if recipes := db.own_foods(SOURCE_RECIPE):
            groups.append(("My recipes", recipes[:10]))
        return groups

    def _show_list(self, groups: list[tuple[str, list[Food]]]) -> None:
        self.results.controls.clear()
        for header, foods in groups:
            if header:
                self.results.controls.append(ft.Text(header, size=12, weight=ft.FontWeight.W_600, color=ACCENT))
            for f in foods:
                self.results.controls.append(ft.ListTile(
                    title=ft.Text(f.display_name, size=14, max_lines=2),
                    subtitle=ft.Text(food_subtitle(f), size=11),
                    dense=True, on_click=lambda e, f=f: self._select(f),
                ))
        if not self.results.controls:
            self.results.controls.append(ft.Text(
                "Type to search the official food databases." if not self.search.value else
                "No matches. Try fewer or different words, another source, or create it from a package label "
                "or as a recipe below.", color=ft.Colors.ON_SURFACE_VARIANT))

    def _on_search(self, e=None) -> None:
        text = (self.search.value or "").strip()
        if len(text) < 2:
            self._show_list(self._default_foods())
        else:
            self._show_list([("", self.ctx.db.search_foods(text, 60, source=self.source.value or None,
                                                           preferred_source=self.preferred))])

    def _on_source(self, e) -> None:
        self.ctx.db.set_setting("search_source", self.source.value or "")
        self._on_search()

    def _new_label(self, e) -> None:
        from .custom_foods import LabelFoodDialog
        self.ctx.page.pop_dialog()
        LabelFoodDialog(self.ctx, self._reopen_with).open()

    def _new_recipe(self, e) -> None:
        from .custom_foods import RecipeDialog
        self.ctx.page.pop_dialog()
        RecipeDialog(self.ctx, self._reopen_with).open()

    def _reopen_with(self, food_id: int) -> None:
        self.ctx.data_changed()
        f = self.ctx.db.get_food(food_id)
        self.open()
        if f:
            self._select(f)
        self.ctx.page.update()

    # ---- detail ---------------------------------------------------------------------------
    def _grams(self) -> float:
        amount = num(self.amount.value, 0) or 0
        return amount * G_PER_OZ if self.unit.value == "oz" else amount

    def _set_grams(self, grams: float) -> None:
        self.amount.value = f"{grams / G_PER_OZ:.2f}" if self.unit.value == "oz" else f"{round(grams, 1):g}"

    def _select(self, f: Food) -> None:
        self.selected = f
        self.detail_title.value = f.display_name
        self.detail_source.value = food_subtitle(f) + (f"  ·  {f.category}" if f.category else "")
        self.fav_btn.icon = ft.Icons.STAR if self.ctx.db.is_favorite(f.id) else ft.Icons.STAR_BORDER
        opts = [ft.DropdownOption(key="100", text="100 g")]
        opts += [ft.DropdownOption(key=f"{g:g}", text=f"{label} ({g:g} g)") for label, g in self.ctx.db.portions_for(f.id)]
        self.portion.options = opts
        self.portion.value = opts[1].key if len(opts) > 1 else "100"
        self._set_grams(float(self.portion.value))
        self.list_panel.visible, self.detail_panel.visible = False, True
        self.add_btn.disabled = False
        self._update_preview()

    def _back(self, e) -> None:
        self.selected = None
        self.list_panel.visible, self.detail_panel.visible = True, False
        self.add_btn.disabled = True

    def _on_portion(self, e) -> None:
        self._set_grams(float(self.portion.value))
        self._update_preview()

    def _on_unit(self, e) -> None:
        # keep the same weight: the field still holds the amount in the *previous* unit
        amount = num(self.amount.value, 0) or 0
        grams = amount if self.unit.value == "oz" else amount * G_PER_OZ
        self._set_grams(grams)
        self._update_preview()

    def _update_preview(self) -> None:
        g = self._grams()
        if self.selected:
            v = self.selected.scaled(g)
            self.preview.value = (f"{g:.0f} g  =  {v['kcal']:.0f} kcal   ·   protein {v['protein']:.1f} g   ·   "
                                  f"carbs {v['carbs']:.1f} g   ·   fat {v['fat']:.1f} g")
        self.add_btn.disabled = not self.selected or g <= 0

    def _toggle_fav(self, e) -> None:
        if self.selected:
            on = self.ctx.db.toggle_favorite(self.selected.id)
            self.fav_btn.icon = ft.Icons.STAR if on else ft.Icons.STAR_BORDER

    def _add(self, e) -> None:
        g = self._grams()
        if not self.selected or g <= 0:
            return
        self.ctx.db.add_entry(self.day, self.meal, self.selected, round(g, 1))
        self.ctx.page.pop_dialog()
        self.ctx.toast(f"Added {g:.0f} g {self.selected.display_name}")
        self.on_added()
