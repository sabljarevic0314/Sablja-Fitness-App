"""Human body drawing for the exercise figures and muscle maps (muscular anatomy-chart style).

* Every body part is a polygon built from a width profile along its bone (a thigh is wide at the hip and
  narrow at the knee, a calf bulges at the back ...), so limbs taper and bend like real ones.
* Every major muscle is ALWAYS drawn as an outlined shape (pecs, six-pack, delts, three quad heads, lats,
  glutes, hamstrings, calves ...). Targeted muscles are filled orange (main) or peach (also worked).
  Muscle shapes are polygons in bone space: (t along the bone 0..1, s across it -1..1, where s=+1 is the
  'front' edge of the part's profile and s=-1 the 'back' edge), so they follow every pose.
* A group of parts (a whole leg) is drawn as one silhouette: every part grown by the outline width in the
  outline colour first, then every part in the fill colour - joints merge without seams.

Primitive emitted: ("poly", [(x, y), ...], fill_or_None[, outline, outline_width])
"""

from __future__ import annotations

import math

OW = 2.0               # silhouette outline width
LW = 1.0               # muscle line width
OUTLINE = "#37424A"
LINE = "#5B6870"       # muscle separation lines
HAIR = "#3F4A52"
PRIMARY = "#FF7A1A"
SECONDARY = "#F9C6A0"
PRIMARY_LINE = "#E0600A"   # outline of a worked muscle (soft, no grey "armour" lines)
SECONDARY_LINE = "#EAA878"
SHOW_ALL_MUSCLES = False   # True = outline every muscle (anatomy-chart look); False = only worked ones

# ---- width profiles: (t, half-width on the front/outer side, half-width on the back/inner side) ---------
SIDE = {
    "torso": [(0.0, 11.5, 14.0), (0.12, 11.5, 15.0), (0.3, 10.8, 11.6), (0.44, 10.6, 10.4), (0.6, 12.6, 11.2),
              (0.76, 15.6, 13.2), (0.9, 14.6, 13.0), (1.0, 11.0, 11.5)],
    "neck": [(0.0, 5.8, 6.4), (1.0, 5.0, 5.4)],
    "ua": [(0.0, 8.6, 8.6), (0.25, 8.0, 8.0), (0.55, 7.8, 7.2), (0.85, 5.6, 5.6), (1.0, 5.2, 5.2)],
    "fa": [(0.0, 5.4, 5.4), (0.2, 6.6, 6.0), (0.5, 5.3, 4.8), (1.0, 3.4, 3.4)],
    "th": [(0.0, 10.0, 11.0), (0.25, 11.0, 10.2), (0.6, 9.2, 8.2), (0.9, 6.4, 6.4), (1.0, 6.2, 6.2)],
    "sh": [(0.0, 6.0, 6.0), (0.22, 5.4, 8.8), (0.5, 5.0, 7.2), (0.85, 3.9, 4.2), (1.0, 3.8, 3.9)],
    "foot": [(0.0, 3.8, 4.0), (0.55, 3.4, 2.8), (1.0, 2.5, 2.2)],
}
FRONTAL = {
    "ua": [(0.0, 9.0, 7.6), (0.3, 8.2, 7.0), (0.6, 7.0, 6.2), (1.0, 5.0, 5.0)],
    "fa": [(0.0, 5.8, 5.6), (0.25, 6.6, 5.8), (1.0, 3.6, 3.6)],
    "th": [(0.0, 10.4, 9.2), (0.3, 11.0, 9.6), (0.75, 8.4, 7.2), (1.0, 6.2, 6.2)],
    "sh": [(0.0, 6.2, 6.2), (0.3, 7.4, 7.2), (0.6, 5.8, 5.4), (1.0, 3.8, 3.8)],
}

