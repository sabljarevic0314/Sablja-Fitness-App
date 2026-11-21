"""Custom reminders: which are due, Windows toast notifications, start-with-Windows.

Reminders fire while the app is running (optionally started with Windows so it runs all day). Toasts are
shown through PowerShell's registered app id, which works on Windows 10/11 without extra packages.
"""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime

from .config import APP_NAME, UPDATE_REGISTRY_KEY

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
_PS_APP_ID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"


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


def _ps_escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "''"))


def notify(title: str, body: str = "") -> bool:
    """Windows toast notification (no console window). Returns False when not possible."""
    if sys.platform != "win32":
        return False
    xml = (f"<toast><visual><binding template='ToastGeneric'><text>{_ps_escape(title)}</text>"
           f"<text>{_ps_escape(body)}</text></binding></visual></toast>")
    script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null;"
        f"$x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml('{xml}');"
        "$t = [Windows.UI.Notifications.ToastNotification]::new($x);"
        f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{_PS_APP_ID}').Show($t)")
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True
    except OSError:
        return False


# ---- start with Windows (installed copy only) ---------------------------------------------------
def installed_exe() -> str | None:
    if sys.platform != "win32":
        return None
    import winreg
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, UPDATE_REGISTRY_KEY) as k:
                folder = winreg.QueryValueEx(k, "InstallDir")[0]
                return f"{folder}\\sablja-calorie-counter.exe"
        except OSError:
            continue
    return None


def autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return bool(winreg.QueryValueEx(k, APP_NAME)[0])
    except OSError:
        return False


def set_autostart(on: bool) -> bool:
    exe = installed_exe()
    if sys.platform != "win32" or (on and not exe):
        return False
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, f'"{exe}"')
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass
    return True
