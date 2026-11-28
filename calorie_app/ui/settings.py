"""Settings: reminders, updates (GitHub releases), bug / feature reports, support (donations), reset, about."""

from __future__ import annotations

import asyncio
import time
import webbrowser

import flet as ft

from .. import data_io
from .. import reminders as rem
from .. import updates
from ..config import APP_VERSION, DATA_DIR, DONATE_LINKS, ITCH_URL
from .common import ACCENT, ON_ACCENT, THEMES, AppContext, card, columns, hint, page_body, section_title


class SettingsView:
    def __init__(self, ctx: AppContext, rerun_setup=None):
        self.ctx = ctx
        self.rerun_setup = rerun_setup  # Shell.rerun_setup - after a reset that includes the profile
        self.db = ctx.db
        self.busy = False
        self.upd_status = hint("")
        self.upd_progress = ft.ProgressBar(visible=False)
        self.kind = ft.Dropdown(label="Type", value=updates.ISSUE_KINDS[0], dense=True, width=220,
                                options=[ft.DropdownOption(k, k) for k in updates.ISSUE_KINDS])
        self.title = ft.TextField(label="Short summary", hint_text="e.g. Calendar shows the wrong colour",
                                  dense=True)
        self.details = ft.TextField(label="What happened? / What would you like?", multiline=True,
                                    min_lines=4, max_lines=10)
        self.report_status = hint("")
        self.body = ft.Column(spacing=12)
        self.control = page_body(self.body, max_width=1200)
        self.refresh()

    # ---- rendering ------------------------------------------------------------------------
    def refresh(self) -> None:
        left = [self._reminders_card(), self._updates_card(), self._report_card()]
        right = [self._appearance_card(), self._support_card(), self._about_card(), self._reset_card()]
        if getattr(self, "support_first", False):  # opened from the sidebar's "Support the app"
            self.support_first = False
            left, right = [self._support_card(), *left], [self._appearance_card(), self._about_card(), self._reset_card()]
        self.body.controls = [columns(self.ctx.wide, left, right, 3, 2), ft.Container(height=20)]

    # ---- appearance ------------------------------------------------------------------------
    def _appearance_card(self) -> ft.Container:
        mode = self.db.get_settings().get("theme", "light")
        seg = ft.SegmentedButton(
            selected=[mode], allow_empty_selection=False,
            segments=[ft.Segment(value=k, label=ft.Text(label), icon=ft.Icon(icon)) for k, label, icon in THEMES],
            on_change=lambda e: self._set_theme(e.control.selected[0]))
        return card(section_title("Appearance", ft.Icons.PALETTE_OUTLINED), ft.Row([seg], wrap=True),
                    hint("Night: dark background with orange highlights. Auto follows your Windows setting. "
                         "The moon / sun button in the header switches too."))

    def _set_theme(self, mode: str) -> None:
        self.ctx.set_theme(mode)
        self.refresh()
        self.ctx.page.update()

    # ---- reminders -------------------------------------------------------------------------
    def _reminders_card(self) -> ft.Container:
        rows = []
        for r in self.db.reminders():
            rows.append(ft.Row([
                ft.Switch(value=bool(r["enabled"]),
                          on_change=lambda e, r=r: self._toggle_reminder(r, e.control.value)),
                ft.Column([ft.Text(r["title"], weight=ft.FontWeight.W_600, size=13),
                           hint(f"{r['time']} · {rem.days_text(r['days'])}")], spacing=0, expand=True),
                ft.IconButton(ft.Icons.EDIT_OUTLINED, tooltip="Edit", on_click=lambda e, r=r: self._edit_reminder(r)),
                ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Delete",
                              on_click=lambda e, r=r: self._delete_reminder(r)),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER))
        installed = rem.installed_exe() is not None and updates.is_installed()
        auto = ft.Switch(label="Start Sablja Fitness App with Windows (so reminders work all day)",
                         value=rem.autostart_enabled(), disabled=not installed,
                         on_change=lambda e: self._autostart(e.control.value))
        return card(
            section_title("Reminders", ft.Icons.NOTIFICATIONS_ACTIVE,
                          ft.FilledButton("Add reminder", icon=ft.Icons.ADD, on_click=lambda e: self._edit_reminder(None))),
            *(rows or [hint("No reminders yet. Add your own - e.g. log breakfast at 8:30, drink water, weigh in, "
                            "workout time.")]),
            auto,
            hint("Reminders appear as Windows notifications while the app is running."
                 + ("" if installed else " Starting with Windows is available in the installed version.")),
            ft.Row([ft.TextButton("Send a test notification", icon=ft.Icons.NOTIFICATIONS,
                                  on_click=self._test_notification)]),
        )

    async def _test_notification(self, e) -> None:
        err = await asyncio.to_thread(rem.notify_checked, "Test notification", "Reminders work!")
        if err:
            self.ctx.toast(f"Notification failed: {err}", error=True)
        else:
            self.ctx.toast("Test notification sent. Don't see it? Check Windows Settings > System > "
                           "Notifications (Sablja Fitness App must be allowed, Do not disturb off).")

    def _toggle_reminder(self, r: dict, on: bool) -> None:
        self.db.save_reminder(r["id"], r["title"], r["time"], r["days"], on)

    def _delete_reminder(self, r: dict) -> None:
        self.db.delete_reminder(r["id"])
        self.refresh()
        self.ctx.page.update()

    def _autostart(self, on: bool) -> None:
        if rem.set_autostart(on):
            self.ctx.toast("The app will start with Windows" if on else "The app won't start with Windows")
        else:
            self.ctx.toast("Only available in the installed version.", error=True)

    def _edit_reminder(self, r: dict | None) -> None:
        title = ft.TextField(label="Reminder text", value=r["title"] if r else "", autofocus=True)
        time_f = ft.TextField(label="Time (HH:MM)", value=r["time"] if r else "08:00", width=140)
        days = set(r["days"] if r else "0123456")
        chips = ft.Row(wrap=True, spacing=6)
        error = ft.Text(color=ft.Colors.ERROR, size=12)

        def draw_chips():
            chips.controls = [ft.Container(
                ft.Text(name, size=12, color=ON_ACCENT if str(i) in days else None),
                padding=ft.Padding.symmetric(horizontal=10, vertical=6), border_radius=14, ink=True,
                bgcolor=ACCENT if str(i) in days else ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE),
                on_click=lambda e, i=i: flip(i)) for i, name in enumerate(rem.DAY_NAMES)]

        def flip(i):
            days.symmetric_difference_update({str(i)})
            draw_chips()
            self.ctx.page.update()

        def preset(t, tm, d):
            title.value, time_f.value = t, tm
            days.clear()
            days.update(d)
            draw_chips()
            self.ctx.page.update()

        def save(e):
            tm = rem.valid_time(time_f.value)
            if not (title.value or "").strip() or not tm or not days:
                error.value = "Enter a text, a valid time (e.g. 08:30) and at least one day."
                self.ctx.page.update()
                return
            self.db.save_reminder(r["id"] if r else None, title.value.strip(), tm, "".join(sorted(days)),
                                  bool(r["enabled"]) if r else True)
            self.ctx.page.pop_dialog()
            self.refresh()
            self.ctx.page.update()

        draw_chips()
        presets = [] if r else [ft.Text("Quick presets", size=12, weight=ft.FontWeight.W_500),
                                ft.Row([ft.OutlinedButton(t, on_click=lambda e, t=t, tm=tm, d=d: preset(t, tm, d))
                                        for t, tm, d in rem.PRESETS], wrap=True, spacing=6, run_spacing=6)]
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Edit reminder" if r else "New reminder"),
            content=ft.Column([*presets, title, time_f, ft.Text("Days", size=12), chips, error],
                              tight=True, width=440, spacing=10),
            actions=[ft.TextButton("Cancel", on_click=lambda e: self.ctx.page.pop_dialog()),
                     ft.FilledButton("Save", on_click=save)]))

    def _updates_card(self) -> ft.Container:
        auto = ft.Switch(label="Check for updates automatically on start (once a day)",
                         value=self.db.get_settings().get("update_auto", "1") == "1",
                         on_change=lambda e: self.db.set_setting("update_auto", "1" if e.control.value else "0"))
        return card(
            section_title("Updates", ft.Icons.SYSTEM_UPDATE),
            ft.Row([ft.Text(f"Installed version: {APP_VERSION}", weight=ft.FontWeight.W_600),
                    ft.FilledButton("Check for updates", icon=ft.Icons.REFRESH,
                                    on_click=lambda e: self.ctx.page.run_task(self.check_updates, True)),
                    ft.OutlinedButton("itch.io page", icon=ft.Icons.OPEN_IN_NEW,
                                      on_click=lambda e: _open(ITCH_URL))],
                   wrap=True, spacing=10, run_spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.upd_progress, self.upd_status, auto,
            hint("Checks whether a newer version is out and opens the itch.io page to download it. "
                 f"Your food log, goals and photos stay safe in {DATA_DIR} across updates."),
        )

    def _report_card(self) -> ft.Container:
        return card(
            section_title("Report a bug / request a feature", ft.Icons.BUG_REPORT),
            self.kind, self.title, self.details,
            ft.Row([ft.FilledButton("Copy report & open itch.io", icon=ft.Icons.OPEN_IN_NEW, on_click=self._report),
                    self.report_status], wrap=True, spacing=10,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            hint("Copies your report and technical details (app version, Windows version, imported food "
                 "databases - never your food log, weight or photos) to the clipboard and opens the itch.io "
                 "page where you can paste it in the comments."),
            ft.ExpansionTile(title=ft.Text("Show the technical details", size=12),
                             controls=[ft.Text(updates.diagnostics(self.db), size=11, selectable=True)]),
        )

    def _support_card(self) -> ft.Container:
        links = [(label, url) for label, url in DONATE_LINKS if url]
        buttons = [ft.FilledButton(f"Support on {label}", icon=ft.Icons.FAVORITE, url=url,
                                   style=ft.ButtonStyle(bgcolor=ft.Colors.PINK_400, color=ft.Colors.WHITE))
                   for label, url in links]
        return card(
            section_title("Support the app", ft.Icons.VOLUNTEER_ACTIVISM),
            ft.Text("Sablja Fitness App has no ads, no subscription and never sells your data. If it helps you, "
                    "a tip supports future updates."),
            ft.Row(buttons, wrap=True, spacing=10) if buttons else hint("Support links coming soon."),
            ft.TextButton("Sablja Fitness App on itch.io", icon=ft.Icons.OPEN_IN_NEW, url=ITCH_URL),
        )

    def _about_card(self) -> ft.Container:
        return card(
            section_title("About", ft.Icons.INFO_OUTLINE),
            ft.Text(f"Sablja Fitness App {APP_VERSION}"),
            hint(f"Your data folder: {DATA_DIR}"),
            hint("Nutrient values come only from official food-composition tables; each food shows its source "
                 "and licence on the Foods page."),
            ft.TextButton("itch.io page", icon=ft.Icons.OPEN_IN_NEW, url=ITCH_URL),
        )

    # ---- reset progress -------------------------------------------------------------------
    def _reset_card(self) -> ft.Container:
        return card(
            section_title("Reset progress", ft.Icons.RESTART_ALT),
            ft.Text("Start fresh: deletes your food log, water, weigh-ins, journal + photos and workouts."),
            hint("Your foods, recipes, saved meals, favorites and reminders stay. A backup is saved first."),
            ft.Row([ft.OutlinedButton("Reset my progress ...", icon=ft.Icons.DELETE_FOREVER, on_click=self._ask_reset,
                                      style=ft.ButtonStyle(color=ft.Colors.ERROR))]),
        )

    def _ask_reset(self, e=None) -> None:
        profile = ft.Checkbox(value=False)  # label as a separate Text so it wraps inside the dialog
        red = ft.ButtonStyle(bgcolor=ft.Colors.RED_700, color=ft.Colors.WHITE)
        reset_btn = ft.FilledButton("Reset", icon=ft.Icons.DELETE_FOREVER, disabled=True,
                                    on_click=lambda e: self.ctx.page.run_task(self._do_reset, profile.value))

        def agree(e):  # the button stays greyed out until the user confirms
            reset_btn.disabled = not e.control.value
            reset_btn.style = None if reset_btn.disabled else red
            self.ctx.page.update()

        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Reset your progress?"),
            content=ft.Column([
                ft.Text("This deletes:", weight=ft.FontWeight.W_600),
                ft.Text("• every logged food and quick add\n• water and weigh-ins (weight chart)\n"
                        "• journal entries and photos\n• cardio workouts and lifting sets\n"
                        "• calendar history and streaks"),
                ft.Text("This keeps:", weight=ft.FontWeight.W_600),
                ft.Text("• food databases, your own foods, recipes, saved meals, favorites\n"
                        "• reminders and app settings"),
                ft.Row([profile, ft.Text("Also reset my profile and goals (body data, calorie goal, lifting "
                                         "plan) and run the setup again", expand=True)],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                hint(f"A full backup is saved to {DATA_DIR / 'backups'} first - Foods page > Restore backup "
                     "brings everything back."),
                ft.Checkbox(label="Yes, I want to delete my progress", value=False, on_change=agree),
            ], tight=True, width=480, spacing=8),
            actions=[ft.TextButton("Cancel", on_click=lambda e: self.ctx.page.pop_dialog()), reset_btn],
        ))

    async def _do_reset(self, include_profile: bool) -> None:
        self.ctx.page.pop_dialog()
        try:
            backup = await asyncio.to_thread(data_io.reset_progress, self.db, include_profile)
        except Exception as err:
            self.ctx.toast(f"Reset failed: {err}", error=True)
            return
        if include_profile and self.rerun_setup:
            self.rerun_setup()
        else:
            self.ctx.current_targets()  # re-snapshot today's target
            self.ctx.data_changed()
            self.refresh()
            self.ctx.page.update()
        self.ctx.toast(f"Progress reset. Backup saved: {backup.name}")

    # ---- bug reports ----------------------------------------------------------------------
    def _report(self, e) -> None:
        if not (self.title.value or "").strip() and not (self.details.value or "").strip():
            self.report_status.value = "Add a short summary or describe what happened first."
        else:
            text = updates.format_report(self.kind.value or "Bug", self.title.value or "",
                                         self.details.value or "", updates.diagnostics(self.db))
            _copy_clipboard(text)
            _open(ITCH_URL)
            self.report_status.value = "Report copied to clipboard - paste it on the itch.io page."
        self.ctx.page.update()

    # ---- updates --------------------------------------------------------------------------
    def _status(self, text: str) -> None:
        self.upd_status.value = text
        self.ctx.page.update()

    async def check_updates(self, manual: bool = False) -> None:
        """Manual checks always run; automatic ones at most once a day and respect 'skip this version'."""
        s = self.db.get_settings()
        if self.busy:
            return
        if not manual:
            if s.get("update_auto", "1") != "1" or time.time() - float(s.get("update_checked") or 0) < 86400:
                return
        self.busy = True
        if manual:
            self._status("Checking for updates ...")
        try:
            info = await asyncio.to_thread(updates.fetch_latest_release)
        except Exception as err:
            if manual:
                self._status(f"Update check failed: {str(err)[:120]}")
            return
        finally:
            self.busy = False
        self.db.set_setting("update_checked", str(time.time()))
        tag = info.get("tag") or ""
        if not tag or not updates.is_newer(tag):
            if manual:
                self._status(f"You are up to date (version {APP_VERSION}).")
            return
        if not manual and s.get("update_skip") == tag:
            return
        self._status(f"Version {tag.lstrip('vV')} is available.")
        self._show_update(info)

    def _show_update(self, info: dict) -> None:
        tag = info["tag"]
        can_install = updates.is_installed() and bool((info.get("asset") or {}).get("browser_download_url"))

        def later(e):
            self.db.set_setting("update_skip", tag)
            self.ctx.page.pop_dialog()
            self._status("Update skipped. You can check again any time in Settings.")

        def page_btn(e):
            self.ctx.page.pop_dialog()
            _open(info["page"])

        async def install(e):
            self.ctx.page.pop_dialog()
            await self._install(info)

        if can_install:
            note = f"Your data stays in {DATA_DIR}; the database is backed up before the installer runs."
            actions = [ft.TextButton("Later", on_click=later), ft.OutlinedButton("Release page", on_click=page_btn),
                       ft.FilledButton("Download & install", icon=ft.Icons.DOWNLOAD, on_click=install)]
        else:
            note = "Download the new version from your itch.io library or update via the itch app."
            actions = [ft.TextButton("Later", on_click=later),
                       ft.FilledButton("Open itch.io page", icon=ft.Icons.OPEN_IN_NEW, on_click=page_btn)]
        self.ctx.page.show_dialog(ft.AlertDialog(
            title=ft.Text(f"Version {tag.lstrip('vV')} is available"),
            content=ft.Column([
                ft.Text(f"You have {APP_VERSION}."),
                ft.Container(ft.Column([ft.Markdown(info.get("notes") or "See the release page for what changed.")],
                                       scroll=ft.ScrollMode.AUTO), height=220, width=480),
                hint(note),
            ], tight=True, spacing=8),
            actions=actions,
        ))

    async def _install(self, info: dict) -> None:
        tag = info["tag"]
        self.upd_progress.value, self.upd_progress.visible = 0, True
        self._status("Downloading the update ...")
        loop = asyncio.get_running_loop()

        def progress(frac: float) -> None:
            def apply():
                self.upd_progress.value = frac
                self.ctx.page.update()
            loop.call_soon_threadsafe(apply)

        try:
            path = await asyncio.to_thread(updates.download_installer, info, progress)
            backup = await asyncio.to_thread(updates.backup_before_update, tag)
            updates.run_installer(path)
        except Exception as err:
            self.upd_progress.visible = False
            self._status(f"Update failed: {str(err)[:140]}")
            self.ctx.toast(f"Update failed: {err}", error=True)
            return
        self._status(f"Installer started. Backup: {backup}" if backup else "Installer started.")
        await asyncio.sleep(1.0)
        await self.ctx.page.window.close()


def _open(url: str) -> None:
    webbrowser.open(url)


def _copy_clipboard(text: str) -> None:
    import subprocess
    try:
        subprocess.run(["clip"], input=text.encode("utf-16-le"), check=False,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        pass
