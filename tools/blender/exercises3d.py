"""3D scene per exercise step: pose + equipment (+ camera per exercise). Runs inside Blender via
render_exercises.py. Coordinates: ex frame (x forward, y the person's left, z up, metres), see rig3d.py.

Each step is a function (P, E): P = render_exercises.Poser (pose / arms / legs / landmarks / grip points),
E = equipment3d. Arm / leg values are given for the LEFT side and mirrored unless a call says only="L"/"R".
Body: hip joints 0.93 m high when standing, shoulder joints ~1.38 m, arm reach shoulder->grip ~0.59 m,
leg hip->ankle ~0.86 m.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from math import cos, radians as rad, sin

ANK = 0.075          # ankle joint height when standing on the floor
Z0 = 0.93            # hip joint height standing
TOP = 0.44           # flat bench pad top


@dataclass
class Scene:
    az: float = 0.0             # camera azimuth: 0 side (facing right), 90 front, -90 back, 30 = 3/4 front
    el: float = 8.0
    steps: list = field(default_factory=list)
    floor: bool = True
    margin: float = 0.1
    min_scale: float = 1.7


SCENES: dict[str, Scene] = {}


def scene(key, az=0.0, el=8.0, **kw):
    def deco(fn):
        SCENES[key] = Scene(az, el, fn(), **kw)
        return fn
    return deco


def alias(key, src, az=None, el=None):
    s = SCENES[src]
    SCENES[key] = Scene(s.az if az is None else az, s.el if el is None else el, s.steps, s.floor, s.margin,
                        s.min_scale)


def three(make, ts=(0.0, 0.5, 1.0)):
    return [make(t) for t in ts]


def lerp(a, b, t):
    if isinstance(a, (int, float)):
        return a + (b - a) * t
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def unit(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


def add(a, b, k=1.0):
    return tuple(x + y * k for x, y in zip(a, b))


# ---- common body set-ups --------------------------------------------------------------------------------
def standing(P, x=0.0, z=Z0, width=0.11, toe_out=0.15, knee_out=0.08, **pose):
    P.pose(pelvis=(x, 0, z), **pose)
    P.legs((x + 0.0, width, ANK), knee=(1, knee_out, 0), toe=(1, toe_out, 0))


def hinge(P, deg, knees=0.15, width=0.12, x_feet=0.0, **pose):
    """Hip hinge with a flat back: torso pitched forward `deg`, hips pushed back, knees soft (0..1)."""
    back = 0.24 * sin(rad(deg)) * (1 - 0.3 * knees)
    z = Z0 - 0.02 - 0.18 * knees - 0.05 * sin(rad(deg))
    P.pose(pelvis=(x_feet - back, 0, z), pitch=deg, **pose)
    P.legs((x_feet, width, ANK), knee=(1, 0.08, 0), toe=(1, 0.15, 0))


def squat_pose(P, depth, x=0.0, lean=None, width=0.17, **pose):
    """depth 0 = standing, 1 = thighs parallel."""
    lean = 45 * depth if lean is None else lean
    P.pose(pelvis=(x - 0.2 * depth, 0, Z0 - 0.47 * depth), pitch=lean, lumbar=-4 * depth, **pose)
    P.legs((x, width, ANK), knee=(1, 0.35, 0), toe=(1, 0.35, 0))


def supine_bench(P, top=TOP, **pose):
    P.pose(pelvis=(0, 0, top + 0.1), pitch=-90, **pose)
    P.legs((0.48, 0.26, ANK), knee=(0.2, 0.3, 1), toe=(1, 0.25, 0))


def incline(P, E, deg, seat_top=0.46, hinge_x=0.0, feet=True, **pose):
    """Sit on an adjustable bench, back on the backrest at `deg` from horizontal."""
    th = rad(deg)
    n = (sin(th), 0, cos(th))
    d = (-cos(th), 0, sin(th))
    pelvis = add(add((hinge_x, 0, seat_top), n, 0.1), d, 0.05)
    P.pose(pelvis=pelvis, pitch=-(90 - deg), **pose)
    if feet:
        P.legs((hinge_x + 0.58, 0.24, ANK), knee=(0.4, 0.25, 1), toe=(1, 0.2, 0))
    E.incline_bench(hinge_x, hinge_x + 0.42, seat_top, deg)


def seated(P, seat_top=0.47, x=0.0, feet_x=0.42, width=0.17, pitch=0.0, **pose):
    P.pose(pelvis=(x, 0, seat_top + 0.1), pitch=pitch, **pose)
    P.legs((x + feet_x, width, ANK), knee=(0.3, 0.15, 1), toe=(1, 0.15, 0))


def body_line(P, ankle, shoulder_z, ankle_y=0.1, prone=True, **pose):
    """Straight body from the ankles (ex point, x) to the shoulders at height shoulder_z (plank / push-up)."""
    ax, az = ankle
    D = 1.31
    phi = math.asin(max(-1, min(1, (shoulder_z - az) / D)))
    sgn = 1 if prone else -1          # prone: head towards +x; supine (inverted row): head towards -x
    pelvis = (ax + sgn * 0.86 * cos(phi), 0, az + 0.86 * sin(phi))
    P.pose(pelvis=pelvis, pitch=(90 - math.degrees(phi)) if prone else -(90 - math.degrees(phi)), **pose)
    return phi


def toes_down(P, ankle, phi, y=0.1):
    """Feet of a plank / push-up: toes tucked on the floor behind."""
    P.legs((ankle[0], y, ankle[1]), knee=(0, 0.05, -1), foot="free", ankle_deg=-28)


def hang_bar(P, z):
    """Grip height for straight arms hanging in front of the thighs."""
    return z


def dumbbells(P, E, size=1.0, only=None):
    for s in ("L", "R") if only is None else (only,):
        _, _, ax = P.axes(s)
        E.dumbbell(tuple(P.g(s)), tuple(ax), size)


def bar(P, E, length=2.2, plates=((0.225, 0.045),), **kw):
    E.barbell(tuple(P.mid()), tuple(P.bar_axis()), length=length, plates=plates, **kw)


SMALL_PLATES = ((0.16, 0.035),)
CURL_BAR = dict(length=1.5, inner=0.45, plates=SMALL_PLATES)


# ======================================================================================================
# CHEST
# ======================================================================================================
def _bench_press(top_h, low_h, grip=0.29, elbow_out=0.6, low_x=0.06):
    def make(t):
        def f(P, E):
            supine_bench(P)
            sh = P.L("shoulderL")
            h = lerp(top_h, low_h, t)
            P.arms((sh.x + 0.10 + low_x * t, grip, sh.z + h), elbow=(0.1, elbow_out, -1), palm=(1, 0, 0.15))
            E.bench(-0.85, 0.3, TOP)
            E.rack(-0.66, half=0.56, hooks=(1.03,))
            bar(P, E)
        return f
    return make


@scene("bench_press", az=48, el=26)
def _():
    m = _bench_press(0.52, 0.1)
    return [m(0), m(0.55), m(1)]


@scene("close_grip_bench", az=48, el=26)
def _():
    m = _bench_press(0.52, 0.12, grip=0.17, elbow_out=0.2)
    return [m(0), m(0.55), m(1)]


@scene("incline_bench_press", az=45, el=20)
def _():
    def make(t):
        def f(P, E):
            incline(P, E, 35)
            sh = P.L("shoulderL")
            up = unit((sin(rad(35)) * 0.4, 0, 1))
            g = add((sh.x + 0.12, 0.29, sh.z), up, lerp(0.53, 0.12, t))
            P.arms(g, elbow=(0.2, 0.6, -1), palm=(1, 0, 0.4))
            E.rack(-0.55, half=0.56, hooks=(1.45,))
            bar(P, E)
        return f
    return [make(0), make(0.55), make(1)]


@scene("decline_bench_press", az=45, el=22)
def _():
    def make(t):
        def f(P, E):
            deg = 18
            # head lower (towards -x), hips high, knees hooked under the rollers at the high end
            P.pose(pelvis=(0.05, 0, 0.62), pitch=-(90 + deg))
            P.legs((0.45, 0.12, 0.52), knee=(0.2, 0.15, 1), foot="free", ankle_deg=-10)
            sh = P.L("shoulderL")
            g = (sh.x + 0.12 + 0.06 * t, 0.29, sh.z + lerp(0.53, 0.1, t))
            P.arms(g, elbow=(0.1, 0.6, -1), palm=(1, 0, 0.1))
            a = rad(deg)
            # decline pad from the head end (low) up to the hips, then the leg-hook post
            E.slab((-0.95, 0, 0.52 - 0.95 * sin(a) + 0.02), (0.15, 0, 0.52 + 0.15 * sin(a) + 0.02), 0.28, 0.07,
                   up=(sin(a), 0, cos(a)), mat="pad")
            E.cyl((-0.75, 0, 0.05), (-0.75, 0, 0.25), 0.03, "frame")
            E.box((-0.75, 0, 0.025), (0.08, 0.42, 0.05), "frame")
            E.cyl((0.2, 0, 0.05), (0.2, 0, 0.5), 0.03, "frame")
            E.cyl((0.2, 0, 0.5), (0.42, 0, 0.62), 0.025, "frame")
            E.box((0.2, 0, 0.025), (0.08, 0.42, 0.05), "frame")
            for z in (0.55, 0.38):
                E.roller((0.5, 0, z), (0, 1, 0), r=0.05, length=0.36)
            E.cyl((0.45, 0, 0.3), (0.5, 0, 0.6), 0.02, "frame")
            E.rack(-0.62, half=0.56, hooks=(0.95,))
            bar(P, E)
        return f
    return [make(0), make(0.55), make(1)]


def _db_press(incline_deg=None):
    def make(t):
        def f(P, E):
            if incline_deg:
                incline(P, E, incline_deg)
            else:
                supine_bench(P)
                E.bench(-0.85, 0.3, TOP)
            sh = P.L("shoulderL")
            up = unit((sin(rad(incline_deg or 0)) * 0.4, 0, 1))
            top = add((sh.x + 0.03, 0.17, sh.z), up, 0.54)
            low = add((sh.x + 0.07, 0.36, sh.z), up, 0.06)
            P.arms(lerp(top, low, t), elbow=(0.1, 1, -1), palm=(1, 0, 0.2))
            dumbbells(P, E)
        return f
    return make


@scene("db_bench_press", az=50, el=26)
def _():
    m = _db_press()
    return [m(0), m(1), m(0.3)]


@scene("incline_db_press", az=45, el=20)
def _():
    m = _db_press(35)
    return [m(0), m(1), m(0.3)]


@scene("db_fly", az=62, el=24)
def _():
    def make(t):
        def f(P, E):
            supine_bench(P)
            sh = P.L("shoulderL")
            a = rad(4 + 76 * t)
            g = (sh.x + 0.02, sh.y + 0.03 + 0.5 * sin(a), sh.z + 0.5 * cos(a) + 0.02)
            P.arms(g, elbow=(-0.3, 0.6 * (1 - t) + 0.2, -0.3 - 0.7 * t), palm=(0, -1, 0.25 * t))
            E.bench(-0.85, 0.3, TOP)
            dumbbells(P, E)
        return f
    return [make(0), make(0.55), make(1)]


@scene("cable_crossover", az=78, el=8)
def _():
    def make(t):
        def f(P, E):
            P.pose(pelvis=(0.0, 0, 0.91), pitch=14, neck=-8)
            P.leg("L", (0.22, 0.13, ANK), knee=(1, 0.1, 0), toe=(1, 0.12, 0))
            P.leg("R", (-0.28, -0.13, ANK), knee=(1, -0.05, 0), toe=(1, -0.1, 0))
            a = rad(lerp(68, 5, t))                    # angle of the arm out from the midline
            sh = P.L("shoulderL")
            r = 0.56
            g = (sh.x + 0.1 + 0.22 * t + 0.12 * sin(rad(180 * t)), 0.06 + r * sin(a),
                 lerp(sh.z + 0.1, sh.z - 0.45, t))
            P.arms(g, elbow=(-0.5, 0.6, lerp(0.4, -0.6, t)), palm=lerp((0.3, -0.2, -1), (0.2, -1, 0), t),
                   hand="grip")
            for s, sg in (("L", 1), ("R", -1)):
                pul = E.cable_tower((-0.35, sg * 1.05), 2.0, (0.6, -sg, 0))
                fd, pn, ax = P.axes(s)
                tip = E.d_handle(tuple(P.g(s)), tuple(ax), tuple(a_ - b_ for a_, b_ in zip(pul, P.g(s))))
                E.cable(pul, tip)
        return f
    return [make(0), make(0.5), make(1)]


def _machine_seat(E, seat_top=0.47, back_x=-0.17, back_deg=8, tower=True):
    """Seat + backrest of a selectorised upper-body machine (backrest leaning back by back_deg)."""
    E.seat(-0.12, 0.3, seat_top)
    a = rad(back_deg)
    b0 = (back_x, 0, seat_top + 0.04)
    b1 = (back_x - 0.68 * sin(a), 0, seat_top + 0.04 + 0.68 * cos(a))
    E.backrest(b0, b1, normal=(cos(a), 0, sin(a)))
    E.frame_post(back_x - 0.12, 0, 0.0, 1.35)
    E.box((back_x - 0.05, 0, 0.5), (0.18, 0.06, 0.05), "frame")
    if tower:
        E.stack_tower(back_x - 0.55, 0, 1.95, facing=(1, 0, 0))
        E.box((back_x - 0.33, 0, 1.92), (0.5, 0.08, 0.07), "frame")


@scene("machine_chest_press", az=38, el=14)
def _():
    def make(t):
        def f(P, E):
            seated(P, 0.47, pitch=-6, feet_x=0.45)
            sh = P.L("shoulderL")
            g = (sh.x + lerp(0.22, 0.56, t), 0.25, sh.z - 0.1)
            P.arms(g, elbow=(-0.6, 0.8, -0.4), palm=(0, -1, 0), hand="grip")
            _machine_seat(E)
            # converging lever arms: pivots high behind the shoulders, swinging down to the handles
            for s, sg in (("L", 1), ("R", -1)):
                gp = P.g(s)
                piv = (-0.25, sg * 0.42, 1.62)
                E.lever_handles(piv, [tuple(gp)])
                E.box((piv[0], piv[1], piv[2]), (0.1, 0.1, 0.1), "steel")
                E.frame_post(-0.25, sg * 0.42, 0.0, 1.6)
        return f
    return [make(0), make(0.55), make(1)]


@scene("pec_deck", az=55, el=14)
def _():
    def make(t):
        def f(P, E):
            seated(P, 0.47, feet_x=0.45)
            for s, sg in (("L", 1), ("R", -1)):
                sh = P.L("shoulder" + s)
                a = rad(lerp(-10, 108, t))         # upper arm: 0 = straight out to the side, 90 = forward
                el = (sh.x + 0.26 * sin(a), sh.y + sg * 0.26 * cos(a), sh.z - 0.03)
                sw = (cos(a), -sg * sin(a), 0)     # swing direction (the way the forearm pushes the pad)
                g = add(add(el, (0, 0, 0.25)), sw, 0.02)
                P.arm(s, g, elbow=(-0.3 * cos(a), sg * 0.3 * sin(a), -1), palm=sw, hand="grip")
                pad_lo, pad_hi = add(el, sw, 0.07), add(add(el, sw, 0.07), (0, 0, 0.3))
                E.slab(pad_lo, pad_hi, 0.11, 0.06, up=sw, mat="pad")
                piv = (sh.x - 0.03, sh.y - sg * 0.1, 1.72)
                E.tube_path([piv, add(pad_hi, sw, 0.03)], 0.022, "frame")
                E.box(piv, (0.09, 0.09, 0.09), "steel")
            _machine_seat(E, back_deg=4)
            E.box((-0.3, 0, 1.78), (0.25, 0.75, 0.08), "frame")
            E.frame_post(-0.3, 0.0, 0.0, 1.8)
        return f
    return [make(0), make(0.55), make(1)]


@scene("push_up", az=28, el=12)
def _():
    def make(t):
        def f(P, E):
            ankle = (-0.75, 0.12)
            shz = lerp(0.55, 0.22, t)
            phi = body_line(P, ankle, shz)
            sh = P.L("shoulderL")
            P.arms((sh.x + 0.02, 0.28, 0.042), elbow=(-0.8, 0.6, 0.3), palm=(0, 0, -1), hand="flat",
                   fingers_dir=(1, 0.15, 0))
            toes_down(P, ankle, phi)
            E.mat(-1.0, 0.6)
        return f
    return [make(0), make(0.5), make(1)]


@scene("diamond_push_up", az=40, el=14)
def _():
    def make(t):
        def f(P, E):
            ankle = (-0.75, 0.12)
            shz = lerp(0.6, 0.24, t)
            phi = body_line(P, ankle, shz)
            sh = P.L("shoulderL")
            P.arms((sh.x + 0.1, 0.05, 0.042), elbow=(-1, 0.25, 0.1), palm=(0, 0, -1), hand="flat",
                   fingers_dir=(0.7, -0.7, 0))
            toes_down(P, ankle, phi)
            E.mat(-1.0, 0.6)
        return f
    return [make(0), make(0.5), make(1)]


def _dip(lean, t, bars=True):
    def f(P, E):
        bar_z = 1.22
        drop = lerp(0.0, 0.36, t)
        P.pose(pelvis=(-0.1 * sin(rad(lean)) - 0.02, 0, bar_z + 0.08 - drop),
               pitch=lean + 8 * t * (lean > 15), neck=-5)
        hip = P.L("hipL")
        P.legs((hip.x - 0.3, 0.05, hip.z - 0.64), knee=(1, 0, -0.3), foot="free", ankle_deg=25)
        sh = P.L("shoulderL")
        P.arms((sh.x + 0.05 + 0.03 * t, 0.27, bar_z + 0.03), elbow=(-1, 0.25 if lean > 15 else 0.05, 0.1),
               palm=(0.2, -1, -0.5), hand="grip")
        if bars:
            E.dip_bars(bar_z, -0.45, 0.55, half=0.27)
    return f


@scene("chest_dip", az=35, el=6)
def _():
    return [_dip(25, 0), _dip(25, 0.55), _dip(25, 1)]


@scene("triceps_dip", az=35, el=6)
def _():
    return [_dip(4, 0), _dip(4, 0.55), _dip(4, 0.9)]


# ======================================================================================================
# BACK
# ======================================================================================================
@scene("deadlift", az=50, el=8)
def _():
    def make(t):
        def f(P, E):
            # bar over mid-foot; hips rise with the bar, back angle stays flat
            barz = lerp(0.225, 0.8, [0, 0.42, 1][t])
            deg = [56, 40, 0][t]
            pz = [0.6, 0.73, Z0 - 0.01][t]
            px = [-0.25, -0.21, -0.02][t]
            P.pose(pelvis=(px, 0, pz), pitch=deg, neck=-[22, 15, 0][t])
            P.legs((0.0, 0.14, ANK), knee=(1, 0.2, 0), toe=(1, 0.18, 0))
            barx = [0.05, 0.08, 0.1][t]
            P.arms((barx, 0.24, barz), elbow=(-1, 0.25, 0), palm=(-1, 0, 0))
            if t == 2:
                P.arms((P.L("shoulderL").x + 0.1, 0.24, P.L("shoulderL").z - 0.575), elbow=(-1, 0.25, 0),
                       palm=(-1, 0, 0))
            bar(P, E)
        return f
    return [make(0), make(1), make(2)]


def _hang(P, E, z_frac, grip=0.36, palm=(1, 0, 0), bar_z=2.45, legs="straight", pitch=-6, extra=None):
    """Hanging from a pull-up bar; z_frac 0 = dead hang, 1 = chin over the bar."""
    hz = bar_z - lerp(0.93, 0.6, z_frac)
    P.pose(pelvis=(-0.07 * (1 - z_frac) - 0.06 * z_frac, 0, hz), pitch=pitch, thoracic=-12 * z_frac,
           neck=-10 * z_frac, shrug=-5 * z_frac)
    if legs == "straight":
        P.legs((0.06, 0.06, hz - 0.85), knee=(1, 0, 0), foot="free", ankle_deg=22)
    elif extra:
        extra(P)
    P.arms((0, grip, bar_z), elbow=(-0.15, 1, -0.4) if grip > 0.25 else (0.25, 0.25, -1), palm=palm)
    E.pullup_bar((0, 0, bar_z), half=0.75)


@scene("pull_up", az=-145, el=8)
def _():
    return three(lambda t: lambda P, E: _hang(P, E, t))


@scene("chin_up", az=40, el=6)
def _():
    return three(lambda t: lambda P, E: _hang(P, E, t, grip=0.17, palm=(-1, 0, 0)))


@scene("dead_hang", az=-145, el=8)
def _():
    return [lambda P, E: _hang(P, E, 0, grip=0.26), lambda P, E: _hang(P, E, 0.04, grip=0.26),
            lambda P, E: _hang(P, E, 0.0, grip=0.26)]


def _pulldown_machine(E, P=None, attach=None, low=False):
    """Lat pulldown station: seat, thigh pads, column in front with the top pulley."""
    E.seat(-0.15, 0.22, 0.47)
    for sg in (1, -1):
        E.roller((0.2, sg * 0.15, 0.7), (0, 1, 0), r=0.055, length=0.2)
    E.cyl((0.2, -0.05, 0.7), (0.2, 0.05, 0.7), 0.02, "steel")
    E.frame_post(0.42, 0, 0.0, 2.35)
    E.box((0.42, 0, 0.7), (0.3, 0.06, 0.05), "frame")
    E.box((0.15, 0, 2.35), (0.6, 0.08, 0.08), "frame")
    E.stack_tower(0.62, 0, 2.0, facing=(-1, 0, 0))
    pul = (0.0, 0, 2.3)
    E.disc(pul, (0, 1, 0), 0.05, 0.03, "steel")
    if attach is not None:
        E.cable(pul, attach)


@scene("lat_pulldown", az=-125, el=10)
def _():
    def make(t):
        def f(P, E):
            seated(P, 0.47, pitch=-lerp(4, 16, min(1, t * 2)), feet_x=0.38, thoracic=-6 * t)
            sh = P.L("shoulderL")
            z = lerp(sh.z + 0.5, sh.z - 0.08, t)
            P.arms((sh.x + lerp(0.08, 0.02, t), 0.42, z), elbow=(-0.3, 1, -0.6), palm=(1, 0, 0))
            att = E.straight_handle(tuple(P.g("L")), tuple(P.g("R")), (0, 0, 1), extra=0.2, bent=0.08)
            _pulldown_machine(E, attach=att)
        return f
    return [make(0), make(0.55), make(1)]


@scene("close_grip_pulldown", az=-128, el=12)
def _():
    def make(t):
        def f(P, E):
            seated(P, 0.47, pitch=-lerp(4, 14, min(1, t * 2)), feet_x=0.38, thoracic=-6 * t)
            sh = P.L("shoulderL")
            z = lerp(sh.z + 0.53, sh.z - 0.06, t)
            P.arms((sh.x + lerp(0.12, 0.12, t), 0.06, z), elbow=(lerp(0.3, -0.4, t), 0.3, -1), palm=(0, -1, 0))
            att = E.v_handle(tuple(P.g("L")), tuple(P.g("R")), (0, 0, 1))
            _pulldown_machine(E, attach=att)
        return f
    return [make(0), make(0.55), make(1)]


@scene("seated_cable_row", az=22, el=10)
def _():
    def make(t):
        def f(P, E):
            seat = 0.3
            P.pose(pelvis=(0, 0, seat + 0.1), pitch=lerp(32, -4, min(1, t * 1.6)), thoracic=-5 * t)
            P.legs((0.70, 0.13, 0.26), knee=(0.2, 0.1, 1), foot=((0.35, 0.05, 1), (-1, 0, 0.35)))
            sh = P.L("shoulderL")
            g = (lerp(sh.x + 0.56, 0.32, t), 0.07, lerp(sh.z - 0.12, 0.72, t))
            P.arms(g, elbow=(-0.6, 0.35, -0.8), palm=(0, -1, 0))
            att = E.v_handle(tuple(P.g("L")), tuple(P.g("R")), (1, 0, -0.1))
            E.slab((-0.35, 0, seat - 0.04), (0.62, 0, seat - 0.04), 0.3, 0.08, mat="pad")
            for x in (-0.25, 0.52):
                E.cyl((x, 0, 0.04), (x, 0, seat - 0.08), 0.03, "frame")
                E.box((x, 0, 0.025), (0.08, 0.4, 0.05), "frame")
            E.box((0.92, 0, 0.035), (0.86, 0.08, 0.05), "frame")
            E.slab((0.80, 0, 0.10), (0.84, 0, 0.44), 0.42, 0.04, up=(-1, 0, 0.3), mat="frame")
            pul = (1.16, 0, 0.42)
            E.box((1.24, 0, 0.42), (0.20, 0.08, 0.14), "frame")
            E.disc(pul, (0, 1, 0), 0.05, 0.03, "steel")
            E.stack_tower(1.35, 0, 1.6, facing=(-1, 0, 0))
            E.cable(pul, att)
        return f
    return [make(0), make(0.6), make(1)]


def _row(t, grip=0.26, deg=58, palm=(-1, 0, 0), elbow_out=0.25, finish_z=0.12):
    """Bent-over row: hands hang under the shoulders (t=0) and are pulled to the lower ribs (t=1)."""
    def f(P, E):
        hinge(P, deg, knees=0.35)
        sh = P.L("shoulderL")
        hang = (sh.x + 0.03, grip, sh.z - 0.57)
        top = (P.L("hipL").x + 0.3, grip - 0.02, P.L("hipL").z + finish_z + 0.14)
        P.arms(lerp(hang, top, t), elbow=(-0.6, elbow_out, 1.0), palm=palm)
        bar(P, E)
    return f


@scene("barbell_row", az=38, el=10)
def _():
    return three(lambda t: _row(t))


@scene("t_bar_row", az=35, el=14)
def _():
    def make(t):
        def f(P, E):
            hinge(P, 52, knees=0.4, width=0.17)
            sh = P.L("shoulderL")
            hang = (sh.x + 0.04, 0.05, sh.z - 0.56)
            top = (sh.x - 0.04, 0.05, sh.z - 0.3)
            P.arms(lerp(hang, top, t), elbow=(-0.7, 0.3, 0.8), palm=(0, -1, 0))
            # landmine: pivot on the floor behind, bar runs forward between the legs to the plates
            g = P.mid()
            pivot = (-1.45, 0, 0.06)
            d = unit((g.x - pivot[0], 0, g.z - pivot[2]))
            sleeve = add((g.x, 0, g.z), d, 0.08)
            E.cyl(pivot, sleeve, 0.016, "steel_dark")
            E.cyl(sleeve, add(sleeve, d, 0.35), 0.025, "steel")
            E.plate(add(sleeve, d, 0.07), d, 0.225, 0.045)
            E.plate(add(sleeve, d, 0.12), d, 0.225, 0.045)
            E.box(pivot, (0.18, 0.18, 0.1), "frame")
            E.v_handle(tuple(P.g("L")), tuple(P.g("R")), (0, 0, 1))
        return f
    return [make(0), make(0.5), make(1)]


@scene("db_row", az=18, el=14)
def _():
    def make(t):
        def f(P, E):
            # left knee and left hand on the bench, right foot on the floor, rowing with the right arm
            P.pose(pelvis=(-0.2, 0, 0.78), pitch=78, twist=-6 * t, neck=-12)
            P.leg("L", (-0.62, 0.1, 0.55), knee=(0, 0, -1), foot="free", ankle_deg=25)
            P.leg("R", (-0.05, -0.32, ANK), knee=(1, -0.1, 0), toe=(1, -0.1, 0))
            sh = P.L("shoulderL")
            P.arm("L", (sh.x + 0.04, 0.2, 0.56), elbow=(-1, 0.2, 0.2), palm=(0, 0, -1), hand="flat",
                  fingers_dir=(1, 0, 0))
            shr = P.L("shoulderR")
            hang = (shr.x + 0.04, -0.27, shr.z - 0.56)
            top = (shr.x - 0.2, -0.25, shr.z - 0.2)
            P.arm("R", lerp(hang, top, t), elbow=(-0.8, -0.1, 0.8), palm=(0, 1, 0))
            dumbbells(P, E, only="R")
            E.bench(-0.75, 0.45, 0.5, y=0.12)
        return f
    return [make(0), make(0.55), make(1)]


@scene("machine_row", az=-38, el=14)
def _():
    def make(t):
        def f(P, E):
            seated(P, 0.48, pitch=6, feet_x=0.36)
            sh = P.L("shoulderL")
            g = (lerp(sh.x + 0.58, sh.x + 0.1, t), 0.2, sh.z - 0.2)
            P.arms(g, elbow=(-1, 0.3, -0.5), palm=(0, -1, 0))
            E.seat(-0.12, 0.25, 0.48)
            chest = P.L("chest")
            pad_x = chest.x + 0.17
            E.slab((pad_x, 0, 0.85), (pad_x, 0, 1.28), 0.3, 0.08, up=(-1, 0, 0), mat="pad")
            E.cyl((pad_x + 0.08, 0, 1.05), (0.9, 0, 1.05), 0.03, "frame")
            E.frame_post(0.95, 0, 0.0, 1.75)
            E.box((0.95, 0, 0.025), (0.5, 0.6, 0.05), "frame")
            E.cyl((-0.05, 0, 0.3), (0.95, 0, 0.3), 0.03, "frame")
            piv = (0.95, 0, 1.72)
            E.box((0.88, 0, 1.75), (0.22, 0.62, 0.07), "frame")
            for s, sg in (("L", 1), ("R", -1)):
                gp = P.g(s)
                E.lever_handles((0.88, sg * 0.28, 1.72), [tuple(gp)])
            _ = piv
        return f
    return [make(0), make(0.55), make(1)]


@scene("inverted_row", az=35, el=16)
def _():
    def make(t):
        def f(P, E):
            bar_z = 0.98
            ankle = (0.95, 0.08)
            shz = lerp(bar_z - 0.58, bar_z - 0.16, t)
            body_line(P, ankle, shz, prone=False)
            sh = P.L("shoulderL")
            bx = sh.x + 0.04 if t == 0 else None
            P.arms((sh.x + 0.05 + 0.08 * t, 0.3, bar_z), elbow=(-0.5, 0.6, -0.7), palm=(1, 0, 0.2))
            P.legs((ankle[0], 0.1, ankle[1]), knee=(0, 0, 1), foot="free", ankle_deg=20)
            E.rack(P.mid().x - 0.02, half=0.62, hooks=(bar_z,), height=1.5)
            E.barbell((P.mid().x, 0, bar_z), (0, 1, 0), plates=((0.225, 0.045),))
            _ = bx
        return f
    return [make(0), make(0.55), make(1)]


@scene("straight_arm_pulldown", az=22, el=8)
def _():
    def make(t):
        def f(P, E):
            P.pose(pelvis=(-0.08, 0, 0.9), pitch=22, neck=-10)
            P.legs((0.04, 0.12, ANK), knee=(1, 0.08, 0), toe=(1, 0.15, 0))
            sh = P.L("shoulderL")
            up, fwd = P.up(), P.fwd()
            a = rad(lerp(105, 8, t))                   # arm angle from hanging (torso-down) forwards
            d = tuple(-up * cos(a) + fwd * sin(a))
            g = add((sh.x, 0.22, sh.z), d, 0.585)
            P.arms(g, elbow=(-0.3, 0.3, -1),
                   palm=tuple(-(fwd * cos(a)) - up * sin(a)))
            pul = E.cable_tower((1.05, 0), 2.05, (-1, 0, 0))
            att = E.straight_handle(tuple(P.g("L")), tuple(P.g("R")),
                                    tuple(a_ - b_ for a_, b_ in zip(pul, P.mid())), extra=0.1)
            E.cable(pul, att)
        return f
    return [make(0), make(0.5), make(1)]


@scene("db_pullover", az=18, el=18)
def _():
    def make(t):
        def f(P, E):
            supine_bench(P)
            sh = P.L("shoulderL")
            a = rad(lerp(0, 105, t))                  # arc from over the chest back over the head
            d = (-sin(a), 0, cos(a))
            r = 0.5
            g = add((sh.x + 0.02, 0.06, sh.z), d, r)
            P.arms(g, elbow=(-cos(a) * 0.2, 0.6, -0.2 - 0.8 * sin(a)), palm=add(d, (0, -0.6, 0)), hand="grip")
            c = add(tuple(P.mid()), d, 0.08)
            E.dumbbell(c, d, 1.1)
            E.bench(-0.85, 0.3, TOP)
        return f
    return [make(0), make(0.6), make(1)]


@scene("back_extension", az=8, el=8)
def _():
    def make(t):
        def f(P, E):
            k = rad(45)
            hip = (0.0, 0, 0.98)
            legdir = (-cos(k), 0, -sin(k))
            deg = 45 + [0, 80, 0][t]
            P.pose(pelvis=hip, pitch=deg, lumbar=[0, 8, 0][t], neck=-[10, 30, 10][t])
            P.legs(add(hip, legdir, 0.84), knee=(sin(k), 0, -cos(k)), foot="free", ankle_deg=-15)
            for s, o in (("L", "R"), ("R", "L")):
                sh = P.L("shoulder" + o)
                fwdv = P.fwd()
                P.arm(s, tuple(add(tuple(sh), tuple(fwdv), 0.11)), elbow=tuple(-P.up() * 0.6 + fwdv * 0.3),
                      palm=tuple(-fwdv), hand="relaxed")
            # 45-degree hyperextension bench: hip pad under the front of the thighs, rollers behind the calves
            pad_c = add(hip, legdir, 0.17)
            nrm = (sin(k), 0, -cos(k))                 # pad faces up-forward (towards the thighs' front)
            pc = add(pad_c, nrm, 0.1)
            E.slab(add(pc, legdir, -0.15), add(pc, legdir, 0.15), 0.34, 0.08, up=nrm, mat="pad")
            ank = add(hip, legdir, 0.84)
            E.roller(add(ank, (-sin(k), 0, cos(k)), 0.07), (0, 1, 0), r=0.045, length=0.3)
            E.box((ank[0] + 0.05, 0, 0.08), (0.36, 0.42, 0.04), "frame")
            low = (ank[0] - 0.15, 0, 0.05)
            E.tube_path([low, add(pc, legdir, -0.1), ], 0.03, "frame")
            E.tube_path([low, (pc[0] + 0.25, 0, 0.05)], 0.03, "frame")
            E.cyl(add(pc, nrm, -0.08), (pc[0] + 0.12, 0, 0.05), 0.03, "frame")
            E.box((low[0] + 0.25, 0, 0.025), (0.9, 0.5, 0.05), "frame")
        return f
    return [make(0), make(1), make(2)]


def _shrug(t, dumb=False):
    def f(P, E):
        up = t
        standing(P, shrug=up)
        sh = P.L("shoulderL")
        if dumb:
            P.arms((sh.x + 0.0, 0.3, sh.z - 0.585), elbow=(-1, 0.4, 0), palm=(0, -1, 0))
            dumbbells(P, E)
        else:
            P.arms((sh.x + 0.13, 0.26, sh.z - 0.575), elbow=(-1, 0.3, 0), palm=(-1, 0, 0))
            bar(P, E, length=2.2)
    return f


@scene("barbell_shrug", az=-135, el=10)
def _():
    return [_shrug(0), _shrug(38), _shrug(38)]


@scene("db_shrug", az=-135, el=10)
def _():
    return [_shrug(0, True), _shrug(38, True), _shrug(38, True)]


@scene("superman", az=24, el=14)
def _():
    def make(t):
        def f(P, E):
            lift = [0, 1, 1.25][t]
            P.pose(pelvis=(0, 0, 0.11), pitch=90 - 4 * lift, lumbar=-30 * lift, thoracic=-12 * lift,
                   neck=-8 * lift)
            hip = P.L("hipL")
            leg_up = rad(14 * lift)
            P.legs((hip.x - 0.85 * cos(leg_up), 0.1, 0.06 + 0.85 * sin(leg_up) * 0.75 + 0.02),
                   knee=(0, 0, -1), foot="free", ankle_deg=-45)
            sh = P.L("shoulderL")
            g = (sh.x + 0.56, 0.24, max(0.03, sh.z + 0.2 * lift - 0.1))
            P.arms(g, elbow=(0, 0.2, 1), palm=(0, 0, -1), hand="open")
            E.mat(-1.1, 1.0)
        return f
    return [make(0), make(1), make(2)]


# ======================================================================================================
# SHOULDERS
# ======================================================================================================
@scene("overhead_press", az=40, el=8)
def _():
    def make(t):
        def f(P, E):
            standing(P, width=0.14, neck=[0, -14, 0][t])
            sh = P.L("shoulderL")
            g = [(sh.x + 0.15, 0.26, sh.z + 0.02), (sh.x + 0.1, 0.27, sh.z + 0.32), (sh.x - 0.01, 0.26, sh.z + 0.57)][t]
            el = [(1, 0.35, -1), (0.2, 1, -0.6), (-0.3, 1, 0)][t]
            P.arms(g, elbow=el, palm=(1, 0, 0.3))
            bar(P, E)
        return f
    return [make(0), make(1), make(2)]


@scene("db_shoulder_press", az=40, el=10)
def _():
    def make(t):
        def f(P, E):
            incline(P, E, 84, seat_top=0.46)
            sh = P.L("shoulderL")
            g = lerp((sh.x + 0.03, 0.36, sh.z + 0.12), (sh.x + 0.02, 0.17, sh.z + 0.56), t)
            P.arms(g, elbow=(-0.1, 1, -0.7), palm=(1, 0, 0))
            dumbbells(P, E)
        return f
    return [make(0), make(0.5), make(1)]


@scene("arnold_press", az=45, el=10)
def _():
    def make(t):
        def f(P, E):
            incline(P, E, 84, seat_top=0.46)
            sh = P.L("shoulderL")
            g = [(sh.x + 0.2, 0.12, sh.z + 0.08), (sh.x + 0.08, 0.3, sh.z + 0.3), (sh.x + 0.02, 0.17, sh.z + 0.56)][t]
            palm = [(-1, 0, 0.1), (0.3, -1, 0), (1, 0, 0)][t]
            el = [(1, 0.1, -1), (0.2, 1, -0.8), (-0.1, 1, -0.3)][t]
            P.arms(g, elbow=el, palm=palm)
            dumbbells(P, E)
        return f
    return [make(0), make(1), make(2)]


@scene("machine_shoulder_press", az=38, el=12)
def _():
    def make(t):
        def f(P, E):
            seated(P, 0.47, pitch=-5, feet_x=0.42)
            sh = P.L("shoulderL")
            g = lerp((sh.x + 0.1, 0.3, sh.z + 0.06), (sh.x + 0.06, 0.24, sh.z + 0.54), t)
            P.arms(g, elbow=(0.2, 1, -0.8), palm=(1, 0, 0.2))
            _machine_seat(E, back_deg=6)
            for s, sg in (("L", 1), ("R", -1)):
                piv = (-0.42, sg * 0.4, 0.75)
                E.frame_post(-0.42, sg * 0.4, 0.0, 0.75)
                gp = P.g(s)
                E.tube_path([piv, add(tuple(gp), (0.0, sg * 0.1, -0.02))], 0.025, "frame")
                E.cyl(add(tuple(gp), (0, -sg * 0.07, 0)), add(tuple(gp), (0, sg * 0.1, 0)), 0.017, "rubber")
        return f
    return [make(0), make(0.5), make(1)]


def _side_raise(a_deg, s, P, fwd=0.04):
    sh = P.L("shoulder" + s)
    sg = 1 if s == "L" else -1
    a = rad(a_deg)
    g = (sh.x + fwd + 0.06 * sin(a), sh.y + sg * 0.57 * sin(a) + sg * 0.03, sh.z - 0.57 * cos(a))
    P.arm(s, g, elbow=(-1, sg * 0.2, 0.4), palm=(0.1, -sg * cos(a), -sin(a)))


@scene("lateral_raise", az=62, el=6)
def _():
    def make(t):
        def f(P, E):
            standing(P, width=0.12)
            for s in ("L", "R"):
                _side_raise(lerp(8, 86, t), s, P)
            dumbbells(P, E, 0.85)
        return f
    return [make(0), make(0.5), make(1)]


@scene("cable_lateral_raise", az=70, el=8)
def _():
    def make(t):
        def f(P, E):
            standing(P, width=0.13, side=-4 * t)
            # tower on the left; the right arm works, starting across the front of the hips
            a = lerp(-25, 86, t)
            if a < 0:
                shr = P.L("shoulderR")
                g = (shr.x + 0.12, shr.y + 0.25, shr.z - 0.55)
                P.arm("R", g, elbow=(-1, -0.2, 0.3), palm=(0, 1, 0))
            else:
                _side_raise(a, "R", P, fwd=0.06)
            shl = P.L("shoulderL")
            P.arm("L", (shl.x + 0.05, 0.6, 1.05), elbow=(-0.5, 0.3, -1), palm=(0, 1, 0))
            pul = E.cable_tower((0.0, 0.85), 0.15, (0, -1, 0))
            _, _, ax = P.axes("R")
            tip = E.d_handle(tuple(P.g("R")), tuple(ax), tuple(a_ - b_ for a_, b_ in zip(pul, P.g("R"))))
            E.cable(pul, tip)
        return f
    return [make(0), make(0.5), make(1)]


@scene("front_raise", az=28, el=6)
def _():
    def make(t):
        def f(P, E):
            standing(P, width=0.12)
            sh = P.L("shoulderL")
            a = rad(lerp(8, 96, t))
            g = (sh.x + 0.57 * sin(a), 0.2, sh.z - 0.57 * cos(a))
            P.arms(g, elbow=(-0.3, 0.6, 0.2 + 0.6 * sin(a)), palm=(-cos(a), 0, -sin(a)))
            dumbbells(P, E, 0.85)
        return f
    return [make(0), make(0.5), make(1)]


@scene("reverse_fly", az=-130, el=14)
def _():
    def make(t):
        def f(P, E):
            seated(P, 0.5, pitch=8, feet_x=0.34)
            for s, sg in (("L", 1), ("R", -1)):
                sh = P.L("shoulder" + s)
                a = rad(lerp(12, 92, t))
                d = (cos(a), sg * sin(a), 0)
                g = add(tuple(sh), d, 0.57)
                P.arm(s, g, elbow=(-0.2, sg * 0.2, 1), palm=(sin(a), -sg * cos(a), 0))
                E.cyl(add(g, (0, 0, -0.09)), add(g, (0, 0, 0.09)), 0.017, "rubber")
                piv = (0.75, sg * 0.1, sh.z + 0.25)
                E.tube_path([piv, add(g, (0, 0, 0.09))], 0.022, "frame")
            chest = P.L("chest")
            E.seat(-0.15, 0.22, 0.5)
            E.slab((chest.x + 0.16, 0, 0.85), (chest.x + 0.16, 0, 1.3), 0.3, 0.08, up=(-1, 0, 0), mat="pad")
            E.cyl((chest.x + 0.22, 0, 1.05), (0.75, 0, 1.05), 0.03, "frame")
            E.frame_post(0.78, 0, 0.0, 1.9)
            E.stack_tower(1.1, 0, 1.9, facing=(-1, 0, 0))
        return f
    return [make(0), make(0.55), make(1)]


@scene("face_pull", az=40, el=8)
def _():
    def make(t):
        def f(P, E):
            standing(P, width=0.14, pitch=-4 * t)
            sh = P.L("shoulderL")
            g = lerp((sh.x + 0.57, 0.08, sh.z + 0.1), (sh.x + 0.1, 0.24, sh.z + 0.2), t)
            P.arms(g, elbow=(-0.4, 1, lerp(-0.6, 0.4, t)), palm=(0, -1, -0.4))
            pul = E.cable_tower((1.25, 0), sh.z + 0.12, (-1, 0, 0))
            att = (pul[0] - 0.12, 0, pul[2])
            E.rope_handle(tuple(P.g("L")), tuple(P.g("R")), att)
            E.cable(pul, att)
        return f
    return [make(0), make(0.5), make(1)]


@scene("upright_row", az=45, el=8)
def _():
    def make(t):
        def f(P, E):
            standing(P, width=0.12, shrug=6 * t)
            sh = P.L("shoulderL")
            g = lerp((sh.x + 0.13, 0.15, sh.z - 0.57), (sh.x + 0.14, 0.12, sh.z - 0.07), t)
            P.arms(g, elbow=(-0.3, 1, 0.3 + 0.6 * t), palm=(-1, 0, 0))
            bar(P, E, **CURL_BAR)
        return f
    return [make(0), make(0.55), make(1)]


# ======================================================================================================
# ARMS
# ======================================================================================================
def _curl_grip(P, s, t, palm_kind, width=0.2, elbow_fwd=0.02):
    sh = P.L("shoulder" + s)
    sg = 1 if s == "L" else -1
    a = rad(lerp(10, 140, t))
    el = (sh.x + elbow_fwd, sh.y - sg * 0.01, sh.z - 0.27)
    g = (el[0] + 0.3 * sin(a), sg * width, el[2] - 0.3 * cos(a))
    sup = (cos(a), 0, sin(a))
    palm = {"sup": sup, "neutral": (0, -sg, 0), "pron": tuple(-c for c in sup),
            "ez": add(sup, (0, -sg * 0.5, 0))}[palm_kind]
    P.arm(s, g, elbow=(-1, sg * 0.15, -0.3), palm=palm)


def _curl(kind, t):
    def f(P, E):
        standing(P, width=0.12)
        if kind in ("barbell", "ez", "reverse"):
            pk = {"barbell": "sup", "ez": "ez", "reverse": "pron"}[kind]
            for s in ("L", "R"):
                _curl_grip(P, s, t, pk, width=0.19 if kind == "barbell" else 0.16)
            fd, _, _ = P.axes("L")
            if kind == "barbell":
                bar(P, E, **CURL_BAR)
            else:
                bar(P, E, ez=tuple(fd), **CURL_BAR)
        elif kind == "cable":
            for s in ("L", "R"):
                _curl_grip(P, s, t, "sup", width=0.17)
            att = E.straight_handle(tuple(P.g("L")), tuple(P.g("R")), (1, 0, -0.5), extra=0.08)
            pul = E.cable_tower((0.75, 0), 0.15, (-1, 0, 0))
            E.cable(pul, att)
        else:
            for s in ("L", "R"):
                _curl_grip(P, s, t, "neutral" if kind == "hammer" else "sup", width=0.25)
            dumbbells(P, E, 0.85)
    return f


@scene("barbell_curl", az=40, el=8)
def _():
    return three(lambda t: _curl("barbell", t))


@scene("ez_curl", az=40, el=8)
def _():
    return three(lambda t: _curl("ez", t))


@scene("reverse_curl", az=40, el=8)
def _():
    return three(lambda t: _curl("reverse", t))


@scene("db_curl", az=35, el=8)
def _():
    return three(lambda t: _curl("db", t))


@scene("hammer_curl", az=35, el=8)
def _():
    return three(lambda t: _curl("hammer", t))


@scene("cable_curl", az=30, el=8)
def _():
    return three(lambda t: _curl("cable", t))


@scene("preacher_curl", az=30, el=12)
def _():
    def make(t):
        def f(P, E):
            seated(P, 0.58, pitch=12, feet_x=0.3)
            for s, sg in (("L", 1), ("R", -1)):
                sh = P.L("shoulder" + s)
                el = (sh.x + 0.2, sg * 0.17, sh.z - 0.2)
                phi = rad(lerp(-38, 88, t))
                g = add(el, (cos(phi), 0, sin(phi)), 0.3)
                P.arm(s, g, elbow=(-0.4, sg * 0.1, -1), palm=add((-sin(phi), 0, cos(phi)), (0, -sg * 0.4, 0)))
            fd, _, _ = P.axes("L")
            bar(P, E, ez=tuple(fd), **CURL_BAR)
            sh = P.L("shoulderL")
            n = unit((-0.75, 0, 0.66))
            a0 = (sh.x + 0.02, 0, sh.z - 0.07)
            a1 = (sh.x + 0.27, 0, sh.z - 0.33)
            E.slab(add(a0, n, -0.07), add(a1, n, -0.07), 0.52, 0.07, up=n, mat="pad")
            E.cyl((sh.x + 0.2, 0, 0.05), add(a1, n, -0.15), 0.03, "frame")
            E.box((sh.x + 0.05, 0, 0.025), (0.7, 0.5, 0.05), "frame")
            E.seat(-0.12, 0.2, 0.58)
        return f
    return [make(0), make(0.5), make(1)]


@scene("incline_db_curl", az=35, el=10)
def _():
    def make(t):
        def f(P, E):
            incline(P, E, 55)
            for s, sg in (("L", 1), ("R", -1)):
                sh = P.L("shoulder" + s)
                el = (sh.x - 0.04, sh.y + sg * 0.03, sh.z - 0.26)
                a = rad(lerp(4, 130, t))
                g = (el[0] + 0.3 * sin(a), el[1], el[2] - 0.3 * cos(a))
                P.arm(s, g, elbow=(-1, sg * 0.1, -0.2), palm=(cos(a), 0, sin(a)))
            dumbbells(P, E, 0.85)
        return f
    return [make(0), make(0.5), make(1)]


@scene("concentration_curl", az=40, el=14)
def _():
    def make(t):
        def f(P, E):
            # sitting on the end of a bench, legs wide, right elbow braced on the inside of the right thigh
            P.pose(pelvis=(0, 0, 0.56), pitch=42, neck=-18)
            P.legs((0.5, 0.36, ANK), knee=(0.3, 0.7, 1), toe=(1, 0.45, 0))
            sh = P.L("shoulderR")
            el = (sh.x + 0.07, sh.y - 0.03, sh.z - 0.245)
            a = rad(lerp(4, 130, t))
            g = (el[0] + 0.3 * sin(a) * 0.55, el[1] + 0.3 * sin(a) * 0.45, el[2] - 0.3 * cos(a))
            P.arm("R", g, elbow=(0.1, -0.2, -1), palm=(0.3, 1, 0.6 * sin(a)))
            dumbbells(P, E, 0.85, only="R")
            kl = P.L("kneeL")
            P.arm("L", (kl.x - 0.04, kl.y - 0.02, kl.z + 0.07), elbow=(-0.5, 1, 0), palm=(0, 0, -1), hand="flat",
                  fingers_dir=(1, 0, -0.3))
            E.bench(-0.75, 0.2, 0.46)
        return f
    return [make(0), make(0.5), make(1)]


def _pushdown(t, rope=False):
    def f(P, E):
        standing(P, width=0.13, pitch=10)
        for s, sg in (("L", 1), ("R", -1)):
            sh = P.L("shoulder" + s)
            el = (sh.x + 0.04, sh.y - sg * 0.02, sh.z - 0.26)
            a = rad(lerp(100, 4, t))
            spread = 0.04 * t if rope else 0
            g = (el[0] + 0.3 * sin(a), sg * (0.11 + spread) if rope else sg * 0.13, el[2] - 0.3 * cos(a))
            palm = (0, -sg, 0) if rope else (-cos(a), 0, -sin(a))
            P.arm(s, g, elbow=(-1, sg * 0.1, -0.1), palm=palm)
        pul = E.cable_tower((0.62, 0), 2.05, (-1, 0, 0))
        if rope:
            att = (P.mid().x + 0.03, 0, P.mid().z + 0.14)
            E.rope_handle(tuple(P.g("L")), tuple(P.g("R")), att)
        else:
            att = E.straight_handle(tuple(P.g("L")), tuple(P.g("R")), (0, 0, 1), extra=0.1)
        E.cable(pul, att)
    return f


@scene("triceps_pushdown", az=-38, el=8)
def _():
    return three(lambda t: _pushdown(t))


@scene("rope_pushdown", az=-38, el=8)
def _():
    return three(lambda t: _pushdown(t, True))


@scene("overhead_db_extension", az=30, el=8)
def _():
    def make(t):
        def f(P, E):
            standing(P, width=0.13)
            a = rad(lerp(0, 135, t))
            for s, sg in (("L", 1), ("R", -1)):
                sh = P.L("shoulder" + s)
                el = (sh.x - 0.03, sg * 0.09, sh.z + 0.25)
                g = (el[0] - 0.3 * sin(a), sg * 0.035, el[2] + 0.3 * cos(a))
                P.arm(s, g, elbow=(0.3, sg * 0.3, 1), palm=(cos(a) * 0.3, -sg, -sin(a) * 0.3))
            d = unit((-sin(a), 0, cos(a)))
            E.dumbbell(add(tuple(P.mid()), d, 0.06), d, 1.0)
        return f
    return [make(0), make(0.5), make(1)]


@scene("skull_crusher", az=40, el=24)
def _():
    def make(t):
        def f(P, E):
            supine_bench(P)
            for s, sg in (("L", 1), ("R", -1)):
                sh = P.L("shoulder" + s)
                tilt = rad(12)
                el = (sh.x - 0.26 * sin(tilt), sg * 0.16, sh.z + 0.26 * cos(tilt))
                a = rad(lerp(0, 115, t)) + tilt
                g = (el[0] - 0.3 * sin(a), sg * 0.13, el[2] + 0.3 * cos(a))
                P.arm(s, g, elbow=(0.2, sg * 0.1, 1), palm=add((cos(a), 0, sin(a)), (0, -sg * 0.4, 0)))
            fd, _, _ = P.axes("L")
            bar(P, E, ez=tuple(fd), **CURL_BAR)
            E.bench(-0.85, 0.3, TOP)
        return f
    return [make(0), make(0.6), make(1)]


@scene("bench_dip", az=35, el=10)
def _():
    def make(t):
        def f(P, E):
            drop = lerp(0, 0.28, t)
            P.pose(pelvis=(-0.08, 0, 0.6 - drop), pitch=-4)
            P.legs((0.85, 0.12, 0.08), knee=(0, 0, 1), foot="free", ankle_deg=25)
            P.arms((-0.27, 0.22, 0.455), elbow=(-1, 0.15, 0), palm=(0, 0, -1), hand="flat", fingers_dir=(1, 0, -0.2))
            E.box((-0.4, 0, 0.21), (0.3, 1.0, 0.04), "frame")
            E.slab((-0.4, -0.55, 0.41), (-0.4, 0.55, 0.41), 0.3, 0.07, mat="pad")
            for y in (-0.42, 0.42):
                E.cyl((-0.4, y, 0.04), (-0.4, y, 0.38), 0.03, "frame")
                E.box((-0.4, y, 0.025), (0.42, 0.08, 0.05), "frame")
        return f
    return [make(0), make(0.55), make(1)]


@scene("db_kickback", az=22, el=10)
def _():
    def make(t):
        def f(P, E):
            hinge(P, 62, knees=0.35)
            for s, sg in (("L", 1), ("R", -1)):
                sh = P.L("shoulder" + s)
                el = (sh.x - 0.25, sh.y - sg * 0.01, sh.z - 0.1)
                a = rad(lerp(5, 92, t))
                g = (el[0] - 0.3 * sin(a), sh.y - sg * 0.01, el[2] - 0.3 * cos(a))
                P.arm(s, g, elbow=(-0.3, sg * 0.1, 1), palm=(0, -sg, 0))
            dumbbells(P, E, 0.8)
        return f
    return [make(0), make(0.5), make(1)]


@scene("overhead_cable_extension", az=25, el=8)
def _():
    def make(t):
        def f(P, E):
            P.pose(pelvis=(0, 0, 0.9), pitch=24)
            P.leg("L", (0.3, 0.13, ANK), knee=(1, 0.1, 0), toe=(1, 0.12, 0))
            P.leg("R", (-0.28, -0.13, ANK), knee=(1, -0.05, 0), toe=(1, -0.1, 0))
            ed = unit((0.62, 0, 0.78))
            for s, sg in (("L", 1), ("R", -1)):
                sh = P.L("shoulder" + s)
                el = add((sh.x, sg * 0.12, sh.z), ed, 0.26)
                th = rad(53) + rad(lerp(150, 0, t))
                g = add(el, (cos(th), 0, sin(th)), 0.3)
                P.arm(s, g, elbow=(0.3, sg * 0.4, 1), palm=(0, -sg, 0))
            pul = E.cable_tower((-0.95, 0), 0.4, (1, 0, 0))
            att = add(tuple(P.mid()), (-0.12, 0, -0.06))
            E.rope_handle(tuple(P.g("L")), tuple(P.g("R")), att)
            E.cable(pul, att)
        return f
    return [make(0), make(0.5), make(1)]


def _wrist_curl(t, palms_up=True):
    def f(P, E):
        P.pose(pelvis=(0, 0, 0.56), pitch=34, neck=-15)
        P.legs((0.48, 0.17, ANK), knee=(0.3, 0.15, 1), toe=(1, 0.15, 0))
        for s, sg in (("L", 1), ("R", -1)):
            k = P.L("knee" + s)
            wr = (k.x + 0.03, k.y - sg * 0.04, k.z + 0.06)
            P.arm(s, wr, elbow=(-0.2, sg * 0.1, -1), palm=(0, 0, 1) if palms_up else (0, 0, -1),
                  wrist_flex=(lerp(-55, 45, t) if palms_up else lerp(-50, 40, t)), at="wrist")
        E.barbell(tuple(P.mid()), (0, 1, 0), **CURL_BAR)
        E.bench(-0.55, 0.3, 0.46)
    return f


@scene("wrist_curl", az=62, el=22)
def _():
    return [_wrist_curl(0.5), _wrist_curl(0), _wrist_curl(1)]


@scene("reverse_wrist_curl", az=62, el=22)
def _():
    return [_wrist_curl(0.5, False), _wrist_curl(1, False), _wrist_curl(1, False)]


@scene("farmers_walk", az=40, el=8)
def _():
    def make(t):
        def f(P, E):
            P.pose(pelvis=(0, 0, Z0 - 0.02 * (t > 0)))
            if t == 0:
                P.legs((0.0, 0.12, ANK), knee=(1, 0.08, 0), toe=(1, 0.15, 0))
            else:
                fwd_s = "L" if t == 1 else "R"
                back_s = "R" if t == 1 else "L"
                sg = {"L": 1, "R": -1}
                P.leg(fwd_s, (0.28, sg[fwd_s] * 0.11, ANK + 0.01), knee=(1, 0, 0), toe=(1, sg[fwd_s] * 0.1, 0))
                P.leg(back_s, (-0.3, sg[back_s] * 0.11, ANK + 0.06), knee=(1, 0, -0.1), foot="free", ankle_deg=-20)
            for s, sg in (("L", 1), ("R", -1)):
                sh = P.L("shoulder" + s)
                P.arm(s, (sh.x + 0.01, sg * 0.27, sh.z - 0.585), elbow=(-1, sg * 0.3, 0), palm=(0, -sg, 0))
            dumbbells(P, E, 1.15)
        return f
    return [make(0), make(1), make(2)]


# ======================================================================================================
# LEGS
# ======================================================================================================
def _back_bar(P):
    nk = P.L("neck")
    return (nk.x - 0.07, 0, nk.z - 0.05)


def _squat(kind, t):
    depth = [0.0, 0.55, 1.0][t] if isinstance(t, int) else t

    def f(P, E):
        lean = {"front": 26, "goblet": 30, "smith": 28}.get(kind, 45) * depth
        squat_pose(P, depth, lean=lean, neck=-0.5 * lean if kind == "back" else 0)
        if kind in ("back", "smith"):
            b = _back_bar(P)
            P.arms((b[0], 0.33, b[2]), elbow=(-0.5, 0.25, -1), palm=(1, 0, 0.3))
            if kind == "smith":
                E.barbell(tuple(P.mid()), (0, 1, 0), length=1.9, inner=0.6, plates=SMALL_PLATES)
                for sg in (1, -1):
                    E.box((P.mid().x, sg * 0.78, 1.1), (0.05, 0.05, 2.2), "steel", bevel=0.003)
                    E.box((P.mid().x, sg * 0.78, 0.025), (0.6, 0.09, 0.05), "frame")
                    E.box((P.mid().x - 0.1, sg * 0.84, 1.1), (0.08, 0.08, 2.2), "frame")
                E.box((P.mid().x - 0.1, 0, 2.2), (0.08, 1.75, 0.08), "frame")
            else:
                bar(P, E)
        elif kind == "front":
            sh = P.L("shoulderL")
            P.arms((sh.x + 0.13, 0.2, sh.z + 0.03), elbow=(1, 0.2, -0.1), palm=(0.3, 0, 1), hand="relaxed",
                   at="wrist")
            E.barbell((sh.x + 0.11, 0, sh.z + 0.06), (0, 1, 0))
        elif kind == "goblet":
            ch = P.L("chest")
            h = (ch.x + 0.22, 0, ch.z - 0.02)
            P.arms((h[0], 0.055, h[2]), elbow=(0.2, 0.3, -1), palm=(0, -1, 0))
            E.kettlebell(tuple(P.mid()), (0, 1, 0), (0, 0, -1))
        else:   # bodyweight: arms forward for balance as you sit down
            sh = P.L("shoulderL")
            if depth < 0.1:
                P.hang_arms()
            else:
                P.arms((sh.x + 0.56, 0.17, sh.z - 0.02), elbow=(-1, 0.3, -0.2), palm=(0, 0, -1), hand="open")
    return f


@scene("back_squat", az=40, el=10)
def _():
    return [_squat("back", 0), _squat("back", 1), _squat("back", 2)]


@scene("front_squat", az=40, el=10)
def _():
    return [_squat("front", 0), _squat("front", 1), _squat("front", 2)]


@scene("goblet_squat", az=40, el=10)
def _():
    return [_squat("goblet", 0), _squat("goblet", 1), _squat("goblet", 2)]


@scene("bodyweight_squat", az=40, el=10)
def _():
    return [_squat("bw", 0), _squat("bw", 1), _squat("bw", 2)]


@scene("smith_squat", az=40, el=10)
def _():
    return [_squat("smith", 0), _squat("smith", 1), _squat("smith", 2)]


@scene("jump_squat", az=35, el=8)
def _():
    def air(P, E):
        P.pose(pelvis=(0.02, 0, Z0 + 0.22), pitch=4)
        P.legs((0.0, 0.13, ANK + 0.25), knee=(1, 0.1, 0), foot="free", ankle_deg=35)
        sh = P.L("shoulderL")
        P.arms((sh.x - 0.08, 0.3, sh.z + 0.55), elbow=(-0.3, 1, 0), palm=(0, -1, 0), hand="open")
    return [_squat("bw", 0), _squat("bw", 2), air]


@scene("leg_press", az=22, el=18)
def _():
    def make(t):
        def f(P, E):
            k = rad(42)
            d = (cos(k), 0, sin(k))                 # sled direction (up the rails)
            P.pose(pelvis=(0, 0, 0.5), pitch=-52)
            hip = P.L("hipL")
            reach = lerp(0.8, 0.42, t)
            ank = add((hip.x, 0.17, hip.z), d, reach)
            up = (-sin(k), 0, cos(k))
            P.legs(ank, knee=(0.2, 0.3, 1), foot=(up, tuple(-c for c in d)))
            sh = P.L("shoulderL")
            P.arms((hip.x + 0.05, 0.28, hip.z - 0.05), elbow=(-1, 0.3, 0), palm=(0, -1, 0))
            # seat + reclined backrest, rails up at 42 degrees, footplate on the sled
            E.slab((-0.18, 0, 0.42), (0.18, 0, 0.42), 0.4, 0.08, mat="pad")
            b = rad(38)
            E.slab((-0.18, 0, 0.42), (-0.18 - 0.75 * cos(b), 0, 0.42 + 0.75 * sin(b)), 0.4, 0.08,
                   up=(sin(b), 0, cos(b)), mat="pad")
            E.cyl((0.0, 0, 0.05), (0.0, 0, 0.36), 0.035, "frame")
            E.box((0.35, 0, 0.025), (2.0, 0.7, 0.05), "frame")
            plate_c = add(ank, d, 0.09)
            plate_c = (plate_c[0], 0, plate_c[2])
            E.slab(add(plate_c, up, -0.25), add(plate_c, up, 0.3), 0.6, 0.04, up=tuple(-c for c in d), mat="frame")
            for sg in (1, -1):
                r0 = (0.25, sg * 0.36, 0.25)
                E.cyl(r0, add(r0, d, 1.5), 0.03, "steel")
                E.cyl(add(plate_c, (0, sg * 0.36, 0)), add(add(plate_c, (0, sg * 0.36, 0)), d, 0.25), 0.045, "frame")
                E.plate(add(add(plate_c, (0, sg * 0.42, 0)), d, 0.2), (0, 1, 0), 0.225, 0.045)
            for sg in (1, -1):
                E.cyl((1.35, sg * 0.36, 0.05), add((0.25, sg * 0.36, 0.25), d, 1.45), 0.03, "frame")
                E.cyl((0.25, sg * 0.36, 0.05), (0.25, sg * 0.36, 0.25), 0.03, "frame")
            _ = sh
        return f
    return [make(0), make(0.6), make(1)]


@scene("hack_squat", az=30, el=10)
def _():
    def make(t):
        def f(P, E):
            beta = rad(28)                           # back pad reclined 28 deg; the sled slides along it
            rail = (sin(beta), 0, -cos(beta))        # down the rails (down and slightly forwards)
            top = (-0.2, 0, 1.02)
            pelvis = add(top, rail, lerp(0.0, 0.5, t))
            P.pose(pelvis=pelvis, pitch=-28)
            P.legs((0.34, 0.16, 0.17), knee=(1, 0.35, 0.1), foot=((1, 0.25, 0.28), (-0.28, 0, 1)))
            up, fwd = P.up(), P.fwd()
            hip = P.L("hipL")
            back0 = (hip.x - fwd.x * 0.13, 0, hip.z - fwd.z * 0.13)
            back1 = add(back0, tuple(up), 0.62)
            E.slab(back0, back1, 0.42, 0.08, up=tuple(fwd), mat="pad")
            for sg in (1, -1):
                sh = P.L("shoulder" + ("L" if sg > 0 else "R"))
                pad = add((sh.x, sg * 0.14, sh.z + 0.07), tuple(fwd), -0.02)
                E.slab(add(pad, tuple(fwd), -0.12), add(pad, tuple(fwd), 0.1), 0.11, 0.07, up=tuple(up), mat="pad")
                P.arm("L" if sg > 0 else "R", add(add(pad, tuple(fwd), 0.12), (0, sg * 0.1, -0.06)),
                      elbow=(-0.2, sg * 0.5, -1), palm=(0, -sg, 0))
                # rails parallel to the pad, from the foot platform up past the shoulders
                r0 = (0.2, sg * 0.32, 0.12)
                r1 = add(r0, rail, -1.75)
                E.cyl(r0, r1, 0.03, "steel")
                E.cyl(r1, (r1[0], sg * 0.32, 0.03), 0.035, "frame")
            E.slab((0.18, 0, 0.1), (0.6, 0, 0.22), 0.62, 0.04, up=(-0.28, 0, 1), mat="frame")
            E.box((-0.15, 0, 0.025), (1.7, 0.8, 0.05), "frame")
        return f
    return [make(0), make(0.55), make(1)]


@scene("leg_extension", az=30, el=10)
def _():
    def make(t):
        def f(P, E):
            seated(P, 0.5, pitch=-10, feet_x=0.45)
            for s, sg in (("L", 1), ("R", -1)):
                kn = P.L("knee" + s)
                a = rad(lerp(-8, 88, t))           # shin angle up from hanging straight down
                sd = (sin(a), 0, -cos(a))
                P.leg(s, add(tuple(kn), sd, 0.44), knee=(0.3, sg * 0.1, 1), foot="free", ankle_deg=-10)
            hip = P.L("hipL")
            P.arms((hip.x + 0.08, 0.3, hip.z - 0.02), elbow=(-1, 0.4, 0.2), palm=(0, -1, 0))
            for sg in (1, -1):
                E.cyl((hip.x - 0.02, sg * 0.3, hip.z - 0.02), (hip.x + 0.2, sg * 0.3, hip.z - 0.02), 0.017, "rubber")
                E.cyl((hip.x - 0.02, sg * 0.3, hip.z - 0.02), (hip.x - 0.02, sg * 0.22, 0.45), 0.015, "steel")
            kn = P.L("kneeL")
            a = rad(lerp(-8, 88, t))
            sd = (sin(a), 0, -cos(a))
            front = (cos(a), 0, sin(a))
            roller_c = add(add((kn.x, 0, kn.z), sd, 0.36), front, 0.07)
            E.roller(roller_c, (0, 1, 0), r=0.055, length=0.42)
            piv = (kn.x, 0.32, kn.z)
            E.tube_path([piv, add(roller_c, (0, 0.24, 0))], 0.025, "frame")
            E.box(piv, (0.08, 0.06, 0.08), "steel")
            E.seat(-0.15, kn.x - 0.03, 0.5)
            E.backrest((-0.2, 0, 0.55), (-0.32, 0, 1.15), normal=(1, 0, 0.2))
            E.frame_post(-0.35, 0, 0, 1.1)
            E.frame_post(kn.x + 0.02, 0.35, 0, kn.z)
            E.stack_tower(-0.65, 0, 1.4)
        return f
    return [make(0), make(0.55), make(1)]


@scene("lunge", az=30, el=8)
def _():
    def make(t):
        def f(P, E):
            if t == 0:
                standing(P, width=0.12)
            else:
                drop = [0, 0.22, 0.4][t]
                P.pose(pelvis=(0.04, 0, Z0 - drop), pitch=4)
                P.leg("L", (0.52, 0.13, ANK), knee=(1, 0.1, 0), toe=(1, 0.1, 0))
                P.leg("R", (-0.42, -0.13, ANK + 0.05), knee=(1, -0.05, -0.4), foot="free", ankle_deg=-45)
            for s, sg in (("L", 1), ("R", -1)):
                sh = P.L("shoulder" + s)
                P.arm(s, (sh.x, sg * 0.28, sh.z - 0.585), elbow=(-1, sg * 0.3, 0), palm=(0, -sg, 0))
            dumbbells(P, E, 0.9)
        return f
    return [make(0), make(1), make(2)]


@scene("bulgarian_split_squat", az=30, el=8)
def _():
    def make(t):
        def f(P, E):
            drop = [0.04, 0.2, 0.36][t]
            P.pose(pelvis=(-0.05, 0, Z0 - drop), pitch=8)
            P.leg("L", (0.42, 0.12, ANK), knee=(1, 0.1, 0), toe=(1, 0.1, 0))
            P.leg("R", (-0.72, -0.1, 0.52), knee=(0.6, 0, -1), foot="free", ankle_deg=55)
            for s, sg in (("L", 1), ("R", -1)):
                sh = P.L("shoulder" + s)
                P.arm(s, (sh.x, sg * 0.28, sh.z - 0.585), elbow=(-1, sg * 0.3, 0), palm=(0, -sg, 0))
            dumbbells(P, E, 0.9)
            E.bench(-1.25, -0.6, 0.46, y=-0.1)
        return f
    return [make(0), make(1), make(2)]


@scene("step_up", az=30, el=10)
def _():
    box_top = 0.45

    def make(t):
        def f(P, E):
            if t < 2:
                z = [Z0 - 0.06, Z0 + 0.18][t]
                x = [-0.12, 0.18][t]
                P.pose(pelvis=(x, 0, z), pitch=[22, 10][t])
                P.leg("L", (0.38, 0.12, box_top + ANK), knee=(1, 0.1, 0), toe=(1, 0.1, 0))
                if t == 0:
                    P.leg("R", (-0.1, -0.12, ANK), knee=(1, -0.05, 0), toe=(1, -0.1, 0))
                else:
                    P.leg("R", (0.02, -0.12, ANK + 0.22), knee=(1, -0.05, -0.3), foot="free", ankle_deg=20)
            else:
                P.pose(pelvis=(0.38, 0, Z0 + box_top))
                P.legs((0.38, 0.12, box_top + ANK), knee=(1, 0.1, 0), toe=(1, 0.12, 0))
            for s, sg in (("L", 1), ("R", -1)):
                sh = P.L("shoulder" + s)
                P.arm(s, (sh.x, sg * 0.28, sh.z - 0.585), elbow=(-1, sg * 0.3, 0), palm=(0, -sg, 0))
            dumbbells(P, E, 0.9)
            E.step_box(0.2, 0.62, box_top)
        return f
    return [make(0), make(1), make(2)]


@scene("wall_sit", az=30, el=8)
def _():
    def make(t):
        def f(P, E):
            depth = [0, 0.55, 1.0][t]
            P.pose(pelvis=(-0.12 + 0.02 * depth, 0, lerp(Z0 - 0.04, 0.5, depth)), pitch=0)
            P.legs((lerp(0.25, 0.36, depth), 0.13, ANK), knee=(1, 0.1, 0), toe=(1, 0.12, 0))
            P.hang_arms(out=0.05, fwd=0.05)
            E.box((-0.32, 0, 1.1), (0.1, 1.6, 2.2), "box", bevel=0.005)
        return f
    return [make(0), make(1), make(2)]


def _rdl(deg, knees=0.25, single=False):
    def f(P, E):
        if single:
            P.pose(pelvis=(-0.2 * sin(rad(deg)), 0, Z0 - 0.04 - 0.04 * sin(rad(deg))), pitch=deg)
            P.leg("L", (0.0, 0.1, ANK), knee=(1, 0.05, 0), toe=(1, 0.1, 0))
            hip = P.L("hipR")
            p = rad(deg)
            ank = add(tuple(hip), (-sin(p), 0, -cos(p)), 0.85)
            P.leg("R", (ank[0], -0.12, max(ank[2], ANK)), knee=(sin(p) * 0.3, 0, -1),
                  foot="free", ankle_deg=-20)
            sh = P.L("shoulderR")
            P.arm("R", (sh.x + 0.04, -0.22, sh.z - 0.585), elbow=(-1, -0.2, 0), palm=(-1, 0, 0))
            shl = P.L("shoulderL")
            P.arm("L", (shl.x + 0.02, 0.3, shl.z - 0.55), elbow=(-1, 0.3, 0), palm=(0, -1, 0), hand="relaxed")
            dumbbells(P, E, 1.0, only="R")
        else:
            hinge(P, deg, knees=knees)
            sh = P.L("shoulderL")
            P.arms((sh.x + 0.05, 0.24, sh.z - 0.578), elbow=(-1, 0.25, 0), palm=(-1, 0, 0))
            bar(P, E)
    return f


@scene("romanian_deadlift", az=38, el=8)
def _():
    return [_rdl(0, 0.1), _rdl(40), _rdl(72)]


@scene("single_leg_rdl", az=25, el=8)
def _():
    return [_rdl(0, single=True), _rdl(45, single=True), _rdl(84, single=True)]


@scene("good_morning", az=35, el=8)
def _():
    def make(deg):
        def f(P, E):
            hinge(P, deg, knees=0.3)
            b = _back_bar(P)
            P.arms((b[0], 0.33, b[2]), elbow=(-0.5, 0.25, -1), palm=(1, 0, 0.3))
            bar(P, E)
        return f
    return [make(0), make(38), make(68)]


@scene("lying_leg_curl", az=25, el=14)
def _():
    def make(t):
        def f(P, E):
            top = 0.62
            P.pose(pelvis=(0, 0, top + 0.1), pitch=90, neck=-25)
            hip = P.L("hipL")
            kn = (hip.x - 0.42, 0, top + 0.06)
            a = rad(lerp(0, 105, t))
            sd = (-cos(a), 0, sin(a))
            P.legs(add((kn[0], 0.11, kn[2]), sd, 0.44), knee=(0, 0, -1), foot="free", ankle_deg=-20)
            sh = P.L("shoulderL")
            P.arms((sh.x + 0.3, 0.24, top - 0.1), elbow=(-0.3, 1, 0), palm=(0, -1, 0))
            n = (sin(a), 0, cos(a))
            rc = add(add(kn, sd, 0.38), n, 0.07)
            E.roller(rc, (0, 1, 0), r=0.055, length=0.42)
            E.tube_path([(kn[0] + 0.02, 0.3, kn[2] - 0.1), add(rc, (0, 0.24, 0))], 0.025, "frame")
            E.slab((kn[0] + 0.06, 0, top - 0.04), (sh.x + 0.45, 0, top - 0.04), 0.32, 0.08, mat="pad")
            for x in (kn[0] + 0.15, sh.x + 0.3):
                E.cyl((x, 0, 0.05), (x, 0, top - 0.08), 0.03, "frame")
                E.box((x, 0, 0.025), (0.08, 0.5, 0.05), "frame")
            for sg in (1, -1):
                E.cyl((sh.x + 0.3, sg * 0.18, top - 0.1), (sh.x + 0.3, sg * 0.3, top - 0.1), 0.016, "rubber")
        return f
    return [make(0), make(0.55), make(1)]


@scene("seated_leg_curl", az=30, el=10)
def _():
    def make(t):
        def f(P, E):
            seated(P, 0.5, pitch=-14, feet_x=0.6)
            kn0 = P.L("kneeL")
            for s, sg in (("L", 1), ("R", -1)):
                kn = P.L("knee" + s)
                a = rad(lerp(80, -18, t))          # shin angle forward from hanging straight down
                sd = (sin(a), 0, -cos(a))
                P.leg(s, add(tuple(kn), sd, 0.44), knee=(0.3, sg * 0.1, 1), foot="free", ankle_deg=0)
            hip = P.L("hipL")
            P.arms((hip.x + 0.08, 0.3, hip.z - 0.02), elbow=(-1, 0.4, 0.2), palm=(0, -1, 0))
            for sg in (1, -1):
                E.cyl((hip.x - 0.02, sg * 0.3, hip.z - 0.02), (hip.x + 0.2, sg * 0.3, hip.z - 0.02), 0.017, "rubber")
                E.cyl((hip.x - 0.02, sg * 0.3, hip.z - 0.02), (hip.x - 0.02, sg * 0.22, 0.45), 0.015, "steel")
            kn = P.L("kneeL")
            a = rad(lerp(80, -18, t))
            sd = (sin(a), 0, -cos(a))
            back = (-cos(a), 0, -sin(a))
            rc = add(add((kn.x, 0, kn.z), sd, 0.38), back, 0.07)
            E.roller(rc, (0, 1, 0), r=0.055, length=0.42)
            E.tube_path([(kn.x, 0.32, kn.z), add(rc, (0, 0.24, 0))], 0.025, "frame")
            hip = P.L("hipL")
            E.roller(((hip.x + kn.x) / 2 + 0.08, 0, kn.z + 0.12), (0, 1, 0), r=0.05, length=0.42)
            E.seat(-0.15, kn.x - 0.05, 0.5)
            E.backrest((-0.2, 0, 0.55), (-0.38, 0, 1.15), normal=(1, 0, 0.3))
            E.frame_post(-0.38, 0, 0, 1.1)
            E.frame_post(kn.x + 0.02, 0.35, 0, kn.z + 0.15)
            E.stack_tower(-0.7, 0, 1.4)
            _ = kn0
        return f
    return [make(0), make(0.55), make(1)]


@scene("nordic_curl", az=25, el=10)
def _():
    def make(t):
        def f(P, E):
            knee = (0.0, 0, 0.08)
            th = rad([2, 42, 72][t])
            pelvis = add(knee, (sin(th), 0, cos(th)), 0.42)
            P.pose(pelvis=pelvis, pitch=math.degrees(th) + [0, 0, 8][t], neck=-[0, 10, 25][t])
            P.legs((-0.42, 0.1, 0.1), knee=(0.5, 0, -1), foot="free", ankle_deg=30)
            sh = P.L("shoulderL")
            if t < 2:
                for s, o in (("L", "R"), ("R", "L")):
                    so = P.L("shoulder" + o)
                    P.arm(s, tuple(add(tuple(so), tuple(P.fwd()), 0.11)), elbow=tuple(-P.up() * 0.6 + P.fwd() * 0.3),
                          palm=tuple(-P.fwd()), hand="relaxed")
            else:
                P.arms((sh.x + 0.15, 0.27, 0.01), elbow=(-1, 0.5, 0.3), palm=(0, 0, -1), hand="flat",
                       fingers_dir=(1, 0.1, 0))
            E.mat(-0.6, 1.2)
            E.roller((-0.4, 0, 0.2), (0, 1, 0), r=0.05, length=0.42)
            E.box((-0.52, 0, 0.12), (0.06, 0.45, 0.24), "frame")
        return f
    return [make(0), make(1), make(2)]


def _bridge(beta, shoulder, P, E, feet_x, knee_pole=(0.3, 0.3, 1)):
    b = rad(beta)
    pelvis = add(shoulder, (cos(b), 0, -sin(b)), 0.45)
    P.pose(pelvis=pelvis, pitch=-(90 - beta), neck=8)
    P.legs((feet_x, 0.15, ANK), knee=knee_pole, toe=(1, 0.15, 0))


@scene("hip_thrust", az=30, el=12)
def _():
    def make(t):
        def f(P, E):
            beta = lerp(36, -4, t)
            _bridge(beta, (-0.1, 0, 0.47), P, E, 0.55)
            hip = P.L("hipL")
            up = P.fwd()                              # lying on the back: the belly faces up
            c = add((hip.x + 0.02, 0, (P.L("hipL").z + P.L("hipR").z) / 2), tuple(up), 0.16)
            c = (c[0], 0, c[2])
            P.arms((c[0], 0.33, c[2]), elbow=(-0.4, 0.5, -1), palm=(0, 0, -1))
            E.barbell(c, (0, 1, 0))
            E.slab((-0.28, -0.7, 0.4), (-0.28, 0.7, 0.4), 0.32, 0.08, mat="pad")
            for y in (-0.55, 0.55):
                E.cyl((-0.28, y, 0.04), (-0.28, y, 0.36), 0.03, "frame")
                E.box((-0.28, y, 0.025), (0.45, 0.08, 0.05), "frame")
        return f
    return [make(0), make(0.55), make(1)]


@scene("glute_bridge", az=30, el=14)
def _():
    def make(t):
        def f(P, E):
            beta = lerp(-2, -30, t)
            _bridge(beta, (-0.45, 0, 0.09), P, E, 0.15 if t else 0.17)
            sh = P.L("shoulderL")
            P.arms((sh.x + 0.5, 0.25, 0.02), elbow=(0, 0.4, 1), palm=(0, 0, -1), hand="flat",
                   fingers_dir=(1, 0, 0))
            E.mat(-1.0, 0.5)
        return f
    return [make(0), make(0.6), make(1)]


@scene("cable_kickback", az=8, el=8)
def _():
    def make(t):
        def f(P, E):
            P.pose(pelvis=(0, 0, Z0), pitch=16)
            P.leg("L", (0.04, 0.1, ANK), knee=(1, 0.05, 0), toe=(1, 0.1, 0))
            a = rad(lerp(-6, 38, t))
            hip = P.L("hipR")
            ank = add(tuple(hip), (-sin(a), 0, -cos(a)), 0.86)
            P.leg("R", (ank[0], -0.12, ank[2]), knee=(1, 0, -0.2), foot="free", ankle_deg=0)
            sh = P.L("shoulderL")
            P.arms((0.5, 0.25, 1.15), elbow=(-0.6, 0.3, -1), palm=(0, -1, 0))
            pul = E.cable_tower((0.75, 0), 0.15, (-1, 0, 0))
            a3 = P.L("ankleR")
            strap = (a3.x, -0.12, a3.z + 0.02)
            E.cyl(add(strap, (0, -0.05, 0)), add(strap, (0, 0.05, 0)), 0.045, "rubber", 16)
            E.cable(pul, strap)
            for sg in (1, -1):
                E.cyl((0.55, sg * 0.25, 0.5), (0.55, sg * 0.25, 1.4), 0.018, "steel")
            _ = sh
        return f
    return [make(0), make(0.5), make(1)]


def _side_leg(t, abduct=True):
    def f(P, E):
        P.pose(pelvis=(0, 0, Z0), side=(-6 * t if abduct else 0))
        P.leg("L", (0.0, 0.12, ANK), knee=(1, 0.05, 0), toe=(1, 0.1, 0))
        if abduct:
            a = rad(lerp(2, 36, t))
            hip = P.L("hipR")
            ank = add(tuple(hip), (0, -sin(a), -cos(a)), 0.86)
        else:
            a = rad(lerp(32, -12, t))
            hip = P.L("hipR")
            ank = add(tuple(hip), (0.06 * (t > 0.6), -sin(a), -cos(a)), 0.86)
        P.leg("R", (ank[0], ank[1], max(ANK, ank[2])), knee=(1, 0, 0), foot="free", ankle_deg=-20)
        tower_y = 0.85 if abduct else -1.05
        if abduct:
            P.arm("L", (0.0, 0.62, 1.15), elbow=(-0.5, 0.2, -1), palm=(0, 1, 0))
            P.arm("R", (0.05, -0.27, 0.98), elbow=(-1, -0.4, 0), palm=(-1, 0, 0), hand="relaxed")
        else:
            P.arm("R", (0.0, -0.82, 1.15), elbow=(-0.5, -0.2, -1), palm=(0, -1, 0))
            P.arm("L", (0.05, 0.27, 0.98), elbow=(-1, 0.4, 0), palm=(-1, 0, 0), hand="relaxed")
        pul = E.cable_tower((0.0, tower_y), 0.12, (0, -1 if abduct else 1, 0))
        a3 = P.L("ankleR")
        strap = (a3.x, a3.y, a3.z + 0.02)
        E.cyl(add(strap, (0, -0.05, 0)), add(strap, (0, 0.05, 0)), 0.045, "rubber", 16)
        E.cable(pul, strap)
    return f


@scene("hip_abduction", az=82, el=8)
def _():
    return three(lambda t: _side_leg(t, True))


@scene("hip_adduction", az=82, el=8)
def _():
    return three(lambda t: _side_leg(t, False))


@scene("sumo_deadlift", az=60, el=8)
def _():
    def make(t):
        def f(P, E):
            barz = [0.225, 0.5, 0.8][t]
            deg = [40, 28, 0][t]
            pz = [0.6, 0.72, Z0 - 0.01][t]
            P.pose(pelvis=([-0.16, -0.12, -0.02][t], 0, pz), pitch=deg, neck=-[18, 10, 0][t])
            P.legs((0.0, 0.36, ANK), knee=(0.6, 0.8, 0), toe=(0.7, 0.7, 0))
            sh = P.L("shoulderL")
            g = (0.06 if t < 2 else sh.x + 0.1, 0.17, barz if t < 2 else sh.z - 0.578)
            P.arms(g, elbow=(-1, 0.1, 0), palm=(-1, 0, 0))
            bar(P, E)
        return f
    return [make(0), make(1), make(2)]


@scene("kettlebell_swing", az=25, el=8)
def _():
    def make(t):
        def f(P, E):
            deg = [68, 22, 0][t]
            hinge(P, deg, knees=[0.45, 0.2, 0.05][t], width=0.18)
            sh = P.L("shoulderL")
            if t == 0:
                g = (P.L("hipL").x - 0.05, 0.05, P.L("kneeL").z + 0.12)
                down = (-1, 0, -0.4)
            elif t == 1:
                g = (sh.x + 0.25, 0.05, sh.z - 0.52)
                down = (0.6, 0, -1)
            else:
                g = (sh.x + 0.57, 0.05, sh.z - 0.05)
                down = (1, 0, -0.3)
            P.arms(g, elbow=(-1, 0.3, 0), palm=(-1, 0, 0) if t < 2 else (0, 0, -1))
            E.kettlebell(tuple(P.mid()), (0, 1, 0), down)
        return f
    return [make(0), make(1), make(2)]


def _calf(P, E, phi_deg, seat=False, single=False):
    """Balls of the feet on a step edge; phi = heel angle up (+) or down (-) from flat."""
    top = 0.1
    phi = rad(phi_deg)
    ball_x = 0.13
    ank = (ball_x - 0.135 * cos(phi), 0.12, top + 0.072 * cos(phi) + 0.135 * sin(phi))
    rise = ank[2] - (top + 0.072)
    foot = ((cos(phi) * 0.87, 0.12, -0.5 * cos(phi) - sin(phi) * 0.87), (sin(phi), 0, cos(phi)))
    if seat:
        P.pose(pelvis=(-0.42, 0, 0.55 + 0.0), pitch=10)
        P.legs(ank, knee=(1, 0.1, 0.4), foot=foot)
        kn = P.L("kneeL")
        P.arms((kn.x - 0.02, 0.22, kn.z + 0.12), elbow=(-0.5, 0.4, -1), palm=(0, 0, -1))
        E.seat(-0.62, -0.25, 0.47)
        E.slab((kn.x - 0.12, 0, kn.z + 0.1), (kn.x + 0.05, 0, kn.z + 0.1), 0.42, 0.07, mat="pad")
        E.cyl((kn.x + 0.05, 0, kn.z + 0.08), (kn.x + 0.4, 0, 0.3), 0.03, "frame")
        E.plate((kn.x + 0.42, 0.25, 0.32), (0, 1, 0), 0.2, 0.04)
        E.box((0.05, 0, top / 2), (0.25, 0.5, top), "frame")
        E.box((-0.2, 0, 0.025), (1.1, 0.6, 0.05), "frame")
        return
    P.pose(pelvis=(ank[0] - 0.0, 0, Z0 + top + rise))
    if single:
        P.leg("L", ank, knee=(1, 0.05, 0), foot=foot)
        P.leg("R", (ank[0] - 0.25, -0.1, ank[2] + 0.2), knee=(1, 0, -0.3), foot="free", ankle_deg=20)
        P.arm("L", (0.45, 0.3, 1.2 + rise), elbow=(-0.5, 0.5, -1), palm=(0, -1, 0))
        P.arm("R", (P.L("shoulderR").x, -0.27, P.L("shoulderR").z - 0.58), elbow=(-1, -0.3, 0), palm=(0, 1, 0),
              hand="relaxed")
        E.box((0.06, 0, top / 2), (0.3, 0.5, top), "box")
        E.cyl((0.55, 0.35, 0.0), (0.55, 0.35, 1.6), 0.025, "frame")
        return
    P.legs(ank, knee=(1, 0.08, 0), foot=foot)
    sh = P.L("shoulderL")
    P.arms((sh.x + 0.1, 0.26, sh.z + 0.05), elbow=(0.3, 0.5, -1), palm=(0, -1, 0))
    # standing calf machine: shoulder pads on a carriage, step platform
    E.box((0.06, 0, top / 2), (0.3, 0.6, top), "frame")
    for sg in (1, -1):
        E.slab((sh.x - 0.12, sg * 0.15, sh.z + 0.06), (sh.x + 0.14, sg * 0.15, sh.z + 0.06), 0.12, 0.07, mat="pad")
    E.box((sh.x - 0.02, 0, sh.z + 0.12), (0.08, 0.5, 0.05), "frame")
    E.box((-0.3, 0, (sh.z + 0.12) / 2 + 0.5), (0.08, 0.08, sh.z + 1.1), "frame")
    E.cyl((-0.3, 0, sh.z + 0.12), (sh.x - 0.02, 0, sh.z + 0.12), 0.03, "frame")
    E.stack_tower(-0.6, 0, 2.0)
    E.box((-0.2, 0, 0.025), (1.2, 0.8, 0.05), "frame")


@scene("standing_calf_raise", az=25, el=8)
def _():
    return [lambda P, E: _calf(P, E, -18), lambda P, E: _calf(P, E, 30), lambda P, E: _calf(P, E, 38)]


@scene("seated_calf_raise", az=28, el=10)
def _():
    return [lambda P, E: _calf(P, E, -15, seat=True), lambda P, E: _calf(P, E, 28, seat=True),
            lambda P, E: _calf(P, E, 36, seat=True)]


@scene("single_leg_calf_raise", az=28, el=8)
def _():
    return [lambda P, E: _calf(P, E, 0, single=True), lambda P, E: _calf(P, E, 36, single=True),
            lambda P, E: _calf(P, E, -20, single=True)]


# ======================================================================================================
# CORE
# ======================================================================================================
def _supine_floor(P, curl=0.0, sit=0.0, knees=True, **pose):
    """Lying on the back on a mat (hip joint ~0.1 up), optional upper-body curl (deg) or sit-up angle."""
    P.pose(pelvis=(0, 0, 0.1), pitch=-90 + sit, thoracic=curl, neck=curl * 0.5, **pose)
    if knees:
        P.legs((0.42, 0.13, ANK), knee=(0.3, 0.15, 1), toe=(1, 0.1, 0))


def _cross_arms(P):
    for s, o in (("L", "R"), ("R", "L")):
        so = P.L("shoulder" + o)
        P.arm(s, tuple(add(tuple(so), tuple(P.fwd()), 0.11)), elbow=tuple(-P.up() * 0.6 + P.fwd() * 0.3),
              palm=tuple(-P.fwd()), hand="relaxed")


def _hands_temples(P):
    for s, sg in (("L", 1), ("R", -1)):
        hd = P.L("head")
        up = P.up()
        g = add(tuple(hd), (0, sg * 0.1, 0), 1)
        g = add(g, tuple(up), -0.02)
        P.arm(s, g, elbow=(0, sg * 1, 0.2), palm=(0, -sg, 0), hand="relaxed", at="wrist")


@scene("crunch", az=28, el=18)
def _():
    def make(c):
        def f(P, E):
            _supine_floor(P, curl=c)
            _cross_arms(P)
            E.mat(-1.0, 0.7)
        return f
    return [make(0), make(28), make(42)]


@scene("sit_up", az=28, el=14)
def _():
    def make(t):
        def f(P, E):
            sit = [0, 45, 80][t]
            curl = [0, 30, 10][t]
            _supine_floor(P, curl=curl, sit=sit)
            _cross_arms(P)
            E.mat(-1.0, 0.8)
            E.roller((0.5, 0, 0.13), (0, 1, 0), r=0.05, length=0.45)
            E.box((0.62, 0, 0.08), (0.06, 0.45, 0.16), "frame")
        return f
    return [make(0), make(1), make(2)]


@scene("plank", az=28, el=12)
def _():
    def make(t):
        def f(P, E):
            shz = 0.33
            if t == 0:
                knee = (-0.45, 0.07)
                phi = math.asin((shz - knee[1]) / 0.87)
                P.pose(pelvis=(knee[0] + 0.42 * cos(phi), 0, knee[1] + 0.42 * sin(phi)), pitch=90 - math.degrees(phi))
                P.legs((knee[0] - 0.42, 0.1, 0.09), knee=(0, 0, -1), foot="free", ankle_deg=-40)
            else:
                body_line(P, (-0.95, 0.12), shz)
                P.legs((-0.95, 0.1, 0.12), knee=(0, 0.05, -1), foot="free", ankle_deg=-28)
            sh = P.L("shoulderL")
            P.arms((sh.x + 0.26, 0.11, 0.05), elbow=(0, 0.2, -1), palm=(0, 0, -1), hand="fist", at="wrist")
            E.mat(-1.3, 0.6)
        return f
    return [make(0), make(1), make(2)]


@scene("hanging_leg_raise", az=35, el=6)
def _():
    def make(t):
        def f(P, E):
            th = rad([2, 55, 100][t])
            def legs(P_):
                hip = P_.L("hipL")
                ank = add(tuple(hip), (sin(th), 0, -cos(th)), 0.85)
                P_.legs((ank[0], 0.08, ank[2]), knee=(cos(th), 0, sin(th)), foot="free", ankle_deg=25)
            bar_z = 2.45
            hz = bar_z - 0.95
            P.pose(pelvis=(0.0, 0, hz + [0, 0.03, 0.08][t]), pitch=-[4, 10, 18][t], lumbar=[0, 8, 22][t])
            legs(P)
            P.arms((0, 0.3, bar_z), elbow=(-0.15, 1, -0.4), palm=(1, 0, 0))
            E.pullup_bar((0, 0, bar_z), half=0.75)
        return f
    return [make(0), make(1), make(2)]


@scene("lying_leg_raise", az=28, el=16)
def _():
    def make(t):
        def f(P, E):
            _supine_floor(P, knees=False)
            th = rad([4, 45, 88][t])
            hip = P.L("hipL")
            ank = add(tuple(hip), (cos(th), 0, sin(th)), 0.86)
            P.legs((ank[0], 0.08, max(ank[2], 0.07)), knee=(-sin(th), 0, cos(th)), foot="free", ankle_deg=30)
            sh = P.L("shoulderL")
            P.arms((sh.x + 0.5, 0.25, 0.02), elbow=(0, 0.4, 1), palm=(0, 0, -1), hand="flat", fingers_dir=(1, 0, 0))
            E.mat(-1.0, 1.0)
        return f
    return [make(0), make(1), make(2)]


@scene("cable_crunch", az=12, el=10)
def _():
    def make(t):
        def f(P, E):
            flex = [0, 35, 62][t]
            P.pose(pelvis=(0.02, 0, 0.5), pitch=18, lumbar=flex * 0.5, thoracic=flex * 0.5, neck=flex * 0.2)
            P.legs((-0.4, 0.12, 0.1), knee=(0.4, 0, -1), foot="free", ankle_deg=45)
            for s, sg in (("L", 1), ("R", -1)):
                hd = P.L("head")
                g = add(tuple(hd), (0.04, sg * 0.1, -0.02))
                P.arm(s, g, elbow=(0.8, sg * 0.3, -0.4), palm=(0, -sg, 0))
            pul = E.cable_tower((1.05, 0), 2.0, (-1, 0, 0))
            att = add(tuple(P.mid()), (0.05, 0, 0.16))
            E.rope_handle(tuple(P.g("L")), tuple(P.g("R")), att)
            E.cable(pul, att)
            E.mat(-0.6, 0.5)
        return f
    return [make(0), make(1), make(2)]


@scene("ab_wheel", az=25, el=10)
def _():
    def make(t):
        def f(P, E):
            knee = (0.0, 0, 0.07)
            th = rad([12, 40, 62][t])
            pelvis = add(knee, (sin(th), 0, cos(th)), 0.42)
            P.pose(pelvis=pelvis, pitch=[78, 76, 78][t], thoracic=[18, 6, 0][t])
            P.legs((-0.42, 0.1, 0.1), knee=(0.5, 0, -1), foot="free", ankle_deg=30)
            sh = P.L("shoulderL")
            dz = sh.z - 0.1
            dx = math.sqrt(max(0.0, 0.575 ** 2 - dz ** 2))
            P.arms((sh.x + dx, 0.07, 0.1), elbow=(-0.3, 0.3, 1), palm=(0, 0, -1) if t == 0 else (-0.4, 0, -1))
            c = (P.mid().x, 0, 0.1)
            E.disc(c, (0, 1, 0), 0.095, 0.06, "rubber")
            E.disc(c, (0, 1, 0), 0.06, 0.065, "plate_hub")
            E.cyl(add(c, (0, -0.13, 0)), add(c, (0, 0.13, 0)), 0.014, "steel_dark")
            E.mat(-0.6, 1.4)
        return f
    return [make(0), make(1), make(2)]


@scene("dead_bug", az=30, el=18)
def _():
    def make(t):
        def f(P, E):
            P.pose(pelvis=(0, 0, 0.1), pitch=-90)
            hip = P.L("hipL")
            for s, sg in (("L", 1), ("R", -1)):
                ext = t > 0 and s == "R"               # right leg extends, left arm goes overhead
                ext = ext * (0.55 if t == 1 else 1.0)
                kn = add(tuple(hip), (0.0 + 0.4 * ext, sg * 0.12, 0.42 - 0.3 * ext), 1)
                if ext:
                    a = rad(lerp(90, 12, ext))
                    ank = add(tuple(P.L("hip" + s)), (cos(a), 0, sin(a)), 0.85)
                    P.leg(s, (ank[0], sg * 0.13, max(0.08, ank[2])), knee=(-sin(a), 0, cos(a)), foot="free",
                          ankle_deg=20)
                else:
                    P.leg(s, (hip.x + 0.44, sg * 0.13, 0.52), knee=(0, 0, 1), foot="free", ankle_deg=0)
                _ = kn
            for s, sg in (("L", 1), ("R", -1)):
                sh = P.L("shoulder" + s)
                over = (t > 0 and s == "L") * (0.6 if t == 1 else 1.0)
                a = rad(lerp(0, 80, over))
                g = add(tuple(sh), (-sin(a), sg * 0.04, cos(a)), 0.575)
                P.arm(s, (g[0], g[1], max(0.06, g[2])), elbow=(0, sg * 0.5, -0.3), palm=(0, -sg, 0), hand="fist")
            E.mat(-1.1, 0.9)
        return f
    return [make(0), make(1), make(2)]


@scene("mountain_climber", az=28, el=12)
def _():
    def make(t):
        def f(P, E):
            ankle = (-0.75, 0.12)
            body_line(P, ankle, 0.55)
            sh = P.L("shoulderL")
            P.arms((sh.x + 0.02, 0.27, 0.012), elbow=(-0.8, 0.5, 0.3), palm=(0, 0, -1), hand="flat",
                   fingers_dir=(1, 0.15, 0))
            drive = {0: None, 1: "L", 2: "R"}[t]
            for s, sg in (("L", 1), ("R", -1)):
                if s == drive:
                    hip = P.L("hip" + s)
                    P.leg(s, (hip.x - 0.05, sg * 0.12, 0.22), knee=(1, 0, -0.6), foot="free", ankle_deg=0)
                else:
                    P.leg(s, (ankle[0], sg * 0.1, ankle[1]), knee=(0, 0.05, -1), foot="free", ankle_deg=-28)
            E.mat(-1.0, 0.6)
        return f
    return [make(0), make(1), make(2)]


@scene("bicycle_crunch", az=40, el=20)
def _():
    def make(t):
        def f(P, E):
            tw = {0: 0, 1: 26, 2: -26}[t]
            P.pose(pelvis=(0, 0, 0.1), pitch=-90, thoracic=32, neck=15, twist=tw)
            hip = P.L("hipL")
            bend = {0: (None, None), 1: ("L", "R"), 2: ("R", "L")}[t]
            for s, sg in (("L", 1), ("R", -1)):
                if t == 0 or s == bend[0]:
                    P.leg(s, (hip.x + 0.3, sg * 0.12, 0.5), knee=(0.2, 0, 1), foot="free", ankle_deg=10)
                else:
                    a = rad(22)
                    ank = add(tuple(P.L("hip" + s)), (cos(a), 0, sin(a)), 0.85)
                    P.leg(s, (ank[0], sg * 0.12, ank[2]), knee=(-sin(a), 0, cos(a)), foot="free", ankle_deg=20)
            _hands_temples(P)
            E.mat(-1.0, 1.0)
        return f
    return [make(0), make(1), make(2)]
