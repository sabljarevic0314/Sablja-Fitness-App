"""Foods that aren't in an official table: package-label foods, recipes, and quick-add calories."""

from __future__ import annotations

from datetime import date
from typing import Callable

import flet as ft

from ..config import MEALS, MEAL_LABELS
from ..db import SOURCE_RECIPE, Food
from .common import ACCENT, AppContext, hint, meal_for_now, num, number_field

KJ_PER_KCAL = 4.184


# ---- my own food (package label, restaurant info, own numbers) ----------------------------
class LabelFoodDialog:
    """A food the user types in: name + calories required, everything else optional. Values come from a
    package label or any number the user trusts. Stored per 100 g, always marked as user-entered.
    Per serving without a known weight: 1 serving is stored as a nominal 100 g portion."""

    def __init__(self, ctx: AppContext, on_saved: Callable[[int], None], food: Food | None = None):
        self.ctx, self.on_saved, self.food = ctx, on_saved, food
        serving = next((g for label, g in ctx.db.portions_for(food.id) if label == "1 serving"), None) if food else None

        self.name = ft.TextField(label="Food name", value=food.name if food else "", autofocus=True, dense=True)
        self.brand = ft.TextField(label="Brand (optional)", value=(food.brand or "") if food else "", dense=True)
        self.basis = ft.SegmentedButton(
            segments=[ft.Segment(value="100", label=ft.Text("per 100 g / ml")),
                      ft.Segment(value="serving", label=ft.Text("per serving / piece"))],
            selected=["100"], on_change=self._basis_changed)
        self.serving = number_field("Serving weight (optional)", serving, suffix="g", width=190)
        self.energy_unit = ft.SegmentedButton(
            segments=[ft.Segment(value="kcal", label=ft.Text("kcal")), ft.Segment(value="kJ", label=ft.Text("kJ"))],
            selected=["kcal"])
        v = lambda attr: getattr(food, attr) if food else None  # noqa: E731
        self.energy = number_field("Calories (required)", v("kcal"), width=170)
        self.fat = number_field("Fat", v("fat"), suffix="g", width=110)
        self.carbs = number_field("Carbohydrate", v("carbs"), suffix="g", width=130)
        self.sugar = number_field("of which sugars", v("sugar"), suffix="g", width=130)
        self.fiber = number_field("Fibre", v("fiber"), suffix="g", width=110)
        self.protein = number_field("Protein", v("protein"), suffix="g", width=110)
        self.salt = number_field("Salt", round(food.sodium / 400, 2) if food and food.sodium else None,
                                 suffix="g", width=110)
        self.error = ft.Text(color=ft.Colors.ERROR, size=12)

        self.dialog = ft.AlertDialog(
            title=ft.Text("Edit my food" if food else "Add my own food"),
            content=ft.Container(ft.Column([
                hint("Only the name and calories are required - fat, carbs, protein, sugars, fibre and salt are "
                     "optional (left empty = counted as 0). Take the numbers from the package label, the "
                     "restaurant's website or your own notes. The food is marked 'user-entered' everywhere."),
                self.name, self.brand,
                ft.Row([self.basis, self.serving], wrap=True),
                ft.Row([self.energy, self.energy_unit], wrap=True),
                ft.Row([self.fat, self.carbs, self.sugar], wrap=True),
                ft.Row([self.fiber, self.protein, self.salt], wrap=True),
                self.error,
            ], tight=True, spacing=10, scroll=ft.ScrollMode.AUTO), width=520),
            actions=[ft.TextButton("Cancel", on_click=lambda e: ctx.page.pop_dialog()),
                     ft.FilledButton("Save", icon=ft.Icons.CHECK, on_click=self._save)],
        )

    def open(self) -> None:
        self.ctx.page.show_dialog(self.dialog)

    def _basis_changed(self, e) -> None:
        self.serving.label = "Serving weight (optional)" if self.basis.selected == ["serving"] else "Serving weight"

    def _save(self, e) -> None:
        name = (self.name.value or "").strip()
        energy = num(self.energy.value)
        if not name or energy is None:
            self.error.value = "Name and calories are required."
            return
        if energy < 0:
            self.error.value = "Calories can't be negative."
            return
        serving = num(self.serving.value) or None
        per_serving = self.basis.selected == ["serving"]
        weight_known = not per_serving or serving is not None
        if per_serving and serving is None:
            serving = 100.0  # weight unknown: 1 serving = nominal 100 g, so per-serving values are stored as-is
        factor = 100 / serving if per_serving else 1.0
        kcal = energy / KJ_PER_KCAL if self.energy_unit.selected == ["kJ"] else energy

        def scaled(field):
            x = num(field.value)
            return None if x is None else x * factor

        salt = scaled(self.salt)
        per100 = {"kcal": kcal * factor, "protein": scaled(self.protein) or 0, "carbs": scaled(self.carbs) or 0,
                  "fat": scaled(self.fat) or 0, "sugar": scaled(self.sugar), "fiber": scaled(self.fiber),
                  "sodium": salt * 400 if salt is not None else None}
        if weight_known and (per100["kcal"] > 950 or per100["protein"] + per100["carbs"] + per100["fat"] > 105):
            self.error.value = "Those values are impossible per 100 g - check the basis (per 100 g vs per serving)."
            return
        food_id = self.ctx.db.save_label_food(self.food.id if self.food else None, name, self.brand.value,
                                              per100, serving)
        self.ctx.page.pop_dialog()
        self.ctx.toast(f"Saved '{name}'")
        self.on_saved(food_id)


