"""Shrink the rendered body layers for shipping: 2x canvas size, palette PNG (keeps alpha anti-aliasing).

    .venv/Scripts/python tools/blender/shrink.py [filter]
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from calorie_app import figure  # noqa: E402

DIR = ROOT / "assets" / "exercises3d"
SIZE = (figure.W * 2, figure.H * 2)


def main(argv: list[str]) -> int:
    filt = argv[1] if len(argv) > 1 else ""
    before = after = 0
    for p in sorted(DIR.glob("*.png")):
        if filt not in p.name:
            continue
        before += p.stat().st_size
        im = Image.open(p).convert("RGBA")
        if im.size != SIZE:
            im = im.resize(SIZE, Image.LANCZOS)
        im.quantize(colors=96, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(p, optimize=True)
        after += p.stat().st_size
    print(f"{before / 1e6:.1f} MB -> {after / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
