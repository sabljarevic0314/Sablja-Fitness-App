"""More on the PC: the phone's More plus what only the Windows app has (window mode, updates, autostart,
Windows notifications). Files are saved with Windows' own save dialog (desktop FoodsView)."""

from __future__ import annotations

import flet as ft

from ..config import APP_VERSION, DONATE_URL
from ..mobile import kit
from ..mobile.more import MoreScreen
from .shell import WINDOW_MODES


class DesktopMoreScreen(MoreScreen):
    def _desktop_foods(self):
        from ..ui.foods import FoodsView
        return FoodsView(self.ctx)

    def refresh(self) -> None:
        s = self.ctx.settings
        shell = self.ctx.phone
        run = self.ctx.page.run_task
        food = kit.list_card([
            kit.row("My foods, recipes & databases", "Your own foods and recipes, official tables on/off, "
                    "import CSV / Excel / JSON", on_click=self._open_foods)], "Food")
        data = kit.list_card([
            kit.row("Back up everything", "Save a .zip anywhere on your PC or cloud drive",
                    on_click=lambda e: run(self._desktop_foods()._backup, e)),
            kit.row("Restore a backup", "Also brings over your data from the phone app",
                    on_click=lambda e: run(self._desktop_foods()._restore, e)),
            kit.row("Export food log", "CSV file",
                    on_click=lambda e: run(self._desktop_foods()._export_log, e, "csv"))], "Your data")
        on_top = ft.Switch(value=s.get("always_on_top") == "1", on_change=lambda e: shell.set_on_top(e.control.value))
        app = kit.list_card([
            kit.row("Theme", trailing=kit.segmented([("light", "Light"), ("dark", "Night"), ("system", "Auto")],
                                                    s.get("theme", "light"), self._theme)),
            kit.row("Units", trailing=kit.segmented([("metric", "Metric"), ("imperial", "Imperial")],
                                                    s.get("units", "metric"), self._units)),
            kit.row("Window", trailing=kit.segmented([(k, short) for k, short, _, _ in WINDOW_MODES],
                                                     s.get("window_mode", "normal"), self._window)),
            kit.row("Always on top", "Keep the window above other windows", trailing=on_top),
        ], "App")
        helpc = kit.list_card([
            kit.row("Updates, start with Windows, report a bug", "Check for updates, autostart, test a notification, "
                    "open a GitHub issue", on_click=self._open_settings_page),
            kit.row("About & licences", "Version, data sources, where your data is",
                    on_click=lambda e: self._open_settings("about"))], "Windows & help")
        support = ft.Row([ft.FilledButton("Support the app on Ko-fi", icon=ft.Icons.FAVORITE, url=DONATE_URL,
                                          height=44,
                                          style=ft.ButtonStyle(bgcolor=ft.Colors.PINK_600, color=ft.Colors.WHITE,
                                                               icon_color=ft.Colors.WHITE,
                                                               shape=ft.RoundedRectangleBorder(radius=22)))])
        version = ft.Container(kit.muted(f"Sablja Fitness App {APP_VERSION} · free, no ads, no account", kit.TINY),
                               alignment=ft.Alignment.CENTER)
        body = [self._goal_card(), food, data, app, helpc, support, version, ft.Container(height=8)]
        self.frame.show(kit.screen(kit.header("More"), body, side=[app, helpc, support, version]))

    def _window(self, mode: str) -> None:
        self.ctx.phone.apply_window_mode(mode)
        self.refresh()
        self.ctx.page.update()

    def _open_foods(self, e=None) -> None:
        view = self._desktop_foods()
        self.ctx.phone.push_page("Foods & data", view.control)
        self.ctx.phone.stack[-1].foods_view = view

    def _open_settings_page(self, e=None) -> None:
        self.ctx.phone.push_page("Windows & help", pc_settings(self.ctx).control)


def pc_settings(ctx):
    """The desktop Settings page without what More and Progress already have (theme, support, reset)."""
    from ..ui.common import columns
    from ..ui.settings import SettingsView

    class PcSettings(SettingsView):
        def refresh(self) -> None:
            from .. import updates
            left = [self._reminders_card()] + ([] if updates.is_store_package() else [self._updates_card()])
            self.body.controls = [columns(self.ctx.wide, left, [self._report_card(), self._about_card()], 1, 1),
                                  ft.Container(height=20)]
    return PcSettings(ctx, ctx.phone.rerun_setup)


class InsightsTab:
    """Insights as a main-menu section (the desktop InsightsView under a normal header)."""

    def __init__(self, ctx):
        from ..ui.insights import InsightsView
        self.view = InsightsView(ctx)
        self.frame = kit.Frame()
        self.control = self.frame.control
        self.refresh()

    def refresh(self) -> None:
        self.view.refresh()
        self.frame.show(kit.screen(kit.header("Insights"), [self.view.control], scroll=False))
