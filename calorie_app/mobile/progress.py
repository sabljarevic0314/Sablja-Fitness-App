"""Progress: weight trend, a few numbers for the period, the colour-coded month, journal and insights."""

from __future__ import annotations

import calendar
import io
from datetime import date, timedelta

import flet as ft

from ..nutrition import classify_day, weight_trend
from ..ui.calendar_view import MOODS
from ..ui.common import DAY_COLORS, AppContext
from ..units import LB_PER_KG, kg_to_display
from . import kit
from .more import reset_rows

RANGES = [("7", "Week"), ("30", "Month"), ("90", "3 months")]
LEGEND = [("on", "on target"), ("over", "10–20% over"), ("very_over", "20%+ over"), ("under", "10–30% under"),
          ("very_under", "30%+ under")]


def chart_png(points: list[tuple[float, float, float]], span: int, width: int, height: int, line: str, dots: str,
              grid: str) -> bytes:
    """Weight chart as a PNG: the smoothed trend only (daily ups and downs are water, not fat), by date.
    points = (day index 0..span-1, kg, trend kg)."""
    from PIL import Image, ImageDraw
    scale = 3   # draw large, shrink: smooth lines
    w, h = width * scale, height * scale
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    vals = [p[2] for p in points]
    lo, hi = min(vals) - 0.3, max(vals) + 0.3
    pad = 6 * scale

    def xy(i, v):
        x = pad + (w - 2 * pad) * (i / max(1, span - 1))
        return x, pad + (h - 2 * pad) * (hi - v) / (hi - lo)
    for frac in (0, 0.5, 1):
        y = pad + (h - 2 * pad) * frac
        d.line([(0, y), (w, y)], fill=grid, width=scale)
    d.line([xy(i, t) for i, _, t in points], fill=line, width=4 * scale, joint="curve")
    i, _, t = points[-1]            # today's end of the trend
    x, y = xy(i, t)
    d.ellipse([x - 4 * scale, y - 4 * scale, x + 4 * scale, y + 4 * scale], fill=line)
    img = img.resize((width * 2, height * 2), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


class ProgressScreen:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.range = "30"
        self.month = date.today().replace(day=1)
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def _redraw(self) -> None:
        self.refresh()
        self.ctx.page.update()

    def refresh(self) -> None:
        body = [self._weight_card(), self._stats(), self._calendar(),
                kit.list_card([kit.row("Journal & photos", "Mood, sleep, notes and progress photos",
                                       on_click=self._journal),
                               kit.row("Insights", "Patterns and tips from your log", on_click=self._insights)]),
                kit.list_card(reset_rows(self.ctx), "Start over"),
                ft.Container(height=8)]
        seg = kit.segmented(RANGES, self.range, self._set_range)
        side = [body[1], *body[3:5]]   # PC window: stats, journal/insights, start over on the right
        self.frame.show(kit.screen(kit.header("Progress", seg), body, side=side))

    def _set_range(self, key: str) -> None:
        self.range = key
        self._redraw()

    # ---- weight ----------------------------------------------------------------------------
    def _weight_card(self) -> ft.Container:
        days = int(self.range)
        end = date.today()
        start = end - timedelta(days=days - 1)
        all_w = self.ctx.db.weights()
        trend = weight_trend(all_w) if all_w else []
        shown = [((date.fromisoformat(d) - start).days, kg, t) for d, kg, t in trend if d >= start.isoformat()]
        unit = self.ctx.settings.get("body_weight_unit") or "kg"
        if not shown:
            return kit.card(kit.muted("Weight trend", weight=ft.FontWeight.W_600),
                            kit.muted("No weigh-ins in this period yet. Add your weight on Today.", kit.BODY))
        latest = shown[-1][2]
        head = [ft.Column([kit.muted("Weight trend", weight=ft.FontWeight.W_600),
                           kit.text(kg_to_display(latest, unit), 24, ft.FontWeight.W_700)], spacing=0, tight=True,
                          expand=True)]
        if len(shown) < 3:
            return kit.card(ft.Row(head), kit.muted("Weigh in on a few more days and your trend line appears here. "
                                                    "Same time of day works best, e.g. after waking up."))
        change = shown[-1][2] - shown[0][2]
        factor = LB_PER_KG if unit in ("lb", "st") else 1
        sign = "−" if change < 0 else "+"
        head.append(kit.bold(f"{sign}{abs(change) * factor:.1f} {'lb' if factor != 1 else 'kg'}", kit.SMALL,
                             color=kit.ACCENT))
        dark = self.ctx.is_dark
        png = chart_png(shown, days, 560 if self.frame.wide else 320, 96, "#FF8A1F" if dark else "#00796B", "#5A5A5A" if dark else "#B9C9C6",
                        "#2A2A2A" if dark else "#EEF1F1")
        return kit.card(
            ft.Row(head, vertical_alignment=ft.CrossAxisAlignment.END),
            ft.Image(src=png, height=96, width=float("inf"), fit=ft.BoxFit.FILL),
            ft.Row([kit.muted(f"{start:%d %b}", kit.TINY, expand=True), kit.muted("Today", kit.TINY)]),
            spacing=8)

    # ---- numbers ---------------------------------------------------------------------------
    def _day_status(self, start: date, end: date) -> dict[str, str]:
        db = self.ctx.db
        totals = db.daily_totals(start, end)
        targets = db.targets_for_range(start, end)
        credit = db.exercise_credit(start, end)
        current = self.ctx.current_targets().kcal   # days without a saved target use today's (as on Windows)
        out = {}
        d = start
        while d <= end:
            k = d.isoformat()
            t = totals.get(k)
            target = (targets.get(k) or {}).get("kcal") or current
            out[k] = classify_day(t["kcal"] if t else 0, target + credit.get(k, 0), t["entries"] if t else 0, d)
            d += timedelta(days=1)
        return out

    def _stats(self) -> ft.Row:
        days = int(self.range)
        end = date.today()
        start = end - timedelta(days=days - 1)
        db = self.ctx.db
        totals = {k: v for k, v in db.daily_totals(start, end).items() if k != end.isoformat()}
        avg = sum(v["kcal"] for v in totals.values()) / len(totals) if totals else 0
        status = self._day_status(start, end - timedelta(days=1))
        logged = [s for s in status.values() if s != "none"]
        on = sum(1 for s in logged if s == "on")
        workouts = len(db.exercise_range(start, end)) + len(db.lifting_days(start, end))

        def tile(value, label):
            return ft.Container(ft.Column([kit.bold(value, 17), kit.muted(label, kit.TINY, text_align=ft.TextAlign.CENTER)],
                                          spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                                expand=True, padding=10, border_radius=14, bgcolor=kit.CARD)
        return ft.Row([tile(f"{avg:,.0f}" if totals else "–", "avg kcal / day"),
                       tile(f"{on} of {len(logged)}" if logged else "–", "days on target"),
                       tile(f"{self._streak()} d", "streak"),
                       tile(str(workouts), "workouts")], spacing=6)

    def _streak(self) -> int:
        """Days in a row (ending yesterday) on target or close - the same rule as on Windows."""
        from ..nutrition import CLOSE_DAYS
        end = date.today() - timedelta(days=1)
        status = self._day_status(end - timedelta(days=120), end)
        n, d = 0, end
        while status.get(d.isoformat()) in CLOSE_DAYS:
            n += 1
            d -= timedelta(days=1)
        return n

    # ---- calendar ---------------------------------------------------------------------------
    def _calendar(self) -> ft.Container:
        m = self.month
        last = calendar.monthrange(m.year, m.month)[1]
        status = self._day_status(m, m.replace(day=last))
        today = date.today()
        end = m.replace(day=last)
        db = self.ctx.db
        moods = {k: j.get("mood") for k, j in db.journal_range(m, end).items()}
        photos = db.photo_counts(m, end)
        cardio, lifted = set(db.exercise_totals(m, end)), set(db.lifting_days(m, end))
        cells: list[ft.Control] = [ft.Container(kit.muted(w, kit.TINY), alignment=ft.Alignment.CENTER, expand=True)
                                   for w in "MTWTFSS"]
        grid_rows = [ft.Row(cells, spacing=3)]
        week: list[ft.Control] = [ft.Container(expand=True) for _ in range(m.weekday())]
        for n in range(1, last + 1):
            d = m.replace(day=n)
            k = d.isoformat()
            s_ = status[k]
            bg, fg = DAY_COLORS.get(s_, (None, None))
            colored = s_ not in ("none", "future", "today")
            marks: list[ft.Control] = []
            if moods.get(k):
                marks.append(ft.Text(MOODS[moods[k]], size=11))
            if k in lifted:
                marks.append(ft.Icon(ft.Icons.FITNESS_CENTER, size=10, color=fg if colored else kit.ACCENT))
            if k in cardio:
                marks.append(ft.Icon(ft.Icons.DIRECTIONS_RUN, size=10, color=fg if colored else kit.ACCENT))
            if photos.get(k):
                marks.append(ft.Icon(ft.Icons.PHOTO_CAMERA, size=10, color=fg if colored else kit.MUTED))
            week.append(ft.Container(
                ft.Column([kit.text(str(n), 12, ft.FontWeight.W_600, kit.MUTED if d > today else fg,
                                    opacity=0.4 if d > today else 1.0),
                           ft.Row(marks, spacing=1, tight=True, alignment=ft.MainAxisAlignment.CENTER)
                           if marks else ft.Container(height=12)],
                          spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                height=46, expand=True, border_radius=10, alignment=ft.Alignment.CENTER,
                bgcolor=bg if colored else None, border=ft.Border.all(2, kit.ACCENT) if d == today else None,
                on_click=(lambda e, d=d: self._day_sheet(d)) if d <= today else None, ink=d <= today))
            if len(week) == 7:
                grid_rows.append(ft.Row(week, spacing=3))
                week = []
        if week:
            week += [ft.Container(expand=True) for _ in range(7 - len(week))]
            grid_rows.append(ft.Row(week, spacing=3))
        legend = ft.Row([ft.Row([ft.Container(width=10, height=10, border_radius=5, bgcolor=DAY_COLORS[k][0]),
                                 kit.muted(t, kit.TINY)], spacing=4, tight=True) for k, t in LEGEND],
                        wrap=True, spacing=12, run_spacing=4)
        nxt = (m.replace(day=28) + timedelta(days=4)).replace(day=1)
        head = ft.Row([kit.bold(m.strftime("%B %Y"), kit.HEAD, expand=True),
                       ft.IconButton(ft.Icons.CHEVRON_LEFT, tooltip="Previous month",
                                     on_click=lambda e: self._set_month((m - timedelta(days=1)).replace(day=1))),
                       ft.IconButton(ft.Icons.CHEVRON_RIGHT, tooltip="Next month", disabled=nxt > today,
                                     on_click=lambda e: self._set_month(nxt))],
                      spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        return kit.card(head, ft.Column(grid_rows, spacing=4), kit.muted("Tap a day for its summary. Marks: 🙂 mood, dumbbell lifting, runner cardio, camera photos.", kit.TINY), legend,
                        padding=ft.Padding.only(left=14, top=4, right=6, bottom=14), spacing=8)

    def _set_month(self, m: date) -> None:
        self.month = m
        self._redraw()

    def _day_sheet(self, d: date) -> None:
        """One day at a glance, with the way to its food log and journal."""
        db, ctx = self.ctx.db, self.ctx
        k = d.isoformat()
        tot = db.daily_totals(d, d).get(k)
        target = ((db.targets_for_range(d, d).get(k) or {}).get("kcal") or ctx.current_targets().kcal)             + db.exercise_credit(d, d).get(k, 0)
        status = self._day_status(d, d)[k]
        lines: list[ft.Control] = []
        if tot:
            lines.append(kit.bold(f"{tot['kcal']:,.0f} kcal eaten" + (f" of {target:,.0f}" if target else "")))
            from ..nutrition import DAY_CATEGORIES
            if DAY_CATEGORIES.get(status):
                lines.append(kit.muted(DAY_CATEGORIES[status]))
        else:
            lines.append(kit.muted("No food logged"))
        j = db.get_journal(d)
        bits = [f"Mood {MOODS[j['mood']]}" if j.get("mood") else "",
                f"Sleep {j['sleep_h']:g} h" if j.get("sleep_h") else ""]
        if any(bits):
            lines.append(kit.text(" · ".join(b for b in bits if b)))
        if (j.get("notes") or "").strip():
            lines.append(kit.muted(j["notes"].strip(), max_lines=3, overflow=ft.TextOverflow.ELLIPSIS))
        workouts = [f"{r['name']} {r['minutes']:g} min" for r in db.exercises_for_day(d)]
        lifts = db.sets_for_day(d)
        if lifts:
            workouts.append(f"Lifting: {len(lifts)} sets")
        if workouts:
            lines.append(kit.text("Workouts: " + ", ".join(workouts)))
        n_photos = db.photo_counts(d, d).get(k, 0)
        if n_photos:
            lines.append(kit.text(f"{n_photos} photo(s)"))

        def go(fn):
            ctx.page.pop_dialog()
            fn()
        ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text(f"{d:%A}, {d.day} {d:%B}"),
            content=ft.Column(lines, tight=True, spacing=6),
            actions=[ft.TextButton("Journal", on_click=lambda e: go(lambda: self._journal(day=d))),
                     ft.FilledButton("Food log", on_click=lambda e: go(lambda: ctx.phone.open_day(d)))]))

    # ---- pages -----------------------------------------------------------------------------
    def _journal(self, e=None, day: date | None = None) -> None:
        from .views import PhoneJournalView
        view = PhoneJournalView(self.ctx)
        if day:
            view.go_to(day)
        self.ctx.phone.push_page("Journal & photos", view.control)

    def _insights(self, e=None) -> None:
        from ..ui.insights import InsightsView
        self.ctx.phone.push_page("Insights", InsightsView(self.ctx).control)
