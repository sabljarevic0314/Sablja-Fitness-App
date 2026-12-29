"""Phone versions of desktop views that touch files or the browser. Interim: the redesign replaces them."""

from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path

import flet as ft

from ..config import DATA_DIR
from ..ui.common import hint
from ..ui.foods import _FAIL, FoodsView
from ..ui.journal import JournalView, photo_tile
from ..ui.settings import SettingsView

IMAGE_EXTS = {"jpg", "jpeg", "png", "webp"}


def open_url(page: ft.Page, url: str) -> None:
    """Python's webbrowser can't start the Android browser; Flutter's url launcher can."""
    page.run_task(ft.UrlLauncher().launch_url, url)


class PhonePicker:
    """Wraps ft.FilePicker: Android filters by MIME type, so extension filters would hide .db / .tsv files.
    Photo picks open the gallery instead."""

    def __init__(self, picker: ft.FilePicker):
        self._picker = picker

    async def pick_files(self, allowed_extensions=None, file_type=None, **kw):
        exts = set(allowed_extensions or [])
        kind = ft.FilePickerFileType.IMAGE if exts and exts <= IMAGE_EXTS else ft.FilePickerFileType.ANY
        return await self._picker.pick_files(file_type=kind, **kw)

    async def save_file(self, **kw):
        return await self._picker.save_file(**kw)


class PhoneFoodsView(FoodsView):
    """Foods split into two short phone pages: part="own" (my recipes and foods) and part="data" (databases,
    import, export, backup). Android's save dialog writes the file itself, so it needs the finished file's bytes."""

    def __init__(self, ctx, part: str = "data"):
        self.part = part
        super().__init__(ctx)

    def refresh(self) -> None:
        from ..db import SOURCE_LABEL, SOURCE_RECIPE
        if self.part == "own":
            cards = [self._own_card(SOURCE_RECIPE), self._own_card(SOURCE_LABEL)]
        else:
            counts = dict(self.ctx.db.foods_by_source())
            cards = [self._data_card(), self._user_sources_card(counts), self._databases_card(counts)]
        self.body.controls = [self.busy, self.status, *cards, ft.Container(height=20)]

    async def _save_via_picker(self, label: str, title: str, name: str, fn):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / name
            result = await self._run(label, fn, self.ctx.db, path)
            if result is _FAIL:
                return _FAIL
            try:
                saved = await self.fp.save_file(dialog_title=title, file_name=name, src_bytes=path.read_bytes())
            except Exception as err:
                self.ctx.toast(f"Couldn't save {name}: {err}", error=True)
                return _FAIL
        return result if saved else _FAIL

    async def _export_foods(self, e, ext: str) -> None:
        from .. import data_io
        n = await self._save_via_picker("Exporting ...", "Export foods", f"foods.{ext}", data_io.export_foods)
        if n is not _FAIL:
            self.ctx.toast(f"Exported {n:,} foods")

    async def _export_log(self, e, ext: str) -> None:
        from .. import data_io
        name = f"food-log-{date.today().isoformat()}.{ext}"
        n = await self._save_via_picker("Exporting ...", "Export food log", name, data_io.export_log)
        if n is not _FAIL:
            self.ctx.toast(f"Exported {n:,} log entries")

    async def _backup(self, e) -> None:
        from .. import data_io
        name = f"sablja-backup-{date.today().isoformat()}.zip"
        if await self._save_via_picker("Backing up ...", "Save backup", name, data_io.backup) is not _FAIL:
            self.ctx.toast(f"Backup saved: {name}")

    def _data_card(self) -> ft.Container:
        c = super()._data_card()
        extra = [hint("Uninstalling the app deletes its data - save a backup outside the app first.")]
        # pre-reset backups sit in private app storage, which the file picker can't reach
        saved = sorted((DATA_DIR / "backups").glob("before-reset-*.zip"), key=lambda p: p.stat().st_mtime)
        if saved:
            extra.append(ft.OutlinedButton("Undo last reset", icon=ft.Icons.UNDO,
                                           on_click=lambda e: self._restore_file(saved[-1])))
        c.content.controls.extend(extra)
        return c

    def _restore_file(self, path: Path) -> None:
        from .. import data_io
        from ..ui.common import confirm

        async def do_restore():
            if await self._run("Restoring ...", data_io.restore, self.ctx.db, path) is not _FAIL:
                self.ctx.toast("Backup restored")
                self._done()

        confirm(self.ctx, "Undo last reset?", f"This replaces ALL current data with {path.name}.",
                lambda: self.ctx.page.run_task(do_restore), yes_label="Restore")


