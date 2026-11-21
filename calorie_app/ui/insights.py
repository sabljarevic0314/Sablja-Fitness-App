"""Insights: what can I eat now, week comparison, calorie sources, nutrition quality, patterns, activity."""

from __future__ import annotations

from datetime import date, timedelta

import flet as ft

from ..config import MEALS, MEAL_LABELS
from .. import insights as ins
from ..insights import build_insights, what_can_i_eat
from .common import ACCENT, AppContext, card, columns, hint, meal_for_now, page_body, section_title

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
        end = date.today() - timedelta(days=1)
        left = [self._eat_card(kcal_left, protein_left), self._week_card(end), self._sources_card(end)]
        right = [self._insights_card(), self._quality_card(end), self._patterns_card(end), self._activity_card()]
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

    # ---- this week vs last week -----------------------------------------------------------
    def _week_card(self, end: date) -> ft.Container:
        db = self.ctx.db
        cur = ins.period_stats(db, end - timedelta(days=6), end)
        prev = ins.period_stats(db, end - timedelta(days=13), end - timedelta(days=7))
        unit = self.ctx.settings.get("body_weight_unit", "kg")

        def row(label, key, fmt, better=None, suffix=""):
            a, b = cur.get(key), prev.get(key)
            txt = "-" if a is None else fmt.format(a) + suffix
            delta = ""
            colour = ft.Colors.ON_SURFACE_VARIANT
            if a is not None and b is not None and b != 0:
                d = a - b
                delta = ("+" if d >= 0 else "") + fmt.format(d)
                if better:
                    good = (d < 0) if better == "down" else (d > 0)
                    colour = ft.Colors.GREEN_700 if good else ft.Colors.ORANGE_800
            return ft.Row([ft.Text(label, size=13, expand=True), ft.Text(txt, size=13, weight=ft.FontWeight.W_600),
                           ft.Container(ft.Text(delta, size=12, color=colour), width=70,
                                        alignment=ft.Alignment.CENTER_RIGHT)])
        wc = cur["weight_change"]
        weight = "-" if wc is None else (f"{wc:+.1f} kg" if unit == "kg" else f"{wc * 2.2046:+.1f} lb")
        return card(
            section_title("Last 7 days", ft.Icons.DATE_RANGE, hint("vs the week before")),
            row("Days logged", "logged", "{:.0f}", "up", "/7"),
            row("Average calories", "kcal", "{:.0f}", None, " kcal"),
            row("Average protein", "protein", "{:.0f}", "up", " g"),
            row("Average water", "water", "{:.0f}", "up", " ml"),
            row("Workouts", "workouts", "{:.0f}", "up"),
            row("Active minutes", "active_min", "{:.0f}", "up", " min"),
            row("Calories burned exercising", "burned", "{:.0f}", "up", " kcal"),
            ft.Row([ft.Text("Weight change", size=13, expand=True), ft.Text(weight, size=13, weight=ft.FontWeight.W_600),
                    ft.Container(width=70)]),
        )

    # ---- where calories come from -----------------------------------------------------------
    def _sources_card(self, end: date) -> ft.Container:
        db = self.ctx.db
        start = end - timedelta(days=13)
        foods = ins.top_foods(db, start, end)
        meals = ins.by_meal(db, start, end)
        if not foods:
            return card(section_title("Where your calories come from", ft.Icons.PIE_CHART),
                        hint("Log a few days to see which foods and meals bring the most calories."))
        top = max(f["kcal"] for f in foods) or 1
        rows = [ft.Column([
            ft.Row([ft.Text(f["name"], size=12, expand=True, max_lines=1),
                    ft.Text(f"{f['share'] * 100:.0f} %  ·  {f['times']}×", size=11, color=ft.Colors.ON_SURFACE_VARIANT)]),
            ft.ProgressBar(value=f["kcal"] / top, color=ACCENT, bgcolor=ft.Colors.with_opacity(0.1, ACCENT),
                           bar_height=6, border_radius=3)], spacing=2) for f in foods]
        mtop = max(meals.values()) if meals else 1
        meal_rows = [ft.Row([ft.Text(label, size=12, width=120),
                             ft.Container(ft.ProgressBar(value=meals.get(k, 0) / (mtop or 1), color=ft.Colors.ORANGE_400,
                                                         bgcolor=ft.Colors.with_opacity(0.1, ft.Colors.ORANGE_400),
                                                         bar_height=6, border_radius=3), expand=True),
                             ft.Text(f"{meals.get(k, 0):.0f} kcal", size=12, width=70, text_align=ft.TextAlign.RIGHT)])
                     for k, label, _ in MEALS]
        return card(section_title("Where your calories come from", ft.Icons.PIE_CHART, hint("last 14 days")),
                    *rows, ft.Divider(height=8), ft.Text("Average per meal", weight=ft.FontWeight.W_500, size=13),
                    *meal_rows,
                    hint("Small swaps in your top 3 foods usually change the most."))

    # ---- nutrition quality ------------------------------------------------------------------
    def _quality_card(self, end: date) -> ft.Container:
        db = self.ctx.db
        q = ins.nutrient_quality(db, end - timedelta(days=13), end)
        st = ins.period_stats(db, end - timedelta(days=13), end)
        if not q["days"]:
            return card(section_title("Nutrition quality", ft.Icons.EMOJI_FOOD_BEVERAGE),
                        hint("Appears once you have logged some food."))
        weight = float(self.ctx.settings.get("weight_kg") or 0) or None

        def gauge(label, value, target, unit, good_if, note):
            if value is None:
                return ft.Container()
            frac = min(1.0, value / target) if target else 0
            ok = value >= target if good_if == "above" else value <= target
            colour = ft.Colors.GREEN_600 if ok else ft.Colors.ORANGE_700
            sign = "≥" if good_if == "above" else "≤"
            return ft.Column([
                ft.Row([ft.Text(label, size=13, expand=True),
                        ft.Text(f"{value:.0f} {unit}", size=13, weight=ft.FontWeight.W_600, color=colour),
                        ft.Text(f" / {sign} {target:.0f}", size=12, color=ft.Colors.ON_SURFACE_VARIANT)]),
                ft.ProgressBar(value=frac, color=colour, bgcolor=ft.Colors.with_opacity(0.1, colour), bar_height=6,
                               border_radius=3),
                hint(note)], spacing=2)
        items = [
            gauge("Fibre per day", q["fiber"], ins.FIBRE_TARGET_G, "g", "above",
                  "Aim for 25-30 g: vegetables, fruit, legumes, whole grains. Keeps you full."),
            gauge("Sugar per day", q["sugar"], ins.SUGAR_LIMIT_G, "g", "below",
                  "Total sugars incl. fruit and milk; WHO advises < 50 g of added/free sugars."),
            gauge("Sodium per day", q["sodium"], ins.SODIUM_LIMIT_MG, "mg", "below",
                  "WHO limit: 2,000 mg sodium (= 5 g salt)."),
        ]
        if weight and st["protein"] is not None:
            items.append(gauge("Protein per day", st["protein"], 1.6 * weight, "g", "above",
                               f"About 1.6 g per kg body weight helps keep muscle while losing fat "
                               f"({st['protein'] / weight:.1f} g/kg now)."))
        cov = q["coverage"]
        extra = [hint(f"{(1 - cov) * 100:.0f} % of calories came from quick-adds without nutrient details.")] \
            if cov < 0.95 else []
        return card(section_title("Nutrition quality", ft.Icons.EMOJI_FOOD_BEVERAGE, hint("last 14 days")),
                    *items, *extra)

    # ---- patterns ----------------------------------------------------------------------------
    def _patterns_card(self, end: date) -> ft.Container:
        db = self.ctx.db
        pattern = ins.weekday_pattern(db, end)
        vals = [v for v in pattern if v]
        links = ins.journal_links(db, end)
        if not vals and not links:
            return card(section_title("Patterns", ft.Icons.AUTO_GRAPH),
                        hint("After a few weeks of logging you will see your weekday pattern here, and - if you "
                             "keep a journal - how sleep, mood and energy relate to what you eat."))
        target = self.ctx.current_targets().kcal
        top = max(vals + [target]) if vals else target
        bars = []
        for name, v in zip(ins.WEEKDAYS, pattern):
            h = 0 if not v else max(4, 90 * v / top)
            over = bool(v) and v > target * 1.1
            bars.append(ft.Column([
                ft.Text(f"{v:.0f}" if v else "-", size=10, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Container(width=26, height=h, border_radius=4,
                             bgcolor=ft.Colors.ORANGE_400 if over else ACCENT),
                ft.Text(name, size=11)], spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.END))
        journal = ([ft.Divider(height=8), ft.Text("From your journal", size=13, weight=ft.FontWeight.W_500)]
                   if links else [])
        journal += [ft.Row([ft.Icon(ft.Icons.LIGHTBULB_OUTLINE, size=16, color=ft.Colors.AMBER_700),
                            ft.Text(t, size=12, expand=True)], vertical_alignment=ft.CrossAxisAlignment.START)
                    for t in links]
        return card(section_title("Patterns", ft.Icons.AUTO_GRAPH, hint("last 8 weeks")),
                    ft.Text("Average calories by weekday", size=13, weight=ft.FontWeight.W_500),
                    ft.Container(ft.Row(bars, alignment=ft.MainAxisAlignment.SPACE_AROUND,
                                        vertical_alignment=ft.CrossAxisAlignment.END), height=130),
                    hint(f"Orange = more than 10 % above your goal ({target:.0f} kcal)."),
                    *journal)

    # ---- activity ----------------------------------------------------------------------------
    def _activity_card(self) -> ft.Container:
        db = self.ctx.db
        end = date.today()
        st = ins.period_stats(db, end - timedelta(days=6), end)
        rows = db.query("SELECT name, COUNT(*) AS n, SUM(minutes) AS m FROM exercise_log "
                        "WHERE day >= ? GROUP BY name ORDER BY m DESC LIMIT 4",
                        ((end - timedelta(days=29)).isoformat(),))
        frac = min(1.0, st["active_min"] / ins.ACTIVE_MIN_WEEK)
        colour = ft.Colors.GREEN_600 if frac >= 1 else ACCENT
        freq = ([ft.Text("Most frequent (30 days)", size=13, weight=ft.FontWeight.W_500)] if rows else
                [hint("Log workouts in Fitness to track them here.")])
        freq += [ft.Text(f"• {r['name']} - {r['n']}×, {r['m']:.0f} min", size=12) for r in rows]
        return card(section_title("Activity", ft.Icons.DIRECTIONS_RUN, hint("last 7 days")),
                    ft.Row([ft.Text(f"{st['active_min']:.0f} of 150 active minutes", size=14,
                                    weight=ft.FontWeight.W_600, expand=True),
                            ft.Text(f"{st['burned']:.0f} kcal burned", size=13)]),
                    ft.ProgressBar(value=frac, color=colour, bgcolor=ft.Colors.with_opacity(0.1, colour), bar_height=8,
                                   border_radius=4),
                    hint("WHO: at least 150 min of moderate activity (or 75 min vigorous) a week, plus strength "
                         "training on 2 or more days."),
                    *freq)
