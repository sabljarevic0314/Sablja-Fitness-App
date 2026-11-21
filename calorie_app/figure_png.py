"""Rasterise figure primitives to PNG bytes with Pillow (cached). Used by the UI and tools/preview_figures.py."""

from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

from . import bodymap, figure, lifting
from .config import PROJECT_ROOT

SS = 3  # supersampling factor for smooth edges


def draw(prims, w: int = figure.W, h: int = figure.H, scale: float = 1.0, bg: str | None = "white") -> Image.Image:
    """bg None = transparent RGBA."""
    k = SS * scale
    img = Image.new("RGBA", (int(w * k), int(h * k)), (0, 0, 0, 0)) if bg is None else         Image.new("RGB", (int(w * k), int(h * k)), bg)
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


EXERCISE_ART = PROJECT_ROOT / "assets" / "exercises"   # optional <key>.png: 3 panels side by side, one per step
BODY3D = PROJECT_ROOT / "assets" / "exercises3d"       # <key>_<step>.png + .json from tools/blender/render_exercises.py


def _compose_3d(exercise_key: str, step: int, scale: float) -> Image.Image | None:
    """2D equipment behind + the rendered 3D body + 2D equipment in front (attached to the 3D hands)."""
    png, js = BODY3D / f"{exercise_key}_{step}.png", BODY3D / f"{exercise_key}_{step}.json"
    if not png.exists() or not js.exists():
        return None
    import json
    pose = lifting.BY_KEY[exercise_key].steps[step][1]
    j = dict(figure.resolve(pose))
    j.update({k: tuple(v) for k, v in json.loads(js.read_text()).items()})
    back, front = figure._props(pose.props, j)
    floor = [("line", 4, figure.GROUND + 3, figure.W - 4, figure.GROUND + 3, 3, figure.FLOOR)] if pose.floor else []
    w, h = round(figure.W * scale), round(figure.H * scale)
    img = draw([figure._shift(p) for p in floor + back], scale=scale).convert("RGBA")
    body_img = Image.open(png).convert("RGBA").resize((w, h), Image.LANCZOS)
    img.alpha_composite(body_img)
    if front:
        img.alpha_composite(draw([figure._shift(p) for p in front], scale=scale, bg=None))
    return img.convert("RGB")


def art_path(exercise_key: str) -> Path | None:
    for ext in ("png", "webp", "jpg", "jpeg"):
        p = EXERCISE_ART / f"{exercise_key}.{ext}"
        if p.exists():
            return p
    return None


def _is_bg(px, ref) -> bool:
    return sum(abs(a - b) for a, b in zip(px[:3], ref[:3])) < 40


def split_panels(img: Image.Image, n: int = 3) -> list[Image.Image]:
    """Cut an n-panel strip into panels: at the background gaps nearest the equal-width cut lines, then trim
    each panel to its content (+ margin) so figures are centred whatever spacing the generator used."""
    img = img.convert("RGB")
    w, h = img.size
    small = img.resize((min(w, 600), max(1, round(h * min(w, 600) / w))))
    sw, sh = small.size
    d = small.load()
    ref = d[1, 1]
    busy = [sum(not _is_bg(d[x, y], ref) for y in range(sh)) for x in range(sw)]
    cuts = [0]
    for k in range(1, n):
        target = round(sw * k / n)
        lo, hi = max(cuts[-1] + 1, target - sw // (3 * n)), min(sw - 1, target + sw // (3 * n))
        best = min(range(lo, hi + 1), key=lambda x: (busy[x], abs(x - target)))
        cuts.append(best)
    cuts.append(sw)
    panels = []
    for x0, x1 in zip(cuts, cuts[1:]):
        p = img.crop((round(x0 * w / sw), 0, round(x1 * w / sw), h))
        diff = Image.eval(p.convert("L"), lambda v, r=round(sum(ref) / 3): 255 if abs(v - r) > 14 else 0)
        box = diff.getbbox()
        if box:
            m = round(0.06 * max(box[2] - box[0], box[3] - box[1]))
            p = p.crop((max(0, box[0] - m), max(0, box[1] - m), min(p.width, box[2] + m), min(p.height, box[3] + m)))
        panels.append(p)
    return panels


@lru_cache(maxsize=32)
def _art_panels(exercise_key: str) -> tuple:
    p = art_path(exercise_key)
    return tuple(split_panels(Image.open(p), len(lifting.BY_KEY[exercise_key].steps))) if p else ()


def _fit(panel: Image.Image, w: int, h: int) -> Image.Image:
    """Letterbox a panel onto a white w x h canvas (same box as the drawn figures)."""
    k = min(w / panel.width, h / panel.height)
    im = panel.resize((max(1, round(panel.width * k)), max(1, round(panel.height * k))), Image.LANCZOS)
    out = Image.new("RGB", (w, h), "white")
    out.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return out


@lru_cache(maxsize=512)
def step_png(exercise_key: str, step: int, scale: float = 1.0) -> bytes:
    """Picture of one exercise step: the generated illustration if assets/exercises has one, else the drawn figure."""
    img3d = _compose_3d(exercise_key, step, scale)
    if img3d is not None:
        return _png(img3d)
    panels = _art_panels(exercise_key)
    if step < len(panels):
        return _png(_fit(panels[step], round(figure.W * scale), round(figure.H * scale)))
    e = lifting.BY_KEY[exercise_key]
    return _png(draw(figure.render(e.steps[step][1], e.primary, e.secondary), scale=scale))


@lru_cache(maxsize=256)
def bodymap_png(primary: tuple[str, ...], secondary: tuple[str, ...], width: int = 480) -> bytes:
    return _png(bodymap.image(primary, secondary, width=width))
