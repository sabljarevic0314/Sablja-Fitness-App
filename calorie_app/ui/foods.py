"""Foods & data: official databases, my label foods, my recipes, browse, import/export/backup."""

from __future__ import annotations

import asyncio
from datetime import date
from pathlib import Path

import flet as ft

from .. import data_io, food_import, sources
from ..db import SOURCE_LABEL, SOURCE_RECIPE
from .add_food import food_subtitle, source_dropdown
from .common import AppContext, card, columns, confirm, hint, page_body, section_title
from .custom_foods import LabelFoodDialog, RecipeDialog
from .import_dialog import ImportDialog

_FAIL = object()  # returned by _run when the operation raised


class FoodsView:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.fp = ctx.file_picker
        self.busy = ft.ProgressBar(visible=False)
        self.status = ft.Text(size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.body = ft.Column(spacing=12)
        self.control = page_body(self.body)
        self.search_text = ""
        self.refresh()

    # ---- rendering ------------------------------------------------------------------------
    def refresh(self) -> None:
        counts = dict(self.ctx.db.foods_by_source())
        left = [self._databases_card(counts), self._browse_card()]
        right = [self._user_sources_card(counts), self._own_card(SOURCE_RECIPE), self._own_card(SOURCE_LABEL),
                 self._data_card()]
        self.body.controls = [self.busy, self.status, columns(self.ctx.wide, left, right, 3, 2), ft.Container(height=20)]

    def _databases_card(self, counts: dict[str, int]) -> ft.Container:
        off = self.ctx.db.disabled_sources()
        bg = getattr(self.ctx, "import_status", "")
        rows: list[ft.Control] = []
        for region in sources.REGIONS:
            rows.append(ft.Text(region, size=12, weight=ft.FontWeight.W_600, color=ft.Colors.ON_SURFACE_VARIANT))
            for s in (s for s in sources.SOURCES if s.region == region):
                n = counts.get(s.label, 0)
                if s.downloadable:
                    btn = ft.IconButton(ft.Icons.REFRESH if n else ft.Icons.DOWNLOAD,
                                        tooltip="Download the latest version again" if n else "Download now",
                                        on_click=lambda e, s=s: self.ctx.page.run_task(self._import_source, s.key))
                else:
                    btn = ft.OutlinedButton("Import file ...", icon=ft.Icons.UPLOAD_FILE,
                                            on_click=lambda e, s=s: self.ctx.page.run_task(self._import_manual, s.key))
                state = (f"{n:,} foods" if n else
                         ("downloading ..." if s.downloadable and bg else
                          "not downloaded yet" if s.downloadable else "needs a manual download"))
                rows.append(self._source_row(s.label, state, n, off, [
                    hint(f"{s.country} · {s.edition} · {s.notes}"),
                    hint(f"Licence: {s.license}. Source: {s.attribution}"),
                    *([hint(s.manual)] if s.manual and not n else []),
                ], btn))
        pref = ft.Dropdown(label="Preferred source (ranked first in search)", dense=True, expand=True,
                           value=self.ctx.settings.get("preferred_source") or "",
                           options=[ft.DropdownOption(key="", text="No preference")] +
                                   [ft.DropdownOption(key=lbl, text=lbl) for lbl, n in counts.items() if n],
                           on_select=lambda e: self.ctx.db.set_setting("preferred_source", e.control.value or ""))
        return card(section_title("Food databases", ft.Icons.VERIFIED),
                    hint("Government and university food-composition tables, downloaded automatically. "
                         "Switch off any you don't want in search results. Values are per 100 g."),
                    *([ft.Row([ft.ProgressRing(width=16, height=16), ft.Text(bg, size=12)])] if bg else []),
                    ft.Row([pref]), *rows)

    def _source_row(self, label: str, state: str, n: int, off: set, details: list, action=None) -> ft.Container:
        on = label not in off
        sw = ft.Switch(value=on, disabled=not n, tooltip="Include in food search",
                       on_change=lambda e, label=label: self._toggle_source(label, e.control.value))
        return ft.Container(ft.Row([
            sw,
            ft.Column([ft.Text(f"{label}  ·  {state}", weight=ft.FontWeight.W_600,
                               color=None if on or not n else ft.Colors.ON_SURFACE_VARIANT), *details],
                      spacing=2, expand=True),
            *([action] if action else []),
        ], vertical_alignment=ft.CrossAxisAlignment.START), padding=ft.Padding.only(left=0, bottom=8))

    def _toggle_source(self, label: str, on: bool) -> None:
        self.ctx.db.set_source_enabled(label, on)
        self.ctx.toast(f"{label} {'included in' if on else 'hidden from'} food search")

    def _user_sources_card(self, counts: dict[str, int]) -> ft.Container:
        off = self.ctx.db.disabled_sources()
        rows = [self._source_row(SOURCE_RECIPE, f"{counts.get(SOURCE_RECIPE, 0):,} recipes", counts.get(SOURCE_RECIPE, 0),
                                 off, [hint("Built from database foods.")]),
                self._source_row(SOURCE_LABEL, f"{counts.get(SOURCE_LABEL, 0):,} foods", counts.get(SOURCE_LABEL, 0),
                                 off, [hint("Typed in by you (package labels, restaurants ...).")])]
        for label, n in sorted(counts.items()):
            if label.startswith(food_import.IMPORT_PREFIX):
                rows.append(self._source_row(label, f"{n:,} foods", n, off, [hint("Imported by you from a file.")],
                                             ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Delete this import",
                                                           on_click=lambda e, label=label: self._delete_source(label))))
        return card(section_title("Your own data", ft.Icons.PERSON),
                    *rows,
                    ft.Row([ft.FilledButton("Import a food table ...", icon=ft.Icons.UPLOAD_FILE,
                                            on_click=self._import_foods)]),
                    hint("CSV, Excel or JSON from any app or spreadsheet - you match the columns before importing. "
                         "Imported foods are always marked with their own source."))

    def _delete_source(self, label: str) -> None:
        def do():
            n = self.ctx.db.delete_source(label)
            self.ctx.toast(f"Deleted {n:,} foods from {label}")
            self._done()
        confirm(self.ctx, f"Delete {label}?", "Removes these foods. Days you already logged keep their values.", do)

    def _browse_card(self) -> ft.Container:
        self.search = ft.TextField(hint_text="Search all foods", prefix_icon=ft.Icons.SEARCH, dense=True,
                                   value=self.search_text, on_change=self._search, expand=True)
        self.src_filter = source_dropdown(self.ctx, "", self._search, width=230)
        self.results = ft.Column(spacing=0)
        self._search()
        return card(section_title("Browse", ft.Icons.SEARCH), ft.Row([self.search, self.src_filter]),
                    self.results)

    def _search(self, e=None) -> None:
        self.search_text = (self.search.value or "").strip()
        foods = self.ctx.db.search_foods(self.search_text, 40, source=self.src_filter.value or None,
                                         preferred_source=self.ctx.settings.get("preferred_source")) \
            if len(self.search_text) >= 2 else []
        self.results.controls = [
            ft.ListTile(title=ft.Text(f.display_name, size=13), dense=True, subtitle=ft.Text(
                food_subtitle(f) + (f"  ·  {f.category}" if f.category else ""), size=11))
            for f in foods
        ]

    def _own_card(self, source: str) -> ft.Container:
        recipes = source == SOURCE_RECIPE
        foods = self.ctx.db.own_foods(source)
        rows = []
        for f in foods:
            portions = dict(self.ctx.db.portions_for(f.id))
            serving = f"  ·  1 serving {portions['1 serving']:.0f} g = {f.kcal * portions['1 serving'] / 100:.0f} kcal" \
                if "1 serving" in portions else ""
            rows.append(ft.ListTile(
                title=ft.Text(f.display_name, size=13), dense=True,
                subtitle=ft.Text(f"{f.kcal:.0f} kcal/100 g · P {f.protein:.1f} · C {f.carbs:.1f} · F {f.fat:.1f}{serving}",
                                 size=11),
                trailing=ft.Row([
                    ft.IconButton(ft.Icons.EDIT, icon_size=18, tooltip="Edit", on_click=lambda e, f=f: (
                        RecipeDialog if recipes else LabelFoodDialog)(self.ctx, self._saved, f).open()),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=18, tooltip="Delete",
                                  on_click=lambda e, f=f: confirm(
                                      self.ctx, f"Delete '{f.display_name}'?",
                                      "Your log keeps past entries; the food just won't be searchable any more.",
                                      lambda f=f: self._delete(f.id))),
                ], tight=True, spacing=0)))
        if recipes:
            return card(section_title("My recipes", ft.Icons.MENU_BOOK, ft.FilledButton(
                "New recipe", icon=ft.Icons.ADD, on_click=lambda e: RecipeDialog(self.ctx, self._saved).open())),
                *(rows or [hint("Build dishes like sarma, burek or your usual breakfast from official ingredients. "
                                "Values are calculated automatically.")]))
        return card(section_title("My own foods", ft.Icons.EDIT_NOTE, ft.FilledButton(
            "New food", icon=ft.Icons.ADD, on_click=lambda e: LabelFoodDialog(self.ctx, self._saved).open())),
            *(rows or [hint("For foods that aren't in a database: enter a name and calories, the rest is optional. "
                            "Shown as 'user-entered' everywhere.")]))

    def _data_card(self) -> ft.Container:
        def btn(text, icon, handler):
            return ft.OutlinedButton(text, icon=icon, on_click=handler)
        return card(
            section_title("Import / export / backup", ft.Icons.BACKUP),
            ft.Row([btn("Foods CSV", ft.Icons.DOWNLOAD, lambda e: self.ctx.page.run_task(self._export_foods, e, "csv")),
                    btn("Foods JSON", ft.Icons.DOWNLOAD, lambda e: self.ctx.page.run_task(self._export_foods, e, "json")),
                    btn("Log CSV", ft.Icons.DOWNLOAD, lambda e: self.ctx.page.run_task(self._export_log, e, "csv")),
                    btn("Log JSON", ft.Icons.DOWNLOAD, lambda e: self.ctx.page.run_task(self._export_log, e, "json"))], wrap=True),
            ft.Row([btn("Back up everything", ft.Icons.BACKUP, self._backup),
                    btn("Restore backup", ft.Icons.RESTORE, self._restore)], wrap=True),
            hint("A backup (.zip) contains everything: foods, food log, workouts, goals, journal and photos."),
        )

    # ---- helpers --------------------------------------------------------------------------
    def _saved(self, food_id: int) -> None:
        self._done()

    def _delete(self, food_id: int) -> None:
        self.ctx.db.delete_food(food_id)
        self._done()

    async def _run(self, label: str, fn, *args):
        self.busy.visible, self.status.value = True, label
        self.ctx.page.update()
        try:
            return await asyncio.to_thread(fn, *args)
        except Exception as err:
            self.ctx.toast(f"{label.rstrip('. ')} failed: {err}", error=True)
            return _FAIL
        finally:
            self.busy.visible, self.status.value = False, ""
            self.ctx.page.update()

    async def _pick(self, title: str, exts: list[str]) -> Path | None:
        files = await self.fp.pick_files(dialog_title=title, allowed_extensions=exts,
                                         file_type=ft.FilePickerFileType.CUSTOM)
        return Path(files[0].path) if files and files[0].path else None

    async def _save_path(self, title: str, name: str, ext: str) -> Path | None:
        p = await self.fp.save_file(dialog_title=title, file_name=name, allowed_extensions=[ext],
                                    file_type=ft.FilePickerFileType.CUSTOM)
        if not p:
            return None
        p = Path(p)
        return p if p.suffix.lower() == f".{ext}" else p.with_suffix(f".{ext}")

    def _done(self) -> None:
        self.refresh()
        self.ctx.data_changed()
        self.ctx.page.update()

    # ---- official sources -----------------------------------------------------------------
    async def _import_source(self, key: str, paths: list[Path] | None = None) -> None:
        src = sources.BY_KEY[key]
        loop = asyncio.get_running_loop()

        def progress(msg: str) -> None:
            def apply() -> None:
                self.status.value = msg
                self.ctx.page.update()
            loop.call_soon_threadsafe(apply)

        def job():
            return sources.import_source(self.ctx.db, key, paths, progress=progress)
        n = await self._run(f"Importing {src.label} ...", job)
        if n is not _FAIL:
            self.ctx.toast(f"{src.label}: {n:,} foods imported")
            self._done()

    async def _import_manual(self, key: str) -> None:
        src = sources.BY_KEY[key]
        path = await self._pick(f"Choose the {src.label} file", list(src.manual_exts))
        if path:
            await self._import_source(key, [path])

    # ---- import / export ------------------------------------------------------------------
    async def _import_foods(self, e) -> None:
        path = await self._pick("Choose a food table", ["csv", "tsv", "txt", "xlsx", "json"])
        if not path:
            return
        try:
            dlg = ImportDialog(self.ctx, path, self._imported)
        except Exception as err:
            self.ctx.toast(f"Couldn't read {path.name}: {err}", error=True)
            return
        dlg.open()

    def _imported(self, n: int, label: str) -> None:
        self.ctx.toast(f"Imported {n:,} foods into {label}")
        self._done()

    async def _export_foods(self, e, ext: str) -> None:
        path = await self._save_path("Export foods", f"foods.{ext}", ext)
        if path and (n := await self._run("Exporting ...", data_io.export_foods, self.ctx.db, path)) is not _FAIL:
            self.ctx.toast(f"Exported {n:,} foods to {path.name}")

    async def _export_log(self, e, ext: str) -> None:
        path = await self._save_path("Export food log", f"food-log-{date.today().isoformat()}.{ext}", ext)
        if path and (n := await self._run("Exporting ...", data_io.export_log, self.ctx.db, path)) is not _FAIL:
            self.ctx.toast(f"Exported {n:,} log entries to {path.name}")

    async def _backup(self, e) -> None:
        path = await self._save_path("Save backup", f"sablja-backup-{date.today().isoformat()}.zip", "zip")
        if path and await self._run("Backing up ...", data_io.backup, self.ctx.db, path) is not _FAIL:
            self.ctx.toast(f"Backup saved: {path.name}")

    async def _restore(self, e) -> None:
        path = await self._pick("Choose a backup file", ["zip", "db"])
        if not path:
            return

        async def do_restore():
            if await self._run("Restoring ...", data_io.restore, self.ctx.db, path) is not _FAIL:
                self.ctx.toast("Backup restored")
                self._done()

        confirm(self.ctx, "Restore backup?",
                f"This replaces ALL current data with the contents of {path.name}. Consider backing up first.",
                lambda: self.ctx.page.run_task(do_restore), yes_label="Restore")
