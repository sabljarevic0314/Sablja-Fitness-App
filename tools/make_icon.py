"""Generate the app icon (sabre-skewer "S") as PNG + multi-size Windows .ico.

    .venv/Scripts/python tools/make_icon.py

Design: orange rounded square, bold white S, a curved sabre used as a kebab skewer crossing it
diagonally. Sizes <= 48 px get a simplified drawing (fewer, chunkier pieces) so it stays legible.
Requires Pillow (dev-only dependency).
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
FONT = Path(r"C:\Windows\Fonts\seguibl.ttf")  # Segoe UI Black

ORANGE_TOP = (255, 145, 36)
ORANGE_BOTTOM = (226, 64, 14)
GOLD, GOLD_DARK = (255, 200, 61), (214, 146, 18)
STEEL, STEEL_DARK = (246, 247, 250), (196, 202, 212)
MEAT, MEAT_LIGHT, MEAT_MARK = (122, 60, 30), (152, 84, 46), (84, 38, 16)
PEPPER, PEPPER_LIGHT = (88, 182, 60), (126, 211, 90)
TOMATO, GRIP = (232, 66, 56), (52, 34, 28)


def _gradient(size: int) -> Image.Image:
    """Diagonal top-left -> bottom-right gradient."""
    g = Image.linear_gradient("L").resize((size * 2, size * 2)).rotate(45, resample=Image.BICUBIC)
    g = g.crop((size // 2, size // 2, size // 2 + size, size // 2 + size))
    return Image.composite(Image.new("RGB", (size, size), ORANGE_BOTTOM),
                           Image.new("RGB", (size, size), ORANGE_TOP), g)


def _skewer(S: int, simple: bool) -> Image.Image:
    """Skewer drawn horizontally (tip left, hilt right) in 1024-unit coords, then rotated 45 deg."""
    k = S / 1024
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy = 512, 512

    def P(x, y):  # local -> pixel
        return ((cx + x) * k, (cy + y) * k)

    tip, guard = -390, 190
    half = 24 if simple else 15

    def curve(x):  # gentle sabre curve: 0 at the guard, rising towards the tip
        t = (guard - x) / (guard - tip)
        return -38 * t * t

    # blade (two-tone: bright spine, darker edge) with a pointed tip
    xs = list(range(tip + 50, guard + 1, 10))
    top = [P(x, curve(x) - half) for x in xs]
    bottom = [P(x, curve(x) + half) for x in reversed(xs)]
    tip_pt = P(tip, curve(tip) - half * 0.4)
    d.polygon([tip_pt, *top, *bottom], fill=STEEL)
    d.polygon([tip_pt, *[P(x, curve(x)) for x in xs], *bottom], fill=STEEL_DARK)

    # food pieces along the blade
    def meat(x, s):
        y = curve(x)
        r = s * 0.2
        d.rounded_rectangle([P(x - s / 2, y - s / 2), P(x + s / 2, y + s / 2)], radius=r * k, fill=MEAT)
        if not simple:
            i = s * 0.36
            d.rounded_rectangle([P(x - i - 6, y - i - 6), P(x + i - 10, y + i - 10)], radius=r * 0.8 * k,
                                fill=MEAT_LIGHT)
            for dx in (-s * 0.17, s * 0.17):  # grill marks (look diagonal after rotation)
                d.line([P(x + dx, y - s * 0.3), P(x + dx, y + s * 0.3)], fill=MEAT_MARK, width=int(13 * k))

    def pepper(x, w, h):
        y = curve(x)
        d.rounded_rectangle([P(x - w / 2, y - h / 2), P(x + w / 2, y + h / 2)], radius=w * 0.42 * k, fill=PEPPER)
        if not simple:
            d.rounded_rectangle([P(x - w * 0.18, y - h * 0.38), P(x + w * 0.12, y + h * 0.3)],
                                radius=w * 0.2 * k, fill=PEPPER_LIGHT)

    def tomato(x, r):
        y = curve(x)
        d.ellipse([P(x - r, y - r), P(x + r, y + r)], fill=TOMATO)
        if not simple:
            d.ellipse([P(x - r * 0.55, y - r * 0.6), P(x - r * 0.1, y - r * 0.25)], fill=(255, 255, 255, 150))

    if simple:
        meat(-230, 150); pepper(-75, 70, 150); meat(80, 150)
    else:
        meat(-250, 122); tomato(-140, 50); meat(-30, 122); pepper(80, 58, 126)

    # hilt: cross-guard, grip with gold bands, pommel, knuckle-bow
    gw = 30 if simple else 26
    gh = 82 if simple else 74
    d.rounded_rectangle([P(guard, -gh), P(guard + gw, gh)], radius=10 * k, fill=GOLD)
    grip_end = guard + gw + (95 if simple else 110)
    gr = 26 if simple else 20
    d.rounded_rectangle([P(guard + gw - 2, -gr), P(grip_end, gr)], radius=6 * k, fill=GRIP)
    if not simple:
        for bx in range(guard + gw + 22, grip_end - 10, 30):
            d.line([P(bx - 8, -gr + 2), P(bx + 8, gr - 2)], fill=GOLD_DARK, width=int(6 * k))
    pr = 28 if simple else 22
    d.ellipse([P(grip_end - 4, -pr), P(grip_end - 4 + 2 * pr, pr)], fill=GOLD)
    # knuckle-bow: quadratic curve from bottom of the guard to the pommel
    p0, p1, p2 = (guard + gw / 2, gh - 6), ((guard + grip_end) / 2 + 10, gh + 70), (grip_end + pr - 6, pr - 4)
    pts = []
    for i in range(31):
        t = i / 30
        pts.append(P((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                     (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]))
    d.line(pts, fill=GOLD, width=int((24 if simple else 18) * k), joint="curve")

    return layer.rotate(45, resample=Image.BICUBIC, center=(cx * k, cy * k))


def render(size: int) -> Image.Image:
    simple = size <= 48
    S = max(size * 4, 1024)  # supersample, then downscale for clean anti-aliasing
    k = S / 1024
    margin, radius = (24, 210) if simple else (56, 230)

    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([margin * k, margin * k, S - margin * k, S - margin * k],
                                           radius=radius * k, fill=255)
    img.paste(_gradient(S), (0, 0), mask)

    # the S, with a soft shadow for depth
    font = ImageFont.truetype(str(FONT), int((860 if simple else 760) * k))
    pos = (S / 2, S / 2 + (0 if simple else 10 * k))
    sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((pos[0], pos[1] + 14 * k), "S", font=font, anchor="mm", fill=(120, 30, 0, 90))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(12 * k)))
    ImageDraw.Draw(img).text(pos, "S", font=font, anchor="mm", fill=(255, 255, 255, 255))

    # skewer with a drop shadow so it separates from the white S
    sk = _skewer(S, simple)
    shadow = Image.new("RGBA", (S, S), (90, 25, 0, 0))
    shadow.putalpha(sk.getchannel("A").point(lambda a: a * 0.45))
    shadow = shadow.filter(ImageFilter.GaussianBlur(10 * k))
    img.alpha_composite(shadow, (int(8 * k), int(14 * k)))
    img.alpha_composite(sk)

    img.putalpha(Image.composite(img.getchannel("A"), Image.new("L", (S, S), 0), mask))  # clip to the tile
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    big = render(1024)
    big.save(OUT / "icon.png")
    sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = {s: render(s) for s in sizes}
    frames[256].save(OUT / "icon.ico", sizes=[(s, s) for s in sizes],
                     append_images=[frames[s] for s in sizes if s != 256])
    # preview sheet
    sheet = Image.new("RGBA", (1024 + 40 + 256 + 20, 1024), (255, 255, 255, 255))
    sheet.alpha_composite(big, (0, 0))
    y = 20
    for s in (256, 64, 48, 32, 24, 16):
        sheet.alpha_composite(frames[s], (1064, y))
        y += s + 20
    sheet.save(ROOT / "tools" / "icon_preview.png")
    print("wrote", ", ".join(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main()
