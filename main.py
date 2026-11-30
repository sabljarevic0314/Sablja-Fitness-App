"""Sablja Fitness App - entry point.

Run:  .venv\\Scripts\\python main.py
"""

import flet as ft


async def main(page: ft.Page) -> None:
    from calorie_app.ui.app import main as app_main
    await app_main(page)


if __name__ == "__main__":
    ft.run(main)
