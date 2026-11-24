"""Small shared UI helpers."""

from __future__ import annotations

import sys
from datetime import date, datetime
from typing import TYPE_CHECKING

import flet as ft

from ..nutrition import Targets, compute_targets

if TYPE_CHECKING:
    from ..db import Database

# The accent follows the theme: teal in light mode, orange in night mode. Text/icons on an ACCENT
# background use ON_ACCENT (white on teal, black on orange) - never a fixed white.
ACCENT = ft.Colors.PRIMARY
ON_ACCENT = ft.Colors.ON_PRIMARY
LIGHT_SEED = ft.Colors.TEAL
PAPER_TEXT = "#212121"  # text on the always-white picture cards (exercise steps), in both themes
WIDE_BREAKPOINT = 1000  # px; at or above this the app uses the desktop layout

# Theme setting (settings.theme): light / dark ("Night") / system (follow Windows)
THEMES = [("light", "Light", ft.Icons.LIGHT_MODE), ("dark", "Night", ft.Icons.DARK_MODE),
          ("system", "Auto", ft.Icons.BRIGHTNESS_AUTO)]
_THEME_MODES = {"light": ft.ThemeMode.LIGHT, "dark": ft.ThemeMode.DARK, "system": ft.ThemeMode.SYSTEM}


def light_theme() -> ft.Theme:
    return ft.Theme(color_scheme_seed=LIGHT_SEED)


def night_theme() -> ft.Theme:
    """Near-black (not pure #000: pure white on pure black glows) with orange highlights."""
    orange = "#FF8A1F"
    return ft.Theme(color_scheme_seed=orange, color_scheme=ft.ColorScheme(
        primary=orange, on_primary="#140A00",
        primary_container="#4A2608", on_primary_container="#FFD8B8",
        secondary="#FFB27A", on_secondary="#140A00",
        secondary_container="#4A2A12", on_secondary_container="#FFD8B8",  # nav indicator, selected segments
        tertiary="#FFC08A", on_tertiary="#140A00",
        surface="#101010", on_surface="#EDEDED", on_surface_variant="#A9A9A9",
        surface_container_lowest="#0B0B0B", surface_container_low="#1B1B1B", surface_container="#202020",
        surface_container_high="#262626", surface_container_highest="#2E2E2E",
        surface_tint="#00000000",  # no orange wash over raised surfaces
        outline="#6A6A6A", outline_variant="#343434",
        inverse_surface="#EDEDED", on_inverse_surface="#101010", inverse_primary="#B25400",
        error="#FF6B5E", on_error="#1A0000",
    ))


def apply_theme(page: ft.Page, mode: str | None) -> None:
    page.theme = light_theme()
    page.dark_theme = night_theme()
    page.theme_mode = _THEME_MODES.get(mode or "light", ft.ThemeMode.LIGHT)


# Diverging day colours (CLAUDE.md -> Calendar colours). Values: (background, text colour)
# Text colours are explicit so the light tiles stay readable in night mode too.
DAY_COLORS: dict[str, tuple[str | None, str | None]] = {
    "on": (ft.Colors.GREEN_400, PAPER_TEXT),
    "over": (ft.Colors.AMBER_400, PAPER_TEXT),
    "very_over": (ft.Colors.RED_400, ft.Colors.WHITE),
    "under": (ft.Colors.LIGHT_BLUE_200, PAPER_TEXT),
    "very_under": (ft.Colors.BLUE_800, ft.Colors.WHITE),
    "none": (ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE), None),
    "today": (None, None),
    "future": (None, None),
}
MACRO_COLORS = {"protein": ft.Colors.BLUE_400, "carbs": ft.Colors.ORANGE_400, "fat": ft.Colors.PURPLE_300}


