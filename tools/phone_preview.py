"""Serve the phone app (calorie_app/mobile) to a browser at http://localhost:8555 for testing at phone size.

Uses its own data folder (build/preview_data), never your real data. Needs `pip install flet-web==1.1.2`.
Run:  .venv\\Scripts\\python tools\\phone_preview.py   (Ctrl+C to stop)
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SABLJA_DATA_DIR", str(ROOT / "build" / "preview_data"))
os.environ.setdefault("SABLJA_NO_AUTO_DOWNLOAD", "1")
os.environ.setdefault("FLET_FORCE_WEB_SERVER", "true")  # serve to a browser, open no window

import flet as ft  # noqa: E402


async def main(page: ft.Page) -> None:
    from calorie_app.mobile.app import main as app_main
    await app_main(page)


if __name__ == "__main__":
    ft.run(main, view=ft.AppView.WEB_BROWSER, port=int(os.environ.get("PORT", "8555")), assets_dir=str(ROOT / "assets"))
