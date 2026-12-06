"""Sablja Fitness App - Android entry point (phone screens in calorie_app/mobile/).

Run on the PC:  .venv\\Scripts\\python mobile_main.py
Build the APK:  see .agents/skills/release/SKILL.md (flet build apk --module-name mobile_main)
"""

import flet as ft


async def main(page: ft.Page) -> None:
    from calorie_app.mobile.app import main as app_main
    await app_main(page)


if __name__ == "__main__":
    ft.run(main)
