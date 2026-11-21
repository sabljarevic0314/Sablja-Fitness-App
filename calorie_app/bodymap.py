"""Muscle map: the reference anatomy chart (front / side / back), recoloured per exercise.

Assets (assets/bodymap/, built by tools/build_bodymap.py from reference.png):
  labels.png - region id per pixel, ink.png - outline strength per pixel, mask.png - figure pixels.
Targeted muscles are filled orange (main) or peach (also worked); other muscles get a faint tint so the
anatomy stays readable; everything else stays white. Outlines are composited back with their original
anti-aliasing, so the result looks exactly like the chart.
"""

from __future__ import annotations

from functools import lru_cache

from PIL import Image

from .bodymap_regions import REGION_MUSCLES
from .config import PROJECT_ROOT

ASSETS = PROJECT_ROOT / "assets" / "bodymap"
PRIMARY = (254, 117, 6)
SECONDARY = (253, 201, 159)
TINT = (238, 242, 244)        # muscles that aren't worked
SKIN = (255, 255, 255)
INK = (62, 74, 86)
CROP = (24, 100, 1020, 812)   # the three figures, without the chart's titles and captions
W, H = CROP[2] - CROP[0], CROP[3] - CROP[1]


@lru_cache(maxsize=1)
def _layers():
    crop = CROP
    labels = Image.open(ASSETS / "labels.png").crop(crop)
    ink = Image.open(ASSETS / "ink.png").crop(crop)
    mask = Image.open(ASSETS / "mask.png").crop(crop)
    return labels, ink, mask


@lru_cache(maxsize=64)
def _mask_for(muscles: frozenset) -> Image.Image:
    labels = _layers()[0]
    lut = [255 if r and set(REGION_MUSCLES.get(r, ())) & muscles else 0 for r in range(256)]
    return labels.point(lut)


def image(primary=(), secondary=(), width: int | None = None) -> Image.Image:
    """RGBA muscle map with the given muscles highlighted."""
    labels, ink, mask = _layers()
    prim, sec = frozenset(primary), frozenset(secondary) - frozenset(primary)
    all_muscles = frozenset(m for ms in REGION_MUSCLES.values() for m in ms)
    fill = Image.new("RGB", labels.size, SKIN)
    fill.paste(TINT, mask=_mask_for(all_muscles))
    if sec:
        fill.paste(SECONDARY, mask=_mask_for(sec))
    if prim:
        fill.paste(PRIMARY, mask=_mask_for(prim))
    out = Image.composite(Image.new("RGB", labels.size, INK), fill, ink).convert("RGBA")
    out.putalpha(mask)
    if width and width != out.width:
        out = out.resize((width, round(out.height * width / out.width)), Image.LANCZOS)
    return out
