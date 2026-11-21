"""Render exercise figures to PNG contact sheets with Pillow - for checking the drawings by eye.

    .venv/Scripts/python tools/preview_figures.py [out_dir] [filter]

Writes one sheet per muscle group (every step of every exercise) plus the body maps.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from calorie_app import figure, figure_png, lifting  # noqa: E402

draw_prims = figure_png.draw


def sheet(items, cols=3) -> Image.Image:
    """items: [(label, image)]"""
    cw, ch = figure.W, figure.H + 18
    rows = (len(items) + cols - 1) // cols
    out = Image.new("RGB", (cols * cw, rows * ch), "#F4F6F7")
    d = ImageDraw.Draw(out)
    font = ImageFont.load_default()
    for i, (label, img) in enumerate(items):
        x, y = (i % cols) * cw, (i // cols) * ch
        out.paste(img, (x, y + 16))
        d.text((x + 4, y + 2), label[:38], fill="black", font=font)
    return out


def main() -> None:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("build/figures")
    filt = sys.argv[2].lower() if len(sys.argv) > 2 else ""
    out_dir.mkdir(parents=True, exist_ok=True)
    groups: dict[str, list] = {}
    for e in lifting.EXERCISES:
        if filt and filt not in e.key and filt not in e.group:
            continue
        for i, (caption, pose) in enumerate(e.steps, 1):
            img = draw_prims(figure.render(pose, e.primary, e.secondary))
            groups.setdefault(e.group, []).append((f"{e.name} {i}", img))
    for g, items in groups.items():
        for n in range(0, len(items), 15):  # 5 exercises (rows) per page
            path = out_dir / f"{g}_{n // 15 + 1}.png"
            sheet(items[n:n + 15]).save(path)
            print(path)
    if not filt:
        from calorie_app import bodymap
        imgs = [(m, draw_prims(bodymap.render([m], []), bodymap.W, bodymap.H))
                for m in lifting.MUSCLES]
        sheet(imgs, cols=6).save(out_dir / "bodymap.png")


if __name__ == "__main__":
    main()
