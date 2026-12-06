"""Log food in two steps: search (results as you type) -> amount. Also edits a logged item.

Text fields are never rebuilt while you type in them (a rebuilt field loses focus and the phone's keyboard
closes): the amount step updates its numbers in place."""

from __future__ import annotations

import re
from datetime import date

import flet as ft

from ..config import MEALS
from ..db import SOURCE_LABEL, SOURCE_RECIPE
from ..ui.common import AppContext, meal_for_now
from ..units import G_PER_OZ
from . import kit

MEAL_LABEL = {k: label for k, label, _ in MEALS}
_TYPICAL = ("medium", "large", "serving", "portion", "piece", "whole", "regular", "1 egg", "fillet", "bar",
            "container", "unit", "1 (", "slice", "1 cup")
_ODD = ("inch", "tsp", "teaspoon", "tbsp", "tablespoon", "oz", "fl", "cubic", "decilitre", "nfs", "yield",
        "guideline", "chopped", "diced")


def whole_words_first(foods: list, query: str) -> list:
    """'egg' should find 'Egg, raw' before 'Eggnog': names holding every typed word as a whole word come first
    (the database's own ranking is kept within each group)."""
    words = [w for w in re.split(r"[\s,]+", query.lower()) if w]

    def whole(f) -> bool:
        name = f.display_name.lower()
        return all(re.search(rf"\b{re.escape(w)}s?\b", name) for w in words)

    def restaurant(f) -> bool:   # USDA restaurant items: "BURGER KING, Onion Rings"
        head = f.name.split(",")[0]
        return len(head) > 3 and head.isupper()
    return sorted(foods, key=lambda f: (restaurant(f), not whole(f)))


def rank_portions(portions: list[tuple[str, float]], n: int = 6) -> list[tuple[str, float]]:
    """The portions a person would pick first: '1 medium', '1 serving', '1 cup' before '1 linear inch'."""
    seen, out = set(), []
    for label, grams in portions:
        key = label.strip().lower()
        if grams > 0 and key not in seen:
            seen.add(key)
            out.append((label.strip(), grams))

    def score(p):
        low = p[0].lower()
        typical = next((i for i, w in enumerate(_TYPICAL) if w in low), None)
        odd = any(w in low.replace("(", " ").split() or w in low for w in _ODD)
        return (0 if typical is not None and not odd else 2 if odd else 1, typical or 0, abs(p[1] - 120))
    return sorted(out, key=score)[:n]


def _num(value: str | None) -> float:
    try:
        return max(0.0, float((value or "").replace(",", ".")))
    except ValueError:
        return 0.0


