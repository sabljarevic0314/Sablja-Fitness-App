"""Journal ('Journey'): daily mood/energy/hunger/sleep/notes, photos, progress comparison."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from pathlib import Path

import flet as ft

from .. import photos
from ..units import kg_to_display
from .common import ACCENT, AppContext, card, columns, confirm, hint, num, number_field, page_body, section_title

MOODS = [(1, "😞"), (2, "🙁"), (3, "😐"), (4, "🙂"), (5, "😄")]
KINDS = [("progress", "Progress photo"), ("meal", "Meal"), ("other", "Other")]


class JournalView:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.day = date.today()
        self.date_label = ft.Text(size=18, weight=ft.FontWeight.W_600)
        self.body = ft.Column(spacing=12)
        self.control = page_body(ft.Column([
            ft.Row([ft.IconButton(ft.Icons.CHEVRON_LEFT, on_click=lambda e: self.go_to(self.day - timedelta(days=1))),
                    ft.Container(self.date_label, on_click=lambda e: self.go_to(date.today()), tooltip="Back to today"),
                    ft.IconButton(ft.Icons.CHEVRON_RIGHT, on_click=lambda e: self.go_to(self.day + timedelta(days=1)))],
                   alignment=ft.MainAxisAlignment.CENTER),
            self.body,
        ], spacing=4))
        self.refresh()

    def go_to(self, d: date) -> None:
        self._save(silent=True)
        self.day = d
        self.refresh()
        self.ctx.page.update()

    # ---- rendering ------------------------------------------------------------------------
    def refresh(self) -> None:
        j = self.ctx.db.get_journal(self.day)
        delta = (self.day - date.today()).days
        self.date_label.value = {0: "Today", -1: "Yesterday"}.get(delta, self.day.strftime("%a, %d %b %Y"))

        self.mood = ft.SegmentedButton(
            segments=[ft.Segment(value=str(v), label=ft.Text(e, size=20)) for v, e in MOODS],
            selected=[str(j["mood"])] if j["mood"] else [], allow_empty_selection=True, show_selected_icon=False)
        self.energy = ft.Slider(min=1, max=5, divisions=4, value=j["energy"] or 3, label="{value}")
        self.hunger = ft.Slider(min=1, max=5, divisions=4, value=j["hunger"] or 3, label="{value}")
        self.sleep = number_field("Sleep last night", j["sleep_h"], suffix="hours", width=170)
        self.notes = ft.TextField(label="Notes, thoughts, how the day went ...", value=j["notes"] or "",
                                  multiline=True, min_lines=5, max_lines=14, expand=True,
                                  on_blur=lambda e: self._save(silent=True))

        entry = card(
            section_title("How was the day?", ft.Icons.BOOK),
            ft.Text("Mood", size=12), self.mood,
            ft.Text("Energy (1 = exhausted, 5 = great)", size=12), self.energy,
            ft.Text("Hunger (1 = never hungry, 5 = hungry all day)", size=12), self.hunger,
            self.sleep, ft.Row([self.notes]),
            ft.Row([ft.FilledButton("Save", icon=ft.Icons.CHECK, on_click=lambda e: self._save())],
                   alignment=ft.MainAxisAlignment.END),
        )
        self.body.controls = [columns(self.ctx.wide, [entry], [self._photos_card(), self._recent_card()],
                                      left_flex=1, right_flex=1), ft.Container(height=20)]

    def _photos_card(self) -> ft.Container:
        day_photos = self.ctx.db.photos(day=self.day)
        tiles = []
        for p in day_photos:
            data = photos.read_thumb(p["file"])
            tiles.append(ft.Container(
                ft.Stack([
                    ft.Image(src=data, width=150, height=150, fit=ft.BoxFit.COVER, border_radius=12) if data else
                    ft.Container(ft.Icon(ft.Icons.BROKEN_IMAGE), width=150, height=150, alignment=ft.Alignment.CENTER),
                    ft.Container(ft.Text(dict(KINDS)[p["kind"]], size=10, color=ft.Colors.WHITE),
                                 bgcolor=ft.Colors.with_opacity(0.55, ft.Colors.BLACK), padding=4, border_radius=6,
                                 left=6, bottom=6),
                ], width=150, height=150),
                on_click=lambda e, p=p: self._view_photo(p), border_radius=12,
            ))
        progress_count = len(self.ctx.db.photos(kind="progress"))
        return card(
            section_title("Photos", ft.Icons.PHOTO_LIBRARY, ft.Row([
                ft.TextButton("Compare progress", icon=ft.Icons.COMPARE, on_click=self._compare,
                              disabled=progress_count < 2),
                ft.FilledButton("Add photo", icon=ft.Icons.ADD_A_PHOTO, on_click=self._add_photo)], spacing=4)),
            ft.Row(tiles, wrap=True, spacing=8, run_spacing=8) if tiles else
            hint("Add progress photos (same spot, same light, weekly works best), meal photos, or anything "
                 "that tells the story of your journey. Photos stay on this PC (data/photos)."),
        )

    def _recent_card(self) -> ft.Container:
        start = date.today() - timedelta(days=13)
        entries = self.ctx.db.journal_range(start, date.today())
        rows = []
        for iso in sorted(entries, reverse=True):
            j = entries[iso]
            if not (j["notes"] or j["mood"]):
                continue
            mood = dict(MOODS).get(j["mood"], "")
            rows.append(ft.ListTile(
                title=ft.Text(f"{mood}  {date.fromisoformat(iso).strftime('%a %d %b')}", size=13),
                subtitle=ft.Text((j["notes"] or "").strip().replace("\n", " ")[:140], size=11, max_lines=2),
                dense=True, on_click=lambda e, iso=iso: self.go_to(date.fromisoformat(iso))))
        return card(section_title("Last two weeks", ft.Icons.HISTORY),
                    *(rows or [hint("Your recent journal entries will show up here.")]))

    # ---- actions --------------------------------------------------------------------------
    def _save(self, silent: bool = False) -> None:
        if not hasattr(self, "notes"):
            return
        mood = int(self.mood.selected[0]) if self.mood.selected else None
        notes = self.notes.value or ""
        sleep = num(self.sleep.value)
        existing = self.ctx.db.get_journal(self.day)
        if not (mood or notes.strip() or sleep) and existing.get("updated_at") is None:
            return  # nothing entered - don't create empty rows
        self.ctx.db.save_journal(self.day, mood, int(self.energy.value), int(self.hunger.value), sleep, notes)
        if not silent:
            self.ctx.toast("Journal saved")
            self.refresh()
            self.ctx.data_changed()

    async def _add_photo(self, e) -> None:
        files = await self.ctx.file_picker.pick_files(
            dialog_title="Choose photo(s)", allowed_extensions=["jpg", "jpeg", "png", "webp"],
            file_type=ft.FilePickerFileType.CUSTOM, allow_multiple=True)
        paths = [Path(f.path) for f in files or [] if f.path]
        if not paths:
            return
        kind = ft.Dropdown(label="Type", value="progress", options=[ft.DropdownOption(key=k, text=t) for k, t in KINDS])
        caption = ft.TextField(label="Caption (optional)")

        async def save(ev):
            self.ctx.page.pop_dialog()
            try:
                for p in paths:
                    rel = await asyncio.to_thread(photos.store, p, self.day)
                    self.ctx.db.add_photo(self.day, rel, kind.value, caption.value or "")
            except Exception as err:
                self.ctx.toast(f"Couldn't add photo: {err}", error=True)
            self.refresh()
            self.ctx.data_changed()
            self.ctx.page.update()

        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text(f"Add {len(paths)} photo(s)"), content=ft.Column([kind, caption], tight=True, width=360),
            actions=[ft.TextButton("Cancel", on_click=lambda ev: self.ctx.page.pop_dialog()),
                     ft.FilledButton("Add", on_click=save)]))

    def _view_photo(self, p: dict) -> None:
        def delete():
            photos.delete(self.ctx.db.delete_photo(p["id"]) or p["file"])
            self.refresh()
            self.ctx.data_changed()
            self.ctx.page.update()

        data = photos.read_full(p["file"])
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text(f"{dict(KINDS)[p['kind']]} · {date.fromisoformat(p['day']).strftime('%d %b %Y')}"),
            content=ft.Column([
                ft.Image(src=data, fit=ft.BoxFit.CONTAIN, width=720, height=520) if data else ft.Text("File missing"),
                *([ft.Text(p["caption"])] if p.get("caption") else []),
            ], tight=True),
            actions=[ft.TextButton("Delete", icon=ft.Icons.DELETE_OUTLINE, style=ft.ButtonStyle(color=ft.Colors.ERROR),
                                   on_click=lambda e: (self.ctx.page.pop_dialog(),
                                                       confirm(self.ctx, "Delete photo?", "This removes the photo file.",
                                                               delete))),
                     ft.TextButton("Close", on_click=lambda e: self.ctx.page.pop_dialog())]))

    def _compare(self, e) -> None:
        progress = self.ctx.db.photos(kind="progress")
        weights = dict(self.ctx.db.weights())
        unit = self.ctx.settings.get("body_weight_unit", "kg")
        opts = [ft.DropdownOption(key=str(p["id"]), text=date.fromisoformat(p["day"]).strftime("%d %b %Y"))
                for p in progress]
        by_id = {str(p["id"]): p for p in progress}
        left_dd = ft.Dropdown(label="Before", options=opts, value=str(progress[0]["id"]), dense=True, width=200)
        right_dd = ft.Dropdown(label="After", options=opts, value=str(progress[-1]["id"]), dense=True, width=200)
        panes = ft.Row(spacing=12, alignment=ft.MainAxisAlignment.CENTER)

        def pane(pid: str) -> ft.Column:
            p = by_id[pid]
            w = weights.get(p["day"]) or next((kg for d, kg in sorted(weights.items(), reverse=True) if d <= p["day"]), None)
            data = photos.read_full(p["file"], 1200)
            return ft.Column([
                ft.Image(src=data, width=380, height=500, fit=ft.BoxFit.CONTAIN) if data else ft.Text("missing"),
                ft.Text(date.fromisoformat(p["day"]).strftime("%d %b %Y") +
                        (f"  ·  {kg_to_display(w, unit)}" if w else ""), weight=ft.FontWeight.W_500),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER)

        def render(ev=None):
            panes.controls = [pane(left_dd.value), pane(right_dd.value)]
            if ev is not None:
                self.ctx.page.update()

        left_dd.on_select = right_dd.on_select = render
        render()
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Row([ft.Icon(ft.Icons.COMPARE, color=ACCENT), ft.Text("Progress comparison")]),
            content=ft.Column([ft.Row([left_dd, right_dd], alignment=ft.MainAxisAlignment.CENTER), panes],
                              tight=True, scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton("Close", on_click=lambda ev: self.ctx.page.pop_dialog())]))
