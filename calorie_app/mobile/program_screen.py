"""My program (pick a program and level, read why it works) and the exercise library."""

from __future__ import annotations

import flet as ft

from .. import lifting as lf
from ..ui.common import AppContext
from . import kit

FOCUS = "focus"   # = ui.lifting.FOCUS (single muscle group)


class ProgramScreen:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.show_why = False
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def _set(self, key: str, value: str) -> None:
        self.ctx.db.set_setting(key, value)
        self.ctx.data_changed()
        self.refresh()
        self.ctx.page.update()

    def refresh(self) -> None:
        s = self.ctx.settings
        key = s.get("lifting_program") or "full_body"
        level = s.get("lifting_level") if s.get("lifting_level") in lf.LEVELS else "Beginner"
        body: list[ft.Control] = [ft.Row([kit.muted("Level", weight=ft.FontWeight.W_600, expand=True),
                                          kit.segmented([(lv, lv) for lv in lf.LEVELS], level,
                                                        lambda v: self._set("lifting_level", v))],
                                         vertical_alignment=ft.CrossAxisAlignment.CENTER)]
        guide = lf.LEVEL_GUIDE[level]
        body.append(kit.muted(guide.who))
        rows = []
        for p in lf.PROGRAMS:
            on = p.key == key
            rows.append(kit.row(p.name, f"{p.days_label} / week · {p.equipment} · best for {p.best_for.lower()}",
                                on_click=lambda e, k=p.key: self._set("lifting_program", k),
                                trailing=ft.Icon(ft.Icons.RADIO_BUTTON_CHECKED if on else ft.Icons.RADIO_BUTTON_UNCHECKED,
                                                 color=kit.ACCENT if on else kit.MUTED)))
        on = key == FOCUS
        rows.append(kit.row("Single muscle group", "One muscle, compound lifts first",
                            on_click=lambda e: self._set("lifting_program", FOCUS),
                            trailing=ft.Icon(ft.Icons.RADIO_BUTTON_CHECKED if on else ft.Icons.RADIO_BUTTON_UNCHECKED,
                                             color=kit.ACCENT if on else kit.MUTED)))
        from .my_workouts import CUSTOM, workouts
        on = key == CUSTOM
        n = len(workouts(self.ctx))
        rows.insert(0, kit.row("My own workouts", f"{n} workout{'s' if n != 1 else ''} you built · on your days",
                               on_click=lambda e: self._set("lifting_program", CUSTOM),
                               trailing=ft.Icon(ft.Icons.RADIO_BUTTON_CHECKED if on else ft.Icons.RADIO_BUTTON_UNCHECKED,
                                                color=kit.ACCENT if on else kit.MUTED)))
        body.append(kit.list_card(rows, "Program"))
        if key == CUSTOM:
            body.append(kit.card(kit.muted("Your workouts run on the days you set for each. Create and edit them "
                                           "under 'My workouts' on the Lifting tab. Level only changes the tips "
                                           "for the built-in programs.")))
        elif key == FOCUS:
            group = s.get("lifting_focus") if s.get("lifting_focus") in lf.GROUPS else "chest"
            body.append(kit.card(kit.muted("Muscle group", weight=ft.FontWeight.W_600),
                                 kit.chips([kit.chip(name, g == group, lambda e, g=g: self._set("lifting_focus", g))
                                            for g, name in lf.GROUPS.items()])))
        else:
            body.append(self._about(lf.PROGRAM_BY_KEY.get(key) or lf.PROGRAM_BY_KEY["full_body"], level, guide))
        body.append(ft.Container(height=8))
        self.frame.show(kit.screen(kit.header("My program", on_back=self.ctx.phone.pop), body))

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
    """All 100 exercises: search, filter by muscle group, open one to see how and log sets."""

    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.query, self.group = "", None
        self.search_field = kit.search_box("Search exercises or muscles", on_change=self._on_query)
        self.results = ft.Column(spacing=0, tight=True)
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def refresh(self) -> None:
        groups = kit.chips([kit.chip("All", self.group is None, lambda e: self._pick(None))] +
                           [kit.chip(n, g == self.group, lambda e, g=g: self._pick(g)) for g, n in lf.GROUPS.items()])
        self._fill()
        self.frame.show(kit.screen(kit.header("Exercise library", on_back=self.ctx.phone.pop),
                                   [self.search_field, groups, kit.list_card([self.results]), ft.Container(height=8)]))

    def _fill(self) -> None:
        found = lf.search(self.query, self.group)
        self.results.controls = [kit.row(e.name, f"{lf.GROUPS[e.group]} · {e.equipment} · {e.level}",
                                         on_click=lambda ev, e=e: self._open(e)) for e in found] \
            or [kit.empty_note("No exercise found.")]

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
