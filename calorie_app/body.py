"""Human body shapes for the exercise figures.

Every body part is a polygon built from a width profile along its bone (e.g. a thigh is wide at the hip,
narrow at the knee; a calf bulges at the back), so limbs taper like real ones. Muscles are lens-shaped
polygons that follow the same profiles. A group of parts (e.g. a whole leg) is drawn as one silhouette:
first every part grown by the outline width in the outline colour, then every part in the fill colour,
so joints merge without seams.

Primitive emitted: ("poly", [(x, y), ...], fill)
"""

from __future__ import annotations

import math

OW = 1.8              # outline width
OUTLINE = "#46525A"
HAIR = "#4A4F55"
SKIN_LINE = "#9AA5AC"  # inner detail lines (navel, spine, knee)

# ---- profiles: (t along the bone, half-width on the 'front' side, half-width on the 'back' side) ----
# Side view: front = anterior. Front/back view: front = outer side of the limb.
SIDE = {
    "torso": [(0.0, 11.0, 13.5), (0.12, 11.0, 14.5), (0.28, 10.4, 11.0), (0.42, 10.2, 9.8), (0.58, 12.0, 10.8),
              (0.74, 14.6, 12.4), (0.9, 13.6, 12.2), (1.0, 10.0, 10.5)],
    "neck": [(0.0, 5.0, 5.2), (1.0, 4.4, 4.6)],
    "ua": [(0.0, 7.8, 7.8), (0.3, 7.2, 7.2), (0.55, 7.0, 6.4), (0.85, 5.2, 5.2), (1.0, 4.8, 4.8)],
    "fa": [(0.0, 5.0, 5.0), (0.2, 5.9, 5.5), (0.5, 4.8, 4.4), (1.0, 3.2, 3.2)],
    "th": [(0.0, 9.0, 10.0), (0.25, 9.6, 9.2), (0.6, 8.2, 7.4), (0.92, 5.9, 5.8), (1.0, 5.6, 5.6)],
    "sh": [(0.0, 5.4, 5.6), (0.22, 4.8, 7.8), (0.5, 4.4, 6.4), (0.85, 3.5, 3.8), (1.0, 3.4, 3.6)],
    "hand": [(0.0, 3.2, 3.2), (0.5, 3.6, 3.4), (1.0, 2.8, 2.6)],
    "foot": [(0.0, 3.4, 3.6), (0.55, 3.0, 2.6), (1.0, 2.2, 2.0)],
}
FRONTAL = {
    "ua": [(0.0, 7.6, 6.4), (0.3, 7.0, 6.0), (0.6, 6.0, 5.4), (1.0, 4.5, 4.5)],
    "fa": [(0.0, 4.9, 4.9), (0.25, 5.5, 5.0), (1.0, 3.1, 3.1)],
    "th": [(0.0, 9.0, 8.6), (0.3, 9.6, 8.6), (0.75, 7.4, 6.4), (1.0, 5.6, 5.6)],
    "sh": [(0.0, 5.6, 5.6), (0.3, 6.4, 6.4), (0.6, 5.0, 4.8), (1.0, 3.4, 3.4)],
    "hand": [(0.0, 3.4, 3.4), (0.5, 3.8, 3.8), (1.0, 3.0, 3.0)],
}