class AppContext:
    """Shared state handed to every view."""

    def __init__(self, page: ft.Page, db: "Database", file_picker: ft.FilePicker | None = None):
        self.page = page
        self.db = db
        self.file_picker = file_picker
        self.import_status = ""  # background database download progress (shown on the Foods page)
        self._listeners: list = []
        self.on_theme_changed = None  # Shell.build - redraws the header's sun/moon button

    @property
    def is_dark(self) -> bool:
        """Is night mode showing right now (also when 'Same as Windows' resolves to dark)?"""
        mode = self.db.get_settings().get("theme", "light")
        if mode == "system":
            return getattr(self.page, "platform_brightness", None) == ft.Brightness.DARK
        return mode == "dark"

    def set_theme(self, mode: str) -> None:
        self.db.set_setting("theme", mode)
        apply_theme(self.page, mode)
        if self.on_theme_changed:
            self.on_theme_changed()
        self.page.update()
        self.sync_title_bar()

    def sync_title_bar(self) -> bool:
        """Windows draws the title bar, not Flutter: ask DWM for the dark one in night mode
        (DWMWA_USE_IMMERSIVE_DARK_MODE, Windows 10 20H1+). Returns False until the window exists."""
        if sys.platform != "win32":
            return True
        try:
            import ctypes
            user32 = ctypes.windll.user32
            hwnd = user32.FindWindowW(None, self.page.title)
            if not hwnd:
                return False
            on = ctypes.c_int(1 if self.is_dark else 0)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 20, ctypes.byref(on), 4)
            # SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED: repaint the frame now
            user32.SetWindowPos(ctypes.c_void_p(hwnd), None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
            return True
        except Exception:  # cosmetic only - never break the app over the title bar
            return True

    @property
    def wide(self) -> bool:
        w = getattr(self.page, "width", None)
        return isinstance(w, (int, float)) and w >= WIDE_BREAKPOINT

    @property
    def settings(self) -> dict[str, str]:
        return self.db.get_settings()

    def current_targets(self) -> Targets:
        """Targets from current settings; also records them as today's target for the calendar."""
        t = compute_targets(self.db.get_settings())
        self.db.snapshot_target(date.today(), t.kcal, t.protein_g, t.carbs_g, t.fat_g, t.water_ml)
        return t

    def on_data_changed(self, fn) -> None:
        self._listeners.append(fn)

    def data_changed(self) -> None:
        for fn in self._listeners:
            fn()

    def toast(self, msg: str, error: bool = False) -> None:
        self.page.show_dialog(ft.SnackBar(
            ft.Text(msg, color=ft.Colors.WHITE),
            bgcolor=ft.Colors.RED_700 if error else ft.Colors.BLUE_GREY_800,
        ))


def meal_for_now() -> str:
    h = datetime.now().hour
    return "breakfast" if h < 10 else "snack1" if h < 12 else "lunch" if h < 15 else "snack2" if h < 18 else "dinner"


def card(*controls: ft.Control, padding: int = 14, **kw) -> ft.Container:
    return ft.Container(
        ft.Column(list(controls), spacing=8, tight=True),
        padding=padding,
        border_radius=16,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        **kw,
    )


def columns(wide: bool, left: list[ft.Control], right: list[ft.Control], left_flex: int = 2,
            right_flex: int = 3, spacing: int = 12) -> ft.Control:
    """Two columns side by side on wide screens, stacked on narrow ones."""
    if not wide:
        return ft.Column([*left, *right], spacing=spacing)
    return ft.Row(
        [ft.Column(left, spacing=spacing, expand=left_flex), ft.Column(right, spacing=spacing, expand=right_flex)],
        spacing=spacing, vertical_alignment=ft.CrossAxisAlignment.START,
    )


def page_body(content: ft.Control, max_width: int = 1400) -> ft.Column:
    """Scrollable page with content centred and capped in width on very large screens."""
    return ft.Column(
        [ft.Row([ft.Container(content, expand=True, max_width=max_width)], alignment=ft.MainAxisAlignment.CENTER)],
        scroll=ft.ScrollMode.AUTO, expand=True,
    )


def section_title(text: str, icon=None, trailing: ft.Control | None = None) -> ft.Row:
    items: list[ft.Control] = []
    if icon:
        items.append(ft.Icon(icon, size=20, color=ACCENT))
    items.append(ft.Text(text, size=16, weight=ft.FontWeight.W_600, expand=True))
    if trailing:
        items.append(trailing)
    return ft.Row(items, vertical_alignment=ft.CrossAxisAlignment.CENTER)


def hint(text: str) -> ft.Text:
    return ft.Text(text, size=11, color=ft.Colors.ON_SURFACE_VARIANT)


def macro_bar(label: str, value: float, goal: float, color) -> ft.Column:
    frac = min(1.0, value / goal) if goal else 0
    return ft.Column(
        [
            ft.Text(label, size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.ProgressBar(value=frac, color=color, bgcolor=ft.Colors.with_opacity(0.15, color),
                           bar_height=6, border_radius=3),
            ft.Text(f"{value:.0f} / {goal:.0f} g", size=12),
        ],
        spacing=3,
        expand=True,
    )


def num(value: str | None, default: float | None = None) -> float | None:
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return default


def number_field(label: str, value, suffix: str = "", width: int | None = None, **kw) -> ft.TextField:
    return ft.TextField(
        label=label,
        value="" if value in (None, "") else f"{float(value):g}",
        suffix=suffix or None,
        keyboard_type=ft.KeyboardType.NUMBER,
        input_filter=ft.InputFilter(regex_string=r"^-?[0-9]*[.,]?[0-9]*$", allow=True, replacement_string=""),
        dense=True,
        width=width,
        **kw,
    )


def confirm(ctx: AppContext, title: str, text: str, on_yes, yes_label: str = "Delete") -> None:
    def yes(e):
        ctx.page.pop_dialog()
        on_yes()

    ctx.page.show_dialog(ft.AlertDialog(
        title=ft.Text(title), content=ft.Text(text),
        actions=[ft.TextButton("Cancel", on_click=lambda e: ctx.page.pop_dialog()),
                 ft.FilledButton(yes_label, on_click=yes)],
    ))


def pick_date(ctx: AppContext, current: date, on_pick) -> None:
    """Open the Material date picker; calls on_pick(date) when the user confirms."""
    from datetime import datetime as _dt

    def changed(e):
        v = e.control.value
        if v is None:
            return
        if isinstance(v, _dt):
            v = (v.astimezone() if v.tzinfo else v).date()
        on_pick(v)

    ctx.page.show_dialog(ft.DatePicker(
        value=_dt(current.year, current.month, current.day), first_date=_dt(2015, 1, 1),
        last_date=_dt(date.today().year + 1, 12, 31), help_text="Go to day", on_change=changed))
