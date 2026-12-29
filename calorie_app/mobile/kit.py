"""Phone design kit: one compact type scale, spacing and the few building blocks every phone screen uses.
Colours come from the theme (teal light / orange night), so every piece works in both."""

from __future__ import annotations

import flet as ft

ACCENT = ft.Colors.PRIMARY
ON_ACCENT = ft.Colors.ON_PRIMARY
SOFT = ft.Colors.PRIMARY_CONTAINER          # light accent fill (chips, small buttons)
ON_SOFT = ft.Colors.ON_PRIMARY_CONTAINER
CARD = ft.Colors.SURFACE_CONTAINER_LOW
MUTED = ft.Colors.ON_SURFACE_VARIANT
LINE = ft.Colors.OUTLINE_VARIANT

# type scale (px): title 20, heading 16, body 15, small 13, tiny 11
TITLE, HEAD, BODY, SMALL, TINY = 20, 16, 15, 13, 11
GAP = 12           # between cards
PAD = 16           # screen side padding
TOUCH = 44         # smallest touch target
MOUSE = False      # the PC window sets this: a mouse can't swipe, so sideways rows show a scrollbar or wrap


def side_scroll() -> ft.ScrollMode:
    """Sideways rows: swiped on the phone (no bar), dragged by a visible scrollbar on the PC."""
    return ft.ScrollMode.ALWAYS if MOUSE else ft.ScrollMode.HIDDEN


def pc_words(value):
    """'Tap a day' reads 'Click a day' in the PC window."""
    if MOUSE and isinstance(value, str) and "ap" in value:
        import re
        value = re.sub(r"\b([Tt])ap\b", lambda m: "Click" if m.group(1) == "T" else "click", value)
    return value


def text(value, size: int = BODY, weight=None, color=None, **kw) -> ft.Text:
    return ft.Text(pc_words(value), size=size, weight=weight, color=color, **kw)


def bold(value, size: int = BODY, **kw) -> ft.Text:
    return text(value, size, ft.FontWeight.W_600, **kw)


def muted(value, size: int = SMALL, **kw) -> ft.Text:
    return text(value, size, color=MUTED, **kw)


def card(*controls: ft.Control, padding=14, spacing: int = 10, on_click=None) -> ft.Container:
    return ft.Container(ft.Column(list(controls), spacing=spacing, tight=True), padding=padding,
                        border_radius=16, bgcolor=CARD, on_click=on_click, ink=on_click is not None)


def list_card(rows: list[ft.Control], title: str | None = None) -> ft.Container:
    """A card of full-width rows separated by thin lines (no padding of its own)."""
    items: list[ft.Control] = []
    if title:
        items.append(ft.Container(muted(title, weight=ft.FontWeight.W_600), padding=ft.Padding.only(left=14, top=10, right=14, bottom=2)))
    for i, r in enumerate(rows):
        if i:
            items.append(ft.Divider(height=1, thickness=1, color=LINE))
        items.append(r)
    return ft.Container(ft.Column(items, spacing=0, tight=True), border_radius=16, bgcolor=CARD,
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS)


def row(title: str, sub: str | None = None, *, on_click=None, trailing: ft.Control | None = None,
        leading: ft.Control | None = None, chevron: bool | None = None) -> ft.Container:
    """A list row: title, optional subtitle, optional trailing control; chevron when it opens a page."""
    texts: list[ft.Control] = [bold(title, BODY, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)]
    if sub:
        texts.append(muted(sub, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS))
    parts: list[ft.Control] = [leading] if leading else []
    parts.append(ft.Column(texts, spacing=1, tight=True, expand=True))
    if trailing:
        parts.append(trailing)
    if chevron if chevron is not None else (on_click is not None and trailing is None):
        parts.append(ft.Icon(ft.Icons.CHEVRON_RIGHT, size=20, color=MUTED))
    return ft.Container(ft.Row(parts, spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        padding=ft.Padding.symmetric(horizontal=14, vertical=10), on_click=on_click,
                        ink=on_click is not None)


def chip(label: str, selected: bool = False, on_click=None, icon=None) -> ft.Container:
    content: list[ft.Control] = []
    if icon:
        content.append(ft.Icon(icon, size=14, color=ON_ACCENT if selected else ON_SOFT))
    content.append(text(label, SMALL, ft.FontWeight.W_600, ON_ACCENT if selected else None, no_wrap=True))
    look = dict(border_radius=17, on_click=on_click, ink=True, bgcolor=ACCENT if selected else ft.Colors.SURFACE,
                border=ft.Border.all(1, ACCENT if selected else LINE))
    if MOUSE:   # wrapped on the PC: a centred container would stretch over the whole line, so size by padding
        return ft.Container(ft.Row(content, spacing=4, tight=True), padding=ft.Padding.symmetric(horizontal=14,
                            vertical=7), **look)
    return ft.Container(ft.Row(content, spacing=4, tight=True), height=34,
                        padding=ft.Padding.symmetric(horizontal=12), alignment=ft.Alignment.CENTER, **look)


def chips(items: list[ft.Control], scroll: bool = True) -> ft.Row:
    """One line of chips that scrolls sideways (never wraps into a second, misaligned line)."""
    wrap = MOUSE or not scroll   # a mouse can't swipe: wrap instead of showing a scrollbar
    return ft.Row(items, spacing=6, run_spacing=6, scroll=None if wrap else side_scroll(), wrap=wrap)


def segmented(options: list[tuple[str, str]], value: str, on_pick) -> ft.Container:
    """Small pill switch, e.g. Light / Night / Auto. Labels never wrap."""
    segs = [ft.Container(text(label, SMALL, ft.FontWeight.W_600, no_wrap=True), height=30,
                         padding=ft.Padding.symmetric(horizontal=12), border_radius=15, ink=True,
                         alignment=ft.Alignment.CENTER, bgcolor=ft.Colors.SURFACE if key == value else None,
                         on_click=lambda e, k=key: on_pick(k))
            for key, label in options]
    return ft.Container(ft.Row(segs, spacing=0, tight=True), padding=3, border_radius=18,
                        bgcolor=ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE))


