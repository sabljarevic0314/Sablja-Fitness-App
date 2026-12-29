"""Paths and constants shared across the app."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
IS_ANDROID = sys.platform == "android"
if IS_ANDROID and os.environ.get("FLET_APP_STORAGE_TEMP"):
    tempfile.tempdir = os.environ["FLET_APP_STORAGE_TEMP"]  # the app's own cache folder

APP_NAME = "Sablja Fitness"
DATA_FOLDER = AUTOSTART_NAME = "Sablja Fitness App"   # its earlier name: never change, people's data and settings are there
LEGACY_APP_NAME = "Sablja Calorie Counter"   # name up to v1.0.0; its data folder is moved on first start
EXE_NAME = "sablja-fitness-app.exe"         # = pyproject name; installer/setup.iss AppExe
APP_VERSION = "2.1.0"
REPO_URL = "https://github.com/sabljarevic0314/Sablja-Fitness-App"
GITHUB_API = "https://api.github.com/repos/sabljarevic0314/Sablja-Fitness-App/releases/latest"
UPDATE_ASSET = "SabljaFitness-Setup.exe"  # what the updater looks for; earlier copies look for SabljaFitnessApp-Setup.exe, so releases carry both
UPDATE_REGISTRY_KEY = r"Software\SabljaFitnessApp"  # written by installer/setup.iss

# Donation links (label, url). The first one is the heart button in the header; all are listed in
# Settings -> Support. Entries with an empty url are hidden.
DONATE_LINKS: list[tuple[str, str]] = [
    ("Ko-fi", "https://ko-fi.com/sabljarevic"),
]
DONATE_URL = next((url for _, url in DONATE_LINKS if url), "")


def _default_data_dir() -> Path:
    if IS_ANDROID:  # the app's private storage: kept across APK updates, deleted on uninstall
        return Path(os.environ.get("FLET_APP_STORAGE_DATA") or Path.home()) / DATA_FOLDER
    # Packaged build (`flet build windows`): the Flutter host starts Python with FLET_APP_STORAGE_DATA set
    # and the program folder is read-only, so keep user data in %LOCALAPPDATA%. Dev checkout: ./data.
    if os.environ.get("FLET_APP_STORAGE_DATA") or getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local"))
        new, old = base / DATA_FOLDER, base / LEGACY_APP_NAME
        if not new.exists() and old.is_dir():
            try:
                old.rename(new)           # keep the user's data across the rename from Sablja Calorie Counter
            except OSError:
                return old                # e.g. old version still running: keep using the old folder
        return new
    return PROJECT_ROOT / "data"


# All user data lives here. Override with SABLJA_DATA_DIR (e.g. for tests or demos).
DATA_DIR = Path(os.environ.get("SABLJA_DATA_DIR") or _default_data_dir())
DB_PATH = DATA_DIR / "app.db"
RAW_DIR = DATA_DIR / "raw"
# Pre-imported openly licensed food databases, built by tools/build_seed.py and shipped with the app.
SEED_PATH = PROJECT_ROOT / "seed" / "foods_seed.db"

# Meals, in display order. Keys are stored in the database - don't rename them.
MEALS: list[tuple[str, str, str]] = [
    # key, label, icon name (ft.Icons attribute)
    ("breakfast", "Breakfast", "FREE_BREAKFAST"),
    ("snack1", "Morning snack", "APPLE"),
    ("lunch", "Lunch", "LUNCH_DINING"),
    ("snack2", "Afternoon snack", "COOKIE"),
    ("dinner", "Dinner", "DINNER_DINING"),
]
MEAL_KEYS = [m[0] for m in MEALS]
MEAL_LABELS = {k: label for k, label, _ in MEALS}

PHOTOS_DIR = DATA_DIR / "photos"  # journal photos (copied here, referenced relatively)