# ---- anatomy shapes per view: segment -> [(muscle keys, [(t, s), ...])] ----------------------------------
# Side view: s=+1 anterior, s=-1 posterior.
SIDE_ANATOMY = {
    "torso": [
        (("chest",), [(0.6, 0.25), (0.66, 0.98), (0.86, 1.0), (0.98, 0.55), (0.94, 0.15)]),
        (("abs",), [(0.44, 0.55), (0.45, 0.97), (0.57, 0.97), (0.57, 0.55)]),
        (("abs",), [(0.3, 0.55), (0.3, 0.97), (0.42, 0.97), (0.42, 0.55)]),
        (("abs",), [(0.14, 0.55), (0.14, 0.95), (0.28, 0.97), (0.28, 0.55)]),
        (("obliques",), [(0.16, 0.05), (0.18, 0.45), (0.56, 0.45), (0.58, 0.0), (0.4, -0.15)]),
        (("lats",), [(0.36, -0.35), (0.42, -0.98), (0.8, -0.98), (0.84, -0.35), (0.6, -0.2)]),
        (("upper_back", "traps"), [(0.84, -0.3), (0.84, -0.98), (1.02, -0.9), (1.03, -0.3)]),
        (("lower_back",), [(0.14, -0.5), (0.16, -0.98), (0.36, -0.98), (0.36, -0.5)]),
        (("glutes",), [(-0.06, -0.15), (-0.1, -0.98), (0.1, -1.04), (0.2, -0.7), (0.16, -0.15)]),
    ],
    "neck": [(("traps", "neck"), [(0.0, -0.2), (0.0, -0.95), (0.8, -0.85), (0.8, -0.2)])],
    "ua": [
        (("front_delts", "side_delts"), [(-0.14, 0.0), (-0.16, 0.92), (0.16, 1.0), (0.36, 0.4), (0.18, 0.0)]),
        (("rear_delts", "side_delts"), [(-0.14, 0.0), (-0.16, -0.92), (0.16, -1.0), (0.34, -0.45), (0.18, 0.0)]),
        (("biceps",), [(0.36, 0.08), (0.42, 0.95), (0.78, 0.88), (0.9, 0.3), (0.72, 0.05)]),
        (("triceps",), [(0.32, -0.05), (0.36, -0.95), (0.84, -0.92), (0.92, -0.3), (0.62, -0.05)]),
    ],
    "fa": [(("forearms",), [(0.04, 0.85), (0.36, 0.95), (0.74, 0.35), (0.72, -0.55), (0.32, -0.9), (0.06, -0.6)])],
    "th": [
        (("quads",), [(0.16, 0.05), (0.13, 0.95), (0.6, 1.0), (0.9, 0.78), (0.9, 0.05), (0.52, -0.05)]),
        (("hamstrings",), [(0.24, -0.08), (0.24, -0.96), (0.6, -1.0), (0.9, -0.8), (0.88, -0.08)]),
        (("hip_flexors", "abductors"), [(-0.04, 0.1), (0.0, 0.85), (0.14, 0.9), (0.14, 0.05)]),
    ],
    "sh": [
        (("calves",), [(0.04, -0.15), (0.04, -0.98), (0.45, -1.04), (0.66, -0.4), (0.55, -0.1)]),
        (("tibialis",), [(0.1, 0.2), (0.1, 0.9), (0.62, 0.7), (0.76, 0.25)]),
    ],
}
# Front / back view limbs: s=+1 outer side, s=-1 inner side.
FRONT_ANATOMY = {
    "ua": [
        (("front_delts", "side_delts"), [(-0.16, -0.85), (-0.2, 0.1), (-0.12, 0.98), (0.16, 1.0), (0.4, 0.55),
                                         (0.34, -0.25), (0.18, -0.85)]),
        (("biceps",), [(0.38, -0.55), (0.44, 0.45), (0.72, 0.55), (0.9, 0.2), (0.9, -0.35), (0.68, -0.68)]),
    ],
    "fa": [(("forearms",), [(0.02, 0.88), (0.32, 0.98), (0.74, 0.45), (0.78, -0.05), (0.42, -0.4), (0.06, 0.1)])],
    "th": [
        (("quads",), [(0.1, 0.98), (0.5, 1.02), (0.86, 0.86), (0.9, 0.3), (0.55, 0.14), (0.18, 0.38)]),
        (("quads",), [(0.02, 0.32), (0.3, 0.44), (0.72, 0.24), (0.88, 0.0), (0.72, -0.3), (0.3, -0.22), (0.05, -0.02)]),
        (("quads",), [(0.52, -0.34), (0.74, -0.32), (0.94, -0.5), (0.9, -0.96), (0.64, -1.0)]),
        (("adductors",), [(0.02, -0.2), (0.08, -0.95), (0.52, -0.95), (0.44, -0.44), (0.2, -0.2)]),
        (("abductors", "hip_flexors"), [(-0.06, 0.55), (-0.04, 0.98), (0.14, 0.98), (0.12, 0.5)]),
    ],
    "sh": [
        (("tibialis",), [(0.14, 0.15), (0.5, 0.5), (0.8, 0.18), (0.74, -0.12), (0.4, -0.12), (0.12, -0.2)]),
        (("calves",), [(0.1, -0.95), (0.45, -0.95), (0.55, -0.45), (0.25, -0.35)]),
        (("calves",), [(0.08, 0.95), (0.4, 0.98), (0.48, 0.6), (0.2, 0.55)]),
    ],
}
BACK_ANATOMY = {
    "ua": [
        (("rear_delts", "side_delts"), [(-0.16, -0.85), (-0.2, 0.1), (-0.12, 0.98), (0.16, 1.0), (0.4, 0.55),
                                        (0.34, -0.25), (0.18, -0.85)]),
        (("triceps",), [(0.36, -0.6), (0.38, 0.6), (0.76, 0.62), (0.92, 0.2), (0.9, -0.4), (0.7, -0.72)]),
    ],
    "fa": [(("forearms",), [(0.02, -0.88), (0.32, -0.98), (0.74, -0.45), (0.78, 0.05), (0.42, 0.4), (0.06, -0.1)])],
    "th": [
        (("hamstrings",), [(0.16, 0.85), (0.5, 0.96), (0.88, 0.7), (0.92, 0.12), (0.6, 0.08), (0.24, 0.3)]),
        (("hamstrings",), [(0.16, -0.05), (0.5, 0.0), (0.88, -0.2), (0.92, -0.8), (0.55, -0.95), (0.2, -0.7)]),
        (("adductors",), [(0.04, -0.2), (0.1, -0.95), (0.3, -0.95), (0.2, -0.3)]),
        (("abductors",), [(-0.06, 0.55), (-0.04, 0.98), (0.14, 0.98), (0.12, 0.5)]),
    ],
    "sh": [
        (("calves",), [(0.04, -0.92), (0.36, -1.0), (0.62, -0.4), (0.46, -0.02), (0.08, -0.06)]),
        (("calves",), [(0.04, 0.04), (0.44, 0.04), (0.56, 0.5), (0.34, 0.96), (0.06, 0.9)]),
    ],
}
# Torso in front/back view: polygons in shoulder-centre coordinates (dx, dy) for the screen-right half,
# mirrored automatically; a dy string "H<n>" is measured from the hip centre instead.
FRONT_TORSO = [
    (("traps", "neck"), [(5, -7.5), (10, -4), (17, -1), (9.5, -0.5), (5, -3)]),
    (("chest",), [(1.2, 2.5), (10, 0.2), (18.5, 2.5), (22.5, 8.5), (19.5, 15.5), (11.5, 20), (1.5, 18.5)]),
    (("abs",), [(1.4, 21.5), (8.6, 20.8), (8.8, 28), (1.4, 28.4)]),
    (("abs",), [(1.4, 29.6), (9.0, 29.4), (9.0, 36.2), (1.4, 36.4)]),
    (("abs",), [(1.4, 37.6), (8.8, 37.4), (8.2, 44.4), (1.4, 44.8)]),
    (("abs",), [(1.4, 46), (7.6, 45.8), (5, "H6"), (1.4, "H9")]),
    (("obliques",), [(10.4, 22), (17.4, 20.5), (19.6, 30), (16.6, 40), (12.2, 46.5), (10.2, 37)]),
    (("lats",), [(19.5, 15), (22.6, 13.5), (20, 24), (18.6, 20)]),
]
BACK_TORSO = [
    (("traps", "neck"), [(0, -10), (5, -9), (14, -3), (22, 1.5), (12.5, 8), (5, 20), (0, 31)]),
    (("upper_back",), [(5.5, 6.5), (14.5, 3.5), (19.5, 10), (12, 18), (6, 15)]),
    (("lats",), [(6, 19), (20.5, 12), (21.5, 22), (14, 36.5), (5.5, 41), (3.5, 30)]),
    (("lower_back",), [(1.2, 31), (5.4, 33), (6, 46), (1.2, 48)]),
    (("glutes",), [(0.6, "H-3"), (8, "H-6"), (16.5, "H-3"), (18.5, "H6"), (14.5, "H14.5"), (5, "H15.5"),
                   (0.6, "H11")]),
]
# torso outline (right half); traps slope, broad shoulders, V-taper, hips
TORSO_FRONT = [(6, -9), (12, -5), (20, -1.5), (24.5, 5), (23, 13), (20.5, 19), (18.6, 28), (17.4, 37), (18.4, 44),
               (19.2, "H2"), (19.2, "H9"), (10, "H14"), (0, "H15")]