def soft_button(label: str, on_click, icon=None) -> ft.Container:
    content: list[ft.Control] = [ft.Icon(icon, size=16, color=ON_SOFT)] if icon else []
    content.append(text(label, SMALL, ft.FontWeight.W_600, ON_SOFT, no_wrap=True))
    row = ft.Row(content, spacing=4, tight=True)
    if MOUSE:   # a centred container stretches over a whole wrapped line: size it by its padding instead
        return ft.Container(row, padding=ft.Padding.symmetric(horizontal=16, vertical=9), border_radius=18,
                            bgcolor=SOFT, on_click=on_click, ink=True)
    return ft.Container(row, height=36, alignment=ft.Alignment.CENTER,
                        padding=ft.Padding.symmetric(horizontal=14), border_radius=18, bgcolor=SOFT,
                        on_click=on_click, ink=True)


def primary_button(label: str, on_click, disabled: bool = False) -> ft.FilledButton:
    return ft.FilledButton(label, on_click=on_click, disabled=disabled, height=48, width=float("inf"),
                           style=ft.ButtonStyle(text_style=ft.TextStyle(size=HEAD, weight=ft.FontWeight.W_700),
                                                shape=ft.RoundedRectangleBorder(radius=24)))


def round_button(icon, on_click, filled: bool = False, tooltip: str | None = None, size: int = 40):
    return ft.Container(ft.Icon(icon, size=20, color=ON_ACCENT if filled else None), width=size, height=size,
                        border_radius=size / 2, alignment=ft.Alignment.CENTER, on_click=on_click, ink=True,
                        bgcolor=ACCENT if filled else ft.Colors.SURFACE, tooltip=tooltip,
                        border=None if filled else ft.Border.all(1, LINE))


