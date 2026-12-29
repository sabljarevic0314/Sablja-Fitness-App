"""PC window shell: the phone app's 5 sections in a side rail. Wide windows show each section in two columns;
pages the phone pushes on top (log food, an exercise, a reminder ...) open in a panel on the right, so the
section stays visible and updates live. Bigger pages (Goals, Foods, Journal, Settings) take the whole window.
Narrow windows (Mini mode) work like the phone: bottom bar, pages on top with a back arrow.

Screens reach the shell as ctx.phone, the same interface as mobile.app.PhoneShell."""

from __future__ import annotations

import flet as ft

from ..config import PROJECT_ROOT
from ..mobile import kit
from ..mobile.app import TABS as PHONE_TABS
from ..ui.common import AppContext

WINDOW_MODES = [
    ("mini", "Mini", "Mini (phone size)", ft.Icons.PHONE_ANDROID),
    ("normal", "Window", "Normal window", ft.Icons.WEB_ASSET),
    ("fullscreen", "Full screen", "Full screen (Esc to exit)", ft.Icons.FULLSCREEN),
]
# the phone's 5 sections plus Insights (also in the PC main menu; Progress still links to it), More stays last
TABS = [*PHONE_TABS[:4], ("Insights", ft.Icons.LIGHTBULB_OUTLINE, ft.Icons.LIGHTBULB), PHONE_TABS[4]]
RAIL = 92            # side rail width
BUTTONS = 264        # donate, updates, light or dark, minimise, maximise and close at the top right
PANEL = 460          # right-hand panel for pushed pages (phone width plus a little)
MAX_MAIN = 1500      # a section never stretches wider than this (centred in the space right of the rail)
TWO_COLUMNS = 720    # a section gets two columns from this width on (equal halves below WIDE_SPLIT)
WIDE_SPLIT = 960


class _Page:
    """A desktop-era page (Goals, Foods, Journal, Settings ...) with a back arrow, shown across the window."""
    full = True

    def __init__(self, shell: "DesktopShell", title: str, control: ft.Control, sub: str | None, scroll: bool):
        self.frame = kit.Frame()
        self.frame.show(kit.screen(kit.header(title, sub=sub, on_back=shell.pop), [control], scroll=scroll))
        self.control = self.frame.control


def window_button_style(close: bool = False) -> ft.ButtonStyle:
    """A plain icon that gets a clearly visible box under the mouse, red for close."""
    over, down = (("#E81123", "#B00D1B") if close else
                  (ft.Colors.with_opacity(0.24, ft.Colors.ON_SURFACE), ft.Colors.with_opacity(0.36, ft.Colors.ON_SURFACE)))
    state, ink = ft.ControlState, ft.Colors.ON_SURFACE
    hot = ft.Colors.WHITE if close else ink
    return ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8), overlay_color=ft.Colors.TRANSPARENT, padding=0,
                          bgcolor={state.PRESSED: down, state.HOVERED: over, state.DEFAULT: ft.Colors.TRANSPARENT},
                          icon_color={state.PRESSED: hot, state.HOVERED: hot, state.DEFAULT: ink})