# ---- geometry helpers -------------------------------------------------------------------------------
def prof_at(profile, t: float) -> tuple[float, float]:
    t = min(1.0, max(0.0, t))
    for (t0, f0, b0), (t1, f1, b1) in zip(profile, profile[1:]):
        if t <= t1:
            u = (t - t0) / (t1 - t0) if t1 > t0 else 0
            u = u * u * (3 - 2 * u)  # smoothstep for organic curves
            return f0 + (f1 - f0) * u, b0 + (b1 - b0) * u
    return profile[-1][1], profile[-1][2]


def _unit(v):
    ln = math.hypot(*v) or 1.0
    return v[0] / ln, v[1] / ln


def part_poly(a, b, n, profile, grow: float = 0.0, steps: int = 14) -> list[tuple[float, float]]:
    """Silhouette of one body part from joint a to joint b; n = unit 'front' normal."""
    d = _unit((b[0] - a[0], b[1] - a[1]))
    front, back = [], []
    for i in range(steps + 1):
        t = i / steps
        f, bk = prof_at(profile, t)
        c = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        front.append((c[0] + n[0] * (f + grow), c[1] + n[1] * (f + grow)))
        back.append((c[0] - n[0] * (bk + grow), c[1] - n[1] * (bk + grow)))

    def cap(end, f, bk, sign):
        """Half-circle at a part end: sign=+1 from +n round +d to -n, sign=-1 from -n round -d to +n."""
        r = (f + bk) / 2 + grow
        cc = (end[0] + n[0] * (f - bk) / 2, end[1] + n[1] * (f - bk) / 2)
        pts = []
        for k in range(1, 9):
            th = math.pi * k / 9
            v = (sign * (n[0] * math.cos(th) + d[0] * math.sin(th)), sign * (n[1] * math.cos(th) + d[1] * math.sin(th)))
            pts.append((cc[0] + r * v[0], cc[1] + r * v[1]))
        return pts

    f1, b1 = prof_at(profile, 1)
    f0, b0 = prof_at(profile, 0)
    return front + cap(b, f1, b1, +1) + back[::-1] + cap(a, f0, b0, -1)


