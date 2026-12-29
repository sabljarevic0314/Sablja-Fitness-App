"""Windows app start-up: database bootstrap and seeding, first-run setup, background downloads, reminders.
The window itself is calorie_app/desktop/shell.py (the phone app's screens, laid out for a PC)."""

from __future__ import annotations

import asyncio
import os
import sqlite3

import flet as ft

from ..config import APP_VERSION, DB_PATH, PROJECT_ROOT
from ..db import Database, bootstrap_from_seed
from .common import AppContext, apply_theme

async def download_missing_sources(ctx: AppContext, shell, delay: float = 0) -> None:
    """Fetch every downloadable official database that isn't imported yet (each ~1-6 MB), one by one."""
    if os.environ.get("SABLJA_NO_AUTO_DOWNLOAD"):
        return
    if delay > 0:
        await asyncio.sleep(delay)
    from .. import sources
    have = dict(await asyncio.to_thread(ctx.db.foods_by_source))
    missing = [s for s in sources.SOURCES if s.downloadable and not have.get(s.label)]
    if not missing:
        return
    failed: list[str] = []

    def refresh_foods():
        if hasattr(shell, "refresh_foods"):
            shell.refresh_foods()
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
    await asyncio.sleep(5)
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
    apply_theme(page, settings.get("theme", "light"))  # light / dark (night) / system
    file_picker = ft.FilePicker()
    page.services.append(file_picker)
    ctx = AppContext(page, db, file_picker)
    from ..desktop.shell import DesktopShell
    shell = DesktopShell(page, ctx)
    ready = []   # set once the window shows the app (not the setup wizard)
    ctx.on_theme_changed = lambda: shell.build() if ready else None

    def brightness_changed(e) -> None:  # 'Auto' theme: redraw, and keep the Windows title bar right
        if ready:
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
    seeded_now = False
    if bootstrapped and db.food_count() > 0:
        db.set_setting("seed_synced_version", APP_VERSION)
        seeded_now = True
    elif db.food_count() == 0:
        status = ft.Text("Setting up your food database: ~48,000 foods from official government tables, "
                         "copied from the installer (first start only, a few seconds) ...",
                         text_align=ft.TextAlign.CENTER)
        page.add(shell.framed(ft.Column([ft.ProgressRing(), status], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                        alignment=ft.MainAxisAlignment.CENTER, expand=True)))
        page.update()
        await shell.show_window()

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
        except Exception as err:  # offline etc. - the app still works, user can import later
            ctx.toast(f"Couldn't set up the food databases ({err}). They will be retried from the Foods tab.", error=True)
        page.controls.clear()

    page.run_task(reminder_loop, ctx)
    if not seeded_now and settings.get("seed_synced_version") != APP_VERSION:
        try:  # housekeeping must never stop the app from opening
            from .. import sources
            await asyncio.to_thread(sources.purge_removed_sources, db)  # FAO tables of older versions (non-commercial)
            added = await asyncio.to_thread(sources.sync_seed, db)  # databases new in this version, from the installer
            db.set_setting("seed_synced_version", APP_VERSION)
            if added:
                ctx.toast(f"Added {len(added)} new food database(s): {', '.join(added)}")
        except Exception as err:
            ctx.toast(f"Couldn't add the new food databases ({err}). Your data is fine.", error=True)
    page.run_task(download_missing_sources, ctx, shell, 3)  # anything not in the seed, in the background
    def after_setup() -> None:
        ready.append(True)
        DesktopShell.after_setup(shell)
    shell.after_setup = after_setup
    if settings.get("onboarded") != "1":
        from .onboarding import OnboardingView
        page.add(shell.framed(OnboardingView(ctx, shell.after_setup).control))
        page.update()
        await shell.show_window()
        return

    ctx.current_targets()
    ready.append(True)
    start = os.environ.get("SABLJA_START_VIEW", "")  # dev/screenshots: "Lifting", "Lifting:bench_press", "Settings"
    name, _, ex_key = start.partition(":")
    from ..desktop.shell import TABS
    names = [n for n, _, _ in TABS]
    shell.index = names.index(name) if name in names else 0
    shell.build()
    page.update()
    await shell.show_window()
    if name == "Settings":
        shell.tab(names.index("More"))._open_settings_page()
    elif ex_key:  # e.g. Lifting:bench_press opens that exercise
        from ..lifting import BY_KEY
        from ..mobile.exercise_screen import ExerciseScreen
        shell.push(ExerciseScreen(ctx, BY_KEY[ex_key]))
    from .. import updates
    if not start and not updates.is_store_package():
        async def _check_updates_later() -> None:
            await asyncio.sleep(4)
            from .settings import SettingsView
            await SettingsView(ctx, shell.rerun_setup).check_updates()
        page.run_task(_check_updates_later)  # silent, at most once a day