# ---- muscles on limbs / side-view torso: muscle -> [(segment, t0, t1, side, fraction of thickness)] ----
SIDE_MUSCLES = {
    "chest": [("torso", 0.6, 0.92, 1, 0.42)],
    "front_delts": [("ua", -0.02, 0.32, 1, 0.55)],
    "side_delts": [("ua", -0.02, 0.3, 0, 0.75)],
    "rear_delts": [("ua", -0.02, 0.32, -1, 0.55)],
    "biceps": [("ua", 0.3, 0.88, 1, 0.5)],
    "triceps": [("ua", 0.2, 0.9, -1, 0.5)],
    "forearms": [("fa", 0.04, 0.72, 0, 0.78)],
    "abs": [("torso", 0.18, 0.6, 1, 0.3)],
    "obliques": [("torso", 0.18, 0.55, 0, 0.34)],
    "lats": [("torso", 0.36, 0.8, -1, 0.42)],
    "upper_back": [("torso", 0.66, 0.93, -1, 0.36)],
    "traps": [("torso", 0.86, 1.02, -1, 0.4), ("neck", 0.0, 0.75, -1, 0.5)],
    "lower_back": [("torso", 0.08, 0.42, -1, 0.3)],
    "glutes": [("torso", -0.04, 0.22, -1, 0.5), ("th", 0.0, 0.28, -1, 0.5)],
    "hip_flexors": [("th", 0.0, 0.25, 1, 0.4)],
    "quads": [("th", 0.14, 0.9, 1, 0.55)],
    "hamstrings": [("th", 0.25, 0.88, -1, 0.5)],
    "adductors": [("th", 0.12, 0.6, 0, 0.3)],
    "abductors": [("th", -0.02, 0.24, 0, 0.5)],
    "calves": [("sh", 0.06, 0.56, -1, 0.56)],
    "tibialis": [("sh", 0.1, 0.6, 1, 0.34)],
    "neck": [("neck", 0.0, 1.0, 0, 0.6)],
}
FRONT_LIMB_MUSCLES = {
    "front_delts": [("ua", -0.04, 0.32, 0, 0.8)], "side_delts": [("ua", -0.04, 0.3, 1, 0.5)],
    "biceps": [("ua", 0.3, 0.9, 0, 0.55)], "forearms": [("fa", 0.04, 0.7, 0, 0.74)],
    "quads": [("th", 0.1, 0.88, 0, 0.62)], "adductors": [("th", 0.05, 0.55, -1, 0.36)],
    "hip_flexors": [("th", 0.0, 0.16, -1, 0.4)], "tibialis": [("sh", 0.1, 0.6, 1, 0.3)],
    "calves": [("sh", 0.1, 0.55, -1, 0.3)],
}
BACK_LIMB_MUSCLES = {
    "rear_delts": [("ua", -0.04, 0.32, 0, 0.8)], "side_delts": [("ua", -0.04, 0.3, 1, 0.5)],
    "triceps": [("ua", 0.22, 0.9, 0, 0.55)], "forearms": [("fa", 0.04, 0.7, 0, 0.74)],
    "hamstrings": [("th", 0.25, 0.88, 0, 0.6)], "adductors": [("th", 0.05, 0.55, -1, 0.36)],
    "calves": [("sh", 0.06, 0.55, 0, 0.74)],
}
# torso muscles in front/back view: polygons in shoulder-centre coordinates (dx, dy), right half;
# mirrored to the left automatically. 'H' in dy marks offsets from the hip centre instead.
FRONT_TORSO = {
    "chest": [[(1.5, 3), (9, 1.2), (16.5, 3.5), (19.5, 9), (16.5, 16.5), (9, 19.5), (2, 17.5)]],
    "abs": [[(1.4, 22), (6.8, 22), (6.8, 28), (1.4, 28)], [(1.4, 29.5), (6.8, 29.5), (6.8, 35.5), (1.4, 35.5)],
            [(1.4, 37), (6.4, 37), (6.2, 44.5), (1.4, 45.5)]],
    "obliques": [[(9, 24), (15, 27), (15.5, 38), (11.5, 44.5), (8.5, 38)]],
    "lats": [[(17, 15), (19.6, 17), (17.4, 28), (15.4, 23)]],
    "traps": [[(4.5, -6.5), (11, -3), (17.5, 0.5), (10, 0.8), (4.5, -2)]],
    "hip_flexors": [[(6, "H-7"), (12, "H-5"), (10.5, "H4"), (5.5, "H1")]],
    "abductors": [[(15, 40), (17.6, "H2"), (16, "H9"), (13.4, "H2")]],
    "neck": [[(1, -9), (4.6, -8.5), (4.8, -1.5), (1, -1)]],
}
BACK_TORSO = {
    "traps": [[(0, -9), (4.6, -7.5), (13, -1.5), (19.5, 1), (11, 7), (4.5, 17), (0, 27)]],
    "upper_back": [[(3, 8), (11, 6), (13, 14), (4, 22)]],
    "lats": [[(8, 11), (19.5, 13.5), (18, 24), (11, 37.5), (4.2, 33), (6.5, 22)]],
    "lower_back": [[(1.2, 32), (6, 32), (6.6, 46), (1.2, 47)]],
    "glutes": [[(0.8, "H-4"), (9.5, "H-6"), (17, "H-1"), (17.4, "H9"), (10, "H14"), (0.8, "H12")]],
    "abductors": [[(14.5, 41), (17.8, "H1"), (16.2, "H6")]],
    "neck": [[(1, -9), (4.6, -8.5), (4.8, -1.5), (1, -1)]],
}
# torso outline (right half, shoulder-centre coords; 'H..' = from hip centre)
TORSO_FRONT = [(5, -7.5), (12, -3.5), (19.5, -0.5), (23, 5), (21.5, 13), (19.5, 18), (17.6, 28), (15.2, 36),
               (16.4, 43), (17.6, "H3"), (15.5, "H10"), (8, "H14"), (0, "H15")]


