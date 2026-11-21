"""Settings: updates (GitHub releases), bug / feature reports, support (donations), about."""

from __future__ import annotations

import asyncio
import time
import webbrowser

import flet as ft

from .. import updates
from ..config import APP_VERSION, DATA_DIR, DONATE_LINKS, REPO_URL
from .common import AppContext, card, columns, hint, page_body, section_title


class SettingsView:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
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
        left = [self._updates_card(), self._report_card()]
        right = [self._support_card(), self._about_card()]
        if getattr(self, "support_first", False):  # opened from the sidebar's "Support the app"
            self.support_first = False
            left, right = [self._support_card(), *left], [self._about_card()]
        self.body.controls = [columns(self.ctx.wide, left, right, 3, 2), ft.Container(height=20)]

    def _updates_card(self) -> ft.Container:
        auto = ft.Switch(label="Check for updates automatically on start (once a day)",
                         value=self.db.get_settings().get("update_auto", "1") == "1",
                         on_change=lambda e: self.db.set_setting("update_auto", "1" if e.control.value else "0"))
        return card(
            section_title("Updates", ft.Icons.SYSTEM_UPDATE),
            ft.Row([ft.Text(f"Installed version: {APP_VERSION}", weight=ft.FontWeight.W_600),
                    ft.FilledButton("Check for updates", icon=ft.Icons.REFRESH,
                                    on_click=lambda e: self.ctx.page.run_task(self.check_updates, True)),
                    ft.OutlinedButton("Release page", icon=ft.Icons.OPEN_IN_NEW,
                                      on_click=lambda e: _open(f"{REPO_URL}/releases/latest"))],
                   wrap=True, spacing=10, run_spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.upd_progress, self.upd_status, auto,
            hint("Updates come from this project's GitHub releases. The installer replaces only the program "
                 f"files - your food log, goals and photos stay in {DATA_DIR}, and the database is backed up "
                 "before every update."),
        )

    def _report_card(self) -> ft.Container:
        return card(
            section_title("Report a bug / request a feature", ft.Icons.BUG_REPORT),
            self.kind, self.title, self.details,
            ft.Row([ft.FilledButton("Open GitHub issue", icon=ft.Icons.OPEN_IN_NEW, on_click=self._report),
                    self.report_status], wrap=True, spacing=10,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            hint("Opens a new issue on GitHub in your browser with your text and some technical details filled "
                 "in (app version, Windows version, which food databases are imported - never your food log, "
                 "weight or photos). You review it and press Submit; a free GitHub account is needed."),
            ft.ExpansionTile(title=ft.Text("Show the technical details", size=12),
                             controls=[ft.Text(updates.diagnostics(self.db), size=11, selectable=True)]),
        )

    def _support_card(self) -> ft.Container:
        links = [(label, url) for label, url in DONATE_LINKS if url]
        buttons = [ft.FilledButton(f"Donate with {label}", icon=ft.Icons.FAVORITE, url=url,
                                   style=ft.ButtonStyle(bgcolor=ft.Colors.PINK_400, color=ft.Colors.WHITE))
                   for label, url in links]
        return card(
            section_title("Support the app", ft.Icons.VOLUNTEER_ACTIVISM),
            ft.Text("Sablja Calorie Counter is free, has no ads and never sells your data. If it helps you, "
                    "a small donation keeps it going."),
            ft.Row(buttons, wrap=True, spacing=10) if buttons else hint("Donation links coming soon."),
            ft.TextButton("Star the project on GitHub", icon=ft.Icons.STAR_OUTLINE, url=REPO_URL),
        )

    def _about_card(self) -> ft.Container:
        return card(
            section_title("About", ft.Icons.INFO_OUTLINE),
            ft.Text(f"Sablja Calorie Counter {APP_VERSION}"),
            hint(f"Your data folder: {DATA_DIR}"),
            hint("Nutrient values come only from official food-composition tables; each food shows its source "
                 "and licence on the Foods page. The FAO/INFOODS tables are for private, non-commercial use."),
            ft.TextButton("Source code & licence", icon=ft.Icons.CODE, url=REPO_URL),
        )

    # ---- bug reports ----------------------------------------------------------------------
    def _report(self, e) -> None:
        if not (self.title.value or "").strip() and not (self.details.value or "").strip():
            self.report_status.value = "Add a short summary or describe what happened first."
        else:
            _open(updates.issue_url(self.kind.value or "Bug", self.title.value or "", self.details.value or "",
                                    updates.diagnostics(self.db)))
            self.report_status.value = "Opened GitHub in your browser - review it and press Submit."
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
            self._status("Checking GitHub ...")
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
            note = ("This copy wasn't installed with the installer (e.g. running from source), so download the "
                    "new version from the release page.")
            actions = [ft.TextButton("Later", on_click=later),
                       ft.FilledButton("Open release page", on_click=page_btn)]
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
