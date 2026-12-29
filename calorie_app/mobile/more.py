"""More: your goal, foods & data, theme and units, help, support."""

from __future__ import annotations

import asyncio
import time

import flet as ft

from ..config import APP_VERSION, DONATE_URL
from ..ui.common import AppContext
from ..units import LB_PER_KG
from . import kit


async def check_updates(ctx: AppContext, manual: bool = False) -> None:
    """Phone: ask GitHub for a newer version (by itself at most once a day). The browser downloads the APK, Android installs it."""
    from .. import updates
    from .views import open_url
    db, page = ctx.db, ctx.page
    s = db.get_settings()
    if not manual and (s.get("update_auto", "1") != "1" or time.time() - float(s.get("update_checked") or 0) < 86400):
        return
    try:
        info = await asyncio.to_thread(updates.fetch_latest_release)
    except Exception:
        if manual:
            ctx.toast("Couldn't reach GitHub. Check your internet connection.", error=True)
        return
    db.set_setting("update_checked", str(time.time()))
    tag = info["tag"]
    if not updates.is_newer(tag) or not info["apk"]:
        if manual:
            ctx.toast(f"You have the newest version ({APP_VERSION}).")
        return
    if not manual and s.get("update_skip") == tag:
        return

    def later(e):
        db.set_setting("update_skip", tag)
        page.pop_dialog()

    def get(e):
        page.pop_dialog()
        open_url(page, info["apk"])
    page.show_dialog(ft.AlertDialog(
        title=ft.Text(f"Version {tag.lstrip('vV')} is available"),
        content=ft.Column([
            kit.muted(f"You have {APP_VERSION}."),
            ft.Container(ft.Column([ft.Markdown(info["notes"] or "See the release page for what changed.")],
                                   scroll=ft.ScrollMode.AUTO), height=220),
            kit.muted("Your browser downloads it; open the file to install it over this one. Your data stays.")],
            tight=True, spacing=8),
        actions=[ft.TextButton("Later", on_click=later), ft.FilledButton("Download", icon=ft.Icons.DOWNLOAD, on_click=get)]))
    page.update()


