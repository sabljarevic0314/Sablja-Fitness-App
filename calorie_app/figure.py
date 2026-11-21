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

from . import body
from .body import OW

W, H = 240, 238          # drawing space (pose coordinates are shifted down by TOP so overhead
GROUND = 190             # arms fit; poses use y in about -20..210 with the floor at GROUND)
TOP = 28

LEN = {"torso": 50, "neck": 8, "head": 10, "ua": 33, "fa": 28, "hand": 8, "th": 45, "sh": 44, "foot": 13}

BODY = "#FFFFFF"
BODY_FAR = "#E6ECEF"
FAR_LINE = "#9AA6AD"
OUTLINE = body.OUTLINE
PRIMARY = body.PRIMARY
SECONDARY = body.SECONDARY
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


def _normal(seg: str, a: float) -> tuple[float, float]:
    """Unit normal pointing to the anterior side of a bone with angle a."""
    r = math.radians(a)
    if seg in ("torso", "neck"):
        return -math.cos(r), math.sin(r)
    return math.cos(r), -math.sin(r)


# ---- primitives -----------------------------------------------------------------------------
# ("poly", [(x, y), ...], fill[, outline, outline_w])
# ("cap", x1, y1, x2, y2, width, color)          capsule (round-capped thick line) - equipment
# ("line", x1, y1, x2, y2, width, color)         butt-capped line
# ("circle", cx, cy, r, fill, outline, outline_w)
# ("oval", x, y, w, h, fill, outline, outline_w)
# ("rect", x, y, w, h, fill, outline, outline_w, radius)
Prim = tuple


def render(p: Pose, primary=(), secondary=()) -> list[Prim]:
    """Primitives in drawing space (W x H)."""
    prims = _render_frontal(p, primary, secondary) if p.view != "side" else _render_side(p, primary, secondary)
    return [_shift(pr) for pr in prims]


def _shift(pr: Prim) -> Prim:
    kind = pr[0]
    if kind == "poly":
        return (kind, [(x, y + TOP) for x, y in pr[1]], *pr[2:])
    if kind in ("cap", "line"):
        return (kind, pr[1], pr[2] + TOP, pr[3], pr[4] + TOP, *pr[5:])
    return (kind, pr[1], pr[2] + TOP, *pr[3:])  # circle (cx, cy), oval / rect (x, y)


def _unit(v):
    ln = math.hypot(*v) or 1.0
    return v[0] / ln, v[1] / ln


def _perp_towards(d, ref):
    """Unit perpendicular of d on the side of vector ref."""
    n = (-d[1], d[0])
    return n if n[0] * ref[0] + n[1] * ref[1] >= 0 else (-n[0], -n[1])


