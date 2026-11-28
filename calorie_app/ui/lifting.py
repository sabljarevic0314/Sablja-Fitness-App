"""Weight-training guide: weekly program with today's workout, exercise library, step-by-step figures."""

from __future__ import annotations

import re
from datetime import date

import flet as ft

from .. import exercise as ex_mod
from .. import lifting as lf
from ..bodymap import H as _BH, W as _BW
from ..figure_png import bodymap_png, step_png

BODYMAP_RATIO = _BH / _BW
COMPOUND_KEYS = {e.key for e in lf.EXERCISES if e.mechanic == "Compound"}
from .common import ACCENT, ON_ACCENT, PAPER_TEXT, AppContext, card, columns, hint, num, section_title
from .sets import SetsPanel, progress_overview, summary

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
FOCUS = "focus"
ORANGE = "#FF7A00"
LEVEL_COLOR = {"Beginner": ft.Colors.GREEN_600, "Intermediate": ft.Colors.AMBER_800, "Advanced": ft.Colors.RED_600}


def _chip(text: str, color=None) -> ft.Container:
    return ft.Container(ft.Text(text, size=11, color=color or ft.Colors.ON_SURFACE_VARIANT, weight=ft.FontWeight.W_500),
                        padding=ft.Padding.symmetric(horizontal=8, vertical=3), border_radius=10,
                        border=ft.Border.all(1, color or ft.Colors.OUTLINE_VARIANT))


def estimate_minutes(day: lf.Day) -> int:
    """Session length from the plan: ~2.5 min per set (work + rest) plus 10 min warm-up, rounded to 5."""
    sets = 0
    for _, scheme in day.items:
        m = re.match(r"\s*(\d+)", scheme)
        sets += int(m.group(1)) if m else 3
    return int(round((10 + sets * 2.5) / 5) * 5)


def muscles_text(e: lf.Exercise) -> str:
    out = ", ".join(lf.MUSCLES[m] for m in e.primary)
    if e.secondary:
        out += "  ·  also " + ", ".join(lf.MUSCLES[m] for m in e.secondary)
    return out


