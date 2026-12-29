"""Windows app 2.0 (calorie_app/desktop): the phone screens in a PC window, wide and Mini."""

from datetime import date

import flet as ft
import pytest

from tests.test_mobile import check_tree, ctx  # noqa: F401  (fixture)


class Window:
    def __init__(self):
        self.full_screen = self.title_bar_hidden = self.title_bar_buttons_hidden = False
        self.always_on_top = self.maximized = self.minimized = False
        self.width = self.height = None


@pytest.fixture
def desk(ctx):  # noqa: F811
    from calorie_app.desktop.shell import DesktopShell
    ctx.page.width = 1320
    ctx.page.window = Window()
    s = DesktopShell(ctx.page, ctx)
    ctx.on_data_changed(s.refresh_all)
    s.build()
    yield s
    from calorie_app.mobile import kit
    kit.MOUSE = False   # the phone tests that run later swipe, they don't click


def _frame_row(screen):
    return screen.frame.body.controls[-1]


def test_wide_window_two_columns_and_panel(desk, ctx):  # noqa: F811
    from calorie_app.mobile.log_food import LogFoodScreen
    for i in range(6):
        desk.select(i)
        tab = desk.tab(i)
        assert tab.frame.wide, i
        if i != 4:   # Insights is one page
            assert isinstance(_frame_row(tab), ft.Row), i   # two columns
        ctx.page.update()
    desk.select(0)
    desk.push(LogFoodScreen(ctx, day=date.today(), meal="lunch"))
    ctx.page.update()
    assert desk.tab(0).frame.wide   # 1320 px: still room for two columns next to the panel
    desk.pop()
    assert not desk.stack


def test_full_pages_and_more(desk, ctx):  # noqa: F811
    desk.select(5)
    more = desk.tab(5)
    more._open_foods()
    assert desk.stack[-1].full
    ctx.page.update()
    desk.pop()
    more._open_settings_page()
    ctx.page.update()
    desk.pop()
    more._open_goals()
    ctx.page.update()
    more._open_settings("about")
    assert not getattr(desk.stack[-1], "full", False)
    desk.close_all()
    more._window("mini")
    assert ctx.page.window.width == 460 and ctx.db.get_settings()["window_mode"] == "mini"
    ctx.db.set_setting("window_mode", "borderless")   # an option of older versions
    assert desk.mode == "normal"
    more._window("normal")
    assert ctx.page.window.title_bar_hidden and ctx.page.window.width == 1320
    ctx.page.update()
    desk.set_on_top(True)
    assert ctx.page.window.always_on_top


def test_mini_window_is_phone_layout(desk, ctx):  # noqa: F811
    ctx.page.width = 460
    desk.on_resize()
    assert ctx.page.navigation_bar is not None
    assert not desk.tab(0).frame.wide
    desk.select(1)
    desk.tab(1)._open_program()
    ctx.page.update()
    desk.pop()
    ctx.page.width = 1600
    desk.on_resize()
    assert ctx.page.navigation_bar is None and desk.tab(1).frame.wide


def test_progress_day_opens_today(desk, ctx):  # noqa: F811
    desk.select(3)
    desk.open_day(date.today())
    assert desk.index == 0 and not desk.stack
