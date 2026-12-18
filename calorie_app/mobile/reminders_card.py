"""The Cardio tab's reminders: list, on/off, add/edit (name, time, weekdays)."""

from __future__ import annotations

from datetime import time

import flet as ft

from .. import reminders as rem
from ..ui.common import AppContext
from . import kit, notify


def reminders_card(ctx: AppContext) -> ft.Container:
    def toggle(e, r):
        ctx.db.save_reminder(r["id"], r["title"], r["time"], r["days"], bool(e.control.value))
        _changed(ctx)

    head = ft.Container(ft.Row([kit.muted("Reminders", weight=ft.FontWeight.W_600, expand=True),
                                kit.soft_button("New", lambda e: ctx.phone.push(ReminderForm(ctx)), ft.Icons.ADD)],
                               vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        padding=ft.Padding.only(left=14, top=6, right=8, bottom=2))
    rows = [kit.row(r["title"], f"{r['time']} · {rem.days_text(r['days'])}",
                    trailing=ft.Switch(value=bool(r["enabled"]), on_change=lambda e, r=r: toggle(e, r)),
                    on_click=lambda e, r=r: ctx.phone.push(ReminderForm(ctx, r)))
            for r in ctx.db.reminders()]
    rows = rows or [kit.empty_note("Get a notification on the days you want to do cardio.")]
    return ft.Container(ft.Column([head, *rows], spacing=0, tight=True), border_radius=16, bgcolor=kit.CARD,
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS)


def _changed(ctx: AppContext, ask: bool = False) -> None:
    ctx.data_changed()
    ctx.page.update()
    ctx.page.run_task(notify.sync, ctx, ask)


class ReminderForm:
    def __init__(self, ctx: AppContext, r: dict | None = None):
        self.ctx, self.r = ctx, r
        self.time = r["time"] if r else "18:00"
        self.days = set(r["days"] if r else "024")
        self.title = ft.TextField(value=r["title"] if r else "Cardio time", label="Reminder text", dense=True,
                                  text_size=kit.HEAD, expand=True)
        self.error = ft.Text("", color=ft.Colors.ERROR, size=12)
        self.time_box, self.days_box = ft.Container(), ft.Container()
        self.frame = kit.Frame()
        self.control = self.frame.control
        self._draw()
        actions = [ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Delete reminder",
                                 on_click=self._delete)] if r else []
        self.frame.show(kit.screen(
            kit.header("Edit reminder" if r else "New reminder", *actions, on_back=ctx.phone.pop),
            [kit.card(ft.Row([self.title]), kit.muted("Time", weight=ft.FontWeight.W_600), self.time_box,
                      kit.muted("Days", weight=ft.FontWeight.W_600), self.days_box, self.error),
             kit.muted("Arrives even when the app is closed. To save battery, Android may deliver it a few "
                       "minutes late." if notify.available(ctx.page) else
                       "Shows a Windows notification while the app is open (also minimised). More > Updates, "
                       "start with Windows & notifications starts it with Windows.", kit.TINY)],
            footer=kit.primary_button("Save reminder", self._save)))

    def _draw(self) -> None:
        self.time_box.content = ft.Row([kit.soft_button(self.time, self._pick_time, ft.Icons.SCHEDULE)])
        cells = [ft.Container(kit.text(name[:2], 12, ft.FontWeight.W_600, kit.ON_ACCENT if str(i) in self.days else None),
                              expand=True, height=36, alignment=ft.Alignment.CENTER, border_radius=10, ink=True,
                              bgcolor=kit.ACCENT if str(i) in self.days else None,
                              on_click=lambda e, i=i: self._flip(i)) for i, name in enumerate(rem.DAY_NAMES)]
        self.days_box.content = ft.Container(ft.Row(cells, spacing=2), padding=3, border_radius=13,
                                             bgcolor=ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE))

    def _flip(self, i: int) -> None:
        self.days ^= {str(i)}
        self._draw()
        self.ctx.page.update()

    def _pick_time(self, e=None) -> None:
        h, m = (int(x) for x in self.time.split(":"))

        def changed(ev):
            v = ev.control.value
            if v is not None:
                self.time = f"{v.hour:02d}:{v.minute:02d}"
                self._draw()
                self.ctx.page.update()
        self.ctx.page.show_dialog(ft.TimePicker(value=time(h, m), on_change=changed))

    def _save(self, e=None) -> None:
        title = (self.title.value or "").strip()
        if not title or not self.days:
            self.error.value = "Enter a text and pick at least one day."
            self.ctx.page.update()
            return
        self.ctx.db.save_reminder(self.r["id"] if self.r else None, title, self.time, "".join(sorted(self.days)), True)
        self.ctx.phone.pop()
        _changed(self.ctx, ask=True)

    def _delete(self, e=None) -> None:
        self.ctx.db.delete_reminder(self.r["id"])
        self.ctx.phone.pop()
        self.ctx.toast("Reminder deleted")
        _changed(self.ctx)
