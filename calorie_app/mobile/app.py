"""Phone app shell: 5 bottom tabs (Today, Food, Fitness, Progress, More); every other page opens full
screen on top with a back arrow, and the phone's back button closes it."""

from __future__ import annotations

import asyncio
import os
import sqlite3

import flet as ft

from ..config import APP_VERSION, DB_PATH
from ..db import Database, bootstrap_from_seed
from ..ui.app import download_missing_sources
from ..ui.common import AppContext, apply_theme
from . import kit, notify
from .views import PhonePicker

TABS = [("Today", ft.Icons.HOME_OUTLINED, ft.Icons.HOME),
        ("Lifting", ft.Icons.FITNESS_CENTER_OUTLINED, ft.Icons.FITNESS_CENTER),
        ("Cardio", ft.Icons.DIRECTIONS_RUN_OUTLINED, ft.Icons.DIRECTIONS_RUN),
        ("Progress", ft.Icons.INSIGHTS_OUTLINED, ft.Icons.INSIGHTS), ("More", ft.Icons.MORE_HORIZ, ft.Icons.MORE_HORIZ)]


def show(page: ft.Page, control: ft.Control) -> None:
    """Replace the root screen, keeping it clear of the status bar and camera cut-out."""
    page.controls.clear()
    page.add(ft.SafeArea(control, expand=True))


class PhoneShell:
    def __init__(self, page: ft.Page, ctx: AppContext):
        self.page, self.ctx = page, ctx
        self.index = 0
        self.tabs: list = [None] * len(TABS)
        self.stack: list = []           # screens pushed on top (each in its own ft.View)
        self.views: list = []           # kept for download_missing_sources (desktop Foods tab hook)
        ctx.phone = self                # screens reach the shell through the context

    # ---- tabs ------------------------------------------------------------------------------
    def tab(self, index: int):
        if self.tabs[index] is None:
            if index == 0:
                from .today import TodayScreen
                self.tabs[0] = TodayScreen(self.ctx)
            elif index == 1:
                from .fitness import FitnessScreen
                self.tabs[1] = FitnessScreen(self.ctx)
            elif index == 2:
                from .cardio import CardioScreen
                self.tabs[2] = CardioScreen(self.ctx)
            elif index == 3:
                from .progress import ProgressScreen
                self.tabs[3] = ProgressScreen(self.ctx)
            else:
                from .more import MoreScreen
                self.tabs[4] = MoreScreen(self.ctx)
        return self.tabs[index]

    def select(self, index: int) -> None:
        self.index = index
        self.tab(index).refresh()
        self.build()
        self.page.update()

    def build(self) -> None:
        self.page.navigation_bar = ft.NavigationBar(
            selected_index=self.index, label_behavior=ft.NavigationBarLabelBehavior.ALWAYS_SHOW,
            destinations=[ft.NavigationBarDestination(icon=i, selected_icon=s, label=l) for l, i, s in TABS],
            on_change=lambda e: self.select(e.control.selected_index))
        show(self.page, self.tab(self.index).control)

    def refresh_all(self) -> None:
        for t in self.tabs:
            if t is not None:
                t.refresh()
        for s in self.stack:
            if hasattr(s, "refresh_on_data"):
                s.refresh_on_data()

    def open_day(self, d) -> None:
        """From Progress' calendar: show that day on Today."""
        self.close_all()
        self.tab(0).go_to(d)
        self.select(0)

    # ---- pages on top --------------------------------------------------------------------------
    def push(self, screen) -> None:
        self.stack.append(screen)
        view = ft.View(route=f"/p{len(self.stack)}", controls=[ft.SafeArea(screen.control, expand=True)],
                       padding=0, spacing=0, can_pop=True)
        screen.view = view
        self.page.views.append(view)
        self.page.update()

    def push_page(self, title: str, control: ft.Control, sub: str | None = None, scroll: bool = False) -> None:
        """Open a desktop-era page (journal, goals, ...) full screen with a back arrow. scroll=True for a
        control that doesn't scroll by itself."""
        self.push(_Wrapped(self, title, control, sub, scroll))

    def pop(self, e=None) -> None:
        if not self.stack:
            return
        screen = self.stack.pop()
        if getattr(screen, "view", None) in self.page.views:
            self.page.views.remove(screen.view)
        self.tab(self.index).refresh()
        self.page.update()

    def close_all(self) -> None:
        while self.stack:
            screen = self.stack.pop()
            if getattr(screen, "view", None) in self.page.views:
                self.page.views.remove(screen.view)

    def on_view_pop(self, e) -> None:   # the phone's back button / gesture
        self.pop()

    def rerun_setup(self) -> None:
        from .views import phone_onboarding
        self.close_all()
        self.page.navigation_bar = None
        show(self.page, phone_onboarding(self.ctx, self.after_setup).control)
        self.page.update()

    def after_setup(self) -> None:
        self.tabs = [None] * len(TABS)
        self.index = 0
        self.build()
        self.page.update()