# ---- geometry helpers -------------------------------------------------------------------------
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


def part_poly(a, b, n, profile, grow: float = 0.0, steps: int = 12) -> list[tuple[float, float]]:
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
        for k in range(1, 8):
            th = math.pi * k / 8
            v = (sign * (n[0] * math.cos(th) + d[0] * math.sin(th)), sign * (n[1] * math.cos(th) + d[1] * math.sin(th)))
            pts.append((cc[0] + r * v[0], cc[1] + r * v[1]))
        return pts

    f1, b1 = prof_at(profile, 1)
    f0, b0 = prof_at(profile, 0)
    return front + cap(b, f1, b1, +1) + back[::-1] + cap(a, f0, b0, -1)


def lens(a, b, n, profile, t0, t1, side, frac, steps: int = 10) -> list[tuple[float, float]]:
    """Muscle shape inside a part: hugs the front (side=1) / back (-1) edge or sits in the middle (0)."""
    outer, inner = [], []
    for i in range(steps + 1):
        u = i / steps
        t = t0 + (t1 - t0) * u
        e = math.sin(math.pi * u) ** 0.65
        f, bk = prof_at(profile, t)
        thick = f + bk
        if side > 0:
            o = f - 0.7
            k = o - thick * frac * e
        elif side < 0:
            o = -(bk - 0.7)
            k = o + thick * frac * e
        else:
            mid = (f - bk) / 2
            o, k = mid + thick * frac / 2 * e, mid - thick * frac / 2 * e
        c = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        outer.append((c[0] + n[0] * o, c[1] + n[1] * o))
        inner.append((c[0] + n[0] * k, c[1] + n[1] * k))
    return outer + inner[::-1]


def ellipse(c, rx, ry, rot=0.0, steps=28):
    cr, sr = math.cos(rot), math.sin(rot)
    pts = []
    for k in range(steps):
        th = 2 * math.pi * k / steps
        x, y = rx * math.cos(th), ry * math.sin(th)
        pts.append((c[0] + x * cr - y * sr, c[1] + x * sr + y * cr))
    return pts


def group(out: list, parts: list, fill: str, muscles: list) -> None:
    """parts: [(a, b, n, profile)] drawn as one silhouette; muscles: [(points, colour)] on top."""
    for a, b, n, prof in parts:
        out.append(("poly", part_poly(a, b, n, prof, OW), OUTLINE))
    for a, b, n, prof in parts:
        out.append(("poly", part_poly(a, b, n, prof), fill))
    for pts, colour in muscles:
        out.append(("poly", pts, colour))


