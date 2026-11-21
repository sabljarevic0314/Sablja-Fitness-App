"""Calendar: month grid coloured by how each day compared with that day's target, plus weight trend."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Callable

import flet as ft

from ..nutrition import CLOSE_DAYS, DAY_CATEGORIES, compute_targets, day_score, classify_day, eta_to_goal, \
    weekly_rate, weight_trend
from ..units import LB_PER_KG, kg_to_display
from .journal import compare_photos, photo_tile, view_photo
from .common import ACCENT, DAY_COLORS, AppContext, card, columns, hint, num, page_body, section_title

MOODS = {1: "😞", 2: "🙁", 3: "😐", 4: "🙂", 5: "😄"}


class CalendarView:
    def __init__(self, ctx: AppContext, open_day: Callable[[date], None], open_journal: Callable[[date], None]):
        self.ctx, self.open_day, self.open_journal = ctx, open_day, open_journal
        today = date.today()
        self.year, self.month = today.year, today.month
        self.selected: date | None = today
        self.body = ft.Column(spacing=12)
        self.control = page_body(self.body)
        self.refresh()

    def _shift_month(self, delta: int) -> None:
        m = self.month - 1 + delta
        self.year, self.month = self.year + m // 12, m % 12 + 1
        self.refresh()
        self.ctx.page.update()

    def _photos_changed(self) -> None:
        self.refresh()
        self.ctx.data_changed()
        self.ctx.page.update()

    def _select(self, d: date) -> None:
        self.selected = d
        self.refresh()
        self.ctx.page.update()

    # ---- data -----------------------------------------------------------------------------
    def _month_info(self, first: date, last: date) -> dict[str, dict]:
        db = self.ctx.db
        current = self.ctx.current_targets()
        targets = db.targets_for_range(first, last)
        totals, water = db.daily_totals(first, last), db.water_range(first, last)
        weights, journal = dict(db.weights(first, last)), db.journal_range(first, last)
        photos = db.photo_counts(first, last)
        credit = db.exercise_credit(first, last)
        workouts = db.exercise_totals(first, last)  # workouts counted toward the budget raise that day's target
        out = {}
        d = first
        while d <= last:
            k = d.isoformat()
            snap = targets.get(k)
            kcal_target = (snap["kcal"] if snap else current.kcal) + credit.get(k, 0)
            water_goal = snap["water_ml"] if snap else current.water_ml
            tot = totals.get(k, {"kcal": 0, "entries": 0, "protein": 0, "carbs": 0, "fat": 0})
            out[k] = {
                "date": d, "tot": tot, "target": kcal_target, "water_goal": water_goal,
                "cat": classify_day(tot["kcal"], kcal_target, tot["entries"], d),
                "score": day_score(tot["kcal"], kcal_target, tot["entries"], water.get(k, 0), water_goal, k in weights),
                "water": water.get(k, 0), "weight": weights.get(k),
                "mood": (journal.get(k) or {}).get("mood"), "photos": photos.get(k, 0),
                "journal": k in journal, "exercise": workouts.get(k),
            }
            d += timedelta(days=1)
        return out

    def _streak(self) -> int:
        """Consecutive completed days (ending yesterday) that were on target or close."""
        end = date.today() - timedelta(days=1)
        info = self._month_info(end - timedelta(days=120), end)
        n, d = 0, end
        while (i := info.get(d.isoformat())) and i["cat"] in CLOSE_DAYS:
            n += 1
            d -= timedelta(days=1)
        return n

    # ---- rendering ------------------------------------------------------------------------
    def refresh(self) -> None:
        wide = self.ctx.wide
        first = date(self.year, self.month, 1)
        last = date(self.year, self.month, calendar.monthrange(self.year, self.month)[1])
        info = self._month_info(first, last)

        cell_w, cell_h = (92, 70) if wide else (46, 46)
        header = ft.Row([ft.Container(ft.Text(n, size=11, color=ft.Colors.ON_SURFACE_VARIANT),
                                      width=cell_w, alignment=ft.Alignment.CENTER)
                         for n in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")], spacing=4)
        weeks = []
        for week in calendar.Calendar(firstweekday=0).monthdatescalendar(self.year, self.month):
            cells = []
            for d in week:
                if d.month != self.month:
                    cells.append(ft.Container(width=cell_w, height=cell_h))
                    continue
                cells.append(self._cell(info[d.isoformat()], cell_w, cell_h, wide))
            weeks.append(ft.Row(cells, spacing=4))

        done = [i for i in info.values() if i["cat"] not in ("today", "future")]
        logged = [i for i in done if i["tot"]["entries"]]
        on_target = sum(1 for i in logged if i["cat"] == "on")
        avg_kcal = sum(i["tot"]["kcal"] for i in logged) / len(logged) if logged else 0
        avg_score = sum(i["score"] for i in done) / len(done) if done else 0

        legend = ft.Row([self._legend_item(k) for k in ("on", "over", "very_over", "under", "very_under", "none")]
                        + [ft.Row([ft.Container(width=12, height=12, border_radius=3, border=ft.Border.all(2, ACCENT)),
                                   ft.Text("Today (in progress)", size=11)], spacing=4, tight=True)],
                        wrap=True, spacing=12, run_spacing=4)

        month_card = card(
            ft.Row([ft.IconButton(ft.Icons.CHEVRON_LEFT, on_click=lambda e: self._shift_month(-1)),
                    ft.Text(first.strftime("%B %Y"), size=17, weight=ft.FontWeight.W_600, expand=True,
                            text_align=ft.TextAlign.CENTER),
                    ft.IconButton(ft.Icons.CHEVRON_RIGHT, on_click=lambda e: self._shift_month(1))]),
            ft.Row([ft.Column([header, *weeks], spacing=4, tight=True)], alignment=ft.MainAxisAlignment.CENTER),
            legend,
            ft.Divider(height=8),
            ft.Row([
                self._stat("On target", f"{on_target}/{len(logged)}"),
                self._stat("Avg kcal", f"{avg_kcal:.0f}"),
                self._stat("Avg score", f"{avg_score:.0f}"),
                self._stat("Streak", f"{self._streak()} d"),
            ], alignment=ft.MainAxisAlignment.SPACE_AROUND),
        )

        right: list[ft.Control] = []
        if self.selected and self.selected.isoformat() in info:
            right.append(self._day_card(info[self.selected.isoformat()]))
        right.append(self._weight_card())
        self.body.controls = [columns(wide, [month_card], right, left_flex=3, right_flex=2)]

    def _cell(self, i: dict, w: int, h: int, wide: bool) -> ft.Container:
        d, cat = i["date"], i["cat"]
        bg, fg = DAY_COLORS[cat]
        is_today = cat == "today"
        icons = []
        if i["weight"]:
            icons.append(ft.Icon(ft.Icons.MONITOR_WEIGHT, size=10, color=fg))
        if i["photos"]:
            icons.append(ft.Icon(ft.Icons.PHOTO, size=10, color=fg))
        if i["exercise"]:
            icons.append(ft.Icon(ft.Icons.FITNESS_CENTER, size=10, color=fg))
        if i["journal"]:
            icons.append(ft.Icon(ft.Icons.EDIT_NOTE, size=11, color=fg))
        if cat == "very_under":
            icons.append(ft.Icon(ft.Icons.WARNING_AMBER, size=11, color=fg))
        lines: list[ft.Control] = [ft.Row([
            ft.Text(str(d.day), size=13, color=fg, weight=ft.FontWeight.BOLD if is_today else None),
            *([ft.Text(MOODS[i["mood"]], size=11)] if wide and i["mood"] else []),
        ], spacing=4, alignment=ft.MainAxisAlignment.CENTER)]
        if wide and i["tot"]["entries"]:
            lines.append(ft.Text(f"{i['tot']['kcal']:.0f}", size=11, color=fg))
            if i["target"]:
                lines.append(ft.Container(ft.ProgressBar(value=min(1.0, i["tot"]["kcal"] / i["target"]),
                                                         bar_height=3, color=fg or ft.Colors.ON_SURFACE,
                                                         bgcolor=ft.Colors.with_opacity(0.15, ft.Colors.ON_SURFACE)),
                                          width=w - 24))
        lines.append(ft.Row(icons, spacing=2, alignment=ft.MainAxisAlignment.CENTER) if icons else ft.Container(height=10))
        tip = DAY_CATEGORIES[cat]
        if i["tot"]["entries"] and cat != "future":
            tip += f"\n{i['tot']['kcal']:.0f} of {i['target']:.0f} kcal"
        if i["exercise"]:
            tip += f"\nExercise: {i['exercise']['minutes']:.0f} min, {i['exercise']['kcal']:.0f} kcal burned"
        return ft.Container(
            ft.Column(lines, spacing=1, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                      alignment=ft.MainAxisAlignment.CENTER),
            width=w, height=h, border_radius=10, bgcolor=bg,
            border=ft.Border.all(2, ACCENT) if (is_today or d == self.selected) else None,
            on_click=lambda e, d=d: self._select(d), tooltip=tip or None,
        )

    @staticmethod
    def _legend_item(cat: str) -> ft.Row:
        bg, _ = DAY_COLORS[cat]
        return ft.Row([ft.Container(width=12, height=12, border_radius=3, bgcolor=bg),
                       ft.Text(DAY_CATEGORIES[cat].split(" - ")[0], size=11)], spacing=4, tight=True)

    @staticmethod
    def _stat(label: str, value: str) -> ft.Column:
        return ft.Column([ft.Text(value, size=16, weight=ft.FontWeight.W_600),
                          ft.Text(label, size=11, color=ft.Colors.ON_SURFACE_VARIANT)],
                         spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER)

    def _day_card(self, i: dict) -> ft.Container:
        d, tot, cat = i["date"], i["tot"], i["cat"]
        bg, _ = DAY_COLORS[cat]
        unit = self.ctx.settings.get("body_weight_unit", "kg")
        lines: list[ft.Control] = [
            section_title(d.strftime("%A, %d %B"), ft.Icons.TODAY, ft.Row([
                ft.TextButton("Journal", icon=ft.Icons.BOOK, on_click=lambda e: self.open_journal(d)),
                ft.TextButton("Open day", on_click=lambda e: self.open_day(d))], spacing=0)),
        ]
        if cat != "future":
            lines.append(ft.Row([
                ft.Container(width=14, height=14, border_radius=4, bgcolor=bg,
                             border=ft.Border.all(2, ACCENT) if cat == "today" else None),
                ft.Text(DAY_CATEGORIES[cat]),
                *([ft.Text(f"Score {i['score']}/100", weight=ft.FontWeight.W_600)] if cat not in ("today", "none") else []),
            ], spacing=8, wrap=True))
        if tot["entries"]:
            diff = tot["kcal"] - i["target"]
            lines.append(ft.Text(f"{tot['kcal']:.0f} of {i['target']:.0f} kcal ({diff:+.0f})  ·  "
                                 f"P {tot['protein']:.0f} g  C {tot['carbs']:.0f} g  F {tot['fat']:.0f} g", size=13))
        lines.append(ft.Text(f"Water {i['water']} / {i['water_goal']} ml" +
                             (f"  ·  Weight {kg_to_display(i['weight'], unit)}" if i["weight"] else ""), size=13))
        if i["exercise"]:
            lines.append(ft.Divider(height=6))
            lines.append(ft.Row([ft.Icon(ft.Icons.FITNESS_CENTER, size=16, color=ACCENT),
                                 ft.Text(f"Exercise: {i['exercise']['minutes']:.0f} min · "
                                         f"{i['exercise']['kcal']:.0f} kcal burned", weight=ft.FontWeight.W_500)]))
            for r in self.ctx.db.exercises_for_day(d):
                lines.append(ft.Text(f"• {r['name']} - {r['minutes']:g} min, {r['detail']}, {r['kcal']:.0f} kcal"
                                     + ("  (in budget)" if r["in_budget"] else ""), size=12))
        j = self.ctx.db.get_journal(d) if i["journal"] else None
        if j:
            lines.append(ft.Divider(height=6))
            stats = []
            if j["mood"]:
                stats.append(f"Mood {MOODS[j['mood']]}")
            if j["energy"]:
                stats.append(f"Energy {j['energy']}/5")
            if j["hunger"]:
                stats.append(f"Hunger {j['hunger']}/5")
            if j["sleep_h"]:
                stats.append(f"Sleep {j['sleep_h']:g} h")
            lines.append(ft.Row([ft.Icon(ft.Icons.BOOK, size=16, color=ACCENT),
                                 ft.Text("  ·  ".join(stats) or "Journal", weight=ft.FontWeight.W_500)]))
            if (j["notes"] or "").strip():
                lines.append(ft.Container(ft.Text(j["notes"].strip(), size=13, selectable=True),
                                          padding=10, border_radius=10,
                                          bgcolor=ft.Colors.with_opacity(0.05, ft.Colors.ON_SURFACE)))
        if i["photos"]:
            day_photos = self.ctx.db.photos(day=d)
            lines.append(ft.Divider(height=6))
            lines.append(ft.Row([
                ft.Icon(ft.Icons.PHOTO_LIBRARY, size=16, color=ACCENT),
                ft.Text(f"{len(day_photos)} photo(s) - click to open", weight=ft.FontWeight.W_500, expand=True),
                ft.TextButton("Compare", icon=ft.Icons.COMPARE,
                              on_click=lambda e: compare_photos(self.ctx, right_id=day_photos[-1]["id"]),
                              disabled=len(self.ctx.db.photos()) < 2)]))
            lines.append(ft.Row([photo_tile(self.ctx, p, lambda p: view_photo(self.ctx, p, self._photos_changed), 110)
                                 for p in day_photos], wrap=True, spacing=8, run_spacing=8))
        if cat == "very_under":
            lines.append(hint("Eating far below your target regularly can slow progress and isn't healthy. "
                              "If this day wasn't fully logged, ignore this."))
        return card(*lines)

    def _weight_card(self) -> ft.Container:
        settings = self.ctx.settings
        unit = settings.get("body_weight_unit", "kg")
        trend = weight_trend(self.ctx.db.weights())
        goal = num(settings.get("goal_weight_kg"))
        if not trend:
            return card(section_title("Weight trend", ft.Icons.MONITOR_WEIGHT),
                        hint("Log your weight on the Today tab to see your trend here."))

        page_w = self.ctx.page.width if isinstance(self.ctx.page.width, (int, float)) else 460
        chart_w = max(300, min(900, (page_w - 140) * 0.4 - 40 if self.ctx.wide else page_w - 80))
        chart_h = 170
        cutoff = (date.today() - timedelta(days=90)).isoformat()
        pts = [p for p in trend if p[0] >= cutoff] or trend[-1:]
        values = [v for p in pts for v in (p[1], p[2])]
        lo, hi = min(values), max(values)
        pad = max(1.0, (hi - lo) * 0.15)
        lo, hi = lo - pad, hi + pad
        goal_marker = None
        if goal:
            if lo - 3 <= goal <= hi + 3:  # close enough: include it in the scale
                lo, hi = min(lo, goal - 0.5), max(hi, goal + 0.5)
            else:
                goal_marker = "↓" if goal < lo else "↑"
        d0 = date.fromisoformat(pts[0][0])
        span = max(1, (date.fromisoformat(pts[-1][0]) - d0).days)

        def xy(iso, kg):
            x = (date.fromisoformat(iso) - d0).days / span * (chart_w - 12) if len(pts) > 1 else chart_w / 2
            return x, (hi - kg) / (hi - lo) * (chart_h - 12)

        marks: list[ft.Control] = []
        for frac in (0, 0.5, 1):  # gridlines with labels
            kg = hi - frac * (hi - lo)
            y = frac * (chart_h - 12) + 5
            marks.append(ft.Container(left=0, top=y, width=chart_w, height=1,
                                      bgcolor=ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)))
            marks.append(ft.Text(kg_to_display(kg, unit), size=9, color=ft.Colors.ON_SURFACE_VARIANT,
                                 left=2, top=max(0, y - 12)))
        if goal and not goal_marker:
            _, gy = xy(pts[0][0], goal)
            marks.append(ft.Container(left=0, top=gy + 5, width=chart_w, height=1, bgcolor=ft.Colors.GREEN_400))
            marks.append(ft.Text("goal", size=10, color=ft.Colors.GREEN_600, right=0, top=max(0, gy - 9)))
        for iso, raw, tr in pts:
            x, y = xy(iso, raw)
            marks.append(ft.Container(left=x + 4, top=y + 4, width=4, height=4, border_radius=2,
                                      bgcolor=ft.Colors.with_opacity(0.45, ft.Colors.ON_SURFACE)))
            x, y = xy(iso, tr)
            marks.append(ft.Container(left=x + 2, top=y + 2, width=8, height=8, border_radius=4, bgcolor=ACCENT,
                                      tooltip=f"{iso}: {kg_to_display(raw, unit)} (trend {kg_to_display(tr, unit)})"))

        rate = weekly_rate(trend)
        current = trend[-1][2]
        summary = f"Trend {kg_to_display(current, unit)}"
        if rate is not None:
            summary += f"  ·  {rate:+.2f} kg/week" if unit == "kg" else f"  ·  {rate * LB_PER_KG:+.1f} lb/week"
        if goal:
            eta = eta_to_goal(current, goal, rate)
            summary += f"  ·  goal {kg_to_display(goal, unit)}" + (f" ≈ {eta.strftime('%d %b %Y')}" if eta else "")
            if goal_marker:
                summary += f" ({goal_marker} off chart)"
        return card(
            section_title("Weight trend (90 days)", ft.Icons.MONITOR_WEIGHT),
            ft.Container(ft.Stack(marks, width=chart_w, height=chart_h), height=chart_h),
            ft.Row([ft.Container(width=8, height=8, border_radius=4, bgcolor=ACCENT), ft.Text("trend", size=11),
                    ft.Container(width=4, height=4, border_radius=2,
                                 bgcolor=ft.Colors.with_opacity(0.45, ft.Colors.ON_SURFACE)),
                    ft.Text("daily weigh-in", size=11)], spacing=6),
            ft.Text(summary, size=13, weight=ft.FontWeight.W_500),
            *([hint("Need at least a week of weigh-ins for a reliable rate.")] if rate is None else []),
        )