def bone_pt(a, b, n, profile, t, s):
    """Point in bone space: t along a->b, s across (+1 = front/outer edge, -1 = back/inner edge)."""
    f, bk = prof_at(profile, t)
    off = s * (f if s >= 0 else bk) * 0.97
    return a[0] + (b[0] - a[0]) * t + n[0] * off, a[1] + (b[1] - a[1]) * t + n[1] * off


def smooth(pts, rounds: int = 2):
    """Closed Catmull-Rom spline through the control points (keeps the shape's size, rounds its corners)."""
    n = len(pts)
    if n < 3:
        return pts
    steps = 2 + rounds * 2
    out = []
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        for k in range(steps):
            t = k / steps
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[c]) + (-p0[c] + p2[c]) * t + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * t2
                                    + (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * t3) for c in (0, 1)))
    return out


def colour_for(keys, primary: set, secondary: set):
    if primary & set(keys):
        return PRIMARY
    if secondary & set(keys):
        return SECONDARY
    return None


def muscle_line(colour, line=LINE):
    return PRIMARY_LINE if colour == PRIMARY else SECONDARY_LINE if colour == SECONDARY else line


def anatomy(a, b, n, profile, shapes, primary: set, secondary: set, line=LINE) -> list:
    """Muscle shapes of one part: worked ones filled; the others only with SHOW_ALL_MUSCLES."""
    out = []
    for keys, pts in shapes:
        colour = colour_for(keys, primary, secondary)
        if colour is None and not SHOW_ALL_MUSCLES:
            continue
        poly = smooth([bone_pt(a, b, n, profile, t, s) for t, s in pts])
        out.append(("poly", poly, colour, muscle_line(colour, line), LW))
    return out


def ellipse(c, rx, ry, rot=0.0, steps=28):
    cr, sr = math.cos(rot), math.sin(rot)
    pts = []
    for k in range(steps):
        th = 2 * math.pi * k / steps
        x, y = rx * math.cos(th), ry * math.sin(th)
        pts.append((c[0] + x * cr - y * sr, c[1] + x * sr + y * cr))
    return pts


def group(out: list, parts: list, fill: str, details: list) -> None:
    """parts: [(a, b, n, profile)] drawn as one silhouette; details: primitives drawn on top."""
    for a, b, n, prof in parts:
        out.append(("poly", part_poly(a, b, n, prof, OW), OUTLINE))
    for a, b, n, prof in parts:
        out.append(("poly", part_poly(a, b, n, prof), fill))
    out.extend(details)


