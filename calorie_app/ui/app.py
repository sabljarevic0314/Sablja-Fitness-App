"""App shell: window modes, adaptive navigation (rail on wide screens, bottom bar on narrow),
first-run setup wizard and data seeding."""

from __future__ import annotations

import asyncio
import os

import flet as ft

from .. import sources
from ..config import PROJECT_ROOT
from ..db import Database
from .calendar_view import CalendarView
from .common import AppContext, apply_theme
from .fitness import FitnessView
from .foods import FoodsView
from .goals import GoalsView
from .insights import InsightsView
from .journal import JournalView
from .onboarding import OnboardingView
from .settings import SettingsView
from .today import TodayView

WINDOW_MODES = [
    ("mini", "Mini (phone size)", ft.Icons.PHONE_ANDROID),
    ("normal", "Normal window", ft.Icons.WEB_ASSET),
    ("borderless", "Borderless", ft.Icons.CROP_FREE),
    ("fullscreen", "Full screen (Esc to exit)", ft.Icons.FULLSCREEN),
]
NAV = [
    ("Today", ft.Icons.TODAY), ("Fitness", ft.Icons.FITNESS_CENTER), ("Calendar", ft.Icons.CALENDAR_MONTH),
    ("Journal", ft.Icons.BOOK),
    ("Insights", ft.Icons.INSIGHTS), ("Goals", ft.Icons.FLAG), ("Foods", ft.Icons.RESTAURANT_MENU),
]