def head_side(out: list, c, up, fwd, r=10.2, fill="#FFFFFF") -> None:
    """Head in profile (facing `fwd`): skull, nose, ear, eye and hair."""
    def at(dx, dy):  # dx forward, dy up
        return c[0] + fwd[0] * dx + up[0] * dy, c[1] + fwd[1] * dx + up[1] * dy
    skull = [at(r * 0.94 * math.cos(th), r * 1.06 * math.sin(th)) for th in
             [2 * math.pi * k / 32 for k in range(32)]]
    nose = [at(r * 0.8, r * 0.12), at(r * 1.16, -r * 0.22), at(r * 0.82, -r * 0.34)]
    jaw = [at(r * 0.15, -r * 1.0), at(r * 0.75, -r * 0.78), at(r * 0.88, -r * 0.4), at(r * 0.2, -r * 0.4)]
    for shape, centre in ((skull, c), (nose, at(r * 0.9, -r * 0.15)), (jaw, at(r * 0.5, -r * 0.65))):
        out.append(("poly", _grow(shape, centre, OW), OUTLINE))
    for shape in (skull, nose, jaw):
        out.append(("poly", shape, fill))
    hair = [at(r * 1.0 * math.cos(th), r * 1.1 * math.sin(th)) for th in
            [math.radians(a) for a in range(62, 222, 8)]]
    hair += [at(-r * 0.62, -r * 0.2), at(-r * 0.25, r * 0.38), at(r * 0.35, r * 0.68)]
    out.append(("poly", hair, HAIR))
    out.append(("poly", ellipse(at(-r * 0.12, -r * 0.05), 1.9, 2.7), OUTLINE))   # ear
    out.append(("poly", ellipse(at(r * 0.55, r * 0.14), 1.2, 1.2), OUTLINE))     # eye


def _grow(pts, c, g):
    out = []
    for x, y in pts:
        v = _unit((x - c[0], y - c[1]))
        out.append((x + v[0] * g, y + v[1] * g))
    return out


def head_front(out: list, c, back_view: bool, r=10.5, fill="#FFFFFF") -> None:
    face = ellipse(c, r * 0.92, r * 1.08, steps=36)
    for ex in (-1, 1):  # ears
        ear = ellipse((c[0] + ex * r * 0.93, c[1] + 1), 2.2, 3.4, steps=14)
        out.append(("poly", _grow(ear, (c[0] + ex * r * 0.93, c[1] + 1), OW), OUTLINE))
        out.append(("poly", ear, fill))
    out.append(("poly", _grow(face, c, OW), OUTLINE))
    out.append(("poly", face, fill))
    if back_view:
        hair = [(c[0] + r * 0.95 * math.sin(th), c[1] - r * 1.1 * math.cos(th)) for th in
                [math.radians(a) for a in range(-118, 119, 8)]]
        hair += [(c[0] + r * 0.5, c[1] + r * 0.62), (c[0], c[1] + r * 0.7), (c[0] - r * 0.5, c[1] + r * 0.62)]
        out.append(("poly", hair, HAIR))
    else:
        hair = [(c[0] + r * 0.95 * math.sin(th), c[1] - r * 1.12 * math.cos(th)) for th in
                [math.radians(a) for a in range(-100, 101, 8)]]
        hair += [(c[0] + r * 0.55, c[1] - r * 0.45), (c[0], c[1] - r * 0.6), (c[0] - r * 0.55, c[1] - r * 0.45)]
        out.append(("poly", hair, HAIR))
        for ex in (-1, 1):
            out.append(("poly", ellipse((c[0] + ex * r * 0.36, c[1] + 0.5), 1.25, 1.25), OUTLINE))
        out.append(("poly", [(c[0] - 2.4, c[1] + r * 0.5), (c[0] + 2.4, c[1] + r * 0.5), (c[0], c[1] + r * 0.6)],
                    SKIN_LINE))