# ---- recipe ------------------------------------------------------------------------------
class RecipeDialog:
    """Build a dish from official (or label) foods. Values are always computed, never typed."""

    def __init__(self, ctx: AppContext, on_saved: Callable[[int], None], food: Food | None = None):
        self.ctx, self.on_saved, self.food = ctx, on_saved, food
        self.items: list[list] = []  # [Food, grams]
        recipe = ctx.db.get_recipe(food.id) if food else None

        self.name = ft.TextField(label="Recipe name", value=food.name if food else "", dense=True, autofocus=True)
        self.servings = number_field("Servings", recipe["servings"] if recipe else 4, width=110,
                                     on_change=lambda e: self._recalc())
        self.cooked = number_field("Cooked weight (optional)", recipe["cooked_grams"] if recipe else None,
                                   suffix="g", width=210, on_change=lambda e: self._recalc())
        self.search = ft.TextField(hint_text="Add ingredient: search foods", prefix_icon=ft.Icons.SEARCH, dense=True,
                                   on_change=self._on_search)
        self.results = ft.Column(spacing=0, height=0, scroll=ft.ScrollMode.AUTO)
        self.ingredients = ft.Column(spacing=4)
        self.totals = ft.Text(size=13, weight=ft.FontWeight.W_500)
        self.error = ft.Text(color=ft.Colors.ERROR, size=12)
        missing = []
        if recipe:
            for f, name, grams in recipe["items"]:
                if f is not None:
                    self.items.append([f, grams])
                else:
                    missing.append(name)
        if missing:
            self.error.value = "Removed (no longer in the database): " + ", ".join(missing)

        self.dialog = ft.AlertDialog(
            title=ft.Text("Edit recipe" if food else "New recipe"),
            content=ft.Container(ft.Column([
                self.name,
                ft.Row([self.servings, self.cooked,
                        ft.OutlinedButton("0.5×", tooltip="Halve all ingredients",
                                          on_click=lambda e: self._scale_all(0.5)),
                        ft.OutlinedButton("2×", tooltip="Double all ingredients (meal prep)",
                                          on_click=lambda e: self._scale_all(2.0))], wrap=True,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                hint("Cooked weight: weigh the finished dish if you can - cooking changes water content. "
                     "Leave empty to use the sum of the ingredients."),
                self.search, self.results,
                ft.Text("Ingredients", weight=ft.FontWeight.W_600),
                self.ingredients,
                self.totals, self.error,
            ], tight=True, spacing=8, scroll=ft.ScrollMode.AUTO), width=620, height=560),
            actions=[ft.TextButton("Cancel", on_click=lambda e: ctx.page.pop_dialog()),
                     ft.FilledButton("Save recipe", icon=ft.Icons.CHECK, on_click=self._save)],
        )
        self._render_items()

    def open(self) -> None:
        self.ctx.page.show_dialog(self.dialog)

    def _on_search(self, e) -> None:
        text = (self.search.value or "").strip()
        foods = [f for f in self.ctx.db.search_foods(text, 25, preferred_source=self.ctx.settings.get("preferred_source"))
                 if f.source != SOURCE_RECIPE] if len(text) >= 2 else []
        self.results.controls = [
            ft.ListTile(title=ft.Text(f.display_name, size=13), dense=True,
                        subtitle=ft.Text(f"{f.kcal:.0f} kcal/100 g · {f.source}", size=11),
                        on_click=lambda ev, f=f: self._add(f))
            for f in foods
        ]
        self.results.height = min(220, 52 * len(foods))

    def _add(self, f: Food) -> None:
        portions = self.ctx.db.portions_for(f.id)
        self.items.append([f, portions[0][1] if portions else 100])
        self.search.value, self.results.controls, self.results.height = "", [], 0
        self._render_items()

    def _render_items(self) -> None:
        rows = []
        for i, (f, grams) in enumerate(self.items):
            def set_grams(e, i=i):
                self.items[i][1] = num(e.control.value, 0) or 0
                self._recalc()

            def remove(e, i=i):
                self.items.pop(i)
                self._render_items()
            rows.append(ft.Row([
                ft.Text(f.display_name, size=13, expand=True, max_lines=2),
                ft.Text(f.source, size=10, color=ft.Colors.ON_SURFACE_VARIANT, width=110),
                number_field("g", grams, width=90, on_change=set_grams),
                ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=18, on_click=remove),
            ]))
        self.ingredients.controls = rows or [hint("No ingredients yet - search above.")]
        self._recalc()

    def _scale_all(self, factor: float) -> None:
        if not self.items:
            return
        for item in self.items:
            item[1] = round(item[1] * factor, 1)
        s = num(self.servings.value, 1) or 1
        self.servings.value = f"{round(s * factor, 1):g}"
        c = num(self.cooked.value)
        if c:
            self.cooked.value = f"{round(c * factor, 1):g}"
        self._render_items()
        self.ctx.page.update()

    def _recalc(self) -> None:
        raw = sum(g for _, g in self.items)
        total = num(self.cooked.value) or raw
        servings = num(self.servings.value, 1) or 1
        kcal = sum(f.kcal * g / 100 for f, g in self.items)
        p = sum(f.protein * g / 100 for f, g in self.items)
        c = sum(f.carbs * g / 100 for f, g in self.items)
        fat = sum(f.fat * g / 100 for f, g in self.items)
        if not self.items or total <= 0:
            self.totals.value = ""
            return
        self.totals.value = (f"Total {total:.0f} g · {kcal:.0f} kcal   →   per serving ({total / servings:.0f} g): "
                             f"{kcal / servings:.0f} kcal · P {p / servings:.0f} · C {c / servings:.0f} · "
                             f"F {fat / servings:.0f}   ·   {kcal / total * 100:.0f} kcal/100 g")

    def _save(self, e) -> None:
        try:
            food_id = self.ctx.db.save_recipe(
                self.food.id if self.food else None, (self.name.value or "").strip() or "Untitled recipe",
                num(self.servings.value, 1) or 1, num(self.cooked.value),
                [(f, g) for f, g in self.items if g > 0])
        except ValueError as err:
            self.error.value = str(err)
            return
        self.ctx.page.pop_dialog()
        self.ctx.toast("Recipe saved")
        self.on_saved(food_id)


