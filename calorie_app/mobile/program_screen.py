"""My program (a built-in one or your own; level; why it works) and the exercise library with your PRs."""

from __future__ import annotations

from datetime import date

import flet as ft

from .. import lifting as lf
from .. import records, training
from ..ui.common import AppContext
from . import kit


def _radio(on: bool) -> ft.Icon:
    return ft.Icon(ft.Icons.RADIO_BUTTON_CHECKED if on else ft.Icons.RADIO_BUTTON_UNCHECKED,
                   color=kit.ACCENT if on else kit.MUTED)


class ProgramScreen:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.show_why = False
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def refresh_on_data(self) -> None:   # after saving or deleting one of your programs
        self.refresh()
        self.ctx.page.update()

    def _set(self, key: str, value: str) -> None:
        self.ctx.db.set_setting(key, value)
        self.ctx.data_changed()
        self.refresh()
        self.ctx.page.update()

    def refresh(self) -> None:
        db = self.ctx.db
        key, level = training.active_key(db), training.level(db)
        body: list[ft.Control] = []
        mine = [kit.row(p["name"], training.program_summary(p),
                        on_click=lambda e, p=p: self._set("lifting_program", training.OWN + p["id"]),
                        trailing=ft.Row([ft.IconButton(ft.Icons.EDIT_OUTLINED, icon_size=20, tooltip="Edit",
                                                       on_click=lambda e, p=p: self._edit(p)),
                                         _radio(key == training.OWN + p["id"])], spacing=0, tight=True))
                for p in training.own_programs(db)]
        mine.append(kit.row("Make my own program", "Name it, pick the days and each day's exercises",
                            on_click=lambda e: self._edit(None),
                            trailing=ft.Icon(ft.Icons.ADD, color=kit.ACCENT)))
        body.append(kit.list_card(mine, "My programs"))
        built = [kit.row(p.name, f"{p.days_label} / week · {p.equipment} · best for {p.best_for.lower()}",
                         on_click=lambda e, k=p.key: self._set("lifting_program", k), trailing=_radio(p.key == key))
                 for p in lf.PROGRAMS]
        body.append(kit.list_card(built, "Ready-made programs · exercises change every other week"))
        if not key.startswith(training.OWN):
            body.append(kit.card(
                ft.Row([kit.muted("Level", weight=ft.FontWeight.W_600, expand=True),
                        kit.segmented([(lv, lv) for lv in lf.LEVELS], level, lambda v: self._set("lifting_level", v))],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                kit.muted(lf.LEVEL_GUIDE[level].who)))
            n = training.swap_count(db)
            body.append(kit.card(
                kit.bold("Week A and week B"),
                kit.muted(f"This is week {training.week_letter(date.today())}. Week B uses similar exercises for "
                          "the same muscles, so you don't repeat the same workout every week. Tap the swap icon "
                          "next to an exercise on the Lifting tab to choose another one."),
                *([ft.Row([kit.soft_button(f"Undo my {n} exercise swap{'s' if n != 1 else ''}", self._reset,
                                           ft.Icons.RESTORE)])] if n else []), spacing=6))
            body.append(self._about(lf.PROGRAM_BY_KEY[key], level, lf.LEVEL_GUIDE[level]))
        body.append(ft.Container(height=8))
        self.frame.show(kit.screen(kit.header("My program", on_back=self.ctx.phone.pop), body))

    def _edit(self, p: dict | None) -> None:
        from .own_program import ProgramEditor
        self.ctx.phone.push(ProgramEditor(self.ctx, p))

    def _reset(self, e=None) -> None:
        training.reset_swaps(self.ctx.db)
        self.ctx.data_changed()
        self.refresh()
        self.ctx.page.update()

    def _about(self, p: lf.Program, level: str, guide) -> ft.Container:
        parts: list[ft.Control] = [kit.bold(p.name, kit.HEAD), kit.muted(p.tagline)]
        if self.show_why:
            note = p.notes[lf.LEVELS.index(level)]
            for title, value in (("Who it's for", p.who), ("Why it works", p.why),
                                 ("How much", guide.volume), ("Rest", guide.rest), ("How hard", guide.effort),
                                 ("How to progress", guide.progress), ("Deload", guide.deload)):
                parts += [kit.bold(title, kit.SMALL), kit.text(value, kit.SMALL)]
            parts += [kit.bold("Benefits", kit.SMALL)] + [kit.text("• " + b, kit.SMALL) for b in p.benefits]
            if note:
                parts += [kit.bold(f"Tip for {level.lower()}s", kit.SMALL), kit.text(note, kit.SMALL)]
        parts.append(ft.Row([ft.TextButton("Hide details" if self.show_why else "Why it works & how to progress",
                                           on_click=self._toggle_why)]))
        return kit.card(*parts, spacing=6)

    def _toggle_why(self, e=None) -> None:
        self.show_why = not self.show_why
        self.refresh()
        self.ctx.page.update()


class LibraryScreen:
    """All exercises: search, filter by muscle group, your PR next to each; open one for pictures, sets, PRs."""

    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.query, self.group = "", None
        self.search_field = kit.search_box("Search exercises or muscles", on_change=self._on_query)
        self.results = ft.Column(spacing=0, tight=True)
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def refresh_on_data(self) -> None:   # a PR added from an exercise page
        self._fill()
        self.ctx.page.update()

    def refresh(self) -> None:
        groups = kit.chips([kit.chip("All", self.group is None, lambda e: self._pick(None))] +
                           [kit.chip(n, g == self.group, lambda e, g=g: self._pick(g)) for g, n in lf.GROUPS.items()])
        self._fill()
        self.frame.show(kit.screen(kit.header("Exercise library", on_back=self.ctx.phone.pop),
                                   [self.search_field, groups, kit.list_card([self.results]), ft.Container(height=8)]))

    def _fill(self) -> None:
        best = training.bests(self.ctx.db)
        imperial = self.ctx.settings.get("units") == "imperial"
        found = lf.search(self.query, self.group)
        self.results.controls = [
            kit.row(e.name, f"{lf.GROUPS[e.group]} · {e.equipment} · {e.level}",
                    trailing=kit.bold(records.value_text(best[e.key], imperial), kit.SMALL, color=kit.ACCENT)
                    if e.key in best else None, chevron=True,
                    on_click=lambda ev, e=e: self._open(e)) for e in found] or [kit.empty_note("No exercise found.")]

    def _on_query(self, e) -> None:
        self.query = e.control.value or ""
        self._fill()
        self.ctx.page.update()

    def _pick(self, g) -> None:
        self.group = g
        self.refresh()
        self.ctx.page.update()

    def _open(self, e: lf.Exercise) -> None:
        from .exercise_screen import ExerciseScreen
        self.ctx.phone.push(ExerciseScreen(self.ctx, e))