class Shell:
    def __init__(self, page: ft.Page, ctx: AppContext):
        self.page, self.ctx, self.db = page, ctx, ctx.db
        self.index = 0
        self.wide = ctx.wide
        self.views: list = []
        self.title = ft.Text(size=20, weight=ft.FontWeight.BOLD)
        self.content = ft.Container(expand=True)

    # ---- window modes ---------------------------------------------------------------------
    def apply_window_mode(self, mode: str, first: bool = False) -> None:
        w = self.page.window
        w.full_screen = mode == "fullscreen"
        w.title_bar_hidden = mode == "borderless"
        w.title_bar_buttons_hidden = mode == "borderless"
        w.always_on_top = self.db.get_settings().get("always_on_top") == "1"
        if mode == "mini":
            w.maximized = False
            w.width, w.height = 460, 900
        elif mode in ("normal", "borderless") and (first or w.maximized is False):
            w.width, w.height = 1320, 880
        self.db.set_setting("window_mode", mode)
        if not first:
            self.build()
            self.page.update()

    def toggle_on_top(self, e=None) -> None:
        on = self.db.get_settings().get("always_on_top") != "1"
        self.db.set_setting("always_on_top", "1" if on else "0")
        self.page.window.always_on_top = on
        self.build()
        self.page.update()

    def _window_menu(self) -> ft.PopupMenuButton:
        mode = self.db.get_settings().get("window_mode", "normal")
        items = [ft.PopupMenuItem(content=ft.Text(label), icon=icon, checked=mode == key,
                                  on_click=lambda e, key=key: self.apply_window_mode(key))
                 for key, label, icon in WINDOW_MODES]
        items.append(ft.PopupMenuItem())  # divider
        items.append(ft.PopupMenuItem(content=ft.Text("Always on top"), icon=ft.Icons.PUSH_PIN,
                                      checked=self.db.get_settings().get("always_on_top") == "1",
                                      on_click=self.toggle_on_top))
        return ft.PopupMenuButton(icon=ft.Icons.DESKTOP_WINDOWS, tooltip="Window mode", items=items)

    async def _close(self, e) -> None:
        await self.page.window.close()

    def _toggle_max(self, e) -> None:
        self.page.window.maximized = not self.page.window.maximized
        self.page.update()

    def _minimize(self, e) -> None:
        self.page.window.minimized = True
        self.page.update()

    # ---- navigation -----------------------------------------------------------------------
    def create_views(self) -> None:
        self.today = TodayView(self.ctx)
        self.fitness = FitnessView(self.ctx)
        self.calendar = CalendarView(self.ctx, self.open_day, self.open_journal)
        self.journal = JournalView(self.ctx)
        self.insights = InsightsView(self.ctx)
        self.goals = GoalsView(self.ctx, self.rerun_setup)
        self.foods = FoodsView(self.ctx)
        self.settings = SettingsView(self.ctx, self.rerun_setup)  # opened from the gear in the header, not a nav tab
        self.views = [self.today, self.fitness, self.calendar, self.journal, self.insights, self.goals, self.foods, self.settings]

    def refresh_all(self) -> None:
        for v in self.views:
            if v not in (self.goals, self.settings):  # don't wipe unsaved edits in the Goals form
                v.refresh()

    def open_day(self, d) -> None:
        self.today.go_to(d)
        self.select(0)

    def open_journal(self, d) -> None:
        self.journal.go_to(d)
        self.select(self.views.index(self.journal))

    def rerun_setup(self) -> None:
        self.page.navigation_bar = None
        self.page.floating_action_button = None
        self.page.controls.clear()
        self.page.add(OnboardingView(self.ctx, self.after_setup).control)
        self.page.update()

    def after_setup(self) -> None:
        self.create_views()
        self.build()
        self.page.update()

    def select(self, index: int) -> None:
        self.index = index
        self.views[index].refresh()
        self.build()
        self.page.update()

    def build(self) -> None:
        """(Re)build the chrome for the current width / mode and show the selected view."""
        self.wide = self.ctx.wide
        page = self.page
        mode = self.db.get_settings().get("window_mode", "normal")
        self.title.value = NAV[self.index][0] if self.index < len(NAV) else "Settings"
        nav_index = self.index if self.index < len(NAV) else None
        self.content.content = self.views[self.index].control

        dark = self.ctx.is_dark
        chrome = [ft.IconButton(ft.Icons.LIGHT_MODE if dark else ft.Icons.DARK_MODE,
                                tooltip="Day mode" if dark else "Night mode",
                                on_click=lambda e: self.ctx.set_theme("light" if dark else "dark")),
                  self._window_menu(),
                  ft.IconButton(ft.Icons.SETTINGS, tooltip="Settings, updates, report a bug",
                                selected=self.index == len(NAV), on_click=lambda e: self.select(len(NAV)))]
        if not self.wide:  # narrow layout: the sidebar's support button lives in the header instead
            chrome.insert(0, ft.IconButton(ft.Icons.FAVORITE, icon_color=ft.Colors.PINK_400, tooltip="Support the app",
                                           on_click=self.open_support))
        if mode == "borderless":
            chrome += [ft.IconButton(ft.Icons.MINIMIZE, tooltip="Minimize", on_click=self._minimize),
                       ft.IconButton(ft.Icons.CROP_SQUARE, tooltip="Maximize", on_click=self._toggle_max),
                       ft.IconButton(ft.Icons.CLOSE, tooltip="Close", on_click=self._close)]
        header = ft.Row([
            ft.WindowDragArea(ft.Container(ft.Row([
                ft.Image(src=(PROJECT_ROOT / "assets" / "icon.png").read_bytes(), width=28, height=28),
                self.title], spacing=10), padding=ft.Padding.symmetric(vertical=4)), expand=True),
            *chrome,
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER)

        page.controls.clear()
        if self.wide:
            page.navigation_bar = None
            rail = ft.NavigationRail(
                selected_index=nav_index, label_type=ft.NavigationRailLabelType.ALL, min_width=88,
                destinations=[ft.NavigationRailDestination(icon=i, label=l) for l, i in NAV],
                on_change=lambda e: self.select(e.control.selected_index),
                leading=ft.Container(height=8),
            )
            rail.expand = True
            support = ft.Container(
                ft.Column([ft.Icon(ft.Icons.FAVORITE, color=ft.Colors.PINK_400, size=22),
                           ft.Text("Support\nthe app", size=11, text_align=ft.TextAlign.CENTER,
                                   weight=ft.FontWeight.W_500)],
                          spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
                width=88, padding=ft.Padding.symmetric(vertical=10), border_radius=12, ink=True,
                tooltip="Enjoying the app? Support it with a donation", on_click=self.open_support,
                bgcolor=ft.Colors.with_opacity(0.08, ft.Colors.PINK_400))
            side = ft.Column([rail, ft.Container(support, padding=ft.Padding.only(bottom=8))], spacing=4,
                             horizontal_alignment=ft.CrossAxisAlignment.CENTER)
            page.add(ft.Row([side, ft.VerticalDivider(width=1),
                             ft.Column([header, self.content], expand=True, spacing=6)], expand=True))
        else:
            page.navigation_bar = ft.NavigationBar(
                selected_index=nav_index, label_behavior=ft.NavigationBarLabelBehavior.ONLY_SHOW_SELECTED,
                destinations=[ft.NavigationBarDestination(icon=i, label=l) for l, i in NAV],
                on_change=lambda e: self.select(e.control.selected_index))
            page.add(header, self.content)

    def open_support(self, e=None) -> None:
        """Settings page, which opens with the 'Support the app' card (donation buttons) at the top."""
        self.settings.support_first = True
        self.select(len(NAV))

    def on_resize(self, e) -> None:
        if self.views and self.ctx.wide != self.wide:
            self.refresh_all()
            self.build()
            self.page.update()

    def on_key(self, e: ft.KeyboardEvent) -> None:
        if e.key == "Escape" and self.page.window.full_screen:
            self.apply_window_mode("normal")


async def download_missing_sources(ctx: AppContext, shell: "Shell") -> None:
    """Fetch every downloadable official database that isn't imported yet (each ~1-6 MB), one by one."""
    if os.environ.get("SABLJA_NO_AUTO_DOWNLOAD"):
        return
    have = dict(ctx.db.foods_by_source())
    missing = [s for s in sources.SOURCES if s.downloadable and not have.get(s.label)]
    if not missing:
        return
    failed: list[str] = []

    def refresh_foods():
        if shell.views and shell.views[shell.index] is getattr(shell, "foods", None):
            shell.foods.refresh()
        ctx.page.update()

    for i, src in enumerate(missing, 1):
        ctx.import_status = f"Downloading food databases {i}/{len(missing)}: {src.label} ..."
        refresh_foods()
        try:
            await asyncio.to_thread(sources.import_source, ctx.db, src.key, None, lambda m: None)
        except Exception:  # offline / site down: try again next start, the button still works
            failed.append(src.label)
    ctx.import_status = ""
    refresh_foods()
    done = len(missing) - len(failed)
    if done:
        ctx.toast(f"Added {done} food database(s) - {ctx.db.food_count():,} foods available")
    if failed:
        ctx.toast(f"Couldn't download: {', '.join(failed)}. Will retry next start.", error=True)


async def reminder_loop(ctx: AppContext) -> None:
    """Checks the user's reminders every 20 s; shows a Windows notification + an in-app message."""
    from datetime import datetime

    from .. import reminders as rem
    fired: set = set()
    while True:
        try:
            for r in rem.due(ctx.db.reminders(), datetime.now(), fired):
                fired.add((r["id"], datetime.now().date().isoformat()))
                rem.notify(r["title"], f"Reminder for {r['time']}")
                ctx.toast(f"⏰ {r['title']}")
        except Exception:  # never let a reminder problem crash the app
            pass
        await asyncio.sleep(20)


async def main(page: ft.Page) -> None:
    page.title = "Sablja Fitness App"
    page.window.icon = str(PROJECT_ROOT / "assets" / "icon.ico")  # regenerate with tools/make_icon.py
    page.window.min_width, page.window.min_height = 380, 600
    page.padding = ft.Padding.symmetric(horizontal=12, vertical=8)

    db = Database()
    settings = db.get_settings()
    apply_theme(page, settings.get("theme", "light"))  # light / dark (night) / system
    file_picker = ft.FilePicker()
    page.services.append(file_picker)
    ctx = AppContext(page, db, file_picker)
    shell = Shell(page, ctx)
    ctx.on_theme_changed = lambda: shell.build() if shell.views else None

    def brightness_changed(e) -> None:  # 'Auto' theme: keep the header's sun/moon button + title bar right
        if shell.views:
            shell.build()
            page.update()
        ctx.sync_title_bar()
    page.on_platform_brightness_change = brightness_changed

    async def title_bar() -> None:  # the native window appears a moment after start
        for _ in range(40):
            if ctx.sync_title_bar():
                return
            await asyncio.sleep(0.5)
    page.run_task(title_bar)
    shell.apply_window_mode(settings.get("window_mode", "normal"), first=True)
    page.update()
    page.on_resize = shell.on_resize
    page.on_keyboard_event = shell.on_key
    ctx.on_data_changed(shell.refresh_all)

    # ---- first run: load the bundled food databases (download USDA if there is no seed) ---
    if db.food_count() == 0:
        status = ft.Text("Setting up your food database: ~48,000 foods from official government tables, "
                         "copied from the installer (first start only, a few seconds) ...",
                         text_align=ft.TextAlign.CENTER)
        page.add(ft.Column([ft.ProgressRing(), status], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                           alignment=ft.MainAxisAlignment.CENTER, expand=True))
        page.update()

        loop = asyncio.get_running_loop()

        def progress(msg: str) -> None:
            def apply() -> None:
                status.value = msg
                page.update()
            loop.call_soon_threadsafe(apply)

        try:
            await asyncio.to_thread(sources.ensure_seeded, db, progress)
        except Exception as err:  # offline etc. - the app still works, user can import later
            ctx.toast(f"Couldn't set up the food databases ({err}). They will be retried from the Foods tab.", error=True)
        page.controls.clear()

    page.run_task(reminder_loop, ctx)
    try:  # housekeeping must never stop the app from opening
        await asyncio.to_thread(sources.purge_removed_sources, db)  # FAO tables of older versions (non-commercial)
        added = await asyncio.to_thread(sources.sync_seed, db)  # databases new in this version, from the installer
        if added:
            ctx.toast(f"Added {len(added)} new food database(s): {', '.join(added)}")
    except Exception as err:
        ctx.toast(f"Couldn't add the new food databases ({err}). Your data is fine.", error=True)
    page.run_task(download_missing_sources, ctx, shell)  # anything not in the seed, in the background
    if settings.get("onboarded") != "1":
        page.add(OnboardingView(ctx, shell.after_setup).control)
        page.update()
        return

    ctx.current_targets()
    shell.create_views()
    shell.build()
    page.update()
    start = os.environ.get("SABLJA_START_VIEW", "")  # dev/screenshots, e.g. "Fitness:weights" or "Settings"
    if start:
        name, _, sub = start.partition(":")
        names = [n for n, _ in NAV] + ["Settings"]
        if name in names:
            sub, _, ex_key = sub.partition(":")
            if sub and name == "Fitness":
                shell.fitness.tab = sub
            shell.select(names.index(name))
            if ex_key:  # e.g. Fitness:weights:bench_press opens that exercise
                from ..lifting import BY_KEY
                from .lifting import open_exercise
                open_exercise(ctx, BY_KEY[ex_key])
                page.update()
    else:
        page.run_task(shell.settings.check_updates)  # silent, at most once a day
