"""2D exercise figures: a side-view body built from joint angles, muscles highlighted in orange.

Pure geometry -> a list of renderer-agnostic primitives, drawn by ui/figures.py (Flet canvas) and by
tools/preview_figures.py (Pillow, for checking the drawings without starting the app).

Angles are in degrees, absolute, screen space (y down): direction(θ) = (sin θ, cos θ)
    0 = pointing down, 90 = forward (the figure faces right), 180 = up, -90 = backwards.
Torso angle is hip -> shoulder (upright = 180). Limb angles are proximal -> distal (arm hanging = 0).

view="front" / "back": the torso is upright and faces the viewer (or away). ua/fa/th/sh are the
screen-right limbs, ua2/... the screen-left ones, both measured outwards: 0 = down, 90 = straight out
to the side, 180 = up. Used for sideways movements (lateral raise, fly, pull-up) and the muscle maps.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

W, H = 240, 238          # drawing space (pose coordinates are shifted down by TOP so overhead
GROUND = 190             # arms fit; poses use y in about -20..210 with the floor at GROUND)
TOP = 28

LEN = {"torso": 50, "neck": 8, "head": 10, "ua": 33, "fa": 28, "hand": 8, "th": 45, "sh": 44, "foot": 13}
WID = {"torso": 25, "neck": 9, "ua": 11, "fa": 9, "th": 16, "sh": 11, "foot": 6}

BODY = "#FFFFFF"
BODY_FAR = "#E9EEF1"
OUTLINE = "#4F5B62"
PRIMARY = "#FF7A00"
SECONDARY = "#FFC08A"
EQUIP = "#8D9BA3"
EQUIP_DARK = "#37474F"
EQUIP_LIGHT = "#D5DDE1"
FLOOR = "#CFD8DC"


@dataclass(frozen=True)
class Pose:
    hip: tuple[float, float | None] = (120, None)   # y None = drop the figure onto the floor
    torso: float = 180
    head: float | None = None                       # None = in line with the torso
    ua: float = 5                                   # near (viewer-side) arm / leg
    fa: float = 5
    th: float = 0
    sh: float = 0
    foot: float = 90
    ua2: float | None = None                        # far side; None = same as near
    fa2: float | None = None
    th2: float | None = None
    sh2: float | None = None
    foot2: float | None = None
    props: tuple = ()
    view: str = "side"                              # side | front | back
    ha: float | None = None                         # hand angle (wrist curls); None = in line with forearm
    ha2: float | None = None
    shrug: float = 0                                # shoulders raised by this much (shrugs)
    floor: bool = True                              # draw the floor line


def _dir(a: float) -> tuple[float, float]:
    r = math.radians(a)
    return math.sin(r), math.cos(r)


def _add(p, a, length):
    d = _dir(a)
    return p[0] + d[0] * length, p[1] + d[1] * length


def joints(p: Pose, hip_y: float) -> dict[str, tuple[float, float]]:
    j: dict[str, tuple[float, float]] = {}
    hip = (p.hip[0], hip_y)
    j["hip"] = hip
    j["shoulder"] = _add(hip, p.torso, LEN["torso"] + p.shrug)
    head_a = p.torso if p.head is None else p.head
    j["neck"] = _add(j["shoulder"], head_a, LEN["neck"])
    j["head"] = _add(j["neck"], head_a, LEN["head"])
    for sfx, ua, fa, ha in (("", p.ua, p.fa, p.ha), ("2", _or(p.ua2, p.ua), _or(p.fa2, p.fa), _or(p.ha2, p.ha))):
        j["elbow" + sfx] = _add(j["shoulder"], ua, LEN["ua"])
        j["wrist" + sfx] = _add(j["elbow" + sfx], fa, LEN["fa"])
        j["hand" + sfx] = _add(j["wrist" + sfx], _or(ha, fa), LEN["hand"])
    for sfx, th, sh, ft in (("", p.th, p.sh, p.foot), ("2", _or(p.th2, p.th), _or(p.sh2, p.sh), _or(p.foot2, p.foot))):
        j["knee" + sfx] = _add(hip, th, LEN["th"])
        j["ankle" + sfx] = _add(j["knee" + sfx], sh, LEN["sh"])
        j["toe" + sfx] = _add(j["ankle" + sfx], ft, LEN["foot"])
    return j


def _or(v, default):
    return default if v is None else v


def resolve(p: Pose) -> dict[str, tuple[float, float]]:
    """Joint positions; a pose without hip y is dropped so its lowest point rests on the floor."""
    fn = joints if p.view == "side" else frontal_joints
    if p.hip[1] is not None:
        return fn(p, p.hip[1])
    j = fn(p, 0)
    low = max(max(y for _, y in j.values()) + 4, j["head"][1] + LEN["head"])
    return fn(p, GROUND - low)


# ---- muscles --------------------------------------------------------------------------------
# muscle -> [(segment, t0, t1, side, width_fraction)]; side +1 anterior, -1 posterior, 0 centred.
REGIONS: dict[str, list[tuple[str, float, float, int, float]]] = {
    "chest": [("torso", 0.6, 0.88, 1, 0.5)],
    "front_delts": [("ua", 0.0, 0.3, 1, 0.75)],
    "side_delts": [("ua", 0.0, 0.3, 0, 0.9)],
    "rear_delts": [("ua", 0.0, 0.3, -1, 0.75)],
    "biceps": [("ua", 0.35, 0.9, 1, 0.55)],
    "triceps": [("ua", 0.3, 0.9, -1, 0.6)],
    "forearms": [("fa", 0.1, 0.75, 0, 0.85)],
    "abs": [("torso", 0.12, 0.6, 1, 0.42)],
    "obliques": [("torso", 0.15, 0.55, 0, 0.35)],
    "lats": [("torso", 0.35, 0.78, -1, 0.5)],
    "upper_back": [("torso", 0.62, 0.88, -1, 0.45)],
    "traps": [("torso", 0.86, 1.0, -1, 0.5), ("neck", 0.0, 0.6, -1, 0.6)],
    "lower_back": [("torso", 0.05, 0.42, -1, 0.4)],
    "glutes": [("th", -0.05, 0.28, -1, 0.75)],
    "hip_flexors": [("th", 0.0, 0.25, 1, 0.55)],
    "quads": [("th", 0.22, 0.9, 1, 0.6)],
    "hamstrings": [("th", 0.3, 0.88, -1, 0.55)],
    "adductors": [("th", 0.15, 0.6, 0, 0.35)],
    "abductors": [("th", -0.02, 0.2, 0, 0.6)],
    "calves": [("sh", 0.08, 0.5, -1, 0.65)],
    "tibialis": [("sh", 0.1, 0.6, 1, 0.45)],
    "neck": [("neck", 0.0, 1.0, 0, 0.9)],
}


def _normal(seg: str, a: float) -> tuple[float, float]:
    r = math.radians(a)
    if seg in ("torso", "neck"):
        return -math.cos(r), math.sin(r)
    return math.cos(r), -math.sin(r)


# ---- primitives -----------------------------------------------------------------------------
# ("cap", x1, y1, x2, y2, width, color)          capsule (round-capped thick line)
# ("line", x1, y1, x2, y2, width, color)         butt-capped line
# ("circle", cx, cy, r, fill, outline, outline_w)
# ("rect", x, y, w, h, fill, outline, outline_w, radius)
Prim = tuple


def _capsule(out: list, a, b, w, fill, outline=OUTLINE):
    out.append(("cap", a[0], a[1], b[0], b[1], w + 3, outline))
    out.append(("cap", a[0], a[1], b[0], b[1], w, fill))


def _torso(out: list, hip, sh):
    """Pelvis + rib cage as two overlapping capsules sharing one outline (chest deeper than waist)."""
    def at(t):
        return hip[0] + (sh[0] - hip[0]) * t, hip[1] + (sh[1] - hip[1]) * t
    parts = ((hip, at(0.5), 22), (at(0.42), sh, 28))
    for a, b, w in parts:
        out.append(("cap", a[0], a[1], b[0], b[1], w + 3, OUTLINE))
    for a, b, w in parts:
        out.append(("cap", a[0], a[1], b[0], b[1], w, BODY))


def _highlights(out: list, seg: str, a, b, angle: float, primary: set, secondary: set, w: float):
    n = _normal(seg, angle)
    for muscles, color in ((secondary, SECONDARY), (primary, PRIMARY)):
        for m in muscles:
            for s, t0, t1, side, f in REGIONS.get(m, []):
                if s != seg:
                    continue
                hw = w * f
                off = side * (w - hw) / 2
                p0 = (a[0] + (b[0] - a[0]) * t0 + n[0] * off, a[1] + (b[1] - a[1]) * t0 + n[1] * off)
                p1 = (a[0] + (b[0] - a[0]) * t1 + n[0] * off, a[1] + (b[1] - a[1]) * t1 + n[1] * off)
                out.append(("cap", p0[0], p0[1], p1[0], p1[1], hw, color))


def render(p: Pose, primary=(), secondary=()) -> list[Prim]:
    """Primitives in drawing space (W x H)."""
    prims = _render_frontal(p, primary, secondary) if p.view != "side" else _render_side(p, primary, secondary)
    return [_shift(pr) for pr in prims]


def _shift(pr: Prim) -> Prim:
    kind = pr[0]
    if kind in ("cap", "line"):
        return (kind, pr[1], pr[2] + TOP, pr[3], pr[4] + TOP, *pr[5:])
    return (kind, pr[1], pr[2] + TOP, *pr[3:])  # circle (cx, cy), oval / rect (x, y)


def _render_side(p: Pose, primary=(), secondary=()) -> list[Prim]:
    prim_set, sec_set = set(primary), set(secondary) - set(primary)
    j = resolve(p)
    out: list[Prim] = [("line", 4, GROUND + 3, W - 4, GROUND + 3, 3, FLOOR)] if p.floor else []
    back, front = _props(p.props, j)
    out += back

    def limb(sfx: str, fill: str):
        ang = _angles(p, sfx)
        _capsule(out, j["hip"], j["knee" + sfx], WID["th"], fill)
        _highlights(out, "th", j["hip"], j["knee" + sfx], ang["th"], prim_set, sec_set, WID["th"])
        _capsule(out, j["knee" + sfx], j["ankle" + sfx], WID["sh"], fill)
        _highlights(out, "sh", j["knee" + sfx], j["ankle" + sfx], ang["sh"], prim_set, sec_set, WID["sh"])
        _capsule(out, j["ankle" + sfx], j["toe" + sfx], WID["foot"], fill)

    def arm(sfx: str, fill: str):
        ang = _angles(p, sfx)
        _capsule(out, j["shoulder"], j["elbow" + sfx], WID["ua"], fill)
        _highlights(out, "ua", j["shoulder"], j["elbow" + sfx], ang["ua"], prim_set, sec_set, WID["ua"])
        _capsule(out, j["elbow" + sfx], j["wrist" + sfx], WID["fa"], fill)
        _highlights(out, "fa", j["elbow" + sfx], j["wrist" + sfx], ang["fa"], prim_set, sec_set, WID["fa"])
        _capsule(out, j["wrist" + sfx], j["hand" + sfx], 6, fill)
        h = j["hand" + sfx]
        out.append(("circle", h[0], h[1], 4.5, fill, OUTLINE, 1.5))

    limb("2", BODY_FAR)
    arm("2", BODY_FAR)
    # torso, neck, head
    head_a = p.torso if p.head is None else p.head
    _capsule(out, j["shoulder"], j["neck"], WID["neck"], BODY)
    _highlights(out, "neck", j["shoulder"], j["neck"], head_a, prim_set, sec_set, WID["neck"])
    _torso(out, j["hip"], j["shoulder"])
    _highlights(out, "torso", j["hip"], j["shoulder"], p.torso, prim_set, sec_set, WID["torso"])
    hc = j["head"]
    out.append(("circle", hc[0], hc[1], LEN["head"], BODY, OUTLINE, 1.5))
    n = _normal("neck", head_a)
    up = _dir(head_a)
    out.append(("circle", hc[0] + n[0] * 5 + up[0] * 1.5, hc[1] + n[1] * 5 + up[1] * 1.5, 1.6, OUTLINE, OUTLINE, 0))
    limb("", BODY)
    arm("", BODY)
    out += front
    return out


def _angles(p: Pose, sfx: str) -> dict[str, float]:
    if sfx == "2":
        return {"ua": _or(p.ua2, p.ua), "fa": _or(p.fa2, p.fa), "th": _or(p.th2, p.th), "sh": _or(p.sh2, p.sh)}
    return {"ua": p.ua, "fa": p.fa, "th": p.th, "sh": p.sh}


# ---- equipment ------------------------------------------------------------------------------
def _pt(ref, j):
    return j[ref] if isinstance(ref, str) else ref


def _props(props: tuple, j: dict) -> tuple[list[Prim], list[Prim]]:
    back: list[Prim] = []
    front: list[Prim] = []
    for pr in props:
        kind, args = pr[0], pr[1:]
        if kind == "plate":                       # barbell seen end-on: plate behind, bar end in front
            c = _pt(args[0] if args else "hand", j)
            r = args[1] if len(args) > 1 else 17
            back.append(("circle", c[0], c[1], r, EQUIP, EQUIP_DARK, 2))
            back.append(("circle", c[0], c[1], r * 0.55, EQUIP_LIGHT, EQUIP_DARK, 1))
            front.append(("circle", c[0], c[1], 3.2, EQUIP_DARK, EQUIP_DARK, 0))
        elif kind in ("dumbbell", "dumbbell2"):
            c = j["hand" if kind == "dumbbell" else "hand2"]
            (back if kind == "dumbbell2" else front).append(("circle", c[0], c[1], 7, EQUIP, EQUIP_DARK, 2))
            (back if kind == "dumbbell2" else front).append(("circle", c[0], c[1], 2.5, EQUIP_DARK, EQUIP_DARK, 0))
        elif kind == "kettlebell":
            c = _pt(args[0] if args else "hand", j)
            d = args[1] if len(args) > 1 else (0, 1)
            kc = (c[0] + d[0] * 11, c[1] + d[1] * 11)
            front.append(("cap", c[0], c[1], kc[0], kc[1], 3, EQUIP_DARK))
            front.append(("circle", kc[0], kc[1], 9, EQUIP, EQUIP_DARK, 2))
        elif kind == "grip":                      # handle / bar end-on (pull-up bar, cable handle)
            c = _pt(args[0] if args else "hand", j)
            front.append(("circle", c[0], c[1], 3.5, EQUIP_DARK, EQUIP_DARK, 0))
        elif kind == "cable":                     # pulley point -> hand
            src, dst = _pt(args[0], j), _pt(args[1] if len(args) > 1 else "hand", j)
            if len(args) < 3 or args[2]:          # weight-stack column under the pulley
                top = min(src[1] - 8, GROUND - 30)
                back.append(("rect", src[0] - 5, top, 10, GROUND - top, EQUIP_LIGHT, EQUIP, 1, 3))
            back.append(("circle", src[0], src[1], 5, EQUIP, EQUIP_DARK, 1.5))
            back.append(("line", src[0], src[1], dst[0], dst[1], 1.6, EQUIP_DARK))
            front.append(("circle", dst[0], dst[1], 3.5, EQUIP_DARK, EQUIP_DARK, 0))
        elif kind == "bench":                     # flat pad x0..x1 with top at y
            x0, x1, y = args
            back.append(("rect", x0 + 10, y + 6, 6, GROUND - y - 6, EQUIP, EQUIP_DARK, 1, 1))
            back.append(("rect", x1 - 16, y + 6, 6, GROUND - y - 6, EQUIP, EQUIP_DARK, 1, 1))
            back.append(("rect", x0, y, x1 - x0, 8, EQUIP_LIGHT, EQUIP_DARK, 1.5, 3))
        elif kind == "pad_line":                  # angled pad / backrest from point at angle, length
            x, y, ang, length = args[:4]
            w = args[4] if len(args) > 4 else 8
            e = _add((x, y), ang, length)
            back.append(("cap", x, y, e[0], e[1], w + 3, EQUIP_DARK))
            back.append(("cap", x, y, e[0], e[1], w, EQUIP_LIGHT))
        elif kind == "post":                      # vertical frame member from y to the floor
            x, y = args[:2]
            back.append(("rect", x - 3, y, 6, GROUND - y, EQUIP, EQUIP_DARK, 1, 1))
        elif kind == "beam":                      # horizontal frame member
            x0, x1, y = args[:3]
            back.append(("rect", x0, y - 3, x1 - x0, 6, EQUIP, EQUIP_DARK, 1, 1))
        elif kind == "roller":                    # foam roller pad on a machine
            c = _pt(args[0], j)
            dx, dy = (args[1] if len(args) > 1 else (0, 0))
            front.append(("circle", c[0] + dx, c[1] + dy, 6.5, EQUIP_LIGHT, EQUIP_DARK, 1.5))
        elif kind == "box":                       # plyo box / step x0..x1, top y
            x0, x1, y = args
            back.append(("rect", x0, y, x1 - x0, GROUND - y + 2, EQUIP_LIGHT, EQUIP_DARK, 1.5, 2))
        elif kind == "plate_floor":               # weight plate lying under feet (calf raise edge)
            x0, x1, h = args
            back.append(("rect", x0, GROUND - h, x1 - x0, h + 2, EQUIP, EQUIP_DARK, 1.5, 2))
        elif kind == "sled":                      # leg-press footplate at a point, angle
            c = _pt(args[0], j)
            ang = args[1]
            d = _dir(ang)
            a = (c[0] + d[0] * 16, c[1] + d[1] * 16)
            b = (c[0] - d[0] * 16, c[1] - d[1] * 16)
            front.append(("cap", a[0], a[1], b[0], b[1], 6, EQUIP_DARK))
        elif kind == "wheel":
            c = _pt(args[0] if args else "hand", j)
            front.append(("circle", c[0], c[1] + 4, 9, EQUIP, EQUIP_DARK, 2))
            front.append(("circle", c[0], c[1] + 4, 3, EQUIP_DARK, EQUIP_DARK, 0))
        elif kind == "mat":
            x0, x1 = args
            back.append(("rect", x0, GROUND - 1, x1 - x0, 4, "#B2DFDB", "#80CBC4", 1, 2))
        elif kind == "band":
            src, dst = _pt(args[0], j), _pt(args[1], j)
            back.append(("line", src[0], src[1], dst[0], dst[1], 2.5, "#26A69A"))
        elif kind == "bar_front":                 # barbell seen from the front, between both hands
            a, b = j["hand2"], j["hand"]
            y = (a[1] + b[1]) / 2
            x0, x1 = min(a[0], b[0]) - 26, max(a[0], b[0]) + 26
            front.append(("line", x0, y, x1, y, 4, EQUIP_DARK))
            if not (len(args) and args[0] == "no_plates"):
                for x in (x0 + 4, x1 - 12):
                    front.append(("rect", x, y - 17, 8, 34, EQUIP, EQUIP_DARK, 1.5, 2))
        elif kind == "bar_line":                  # overhead bar / handle bar x0..x1 at y (behind the hands)
            x0, x1, y = args
            back.append(("line", x0, y, x1, y, 4, EQUIP_DARK))
        elif kind == "rect":                      # generic pad / frame part
            x, y, w, h = args[:4]
            back.append(("rect", x, y, w, h, EQUIP_LIGHT, EQUIP_DARK, 1.5, 3))
        elif kind == "pole":                      # rigid bar from a point to a joint (landmine, T-bar)
            src, dst = _pt(args[0], j), _pt(args[1] if len(args) > 1 else "hand", j)
            back.append(("line", src[0], src[1], dst[0], dst[1], 4, EQUIP_DARK))
        elif kind == "arrow":                     # movement hint: from -> to (points or joints)
            a, b = _pt(args[0], j), _pt(args[1], j)
            front += _arrow(a, b)
    return back, front


def _arrow(a, b) -> list[Prim]:
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    out = [("line", a[0], a[1], b[0], b[1], 2, PRIMARY)]
    for da in (2.6, -2.6):
        out.append(("line", b[0], b[1], b[0] + 7 * math.cos(ang + da), b[1] + 7 * math.sin(ang + da), 2, PRIMARY))
    return out


# ---- front / back view ------------------------------------------------------------------------
SHOULDER_HALF, HIP_HALF = 22, 9
FWID = {"ua": 11, "fa": 9, "th": 17, "sh": 12}

# limb regions: (segment, t0, t1, side, width_fraction); side +1 = outer edge, -1 = inner edge
FRONT_LIMBS: dict[str, list] = {
    "front_delts": [("ua", -0.05, 0.28, 0, 1.0)], "side_delts": [("ua", -0.05, 0.28, 1, 0.75)],
    "biceps": [("ua", 0.35, 0.9, 0, 0.6)], "forearms": [("fa", 0.1, 0.75, 0, 0.8)],
    "quads": [("th", 0.15, 0.9, 0, 0.62)], "adductors": [("th", 0.08, 0.55, -1, 0.4)],
    "abductors": [("th", -0.08, 0.15, 1, 0.6)], "hip_flexors": [("th", -0.02, 0.18, -1, 0.5)],
    "tibialis": [("sh", 0.1, 0.6, 1, 0.4)], "calves": [("sh", 0.1, 0.5, -1, 0.35)],
}
BACK_LIMBS: dict[str, list] = {
    "rear_delts": [("ua", -0.05, 0.28, 0, 1.0)], "side_delts": [("ua", -0.05, 0.28, 1, 0.75)],
    "triceps": [("ua", 0.3, 0.9, 0, 0.6)], "forearms": [("fa", 0.1, 0.75, 0, 0.8)],
    "hamstrings": [("th", 0.3, 0.88, 0, 0.6)], "adductors": [("th", 0.08, 0.55, -1, 0.4)],
    "abductors": [("th", -0.08, 0.15, 1, 0.6)], "calves": [("sh", 0.08, 0.5, 0, 0.7)],
}
# torso regions as ovals relative to the shoulder centre (sx, sy): (dx, dy, w, h), mirrored if dx != 0
FRONT_TORSO: dict[str, list] = {
    "chest": [(10, 9, 19, 14)], "abs": [(0, 33, 14, 28)], "obliques": [(13, 34, 6, 18)],
    "lats": [(17, 19, 5, 14)], "traps": [(9, -3, 9, 5)], "neck": [(0, -6, 6, 9)],
}
BACK_TORSO: dict[str, list] = {
    "traps": [(0, 2, 26, 18), (9, -3, 9, 5)], "upper_back": [(8, 12, 12, 14)], "lats": [(12, 25, 12, 24)],
    "lower_back": [(0, 41, 14, 16)], "glutes": [(8, 55, 17, 16)], "neck": [(0, -6, 6, 9)],
}


def _fdir(a: float, sign: int) -> tuple[float, float]:
    r = math.radians(a)
    return sign * math.sin(r), math.cos(r)


def frontal_joints(p: Pose, hip_y: float) -> dict[str, tuple[float, float]]:
    cx = p.hip[0]
    j = {"hipc": (cx, hip_y), "shc": (cx, hip_y - LEN["torso"] - p.shrug)}
    sx, sy = j["shc"]
    j["neck"] = (sx, sy - LEN["neck"])
    j["head"] = (sx, sy - LEN["neck"] - LEN["head"] + 1)
    sides = (("", 1, (p.ua, p.fa, p.th, p.sh)),
             ("2", -1, (_or(p.ua2, p.ua), _or(p.fa2, p.fa), _or(p.th2, p.th), _or(p.sh2, p.sh))))
    for sfx, sign, (ua, fa, th, sh) in sides:
        s = (sx + sign * SHOULDER_HALF, sy + 3)
        h = (cx + sign * HIP_HALF, hip_y)
        j["shoulder" + sfx], j["hip" + sfx] = s, h
        d = _fdir(ua, sign)
        j["elbow" + sfx] = (s[0] + d[0] * LEN["ua"], s[1] + d[1] * LEN["ua"])
        d = _fdir(fa, sign)
        e = j["elbow" + sfx]
        j["wrist" + sfx] = (e[0] + d[0] * LEN["fa"], e[1] + d[1] * LEN["fa"])
        w = j["wrist" + sfx]
        j["hand" + sfx] = (w[0] + d[0] * LEN["hand"], w[1] + d[1] * LEN["hand"])
        d = _fdir(th, sign)
        j["knee" + sfx] = (h[0] + d[0] * LEN["th"], h[1] + d[1] * LEN["th"])
        d = _fdir(sh, sign)
        k = j["knee" + sfx]
        j["ankle" + sfx] = (k[0] + d[0] * LEN["sh"], k[1] + d[1] * LEN["sh"])
        j["toe" + sfx] = (j["ankle" + sfx][0] + sign * 5, j["ankle" + sfx][1] + 3)
    return j


def _render_frontal(p: Pose, primary=(), secondary=()) -> list[Prim]:
    back_view = p.view == "back"
    prim_set, sec_set = set(primary), set(secondary) - set(primary)
    limbs_map, torso_map = (BACK_LIMBS, BACK_TORSO) if back_view else (FRONT_LIMBS, FRONT_TORSO)
    j = resolve(p)
    out: list[Prim] = [("line", 4, GROUND + 3, W - 4, GROUND + 3, 3, FLOOR)] if p.floor else []
    back, front = _props(p.props, j)
    out += back

    def limb_hl(seg, a, b, ang, sign):
        r = math.radians(ang)
        n = (sign * math.cos(r), -math.sin(r))  # outward normal
        w = FWID[seg]
        for muscles, color in ((sec_set, SECONDARY), (prim_set, PRIMARY)):
            for m in muscles:
                for sg, t0, t1, side, f in limbs_map.get(m, []):
                    if sg != seg:
                        continue
                    hw = w * f
                    off = side * (w - hw) / 2
                    p0 = (a[0] + (b[0] - a[0]) * t0 + n[0] * off, a[1] + (b[1] - a[1]) * t0 + n[1] * off)
                    p1 = (a[0] + (b[0] - a[0]) * t1 + n[0] * off, a[1] + (b[1] - a[1]) * t1 + n[1] * off)
                    out.append(("cap", p0[0], p0[1], p1[0], p1[1], hw, color))

    def angles(sfx):
        if sfx:
            return {"ua": _or(p.ua2, p.ua), "fa": _or(p.fa2, p.fa), "th": _or(p.th2, p.th), "sh": _or(p.sh2, p.sh)}
        return {"ua": p.ua, "fa": p.fa, "th": p.th, "sh": p.sh}

    for sfx, sign in (("", 1), ("2", -1)):  # legs
        ang = angles(sfx)
        _capsule(out, j["hip" + sfx], j["knee" + sfx], FWID["th"], BODY)
        limb_hl("th", j["hip" + sfx], j["knee" + sfx], ang["th"], sign)
        _capsule(out, j["knee" + sfx], j["ankle" + sfx], FWID["sh"], BODY)
        limb_hl("sh", j["knee" + sfx], j["ankle" + sfx], ang["sh"], sign)
        _capsule(out, j["ankle" + sfx], j["toe" + sfx], 7, BODY)

    sx, sy = j["shc"]
    hx, hy = j["hipc"]
    _capsule(out, (sx, sy), j["neck"], 10, BODY)
    # torso: rib cage + waist/pelvis sharing one outline
    shapes = [(sx - 21, sy - 3, 42, 34, 13), (hx - 16, sy + 22, 32, hy - sy - 14, 11)]
    for x, y, w, h, r in shapes:
        out.append(("rect", x - 1.5, y - 1.5, w + 3, h + 3, OUTLINE, OUTLINE, 0, r + 1.5))
    for x, y, w, h, r in shapes:
        out.append(("rect", x, y, w, h, BODY, BODY, 0, r))
    for muscles, color in ((sec_set, SECONDARY), (prim_set, PRIMARY)):
        for m in muscles:
            for dx, dy, w, h in torso_map.get(m, []):
                for sgn in ((1, -1) if dx else (1,)):
                    cx = sx + sgn * dx
                    out.append(("oval", cx - w / 2, sy + dy - h / 2, w, h, color, color, 0))
    out.append(("line", sx, sy + (22 if not back_view else 4), sx, sy + (46 if not back_view else 48), 1, "#B0BEC5"))

    for sfx, sign in (("", 1), ("2", -1)):  # arms over the torso
        ang = angles(sfx)
        _capsule(out, j["shoulder" + sfx], j["elbow" + sfx], FWID["ua"], BODY)
        limb_hl("ua", j["shoulder" + sfx], j["elbow" + sfx], ang["ua"], sign)
        _capsule(out, j["elbow" + sfx], j["wrist" + sfx], FWID["fa"], BODY)
        limb_hl("fa", j["elbow" + sfx], j["wrist" + sfx], ang["fa"], sign)
        h = j["hand" + sfx]
        out.append(("circle", h[0], h[1], 4.5, BODY, OUTLINE, 1.5))

    hc = j["head"]
    out.append(("circle", hc[0], hc[1], LEN["head"] + 1, BODY, OUTLINE, 1.5))
    if not back_view:
        out.append(("circle", hc[0] - 3.5, hc[1] - 1, 1.4, OUTLINE, OUTLINE, 0))
        out.append(("circle", hc[0] + 3.5, hc[1] - 1, 1.4, OUTLINE, OUTLINE, 0))
    out += front
    return out
