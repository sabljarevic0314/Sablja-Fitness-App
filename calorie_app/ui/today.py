"""Today: calorie ring, macros, water, weigh-in and the five meal sections."""

from __future__ import annotations

from datetime import date, timedelta

import flet as ft

from ..config import MEALS
from ..units import kg_to_display, kg_to_unit_parts, weight_input_to_kg
from .add_food import AddFoodDialog
from .common import (ACCENT, pick_date, MACRO_COLORS, AppContext, card, columns, hint, macro_bar, num, number_field,
                     page_body, section_title)
from .custom_foods import QuickAddDialog


class TodayView:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.day = date.today()
        self.date_label = ft.Text(size=18, weight=ft.FontWeight.W_600)
        self.today_btn = ft.TextButton("Today", icon=ft.Icons.TODAY, on_click=lambda e: self.go_to(date.today()),
                                       visible=False)
        self.copy_day_btn = ft.TextButton("Copy previous day", icon=ft.Icons.CONTENT_COPY,
                                          tooltip="Copy all meals from the previous day",
                                          on_click=lambda e: self._copy_prev_day())
        self.body = ft.Column(spacing=12)
        self.control = page_body(ft.Column([
            ft.Row(
                [ft.IconButton(ft.Icons.CHEVRON_LEFT, on_click=lambda e: self.shift(-1)),
                 ft.Container(ft.Row([ft.Icon(ft.Icons.EVENT, size=18), self.date_label], spacing=6, tight=True),
                              on_click=lambda e: pick_date(self.ctx, self.day, self.go_to), tooltip="Choose a day",
                              padding=ft.Padding.symmetric(horizontal=8, vertical=4), border_radius=8, ink=True),
                 ft.IconButton(ft.Icons.CHEVRON_RIGHT, on_click=lambda e: self.shift(1)),
                 self.today_btn, self.copy_day_btn],
                alignment=ft.MainAxisAlignment.CENTER, wrap=True,
            ),
            self.body,
        ], spacing=4))
        self.refresh()

    # ---- navigation -----------------------------------------------------------------------
    def shift(self, days: int) -> None:
        self.go_to(self.day + timedelta(days=days))

    def go_to(self, d: date) -> None:
        self.day = d
        self.refresh()
        self.ctx.page.update()

    def _date_text(self) -> str:
        delta = (self.day - date.today()).days
        names = {0: "Today", -1: "Yesterday", 1: "Tomorrow"}
        return names.get(delta, self.day.strftime("%a, %d %b %Y"))

    # ---- actions --------------------------------------------------------------------------
    def _changed(self) -> None:
        self.refresh()
        self.ctx.data_changed()
        self.ctx.page.update()

    def _water(self, delta: int) -> None:
        self.ctx.db.add_water(self.day, delta)
        self._changed()

    def _save_weight(self, main: ft.TextField, extra: ft.TextField | None, unit: str) -> None:
        value = num(main.value)
        kg = weight_input_to_kg(value, unit, num(extra.value, 0) if extra else 0) if value is not None else None
        if kg is None or not 20 <= kg <= 400:
            self.ctx.toast("That weight doesn't look right.", error=True)
            return
        self.ctx.db.set_weight(self.day, round(kg, 2))
        if self.day == date.today():
            self.ctx.db.set_setting("weight_kg", round(kg, 2))  # keeps the calorie target current
            self.ctx.current_targets()
        self.ctx.toast(f"Weight saved: {kg_to_display(kg, unit)}")
        self._changed()

    # ---- saved meals ------------------------------------------------------------------------
    def _save_meal(self, key: str, label: str, entries) -> None:
        name = ft.TextField(label="Name", value=f"My usual {label.lower()}", autofocus=True)

        def save(e):
            if not (name.value or "").strip():
                return
            self.ctx.db.save_meal(name.value.strip(), entries)
            self.ctx.page.pop_dialog()
            self.ctx.toast(f"Saved '{name.value.strip()}' ({len(entries)} items)")
            self.refresh()
            self.ctx.page.update()

        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Save as a meal"),
            content=ft.Column([name, hint(f"{len(entries)} items · {sum(e['kcal'] for e in entries):.0f} kcal. "
                                          "Add it to any day later with one click (Saved).")], tight=True, width=380),
            actions=[ft.TextButton("Cancel", on_click=lambda e: self.ctx.page.pop_dialog()),
                     ft.FilledButton("Save", on_click=save)]))

    def _pick_saved(self, key: str) -> None:
        meals = self.ctx.db.saved_meals()

        def add(m):
            n = self.ctx.db.log_saved_meal(m["id"], self.day, key)
            self.ctx.page.pop_dialog()
            self.ctx.toast(f"Added '{m['name']}' ({n} items)")
            self._changed()

        def delete(m):
            self.ctx.db.delete_saved_meal(m["id"])
            self.ctx.page.pop_dialog()
            self._pick_saved(key)

        rows = [ft.ListTile(
            title=ft.Text(m["name"], weight=ft.FontWeight.W_600),
            subtitle=ft.Text(f"{m['kcal']:.0f} kcal · " + ", ".join(i["food_name"] for i in m["items"])[:120],
                             size=11, max_lines=2),
            trailing=ft.Row([ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Delete", on_click=lambda e, m=m: delete(m)),
                             ft.IconButton(ft.Icons.ADD_CIRCLE, icon_color=ACCENT, tooltip="Add",
                                           on_click=lambda e, m=m: add(m))], tight=True, spacing=0),
            on_click=lambda e, m=m: add(m)) for m in meals]
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Saved meals"),
            content=ft.Column(rows or [hint("No saved meals yet. Log a meal, then press the bookmark icon "
                                            "on that meal to save it.")], tight=True, width=460,
                              scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton("Close", on_click=lambda e: self.ctx.page.pop_dialog())]))

    def _copy_yesterday(self, meal: str) -> None:
        n = self.ctx.db.copy_meal(self.day - timedelta(days=1), self.day, meal)
        self.ctx.toast(f"Copied {n} item(s) from the previous day" if n else "Nothing logged there the previous day")
        if n:
            self._changed()

    def _copy_prev_day(self) -> None:
        prev = self.day - timedelta(days=1)
        prev_entries = self.ctx.db.entries_for_day(prev)
        if not prev_entries:
            self.ctx.toast("Nothing logged on the previous day")
            return
        cur_entries = self.ctx.db.entries_for_day(self.day)

        def do_copy():
            n = self.ctx.db.copy_day(prev, self.day)
            self.ctx.toast(f"Copied {n} item(s) from {prev.strftime('%a %d %b')}")
            if n:
                self._changed()

        if cur_entries:
            from .common import confirm
            confirm(self.ctx, "Copy previous day?",
                    f"Add all {len(prev_entries)} item(s) from {prev.strftime('%a %d %b')} to this day?",
                    do_copy, yes_label="Copy")
        else:
            do_copy()

    def _edit_entry(self, entry) -> None:
        if entry["grams"] == 0:  # quick-add row
            QuickAddDialog(self.ctx, self.day, self._changed, entry=entry).open()
            return
        field = number_field("Amount", entry["grams"], suffix="g", autofocus=True)

        def save(e):
            g = num(field.value, 0)
            if g and g > 0:
                self.ctx.db.update_entry_grams(entry["id"], g)
                self.ctx.page.pop_dialog()
                self._changed()

        def delete(e):
            self.ctx.db.delete_entry(entry["id"])
            self.ctx.page.pop_dialog()
            self._changed()

        field.on_submit = save
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text(entry["food_name"], size=16),
            content=field,
            actions=[
                ft.TextButton("Delete", icon=ft.Icons.DELETE_OUTLINE, on_click=delete,
                              style=ft.ButtonStyle(color=ft.Colors.ERROR)),
                ft.TextButton("Cancel", on_click=lambda e: self.ctx.page.pop_dialog()),
                ft.FilledButton("Save", on_click=save),
            ],
        ))

    # ---- rendering ------------------------------------------------------------------------
    def _targets_for_day(self):
        t = self.ctx.current_targets()
        if self.day < date.today():
            snap = self.ctx.db.targets_for_range(self.day, self.day).get(self.day.isoformat())
            if snap:  # past days use the target that applied back then
                t.kcal, t.protein_g, t.carbs_g, t.fat_g, t.water_ml = (
                    snap["kcal"], snap["protein"], snap["carbs"], snap["fat"], snap["water_ml"])
        self.exercise_bonus = self.ctx.db.exercise_credit(self.day, self.day).get(self.day.isoformat(), 0)
        t.kcal += self.exercise_bonus  # workouts marked 'counts toward my budget'
        return t

    def refresh(self) -> None:
        db = self.ctx.db
        self.date_label.value = self._date_text()
        self.today_btn.visible = self.day != date.today()
        targets = self._targets_for_day()
        entries = db.entries_for_day(self.day)
        eaten = {k: sum(e[k] for e in entries) for k in ("kcal", "protein", "carbs", "fat")}

        left = [self._summary_card(eaten, targets), self._water_card(db.get_water(self.day), targets.water_ml),
                self._exercise_card(db.exercises_for_day(self.day)), self._weight_card()]
        meals = [self._meal_card(key, label, icon, [e for e in entries if e["meal"] == key])
                 for key, label, icon in MEALS]
        self.body.controls = [columns(self.ctx.wide, left, meals), ft.Container(height=70)]

    def _summary_card(self, eaten: dict, t) -> ft.Container:
        remaining = t.kcal - eaten["kcal"]
        over = remaining < 0
        ring = ft.Stack(
            [
                ft.ProgressRing(value=min(1.0, eaten["kcal"] / t.kcal) if t.kcal else 0, width=130, height=130,
                                stroke_width=12, color=ft.Colors.RED_400 if over else ACCENT,
                                bgcolor=ft.Colors.with_opacity(0.12, ACCENT)),
                ft.Container(
                    ft.Column([
                        ft.Text(f"{abs(remaining):.0f}", size=28, weight=ft.FontWeight.BOLD),
                        ft.Text("kcal over" if over else "kcal left", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
                    ], spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                    width=130, height=130, alignment=ft.Alignment.CENTER,
                ),
            ],
            width=130, height=130,
        )

        def stat(label, value):
            return ft.Column([ft.Text(f"{value:.0f}", size=18, weight=ft.FontWeight.W_600),
                              ft.Text(label, size=12, color=ft.Colors.ON_SURFACE_VARIANT)],
                             spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER)

        return card(
            ft.Row([stat("Goal", t.kcal), ring, stat("Eaten", eaten["kcal"])],
                   alignment=ft.MainAxisAlignment.SPACE_AROUND,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([
                macro_bar("Protein", eaten["protein"], t.protein_g, MACRO_COLORS["protein"]),
                macro_bar("Carbs", eaten["carbs"], t.carbs_g, MACRO_COLORS["carbs"]),
                macro_bar("Fat", eaten["fat"], t.fat_g, MACRO_COLORS["fat"]),
            ], spacing=14),
            *([hint(f"Goal includes +{self.exercise_bonus:.0f} kcal from exercise.")] if self.exercise_bonus else []),
        )

    def _exercise_card(self, rows) -> ft.Container:
        from .cardio import CardioDialog, exercise_tile  # local: cardio imports common helpers too
        tiles = [exercise_tile(self.ctx, r, self._changed) for r in rows]
        burned = sum(r["kcal"] for r in rows)
        return card(
            section_title("Exercise", ft.Icons.DIRECTIONS_RUN,
                          ft.Text(f"{burned:.0f} kcal burned" if rows else "", size=13)),
            *tiles,
            ft.Row([ft.TextButton("Log cardio / activity", icon=ft.Icons.ADD,
                                  on_click=lambda e: CardioDialog(self.ctx, self.day, self._changed).open())],
                   alignment=ft.MainAxisAlignment.END),
        )

    def _water_card(self, ml: int, goal: int) -> ft.Container:
        step = int(num(self.ctx.settings.get("water_step_ml"), 250) or 250)
        glasses = max(1, round(goal / step))
        filled = ml // step
        icons = [ft.Icon(ft.Icons.LOCAL_DRINK, size=24,
                         color=ft.Colors.LIGHT_BLUE_400 if i < filled else ft.Colors.with_opacity(0.2, ft.Colors.LIGHT_BLUE_400))
                 for i in range(max(glasses, filled))]
        return card(
            section_title("Water", ft.Icons.WATER_DROP, ft.Text(f"{ml} / {goal} ml", size=13)),
            ft.Row(icons, wrap=True, spacing=2, run_spacing=2),
            ft.Row([
                ft.OutlinedButton(f"-{step} ml", icon=ft.Icons.REMOVE, on_click=lambda e: self._water(-step)),
                ft.FilledButton(f"+{step} ml", icon=ft.Icons.ADD, on_click=lambda e: self._water(step)),
            ], alignment=ft.MainAxisAlignment.END, wrap=True),
        )

    def _meal_card(self, key: str, label: str, icon: str, entries) -> ft.Container:
        total = sum(e["kcal"] for e in entries)
        rows: list[ft.Control] = []
        for e in entries:
            quick = e["grams"] == 0
            detail = ("quick add" if quick else f"{e['grams']:g} g") + \
                     f"  ·  P {e['protein']:.0f}  C {e['carbs']:.0f}  F {e['fat']:.0f}"
            rows.append(ft.ListTile(
                leading=ft.Icon(ft.Icons.BOLT, size=18, color=ft.Colors.AMBER_700) if quick else None,
                title=ft.Text(e["food_name"], size=13, max_lines=1),
                subtitle=ft.Text(detail, size=11),
                trailing=ft.Text(f"{e['kcal']:.0f}", size=14, weight=ft.FontWeight.W_500),
                dense=True, content_padding=ft.Padding.symmetric(horizontal=4),
                on_click=lambda ev, e=e: self._edit_entry(e),
            ))
        actions = ft.Row([
            ft.TextButton("Add food", icon=ft.Icons.ADD,
                          on_click=lambda e: AddFoodDialog(self.ctx, self.day, key, self._changed).open()),
            ft.TextButton("Quick", icon=ft.Icons.BOLT, tooltip="Quick add calories",
                          on_click=lambda e: QuickAddDialog(self.ctx, self.day, self._changed, key).open()),
            ft.TextButton("Saved", icon=ft.Icons.BOOKMARKS_OUTLINED, tooltip="Add one of your saved meals",
                          on_click=lambda e: self._pick_saved(key)),
            *([ft.IconButton(ft.Icons.BOOKMARK_ADD_OUTLINED, tooltip="Save these items as a meal", icon_size=18,
                             on_click=lambda e: self._save_meal(key, label, entries))] if entries else []),
            ft.IconButton(ft.Icons.CONTENT_COPY, tooltip="Copy from previous day", icon_size=18,
                          on_click=lambda e: self._copy_yesterday(key)),
        ], spacing=0, wrap=True)
        return card(
            section_title(label, getattr(ft.Icons, icon),
                          ft.Text(f"{total:.0f} kcal", size=13, weight=ft.FontWeight.W_500)),
            *rows,
            actions,
            padding=12,
        )

    def _weight_card(self) -> ft.Container:
        unit = self.ctx.settings.get("body_weight_unit", "kg")
        current = dict(self.ctx.db.weights(self.day, self.day)).get(self.day.isoformat())
        main_v, extra_v = kg_to_unit_parts(current, unit) if current else (None, None)
        main = number_field("Weight", main_v, suffix={"kg": "kg", "lb": "lb", "st": "st"}[unit], width=130)
        extra = number_field("", extra_v, suffix="lb", width=100) if unit == "st" else None
        main.on_submit = lambda e: self._save_weight(main, extra, unit)
        return card(
            section_title("Weigh-in", ft.Icons.MONITOR_WEIGHT),
            ft.Row([main, *([extra] if extra else []),
                    ft.FilledButton("Save", on_click=lambda e: self._save_weight(main, extra, unit))], wrap=True),
            hint("Weigh yourself in the morning, before eating. Daily swings of 1-2 kg are normal; "
                 "the Calendar shows your smoothed trend."),
        )