class LogFoodScreen:
    def __init__(self, ctx: AppContext, day: date | None = None, meal: str | None = None, as_tab: bool = False,
                 entry=None):
        """entry: a logged row (log_entries) to change instead of adding a new one."""
        self.ctx, self.as_tab, self.entry = ctx, as_tab, entry
        self.day = day or date.today()
        self.meal = entry["meal"] if entry is not None else meal or meal_for_now()
        self.imperial = ctx.settings.get("units") == "imperial"
        self.step = "search"
        self.query = ""
        self.food = None
        self.search_field = kit.search_box("Search 48,000+ foods", on_change=self._on_query, autofocus=not as_tab)
        self.results = ft.Column(spacing=0, tight=True)
        self.frame = kit.Frame()
        self.control = self.frame.control
        if entry is not None and entry["food_id"] and (food := ctx.db.get_food(entry["food_id"])):
            self._pick_food(food, grams=entry["grams"], redraw=False)
        self.refresh()

    # ---- steps -----------------------------------------------------------------------------
    def refresh(self) -> None:
        build = {"search": self._search_step, "amount": self._amount_step}[self.step]
        self.frame.show(build(), top=self.step != getattr(self, "_shown", None))
        self._shown = self.step

    def refresh_on_data(self) -> None:
        if self.step == "search":
            self._fill_results()

    def _redraw(self) -> None:
        self.refresh()
        self.ctx.page.update()
        self.frame.scroll_top(self.ctx.page)

    def _back(self, e=None) -> None:
        if self.step == "amount" and self.entry is None:
            self.step = "search"
            self._redraw()
        elif not self.as_tab:
            self.ctx.phone.pop()

    # ---- 1. search -------------------------------------------------------------------------
    def _search_step(self) -> kit.Layout:
        self._fill_results()
        day_note = "" if self.day == date.today() else f" · {self.day:%a} {self.day.day} {self.day:%b}"
        head = kit.header("Log food", sub=f"to {MEAL_LABEL[self.meal].lower()}{day_note}",
                          on_back=None if self.as_tab else self.ctx.phone.pop)
        return kit.screen(head, [
            self.search_field,
            kit.meal_picker(self.meal, self._pick_meal),
            ft.Row([kit.soft_button("Quick add", self._quick_add, ft.Icons.BOLT),
                    kit.soft_button("Own food", self._own_food, ft.Icons.EDIT_NOTE),
                    kit.soft_button("Saved meals", self._saved_meals, ft.Icons.BOOKMARKS_OUTLINED)], spacing=6),
            kit.list_card([self.results]),
            ft.Container(height=8)])

    def _fill_results(self) -> None:
        db, q = self.ctx.db, self.query.strip()
        rows: list[ft.Control] = []

        def group(title: str, foods: list) -> None:
            if not foods:
                return
            rows.append(ft.Container(kit.muted(title, weight=ft.FontWeight.W_600),
                                     padding=ft.Padding.only(left=14, top=10, right=14, bottom=2)))
            for f in foods:
                src = ("My recipe" if f.source == SOURCE_RECIPE else "My own food" if f.source == SOURCE_LABEL
                       else f.source)
                rows.append(kit.row(f.display_name, f"{src} · {f.kcal:.0f} kcal / 100 g",
                                    on_click=lambda e, f=f: self._pick_food(f)))
        if q:
            pref = self.ctx.settings.get("preferred_source") or None
            group("Results", whole_words_first(db.search_foods(q, 60, preferred_source=pref), q)[:40])
            if not rows:
                rows.append(kit.empty_note("No food found. Try fewer or other words, or add your own food."))
        else:
            favs = db.favorite_foods()
            fav_ids = {f.id for f in favs}
            group("Favorites", favs)
            group("Recent", [f for f in db.recent_foods(15) if f.id not in fav_ids])
            if not rows:
                rows.append(kit.empty_note("Type a food above, e.g. banana, oats or chicken."))
        self.results.controls = rows

    def _on_query(self, e) -> None:
        self.query = e.control.value or ""
        self._fill_results()
        self.ctx.page.update()

    def _pick_meal(self, key: str) -> None:
        self.meal = key
        if self.step == "amount":   # in place: the amount field keeps its focus
            self.meal_box.content = kit.meal_picker(self.meal, self._pick_meal)
            self._update_numbers()
            self.ctx.page.update()
        else:
            self.refresh()
            self.ctx.page.update()

    # ---- 2. amount -------------------------------------------------------------------------
    def _pick_food(self, food, grams: float | None = None, redraw: bool = True) -> None:
        self.food = food
        units = rank_portions(self.ctx.db.portions_for(food.id))
        units += [("g", 1.0)] + ([("oz", G_PER_OZ)] if self.imperial else [])
        self.units = units
        if grams is not None:      # editing: show the logged weight in grams
            self.unit = units.index(("g", 1.0))
            amount = grams
        elif units[0][0] != "g":   # a typical portion: 1 of it
            self.unit, amount = 0, 1.0
        else:
            self.unit, amount = 0, 100.0
        self.amount = ft.TextField(value=kit.amount_text(amount), keyboard_type=ft.KeyboardType.NUMBER, dense=True,
                                   text_size=kit.TITLE, text_align=ft.TextAlign.CENTER, width=84,
                                   on_change=self._on_amount)
        self.unit_pick = ft.Dropdown(value=str(self.unit), dense=True, expand=True, on_select=self._on_unit,
                                     options=[ft.DropdownOption(str(i), self._unit_label(lbl, g))
                                              for i, (lbl, g) in enumerate(units)])
        self.kcal_text = kit.text("", 40, ft.FontWeight.W_700)
        self.grams_text = kit.muted("")
        self.macro_texts = {k: kit.bold("") for k in ("protein", "carbs", "fat")}
        self.meal_box = ft.Container(kit.meal_picker(self.meal, self._pick_meal))
        self.log_btn = kit.primary_button("", self._log)
        self._update_numbers()
        self.step = "amount"
        if redraw:
            self._redraw()

    @staticmethod
    def _unit_label(label: str, grams: float) -> str:
        if label in ("g", "oz"):
            return "grams" if label == "g" else "ounces (oz)"
        short = re.sub(r"\s*\(.*?\)", "", label).strip()          # '1 medium (7" to 7-7/8" long)' -> '1 medium'
        short = re.sub(r"^1\s+(?!\d)", "", short) or label       # '1 medium' -> 'medium' (the amount box holds the 1)
        if short in ("", "1"):                                      # '1 (126 g)'
            short = "piece"
        return f"{short} · {grams:g} g"

    @property
    def grams(self) -> float:
        return _num(self.amount.value) * self.units[self.unit][1]

    def _update_numbers(self) -> None:
        v = self.food.scaled(self.grams)
        self.kcal_text.value = f"{v['kcal']:,.0f}"
        self.grams_text.value = f"kcal · {self.grams:,.0f} g"
        for k, t in self.macro_texts.items():
            t.value = f"{v[k]:.1f} g"
        verb = "Save" if self.entry is not None else "Log to " + MEAL_LABEL[self.meal].lower()
        self.log_btn.content = f"{verb} · {v['kcal']:,.0f} kcal"
        self.log_btn.disabled = self.grams <= 0

    def _on_amount(self, e) -> None:
        self._update_numbers()      # numbers only: rebuilding would close the keyboard
        self.ctx.page.update()

    def _on_unit(self, e) -> None:
        grams = self.grams
        self.unit = int(e.control.value)
        label, per = self.units[self.unit]
        if label in ("g", "oz"):    # switching to a weight keeps the amount
            self.amount.value = kit.amount_text(round(grams / per, 1 if label == "oz" else 0))
        else:
            self.amount.value = "1"
        self._update_numbers()
        self.ctx.page.update()

    def _step(self, direction: int) -> None:
        label = self.units[self.unit][0]
        x = _num(self.amount.value)
        if label == "g":
            x = max(0, round(x / 10) * 10 + 10 * direction)
        elif label == "oz":
            x = max(0, round(x) + direction)
        else:   # whole portions; a half is the only fraction (½ banana, ½ cup)
            x = 0.5 if direction < 0 and x <= 1 else max(0.5, (int(x) if x >= 1 else 0) + direction)
        self.amount.value = kit.amount_text(x)
        self._update_numbers()
        self.ctx.page.update()

    def _amount_step(self) -> kit.Layout:
        f = self.food

        def macro(name, key, color):
            return ft.Container(ft.Column([self.macro_texts[key], kit.muted(name, kit.TINY)], spacing=0, tight=True,
                                          horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                                expand=True, padding=ft.Padding.symmetric(vertical=8), border_radius=10,
                                bgcolor=ft.Colors.with_opacity(0.12, color))
        summary = kit.card(
            ft.Column([self.kcal_text, self.grams_text], spacing=0, tight=True,
                      horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([macro("Protein", "protein", ft.Colors.BLUE_400), macro("Carbs", "carbs", ft.Colors.ORANGE_400),
                    macro("Fat", "fat", ft.Colors.PURPLE_300)], spacing=8), spacing=12)
        summary.content.horizontal_alignment = ft.CrossAxisAlignment.STRETCH
        amount = kit.card(
            kit.muted("How much?", weight=ft.FontWeight.W_600),
            ft.Row([kit.round_button(ft.Icons.REMOVE, lambda e: self._step(-1), tooltip="Less"), self.amount,
                    kit.round_button(ft.Icons.ADD, lambda e: self._step(1), tooltip="More"), self.unit_pick],
                   spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER))
        actions: list[ft.Control] = [ft.IconButton(ft.Icons.STAR if self.ctx.db.is_favorite(f.id) else ft.Icons.STAR_BORDER,
                                                   icon_color=ft.Colors.AMBER_600, tooltip="Favorite",
                                                   on_click=self._toggle_fav)]
        if self.entry is not None:
            actions.append(ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Remove from log", on_click=self._delete))
        return kit.screen(kit.header(f.display_name, *actions, sub=f.source, on_back=self._back),
                          [summary, amount, kit.muted("Meal", weight=ft.FontWeight.W_600), self.meal_box],
                          footer=self.log_btn)

    def _toggle_fav(self, e=None) -> None:
        on = self.ctx.db.toggle_favorite(self.food.id)
        e.control.icon = ft.Icons.STAR if on else ft.Icons.STAR_BORDER
        self.ctx.toast("Added to favorites" if on else "Removed from favorites")
        self.ctx.page.update()

    def _log(self, e=None) -> None:
        g = self.grams
        if g <= 0:
            return
        name, kcal = self.food.display_name, self.food.scaled(g)["kcal"]
        if self.entry is not None:
            db = self.ctx.db
            if self.meal != self.entry["meal"]:      # moved to another meal: re-log it there
                db.delete_entry(self.entry["id"])
                db.add_entry(self.entry["day"], self.meal, self.food, g)
            else:
                db.update_entry_grams(self.entry["id"], g)
            self.ctx.toast(f"Saved {name}: {g:,.0f} g · {kcal:,.0f} kcal")
            self.ctx.data_changed()
            self.ctx.phone.pop()
            return
        self.ctx.db.add_entry(self.day, self.meal, self.food, g)
        self.ctx.toast(f"Added {name} ({g:,.0f} g · {kcal:,.0f} kcal) to {MEAL_LABEL[self.meal].lower()}")
        # straight back to search: adding the next food of the meal takes one tap less
        self.step, self.query = "search", ""
        self.search_field.controls[0].value = ""
        self.ctx.data_changed()
        self._redraw()

    def _delete(self, e=None) -> None:
        self.ctx.db.delete_entry(self.entry["id"])
        self.ctx.toast(f"Removed {self.food.display_name}")
        self.ctx.data_changed()
        self.ctx.phone.pop()

    # ---- other ways to add -----------------------------------------------------------------
    def _quick_add(self, e=None) -> None:
        from ..ui.custom_foods import QuickAddDialog
        QuickAddDialog(self.ctx, self.day, self._after_dialog, meal=self.meal).open()

    def _own_food(self, e=None) -> None:
        from ..ui.custom_foods import LabelFoodDialog
        LabelFoodDialog(self.ctx, self._after_own).open()

    def _after_own(self, food_id: int) -> None:
        if food := self.ctx.db.get_food(food_id):
            self._pick_food(food)

    def _after_dialog(self) -> None:
        self.ctx.data_changed()
        self.ctx.page.update()

    def _saved_meals(self, e=None) -> None:
        from .today import saved_meals_sheet
        saved_meals_sheet(self.ctx, self.day, self.meal)
