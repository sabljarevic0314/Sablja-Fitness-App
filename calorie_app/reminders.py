"""Custom reminders: which are due, Windows toast notifications, start-with-Windows.

Reminders fire while the app is running (optionally started with Windows so it runs all day). Toasts are
shown through PowerShell's registered app id, which works on Windows 10/11 without extra packages.
"""

from __future__ import annotations

import base64
import subprocess
import sys
from datetime import datetime
from xml.sax.saxutils import escape

from .config import APP_NAME, AUTOSTART_NAME, DATA_DIR, EXE_NAME, PROJECT_ROOT, UPDATE_REGISTRY_KEY

PRESETS = [
    ("Log breakfast", "08:30", "0123456"),
    ("Log lunch", "13:00", "0123456"),
    ("Log dinner", "19:30", "0123456"),
    ("Drink a glass of water", "11:00", "0123456"),
    ("Weigh in (before breakfast)", "07:30", "0123456"),
    ("Workout time", "18:00", "024"),
    ("Write in your journal", "21:30", "0123456"),
]
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
# Our own AppUserModelID, registered under HKCU so toasts show "Sablja Fitness" + our icon instead of
# "Windows PowerShell" (works for unpackaged apps without a Start-menu shortcut). The installer removes it.
APP_ID = "Sablja.SabljaFitnessApp"
APP_ID_KEY = rf"Software\Classes\AppUserModelId\{APP_ID}"
_registered = False


def valid_time(text: str) -> str | None:
    """'8:5' / '08:05' / '0805' -> '08:05' (None if invalid)."""
    t = (text or "").strip().replace(".", ":")
    if ":" not in t and t.isdigit() and len(t) in (3, 4):
        t = t[:-2] + ":" + t[-2:]
    try:
        h, m = (int(x) for x in t.split(":"))
    except ValueError:
        return None
    return f"{h:02d}:{m:02d}" if 0 <= h < 24 and 0 <= m < 60 else None


def days_text(days: str) -> str:
    if days == "0123456":
        return "every day"
    if days == "01234":
        return "weekdays"
    if days == "56":
        return "weekends"
    return ", ".join(DAY_NAMES[int(d)] for d in sorted(days))


def due(reminders: list[dict], now: datetime, fired: set) -> list[dict]:
    """Reminders whose time is now (or up to 2 minutes ago) on an active weekday, not yet fired today."""
    out = []
    today = now.date().isoformat()
    minutes_now = now.hour * 60 + now.minute
    for r in reminders:
        if not r["enabled"] or str(now.weekday()) not in r["days"] or (r["id"], today) in fired:
            continue
        h, m = (int(x) for x in r["time"].split(":"))
        if 0 <= minutes_now - (h * 60 + m) <= 2:
            out.append(r)
    return out


def register_app_id() -> bool:
    """Register APP_ID (display name + icon) for toasts. Idempotent, once per process; False if it failed."""
    global _registered
    if _registered or sys.platform != "win32":
        return _registered
    import winreg
    try:
        icon = DATA_DIR / "notification_icon.png"   # stable path (the packaged app's own folder moves on update)
        src = PROJECT_ROOT / "assets" / "icon.png"
        if src.exists() and (not icon.exists() or icon.stat().st_size != src.stat().st_size):
            icon.write_bytes(src.read_bytes())
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, APP_ID_KEY) as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
            if icon.exists():
                winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, str(icon))
        _registered = True
    except OSError:
        pass
    return _registered


def toast_script(title: str, body: str = "") -> str:
    """PowerShell script that shows one toast. The XML sits in a single-quoted PS string, so it uses
    double-quoted attributes and every ' is doubled (a bare ' ended the string early - the toast never showed)."""
    xml = (f'<toast><visual><binding template="ToastGeneric"><text>{escape(title)}</text>'
           f'<text>{escape(body)}</text></binding></visual></toast>').replace("'", "''")
    return (
        "$ErrorActionPreference = 'Stop';"
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null;"
        f"$x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml('{xml}');"
        "$t = [Windows.UI.Notifications.ToastNotification]::new($x);"
        f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{APP_ID}').Show($t)")


def _ps_args(title: str, body: str) -> list[str]:
    register_app_id()
    # -EncodedCommand (UTF-16LE base64) avoids command-line quoting and code-page problems (č, ć, emoji ...)
    encoded = base64.b64encode(toast_script(title, body).encode("utf-16-le")).decode("ascii")
    return ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded]


def notify(title: str, body: str = "") -> bool:
    """Windows toast notification, fire-and-forget (no console window). Returns False when not possible."""
    if sys.platform != "win32":
        return False
    try:
        subprocess.Popen(_ps_args(title, body), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def notify_checked(title: str, body: str = "", timeout: float = 30) -> str | None:
    """Like notify() but waits for PowerShell; returns an error message, or None when the toast was shown."""
    if sys.platform != "win32":
        return "Notifications are only available on Windows."
    try:
        res = subprocess.run(_ps_args(title, body), capture_output=True, text=True, timeout=timeout,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as err:
        return str(err)
    if res.returncode != 0:
        lines = [ln.strip() for ln in (res.stderr or res.stdout).splitlines() if ln.strip()]
        return lines[0] if lines else f"PowerShell exit code {res.returncode}"
    return None


# ---- start with Windows (installed copy only) ---------------------------------------------------
def installed_exe() -> str | None:
    if sys.platform != "win32":
        return None
    import winreg
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, UPDATE_REGISTRY_KEY) as k:
                folder = winreg.QueryValueEx(k, "InstallDir")[0]
                return f"{folder}\\{EXE_NAME}"
        except OSError:
            continue
    return None


def autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return bool(winreg.QueryValueEx(k, AUTOSTART_NAME)[0])
    except OSError:
        return False


def set_autostart(on: bool) -> bool:
    exe = installed_exe()
    if sys.platform != "win32" or (on and not exe):
        return False
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, AUTOSTART_NAME, 0, winreg.REG_SZ, f'"{exe}"')
        else:
            try:
                winreg.DeleteValue(k, AUTOSTART_NAME)
            except OSError:
                pass
    return True
