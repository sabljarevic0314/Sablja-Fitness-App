"""Rasterise figure primitives to PNG bytes with Pillow (cached). Used by the UI and tools/preview_figures.py."""

from __future__ import annotations

import io
from functools import lru_cache

from PIL import Image, ImageDraw

from . import bodymap, figure, lifting

SS = 3  # supersampling factor for smooth edges


def draw(prims, w: int = figure.W, h: int = figure.H, scale: float = 1.0, bg: str = "white") -> Image.Image:
    k = SS * scale
    img = Image.new("RGB", (int(w * k), int(h * k)), bg)
    d = ImageDraw.Draw(img)
    for p in prims:
        kind = p[0]
        if kind == "poly":
            pts = [(x * k, y * k) for x, y in p[1]]
            if len(pts) >= 3:
                if len(p) > 3 and p[3]:
                    d.polygon(pts, fill=p[2], outline=p[3], width=max(1, int(p[4] * k)))
                else:
                    d.polygon(pts, fill=p[2])
            continue
        if kind in ("cap", "line"):
            _, x1, y1, x2, y2, wd, col = p
            d.line([(x1 * k, y1 * k), (x2 * k, y2 * k)], fill=col, width=max(1, int(wd * k)))
            if kind == "cap":
                r = wd * k / 2
                for x, y in ((x1, y1), (x2, y2)):
                    d.ellipse([x * k - r, y * k - r, x * k + r, y * k + r], fill=col)
        elif kind == "circle":
            _, cx, cy, r, fill, outline, ow = p
            d.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=fill,
                      outline=outline if ow else None, width=int(ow * k))
        elif kind == "oval":
            _, x, y, ow_, oh, fill, outline, olw = p
            d.ellipse([x * k, y * k, (x + ow_) * k, (y + oh) * k], fill=fill, outline=outline if olw else None,
                      width=int(olw * k))
        elif kind == "rect":
            _, x, y, rw, rh, fill, outline, ow, rad = p
            d.rounded_rectangle([x * k, y * k, (x + rw) * k, (y + rh) * k], radius=rad * k, fill=fill,
                                outline=outline if ow else None, width=int(ow * k))
    return img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


@lru_cache(maxsize=512)
def step_png(exercise_key: str, step: int, scale: float = 1.0) -> bytes:
    e = lifting.BY_KEY[exercise_key]
    return _png(draw(figure.render(e.steps[step][1], e.primary, e.secondary), scale=scale))


@lru_cache(maxsize=256)
def bodymap_png(primary: tuple[str, ...], secondary: tuple[str, ...], scale: float = 1.0) -> bytes:
    return _png(draw(bodymap.render(primary, secondary), bodymap.W, bodymap.H, scale=scale))
