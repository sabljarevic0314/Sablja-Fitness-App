"""Cardio tab: this week at a glance, one-tap repeats of your usual activities, and every workout logged
(tap one to delete it or change whether it counts toward that day's calorie budget)."""

from __future__ import annotations

from datetime import date, timedelta

import flet as ft

from .. import exercise as ex
from ..ui.common import AppContext
from . import kit
from .reminders_card import reminders_card


class CardioScreen:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.query, self.category = "", None   # PC: the activity library on this page
        self.search_field = kit.search_box("Search 100 activities", on_change=self._on_query)
        self.results = ft.Column(spacing=0, tight=True)
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def refresh(self) -> None:
        db, today = self.ctx.db, date.today()
        monday = today - timedelta(days=today.weekday())
        week = db.exercise_range(monday, today)
        recent = db.exercise_range(today - timedelta(days=60), today)

        def tile(value, label):
            return ft.Container(ft.Column([kit.bold(value, 17), kit.muted(label, kit.TINY, text_align=ft.TextAlign.CENTER)],
                                          spacing=0, tight=True,
                                          horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                                expand=True, padding=10, border_radius=14, bgcolor=kit.CARD)
        body: list[ft.Control] = [
            kit.muted("This week", weight=ft.FontWeight.W_600),
            ft.Row([tile(str(len(week)), "workouts"), tile(f"{sum(r['minutes'] for r in week):,.0f}", "minutes"),
                    tile(f"{sum(r['kcal'] for r in week):,.0f}", "kcal burned")], spacing=8)]
        usual: list[str] = []
        for r in recent:   # newest first: your usual activities, for one-tap logging
            if r["activity_key"] in ex.BY_KEY and r["activity_key"] not in usual:
                usual.append(r["activity_key"])
        if usual:
            body.append(kit.muted("Log again", weight=ft.FontWeight.W_600))
            body.append(kit.chips([kit.chip(ex.BY_KEY[k].name, on_click=lambda e, k=k: self._log(k), icon=ft.Icons.ADD)
                                   for k in usual[:8]]))
        rows = [self._row(r) for r in recent[:40]]
        if self.frame.wide:   # PC: the library on the left, your week and workouts on the right
            logged = kit.list_card(rows, "Logged workouts") if rows else \
                kit.card(kit.empty_note("No workouts yet. Pick an activity from the library to log one."))
            side = [*body, reminders_card(self.ctx), logged]
            self.frame.show(kit.screen(kit.header("Cardio"), [*self._library(), ft.Container(height=8)], side=side))
            return
        body.append(reminders_card(self.ctx))
        body.append(kit.list_card(rows, "Logged workouts") if rows else
                    kit.card(kit.empty_note("No workouts yet. Tap 'Log activity' - walking, running, cycling, "
                                            "sports and 100 more.")))
        body.append(ft.Container(height=8))
        self.frame.show(kit.screen(kit.header("Cardio"), body,
                                   footer=kit.primary_button("Log activity", lambda e: self._log(None))))

    # ---- PC: activity library ----------------------------------------------------------------
    def _library(self) -> list[ft.Control]:
        cats = kit.chips([kit.chip("All", self.category is None, lambda e: self._pick_cat(None))] +
                         [kit.chip(c, c == self.category, lambda e, c=c: self._pick_cat(c)) for c in ex.CATEGORIES])
        self._fill()
        return [kit.card(ft.Column([kit.bold("Activity library", kit.HEAD),
                                    kit.muted("Click an activity to log it", kit.SMALL)], spacing=0, tight=True),
                         self.search_field, cats),
                kit.list_card([self.results])]

    def _fill(self) -> None:
        found = ex.search(self.query, self.category)
        self.results.controls = [kit.row(a.name, a.category, on_click=lambda e, a=a: self._log(a.key),
                                         trailing=ft.Icon(ft.Icons.ADD_CIRCLE_OUTLINE, color=kit.ACCENT, size=22))
                                 for a in found] or [kit.empty_note("No activity found. Try another word or category.")]

    def _on_query(self, e) -> None:
        self.query = e.control.value or ""
        self._fill()
        self.ctx.page.update()

    def _pick_cat(self, c: str | None) -> None:
        self.category = c
        self.refresh()
        self.ctx.page.update()

    def _row(self, r) -> ft.Control:
        d = date.fromisoformat(r["day"])
        when = "Today" if d == date.today() else "Yesterday" if d == date.today() - timedelta(days=1) \
            else f"{d:%a} {d.day} {d:%b}"
        sub = f"{when} · {r['minutes']:g} min · {r['detail']}" + (" · in budget" if r["in_budget"] else "")
        return kit.row(r["name"], sub, trailing=kit.bold(f"{r['kcal']:,.0f} kcal", kit.SMALL),
                       on_click=lambda e: self._open(r))

    def _log(self, key: str | None) -> None:
        from .log_activity import LogActivityScreen
        self.ctx.phone.push(LogActivityScreen(self.ctx, activity_key=key))

    def _open(self, r) -> None:
        ctx = self.ctx

        def done(msg):
            ctx.page.pop_dialog()
            ctx.toast(msg)
            ctx.data_changed()
            ctx.page.update()

        def toggle(e):
            ctx.db.set_exercise_in_budget(r["id"], not r["in_budget"])
            done("Removed from that day's budget" if r["in_budget"] else "Added to that day's budget")

        def delete(e):
            ctx.db.delete_exercise(r["id"])
            done(f"Deleted {r['name']}")

        ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text(r["name"]),
            content=ft.Column([
                kit.text(f"{date.fromisoformat(r['day']):%A %d %B} · {r['minutes']:g} min · {r['detail']}"),
                kit.text(f"{r['kcal']:,.0f} kcal burned ({r['net_kcal']:,.0f} above resting)"),
                kit.muted("Counts toward that day's calorie budget." if r["in_budget"]
                          else "Not added to that day's calorie budget."),
            ], tight=True, spacing=6),
            actions=[ft.TextButton("Delete", icon=ft.Icons.DELETE_OUTLINE, on_click=delete,
                                   style=ft.ButtonStyle(color=ft.Colors.ERROR)),
                     ft.TextButton("Remove from budget" if r["in_budget"] else "Add to budget", on_click=toggle),
                     ft.TextButton("Close", on_click=lambda e: ctx.page.pop_dialog())]))