def hand(out: list, wrist, tip, fill="#FFFFFF", thumb_side=1.0) -> None:
    """Mitten hand with a thumb, from the wrist towards `tip`."""
    d = _unit((tip[0] - wrist[0], tip[1] - wrist[1]))
    n = (-d[1] * thumb_side, d[0] * thumb_side)
    ln = math.hypot(tip[0] - wrist[0], tip[1] - wrist[1]) + 3

    def at(u, v):
        return wrist[0] + d[0] * u + n[0] * v, wrist[1] + d[1] * u + n[1] * v
    palm = smooth([at(-1.5, 3.4), at(ln * 0.55, 4.4), at(ln, 3.2), at(ln + 1.5, 0), at(ln, -3.2),
                   at(ln * 0.55, -4.2), at(-1.5, -3.4)], 2)
    thumb = smooth([at(ln * 0.1, 2.6), at(ln * 0.4, 6.4), at(ln * 0.65, 6.0), at(ln * 0.55, 2.6)], 2)
    for shape in (thumb, palm):
        out.append(("poly", shape, fill, OUTLINE, OW * 0.8))


def head_side(out: list, c, up, fwd, r=10.4, fill="#FFFFFF") -> None:
    """Head in profile (facing `fwd`): skull with nose and chin, ear, hair."""
    def at(dx, dy):  # dx forward, dy up
        return c[0] + fwd[0] * dx + up[0] * dy, c[1] + fwd[1] * dx + up[1] * dy
    face = smooth([at(0, r * 1.08), at(r * 0.72, r * 0.85), at(r * 0.95, r * 0.25), at(r * 1.2, -r * 0.18),
                   at(r * 0.95, -r * 0.35), at(r * 0.98, -r * 0.62), at(r * 0.72, -r * 1.02),
                   at(r * 0.05, -r * 1.05), at(-r * 0.55, -r * 0.75), at(-r * 0.98, -r * 0.1),
                   at(-r * 0.85, r * 0.7)], 2)
    out.append(("poly", face, fill, OUTLINE, OW))
    hair = smooth([at(r * 0.55, r * 0.98), at(r * 0.1, r * 1.22), at(-r * 0.7, r * 1.0), at(-r * 1.12, r * 0.25),
                   at(-r * 0.98, -r * 0.55), at(-r * 0.6, -r * 0.62), at(-r * 0.45, -r * 0.05),
                   at(-r * 0.05, r * 0.45), at(r * 0.55, r * 0.6)], 2)
    out.append(("poly", hair, HAIR))
    ear = smooth([at(-r * 0.32, r * 0.2), at(-r * 0.05, r * 0.2), at(-r * 0.02, -r * 0.35),
                  at(-r * 0.3, -r * 0.38)], 2)
    out.append(("poly", ear, fill, OUTLINE, LW * 1.2))


def head_front(out: list, c, back_view: bool, r=10.8, fill="#FFFFFF") -> None:
    face = smooth([(c[0], c[1] - r * 1.1), (c[0] + r * 0.88, c[1] - r * 0.75), (c[0] + r * 0.9, c[1] + r * 0.2),
                   (c[0] + r * 0.55, c[1] + r * 0.95), (c[0], c[1] + r * 1.12), (c[0] - r * 0.55, c[1] + r * 0.95),
                   (c[0] - r * 0.9, c[1] + r * 0.2), (c[0] - r * 0.88, c[1] - r * 0.75)], 3)
    for ex in (-1, 1):  # ears
        ear = ellipse((c[0] + ex * r * 0.93, c[1] + 0.5), 2.4, 3.6, steps=14)
        out.append(("poly", ear, fill, OUTLINE, LW * 1.3))
    out.append(("poly", face, fill, OUTLINE, OW))
    if back_view:
        hair = smooth([(c[0] - r * 0.92, c[1] + r * 0.35), (c[0] - r * 0.95, c[1] - r * 0.6), (c[0], c[1] - r * 1.18),
                       (c[0] + r * 0.95, c[1] - r * 0.6), (c[0] + r * 0.92, c[1] + r * 0.35),
                       (c[0] + r * 0.45, c[1] + r * 0.9), (c[0] - r * 0.45, c[1] + r * 0.9)], 2)
    else:
        hair = smooth([(c[0] - r * 0.92, c[1] - r * 0.1), (c[0] - r * 0.95, c[1] - r * 0.7), (c[0], c[1] - r * 1.2),
                       (c[0] + r * 0.95, c[1] - r * 0.7), (c[0] + r * 0.92, c[1] - r * 0.1),
                       (c[0] + r * 0.62, c[1] - r * 0.55), (c[0], c[1] - r * 0.68), (c[0] - r * 0.62, c[1] - r * 0.55)], 2)
    out.append(("poly", hair, HAIR))