def _render_side(p: Pose, primary=(), secondary=()) -> list[Prim]:
    pr, se = set(primary), set(secondary) - set(primary)
    j = resolve(p)
    out: list[Prim] = [("line", 4, GROUND + 3, W - 4, GROUND + 3, 3, FLOOR)] if p.floor else []
    back, front = _props(p.props, j)
    out += back

    def det(seg, a, b, n, line):
        return body.anatomy(a, b, n, body.SIDE[seg], body.SIDE_ANATOMY.get(seg, []), pr, se, line)

    def leg(sfx: str, fill: str, line: str, draw: bool = True):
        ang = _angles(p, sfx)
        parts, details = [], []
        for seg, a, b in (("th", j["hip"], j["knee" + sfx]), ("sh", j["knee" + sfx], j["ankle" + sfx])):
            n = _normal(seg, ang[seg])
            parts.append((a, b, n, body.SIDE[seg]))
            details += det(seg, a, b, n, line)
        ank, toe, knee = j["ankle" + sfx], j["toe" + sfx], j["knee" + sfx]
        d = _unit((toe[0] - ank[0], toe[1] - ank[1]))
        heel = (ank[0] - d[0] * 3.5, ank[1] - d[1] * 3.5)
        n = _perp_towards(d, (knee[0] - ank[0], knee[1] - ank[1]))
        parts.append((heel, toe, n, body.SIDE["foot"]))
        if not draw:
            return parts, details
        body.group(out, parts, fill, details)

    def arm(sfx: str, fill: str, line: str):
        ang = _angles(p, sfx)
        parts, details = [], []
        for seg, a, b in (("ua", j["shoulder"], j["elbow" + sfx]), ("fa", j["elbow" + sfx], j["wrist" + sfx])):
            n = _normal(seg, ang[seg])
            parts.append((a, b, n, body.SIDE[seg]))
            details += det(seg, a, b, n, line)
        body.group(out, parts, fill, details)
        w, h = j["wrist" + sfx], j["hand" + sfx]
        body.hand(out, w, h, fill)

    leg("2", BODY_FAR, FAR_LINE)
    arm("2", BODY_FAR, FAR_LINE)
    head_a = p.torso if p.head is None else p.head
    tn, nn = _normal("torso", p.torso), _normal("neck", head_a)
    leg_parts, leg_details = leg("", BODY, body.LINE, draw=False)
    parts = [(j["shoulder"], j["neck"], nn, body.SIDE["neck"]), (j["hip"], j["shoulder"], tn, body.SIDE["torso"])]
    # torso + near leg = one silhouette, so hip and glute flow into the thigh without a seam
    body.group(out, parts + leg_parts, BODY, det("torso", j["hip"], j["shoulder"], tn, body.LINE) +
               det("neck", j["shoulder"], j["neck"], nn, body.LINE) + leg_details)
    body.head_side(out, j["head"], _dir(head_a), nn)
    arm("", BODY, body.LINE)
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
SHOULDER_HALF, HIP_HALF = 24, 10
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
    pr, se = set(primary), set(secondary) - set(primary)
    limb_map = body.BACK_ANATOMY if back_view else body.FRONT_ANATOMY
    torso_map = body.BACK_TORSO if back_view else body.FRONT_TORSO
    j = resolve(p)
    out: list[Prim] = [("line", 4, GROUND + 3, W - 4, GROUND + 3, 3, FLOOR)] if p.floor else []
    back, front = _props(p.props, j)
    out += back
    sx, sy = j["shc"]
    hx, hy = j["hipc"]

    def angles(sfx):
        if sfx:
            return {"ua": _or(p.ua2, p.ua), "fa": _or(p.fa2, p.fa), "th": _or(p.th2, p.th), "sh": _or(p.sh2, p.sh)}
        return {"ua": p.ua, "fa": p.fa, "th": p.th, "sh": p.sh}

    def limb(sfx, sign, segs, extra=None, marks=(), draw=True):
        ang = angles(sfx)
        parts, details = [], []
        for seg, a, b in segs:
            r = math.radians(ang[seg])
            n = (sign * math.cos(r), -math.sin(r))  # outward normal
            prof = body.FRONTAL[seg]
            parts.append((a, b, n, prof))
            details += body.anatomy(a, b, n, prof, limb_map.get(seg, []), pr, se)
        if extra:
            parts.append(extra)
        if not draw:
            return parts, details + list(marks)
        body.group(out, parts, BODY, details + list(marks))

    leg_parts, leg_details = [], []
    for sfx, sign in (("", 1), ("2", -1)):  # legs (merged with the torso below)
        ank, toe, knee = j["ankle" + sfx], j["toe" + sfx], j["knee" + sfx]
        foot = (ank, (toe[0] + sign * 2.5, toe[1] + 1), (0, -1), [(0, 3.8, 3.8), (1, 4.0, 3.0)])
        kneecap = ("poly", body.ellipse((knee[0], knee[1] + 1), 3.4, 4.4), None, body.LINE, body.LW) \
            if not back_view else ("poly", [(knee[0] - 4, knee[1] + 3), (knee[0] + 4, knee[1] + 3)], None,
                                   body.LINE, body.LW)
        lp, ld = limb(sfx, sign, (("th", j["hip" + sfx], knee), ("sh", knee, ank)), foot,
                      [kneecap] if body.SHOW_ALL_MUSCLES else [], draw=False)
        leg_parts += lp
        leg_details += ld

    def pt(dx, dy, mirror=1):
        y = hy + float(dy[1:]) if isinstance(dy, str) else sy + dy
        return sx + mirror * dx, y

    neck = [pt(-5.6, -12), pt(5.6, -12), pt(6.4, 0), pt(-6.4, 0)]
    right = [pt(dx, dy) for dx, dy in body.TORSO_FRONT]
    left = [pt(dx, dy, -1) for dx, dy in reversed(body.TORSO_FRONT)]
    torso = body.smooth(right + left, 1)
    # one silhouette: every outline first (grown by OW), then every fill -> no seams at hips and neck
    for a, b, n, prof in leg_parts:
        out.append(("poly", body.part_poly(a, b, n, prof, body.OW), body.OUTLINE))
    for shape in (neck, torso):   # stroke centred on the edge (Pillow draws polygon outlines inside)
        out.append(("poly", shape, body.OUTLINE))
        out += [("cap", *shape[i - 1], *shape[i], body.OW * 2, body.OUTLINE) for i in range(len(shape))]
    for a, b, n, prof in leg_parts:
        out.append(("poly", body.part_poly(a, b, n, prof), BODY))
    for shape in (neck, torso):
        out.append(("poly", shape, BODY))
    out += leg_details
    for keys, shape in torso_map:
        colour = body.colour_for(keys, pr, se)
        if colour is None and not body.SHOW_ALL_MUSCLES:
            continue
        for mirror in (1, -1):
            out.append(("poly", body.smooth([pt(dx, dy, mirror) for dx, dy in shape], 2), colour,
                        body.muscle_line(colour), body.LW))
    if back_view:
        for k in range(6):                                                   # dotted spine
            y = sy + 30 + k * 3.2
            out.append(("line", sx, y, sx, y + 1.4, 1.4, body.LINE))
    else:
        out.append(("oval", sx - 1.2, sy + 40.5, 2.4, 2.8, body.LINE, body.LINE, 0))      # navel

    for sfx, sign in (("", 1), ("2", -1)):  # arms over the torso
        limb(sfx, sign, (("ua", j["shoulder" + sfx], j["elbow" + sfx]), ("fa", j["elbow" + sfx], j["wrist" + sfx])))
        body.hand(out, j["wrist" + sfx], j["hand" + sfx], BODY, thumb_side=-sign)

    body.head_front(out, j["head"], back_view)
    out += front
    return out