class DesktopShell:
    DATA_NOTE = ("Everything you log stays on this PC, in your data folder - keep a backup "
                 "(More > Back up everything) before moving to a new computer.")

    def __init__(self, page: ft.Page, ctx: AppContext):
        self.page, self.ctx, self.db = page, ctx, ctx.db
        self.index = 0
        self.tabs: list = [None] * len(TABS)
        self.stack: list = []
        self.views: list = []          # download_missing_sources looks here (desktop Foods tab hook)
        self._layout: tuple | None = None
        self._icon: bytes | None = None
        self.settings_view = None
        ctx.phone = self
        kit.MOUSE = True

    # ---- sections ------------------------------------------------------------------------------
    def tab(self, index: int):
        if self.tabs[index] is None:
            if index == 0:
                from ..mobile.today import TodayScreen
                self.tabs[0] = TodayScreen(self.ctx)
            elif index == 1:
                from ..mobile.fitness import FitnessScreen
                self.tabs[1] = FitnessScreen(self.ctx)
            elif index == 2:
                from ..mobile.cardio import CardioScreen
                self.tabs[2] = CardioScreen(self.ctx)
            elif index == 3:
                from ..mobile.progress import ProgressScreen
                self.tabs[3] = ProgressScreen(self.ctx)
            elif index == 4:
                from .more import InsightsTab
                self.tabs[4] = InsightsTab(self.ctx)
            else:
                from .more import DesktopMoreScreen
                self.tabs[5] = DesktopMoreScreen(self.ctx)
            self._fit(self.tabs[index])
        return self.tabs[index]

    def select(self, index: int) -> None:
        self.close_all()
        self.index = index
        self._fit(self.tab(index), refresh=True)
        self.build()
        self.page.update()

    def refresh_all(self) -> None:
        for t in self.tabs:
            if t is not None:
                t.refresh()
        for s in self.stack:
            if hasattr(s, "refresh_on_data"):
                s.refresh_on_data()

    def open_day(self, d) -> None:
        self.close_all()
        self.tab(0).go_to(d)
        self.select(0)

    def refresh_foods(self) -> None:   # background database downloads (ui.app.download_missing_sources)
        for s in self.stack:
            if hasattr(s, "foods_view"):
                s.foods_view.refresh()

    # ---- pages on top ----------------------------------------------------------------------------
    def push(self, screen) -> None:
        self.stack.append(screen)
        self.build()
        self.page.update()

    def push_page(self, title: str, control: ft.Control, sub: str | None = None, scroll: bool = False) -> None:
        self.push(_Page(self, title, control, sub, scroll))

    def pop(self, e=None) -> None:
        if not self.stack:
            return
        self.stack.pop()
        self.tab(self.index).refresh()
        self.build()
        self.page.update()

    def close_all(self) -> None:
        self.stack.clear()

    # ---- setup -----------------------------------------------------------------------------------
    def rerun_setup(self) -> None:
        from ..ui.onboarding import OnboardingView
        self.close_all()
        self.page.navigation_bar = None
        self.page.controls.clear()
        self.page.add(self.framed(OnboardingView(self.ctx, self.after_setup).control))
        self.page.update()

    def after_setup(self) -> None:
        self.tabs = [None] * len(TABS)
        self.index = 0
        self.build()
        self.page.update()

    # ---- window modes ----------------------------------------------------------------------------
    @property
    def mode(self) -> str:
        m = self.db.get_settings().get("window_mode", "normal")
        return "normal" if m == "borderless" else m      # an option until 2.0; every window looks like that now

    def apply_window_mode(self, mode: str, first: bool = False) -> None:
        w = self.page.window
        on_top = self.db.get_settings().get("always_on_top") == "1"
        # On the first start send only what differs from a plain window: Flet's client otherwise calls
        # set-full-screen(false) / title-bar changes on a window that isn't shown yet (see show_window).
        if not first or mode == "fullscreen":
            w.full_screen = mode == "fullscreen"
        w.title_bar_hidden = w.title_bar_buttons_hidden = True      # _title_bar has our own buttons
        if not first or on_top:
            w.always_on_top = on_top
        if mode == "mini":
            w.maximized = False
            w.width, w.height = 460, 900
        elif mode == "normal" and (first or w.maximized is False):
            w.width, w.height = 1320, 880
        self.db.set_setting("window_mode", mode)
        if not first:
            self._layout = None
            self.build()
            self.page.update()

    async def show_window(self) -> None:
        """Make sure the window is on screen once the app has drawn. Flet 1.1.2's Windows client can leave
        it hidden after the start-up window settings (seen on installed builds: app loaded, window never
        appeared); to_front() calls window_manager.show() unconditionally."""
        try:
            await self.page.window.to_front()
        except Exception:   # browser preview / tests: no native window
            pass

    def set_on_top(self, on: bool) -> None:
        self.db.set_setting("always_on_top", "1" if on else "0")
        self.page.window.always_on_top = on
        self.page.update()

    async def _close(self, e) -> None:
        await self.page.window.close()

    def _toggle_max(self, e) -> None:
        self.page.window.maximized = not self.page.window.maximized
        self.page.update()

    def _minimize(self, e) -> None:
        self.page.window.minimized = True
        self.page.update()

    # ---- layout ----------------------------------------------------------------------------------
    def _measure(self) -> tuple[bool, bool, bool, bool]:
        """(wide window, two columns in the section, section capped at MAX_MAIN, equal columns)."""
        w = getattr(self.page, "width", None)
        w = w if isinstance(w, (int, float)) and w > 0 else 1320
        wide = w >= 1000
        main = w - RAIL - (PANEL if self._panel_screen() else 0) - 2 * kit.PAD if wide else w
        return wide, wide and main >= TWO_COLUMNS, wide and main > MAX_MAIN, main < WIDE_SPLIT

    def _panel_screen(self):
        top = self.stack[-1] if self.stack else None
        return None if top is None or getattr(top, "full", False) else top

    def _fit(self, screen, refresh: bool = False) -> None:
        """Tell a section's frame whether it has room for two columns."""
        frame = getattr(screen, "frame", None)
        _, two, _, equal = self._measure()
        flex = (1, 1) if equal else (3, 2)
        if frame is not None and (frame.wide != two or frame.flex != flex or refresh):
            frame.wide, frame.flex = two, flex
            screen.refresh()

    def _icon_bytes(self) -> bytes:
        if self._icon is None:
            self._icon = (PROJECT_ROOT / "assets" / "icon.png").read_bytes()
        return self._icon

    def build(self) -> None:
        page = self.page
        wide, _, capped, _ = self._layout = self._measure()
        section = self.tab(self.index)
        self._fit(section)
        top = self.stack[-1] if self.stack else None
        page.controls.clear()
        bar = self._title_bar(name=not wide)

        if not wide:   # Mini window: the phone layout
            page.navigation_bar = ft.NavigationBar(
                selected_index=self.index, label_behavior=ft.NavigationBarLabelBehavior.ALWAYS_SHOW,
                destinations=[ft.NavigationBarDestination(icon=i, selected_icon=s, label=l) for l, i, s in TABS],
                on_change=lambda e: self.select(e.control.selected_index))
            page.add(bar, ft.Container((top or section).control, expand=True))
            return

        page.navigation_bar = None
        if top is not None and getattr(top, "full", False):
            content: ft.Control = ft.Container(top.control, expand=True)
        else:
            main = ft.Container(section.control, expand=not capped, width=MAX_MAIN if capped else None)
            parts: list[ft.Control] = [ft.Row([main], alignment=ft.MainAxisAlignment.CENTER,
                                              vertical_alignment=ft.CrossAxisAlignment.STRETCH, expand=True)]
            if top is not None:
                parts += [ft.VerticalDivider(width=1),
                          ft.Container(top.control, width=PANEL, bgcolor=ft.Colors.SURFACE, padding=ft.Padding.only(top=44))]   # the buttons are above it
            content = ft.Row(parts, spacing=0, expand=True, vertical_alignment=ft.CrossAxisAlignment.STRETCH)
        for s in filter(None, (section, top)):
            if hasattr(s, "frame"):
                s.frame.make_room(0)
        last = getattr(top or section, "frame", None)
        if last is not None and last.head.visible:      # the page's own header is the title bar
            if top is None and not capped or getattr(top, "full", False):
                last.make_room(BUTTONS)
            content = ft.Stack([content, ft.Container(self._buttons(), top=8, right=10)], expand=True, fit=ft.StackFit.EXPAND)
        else:
            content = ft.Column([bar, content], spacing=0, expand=True)
        page.add(ft.Row([self._rail(), ft.VerticalDivider(width=1), content], spacing=0, expand=True,
                        vertical_alignment=ft.CrossAxisAlignment.STRETCH))

    def _rail(self) -> ft.Control:
        rail = ft.NavigationRail(
            selected_index=self.index, label_type=ft.NavigationRailLabelType.ALL, min_width=RAIL,
            destinations=[ft.NavigationRailDestination(icon=i, selected_icon=s, label=l) for l, i, s in TABS],
            on_change=lambda e: self.select(e.control.selected_index), expand=True,
            leading=ft.Container(ft.Image(src=self._icon_bytes(), width=36, height=36),
                                 padding=ft.Padding.only(top=12, bottom=8), tooltip="Sablja Fitness"))
        return ft.Column([rail], width=RAIL, horizontal_alignment=ft.CrossAxisAlignment.CENTER)

    def _title_bar(self, name: bool = True) -> ft.Control:
        """The Windows title bar is hidden: drag here, and our own minimise / maximise / close. `name`: show the
        app's name (the wide window has the logo in the rail)."""
        brand = ft.Row([ft.Image(src=self._icon_bytes(), width=20, height=20),
                        kit.text("Sablja Fitness", kit.SMALL, ft.FontWeight.W_600)], spacing=8) if name else None
        return ft.Container(ft.Row([
            ft.WindowDragArea(ft.Container(brand, height=36, padding=ft.Padding.only(left=12)), expand=True),
            self._buttons(),
        ], spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=ft.Padding.only(top=6, right=10))

    def _buttons(self) -> ft.Control:
        """Donate, updates, light or dark: the same three, in this order, in every Sablja app. Then the window's own
        (not in full screen: Esc leaves it)."""
        from .. import updates
        tools = [ft.IconButton(ft.Icons.FAVORITE, icon_color="#ff5e5b", tooltip="Donate on Ko-fi (opens your browser)",
                               on_click=self._support, width=40, height=36),
                 *([] if updates.is_store_package() else [
                     ft.IconButton(ft.Icons.SYSTEM_UPDATE_ALT, tooltip="Updates", on_click=self._updates, width=40, height=36)]),
                 ft.IconButton(ft.Icons.CONTRAST, tooltip="Light or dark", on_click=self._flip, width=40, height=36)]
        if self.mode == "fullscreen":
            return ft.Row(tools, spacing=2, tight=True)
        return ft.Row([*tools, ft.Container(width=1, height=22, bgcolor=ft.Colors.OUTLINE_VARIANT, margin=ft.Margin.symmetric(horizontal=2)),
                       self._window_buttons()], spacing=2, tight=True)

    def _flip(self, e=None) -> None:
        self.ctx.set_theme("light" if self.ctx.is_dark else "dark")
        if self._layout is not None:                  # not during the first setup
            self.tab(self.index).refresh()
        self.page.update()

    def _updates(self, e=None) -> None:
        from ..config import APP_VERSION, REPO_URL
        from ..mobile.views import open_url
        from ..ui.settings import SettingsView
        view = SettingsView(self.ctx, self.rerun_setup)      # does the check, and shows it in this window
        db = self.db
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text("Updates", size=20),
            content=ft.Column([
                ft.Text(f"Installed version: {APP_VERSION}"), view.upd_progress, view.upd_status,
                ft.Switch(label="Check once a day when the app starts", value=db.get_settings().get("update_auto", "1") == "1",
                          on_change=lambda e: db.set_setting("update_auto", "1" if e.control.value else "0")),
                ft.Text("The check only asks GitHub for the newest version. Your data stays on this PC, and nothing is installed "
                        "without your OK.", size=13, color=ft.Colors.ON_SURFACE_VARIANT)], tight=True, width=480, spacing=10),
            actions=[ft.TextButton("Close", on_click=lambda e: self.page.pop_dialog()),
                     ft.TextButton("Open release page", on_click=lambda e: open_url(self.page, f"{REPO_URL}/releases/latest")),
                     ft.FilledButton("Check now", icon=ft.Icons.REFRESH,
                                     on_click=lambda e: self.page.run_task(view.check_updates, True))]))
        self.page.update()

    def _window_buttons(self) -> ft.Control:
        return ft.Row([ft.IconButton(icon, tooltip=tip, icon_size=18, on_click=fn, width=40, height=36,
                                     style=window_button_style(tip == "Close")) for icon, tip, fn in (
            (ft.Icons.REMOVE, "Minimise", self._minimize), (ft.Icons.CROP_SQUARE, "Maximise", self._toggle_max),
            (ft.Icons.CLOSE, "Close", self._close))], spacing=2, tight=True)

    def framed(self, control: ft.Control) -> ft.Control:
        """A page shown before the app itself (first start, setup), with the window buttons above it."""
        return ft.Column([self._title_bar(), ft.Container(control, expand=True)], spacing=0, expand=True)

    def _support(self, e=None) -> None:
        from ..config import DONATE_URL
        from ..mobile.views import open_url
        open_url(self.page, DONATE_URL)

    # ---- events ----------------------------------------------------------------------------------
    def on_resize(self, e=None) -> None:
        if self._layout is not None and self._measure() != self._layout:
            self.build()
            self.page.update()

    def on_key(self, e: ft.KeyboardEvent) -> None:
        if e.key != "Escape":
            return
        if self.page.window.full_screen:
            self.apply_window_mode("normal")
        elif self.stack:
            self.pop()