class PhoneSettingsView(SettingsView):
    """Report a bug, about and reset. Theme and support live on the More tab; no Windows reminders,
    autostart or installer updates on the phone (its own update check is in more.py)."""

    def __init__(self, ctx, rerun_setup=None, part: str = "report"):
        self.part = part   # "report" (bug / idea form) or "about" (version, licences, data folder)
        super().__init__(ctx, rerun_setup)

    def _ask_reset(self, e=None) -> None:
        """The Windows dialog, with the phone's way back: Progress > Undo last reset (not a PC folder path)."""
        page = self.ctx.page
        show = page.show_dialog

        def patched(dlg):
            stack = [dlg.content]
            while stack:
                c = stack.pop()
                if isinstance(c, ft.Text) and isinstance(c.value, str) and c.value.startswith("A full backup"):
                    c.value = "A full backup is saved inside the app first - Progress > Undo last reset brings it back."
                child = getattr(c, "controls", None) or ([c.content] if isinstance(getattr(c, "content", None),
                                                                                  ft.BaseControl) else [])
                stack.extend(child)
            show(dlg)
        page.show_dialog = patched
        try:
            super()._ask_reset(e)
        finally:
            page.show_dialog = show

    def refresh(self) -> None:
        self.support_first = False
        card = self._about_card() if self.part == "about" else self._report_card()
        self.body.controls = [card, ft.Container(height=20)]

    def _report(self, e) -> None:
        from .. import updates
        if not (self.title.value or "").strip() and not (self.details.value or "").strip():
            self.report_status.value = "Add a short summary or describe what happened first."
        else:
            open_url(self.ctx.page, updates.issue_url(self.kind.value or "Bug", self.title.value or "",
                                                      self.details.value or "", updates.diagnostics(self.db)))
            self.report_status.value = "Opened GitHub in your browser - review it and press Submit."
        self.ctx.page.update()


class PhoneJournalView(JournalView):
    """Photos heading on its own line with the buttons underneath (side by side they squeezed the title)."""

    def _photos_card(self) -> ft.Container:
        from ..ui.common import card, section_title
        tiles = [photo_tile(self.ctx, p, self._view_photo) for p in self.ctx.db.photos(day=self.day)]
        return card(
            section_title("Photos", ft.Icons.PHOTO_LIBRARY),
            ft.Row([ft.FilledButton("Add photo", icon=ft.Icons.ADD_A_PHOTO, on_click=self._add_photo),
                    ft.TextButton("Compare", icon=ft.Icons.COMPARE, on_click=self._compare,
                                  disabled=len(self.ctx.db.photos()) < 2)], spacing=8),
            ft.Row(tiles, wrap=True, spacing=8, run_spacing=8) if tiles else
            hint("Add progress photos (same spot, same light, weekly works best), meal photos, or anything that "
                 "tells the story of your journey. Photos stay on this phone, inside the app."),
        )


def _shorten_labels(root) -> None:
    """Desktop field labels too long for a phone (they overlap the field's border): keep the first part."""
    stack = [root]
    while stack:
        c = stack.pop()
        if isinstance(c, (ft.Dropdown, ft.TextField)) and isinstance(c.label, str) and " (" in c.label                 and len(c.label) > 28:
            c.label = c.label.split(" (")[0]
        for name in ("content", "controls"):
            child = getattr(c, name, None)
            stack.extend(child if isinstance(child, list) else [child] if isinstance(child, ft.BaseControl) else [])


def phone_onboarding(ctx, on_done):
    """The setup wizard, worded for a phone."""
    from ..ui.onboarding import OnboardingView

    class PhoneOnboarding(OnboardingView):
        def _welcome(self):
            items = super()._welcome()
            items[-1] = hint("Your data stays on this phone. No account, no ads.")
            return items

        def _render(self):
            super()._render()
            _shorten_labels(self.content)
    return PhoneOnboarding(ctx, on_done)