# ---- quick add ---------------------------------------------------------------------------
class QuickAddDialog:
    def __init__(self, ctx: AppContext, day: date, on_added: Callable[[], None], meal: str | None = None,
                 entry=None):
        self.ctx, self.day, self.on_added, self.entry = ctx, day, on_added, entry
        label = (entry["food_name"].split(":", 1)[1].strip() if entry and ":" in entry["food_name"] else "")
        self.label = ft.TextField(label="What was it? (optional)", value=label, dense=True, autofocus=True,
                                  disabled=entry is not None)
        self.meal = ft.Dropdown(label="Meal", dense=True, width=200, value=(entry["meal"] if entry else meal) or meal_for_now(),
                                options=[ft.DropdownOption(key=k, text=t) for k, t, _ in MEALS], disabled=entry is not None)
        self.kcal = number_field("Calories", entry["kcal"] if entry else None, suffix="kcal", width=150)
        self.protein = number_field("Protein", entry["protein"] if entry else None, suffix="g", width=110)
        self.carbs = number_field("Carbs", entry["carbs"] if entry else None, suffix="g", width=110)
        self.fat = number_field("Fat", entry["fat"] if entry else None, suffix="g", width=110)
        self.error = ft.Text(color=ft.Colors.ERROR, size=12)
        actions = [ft.TextButton("Cancel", on_click=lambda e: ctx.page.pop_dialog()),
                   ft.FilledButton("Save" if entry else "Add", icon=ft.Icons.CHECK, on_click=self._save)]
        if entry:
            actions.insert(0, ft.TextButton("Delete", icon=ft.Icons.DELETE_OUTLINE, on_click=self._delete,
                                            style=ft.ButtonStyle(color=ft.Colors.ERROR)))
        self.dialog = ft.AlertDialog(
            title=ft.Row([ft.Icon(ft.Icons.BOLT, color=ACCENT), ft.Text("Quick add calories")]),
            content=ft.Container(ft.Column([
                hint("For meals you can't look up (restaurant, party). Macros are optional."),
                self.label, self.meal, self.kcal, ft.Row([self.protein, self.carbs, self.fat], wrap=True), self.error,
            ], tight=True, spacing=10), width=420),
            actions=actions,
        )

    def open(self) -> None:
        self.ctx.page.show_dialog(self.dialog)

    def _save(self, e) -> None:
        kcal = num(self.kcal.value)
        if kcal is None or not 0 < kcal < 10000:
            self.error.value = "Enter calories (1-9999)."
            return
        p, c, f = (num(x.value, 0) or 0 for x in (self.protein, self.carbs, self.fat))
        if self.entry:
            self.ctx.db.update_quick(self.entry["id"], kcal, p, c, f)
        else:
            self.ctx.db.add_quick(self.day, self.meal.value, kcal, p, c, f, self.label.value or "")
            self.ctx.toast(f"Added {kcal:.0f} kcal to {MEAL_LABELS[self.meal.value]}")
        self.ctx.page.pop_dialog()
        self.on_added()

    def _delete(self, e) -> None:
        self.ctx.db.delete_entry(self.entry["id"])
        self.ctx.page.pop_dialog()
        self.on_added()
