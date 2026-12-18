"""Today: calorie summary, one row of meal buttons, what you ate, water, exercise and weight."""

from __future__ import annotations

from datetime import date, timedelta

import flet as ft

from ..config import MEALS
from ..ui.common import MACRO_COLORS, AppContext, confirm, meal_for_now
from ..units import LB_PER_KG, kg_to_display
from . import kit

class TodayScreen:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.day = date.today()
        self.weight_edit: float | None = None   # value shown while the weight stepper is open (display unit)
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    # ---- navigation ------------------------------------------------------------------------
    def go_to(self, d: date) -> None:
        self.day = d
        self.weight_edit = None
        self.refresh()

    def _shift(self, days: int) -> None:
        self.go_to(self.day + timedelta(days=days))
        self.ctx.page.update()

    def _changed(self) -> None:
        self.ctx.data_changed()   # refreshes every tab, this one included
        self.ctx.page.update()

    def _log_food(self, meal: str | None = None) -> None:
        from .log_food import LogFoodScreen
        if meal is None:
            meal = meal_for_now() if self.day == date.today() else "dinner"
        self.ctx.phone.push(LogFoodScreen(self.ctx, day=self.day, meal=meal))

    def _open_meal(self, key: str, label: str) -> None:
        self.ctx.phone.push(MealScreen(self.ctx, self.day, key, label))

    def _log_activity(self, e=None) -> None:
        from .log_activity import LogActivityScreen
        self.ctx.phone.push(LogActivityScreen(self.ctx, day=self.day))

    # ---- data ------------------------------------------------------------------------------
    def _targets(self):
        t = self.ctx.current_targets()
        if self.day < date.today():
            snap = self.ctx.db.targets_for_range(self.day, self.day).get(self.day.isoformat())
            if snap:
                t.kcal, t.protein_g, t.carbs_g, t.fat_g, t.water_ml = (
                    snap["kcal"], snap["protein"], snap["carbs"], snap["fat"], snap["water_ml"])
        t.kcal += self.ctx.db.exercise_credit(self.day, self.day).get(self.day.isoformat(), 0)
        return t

    # ---- rendering -------------------------------------------------------------------------
    def refresh(self) -> None:
        db = self.ctx.db
        t = self._targets()
        entries = db.entries_for_day(self.day)
        eaten = {k: sum(e[k] for e in entries) for k in ("kcal", "protein", "carbs", "fat")}
        workouts = db.exercises_for_day(self.day)
        by_meal = {key: [e for e in entries if e["meal"] == key] for key, _, _ in MEALS}
        body = [
            kit.search_box("Search food to log…", on_click=lambda e: self._log_food()),
            self._summary(eaten, t, sum(w["kcal"] for w in workouts)),
            self._diary(by_meal),
            self._water(db.get_water(self.day), t.water_ml),
            self._exercise(workouts),
            self._weight(),
        ]
        if not entries:
            prev = self.day - timedelta(days=1)
            if db.entries_for_day(prev):
                body.insert(3, ft.Row([ft.TextButton("Copy yesterday's food", icon=ft.Icons.CONTENT_COPY,
                                                     on_click=lambda e: self._copy(prev))]))
        body.append(ft.Container(height=8))
        side = [body[1], *body[-4:-1]]   # PC window: summary, water, exercise, weight on the right
        self.frame.show(kit.screen(self._header(), body, side=side))

    def _header(self) -> ft.Row:
        d, today = self.day, date.today()
        title = "Today" if d == today else "Yesterday" if d == today - timedelta(days=1) else d.strftime("%A")
        sub = f"{d:%a}, {d.day} {d:%b}"
        actions = [ft.IconButton(ft.Icons.CHEVRON_LEFT, tooltip="Previous day", on_click=lambda e: self._shift(-1)),
                   ft.IconButton(ft.Icons.CHEVRON_RIGHT, tooltip="Next day", on_click=lambda e: self._shift(1))]
        if d != today:
            actions.insert(0, ft.TextButton("Today", on_click=lambda e: (self.go_to(date.today()),
                                                                          self.ctx.page.update())))
        head = kit.header(title, *actions, sub=sub)
        head.controls[0] = ft.Container(head.controls[0], expand=True, ink=True, border_radius=8,
                                        tooltip="Choose a day", on_click=self._pick_day)   # tap the date: calendar
        return head

    def _pick_day(self, e=None) -> None:
        from ..ui.common import pick_date
        pick_date(self.ctx, self.day, lambda d: (self.go_to(d), self.ctx.page.update()))

    def _summary(self, eaten: dict, t, burned: float) -> ft.Container:
        left = t.kcal - eaten["kcal"]
        over = left < 0
        ring = ft.Stack([
            ft.ProgressRing(value=min(1.0, eaten["kcal"] / t.kcal) if t.kcal else 0, width=96, height=96,
                            stroke_width=9, color=ft.Colors.RED_400 if over else kit.ACCENT, bgcolor=kit.SOFT),
            ft.Container(ft.Column([kit.text(f"{abs(left):,.0f}", 20, ft.FontWeight.W_700),
                                    kit.muted("kcal over" if over else "kcal left", kit.TINY)],
                                   spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                         width=96, height=96, alignment=ft.Alignment.CENTER),
        ], width=96, height=96)

        def stat(value, label, note=None):
            parts = [kit.bold(f"{value:,.0f}", kit.HEAD), kit.muted(label, kit.TINY)]
            if note:
                parts.append(kit.muted(note, 9, text_align=ft.TextAlign.CENTER))
            return ft.Column(parts, spacing=0, tight=True, expand=True,
                             horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        credit = self.ctx.db.exercise_credit(self.day, self.day).get(self.day.isoformat(), 0)
        burned_note = ("added to goal" if credit else "not in goal") if burned else None

        def macro(name, have, goal):
            return ft.Column([kit.muted(f"{name} {have:.0f}/{goal:.0f} g", kit.TINY, no_wrap=True),
                              ft.ProgressBar(value=min(1.0, have / goal) if goal else 0, bar_height=5, border_radius=3,
                                             color=MACRO_COLORS[name.lower()],
                                             bgcolor=ft.Colors.with_opacity(0.15, MACRO_COLORS[name.lower()]))],
                             spacing=4, tight=True, expand=True)

        return kit.card(
            ft.Row([ring, stat(t.kcal, "Goal"), stat(eaten["kcal"], "Eaten"), stat(burned, "Burned", burned_note)],
                   spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([macro("Protein", eaten["protein"], t.protein_g), macro("Carbs", eaten["carbs"], t.carbs_g),
                    macro("Fat", eaten["fat"], t.fat_g)], spacing=10),
            spacing=12)

    def _diary(self, by_meal: dict) -> ft.Container:
        """The day's meals, one row each: + adds food to that meal; tapping a filled meal shows its foods."""
        rows: list[ft.Control] = []
        for key, label, _ in MEALS:
            items = by_meal[key]
            kcal = sum(e["kcal"] for e in items)
            texts: list[ft.Control] = [kit.bold(label)]
            if items:
                texts.append(kit.muted(", ".join(e["food_name"] or "Quick add" for e in items), max_lines=1,
                                       overflow=ft.TextOverflow.ELLIPSIS))
            right: list[ft.Control] = [kit.bold(f"{kcal:,.0f}", kit.SMALL)] if items else []
            right.append(ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=kit.ACCENT, tooltip=f"Add to {label.lower()}",
                                       on_click=lambda e, k=key: self._log_food(k)))
            rows.append(ft.Container(
                ft.Row([ft.Column(texts, spacing=0, tight=True, expand=True), *right], spacing=4,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.only(left=14, top=2, right=4, bottom=2), ink=True,
                on_click=(lambda e, k=key, l=label: self._open_meal(k, l)) if items
                else (lambda e, k=key: self._log_food(k))))
        return kit.list_card(rows, "Meals")

    def _water(self, ml: int, goal: int) -> ft.Container:
        glass = int(float(self.ctx.settings.get("water_step_ml") or 250))

        def add(delta):
            if delta < 0 and ml <= 0:
                return
            self.ctx.db.add_water(self.day, delta)
            self._changed()
        return kit.card(ft.Row([
            ft.Icon(ft.Icons.WATER_DROP_OUTLINED, color=ft.Colors.BLUE_400),
            ft.Column([kit.bold("Water"), kit.muted(f"{ml:,} / {goal:,} ml")], spacing=0, tight=True, expand=True),
            ft.IconButton(ft.Icons.REMOVE_CIRCLE_OUTLINE, icon_color=kit.MUTED, tooltip=f"Remove {glass} ml",
                          on_click=lambda e: add(-min(glass, ml)), disabled=ml <= 0),
            kit.soft_button(f"{glass} ml", lambda e: add(glass), ft.Icons.ADD),
        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=ft.Padding.only(left=14, top=8, right=8, bottom=8))

    def _exercise(self, workouts) -> ft.Container:
        if workouts:
            sub = " · ".join(f"{w['name']} {w['minutes']:.0f} min" for w in workouts)
            sub += f" · {sum(w['kcal'] for w in workouts):,.0f} kcal"
        else:
            sub = "Nothing logged"
        return kit.card(ft.Row([
            ft.Icon(ft.Icons.DIRECTIONS_RUN, color=ft.Colors.ORANGE_700),
            ft.Column([kit.bold("Exercise"), kit.muted(sub, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)],
                      spacing=0, tight=True, expand=True),
            kit.soft_button("Log", self._log_activity, ft.Icons.ADD),
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=ft.Padding.only(left=14, top=8, right=8, bottom=8),
            on_click=(lambda e: self.ctx.phone.select(2)) if workouts else None)

    # ---- weight ----------------------------------------------------------------------------
    @property
    def _unit(self) -> str:
        u = self.ctx.settings.get("body_weight_unit") or "kg"
        return "lb" if u == "st" else u   # the stepper works in kg or lb

    def _weight(self) -> ft.Container:
        today = dict(self.ctx.db.weights(self.day, self.day))
        kg = today.get(self.day.isoformat())
        unit = self._unit
        editing = self.weight_edit is not None
        sub = (f"{kg_to_display(kg, self.ctx.settings.get('body_weight_unit') or 'kg')} · weighed in" if kg
               else "Not weighed in")
        top = ft.Row([
            ft.Icon(ft.Icons.MONITOR_WEIGHT_OUTLINED, color=kit.MUTED),
            ft.Column([kit.bold("Weight"), kit.muted(sub)], spacing=0, tight=True, expand=True),
            ft.TextButton("Cancel", on_click=self._cancel_weight) if editing
            else kit.soft_button("Edit" if kg else "Add", self._start_weight),
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        if not editing:
            return kit.card(top, padding=ft.Padding.only(left=14, top=8, right=8, bottom=8))
        self.weight_field = ft.TextField(value=f"{self.weight_edit:.1f}", suffix=unit, autofocus=True,
                                         keyboard_type=ft.KeyboardType.NUMBER, dense=True, expand=True,
                                         text_size=kit.HEAD, on_submit=self._save_weight)
        return kit.card(top, ft.Row([self.weight_field,
                                     ft.FilledButton("Save", on_click=self._save_weight, height=44)], spacing=8),
                        padding=ft.Padding.only(left=14, top=8, right=8, bottom=12))

    def _start_weight(self, e=None) -> None:
        weights = self.ctx.db.weights()
        kg = dict(weights).get(self.day.isoformat()) or (weights[-1][1] if weights else None)             or float(self.ctx.settings.get("weight_kg") or 75)
        self.weight_edit = round(kg * LB_PER_KG if self._unit == "lb" else kg, 1)
        self.refresh()
        self.ctx.page.update()

    def _cancel_weight(self, e=None) -> None:
        self.weight_edit = None
        self.refresh()
        self.ctx.page.update()

    def _save_weight(self, e=None) -> None:
        try:
            value = float((self.weight_field.value or "").replace(",", "."))
        except ValueError:
            value = 0
        kg = value / LB_PER_KG if self._unit == "lb" else value
        if not 20 <= kg <= 400:
            self.ctx.toast("That weight doesn't look right.", error=True)
            return
        self.ctx.db.set_weight(self.day, round(kg, 2))
        if self.day == date.today():
            self.ctx.db.set_setting("weight_kg", round(kg, 2))  # keeps the calorie target current
            self.ctx.current_targets()
        self.weight_edit = None
        self._changed()

    def _copy(self, prev: date) -> None:
        n = self.ctx.db.copy_day(prev, self.day)
        self.ctx.toast(f"Copied {n} item(s) from yesterday")
        self._changed()


class MealScreen:
    """One meal: tap an item to change the amount or move it, save the meal for later, copy yesterday's."""

    def __init__(self, ctx: AppContext, day: date, meal: str, label: str):
        self.ctx, self.day, self.meal, self.label = ctx, day, meal, label
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def refresh_on_data(self) -> None:
        self.refresh()

    def _items(self):
        return [e for e in self.ctx.db.entries_for_day(self.day) if e["meal"] == self.meal]

    def refresh(self) -> None:
        items = self._items()
        rows = [kit.row(e["food_name"] or "Quick add",
                        (f"{e['grams']:.0f} g · " if e["grams"] else "") + f"{e['kcal']:,.0f} kcal",
                        on_click=lambda ev, e=e: self._edit(e)) for e in items]
        total = sum(e["kcal"] for e in items)
        yesterday = [e for e in self.ctx.db.entries_for_day(self.day - timedelta(days=1)) if e["meal"] == self.meal]
        tools = [kit.soft_button("Saved meals", lambda e: saved_meals_sheet(self.ctx, self.day, self.meal),
                                 ft.Icons.BOOKMARKS_OUTLINED)]
        if items:
            tools.append(kit.soft_button("Save as meal", self._save_meal, ft.Icons.BOOKMARK_ADD_OUTLINED))
        if yesterday:
            tools.append(kit.soft_button("Copy yesterday", self._copy, ft.Icons.CONTENT_COPY))
        body = [kit.list_card(rows) if rows else kit.card(kit.empty_note("Nothing logged yet.")),
                kit.muted("Tap an item to change the amount, move it to another meal or remove it.", kit.TINY)
                if rows else ft.Container(),
                kit.chips(tools)]
        self.frame.show(kit.screen(
            kit.header(self.label, sub=f"{total:,.0f} kcal", on_back=self.ctx.phone.pop),
            body, footer=kit.primary_button(f"Add food to {self.label.lower()}", self._add)))

    def _add(self, e=None) -> None:
        from .log_food import LogFoodScreen
        self.ctx.phone.push(LogFoodScreen(self.ctx, day=self.day, meal=self.meal))

    def _edit(self, entry) -> None:
        if not entry["food_id"] or not self.ctx.db.get_food(entry["food_id"]):   # quick add (no food behind it)
            from ..ui.custom_foods import QuickAddDialog
            QuickAddDialog(self.ctx, self.day, self._changed, entry=entry).open()
            return
        from .log_food import LogFoodScreen
        self.ctx.phone.push(LogFoodScreen(self.ctx, day=self.day, entry=entry))

    def _changed(self) -> None:
        self.ctx.data_changed()
        self.ctx.page.update()

    def _copy(self, e=None) -> None:
        n = self.ctx.db.copy_meal(self.day - timedelta(days=1), self.day, self.meal)
        self.ctx.toast(f"Copied {n} item(s) from yesterday's {self.label.lower()}")
        self._changed()

    def _save_meal(self, e=None) -> None:
        items = self._items()
        name = ft.TextField(label="Name", value=f"My usual {self.label.lower()}", autofocus=True)

        def save(ev):
            if (name.value or "").strip():
                self.ctx.db.save_meal(name.value.strip(), items)
                self.ctx.page.pop_dialog()
                self.ctx.toast(f"Saved '{name.value.strip()}' ({len(items)} items)")
        name.on_submit = save
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Save as a meal"), content=name,
            actions=[ft.TextButton("Cancel", on_click=lambda ev: self.ctx.page.pop_dialog()),
                     ft.FilledButton("Save", on_click=save)]))


def saved_meals_sheet(ctx: AppContext, day: date, meal: str) -> None:
    """Pick one of your saved meals and add all its items to this meal."""
    meals = ctx.db.saved_meals()
    label = dict((k, l) for k, l, _ in MEALS)[meal].lower()

    def add(m):
        n = ctx.db.log_saved_meal(m["id"], day, meal)
        ctx.page.pop_dialog()
        ctx.toast(f"Added '{m['name']}' ({n} items) to {label}")
        ctx.data_changed()
        ctx.page.update()

    def delete(m):
        ctx.db.delete_saved_meal(m["id"])
        ctx.page.pop_dialog()
        saved_meals_sheet(ctx, day, meal)

    rows = [kit.row(m["name"], f"{len(m['items'])} items · {m['kcal']:,.0f} kcal", on_click=lambda e, m=m: add(m),
                    trailing=ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Delete saved meal",
                                           on_click=lambda e, m=m: delete(m)))
            for m in meals]
    content = ft.Column(rows, tight=True, spacing=0, scroll=ft.ScrollMode.AUTO) if rows else         kit.muted("No saved meals yet. Open a meal on Today and tap 'Save as meal'.", kit.BODY)
    ctx.page.show_dialog(ft.AlertDialog(title=ft.Text(f"Add a saved meal to {label}"),
                                        content=ft.Container(content, width=360),
                                        actions=[ft.TextButton("Close", on_click=lambda e: ctx.page.pop_dialog())]))
