"""Foods & data: official databases, my label foods, my recipes, browse, import/export/backup."""

from __future__ import annotations

import asyncio
from datetime import date
from pathlib import Path

import flet as ft

from .. import data_io, sources
from ..db import SOURCE_LABEL, SOURCE_RECIPE
from .add_food import food_subtitle, source_dropdown
from .common import AppContext, card, columns, confirm, hint, page_body, section_title
from .custom_foods import LabelFoodDialog, RecipeDialog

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
        right = [self._own_card(SOURCE_RECIPE), self._own_card(SOURCE_LABEL), self._data_card()]
        self.body.controls = [self.busy, self.status, columns(self.ctx.wide, left, right, 3, 2), ft.Container(height=20)]

    def _databases_card(self, counts: dict[str, int]) -> ft.Container:
        rows: list[ft.Control] = []
        for region in sources.REGIONS:
            rows.append(ft.Text(region, size=12, weight=ft.FontWeight.W_600, color=ft.Colors.ON_SURFACE_VARIANT))
            for s in (s for s in sources.SOURCES if s.region == region):
                n = counts.get(s.label, 0)
                if s.downloadable:
                    btn = ft.OutlinedButton("Update" if n else "Download & import",
                                            icon=ft.Icons.REFRESH if n else ft.Icons.DOWNLOAD,
                                            on_click=lambda e, s=s: self._import_source(s.key))
                else:
                    btn = ft.OutlinedButton("Import file ...", icon=ft.Icons.UPLOAD_FILE,
                                            on_click=lambda e, s=s: self._import_manual(s.key))
                rows.append(ft.Container(ft.Row([
                    ft.Icon(ft.Icons.CHECK_CIRCLE if n else ft.Icons.RADIO_BUTTON_UNCHECKED, size=18,
                            color=ft.Colors.GREEN_600 if n else ft.Colors.ON_SURFACE_VARIANT),
                    ft.Column([
                        ft.Text(f"{s.label}  ·  " + (f"{n:,} foods" if n else "not imported"),
                                weight=ft.FontWeight.W_600),
                        hint(f"{s.country} · {s.edition} · {s.notes}"),
                        hint(f"Licence: {s.license}. Source: {s.attribution}"),
                        *([hint(s.manual)] if s.manual and not n else []),
                    ], spacing=2, expand=True),
                    btn,
                ], vertical_alignment=ft.CrossAxisAlignment.START), padding=ft.Padding.only(left=4, bottom=8)))
        pref = ft.Dropdown(label="Preferred source (ranked first in search)", dense=True, expand=True,
                           value=self.ctx.settings.get("preferred_source") or "",
                           options=[ft.DropdownOption(key="", text="No preference")] +
                                   [ft.DropdownOption(key=s.label, text=s.label) for s in sources.SOURCES
                                    if counts.get(s.label)],
                           on_select=lambda e: self.ctx.db.set_setting("preferred_source", e.control.value or ""))
        return card(section_title("Official food databases", ft.Icons.VERIFIED),
                    hint("Government and university food-composition tables. Values are per 100 g of edible food."),
                    ft.Row([pref]), *rows)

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
        return card(section_title("My foods from labels", ft.Icons.RECEIPT_LONG, ft.FilledButton(
            "New from label", icon=ft.Icons.ADD, on_click=lambda e: LabelFoodDialog(self.ctx, self._saved).open())),
            *(rows or [hint("For packaged products that aren't in a database: copy the nutrition table from the "
                            "package. Shown as 'user-entered' everywhere.")]))

    def _data_card(self) -> ft.Container:
        def btn(text, icon, handler):
            return ft.OutlinedButton(text, icon=icon, on_click=handler)
        return card(
            section_title("Import / export / backup", ft.Icons.BACKUP),
            ft.Row([btn("Import foods (CSV/JSON)", ft.Icons.UPLOAD_FILE, self._import_foods)], wrap=True),
            ft.Row([btn("Foods CSV", ft.Icons.DOWNLOAD, lambda e: self._export_foods(e, "csv")),
                    btn("Foods JSON", ft.Icons.DOWNLOAD, lambda e: self._export_foods(e, "json")),
                    btn("Log CSV", ft.Icons.DOWNLOAD, lambda e: self._export_log(e, "csv")),
                    btn("Log JSON", ft.Icons.DOWNLOAD, lambda e: self._export_log(e, "json"))], wrap=True),
            ft.Row([btn("Back up everything", ft.Icons.BACKUP, self._backup),
                    btn("Restore backup", ft.Icons.RESTORE, self._restore)], wrap=True),
            hint("A backup (.zip) contains foods, log, goals, journal and photos - not your API key."),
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

        def progress(msg: str) -> None:
            self.status.value = msg
            self.ctx.page.update()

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
        path = await self._pick("Choose a foods file", ["csv", "json"])
        if path and (n := await self._run("Importing foods ...", data_io.import_foods, self.ctx.db, path)) is not _FAIL:
            self.ctx.toast(f"Imported {n:,} foods")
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