class _Wrapped:
    def __init__(self, shell: PhoneShell, title: str, control: ft.Control, sub: str | None, scroll: bool):
        frame = kit.Frame()
        frame.show(kit.screen(kit.header(title, sub=sub, on_back=shell.pop), [control], scroll=scroll))
        self.control = frame.control


async def main(page: ft.Page) -> None:
    page.title = "Sablja Fitness App"
    page.padding = 0
    page.spacing = 0

    bootstrapped = await asyncio.to_thread(bootstrap_from_seed, DB_PATH)
    try:
        db = Database()
    except sqlite3.DatabaseError:
        if not bootstrapped:
            raise
        DB_PATH.unlink(missing_ok=True)
        bootstrapped = False
        db = Database()
    settings = db.get_settings()
    apply_theme(page, settings.get("theme", "light"))
    picker = ft.FilePicker()
    page.services.append(picker)
    ctx = AppContext(page, db, PhonePicker(picker))
    shell = PhoneShell(page, ctx)
    ctx.on_theme_changed = lambda: shell.build() if page.navigation_bar else None
    page.on_view_pop = shell.on_view_pop

    def brightness_changed(e) -> None:
        if page.navigation_bar:
            shell.build()
            page.update()
    page.on_platform_brightness_change = brightness_changed
    ctx.on_data_changed(shell.refresh_all)

    seeded_now = False
    if bootstrapped and db.food_count() > 0:
        db.set_setting("seed_synced_version", APP_VERSION)
        seeded_now = True
    elif db.food_count() == 0:
        status = ft.Text("Setting up your food database (first start only) ...", text_align=ft.TextAlign.CENTER)
        show(page, ft.Column([ft.ProgressRing(), status], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                             alignment=ft.MainAxisAlignment.CENTER, expand=True))
        page.update()
        loop = asyncio.get_running_loop()

        def progress(msg: str) -> None:
            def apply() -> None:
                status.value = msg
                page.update()
            loop.call_soon_threadsafe(apply)

        try:
            from .. import sources
            await asyncio.to_thread(sources.ensure_seeded, db, progress)
            if db.food_count() > 0:
                db.set_setting("seed_synced_version", APP_VERSION)
                seeded_now = True
        except Exception as err:
            ctx.toast(f"Couldn't set up the food databases ({err}). They will be retried from More > Food databases.",
                      error=True)
        page.controls.clear()

    if not seeded_now and settings.get("seed_synced_version") != APP_VERSION:
        try:
            from .. import sources
            await asyncio.to_thread(sources.purge_removed_sources, db)
            added = await asyncio.to_thread(sources.sync_seed, db)
            db.set_setting("seed_synced_version", APP_VERSION)
            if added:
                ctx.toast(f"Added {len(added)} new food database(s): {', '.join(added)}")
        except Exception as err:
            ctx.toast(f"Couldn't add the new food databases ({err}). Your data is fine.", error=True)
    page.run_task(download_missing_sources, ctx, shell, 3)
    page.run_task(notify.sync, ctx)   # reminders from a restored backup, or changed while permission was off
    if settings.get("onboarded") != "1":
        from .views import phone_onboarding
        show(page, phone_onboarding(ctx, shell.after_setup).control)
        page.update()
        return

    ctx.current_targets()
    start = os.environ.get("SABLJA_START_VIEW", "")  # dev/screenshots, e.g. "Progress"
    names = [n for n, _, _ in TABS]
    shell.index = names.index(start) if start in names else 0
    shell.build()
    page.update()
    if not start:
        from .more import check_updates
        await asyncio.sleep(4)
        await check_updates(ctx)   # silent, at most once a day
