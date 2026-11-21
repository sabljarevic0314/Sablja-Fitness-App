"""Turn the reference anatomy chart (front / side / back figures) into a recolourable muscle map.

    .venv/Scripts/python tools/build_bodymap.py assets/bodymap/reference.png   [--debug out_dir]

Writes assets/bodymap/{labels.png, ink.png, mask.png}:
  labels.png  (L)  region id per pixel (0 = no region); regions = flat-coloured areas of the chart
  ink.png     (L)  how much outline colour each pixel has (keeps the anti-aliased line art)
  mask.png    (L)  255 inside the three figures, 0 = background / caption text
Region -> muscle assignments live in calorie_app/bodymap_regions.py (made with --debug, which writes an
image with every region's id at its centre).
"""

from __future__ import annotations

import sys
from collections import deque
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "bodymap"

CLASSES = {  # flat colours of the chart
    "bg": (245, 243, 239), "white": (255, 255, 255), "orange": (254, 117, 6), "peach": (253, 201, 159),
}
DARK_LUM = 118
ERASE = [(296, 434, 335, 458)]  # "Hips" caption touching the front figure's wrist


def lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def classify(px):
    if lum(px) < DARK_LUM:
        return "dark"
    return min(CLASSES, key=lambda k: sum((a - b) ** 2 for a, b in zip(px, CLASSES[k])))


def main(argv: list[str]) -> int:
    src = Path(argv[1])
    debug = Path(argv[argv.index("--debug") + 1]) if "--debug" in argv else None
    im = Image.open(src).convert("RGB")
    w, h = im.size
    px = list(im.getdata()) if not hasattr(im, "get_flattened_data") else list(im.get_flattened_data())
    cls = [classify(p) for p in px]

    def nbrs4(i):
        x, y = i % w, i // w
        if x > 0:
            yield i - 1
        if x < w - 1:
            yield i + 1
        if y > 0:
            yield i - w
        if y < h - 1:
            yield i + w

    def nbrs8(i):
        x, y = i % w, i // w
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if (dx or dy) and 0 <= x + dx < w and 0 <= y + dy < h:
                    yield i + dy * w + dx

    # 1) background = bg-coloured pixels connected to the border
    bg = bytearray(w * h)
    q = deque(i for i in range(w * h) if (i % w in (0, w - 1) or i // w in (0, h - 1)) and cls[i] == "bg")
    for i in q:
        bg[i] = 1
    while q:
        i = q.popleft()
        for j in nbrs4(i):
            if not bg[j] and cls[j] == "bg":
                bg[j] = 1
                q.append(j)

    # 2) figures = big 8-connected components of non-background (drops caption text)
    comp = [0] * (w * h)
    sizes = {}
    cid = 0
    for s in range(w * h):
        if bg[s] or comp[s]:
            continue
        cid += 1
        comp[s] = cid
        q, n = deque([s]), 0
        while q:
            i = q.popleft()
            n += 1
            for j in nbrs8(i):
                if not bg[j] and not comp[j]:
                    comp[j] = cid
                    q.append(j)
        sizes[cid] = n
    keep = {c for c, n in sizes.items() if n > 15000}
    fig = bytearray(1 if comp[i] in keep else 0 for i in range(w * h))
    for x0, y0, x1, y1 in ERASE:  # caption text that touches a figure's outline
        for y in range(y0, y1):
            for x in range(x0, x1):
                fig[y * w + x] = 0
    print(f"figures: {len(keep)} (sizes {sorted(sizes[c] for c in keep)})")

    # 3) regions = 4-connected same-class fill pixels inside the figures
    region = [0] * (w * h)
    rclass, rsize = {}, {}
    rid = 0
    for s in range(w * h):
        if not fig[s] or region[s] or cls[s] in ("dark", "bg"):
            continue
        rid += 1
        k = cls[s]
        region[s] = rid
        q, n = deque([s]), 0
        while q:
            i = q.popleft()
            n += 1
            for j in nbrs4(i):
                if fig[j] and not region[j] and cls[j] == k:
                    region[j] = rid
                    q.append(j)
        rclass[rid], rsize[rid] = k, n
    small = {r for r, n in rsize.items() if n < 25}
    for i in range(w * h):
        if region[i] in small:
            region[i] = 0
    big = sorted(r for r in rsize if r not in small)
    remap = {r: n for n, r in enumerate(big, 1)}
    if len(remap) > 255:
        raise SystemExit(f"too many regions ({len(remap)})")
    region = [remap.get(r, 0) for r in region]
    rclass = {remap[r]: rclass[r] for r in big}
    print(f"regions: {len(remap)}")

    # 4) give every figure pixel (outlines, anti-aliasing, tiny specks) its nearest region
    owner = region[:]
    q = deque(i for i in range(w * h) if owner[i])
    while q:
        i = q.popleft()
        for j in nbrs4(i):
            if fig[j] and not owner[j]:
                owner[j] = owner[i]
                q.append(j)

    # 5) ink: how far each pixel is from its region's flat colour towards the outline colour
    dark_l = 80.0
    ink = bytearray(w * h)
    for i in range(w * h):
        if not fig[i]:
            continue
        base = lum(CLASSES[rclass.get(owner[i], "white")])
        v = (base - lum(px[i])) / max(1.0, base - dark_l)
        ink[i] = int(255 * min(1.0, max(0.0, v)))

    OUT.mkdir(parents=True, exist_ok=True)
    lab = Image.new("L", (w, h))
    lab.putdata(owner)
    lab.save(OUT / "labels.png", optimize=True)
    ik = Image.new("L", (w, h))
    ik.putdata(ink)
    ik.save(OUT / "ink.png", optimize=True)
    mk = Image.new("L", (w, h))
    mk.putdata([255 if f else 0 for f in fig])
    mk.save(OUT / "mask.png", optimize=True)
    with open(OUT / "region_classes.txt", "w", encoding="utf-8") as f:
        for r, k in sorted(rclass.items()):
            f.write(f"{r} {k}\n")

    if debug:
        debug.mkdir(parents=True, exist_ok=True)
        dbg = im.copy().convert("RGB")
        d = ImageDraw.Draw(dbg)
        font = ImageFont.load_default()
        sums: dict[int, list] = {}
        for i, r in enumerate(region):
            if r:
                s = sums.setdefault(r, [0, 0, 0])
                s[0] += i % w
                s[1] += i // w
                s[2] += 1
        for r, (sx, sy, n) in sums.items():
            if rclass[r] in ("orange", "peach") or n > 400:
                d.text((sx / n - 4, sy / n - 5), str(r), fill=(0, 0, 255), font=font)
        dbg = dbg.resize((w * 2, h * 2), Image.NEAREST)
        dbg.save(debug / "regions.png")
        print("debug:", debug / "regions.png")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