def stepper(value_text: str, sub: str | None, on_less, on_more) -> ft.Row:
    middle: list[ft.Control] = [text(value_text, 22, ft.FontWeight.W_700)]
    if sub:
        middle.append(muted(sub, 12))
    return ft.Row([round_button(ft.Icons.REMOVE, on_less, tooltip="Less"),
                   ft.Column(middle, spacing=0, tight=True, expand=True,
                             horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                   round_button(ft.Icons.ADD, on_more, filled=True, tooltip="More")],
                  vertical_alignment=ft.CrossAxisAlignment.CENTER)


def search_box(hint: str, value: str = "", on_change=None, on_click=None, autofocus: bool = False) -> ft.Control:
    """Large rounded search field. With on_click (and no on_change) it is a button that opens search."""
    if on_click is not None:
        return ft.Container(ft.Row([ft.Icon(ft.Icons.SEARCH, size=20, color=ACCENT), muted(hint, BODY)], spacing=10),
                            height=48, padding=ft.Padding.symmetric(horizontal=14), border_radius=24,
                            bgcolor=CARD, border=ft.Border.all(1, LINE), on_click=on_click, ink=True)
    field = ft.TextField(value=value, hint_text=hint, on_change=on_change, autofocus=autofocus, dense=True,
                         prefix_icon=ft.Icons.SEARCH, border_radius=24, text_size=BODY, filled=True, expand=True,
                         fill_color=CARD, border_color=ACCENT, focused_border_color=ACCENT,
                         content_padding=ft.Padding.symmetric(horizontal=14, vertical=12))
    return ft.Row([field])   # full width


def header(title: str, *actions: ft.Control, sub: str | None = None, on_back=None) -> ft.Row:
    """Screen header: optional back arrow, title (+ subtitle), actions on the right."""
    parts: list[ft.Control] = []
    if on_back:
        parts.append(ft.IconButton(ft.Icons.ARROW_BACK, on_click=on_back, tooltip="Back"))
    titles: list[ft.Control] = [text(title, TITLE, ft.FontWeight.W_700, max_lines=1,
                                     overflow=ft.TextOverflow.ELLIPSIS)]
    if sub:
        titles.append(muted(sub, 12, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS))
    if MOUSE:   # PC: the window has no Windows title bar, so the header moves it
        parts.append(ft.WindowDragArea(ft.Column(titles, spacing=0, tight=True), expand=True))
    else:
        parts.append(ft.Column(titles, spacing=0, tight=True, expand=True))
    parts += list(actions)
    return ft.Row(parts, spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER)


class Layout:
    """What a screen shows: header (fixed), body (scrolls), footer (main action, fixed at the bottom)."""

    def __init__(self, head, body, footer, scroll, side=None, top=None):
        self.head, self.body, self.footer, self.scroll = head, body, footer, scroll
        self.side = side or []
        self.top = top or []


def screen(head: ft.Control | None, body: list[ft.Control], footer: ft.Control | None = None,
           scroll: bool = True, side: list[ft.Control] | None = None, top: list[ft.Control] | None = None) -> Layout:
    """side: items of body that a wide PC window shows in a second column; top: items it shows full width above
    the columns (the phone ignores both and keeps body's order)."""
    return Layout(head, body, footer, scroll, side, top)


class Frame:
    """A screen's lasting skeleton. show() swaps only the contents, so the scroll position stays where
    it was when a button on the page is tapped (rebuilding the whole page would jump back to the top)."""

    def __init__(self):
        self.head = ft.Container(padding=ft.Padding.only(left=PAD - 4, top=8, right=PAD, bottom=4))
        self.foot = ft.Container(padding=ft.Padding.only(left=PAD, top=8, right=PAD, bottom=12))
        # one lasting body: swapping in a new scrolling Column after the first one renders blank
        self.body = ft.Column(spacing=GAP, expand=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.holder = ft.Container(self.body, padding=ft.Padding.symmetric(horizontal=PAD), expand=True)
        self.control = ft.Column([self.head, self.holder, self.foot], spacing=0, expand=True)
        self.to_top = False
        self.wide = False   # set by the PC window's shell: two columns, footer button not full width
        self.flex = (3, 2)  # PC window: main column : second column

    def show(self, layout: Layout, top: bool = False) -> None:
        """top=True: a new step, scroll back to the top after the next page.update() (see scroll_top)."""
        self.to_top = self.to_top or top
        self.head.content, self.head.visible = layout.head, layout.head is not None
        self.body.controls = list(layout.body)
        side, top = {id(c) for c in layout.side}, {id(c) for c in layout.top}
        if self.wide and side:
            main = [c for c in layout.body if id(c) not in side and id(c) not in top]
            col = dict(spacing=GAP, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
            self.body.controls = [*layout.top,
                                  ft.Row([ft.Column(main, expand=self.flex[0], **col),
                                          ft.Column(layout.side, expand=self.flex[1], **col)],
                                         spacing=GAP + 4, vertical_alignment=ft.CrossAxisAlignment.START)]
        self.body.scroll = ft.ScrollMode.AUTO if layout.scroll else None
        foot = layout.footer
        if self.wide and foot is not None:
            foot = ft.Row([ft.Container(foot, width=340)], alignment=ft.MainAxisAlignment.END)
        self.foot.content, self.foot.visible = foot, foot is not None

    def make_room(self, right: int) -> None:
        """PC window: keep the header's right end free for the window buttons."""
        self.head.padding = ft.Padding.only(left=PAD - 4, top=8, right=PAD + right, bottom=4)

    def scroll_top(self, page: ft.Page) -> None:
        """Call after page.update(): a new step starts at the top of the page."""
        if not self.to_top:
            return
        self.to_top = False

        async def go():
            try:
                await self.body.scroll_to(offset=0)
            except Exception:   # not on screen (yet)
                pass
        page.run_task(go)


def empty_note(msg: str) -> ft.Container:
    return ft.Container(muted(msg, BODY), padding=ft.Padding.symmetric(horizontal=14, vertical=16))


MEAL_SHORT = {"breakfast": "Breakfast", "snack1": "AM snack", "lunch": "Lunch", "snack2": "PM snack", "dinner": "Dinner"}


def meal_picker(selected: str, on_pick) -> ft.Container:
    """All five meals in one row of equal buttons - nothing hidden off-screen."""
    from ..config import MEAL_KEYS
    cells = [ft.Container(text(MEAL_SHORT[k], 12, ft.FontWeight.W_600, ON_ACCENT if k == selected else None,
                               no_wrap=True, text_align=ft.TextAlign.CENTER),
                          expand=True, height=36, alignment=ft.Alignment.CENTER, border_radius=10, ink=True,
                          bgcolor=ACCENT if k == selected else None, on_click=lambda e, k=k: on_pick(k))
             for k in MEAL_KEYS]
    return ft.Container(ft.Row(cells, spacing=2), padding=3, border_radius=13,
                        bgcolor=ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE))


def amount_text(x: float) -> str:
    """1, 2, 0.5, 1.5 - never 1.25 or 1.50."""
    return f"{round(x, 2):g}"