def open_exercise(ctx: AppContext, e: lf.Exercise, sets: str | None = None, on_saved=None) -> None:
    """Detail dialog: set logging + progress, muscle map, numbered steps (figures), tips."""
    panel = SetsPanel(ctx, e, sets, on_saved)
    wide = ctx.wide
    step_scale = 1.05 if wide else 0.76
    steps = []
    for i, (caption, _) in enumerate(e.steps):
        steps.append(ft.Container(ft.Column([
            ft.Stack([
                ft.Image(src=step_png(e.key, i, step_scale * 2), width=240 * step_scale, height=238 * step_scale),
                ft.Container(ft.Text(str(i + 1), color=ft.Colors.WHITE, weight=ft.FontWeight.BOLD, size=13),
                             bgcolor=ORANGE, width=24, height=24, border_radius=12, alignment=ft.Alignment.CENTER,
                             left=4, top=4),
            ]),
            ft.Text(caption, size=12, width=240 * step_scale, color=PAPER_TEXT),
        ], spacing=4, tight=True), padding=6, border_radius=12, bgcolor=ft.Colors.WHITE,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT)))
    chips = [_chip(e.equipment), _chip(e.level, LEVEL_COLOR.get(e.level)), _chip(e.mechanic),
             _chip(sets or e.reps, ACCENT)]
    content = ft.Column([
        ft.Row(chips, wrap=True, spacing=6, run_spacing=6),
        ft.Container(panel.control, padding=12, border_radius=12, bgcolor=ft.Colors.with_opacity(0.05, ACCENT),
                     border=ft.Border.all(1, ft.Colors.with_opacity(0.3, ACCENT))),
        ft.Container(ft.Image(src=bodymap_png(e.primary, e.secondary, 840), width=420,
                              height=round(420 * BODYMAP_RATIO)), bgcolor=ft.Colors.WHITE, border_radius=12,
                     padding=6),
        ft.Row([
            ft.Column([
                ft.Row([ft.Container(width=12, height=12, bgcolor=ORANGE, border_radius=6),
                        ft.Text("Main: " + ", ".join(lf.MUSCLES[m] for m in e.primary), size=12, expand=True)]),
                *([ft.Row([ft.Container(width=12, height=12, bgcolor="#FFC08A", border_radius=6),
                           ft.Text("Also: " + ", ".join(lf.MUSCLES[m] for m in e.secondary), size=12, expand=True)])]
                  if e.secondary else []),
            ], spacing=6, expand=True),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ft.Text("How to do it", weight=ft.FontWeight.W_600),
        ft.Row(steps, wrap=True, spacing=10, run_spacing=10, vertical_alignment=ft.CrossAxisAlignment.START),
        *([ft.Text("Tips", weight=ft.FontWeight.W_600)] if e.tips else []),
        *[ft.Row([ft.Icon(ft.Icons.LIGHTBULB_OUTLINE, size=16, color=ft.Colors.AMBER_700),
                  ft.Text(t, size=12, expand=True)], vertical_alignment=ft.CrossAxisAlignment.START) for t in e.tips],
        hint("Figures are simplified guides. Learn heavy lifts with light weight first, and stop if anything hurts."),
    ], spacing=10, scroll=ft.ScrollMode.AUTO, tight=True)
    ctx.page.show_dialog(ft.AlertDialog(
        title=ft.Text(e.name), content=ft.Container(content, width=900 if wide else 420, height=700 if wide else 580),
        actions=[ft.FilledButton("Close", on_click=lambda ev: ctx.page.pop_dialog())]))


def exercise_tile(ctx: AppContext, e: lf.Exercise, sets: str | None = None, index: int | None = None,
                  on_saved=None) -> ft.Container:
    last_day, last_rows = ctx.db.last_session(e.key)
    done_today = last_day == date.today().isoformat()
    last = ([ft.Text(("Done today: " if done_today else f"Last ({date.fromisoformat(last_day):%d %b}): ")
                     + summary(last_rows, ctx.settings.get("units") == "imperial"), size=11,
                     color=ft.Colors.GREEN_700 if done_today else ft.Colors.ON_SURFACE_VARIANT,
                     weight=ft.FontWeight.W_500)] if last_day else [])
    thumb = ft.Image(src=step_png(e.key, min(1, len(e.steps) - 1), 0.84), width=240 * 0.42, height=238 * 0.42)
    title = f"{index}. {e.name}" if index else e.name
    return ft.Container(ft.Row([
        ft.Container(thumb, border_radius=8, bgcolor=ft.Colors.WHITE, border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT)),
        ft.Column([
            ft.Text(title, weight=ft.FontWeight.W_600, size=14),
            ft.Text(sets or e.reps, size=13, color=ACCENT, weight=ft.FontWeight.W_500),
            ft.Text(muscles_text(e), size=11, color=ft.Colors.ON_SURFACE_VARIANT, max_lines=2),
            ft.Text(e.equipment, size=11, color=ft.Colors.ON_SURFACE_VARIANT),
            *last,
        ], spacing=1, expand=True),
        ft.Icon(ft.Icons.CHECK_CIRCLE if done_today else ft.Icons.CHEVRON_RIGHT,
                color=ft.Colors.GREEN_600 if done_today else ft.Colors.ON_SURFACE_VARIANT),
    ], spacing=10), padding=6, border_radius=12, ink=True,
        on_click=lambda ev: open_exercise(ctx, e, sets, on_saved))


class WeightsView:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.day_index = date.today().weekday()
        self.search_text, self.group, self.equipment, self.limit = "", None, None, 24
        self.body = ft.Column(spacing=12)
        self.control = self.body
        self.refresh()

    # ---- state ----------------------------------------------------------------------------
    @property
    def program_key(self) -> str:
        k = self.ctx.settings.get("lifting_program") or "full_body"
        return k if k == FOCUS or k in lf.PROGRAM_BY_KEY else "full_body"

    @property
    def focus_group(self) -> str:
        g = self.ctx.settings.get("lifting_focus") or "chest"
        return g if g in lf.GROUPS else "chest"

    def _set(self, key: str, value: str) -> None:
        self.ctx.db.set_setting(key, value)
        self.refresh()
        self.ctx.page.update()

    def _pick_day(self, i: int) -> None:
        self.day_index = i
        self.refresh()
        self.ctx.page.update()

    # ---- rendering ------------------------------------------------------------------------
    def refresh(self) -> None:
        progress = progress_overview(self.ctx, lambda ex: open_exercise(self.ctx, ex, None, self._saved))
        left = [self._plan_card()] + ([card(section_title("Progress", ft.Icons.TRENDING_UP,
                                                          hint("estimated 1-rep max, first vs last session")),
                                            *progress)] if progress else [])
        self.body.controls = [columns(self.ctx.wide, left, [self._library_card()], 1, 1)]

    def _saved(self) -> None:
        self.refresh()
        self.ctx.page.update()

    @property
    def level(self) -> str:
        lv = self.ctx.settings.get("lifting_level") or "Beginner"
        return lv if lv in lf.LEVELS else "Beginner"

    def _plan_card(self) -> ft.Container:
        key = self.program_key
        options = [ft.DropdownOption(p.key, p.title) for p in lf.PROGRAMS] + \
                  [ft.DropdownOption(FOCUS, "Single muscle group")]
        picker = ft.Dropdown(label="Program", value=key, options=options, dense=True, expand=True,
                             on_select=lambda e: self._set("lifting_program", e.control.value))
        controls: list[ft.Control] = [section_title("Workout plan", ft.Icons.CALENDAR_VIEW_WEEK), ft.Row([picker])]
        level = self.level
        guide = lf.LEVEL_GUIDE[level]
        if key == FOCUS:
            groups = ft.Dropdown(label="Muscle group", value=self.focus_group, dense=True, expand=True,
                                 options=[ft.DropdownOption(k, v) for k, v in lf.GROUPS.items()],
                                 on_select=lambda e: self._set("lifting_focus", e.control.value))
            controls += [ft.Row([groups]),
                         hint("One muscle group, compound lifts first, then isolation work, 3-4 sets each. Use it "
                              "to bring up a lagging muscle, or as an extra day next to another program.")]
            day = lf.focus_day(self.focus_group)
            title = day.name
        else:
            prog = lf.PROGRAM_BY_KEY[key]
            days, schedule = prog.plan(level)
            controls += [self._level_picker(level), *self._program_info(prog, level, days)]
            controls.append(self._week_row(days, schedule))
            idx = schedule[self.day_index]
            day = days[idx] if idx is not None else None
            title = (f"{DAYS[self.day_index]} - {day.name}" if day else f"{DAYS[self.day_index]} - Rest day")
            if self.day_index == date.today().weekday():
                title = "Today - " + (day.name if day else "Rest day")
        controls.append(ft.Text(title, size=16, weight=ft.FontWeight.W_600))
        self.current_day = day
        if day is None:
            controls.append(hint("Rest days are when muscles repair and grow. A walk, mobility work or light "
                                 "cardio is great today - and sleep 7-9 hours."))
        else:
            if day.why:
                controls.append(ft.Row([ft.Icon(ft.Icons.INFO_OUTLINE, size=16, color=ACCENT),
                                        ft.Text(day.why, size=12, expand=True)],
                                       vertical_alignment=ft.CrossAxisAlignment.START))
            controls += [exercise_tile(self.ctx, lf.BY_KEY[k], sets, i, self._saved)
                         for i, (k, sets) in enumerate(day.items, 1)]
            controls += [
                hint(f"Warm up 5-10 min, then 1-2 light sets of the first lift. Rest: {guide.rest} "
                     f"Effort: {guide.effort}"),
            ]
        today_sets = self.ctx.db.sets_for_day(date.today())
        wt = num(self.ctx.settings.get("weight_kg"), 75) or 75
        est = ex_mod.lifting_session_estimate(today_sets, wt, COMPOUND_KEYS) if today_sets else None
        self._today_est = est
        if est:
            controls.append(ft.Container(
                ft.Row([
                    ft.Icon(ft.Icons.LOCAL_FIRE_DEPARTMENT, size=18, color=ORANGE),
                    ft.Column([
                        ft.Text(f"Logged today: {est['sets']} sets · ~{est['minutes']} min · "
                                f"~{est['kcal']} kcal burned ({est['net_kcal']} net)",
                                size=12, weight=ft.FontWeight.W_600),
                        hint(f"Estimated at MET {est['met']:g} for {wt:g} kg body weight."),
                    ], spacing=0, expand=True),
                    ft.FilledButton("Log burned kcal", icon=ft.Icons.ADD_TASK, on_click=self._log),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=10, border_radius=10, bgcolor=ft.Colors.with_opacity(0.08, ORANGE),
            ))
        elif day is not None:
            controls.append(ft.Row([ft.OutlinedButton("Log this workout", icon=ft.Icons.ADD_TASK, on_click=self._log)],
                                   alignment=ft.MainAxisAlignment.END))
        return card(*controls)

    def _level_picker(self, level: str) -> ft.Control:
        return ft.SegmentedButton(
            segments=[ft.Segment(value=lv, label=ft.Text(lv)) for lv in lf.LEVELS], selected=[level],
            on_change=lambda e: self._set("lifting_level", (list(e.control.selected) or [level])[0]))

    def _program_info(self, prog: lf.Program, level: str, days: tuple) -> list[ft.Control]:
        guide = lf.LEVEL_GUIDE[level]
        n = prog.days_per_week(level)
        week = [d for d in days if d.items]
        minutes = round(sum(estimate_minutes(d) for d in week) / max(1, len(week)) / 5) * 5
        chips = ft.Row([_chip(f"Best for: {prog.best_for}", LEVEL_COLOR.get(prog.best_for)),
                        _chip(f"{n} days / week"), _chip(f"~{minutes} min / session"), _chip(prog.equipment)],
                       wrap=True, spacing=6, run_spacing=6)

        def para(label: str, text: str) -> ft.Text:
            return ft.Text(spans=[ft.TextSpan(label + ": ", ft.TextStyle(weight=ft.FontWeight.W_600)),
                                  ft.TextSpan(text)], size=12)

        note = prog.notes[lf.LEVELS.index(level)]
        details = ft.ExpansionTile(
            title=ft.Text("Why this program, benefits & how to progress", size=13, weight=ft.FontWeight.W_500),
            leading=ft.Icon(ft.Icons.SCHOOL_OUTLINED, color=ACCENT), dense=True,
            controls=[ft.Container(ft.Column([
                para("Who it's for", prog.who),
                para("Why it works", prog.why),
                ft.Text("Benefits", size=12, weight=ft.FontWeight.W_600),
                *[ft.Row([ft.Icon(ft.Icons.CHECK, size=14, color=ft.Colors.GREEN_600),
                          ft.Text(b, size=12, expand=True)], spacing=6) for b in prog.benefits],
                ft.Text(f"{level} level", size=12, weight=ft.FontWeight.W_600),
                para("You are here if", guide.who),
                para("Volume", guide.volume),
                para("Rest", guide.rest),
                para("Effort", guide.effort),
                para("Progression", guide.progress),
                para("Deload", guide.deload),
                *([para("For this program", note)] if note else []),
                ft.Text("The days", size=12, weight=ft.FontWeight.W_600),
                *[para(d.name, d.why) for d in days if d.why],
            ], spacing=6, tight=True), padding=ft.Padding.only(left=12, right=8, bottom=8))])
        return [ft.Text(prog.tagline, size=13), chips, details]

    def _week_row(self, days: tuple, schedule: tuple) -> ft.Row:
        today = date.today().weekday()
        chips = []
        for i, name in enumerate(DAYS):
            idx = schedule[i]
            label = days[idx].name.split()[-1] if idx is not None else "Rest"
            if idx is not None and len(days[idx].name) <= 9:
                label = days[idx].name
            sel = i == self.day_index
            chips.append(ft.Container(
                ft.Column([ft.Text(name, size=11, weight=ft.FontWeight.BOLD,
                                   color=ON_ACCENT if sel else None),
                           ft.Text(label, size=10, max_lines=1,
                                   color=ON_ACCENT if sel else ft.Colors.ON_SURFACE_VARIANT)],
                          spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                width=62, padding=ft.Padding.symmetric(vertical=6), border_radius=10,
                bgcolor=ACCENT if sel else (None if idx is None else ft.Colors.with_opacity(0.08, ACCENT)),
                border=ft.Border.all(2, ORANGE) if i == today else ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                on_click=lambda e, i=i: self._pick_day(i), ink=True))
        return ft.Row(chips, wrap=True, spacing=6, run_spacing=6)

    def _log(self, e) -> None:
        from .cardio import CardioDialog
        day = self.current_day
        est = getattr(self, "_today_est", None)
        minutes = est["minutes"] if est else (estimate_minutes(day) if day else 45)
        level = est["level"] if est else 1
        CardioDialog(self.ctx, date.today(), self.ctx.data_changed, activity_key="weights", minutes=minutes,
                     level=level, title=f"Log workout - {day.name}" if day else "Log lifting workout").open()

    def _library_card(self) -> ft.Container:
        search = ft.TextField(prefix_icon=ft.Icons.SEARCH, hint_text=f"Search {len(lf.EXERCISES)} exercises ...",
                              value=self.search_text, dense=True, expand=True, on_submit=self._on_search,
                              on_change=self._on_search)
        equip = ft.Dropdown(value=self.equipment or "all", dense=True, width=170,
                            options=[ft.DropdownOption("all", "All equipment")] +
                                    [ft.DropdownOption(x, x) for x in lf.EQUIPMENT],
                            on_select=self._on_equipment)
        groups = ft.Row([self._group_chip(None, "All")] + [self._group_chip(k, v) for k, v in lf.GROUPS.items()],
                        wrap=True, spacing=6, run_spacing=6)
        results = lf.search(self.search_text, self.group, self.equipment)
        self.results = ft.Column([exercise_tile(self.ctx, e) for e in results[:self.limit]], spacing=2)
        more = []
        if len(results) > self.limit:
            more = [ft.TextButton(f"Show all {len(results)}", on_click=self._more)]
        return card(section_title("Exercise library", ft.Icons.MENU_BOOK, ft.Text(f"{len(results)}", size=13)),
                    ft.Row([search, equip]), groups, self.results, *more,
                    *([hint("No exercises match - try another word or filter.")] if not results else []))

    def _group_chip(self, key, label) -> ft.Container:
        sel = key == self.group
        return ft.Container(ft.Text(label, size=12, color=ft.Colors.WHITE if sel else None),
                            padding=ft.Padding.symmetric(horizontal=10, vertical=5), border_radius=14,
                            bgcolor=ORANGE if sel else ft.Colors.with_opacity(0.06, ft.Colors.ON_SURFACE),
                            on_click=lambda e: self._on_group(key), ink=True)

    def _on_group(self, key) -> None:
        self.group, self.limit = key, 24
        self.refresh()
        self.ctx.page.update()

    def _on_equipment(self, e) -> None:
        self.equipment = None if e.control.value == "all" else e.control.value
        self.limit = 24
        self.refresh()
        self.ctx.page.update()

    def _on_search(self, e) -> None:
        self.search_text = e.control.value or ""
        results = lf.search(self.search_text, self.group, self.equipment)
        self.results.controls = [exercise_tile(self.ctx, x) for x in results[:self.limit]]
        self.ctx.page.update()

    def _more(self, e) -> None:
        self.limit = 1000
        self.refresh()
        self.ctx.page.update()
