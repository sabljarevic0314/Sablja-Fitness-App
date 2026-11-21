"""Food table import with column mapping + live preview."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Callable

import flet as ft

from .. import food_import as fi
from .common import AppContext, hint

NONE = "__none__"


class ImportDialog:
    def __init__(self, ctx: AppContext, path: Path, on_done: Callable[[int, str], None]):
        self.ctx, self.path, self.on_done = ctx, Path(path), on_done
        self.headers, self.rows = fi.read_table(self.path)
        guess = fi.guess_mapping(self.headers)
        self.name = ft.TextField(label="Save as database", value=fi.default_source_name(self.path), dense=True,
                                 helper="Shown as the source of these foods; you can switch it off later.")
        self.per = ft.Dropdown(label="Values in the file are per", value="100g", dense=True, width=230,
                               options=[ft.DropdownOption("100g", "100 g / 100 ml"),
                                        ft.DropdownOption("serving", "serving (uses the serving column)")],
                               on_select=self._changed)
        unit = fi.header_unit(guess.get("sodium") or "") or "mg"
        self.sodium_unit = ft.Dropdown(label="Sodium column unit", dense=True, width=170,
                                       value=unit if unit in fi.UNIT_FACTORS_TO_MG else "mg",
                                       options=[ft.DropdownOption(u, u) for u in ("mg", "g", "µg")],
                                       on_select=self._changed)
        options = [ft.DropdownOption(NONE, "- not in file -")] + [ft.DropdownOption(h, h) for h in self.headers]
        self.pickers: dict[str, ft.Dropdown] = {}
        for f in fi.FIELDS:
            self.pickers[f.key] = ft.Dropdown(label=f.label + (" *" if f.required else ""), options=options,
                                              value=guess.get(f.key) or NONE, dense=True, width=260,
                                              on_select=self._changed)
        self.summary = ft.Text(weight=ft.FontWeight.W_600)
        self.preview = ft.Column(spacing=2)
        self.problems = ft.Column(spacing=0)
        self.import_btn = ft.FilledButton("Import", icon=ft.Icons.UPLOAD, on_click=self._import)
        self.progress = ft.ProgressBar(visible=False)
        self._recompute()

    def mapping(self) -> dict[str, str | None]:
        return {k: (None if d.value in (None, NONE) else d.value) for k, d in self.pickers.items()}

    def options(self) -> fi.Options:
        return fi.Options(per=self.per.value or "100g", sodium_unit=self.sodium_unit.value or "mg")

    def _recompute(self) -> None:
        m = self.mapping()
        missing = [fi.FIELD_BY_KEY[k].label for k in ("name", "protein", "carbs", "fat") if not m.get(k)]
        if not m.get("kcal") and not m.get("kj"):
            missing.append("Energy (kcal or kJ) - or all three macros")
        self.records, problems = fi.convert(self.rows, m, self.options()) if m.get("name") else ([], [])
        ok = bool(self.records) and not [x for x in missing if not x.startswith("Energy")]
        self.summary.value = (f"{len(self.records):,} of {len(self.rows):,} rows ready to import"
                              + (f" · {len(problems):,} skipped" if problems else "")
                              + (f" · Missing: {', '.join(missing)}" if missing else ""))
        self.summary.color = ft.Colors.ERROR if not ok else None
        self.import_btn.disabled = not ok

        def cell(v, w, bold=False):
            return ft.Container(ft.Text(v, size=12, max_lines=1, weight=ft.FontWeight.W_600 if bold else None),
                                width=w)
        head = ft.Row([cell("Food", 240, True), cell("kcal", 60, True), cell("Protein", 64, True),
                       cell("Carbs", 60, True), cell("Fat", 60, True), cell("Sodium mg", 80, True)], spacing=6)
        rows = []
        for r in self.records[:6]:
            def f(v, d=1):
                return "-" if v is None else f"{v:.{d}f}"
            name = r["name"] + (f" ({r['brand']})" if r.get("brand") else "")
            rows.append(ft.Row([cell(name, 240), cell(f(r["kcal"], 0), 60), cell(f(r["protein"]), 64),
                                cell(f(r["carbs"]), 60), cell(f(r["fat"]), 60), cell(f(r["sodium"], 0), 80)],
                               spacing=6))
        self.preview.controls = [head, *rows] if rows else [hint("Map at least the name column to see a preview.")]
        self.problems.controls = [hint(p) for p in problems[:5]] + \
            ([hint(f"... and {len(problems) - 5:,} more")] if len(problems) > 5 else [])

    def _changed(self, e=None) -> None:
        self._recompute()
        self.ctx.page.update()

    def open(self) -> None:
        if not self.headers:
            self.ctx.toast("That file has no rows to import.", error=True)
            return
        wide = self.ctx.wide
        content = ft.Column([
            ft.Text(f"{self.path.name} · {len(self.rows):,} rows · {len(self.headers)} columns", size=12,
                    color=ft.Colors.ON_SURFACE_VARIANT),
            self.name,
            ft.Row([self.per, self.sodium_unit], wrap=True, spacing=10, run_spacing=10),
            ft.Text("Match the columns (guessed automatically - check them):", weight=ft.FontWeight.W_500),
            ft.Row(list(self.pickers.values()), wrap=True, spacing=10, run_spacing=10),
            hint("Energy: give kcal or kJ (kJ is converted). Without energy, kcal is calculated only when protein, "
                 "carbs and fat are all present. Salt is converted to sodium (1 g salt = 400 mg sodium). "
                 "Rows with impossible values (e.g. > 950 kcal per 100 g) are skipped."),
            ft.Divider(height=8),
            self.summary,
            ft.Container(ft.Column([self.preview], scroll=ft.ScrollMode.AUTO), padding=8, border_radius=8,
                         border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT)),
            self.problems,
            self.progress,
        ], spacing=10, tight=True, scroll=ft.ScrollMode.AUTO)
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Import foods"),
            content=ft.Container(content, width=840 if wide else 420, height=640 if wide else 560),
            actions=[ft.TextButton("Cancel", on_click=lambda e: self.ctx.page.pop_dialog()), self.import_btn]))

    async def _import(self, e) -> None:
        label = (self.name.value or "").strip() or fi.default_source_name(self.path)
        self.import_btn.disabled, self.progress.visible = True, True
        self.ctx.page.update()
        try:
            n = await asyncio.to_thread(fi.import_records, self.ctx.db, self.records, label, lambda m: None)
        except Exception as err:
            self.ctx.toast(f"Import failed: {err}", error=True)
            self.import_btn.disabled, self.progress.visible = False, False
            self.ctx.page.update()
            return
        self.ctx.page.pop_dialog()
        label = label if label.startswith(fi.IMPORT_PREFIX) else fi.IMPORT_PREFIX + label
        self.on_done(n, label)
