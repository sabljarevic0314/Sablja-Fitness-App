"""Self-update from GitHub releases + bug/feature reports as pre-filled GitHub issues.

Nothing is sent automatically: update checks only read the public releases API, reports open the
browser on a pre-filled "new issue" page that the user reviews and submits themselves.
"""

from __future__ import annotations

import hashlib
import os
import platform
import re
import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from .config import (APP_VERSION, DATA_DIR, DB_PATH, GITHUB_API, REPO_URL, UPDATE_ASSET,
                     UPDATE_REGISTRY_KEY)

ISSUE_KINDS = ["Bug", "Feature request", "Food data problem"]
_UA = {"User-Agent": f"SabljaFitnessApp/{APP_VERSION}", "Accept": "application/vnd.github+json"}


def version_key(v: str) -> tuple[int, ...]:
    """'v0.10.2' -> (0, 10, 2); non-numeric parts are ignored."""
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:4]) or (0,)


def is_newer(tag: str, current: str = APP_VERSION) -> bool:
    return version_key(tag) > version_key(current)


def is_packaged() -> bool:
    """True when running from a `flet build` package (the Flutter host sets this variable)."""
    return bool(os.environ.get("FLET_APP_STORAGE_DATA") or getattr(sys, "frozen", False))


def is_store_package() -> bool:
    """True inside the Microsoft Store (MSIX) package: the Store delivers updates, the app must not offer its own."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        length = ctypes.c_uint32(0)
        # 15700 = APPMODEL_ERROR_NO_PACKAGE (a normal, unpackaged process)
        return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(length), None) != 15700
    except Exception:
        return False


def is_installed() -> bool:
    """Packaged AND installed by our Inno Setup installer (it records InstallDir in the registry)."""
    if not is_packaged() or sys.platform != "win32":
        return False
    import winreg
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, UPDATE_REGISTRY_KEY) as k:
                if winreg.QueryValueEx(k, "InstallDir")[0]:
                    return True
        except OSError:
            continue
    return False


def fetch_latest_release() -> dict:
    """Latest public GitHub release as {tag, page, notes, asset, apk}. Blocking - run in a thread."""
    import httpx
    r = httpx.get(GITHUB_API, headers=_UA, timeout=12, follow_redirects=True)
    r.raise_for_status()
    j = r.json()
    asset = next((a for a in (j.get("assets") or [])
                  if str(a.get("name") or "").lower() == UPDATE_ASSET.lower()), None)
    apk = next((str(a.get("browser_download_url") or "") for a in (j.get("assets") or [])
                if str(a.get("name") or "").lower().endswith(".apk")), "")
    return {"tag": str(j.get("tag_name") or "").strip(),
            "page": j.get("html_url") or f"{REPO_URL}/releases/latest",
            "notes": str(j.get("body") or "").strip()[:4000],
            "asset": asset or {}, "apk": apk if apk.startswith(f"{REPO_URL}/releases/download/") else ""}


def download_installer(info: dict, progress=None) -> Path:
    """Download the release's installer to %TEMP% and verify its size and SHA-256 digest.

    Refuses to return a file it could not verify (GitHub publishes a sha256 digest per asset)."""
    asset = info.get("asset") or {}
    url = str(asset.get("browser_download_url") or "")
    if not url.startswith(f"{REPO_URL}/releases/download/"):
        raise RuntimeError("unexpected download URL")
    digest = str(asset.get("digest") or "")
    if not digest.startswith("sha256:"):
        raise RuntimeError("the release has no checksum - download it manually from the release page")
    tag = re.sub(r"[^0-9A-Za-z._-]+", "_", str(info.get("tag") or "latest"))
    dest = Path(tempfile.gettempdir()) / f"SabljaFitnessApp-Setup-{tag}.exe"
    part = dest.with_suffix(".part")
    h = hashlib.sha256()
    total, done = int(asset.get("size") or 0), 0
    try:
        import httpx
        with httpx.stream("GET", url, headers=_UA, timeout=120, follow_redirects=True) as r:
            r.raise_for_status()
            with open(part, "wb") as f:
                for chunk in r.iter_bytes(1 << 16):
                    f.write(chunk)
                    h.update(chunk)
                    done += len(chunk)
                    if progress and total:
                        progress(done / total)
        if total and part.stat().st_size != total:
            raise RuntimeError("download size does not match the release")
        if h.hexdigest() != digest.split(":", 1)[1].lower():
            raise RuntimeError("download checksum does not match the release")
        os.replace(part, dest)
    finally:
        part.unlink(missing_ok=True)
    return dest


def backup_before_update(tag: str) -> Path | None:
    """Consistent copy of app.db into <data>/backups before an installer runs."""
    if not DB_PATH.exists():
        return None
    dest = DATA_DIR / "backups" / f"app-before-{re.sub(r'[^0-9A-Za-z._-]+', '_', tag)}.db"
    dest.parent.mkdir(parents=True, exist_ok=True)
    src, dst = sqlite3.connect(DB_PATH), sqlite3.connect(dest)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return dest


def run_installer(path: Path) -> None:
    os.startfile(str(path))  # Windows only; the app closes itself right after


# ---- bug reports ---------------------------------------------------------------------------
def diagnostics(db=None) -> str:
    """Technical context for a report - no food log, body data or photos."""
    lines = [
        f"App version: {APP_VERSION}",
        f"Build: {'installed' if is_installed() else 'packaged' if is_packaged() else 'source'}",
        f"OS: {platform.platform()}",
        f"Python: {platform.python_version()}",
    ]
    if db is not None:
        try:
            s = db.get_settings()
            lines.append(f"Window mode: {s.get('window_mode', 'normal')}")
            lines.append("Food databases: " + ", ".join(f"{src} ({n:,})" for src, n in db.foods_by_source()))
        except Exception as e:  # diagnostics must never break the report
            lines.append(f"(db info unavailable: {e})")
    lines.append(f"Generated: {datetime.now():%Y-%m-%d %H:%M}")
    return "\n".join(lines)


def format_report(kind: str, title: str, details: str, diag: str) -> str:
    return (f"[{kind}] {title.strip() or 'Report'}\n\n"
            f"{details.strip() or '(no details given)'}\n\n"
            f"--- Diagnostics ---\n{diag}\n")


def issue_url(kind: str, title: str, details: str, diag: str) -> str:
    body = f"{details.strip() or '(no details given)'}\n\n---\n### Diagnostics\n```\n{diag}\n```\n"
    return f"{REPO_URL}/issues/new?" + urlencode({"title": f"[{kind}] {title.strip() or 'Report'}", "body": body})