class MoreScreen:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def _foods(self, part: str = "data"):
        from .views import PhoneFoodsView
        return PhoneFoodsView(self.ctx, part)

    def refresh(self) -> None:
        s = self.ctx.settings
        body = [self._goal_card(),
                kit.list_card([kit.row("My foods & recipes", "Your own foods and recipes",
                                       on_click=self._open_own),
                               kit.row("Food databases & import", "Official tables on/off, import CSV / Excel / JSON",
                                       on_click=self._open_foods)], "Food"),
                kit.list_card([kit.row("Back up everything", "Save a .zip to your phone or cloud drive",
                                       on_click=lambda e: self.ctx.page.run_task(self._foods()._backup, e)),
                               kit.row("Restore a backup", "Also moves your data over from the PC app",
                                       on_click=lambda e: self.ctx.page.run_task(self._foods()._restore, e)),
                               kit.row("Export food log", "CSV file",
                                       on_click=lambda e: self.ctx.page.run_task(self._foods()._export_log, e, "csv")),
                               ],
                              "Your data"),
                kit.list_card([
                    kit.row("Theme", trailing=kit.segmented([("light", "Light"), ("dark", "Night"), ("system", "Auto")],
                                                            s.get("theme", "light"), self._theme)),
                    kit.row("Units", trailing=kit.segmented([("metric", "Metric"), ("imperial", "Imperial")],
                                                            s.get("units", "metric"), self._units)),
                ], "App"),
                kit.list_card([
                    kit.row("Check for updates", f"You have version {APP_VERSION}",
                            on_click=lambda e: self.ctx.page.run_task(check_updates, self.ctx, True)),
                    kit.row("Check by itself", "Once a day, when the app starts", trailing=ft.Switch(
                        value=s.get("update_auto", "1") == "1",
                        on_change=lambda e: self.ctx.db.set_setting("update_auto", "1" if e.control.value else "0")))], "Updates"),
                kit.list_card([kit.row("Report a bug or idea", "Opens a GitHub issue with your text",
                                       on_click=lambda e: self._open_settings("report")),
                               kit.row("About & licences", "Version, data sources, where your data is",
                                       on_click=lambda e: self._open_settings("about"))], "Help"),
                ft.FilledButton("Support the app on Ko-fi", icon=ft.Icons.FAVORITE, url=DONATE_URL, height=48,
                                width=float("inf"),
                                style=ft.ButtonStyle(bgcolor=ft.Colors.PINK_600, color=ft.Colors.WHITE,
                                                     icon_color=ft.Colors.WHITE,
                                                     shape=ft.RoundedRectangleBorder(radius=24))),
                ft.Container(kit.muted(f"Sablja Fitness {APP_VERSION} · free, no ads, no account", kit.TINY),
                             alignment=ft.Alignment.CENTER),
                ft.Container(height=8)]
        # donate, updates, light or dark: the same three, in this order, in every Sablja app
        tools = [ft.IconButton(ft.Icons.FAVORITE, icon_color="#ff5e5b", tooltip="Donate on Ko-fi", url=DONATE_URL),
                 ft.IconButton(ft.Icons.SYSTEM_UPDATE_ALT, tooltip="Check for updates",
                               on_click=lambda e: self.ctx.page.run_task(check_updates, self.ctx, True)),
                 ft.IconButton(ft.Icons.CONTRAST, tooltip="Light or dark",
                               on_click=lambda e: self._theme("light" if self.ctx.is_dark else "dark"))]
        self.frame.show(kit.screen(kit.header("More", *tools), body))

    def _goal_card(self) -> ft.Container:
        s = self.ctx.settings
        rate = float(s.get("rate_kg_per_week") or 0)
        imperial = (s.get("body_weight_unit") or "kg") != "kg"
        f, u = (LB_PER_KG, "lb") if imperial else (1, "kg")
        goal = f"Lose {abs(rate) * f:.1f} {u} a week" if rate < 0 else \
            f"Gain {rate * f:.1f} {u} a week" if rate > 0 else "Keep my weight"
        kcal = self.ctx.current_targets().kcal
        gw = float(s.get("goal_weight_kg") or 0)
        sub = f"{kcal:,.0f} kcal a day" + (f" · goal weight {gw * f:.0f} {u}" if gw and rate else "")
        return ft.Container(ft.Row([
            ft.Column([kit.text("YOUR GOAL", kit.TINY, ft.FontWeight.W_600, kit.ON_ACCENT),
                       kit.text(goal, 17, ft.FontWeight.W_700, kit.ON_ACCENT),
                       kit.text(sub, 12, color=kit.ON_ACCENT)], spacing=1, tight=True, expand=True),
            kit.text("Edit", kit.SMALL, ft.FontWeight.W_600, kit.ON_ACCENT),
            ft.Icon(ft.Icons.CHEVRON_RIGHT, color=kit.ON_ACCENT, size=20),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=14, border_radius=16, bgcolor=kit.ACCENT,
            on_click=self._open_goals, ink=True)

    # ---- actions ---------------------------------------------------------------------------
    def _theme(self, mode: str) -> None:
        self.ctx.set_theme(mode)    # rebuilds the shell
        self.refresh()
        self.ctx.page.update()

    def _units(self, units: str) -> None:
        db = self.ctx.db
        db.set_setting("units", units)
        db.set_setting("body_weight_unit", "lb" if units == "imperial" else "kg")
        self.ctx.data_changed()
        self.ctx.page.update()

    def _open_goals(self, e=None) -> None:
        from ..ui.goals import GoalsView
        self.ctx.phone.push_page("Goals & profile", GoalsView(self.ctx, self.ctx.phone.rerun_setup).control)

    def _open_own(self, e=None) -> None:
        self.ctx.phone.push_page("My foods & recipes", self._foods("own").control)

    def _open_foods(self, e=None) -> None:
        self.ctx.phone.push_page("Food databases & data", self._foods().control)

    def _open_settings(self, part: str) -> None:
        if part == "about":
            self.ctx.phone.push(AboutScreen(self.ctx))
            return
        from .views import PhoneSettingsView
        view = PhoneSettingsView(self.ctx, self.ctx.phone.rerun_setup, part)
        self.ctx.phone.push_page("Report a bug or idea", view.control)


def reset_rows(ctx: AppContext) -> list[ft.Control]:
    """'Undo last reset' (when a pre-reset backup exists) and the red 'Reset my progress' (Progress tab)."""
    from ..config import DATA_DIR
    from .views import PhoneFoodsView, PhoneSettingsView
    rows: list[ft.Control] = []
    saved = sorted((DATA_DIR / "backups").glob("before-reset-*.zip"), key=lambda p: p.stat().st_mtime)
    if saved:
        rows.append(kit.row("Undo last reset", f"Restores everything from {saved[-1].stem.replace('before-reset-', '')}",
                            on_click=lambda e: PhoneFoodsView(ctx)._restore_file(saved[-1])))
    red = ft.Colors.ERROR
    rows.append(ft.Container(ft.Row([
        ft.Column([kit.text("Reset my progress", kit.BODY, ft.FontWeight.W_600, red),
                   kit.muted("Deletes log, weigh-ins, journal and workouts - a backup is saved first")],
                  spacing=1, tight=True, expand=True),
        ft.Icon(ft.Icons.DELETE_FOREVER_OUTLINED, color=red)], spacing=12,
        vertical_alignment=ft.CrossAxisAlignment.CENTER),
        padding=ft.Padding.symmetric(horizontal=14, vertical=10), ink=True,
        on_click=lambda e: PhoneSettingsView(ctx, ctx.phone.rerun_setup)._ask_reset()))
    return rows


class AboutScreen:
    """Version, privacy in one line, and every food database with its licence and attribution."""

    def __init__(self, ctx: AppContext):
        from .. import sources
        from ..config import REPO_URL
        self.ctx = ctx
        counts = dict(ctx.db.foods_by_source())
        rows = [kit.row(f"{s.label} · {s.country}", f"{s.license} · {counts.get(s.label, 0):,} foods",
                        on_click=lambda e, s=s: self._source(s)) for s in sources.SOURCES if counts.get(s.label)]
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.frame.show(kit.screen(kit.header("About & licences", on_back=ctx.phone.pop), [
            kit.card(kit.bold(f"Sablja Fitness {APP_VERSION}", kit.HEAD),
                     kit.muted("Free, no ads, no account. " + getattr(
                         ctx.phone, "DATA_NOTE", "Everything you log stays on this phone, inside the app "
                         "- uninstalling deletes it, so keep a backup (More > Back up everything).")),
                     ft.Row([ft.TextButton("Source code & licence", icon=ft.Icons.CODE, url=REPO_URL)])),
            kit.list_card(rows, "Food databases (tap for the full attribution)"),
            kit.muted("Nutrient values come only from official food-composition tables and the foods you enter "
                      "yourself. Exercise figures: CC0 MakeHuman / MPFB base human.", kit.TINY),
            ft.Container(height=8)]))

    def _source(self, s) -> None:
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text(s.label),
            content=ft.Column([kit.text(f"{s.country} · {s.edition}"), kit.bold(s.license, kit.SMALL),
                               kit.text(s.attribution, kit.SMALL)], tight=True, spacing=6),
            actions=[ft.TextButton("Website", url=s.homepage),
                     ft.TextButton("Close", on_click=lambda e: self.ctx.page.pop_dialog())]))
