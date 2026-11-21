"""Weight-lifting guide: muscles, exercise library (with step-by-step poses) and workout programs.

Poses are side views (figure faces right) unless view="front"/"back" - see figure.py for the angle
conventions. Hand / foot positions are mostly given as targets and solved with two-link IK, so bars
move in realistic paths. Programs follow widely used templates (full body 3x/week, upper/lower,
push/pull/legs, body-part split) with standard set/rep schemes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .figure import GROUND, LEN, SHOULDER_HALF, Pose

MUSCLES: dict[str, str] = {
    "chest": "Chest", "front_delts": "Front shoulders", "side_delts": "Side shoulders",
    "rear_delts": "Rear shoulders", "biceps": "Biceps", "triceps": "Triceps", "forearms": "Forearms",
    "abs": "Abs", "obliques": "Obliques", "lats": "Lats", "upper_back": "Upper back", "traps": "Traps",
    "lower_back": "Lower back", "glutes": "Glutes", "hip_flexors": "Hip flexors", "quads": "Quads",
    "hamstrings": "Hamstrings", "adductors": "Inner thighs", "abductors": "Outer hips", "calves": "Calves",
}
GROUPS: dict[str, str] = {   # key -> name, in display order
    "chest": "Chest", "back": "Back", "shoulders": "Shoulders", "biceps": "Biceps", "triceps": "Triceps",
    "forearms": "Forearms & grip", "quads": "Quads", "hamstrings": "Hamstrings", "glutes": "Glutes & hips",
    "calves": "Calves", "core": "Core & abs",
}
EQUIPMENT = ["Barbell", "Dumbbell", "EZ bar", "Kettlebell", "Cable", "Machine", "Smith machine", "Bodyweight"]


@dataclass(frozen=True)
class Exercise:
    key: str
    name: str
    group: str                       # GROUPS key (main target)
    equipment: str
    primary: tuple[str, ...]
    secondary: tuple[str, ...]
    steps: tuple[tuple[str, Pose], ...]
    tips: tuple[str, ...] = ()
    level: str = "Beginner"          # Beginner | Intermediate | Advanced
    mechanic: str = "Compound"       # Compound | Isolation
    reps: str = "3 × 8-12"
    aliases: tuple[str, ...] = field(default=())


# ---- geometry helpers -------------------------------------------------------------------------
FOOT_Y = GROUND - 4          # ankle height when standing flat-footed
ARM = (LEN["ua"], LEN["fa"] + LEN["hand"])
LEG = (LEN["th"], LEN["sh"])


def _d(a: float) -> tuple[float, float]:
    r = math.radians(a)
    return math.sin(r), math.cos(r)


def _ang(dx: float, dy: float) -> float:
    return math.degrees(math.atan2(dx, dy))


def ik(origin, target, lengths, bend: int) -> tuple[float, float]:
    """Two-link IK -> (proximal, distal) angles. bend=+1 rotates the middle joint 'forward' (knee
    forward / up), -1 the other way (elbow back / down)."""
    l1, l2 = lengths
    dx, dy = target[0] - origin[0], target[1] - origin[1]
    d = max(abs(l1 - l2) + 0.01, min(math.hypot(dx, dy), l1 + l2 - 0.01))
    a = math.degrees(math.acos((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)))
    t1 = _ang(dx, dy) + bend * a
    mid = (origin[0] + l1 * _d(t1)[0], origin[1] + l1 * _d(t1)[1])
    return t1, _ang(target[0] - mid[0], target[1] - mid[1])


def shoulder(hip, torso: float, shrug: float = 0) -> tuple[float, float]:
    d = _d(torso)
    return hip[0] + d[0] * (LEN["torso"] + shrug), hip[1] + d[1] * (LEN["torso"] + shrug)


def tpt(hip, torso: float, t: float, off: float) -> tuple[float, float]:
    """Point at fraction t along the torso, `off` px in front of (+) / behind (-) its centre line."""
    d = _d(torso)
    r = math.radians(torso)
    n = (-math.cos(r), math.sin(r))
    return (hip[0] + d[0] * LEN["torso"] * t + n[0] * off, hip[1] + d[1] * LEN["torso"] * t + n[1] * off)


def P(hip, torso=180.0, hand=None, hand2=None, ankle=None, ankle2=None, abend=-1, abend2=None, kbend=1,
      kbend2=None, **kw) -> Pose:
    """Side-view pose with optional IK targets for hands (grip point) and ankles."""
    s = shoulder(hip, torso, kw.get("shrug", 0))
    if hand is not None:
        kw["ua"], kw["fa"] = ik(s, hand, ARM, abend)
    if hand2 is not None:
        kw["ua2"], kw["fa2"] = ik(s, hand2, ARM, abend if abend2 is None else abend2)
    if ankle is not None:
        kw["th"], kw["sh"] = ik(hip, ankle, LEG, kbend)
    if ankle2 is not None:
        kw["th2"], kw["sh2"] = ik(hip, ankle2, LEG, kbend if kbend2 is None else kbend2)
    return Pose(hip=hip, torso=torso, **kw)


def stand_hip(ankle_x: float, th: float = 0, sh: float = 0, foot_y: float = FOOT_Y) -> tuple[float, float]:
    """Hip position for a leg with angles th/sh whose ankle sits at (ankle_x, foot_y)."""
    return (ankle_x - LEN["th"] * _d(th)[0] - LEN["sh"] * _d(sh)[0],
            foot_y - LEN["th"] * _d(th)[1] - LEN["sh"] * _d(sh)[1])


def up(ankle_x=112, th=0, sh=0, torso=180, **kw) -> Pose:
    """Standing on both feet (planted at ankle_x)."""
    return P(stand_hip(ankle_x, th, sh), torso, th=th, sh=sh, **kw)


def rel(torso: float, ua: float, fa: float) -> dict:
    """Arm angles relative to an upright torso, rotated with it."""
    return {"ua": ua + torso - 180, "fa": fa + torso - 180}


def F(view="front", hip=(120, None), hand=None, hand2=None, **kw) -> Pose:
    """Front/back view pose; hand targets (screen coords) solved for the screen-right arm (and mirrored
    for the left arm unless hand2 is given)."""
    if hand is not None or hand2 is not None:
        hip_y = hip[1] if hip[1] is not None else FOOT_Y - LEN["th"] - LEN["sh"]
        sx, sy = hip[0], hip_y - LEN["torso"] - kw.get("shrug", 0)
        for sfx, tgt, sign in (("", hand, 1), ("2", hand2 if hand2 is not None else hand, -1)):
            if tgt is None:
                continue
            if sfx == "2" and hand2 is None:   # mirror the right-hand target
                tgt = (2 * sx - tgt[0], tgt[1])
            o = (sx + sign * SHOULDER_HALF, sy + 3)
            local = (o[0] + sign * (tgt[0] - o[0]), tgt[1])  # into right-arm space
            ua, fa = ik(o, local, ARM, kw.pop("abend" + sfx, 1))
            kw["ua" + sfx], kw["fa" + sfx] = ua, fa
    return Pose(hip=hip, view=view, **kw)


# ---- shared scenery ---------------------------------------------------------------------------
BENCH_Y = 150
LIE_HIP = (152, BENCH_Y - 12.5)
LIE_SH = shoulder(LIE_HIP, -90)
FLAT_BENCH = ("bench", 30, 186, BENCH_Y)


def lie(hand, props=(), hand2=None, ankle=(192, FOOT_Y), **kw) -> Pose:
    """On the back on a flat bench, head left, feet on the floor."""
    return P(LIE_HIP, -90, hand=hand, hand2=hand2, ankle=ankle, abend=-1, props=(FLAT_BENCH, *props), **kw)


SEAT_Y = 150                                   # top of a seat / bench you sit on


def seated(torso=180, hip_x=100, seat=(70, 140), back_pad=False, th=92, **kw) -> Pose:
    """Sitting on a bench, thighs ~horizontal, feet on the floor."""
    hip = (hip_x, SEAT_Y - 9)
    knee = (hip[0] + LEN["th"] * _d(th)[0], hip[1] + LEN["th"] * _d(th)[1])
    ankle = (knee[0] + 2, FOOT_Y)
    props = [("bench", seat[0], seat[1], SEAT_Y)]
    if back_pad:
        props.append(("pad_line", hip[0] - 16, SEAT_Y - 2, 180 + (torso - 180), 72))
    props += list(kw.pop("props", ()))
    return P(hip, torso, ankle=ankle, props=tuple(props), **kw)


def plank_body(theta: float, toe_x=40, arms="hands", hand_x=None, **kw) -> Pose:
    """Straight body (face down, head right) pivoting on the toes; theta = body angle above horizontal."""
    body = 90 + theta                      # torso / hip->shoulder direction
    ankle = (toe_x + 4, GROUND - 9)
    hip = (ankle[0] + (LEN["th"] + LEN["sh"]) * _d(body)[0], ankle[1] + (LEN["th"] + LEN["sh"]) * _d(body)[1])
    leg = body - 180
    s = shoulder(hip, body)
    kw.setdefault("foot", 10)
    if arms == "hands":
        tgt = (hand_x if hand_x is not None else s[0], FOOT_Y)
        return P(hip, body, hand=tgt, abend=-1, th=leg, sh=leg, **kw)
    # forearms on the floor (plank)
    return Pose(hip=hip, torso=body, ua=0, fa=90, th=leg, sh=leg, **kw)


def hang(shoulder_y: float, bar=(118, 22), torso=180, th=4, sh=-62, **kw) -> Pose:
    """Hanging from a bar (end-on) with hands at `bar`."""
    s = (bar[0] - 2, shoulder_y)
    hip = (s[0] - LEN["torso"] * _d(torso)[0], s[1] - LEN["torso"] * _d(torso)[1])
    props = (("beam", bar[0], 232, bar[1]), ("post", 228, bar[1]), ("grip", bar), *kw.pop("props", ()))
    return P(hip, torso, hand=bar, abend=kw.pop("abend", -1), th=th, sh=sh, props=props, floor=False, **kw)


def ex(key, name, group, equipment, primary, secondary, steps, tips=(), level="Beginner", mechanic="Compound",
       reps="3 × 8-12", aliases=()) -> Exercise:
    return Exercise(key, name, group, equipment, tuple(primary), tuple(secondary), tuple(steps), tuple(tips),
                    level, mechanic, reps, tuple(aliases))


# ---- templates --------------------------------------------------------------------------------
def squat_steps(hold: str):
    caps = ("Stand tall, feet about shoulder-width, toes slightly out. Brace your core.",
            "Sit down and back between your hips; knees follow your toes.",
            "Go to thighs parallel or a bit lower with a neutral back, then drive back up.")
    out = []
    for (th, sh, torso), cap in zip(((0, 0, 178), (45, -17, 158), (88, -30, 138)), caps):
        hip = stand_hip(112, th, sh)
        s = shoulder(hip, torso)
        if hold == "back":
            kw = dict(hand=tpt(hip, torso, 1.0, -13), abend=1, props=(("plate", "hand"),))
        elif hold == "front":
            kw = dict(hand=tpt(hip, torso, 1.02, 16), abend=-1, props=(("plate", "hand"),))
        elif hold == "goblet":
            kw = dict(hand=tpt(hip, torso, 0.85, 20), abend=-1, props=(("kettlebell", "hand", (0, 0.2)),))
        elif hold == "smith":
            kw = dict(hand=tpt(hip, torso, 1.0, -13), abend=1,
                      props=(("plate", "hand", 14), ("post", 64, 8), ("post", 160, 8), ("beam", 64, 160, 8)))
        elif hold == "jump":
            kw = dict(hand=(s[0] + 30, s[1] + 40), abend=-1)
        else:  # bodyweight: arms forward for balance
            kw = dict(hand=(s[0] + 66, s[1] + 4), abend=-1)
        out.append((cap, P(hip, torso, th=th, sh=sh, **kw)))
    if hold == "jump":
        hip = stand_hip(112, 0, 0, FOOT_Y - 22)
        s = shoulder(hip, 180)
        out[2] = ("Explode up and leave the floor; land softly and sink straight into the next rep.",
                  P(hip, 180, hand=(s[0] - 12, s[1] + 60), th=0, sh=0, foot=40))
    return out


def bench_steps(prop="plate", targets=((104, 70), (110, 99), (114, 122)), lying=lie, caps=None):
    caps = caps or ("Lie with eyes under the bar, feet flat. Start with straight arms over your shoulders.",
                    "Lower under control towards the lower chest, elbows about 45° from your body.",
                    "Touch the chest lightly, then press back up to the start.")
    props = {"plate": (("plate", "hand"),), "dumbbell": (("dumbbell",), ("dumbbell2",)),
             "none": ()}[prop]
    return [(c, lying(t, props)) for c, t in zip(caps, targets)]


def incline(hand, props=(), torso=-122, **kw) -> Pose:
    hip = (142, SEAT_Y - 9)
    return P(hip, torso, hand=hand, ankle=(186, FOOT_Y), abend=-1,
             props=(("bench", 112, 178, SEAT_Y), ("pad_line", 150, SEAT_Y + 4, torso, 86), *props), **kw)


def incline_hands(torso=-122):
    s = shoulder((142, SEAT_Y - 9), torso)
    return [(s[0] + 2, s[1] - 66), (s[0] + 8, s[1] - 36), (s[0] + 14, s[1] - 12)]


def decline(hand, props=()) -> Pose:
    hip = (150, 121)
    return P(hip, -70, hand=hand, ankle=(196, 150), kbend=1, abend=-1,
             props=(("pad_line", 84, 158, 110, 86), ("post", 124, 146), ("roller", "ankle", (4, 6)), *props))


def curl_steps(prop, caps=None, torso=180, elbow=4):
    """Standing curl: forearm from hanging to fully flexed, upper arm still."""
    caps = caps or ("Stand tall, elbows at your sides, arms straight.",
                    "Curl the weight up without swinging; elbows stay pinned.",
                    "Squeeze at the top, then lower slowly (2-3 s) to full extension.")
    props = {"plate": (("plate", "hand", 15),), "dumbbell": (("dumbbell",), ("dumbbell2",)),
             "cable": (("cable", (170, 182), "hand"),), "hammer": (("dumbbell",), ("dumbbell2",))}[prop]
    return [(c, up(torso=torso, ua=elbow, fa=fa, props=props)) for c, fa in zip(caps, (6, 92, 150))]


def pushdown_steps(src=(170, 18), rope=False):
    caps = ("Face the high pulley, lean slightly forward, elbows tucked at your sides.",
            "Push down by straightening the elbows only." + (" Spread the rope ends at the bottom." if rope else ""),
            "Lock out and squeeze the triceps, then let the forearms rise back slowly.")
    return [(c, up(torso=172, ua=-2, fa=fa, props=(("cable", src, "hand"),))) for c, fa in zip(caps, (140, 80, 4))]


def raise_front_view(ua_seq, fa_off=4, props=(("dumbbell",), ("dumbbell2",)), caps=(), **kw):
    return [(c, F(ua=u, fa=u + fa_off, props=props, **kw)) for c, u in zip(caps, ua_seq)]


def row_bent(torso=125, prop="plate", caps=None, th=24, sh=-8):
    hip = stand_hip(112, th, sh)
    s = shoulder(hip, torso)
    caps = caps or ("Hinge forward with a flat back, knees soft; arms hang straight under your shoulders.",
                    "Pull the elbows back and up, close to your body.",
                    "Bring the weight to your lower ribs, squeeze the shoulder blades, then lower slowly.")
    props = {"plate": (("plate", "hand"),), "dumbbell": (("dumbbell",), ("dumbbell2",)),
             "tbar": (("pole", (20, FOOT_Y), "hand"), ("plate", "hand", 13))}[prop]
    targets = ((s[0] + 2, s[1] + 66), (s[0] - 6, s[1] + 46), tpt(hip, torso, 0.4, 20))
    return [(c, P(hip, torso, hand=t, abend=-1 if i < 2 else 1, th=th, sh=sh, props=props))
            for i, (c, t) in enumerate(zip(caps, targets))]


def lunge_pose(depth: float, props=(), torso=176, front_x=150, rear_x=70, rear_y=FOOT_Y - 2, foot2=55, **kw):
    """Split stance: front ankle at front_x, rear ankle at (rear_x, rear_y); hips lowered by depth."""
    hip = ((front_x + rear_x) / 2 - 6, 97 + depth)
    return P(hip, torso, ankle=(front_x, FOOT_Y), ankle2=(rear_x, rear_y), kbend=1, foot2=foot2, props=props,
             **kw)


# ---- the library ------------------------------------------------------------------------------
def _build() -> list[Exercise]:
    E: list[Exercise] = []
    add = E.append
    B, DB, EZ, KB, CB, MC, SM, BW = EQUIPMENT

    # ======== CHEST ========
    add(ex("bench_press", "Bench press", "chest", B, ["chest"], ["triceps", "front_delts"], bench_steps(),
           ["Shoulder blades pinched together and down, slight arch, feet planted.",
            "Use a spotter or safety arms when you go heavy."], reps="4 × 6-10", aliases=("flat bench",)))
    ih = incline_hands()
    add(ex("incline_bench_press", "Incline bench press", "chest", B, ["chest", "front_delts"], ["triceps"], [
        ("Bench at 30-45°. Unrack with straight arms over your upper chest.", incline(ih[0], (("plate", "hand"),))),
        ("Lower the bar to the top of your chest, elbows slightly tucked.", incline(ih[1], (("plate", "hand"),))),
        ("Touch the upper chest, then press up and slightly back.", incline(ih[2], (("plate", "hand"),))),
    ], ["A lower incline (30°) keeps more work on the chest than the shoulders."], "Intermediate", reps="4 × 6-10"))
    dsh = shoulder((150, 121), -70)
    add(ex("decline_bench_press", "Decline bench press", "chest", B, ["chest"], ["triceps", "front_delts"], [
        ("Hook your legs under the pads, head lower than hips. Arms straight over your chest.",
         decline((dsh[0] + 4, dsh[1] - 66), (("plate", "hand"),))),
        ("Lower the bar to your lower chest under control.", decline((dsh[0] + 10, dsh[1] - 36), (("plate", "hand"),))),
        ("Touch, then press back up.", decline((dsh[0] + 15, dsh[1] - 13), (("plate", "hand"),))),
    ], ["Hits the lower chest; keep the range comfortable for your shoulders."], "Intermediate"))
    add(ex("db_bench_press", "Dumbbell bench press", "chest", DB, ["chest"], ["triceps", "front_delts"],
           bench_steps("dumbbell", caps=("Kick the dumbbells up and hold them over your chest, palms forward.",
                                         "Lower them to the sides of your chest, elbows ~45°.",
                                         "Feel the stretch, then press up and slightly together.")),
           ["Dumbbells allow a deeper stretch and fix left/right imbalances."]))
    add(ex("incline_db_press", "Incline dumbbell press", "chest", DB, ["chest", "front_delts"], ["triceps"], [
        ("Bench at 30-45°, dumbbells over your upper chest.", incline(ih[0], (("dumbbell",), ("dumbbell2",)))),
        ("Lower them to the sides of your upper chest.", incline(ih[1], (("dumbbell",), ("dumbbell2",)))),
        ("Stretch, then press back up.", incline(ih[2], (("dumbbell",), ("dumbbell2",)))),
    ]))
    fly_props = (("rect", 100, 28, 40, 112),)
    add(ex("db_fly", "Dumbbell fly", "chest", DB, ["chest"], ["front_delts"], [
        ("Lie on a bench, dumbbells together over your chest, elbows slightly bent.",
         F(hip=(120, 112), floor=False, hand=(127, 72), props=fly_props + (("dumbbell",), ("dumbbell2",)))),
        ("Open your arms in a wide arc, keeping the same small elbow bend.",
         F(hip=(120, 112), floor=False, ua=58, fa=72, props=fly_props + (("dumbbell",), ("dumbbell2",)))),
        ("Stop at a deep chest stretch (arms level with the bench), then hug back up.",
         F(hip=(120, 112), floor=False, ua=86, fa=98, props=fly_props + (("dumbbell",), ("dumbbell2",)))),
    ], ["Light weight - it's a stretch exercise, not a press."], mechanic="Isolation", reps="3 × 10-15"))
    cab = (("cable", (22, 22), "hand2"), ("cable", (218, 22), "hand"))
    add(ex("cable_crossover", "Cable crossover", "chest", CB, ["chest"], ["front_delts"], [
        ("Stand between two high pulleys, one step forward, arms out wide.", F(ua=112, fa=100, props=cab)),
        ("Sweep the handles down and in, elbows slightly bent.", F(hand=(156, 98), props=cab)),
        ("Bring your hands together in front of your hips and squeeze the chest.", F(hand=(124, 112), props=cab)),
    ], ["Change the pulley height to target upper (low pulley) or lower chest (high pulley)."],
        mechanic="Isolation", reps="3 × 12-15"))
    deck = (("rect", 104, 52, 32, 80),)
    add(ex("pec_deck", "Pec deck (machine fly)", "chest", MC, ["chest"], ["front_delts"], [
        ("Sit with your back flat, elbows at shoulder height on the pads, arms open.",
         F(ua=96, fa=178, props=deck)),
        ("Bring the pads together in front of you in an arc.", F(ua=66, fa=170, props=deck)),
        ("Squeeze in the middle, then open slowly.", F(ua=30, fa=160, props=deck)),
    ], mechanic="Isolation", reps="3 × 12-15", aliases=("butterfly",)))
    mhip = (88, SEAT_Y - 9)
    msh = shoulder(mhip, 180)
    mprops = (("bench", 60, 120, SEAT_Y), ("pad_line", 72, SEAT_Y - 2, 180, 70), ("grip", "hand"))
    add(ex("machine_chest_press", "Machine chest press", "chest", MC, ["chest"], ["triceps", "front_delts"], [
        ("Adjust the seat so the handles are at mid-chest. Grip them, back against the pad.",
         seated(hip_x=88, hand=(msh[0] + 14, msh[1] + 10), props=mprops[1:])),
        ("Press the handles forward.", seated(hip_x=88, hand=(msh[0] + 42, msh[1] + 8), props=mprops[1:])),
        ("Straighten the arms without locking hard, then return slowly.",
         seated(hip_x=88, hand=(msh[0] + 66, msh[1] + 6), props=mprops[1:])),
    ], ["A great, safe way to learn pressing."]))
    add(ex("push_up", "Push-up", "chest", BW, ["chest"], ["triceps", "front_delts", "abs"], [
        ("Hands a bit wider than your shoulders, body in one straight line from head to heels.",
         plank_body(26)),
        ("Lower your chest, elbows about 45° from your body.", plank_body(15, hand_x=plank_body(26).hip[0] + 47)),
        ("Chest almost touches the floor, then push back up.", plank_body(6, hand_x=plank_body(26).hip[0] + 47)),
    ], ["Too hard? Do them with hands on a bench or on your knees."], reps="3 × as many as possible"))
    add(ex("chest_dip", "Dips (chest)", "chest", BW, ["chest"], ["triceps", "front_delts"], [
        ("Support yourself on parallel bars, arms straight, lean slightly forward.",
         P((108, 96), 165, hand=(118, 112), th=2, sh=-70, abend=-1, floor=False, props=(("post", 118, 112), ("grip", "hand")))),
        ("Lower by bending the elbows, keep leaning forward.",
         P((104, 116), 160, hand=(118, 112), th=2, sh=-70, abend=-1, floor=False, props=(("post", 118, 112), ("grip", "hand")))),
        ("Go until your shoulders are just below the elbows, then press up.",
         P((100, 134), 156, hand=(118, 112), th=2, sh=-70, abend=-1, floor=False, props=(("post", 118, 112), ("grip", "hand")))),
    ], ["Stop higher if your shoulders complain."], "Intermediate"))

    # ======== BACK ========
    add(ex("deadlift", "Deadlift", "back", B, ["glutes", "hamstrings", "lower_back"],
           ["quads", "traps", "forearms", "lats"], [
        ("Bar over mid-foot. Hinge down and grip just outside your knees. Flat back, chest up.",
         up(th=72, sh=-16, torso=122, ua=1, fa=1, props=(("plate", "hand"),))),
        ("Push the floor away; the bar slides up your shins and thighs.",
         up(th=38, sh=-6, torso=140, ua=3, fa=3, props=(("plate", "hand"),))),
        ("Stand tall with hips and knees locked - don't lean back. Lower the same way.",
         up(th=0, sh=0, torso=180, ua=4, fa=4, props=(("plate", "hand"),))),
    ], ["Never round your lower back.", "Keep the bar touching your legs the whole way."], "Intermediate",
        reps="3 × 5"))
    for key, name, prim, sec, caps in (
            ("pull_up", "Pull-up", ["lats"], ["biceps", "upper_back", "rear_delts", "forearms"],
             ("Hang from the bar, hands a bit wider than shoulders, palms away.",
              "Pull your elbows down towards your ribs.",
              "Chin over the bar, chest up. Lower all the way down under control.")),
            ("chin_up", "Chin-up", ["lats", "biceps"], ["upper_back", "forearms"],
             ("Hang with palms facing you, hands shoulder-width.",
              "Pull up by driving the elbows down to your sides.",
              "Chin over the bar, then lower slowly to straight arms."))):
        add(ex(key, name, "back", BW, prim, sec, [
            (caps[0], hang(22 + 66)), (caps[1], hang(70, abend=-1)), (caps[2], hang(48, abend=-1))],
            ["Can't do one yet? Use an assisted machine, a band, or slow negatives."], "Intermediate",
            reps="3 × as many as possible"))
    lp_hip = (108, SEAT_Y - 4)
    lp_sh = shoulder(lp_hip, 188)
    lp_props = (("bench", 70, 135, SEAT_Y + 5), ("roller", "knee", (-2, -11)), ("post", 214, 2), ("beam", lp_sh[0] + 6, 214, 2),
                ("cable", (lp_sh[0] + 6, 4), "hand", False))
    add(ex("lat_pulldown", "Lat pulldown", "back", CB, ["lats"], ["biceps", "upper_back", "rear_delts"], [
        ("Thighs under the pads, grip the bar wider than shoulders, arms straight.",
         P(lp_hip, 188, hand=(lp_sh[0] + 6, lp_sh[1] - 66), ankle=(lp_hip[0] + 46, FOOT_Y), props=lp_props)),
        ("Lean back a little and pull the bar down, chest up.",
         P(lp_hip, 190, hand=(lp_sh[0] + 9, lp_sh[1] - 30), ankle=(lp_hip[0] + 46, FOOT_Y), props=lp_props)),
        ("Bring the bar to your upper chest, squeeze the lats, then let it up slowly.",
         P(lp_hip, 192, hand=(lp_sh[0] + 16, lp_sh[1] + 4), ankle=(lp_hip[0] + 46, FOOT_Y), props=lp_props)),
    ], ["Don't pull behind your neck."], aliases=("pulldown",)))
    add(ex("close_grip_pulldown", "Close-grip pulldown (V-bar)", "back", CB, ["lats"], ["biceps", "upper_back"], [
        ("V-handle, arms straight overhead, thighs under the pads.",
         P(lp_hip, 186, hand=(lp_sh[0] + 6, lp_sh[1] - 66), ankle=(lp_hip[0] + 46, FOOT_Y), props=lp_props)),
        ("Pull the handle towards your chest, elbows close to your body.",
         P(lp_hip, 190, hand=(lp_sh[0] + 12, lp_sh[1] - 28), ankle=(lp_hip[0] + 46, FOOT_Y), props=lp_props)),
        ("Touch the upper chest, squeeze, and return slowly.",
         P(lp_hip, 192, hand=(lp_sh[0] + 18, lp_sh[1] + 6), ankle=(lp_hip[0] + 46, FOOT_Y), props=lp_props)),
    ]))
    sr_hip = (78, 160)
    sr_props = (("bench", 40, 112, 169), ("rect", 168, 140, 6, 46), ("cable", (206, 160), "hand"))
    def srow(torso, hand):
        return P(sr_hip, torso, hand=hand, ankle=(166, 168), kbend=1, abend=-1, props=sr_props)
    s1, s3 = shoulder(sr_hip, 158), shoulder(sr_hip, 184)
    add(ex("seated_cable_row", "Seated cable row", "back", CB, ["upper_back", "lats"], ["biceps", "rear_delts"], [
        ("Feet on the plate, knees soft, reach forward with a long, flat back.", srow(158, (s1[0] + 64, s1[1] + 16))),
        ("Sit tall and pull the handle towards your stomach.", srow(178, (shoulder(sr_hip, 178)[0] + 36, shoulder(sr_hip, 178)[1] + 30))),
        ("Elbows behind you, shoulder blades squeezed. Return with control.",
         P(sr_hip, 184, hand=tpt(sr_hip, 184, 0.45, 20), ankle=(166, 168), kbend=1, abend=-1, props=sr_props)),
    ]))
    add(ex("barbell_row", "Bent-over barbell row", "back", B, ["upper_back", "lats"],
           ["biceps", "rear_delts", "lower_back"], row_bent(), ["Keep your back flat - don't jerk the weight."],
           "Intermediate", aliases=("bent over row",)))
    # one-arm dumbbell row: far knee and hand on the bench
    rhip = (92, 104)
    def dbrow(hand):
        s = shoulder(rhip, 96)
        return P(rhip, 96, hand=hand, hand2=(s[0] + 6, 146), abend2=1, ankle=(84, FOOT_Y), ankle2=(52, 144),
                 kbend2=1, foot2=-80, props=(("bench", 30, 196, 150), ("dumbbell",)))
    rs = shoulder(rhip, 96)
    add(ex("db_row", "One-arm dumbbell row", "back", DB, ["lats", "upper_back"], ["biceps", "rear_delts"], [
        ("One knee and hand on the bench, back flat, the dumbbell hanging under your shoulder.",
         dbrow((rs[0] + 2, rs[1] + 66))),
        ("Pull the elbow up and back towards your hip.", dbrow((rs[0] - 8, rs[1] + 42))),
        ("Squeeze at the top, then lower all the way.", dbrow(tpt(rhip, 96, 0.35, 18))),
    ]))
    add(ex("t_bar_row", "T-bar row (landmine)", "back", B, ["upper_back", "lats"], ["biceps", "lower_back"],
           row_bent(130, "tbar"), level="Intermediate"))
    cs_hip = (96, SEAT_Y - 9)
    cs_sh = shoulder(cs_hip, 176)
    cs_props = (("pad_line", cs_sh[0] + 20, cs_sh[1] + 2, 0, 38, 10), ("post", cs_sh[0] + 58, cs_sh[1] + 10))
    add(ex("machine_row", "Chest-supported machine row", "back", MC, ["upper_back", "lats"], ["biceps", "rear_delts"], [
        ("Chest against the pad, reach the handles with straight arms.",
         seated(176, 96, hand=(cs_sh[0] + 62, cs_sh[1] + 14), props=cs_props + (("grip", "hand"),))),
        ("Row the handles back, elbows close to your sides.",
         seated(176, 96, hand=(cs_sh[0] + 30, cs_sh[1] + 30), props=cs_props + (("grip", "hand"),))),
        ("Elbows behind your body, squeeze, return slowly.",
         seated(176, 96, hand=(cs_sh[0] + 8, cs_sh[1] + 36), abend=1, props=cs_props + (("grip", "hand"),))),
    ], ["The pad takes your lower back out of it - good for beginners."]))
    def inv(theta_up, hand_y):
        body = -90 - 22
        ankle = (196, GROUND - 9)
        hip = (ankle[0] - 89 * math.cos(math.radians(22)), ankle[1] - 89 * math.sin(math.radians(22)) - theta_up)
        s = shoulder(hip, body)
        return P(hip, body, hand=(s[0] + 2, hand_y), abend=1, th=68 + 0, sh=68, foot=150,
                 props=(("beam", 40, 232, 66), ("grip", "hand")))
    add(ex("inverted_row", "Inverted row", "back", BW, ["upper_back", "lats"], ["biceps", "abs"], [
        ("Hang under a bar (or Smith machine), body straight, heels on the floor.", inv(0, 66)),
        ("Pull your chest towards the bar, keeping the body rigid.", inv(14, 66)),
        ("Touch the bar with your chest, then lower slowly.", inv(26, 66)),
    ], ["Easier with bent knees or a higher bar."]))
    sap_props = (("cable", (176, 20), "hand"),)
    add(ex("straight_arm_pulldown", "Straight-arm pulldown", "back", CB, ["lats"], ["triceps", "abs"], [
        ("Face a high pulley, hinge slightly, arms straight in front at head height.",
         up(torso=160, **rel(160, 150, 152), props=sap_props)),
        ("Sweep the bar down in an arc with straight arms.", up(torso=160, **rel(160, 95, 97), props=sap_props)),
        ("Bring it to your thighs and squeeze the lats.", up(torso=160, **rel(160, 30, 32), props=sap_props)),
    ], mechanic="Isolation", reps="3 × 12-15"))
    add(ex("db_pullover", "Dumbbell pullover", "back", DB, ["lats", "chest"], ["triceps"], [
        ("Lie on a bench holding one dumbbell over your chest with both hands.",
         lie((LIE_SH[0] + 6, LIE_SH[1] - 66), (("dumbbell",),))),
        ("Lower it back over your head in an arc, arms almost straight.",
         lie((LIE_SH[0] - 50, LIE_SH[1] - 40), (("dumbbell",),))),
        ("Feel the stretch in your lats, then pull it back over your chest.",
         lie((LIE_SH[0] - 66, LIE_SH[1] + 6), (("dumbbell",),))),
    ], mechanic="Isolation"))
    ext_props = (("pad_line", 126, 120, -45, 38, 10), ("post", 112, 136), ("plate_floor", 22, 64, 6))
    def hyper(torso):
        hip = (104, 116)
        return Pose(hip=hip, torso=torso, **rel(torso + 0, 150, -20), th=-45, sh=-45, foot=45, props=ext_props)
    add(ex("back_extension", "Back extension (45°)", "back", MC, ["lower_back"], ["glutes", "hamstrings"], [
        ("Hips on the pad, feet locked in. Cross your arms on your chest.", hyper(135)),
        ("Bend forward at the hips, back straight, until you feel the hamstrings.", hyper(60)),
        ("Raise back up until your body is in one line - don't over-arch.", hyper(132)),
    ], ["Hold a plate to your chest to make it harder."], aliases=("hyperextension",)))
    for key, name, prop in (("barbell_shrug", "Barbell shrug", ("bar_front",)),
                            ("db_shrug", "Dumbbell shrug", ("dumbbell",))):
        props = (prop,) if prop[0] == "bar_front" else (("dumbbell",), ("dumbbell2",))
        hand = (136, 132) if prop[0] == "bar_front" else None
        kw = dict(hand=hand) if hand else dict(ua=8, fa=6)
        add(ex(key, name, "back", B if prop[0] == "bar_front" else DB, ["traps"], ["forearms"], [
            ("Stand tall holding the weight, arms straight.", F(props=props, **kw)),
            ("Shrug your shoulders straight up towards your ears.", F(props=props, shrug=5, **kw)),
            ("Hold for a second at the top, then lower slowly. Don't roll the shoulders.",
             F(props=props, shrug=9, **kw)),
        ], mechanic="Isolation", reps="3 × 10-15"))
    def superman(lift):
        hip = (112, GROUND - 13)
        return Pose(hip=hip, torso=90 + lift, ua=90 + lift * 1.6, fa=90 + lift * 1.6, th=-90 + lift * 0.9,
                    sh=-90 + lift * 0.9, foot=-170, props=(("mat", 20, 222),))
    add(ex("superman", "Superman", "back", BW, ["lower_back"], ["glutes", "upper_back"], [
        ("Lie face down, arms stretched out in front.", superman(0)),
        ("Lift your arms, chest and legs off the floor together.", superman(10)),
        ("Hold 2-3 seconds at the top, then lower.", superman(16)),
    ], mechanic="Isolation", reps="3 × 10-12"))

    # ======== SHOULDERS ========
    def ohp(hand_off, seated_pose=False, props=(("plate", "hand"),), torso=180):
        if seated_pose:
            hip = (100, SEAT_Y - 9)
            s = shoulder(hip, torso)
            return seated(torso, 100, back_pad=True, hand=(s[0] + hand_off[0], s[1] + hand_off[1]),
                          abend=hand_off[2] if len(hand_off) > 2 else -1, props=props)
        hip = stand_hip(112)
        s = shoulder(hip, torso)
        return P(hip, torso, hand=(s[0] + hand_off[0], s[1] + hand_off[1]), abend=hand_off[2] if len(hand_off) > 2 else -1,
                 props=props)
    add(ex("overhead_press", "Overhead press (standing)", "shoulders", B, ["front_delts"],
           ["side_delts", "triceps", "traps", "abs"], [
        ("Bar on your front shoulders, hands just outside them, glutes and abs tight.", ohp((12, -2, -1))),
        ("Press straight up; move your head back slightly to let the bar pass.", ohp((5, -38))),
        ("Lock out overhead with the bar over your mid-foot, head through.", ohp((1, -66))),
    ], ["Don't lean back - squeeze your glutes."], "Intermediate", reps="4 × 6-10",
        aliases=("military press", "OHP")))
    dbp = (("dumbbell",), ("dumbbell2",))
    add(ex("db_shoulder_press", "Seated dumbbell shoulder press", "shoulders", DB, ["front_delts"],
           ["side_delts", "triceps"], [
        ("Sit upright against the back pad, dumbbells at ear height, palms forward.",
         ohp((8, -6, -1), True, dbp)),
        ("Press up and slightly in.", ohp((5, -38), True, dbp)),
        ("Arms straight overhead, then lower back to ear height.", ohp((1, -66), True, dbp)),
    ]))
    add(ex("arnold_press", "Arnold press", "shoulders", DB, ["front_delts", "side_delts"], ["triceps"], [
        ("Start with dumbbells in front of your chin, palms facing you.", ohp((18, -6, -1), True, dbp)),
        ("Press up while turning your palms to face forward.", ohp((8, -40), True, dbp)),
        ("Finish overhead, palms forward. Reverse the twist on the way down.", ohp((1, -66), True, dbp)),
    ], level="Intermediate"))
    add(ex("machine_shoulder_press", "Machine shoulder press", "shoulders", MC, ["front_delts"],
           ["side_delts", "triceps"], [
        ("Seat height so handles are at shoulder level; back on the pad.", ohp((8, -6, -1), True, (("grip", "hand"),))),
        ("Press the handles up.", ohp((6, -38), True, (("grip", "hand"),))),
        ("Extend without locking hard, lower slowly.", ohp((3, -64), True, (("grip", "hand"),))),
    ]))
    add(ex("lateral_raise", "Lateral raise", "shoulders", DB, ["side_delts"], ["traps", "front_delts"],
           raise_front_view((10, 50, 86), 6, caps=(
               "Stand tall, dumbbells at your sides, slight bend in the elbows.",
               "Raise the arms out to the sides, leading with the elbows.",
               "Stop at shoulder height, pause, then lower slowly.")),
           ["Go light - swinging just moves the work to your traps."], mechanic="Isolation", reps="3 × 12-20"))
    add(ex("cable_lateral_raise", "Cable lateral raise", "shoulders", CB, ["side_delts"], ["traps"], [
        ("Stand side-on to a low pulley, handle in the far hand in front of your hips.",
         F(hand=(112, 132), ua2=12, fa2=10, props=(("cable", (66, 182), "hand"),))),
        ("Raise the arm out to the side in a wide arc.", F(ua=50, fa=56, ua2=12, fa2=10, props=(("cable", (66, 182), "hand"),))),
        ("Stop at shoulder height, then lower under tension.", F(ua=86, fa=92, ua2=12, fa2=10, props=(("cable", (66, 182), "hand"),))),
    ], mechanic="Isolation", reps="3 × 12-15"))
    add(ex("front_raise", "Front raise", "shoulders", DB, ["front_delts"], ["side_delts", "chest"], [
        ("Stand tall, dumbbells in front of your thighs.", up(ua=8, fa=10, props=(("dumbbell",), ("dumbbell2",)))),
        ("Raise them forward with nearly straight arms.", up(ua=50, fa=54, props=(("dumbbell",), ("dumbbell2",)))),
        ("Stop at eye level, then lower slowly.", up(ua=92, fa=96, props=(("dumbbell",), ("dumbbell2",)))),
    ], mechanic="Isolation", reps="3 × 12-15"))
    add(ex("reverse_fly", "Reverse pec deck / rear-delt fly", "shoulders", MC, ["rear_delts"], ["upper_back", "traps"], [
        ("Sit facing the pad, arms straight in front at shoulder height.",
         F("back", ua=58, fa=40, props=(("rect", 104, 52, 32, 80),))),
        ("Open your arms out to the sides in a wide arc.", F("back", ua=78, fa=74, props=(("rect", 104, 52, 32, 80),))),
        ("Arms in line with your shoulders, squeeze, return slowly.",
         F("back", ua=92, fa=94, props=(("rect", 104, 52, 32, 80),))),
    ], ["Also works bent over with dumbbells."], mechanic="Isolation", reps="3 × 12-20",
        aliases=("rear delt fly",)))
    fp = (("cable", (210, 48), "hand"),)
    fsh = shoulder(stand_hip(112), 180)
    add(ex("face_pull", "Face pull", "shoulders", CB, ["rear_delts", "upper_back"], ["traps", "biceps"], [
        ("Rope on a pulley at face height; step back with straight arms.",
         up(hand=(fsh[0] + 66, fsh[1] - 8), props=fp)),
        ("Pull the rope towards your face, elbows high and wide.", up(hand=(fsh[0] + 46, fsh[1] - 10), abend=1, props=fp)),
        ("Hands beside your ears, squeeze the rear shoulders, return slowly.",
         up(hand=(fsh[0] + 26, fsh[1] - 20), abend=1, props=fp)),
    ], ["Great for posture and shoulder health."], mechanic="Isolation", reps="3 × 15-20"))
    add(ex("upright_row", "Upright row", "shoulders", B, ["side_delts", "traps"], ["front_delts", "biceps"], [
        ("Hold the bar in front of your thighs, hands about shoulder-width.", F(hand=(134, 140), props=(("bar_front",),))),
        ("Pull up along your body, elbows leading out to the sides.", F(ua=52, fa=-30, props=(("bar_front",),))),
        ("Elbows at shoulder height, bar at your chest. Lower slowly.", F(ua=92, fa=-60, props=(("bar_front",),))),
    ], ["Use a shoulder-width or wider grip and stop at chest height to protect your shoulders."],
        "Intermediate"))

    # ======== BICEPS ========
    add(ex("barbell_curl", "Barbell curl", "biceps", B, ["biceps"], ["forearms"], curl_steps("plate"),
           mechanic="Isolation"))
    add(ex("ez_curl", "EZ-bar curl", "biceps", EZ, ["biceps"], ["forearms"], curl_steps("plate"),
           ["The angled grip is easier on the wrists."], mechanic="Isolation"))
    add(ex("db_curl", "Dumbbell curl", "biceps", DB, ["biceps"], ["forearms"], curl_steps("dumbbell", (
        "Stand tall, dumbbells at your sides, palms forward.",
        "Curl up, keeping your elbows still (one arm at a time or both).",
        "Squeeze at the top, lower slowly to straight arms.")), mechanic="Isolation"))
    add(ex("hammer_curl", "Hammer curl", "biceps", DB, ["biceps", "forearms"], [], curl_steps("hammer", (
        "Dumbbells at your sides, palms facing each other.",
        "Curl up keeping the thumbs on top (neutral grip).",
        "Squeeze, then lower slowly.")), ["Builds the brachialis and forearms - thicker arms."],
        mechanic="Isolation"))
    pc_props = (("pad_line", 126, 118, 140, 40, 10), ("post", 136, 120))
    def preacher(fa):
        return seated(176, 96, ua=40, fa=fa, props=pc_props + (("plate", "hand", 14),))
    add(ex("preacher_curl", "Preacher curl", "biceps", EZ, ["biceps"], ["forearms"], [
        ("Upper arms flat on the angled pad, arms almost straight.", preacher(36)),
        ("Curl the bar up without lifting your elbows.", preacher(110)),
        ("Squeeze near the top, then lower slowly - don't bounce at the bottom.", preacher(165)),
    ], mechanic="Isolation"))
    def incline_curl(fa):
        return P((132, SEAT_Y - 9), -150, ua=-4, fa=fa, ankle=(182, FOOT_Y),
                 props=(("bench", 104, 176, SEAT_Y), ("pad_line", 140, SEAT_Y + 2, -150, 84), ("dumbbell",), ("dumbbell2",)))
    add(ex("incline_db_curl", "Incline dumbbell curl", "biceps", DB, ["biceps"], ["forearms"], [
        ("Lie back on a 45-60° bench, arms hanging straight down.", incline_curl(-2)),
        ("Curl up while the upper arms stay hanging back.", incline_curl(80)),
        ("Squeeze at the top, lower slowly into the full stretch.", incline_curl(150)),
    ], ["The stretched position makes this one of the best biceps builders."], "Intermediate",
        mechanic="Isolation"))
    add(ex("cable_curl", "Cable curl", "biceps", CB, ["biceps"], ["forearms"], curl_steps("cable"),
           ["Constant tension from the cable all the way up."], mechanic="Isolation"))
    def conc(fa):
        return seated(140, 92, ua=6, fa=fa, th=96, props=(("dumbbell",),))
    add(ex("concentration_curl", "Concentration curl", "biceps", DB, ["biceps"], [], [
        ("Sit, lean forward and brace your elbow against the inside of your thigh.", conc(6)),
        ("Curl the dumbbell up towards your shoulder.", conc(90)),
        ("Squeeze hard, then lower slowly.", conc(150)),
    ], mechanic="Isolation"))

    # ======== TRICEPS ========
    add(ex("triceps_pushdown", "Triceps pushdown", "triceps", CB, ["triceps"], [], pushdown_steps(),
           mechanic="Isolation", reps="3 × 10-15"))
    add(ex("rope_pushdown", "Rope pushdown", "triceps", CB, ["triceps"], [], pushdown_steps(rope=True),
           mechanic="Isolation", reps="3 × 12-15"))
    def oh_ext(fa, seated_=False, props=(("dumbbell",),)):
        if seated_:
            return seated(180, 100, back_pad=True, ua=178, fa=fa, props=props)
        return up(ua=176, fa=fa, props=props)
    add(ex("overhead_db_extension", "Overhead dumbbell extension", "triceps", DB, ["triceps"], [], [
        ("Hold one dumbbell overhead with both hands, arms straight.", oh_ext(180, True)),
        ("Lower it behind your head, elbows pointing up and staying close.", oh_ext(-40, True)),
        ("Feel the stretch, then extend back up.", oh_ext(-125, True)),
    ], ["The overhead stretch hits the long head of the triceps."], mechanic="Isolation"))
    add(ex("skull_crusher", "Skull crusher (lying triceps extension)", "triceps", EZ, ["triceps"], [], [
        ("Lie on a bench, EZ bar over your forehead/eyes with straight arms.",
         lie(None, (("plate", "hand", 14),), ua=168, fa=170)),
        ("Bend only at the elbows, lowering the bar towards your forehead.",
         lie(None, (("plate", "hand", 14),), ua=168, fa=-110)),
        ("Stop just behind your head, then extend back up.", lie(None, (("plate", "hand", 14),), ua=168, fa=-55)),
    ], ["Upper arms stay still; go lighter than you think."], "Intermediate", mechanic="Isolation"))
    add(ex("close_grip_bench", "Close-grip bench press", "triceps", B, ["triceps"], ["chest", "front_delts"],
           bench_steps(caps=("Grip about shoulder-width, arms straight over your chest.",
                             "Lower to the lower chest with elbows close to your body.",
                             "Touch and press back up, focusing on the triceps.")), level="Intermediate"))
    def bdip(drop):
        hip = (96, 118 + drop)
        s = shoulder(hip, 180)
        return P(hip, 180, hand=(76, 124), abend=-1, ankle=(186, FOOT_Y), kbend=1,
                 props=(("bench", 30, 92, 128), ("grip", "hand")))
    add(ex("bench_dip", "Bench dip", "triceps", BW, ["triceps"], ["chest", "front_delts"], [
        ("Hands on a bench behind you, legs out in front, arms straight.", bdip(-14)),
        ("Bend the elbows to lower your hips straight down.", bdip(6)),
        ("Go to about 90° at the elbows, then press up.", bdip(22)),
    ], ["Bend your knees to make it easier."], reps="3 × 10-15"))
    add(ex("triceps_dip", "Dips (triceps)", "triceps", BW, ["triceps"], ["chest", "front_delts"], [
        ("Support yourself on parallel bars, body upright.",
         P((110, 96), 178, hand=(118, 112), th=2, sh=-70, abend=-1, floor=False, props=(("post", 118, 112), ("grip", "hand")))),
        ("Lower with your torso upright and elbows back.",
         P((108, 116), 176, hand=(118, 112), th=2, sh=-70, abend=-1, floor=False, props=(("post", 118, 112), ("grip", "hand")))),
        ("Go to about 90° at the elbows, then press up to lockout.",
         P((106, 132), 174, hand=(118, 112), th=2, sh=-70, abend=-1, floor=False, props=(("post", 118, 112), ("grip", "hand")))),
    ], level="Intermediate"))
    def kick(fa):
        hip = stand_hip(100, 20, -8)
        return P(hip, 100, ua=-82, fa=fa, ua2=8, fa2=8, th=20, sh=-8,
                 props=(("bench", 150, 230, 128), ("dumbbell",)))
    add(ex("db_kickback", "Dumbbell kickback", "triceps", DB, ["triceps"], [], [
        ("Hinge forward, upper arm parallel to the floor and tight to your side.", kick(0)),
        ("Straighten the elbow, moving only the forearm.", kick(-45)),
        ("Arm fully straight behind you, squeeze, then lower.", kick(-84)),
    ], mechanic="Isolation", reps="3 × 12-15"))
    oc = (("cable", (40, 150), "hand"),)
    add(ex("overhead_cable_extension", "Overhead cable extension", "triceps", CB, ["triceps"], [], [
        ("Face away from a low pulley, rope behind your head, staggered stance, lean forward.",
         up(torso=150, ua=150, fa=-80, props=oc)),
        ("Extend your arms forward and up.", up(torso=150, ua=150, fa=40, props=oc)),
        ("Lock out, squeeze, then let the rope back behind your head slowly.", up(torso=150, ua=150, fa=148, props=oc)),
    ], mechanic="Isolation"))
    add(ex("diamond_push_up", "Diamond push-up", "triceps", BW, ["triceps"], ["chest", "front_delts"], [
        ("Hands together under your chest, thumbs and index fingers forming a diamond.", plank_body(26)),
        ("Lower, keeping your elbows close to your body.", plank_body(14, hand_x=plank_body(26).hip[0] + 47)),
        ("Chest to hands, then push up.", plank_body(6, hand_x=plank_body(26).hip[0] + 47)),
    ], level="Intermediate", reps="3 × as many as possible"))

    # ======== FOREARMS ========
    def wcurl(ha, props=(("plate", "hand", 12),)):
        return seated(150, 96, ua=24, fa=96, ha=ha, props=props)
    add(ex("wrist_curl", "Wrist curl", "forearms", B, ["forearms"], [], [
        ("Sit, forearms on your thighs, palms up, wrists over your knees.", wcurl(60)),
        ("Let the bar roll down, opening the wrists.", wcurl(30)),
        ("Curl the wrists up as high as you can, then lower.", wcurl(150)),
    ], mechanic="Isolation", reps="3 × 15-20"))
    add(ex("reverse_wrist_curl", "Reverse wrist curl", "forearms", B, ["forearms"], [], [
        ("Forearms on your thighs, palms down.", wcurl(40)),
        ("Lift the back of your hands up.", wcurl(110)),
        ("Hold at the top, then lower slowly.", wcurl(140)),
    ], mechanic="Isolation", reps="3 × 15-20"))
    add(ex("reverse_curl", "Reverse curl", "forearms", EZ, ["forearms", "biceps"], [], curl_steps("plate", (
        "Hold the bar with an overhand grip (palms down).",
        "Curl up, keeping wrists straight and elbows still.",
        "Lower slowly.")), mechanic="Isolation"))
    walk = (("dumbbell",), ("dumbbell2",))
    add(ex("farmers_walk", "Farmer's walk", "forearms", DB, ["forearms", "traps"], ["abs", "glutes", "quads"], [
        ("Pick up heavy dumbbells, stand tall, shoulders back.", up(ua=4, fa=4, props=walk)),
        ("Walk with short, quick steps, keeping your body upright.",
         P((112, 100), 180, ua=4, fa=4, ankle=(132, FOOT_Y), ankle2=(94, FOOT_Y), foot2=60, props=walk)),
        ("Keep going for 20-40 m or 30-60 s, then set the weights down safely.",
         P((112, 100), 180, ua=4, fa=4, ankle=(96, FOOT_Y), ankle2=(132, FOOT_Y), foot=60, props=walk)),
    ], ["Builds a strong grip and core."], reps="3 × 30-60 s"))
    add(ex("dead_hang", "Dead hang", "forearms", BW, ["forearms"], ["lats"], [
        ("Grab the bar overhand, shoulder-width.", hang(22 + 66)),
        ("Hang with straight arms, shoulders slightly engaged.", hang(22 + 66)),
        ("Hold as long as you can (aim for 30-60 s).", hang(22 + 67)),
    ], mechanic="Isolation", reps="3 × max hold"))

    # ======== QUADS ========
    add(ex("back_squat", "Back squat", "quads", B, ["quads", "glutes"], ["hamstrings", "adductors", "lower_back", "abs"],
           squat_steps("back"), ["Bar on your upper back, not your neck.", "Drive the hips up and push the floor away.",
                                 "Heels stay down; knees may pass your toes."], "Intermediate", reps="4 × 5-8",
           aliases=("squat",)))
    add(ex("front_squat", "Front squat", "quads", B, ["quads"], ["glutes", "abs", "upper_back"], squat_steps("front"),
           ["Bar rests on your front shoulders, elbows high.", "Stays more upright than a back squat."], "Advanced",
           reps="4 × 5-8"))
    add(ex("goblet_squat", "Goblet squat", "quads", KB, ["quads", "glutes"], ["abs", "adductors"],
           squat_steps("goblet"), ["The best way to learn squatting - the weight in front keeps you upright."]))
    add(ex("bodyweight_squat", "Bodyweight squat", "quads", BW, ["quads", "glutes"], ["hamstrings"],
           squat_steps("bodyweight"), reps="3 × 15-20", aliases=("air squat",)))
    add(ex("smith_squat", "Smith machine squat", "quads", SM, ["quads", "glutes"], ["hamstrings"],
           squat_steps("smith"), ["The fixed path lets you focus on the legs."]))
    add(ex("jump_squat", "Jump squat", "quads", BW, ["quads", "glutes"], ["calves"], squat_steps("jump"),
           ["Land softly through your whole foot."], "Intermediate", reps="3 × 10"))
    def lpress(knee_bend):
        hip = (84, 140)
        tgt = (hip[0] + 58 + (1 - knee_bend) * 40, hip[1] - 50 - (1 - knee_bend) * 26)
        return P(hip, -126, hand=(hip[0] + 8, hip[1] + 16), abend=1, ankle=tgt, kbend=-1, foot=150,
                 props=(("pad_line", 96, 160, -126, 76, 10), ("bench", 64, 118, 160), ("sled", "ankle", 150)))
    add(ex("leg_press", "Leg press", "quads", MC, ["quads", "glutes"], ["hamstrings", "adductors"], [
        ("Back flat on the pad, feet shoulder-width on the platform, legs nearly straight.", lpress(0)),
        ("Lower the platform by bending the knees towards your chest.", lpress(0.55)),
        ("Go as deep as you can without your lower back lifting, then push back up.", lpress(1)),
    ], ["Don't lock your knees hard at the top."], reps="4 × 10-15"))
    def hack(th, sh, torso=192):
        hip = stand_hip(124, th, sh)
        return P(hip, torso, th=th, sh=sh, **rel(torso, -30, 150),
                 props=(("pad_line", hip[0] - 16, hip[1] + 6, torso, 66, 10),))
    add(ex("hack_squat", "Hack squat (machine)", "quads", MC, ["quads"], ["glutes"], [
        ("Back and shoulders against the pads, feet in the middle of the platform.", hack(0, 0)),
        ("Bend the knees and sink down, back stays on the pad.", hack(50, -22)),
        ("Go to thighs parallel or lower, then drive up.", hack(92, -36)),
    ], level="Intermediate"))
    def lext(sh):
        return P((96, SEAT_Y - 9), 176, th=92, sh=sh, foot=sh + 90, **rel(176, 12, 60),
              props=(("bench", 60, 140, SEAT_Y), ("pad_line", 80, SEAT_Y - 2, 176, 70), ("post", 132, SEAT_Y),
                     ("roller", "ankle", (6, -2))))
    add(ex("leg_extension", "Leg extension", "quads", MC, ["quads"], [], [
        ("Pad on your lower shins, knees in line with the machine's pivot.", lext(-4)),
        ("Straighten your legs.", lext(45)),
        ("Squeeze the quads at the top, then lower slowly.", lext(88)),
    ], mechanic="Isolation", reps="3 × 12-15"))
    db2 = (("dumbbell",), ("dumbbell2",))
    add(ex("lunge", "Dumbbell lunge", "quads", DB, ["quads", "glutes"], ["hamstrings", "adductors"], [
        ("Stand tall with dumbbells at your sides.", up(ua=3, fa=3, props=db2)),
        ("Take a long step forward and lower your back knee towards the floor.", lunge_pose(22, db2, ua=3, fa=3)),
        ("Front shin vertical-ish, back knee just above the floor. Push through the front heel to come back.",
         lunge_pose(42, db2, ua=3, fa=3)),
    ], ["Walking lunges: step through into the next rep instead of coming back."], aliases=("walking lunge",)))
    add(ex("bulgarian_split_squat", "Bulgarian split squat", "quads", DB, ["quads", "glutes"], ["adductors", "hamstrings"], [
        ("Rear foot on a bench behind you, front foot well forward.",
         lunge_pose(4, (("bench", 10, 70, 140),) + db2, rear_x=50, rear_y=133, foot2=-115, front_x=142, ua=3, fa=3)),
        ("Lower straight down onto the front leg.",
         lunge_pose(24, (("bench", 10, 70, 140),) + db2, rear_x=50, rear_y=133, foot2=-115, front_x=142, ua=3, fa=3)),
        ("Back knee near the floor, then drive up through the front heel.",
         lunge_pose(42, (("bench", 10, 70, 140),) + db2, rear_x=50, rear_y=133, foot2=-115, front_x=142, ua=3, fa=3)),
    ], ["Brutal but excellent; a slight forward lean works the glutes more."], "Intermediate"))
    def stepup(stage):
        box = ("box", 120, 186, 140)
        if stage == 0:
            return P((96, 98), 176, ankle=(148, 136), ankle2=(96, FOOT_Y), ua=3, fa=3, props=(box,) + db2)
        if stage == 1:
            return P((122, 78), 168, ankle=(148, 136), ankle2=(100, 172), foot2=40, ua=3, fa=3, props=(box,) + db2)
        return P((146, 47), 178, ankle=(148, 136), ankle2=(144, 120), kbend2=1, ua=3, fa=3, props=(box,) + db2)
    add(ex("step_up", "Step-up", "quads", DB, ["quads", "glutes"], ["hamstrings", "calves"], [
        ("One foot fully on a box or bench (knee-height or lower).", stepup(0)),
        ("Drive through the top foot to lift yourself up - don't push off the back foot.", stepup(1)),
        ("Stand tall on the box, then step down under control.", stepup(2)),
    ]))
    def wall(th):
        hip = stand_hip(140, th, 0)
        return P(hip, 180, th=th, sh=0, ua=4, fa=4, props=(("post", hip[0] - 16, 10),))
    add(ex("wall_sit", "Wall sit", "quads", BW, ["quads"], ["glutes"], [
        ("Back against a wall, feet about 50 cm in front.", wall(30)),
        ("Slide down the wall.", wall(60)),
        ("Hold with thighs parallel to the floor, knees over ankles.", wall(90)),
    ], mechanic="Isolation", reps="3 × 30-60 s"))

    # ======== HAMSTRINGS ========
    add(ex("romanian_deadlift", "Romanian deadlift", "hamstrings", B, ["hamstrings", "glutes"], ["lower_back", "forearms"], [
        ("Stand tall holding the bar at your thighs, knees soft.", up(th=4, sh=-2, torso=178, ua=3, fa=3, props=(("plate", "hand"),))),
        ("Push your hips back, sliding the bar down your thighs with a flat back.",
         up(th=20, sh=-2, torso=138, hand=(124, 126), props=(("plate", "hand"),))),
        ("Lower to mid-shin or until the hamstrings are stretched, then drive the hips forward.",
         up(th=30, sh=-2, torso=110, hand=(122, 150), props=(("plate", "hand"),))),
    ], ["It's a hip hinge, not a squat - the knees barely bend."], "Intermediate", aliases=("RDL",)))
    add(ex("single_leg_rdl", "Single-leg Romanian deadlift", "hamstrings", DB, ["hamstrings", "glutes"],
           ["lower_back", "abs"], [
        ("Stand on one leg holding a dumbbell, knee soft.",
         P(stand_hip(112, 4, -2), 178, th=4, sh=-2, th2=-8, sh2=-12, ua=3, fa=3, props=(("dumbbell",),))),
        ("Hinge forward while the free leg goes back in line with your body.",
         P(stand_hip(112, 12, -4), 135, th=12, sh=-4, th2=-50, sh2=-50, foot2=40, ua=2, fa=2, props=(("dumbbell",),))),
        ("Body and back leg form a T, then return to standing.",
         P(stand_hip(112, 16, -4), 98, th=16, sh=-4, th2=-84, sh2=-84, foot2=0, ua=0, fa=0, props=(("dumbbell",),))),
    ], ["Great for balance - start with bodyweight."], "Intermediate"))
    def lcurl(sh):
        hip = (114, BENCH_Y - 11)
        return Pose(hip=hip, torso=90, ua=150, fa=40, th=-90, sh=sh, foot=sh + 90,
                    props=(("bench", 10, 200, BENCH_Y), ("roller", "ankle", (0, -9))))
    add(ex("lying_leg_curl", "Lying leg curl", "hamstrings", MC, ["hamstrings"], ["calves"], [
        ("Lie face down, roller just above your heels, knees just off the bench.", lcurl(-92)),
        ("Curl your heels towards your glutes; hips stay down.", lcurl(-150)),
        ("Squeeze at the top, lower slowly.", lcurl(160)),
    ], mechanic="Isolation", reps="3 × 10-15"))
    def scurl(sh):
        return P((96, SEAT_Y - 9), 172, th=92, sh=sh, foot=sh + 90, **rel(172, 10, 60),
                 props=(("bench", 60, 140, SEAT_Y), ("pad_line", 80, SEAT_Y - 2, 172, 70), ("roller", "knee", (-6, -10)),
                        ("roller", "ankle", (-6, 2))))
    add(ex("seated_leg_curl", "Seated leg curl", "hamstrings", MC, ["hamstrings"], ["calves"], [
        ("Legs straight on the lower pad, thigh pad locked down.", scurl(80)),
        ("Pull the pad down and under you.", scurl(20)),
        ("Bend as far as you can, squeeze, return slowly.", scurl(-30)),
    ], mechanic="Isolation", reps="3 × 10-15"))
    add(ex("good_morning", "Good morning", "hamstrings", B, ["hamstrings", "lower_back"], ["glutes"], [
        ("Bar on your upper back like a squat, knees soft.",
         P(stand_hip(112, 4, -2), 180, th=4, sh=-2, hand=tpt(stand_hip(112, 4, -2), 180, 1.0, -13), props=(("plate", "hand"),))),
        ("Push the hips back and bow forward with a flat back.",
         P(stand_hip(112, 12, -4), 140, th=12, sh=-4, hand=tpt(stand_hip(112, 12, -4), 140, 1.0, -13), props=(("plate", "hand"),))),
        ("Stop when your torso is near parallel or you feel a strong stretch, then rise.",
         P(stand_hip(112, 18, -6), 104, th=18, sh=-6, hand=tpt(stand_hip(112, 18, -6), 104, 1.0, -13), props=(("plate", "hand"),))),
    ], ["Start very light."], "Advanced"))
    def nordic(torso):
        knee = (90, FOOT_Y - 2)
        d = _d(torso)
        hip = (knee[0] + LEN["th"] * d[0], knee[1] + LEN["th"] * d[1])
        return Pose(hip=hip, torso=torso, th=torso + 180, sh=-90, foot=-90, **rel(torso, 30, 150),
                    props=(("mat", 20, 222), ("roller", "ankle", (0, -9))))
    add(ex("nordic_curl", "Nordic hamstring curl", "hamstrings", BW, ["hamstrings"], ["glutes"], [
        ("Kneel with your heels anchored (partner or pad), body straight.", nordic(180)),
        ("Lean forward as slowly as you can, hips straight.", nordic(140)),
        ("Catch yourself with your hands, then pull/push back up.", nordic(105)),
    ], ["One of the best exercises for preventing hamstring injuries."], "Advanced", mechanic="Isolation",
        reps="3 × 4-8"))

    # ======== GLUTES ========
    def thrust(torso, bench=True):
        sh_pt = (80, 132) if bench else (66, FOOT_Y - 8)
        d = _d(torso)
        hip = (sh_pt[0] - LEN["torso"] * d[0], sh_pt[1] - LEN["torso"] * d[1])
        props = (("bench", 20, 86, 140),) if bench else (("mat", 20, 222),)
        return P(hip, torso, ankle=(hip[0] + 46 if bench else 160, FOOT_Y), kbend=1, ua=-60 if bench else 80,
                 fa=60 if bench else 80, props=props + ((("plate", "hip", 16),) if bench else ()))
    add(ex("hip_thrust", "Barbell hip thrust", "glutes", B, ["glutes"], ["hamstrings", "quads"], [
        ("Upper back on a bench, bar padded over your hips, feet flat.", thrust(-128)),
        ("Drive through your heels and push the hips up.", thrust(-108)),
        ("Body flat from knees to shoulders, chin tucked; squeeze the glutes, then lower.", thrust(-92)),
    ], ["Shins vertical at the top."], "Intermediate", reps="4 × 8-12"))
    add(ex("glute_bridge", "Glute bridge", "glutes", BW, ["glutes"], ["hamstrings"], [
        ("Lie on your back, knees bent, feet flat near your glutes.", thrust(-90, False)),
        ("Press through your heels and lift your hips.", thrust(-78, False)),
        ("Hips up to a straight line, squeeze 2 seconds, lower.", thrust(-68, False)),
    ], mechanic="Isolation", reps="3 × 15-20"))
    kb_c = (("cable", (190, 182), "ankle"),)
    def kickback(th):
        hip = stand_hip(104)
        s = shoulder(hip, 165)
        return P(hip, 165, th=th, sh=th - 8, foot=th + 80, th2=0, sh2=0, hand=(s[0] + 52, s[1] + 22), abend=1,
                 props=kb_c + (("post", s[0] + 58, s[1] + 18),))
    add(ex("cable_kickback", "Cable glute kickback", "glutes", CB, ["glutes"], ["hamstrings"], [
        ("Ankle strap on a low pulley; hold the machine and lean slightly forward.", kickback(4)),
        ("Kick the leg straight back, squeezing the glute.", kickback(-22)),
        ("Stop before your lower back arches, then return slowly.", kickback(-42)),
    ], mechanic="Isolation", reps="3 × 12-15"))
    abd = (("cable", (40, 182), "ankle2"),)
    add(ex("hip_abduction", "Hip abduction (cable / machine)", "glutes", CB, ["abductors", "glutes"], [], [
        ("Stand side-on to a low pulley, strap on the outer ankle.",
         F(th=0, sh=0, th2=-6, sh2=-6, ua=14, fa=14, props=abd)),
        ("Lift the leg out to the side.", F(th=0, sh=0, th2=18, sh2=18, ua=14, fa=14, props=abd)),
        ("Hold briefly at the top, lower slowly. (Seated machine: push the pads apart.)",
         F(th=0, sh=0, th2=34, sh2=34, ua=14, fa=14, props=abd)),
    ], mechanic="Isolation", reps="3 × 15-20"))
    add_c = (("cable", (220, 182), "ankle"),)
    add(ex("hip_adduction", "Hip adduction (cable / machine)", "glutes", CB, ["adductors"], [], [
        ("Strap on the inner ankle, leg out to the side.",
         F(th=30, sh=30, th2=0, sh2=0, ua=14, fa=14, props=add_c)),
        ("Pull the leg in towards and across the other.", F(th=10, sh=10, th2=0, sh2=0, ua=14, fa=14, props=add_c)),
        ("Cross slightly in front, then return slowly. (Seated machine: squeeze the pads together.)",
         F(th=-8, sh=-8, th2=0, sh2=0, ua=14, fa=14, props=add_c)),
    ], mechanic="Isolation", reps="3 × 15-20"))
    sumo = (("bar_front",),)
    add(ex("sumo_deadlift", "Sumo deadlift", "glutes", B, ["glutes", "quads", "adductors"], ["hamstrings", "lower_back", "traps"], [
        ("Wide stance, toes out, grip inside the knees, hips low.",
         F(hip=(120, 132), th=62, sh=-8, hand=(130, 178), props=sumo)),
        ("Push the knees out and stand up, bar close to the body.", F(hip=(120, 112), th=36, sh=-2, hand=(130, 160), props=sumo)),
        ("Lock out the hips and knees at the top, then lower the same way.",
         F(hip=(120, 98), th=18, sh=-2, hand=(130, 146), props=sumo)),
    ], level="Intermediate", reps="3 × 5-8"))
    def swing(torso, th, sh, hand):
        hip = stand_hip(112, th, sh)
        return P(hip, torso, th=th, sh=sh, hand=hand(hip, torso), props=(("kettlebell", "hand", (0.2, 0.9)),))
    add(ex("kettlebell_swing", "Kettlebell swing", "glutes", KB, ["glutes", "hamstrings"],
           ["lower_back", "abs", "front_delts", "forearms"], [
        ("Hike the bell back between your legs, hinged at the hips, back flat.",
         swing(118, 24, -10, lambda h, t: (h[0] + 24, h[1] + 30))),
        ("Snap the hips forward - the hips, not the arms, make the bell float.",
         swing(160, 8, -4, lambda h, t: (h[0] + 50, h[1] - 6))),
        ("Bell floats to chest height, body straight. Let it fall and hinge again.",
         swing(180, 0, 0, lambda h, t: (h[0] + 68, h[1] - 52))),
    ], ["Hinge, don't squat.", "Arms are just ropes."], "Intermediate", reps="3 × 15-20"))

    # ======== CALVES ========
    db_c = (("dumbbell",), ("dumbbell2",))
    add(ex("standing_calf_raise", "Standing calf raise", "calves", MC, ["calves"], [], [
        ("Balls of the feet on a step/plate, heels hanging off.", up(foot=112, ua=3, fa=3, props=db_c + (("plate_floor", 116, 150, 8),))),
        ("Rise up onto your toes as high as you can.", up(foot=70, ua=3, fa=3, props=db_c + (("plate_floor", 116, 150, 8),))),
        ("Pause 1-2 s at the top, then lower into a deep stretch.",
         up(foot=40, ua=3, fa=3, props=db_c + (("plate_floor", 116, 150, 8),))),
    ], mechanic="Isolation", reps="4 × 12-20"))
    def scalf(th):
        return P((96, SEAT_Y - 9), 180, th=th, sh=0, foot=90 - (th - 92) * 3.5, ua=30, fa=95,
                 props=(("bench", 60, 140, SEAT_Y), ("roller", "knee", (0, -9)), ("plate_floor", 126, 160, 8)))
    add(ex("seated_calf_raise", "Seated calf raise", "calves", MC, ["calves"], [], [
        ("Pad on your lower thighs, balls of the feet on the platform.", scalf(90)),
        ("Push up onto your toes.", scalf(96)),
        ("Squeeze at the top, then stretch at the bottom.", scalf(101)),
    ], ["Targets the soleus (lower calf) because the knees are bent."], mechanic="Isolation", reps="4 × 15-20"))
    add(ex("single_leg_calf_raise", "Single-leg calf raise", "calves", BW, ["calves"], [], [
        ("Stand on one foot on a step, hold something for balance.",
         up(foot=112, th2=30, sh2=-60, ua=60, fa=60, props=(("plate_floor", 116, 150, 8),))),
        ("Rise as high as you can.", up(foot=70, th2=30, sh2=-60, ua=60, fa=60, props=(("plate_floor", 116, 150, 8),))),
        ("Lower slowly below the step.", up(foot=40, th2=30, sh2=-60, ua=60, fa=60, props=(("plate_floor", 116, 150, 8),))),
    ], mechanic="Isolation", reps="3 × 12-20 per leg"))

    # ======== CORE ========
    def supine(torso, th=60, sh=None, arms="chest", hip_x=126, **kw):
        hip = (hip_x, FOOT_Y - 9)
        d = _d(torso)
        if arms == "chest":
            kw.update(hand=tpt(hip, torso, 0.82, 16), abend=1)
        elif arms == "head":
            kw.update(hand=tpt(hip, torso, 1.22, 6), abend=1)
        if sh is None:
            kw.update(ankle=(hip[0] + 64, FOOT_Y))
        else:
            kw.update(th=th, sh=sh)
        return P(hip, torso, props=(("mat", 20, 222),) + kw.pop("props", ()), **kw)
    add(ex("crunch", "Crunch", "core", BW, ["abs"], ["obliques"], [
        ("Lie on your back, knees bent, hands across your chest or by your temples.", supine(-90)),
        ("Curl your shoulders off the floor by shortening your abs.", supine(-108)),
        ("Lift until your shoulder blades are off, exhale, lower slowly.", supine(-122)),
    ], mechanic="Isolation", reps="3 × 15-20"))
    add(ex("sit_up", "Sit-up", "core", BW, ["abs", "hip_flexors"], ["obliques"], [
        ("Lie on your back, knees bent, feet anchored, arms crossed on your chest.", supine(-90)),
        ("Curl up, then keep sitting up.", supine(-135)),
        ("Sit all the way up, then lower under control.", supine(-172)),
    ], reps="3 × 12-20"))
    add(ex("plank", "Plank", "core", BW, ["abs"], ["obliques", "front_delts", "glutes"], [
        ("Forearms on the floor, elbows under your shoulders.", Pose(hip=(98, 168), torso=97, ua=4, fa=90, th=-72, sh=-90, foot=-90, props=(("mat", 20, 222),))),
        ("Lift your knees: body in a straight line from head to heels.", plank_body(10, arms="forearms",
                                                                                   props=(("mat", 20, 222),))),
        ("Hold - squeeze glutes and abs, don't let the hips sag.", plank_body(10, arms="forearms",
                                                                            props=(("mat", 20, 222),))),
    ], ["Better 3 × 30 s with perfect form than 2 minutes sagging."], mechanic="Isolation", reps="3 × 30-60 s"))
    def hlr(th, sh=None):
        return hang(2 + 66, bar=(118, 2), th=th, sh=th if sh is None else sh)
    add(ex("hanging_leg_raise", "Hanging leg raise", "core", BW, ["abs", "hip_flexors"], ["obliques", "forearms"], [
        ("Hang from a bar with straight arms, legs straight.", hlr(2)),
        ("Raise your legs (bent knees is easier).", hlr(50)),
        ("Lift to hip height or higher, curling the pelvis up; lower without swinging.", hlr(95)),
    ], ["Knee raises first if straight legs are too hard."], "Intermediate", reps="3 × 8-15",
        aliases=("knee raise",)))
    def llr(th):
        hip = (110, FOOT_Y - 9)
        return Pose(hip=hip, torso=-90, ua=-90 + 180, fa=90, th=th, sh=th, foot=th + 90, props=(("mat", 20, 222),))
    add(ex("lying_leg_raise", "Lying leg raise", "core", BW, ["abs", "hip_flexors"], [], [
        ("Lie on your back, legs straight, hands under your hips or at your sides.", llr(92)),
        ("Raise both legs together, keeping them straight.", llr(140)),
        ("Up to vertical, then lower slowly without letting the lower back arch.", llr(178)),
    ], reps="3 × 10-15"))
    def ccrunch(torso):
        knee = (100, FOOT_Y - 4)
        hip = (knee[0], knee[1] - LEN["th"])
        return P(hip, torso, hand=tpt(hip, torso, 1.18, 6), abend=1, th=0, sh=-90, foot=-90,
                 props=(("cable", (176, 14), "hand"), ("mat", 20, 222)))
    add(ex("cable_crunch", "Cable crunch", "core", CB, ["abs"], ["obliques"], [
        ("Kneel below a high pulley, rope held beside your head.", ccrunch(172)),
        ("Crunch down by rounding your spine - hips stay still.", ccrunch(130)),
        ("Elbows towards your thighs, squeeze the abs, return slowly.", ccrunch(95)),
    ], mechanic="Isolation", reps="3 × 12-15"))
    def wheel(th, torso, reach):
        knee = (60, FOOT_Y - 2)
        d = _d(th)
        hip = (knee[0] - LEN["th"] * d[0], knee[1] - LEN["th"] * d[1])
        s = shoulder(hip, torso)
        return P(hip, torso, hand=(s[0] + reach, FOOT_Y - 8), abend=-1, th=th, sh=-90, foot=-90,
                 props=(("wheel", "hand"), ("mat", 20, 222)))
    add(ex("ab_wheel", "Ab wheel rollout", "core", BW, ["abs"], ["lats", "obliques", "front_delts"], [
        ("Kneel with the wheel under your shoulders, arms straight.", wheel(0, 120, 4)),
        ("Roll forward slowly, keeping your back from sagging.", wheel(-32, 104, 26)),
        ("Go as far as you can control, then pull back with your abs.", wheel(-60, 96, 44)),
    ], ["Start with short ranges; it's very demanding."], "Advanced", reps="3 × 6-12"))
    def deadbug(phase):
        hip = (128, FOOT_Y - 9)
        if phase == 0:
            return Pose(hip=hip, torso=-90, ua=180, fa=180, th=180, sh=90, foot=180, props=(("mat", 20, 222),))
        if phase == 1:
            return Pose(hip=hip, torso=-90, ua=-130, fa=-130, ua2=180, fa2=180, th=180, sh=90, th2=130, sh2=110,
                        foot=180, props=(("mat", 20, 222),))
        return Pose(hip=hip, torso=-90, ua=-100, fa=-100, ua2=180, fa2=180, th=180, sh=90, th2=100, sh2=96,
                    foot=180, props=(("mat", 20, 222),))
    add(ex("dead_bug", "Dead bug", "core", BW, ["abs"], ["hip_flexors"], [
        ("On your back, arms straight up, knees bent 90° above your hips.", deadbug(0)),
        ("Slowly lower one arm overhead and the opposite leg towards the floor.", deadbug(1)),
        ("Go as low as you can with your lower back pressed down, return, switch sides.", deadbug(2)),
    ], ["Teaches you to keep the core braced while the limbs move."], mechanic="Isolation", reps="3 × 8-12 per side"))
    base = plank_body(26)
    def climber(dx):
        return P(base.hip, base.torso, hand=(shoulder(base.hip, base.torso)[0], FOOT_Y), abend=-1,
                 ankle=(base.hip[0] + dx, FOOT_Y - 8), kbend=1, th2=base.th, sh2=base.sh, foot=60, foot2=10)
    add(ex("mountain_climber", "Mountain climber", "core", BW, ["abs", "hip_flexors"], ["quads", "front_delts"], [
        ("Start in a high plank, hands under shoulders.", base),
        ("Drive one knee towards your chest.", climber(-10)),
        ("Switch legs quickly, keeping the hips low.", climber(18)),
    ], reps="3 × 30 s"))
    add(ex("bicycle_crunch", "Bicycle crunch", "core", BW, ["obliques", "abs"], ["hip_flexors"], [
        ("On your back, hands by your temples, shoulders lifted.", supine(-112, th=150, sh=60, arms="head")),
        ("Bring one knee in while rotating the opposite elbow towards it.", supine(-122, th=170, sh=80, th2=110, sh2=110, arms="head")),
        ("Switch sides in a slow pedalling motion.", supine(-122, th=110, sh=110, th2=170, sh2=80, arms="head")),
    ], mechanic="Isolation", reps="3 × 12-20 per side"))
    return E


EXERCISES: list[Exercise] = _build()
BY_KEY = {e.key: e for e in EXERCISES}


def by_group(group: str) -> list[Exercise]:
    return [e for e in EXERCISES if e.group == group]


def search(text: str = "", group: str | None = None, equipment: str | None = None) -> list[Exercise]:
    words = text.lower().split()
    out = []
    for e in EXERCISES:
        if group and e.group != group and not set(GROUP_MUSCLES.get(group, ())) & set(e.primary):
            continue
        if equipment and e.equipment != equipment:
            continue
        hay = " ".join((e.name, e.equipment, GROUPS[e.group], *e.aliases,
                        *(MUSCLES[m] for m in e.primary + e.secondary))).lower()
        if all(w in hay for w in words):
            out.append(e)
    return out


GROUP_MUSCLES: dict[str, tuple[str, ...]] = {
    "chest": ("chest",), "back": ("lats", "upper_back", "traps", "lower_back"),
    "shoulders": ("front_delts", "side_delts", "rear_delts"), "biceps": ("biceps",), "triceps": ("triceps",),
    "forearms": ("forearms",), "quads": ("quads",), "hamstrings": ("hamstrings",),
    "glutes": ("glutes", "abductors", "adductors"), "calves": ("calves",), "core": ("abs", "obliques", "hip_flexors"),
}


# ---- programs ---------------------------------------------------------------------------------
# Every program comes in three levels. A program is written once as day templates made of slots; the level
# decides which slots are used (min_level), easier/harder swaps (beginner= / advanced=) and the sets x reps
# from the slot's role. Names are generic (no trademarked program names).
LEVELS = ("Beginner", "Intermediate", "Advanced")


@dataclass(frozen=True)
class LevelGuide:
    who: str
    volume: str
    rest: str
    effort: str
    progress: str
    deload: str


LEVEL_GUIDE: dict[str, LevelGuide] = {
    "Beginner": LevelGuide(
        who="New to lifting, or back after a long break (less than about 6 months of steady training).",
        volume="Fewer exercises (4-6 per session), 2-3 sets each, moderate reps (8-15).",
        rest="1-2 minutes between sets.",
        effort="Finish every set with 2-3 good reps left in the tank. Perfect form beats heavy weight.",
        progress="Double progression: add reps until every set reaches the top of the range, then add the "
                 "smallest weight step and start again at the bottom. At first you can add weight almost every "
                 "week.",
        deload="Not needed at first. If a lift stalls three sessions in a row, take 10 % off and build back up."),
    "Intermediate": LevelGuide(
        who="6 months to 2 years of steady training; beginner gains have slowed down.",
        volume="5-7 exercises, 3-4 sets. Heavy main lifts (5-8 reps), lighter accessories (8-15 reps).",
        rest="2-3 minutes on the main lifts, 1-2 minutes on accessories.",
        effort="Main lifts 1-2 reps short of failure; the last set of an accessory can go close to failure.",
        progress="Add weight to the main lifts every 1-2 weeks, accessories with double progression. "
                 "Write every session down so you know what to beat.",
        deload="Every 6-8 weeks, or when you feel beaten up: one week at the same weights with half the sets."),
    "Advanced": LevelGuide(
        who="2+ years of serious training; progress now takes planned blocks of weeks, not sessions.",
        volume="6-8 exercises, 4-5 sets. Heavy main lifts (3-6 reps), plenty of accessory volume.",
        rest="3-4 minutes on heavy main lifts, 1.5-2 minutes on accessories.",
        effort="Main lifts at RPE 8-9 (1-2 reps left); take the last set of isolation work to failure.",
        progress="Plan 4-week blocks: build weight or reps for three weeks, then deload. Aim to beat the "
                 "previous block's numbers, not last week's.",
        deload="Every 4-6 weeks: half the sets at about 70 % of your working weights."),
}

ROLE_SETS = {  # role -> sets x reps per level ("core" keeps the exercise's own reps, only the sets change)
    "main": ("3 × 8-10", "4 × 5-8", "5 × 3-6"),
    "comp": ("3 × 10-12", "3 × 8-10", "4 × 6-10"),
    "acc": ("2 × 12-15", "3 × 10-15", "4 × 10-15"),
    "core": (2, 3, 3),
}


@dataclass(frozen=True)
class Day:
    name: str
    items: tuple[tuple[str, str], ...]   # (exercise key, sets x reps)
    why: str = ""                        # what the day trains and why it sits where it does


@dataclass(frozen=True)
class Slot:
    key: str
    role: str = "acc"                    # main | comp | acc | core
    min_level: int = 0                   # 0 = all levels, 1 = intermediate+, 2 = advanced only
    beginner: str | None = None          # easier swap for beginners
    advanced: str | None = None          # harder swap for advanced lifters
    sets: tuple[str, str, str] | None = None   # explicit sets x reps per level


@dataclass(frozen=True)
class DayPlan:
    name: str
    why: str
    slots: tuple[Slot, ...]


def S(key: str, role: str = "acc", min_level: int = 0, beginner: str | None = None, advanced: str | None = None,
      sets: tuple[str, str, str] | None = None) -> Slot:
    return Slot(key, role, min_level, beginner, advanced, sets)


@dataclass(frozen=True)
class Program:
    key: str
    name: str
    tagline: str
    best_for: str                        # recommended level
    equipment: str
    who: str
    why: str
    benefits: tuple[str, ...]
    plans: tuple[DayPlan, ...]
    schedule: tuple[int | None, ...] | dict[str, tuple[int | None, ...]]   # Mon..Sun -> day index / None
    main_sets: tuple[str, str, str] | None = None   # overrides ROLE_SETS["main"] (strength programs)
    notes: tuple[str, str, str] = ("", "", "")      # program-specific advice per level

    def schedule_for(self, level: str) -> tuple[int | None, ...]:
        if isinstance(self.schedule, dict):
            return self.schedule.get(level) or self.schedule["Intermediate"]
        return self.schedule

    def days_per_week(self, level: str) -> int:
        return sum(i is not None for i in self.schedule_for(level))

    @property
    def days_label(self) -> str:
        counts = sorted({self.days_per_week(lv) for lv in LEVELS})
        return f"{counts[0]} days" if len(counts) == 1 else f"{counts[0]}-{counts[-1]} days"

    @property
    def title(self) -> str:
        return f"{self.name} ({self.days_label})"

    def plan(self, level: str) -> tuple[tuple[Day, ...], tuple[int | None, ...]]:
        lv = LEVELS.index(level) if level in LEVELS else 0
        days = tuple(Day(dp.name, tuple(self._item(s, lv) for s in dp.slots if s.min_level <= lv), dp.why)
                     for dp in self.plans)
        return days, self.schedule_for(LEVELS[lv])

    def _item(self, s: Slot, lv: int) -> tuple[str, str]:
        key = (s.beginner if lv == 0 and s.beginner else s.advanced if lv == 2 and s.advanced else s.key)
        if s.sets:
            return key, s.sets[lv]
        if s.role == "core":
            reps = BY_KEY[key].reps
            rest = reps.split("×", 1)[1].strip() if "×" in reps else reps
            return key, f"{ROLE_SETS['core'][lv]} × {rest}"
        table = self.main_sets if s.role == "main" and self.main_sets else ROLE_SETS[s.role]
        return key, table[lv]


ALT = (0, None, 1, None, 0, None, None)        # Mon / Wed / Fri, alternating A-B
ABC = (0, None, 1, None, 2, None, None)

PROGRAMS: list[Program] = [
    Program(
        "full_body_2", "Full body - minimal", "Two sessions a week that still train everything.", "Beginner",
        "Gym", who="Busy people, beginners who want an easy start, or anyone combining lifting with a sport.",
        why="Two full-body sessions with 3 days between them is the minimum that reliably builds strength: each "
            "muscle gets trained twice a week, which research shows beats once a week for growth, and the long "
            "breaks mean you are always fresh.",
        benefits=("Only about 2 hours a week", "Lots of recovery - easy to combine with running, football, etc.",
                  "Hard to burn out on; perfect for building the habit"),
        plans=(
            DayPlan("Full body A", "Squat and bench press lead the session while you're fresh, a row balances "
                    "the pressing, then quick accessories.", (
                S("back_squat", "main", beginner="goblet_squat"), S("bench_press", "main", beginner="db_bench_press"),
                S("seated_cable_row", "comp", advanced="barbell_row"), S("romanian_deadlift", "comp", 1),
                S("lateral_raise"), S("db_curl", "acc", 1), S("triceps_pushdown", "acc", 2), S("plank", "core"))),
            DayPlan("Full body B", "The hinge (deadlift) and overhead press get top billing here, plus a "
                    "vertical pull - together with day A that covers every movement pattern.", (
                S("deadlift", "main", beginner="romanian_deadlift"), S("overhead_press", "comp", beginner="db_shoulder_press"),
                S("lat_pulldown", "comp", advanced="pull_up"), S("leg_press", "comp"), S("incline_db_press", "comp", 1),
                S("face_pull", "acc", 1), S("hammer_curl", "acc", 2), S("dead_bug", "core"))),
        ),
        schedule=(0, None, None, 1, None, None, None),
        notes=("Keep it simple: the same two workouts for months, adding weight slowly.",
               "Push the main lifts hard - with only two sessions, intensity matters most.",
               "Two days a week is maintenance-plus for you; good for busy periods or a sport's season.")),
    Program(
        "full_body", "Full body", "Every major muscle three times a week - the classic way to start.", "Beginner",
        "Gym", who="Beginners and returning lifters; also intermediates who like short, frequent sessions.",
        why="Training each muscle every 48 hours matches how fast a beginner recovers, so you practise the "
            "big lifts three times a week and get stronger fast. Rest days between sessions let muscles repair.",
        benefits=("Fastest way to learn the big lifts", "Missing a day hardly matters - everything gets trained "
                  "again in two days", "Great for fat loss: big lifts burn the most energy",
                  "45-60 minute sessions"),
        plans=(
            DayPlan("Full body A", "Squat, bench and row: the three biggest patterns (legs, push, pull) in one go.", (
                S("back_squat", "main", beginner="goblet_squat"), S("bench_press", "main"),
                S("barbell_row", "comp", beginner="seated_cable_row"), S("overhead_press", "comp", 1),
                S("db_curl"), S("triceps_pushdown", "acc", 2), S("plank", "core"))),
            DayPlan("Full body B", "Hinge and vertical pull day: deadlift for the whole back side of the body, "
                    "pulldowns for the lats, lunges for single-leg strength and balance.", (
                S("deadlift", "main", beginner="romanian_deadlift"), S("incline_db_press", "comp"),
                S("lat_pulldown", "comp", advanced="pull_up"), S("lunge", "comp", 1), S("lateral_raise"),
                S("triceps_pushdown", "acc", 1), S("face_pull", "acc", 2), S("dead_bug", "core"))),
            DayPlan("Full body C", "Variation day (intermediate+): different angles on the same muscles so "
                    "nothing stalls - front squat, dumbbell press, chin-ups, hip thrusts.", (
                S("front_squat", "main", beginner="goblet_squat"), S("db_bench_press", "comp"),
                S("chin_up", "comp", beginner="lat_pulldown"), S("hip_thrust", "comp"), S("arnold_press", "acc", 1),
                S("rope_pushdown", "acc", 1), S("incline_db_curl", "acc", 2),
                S("hanging_leg_raise", "core", beginner="lying_leg_raise"))),
        ),
        schedule={"Beginner": ALT, "Intermediate": ABC, "Advanced": ABC},
        notes=("Alternate A and B: week 1 is A-B-A, week 2 is B-A-B. Day C is for later levels.",
               "Rotate A, B, C so every session is a little different.",
               "Make A your heavy day (3-5 reps), B medium, C light and fast (8-12 reps).")),
    Program(
        "machines", "Beginner machines", "Safe, simple machine workouts for your first months in the gym.",
        "Beginner", "Gym machines",
        who="Complete beginners who feel unsure with free weights, people coming back from injury, older lifters.",
        why="Machines guide the movement, so you can push hard safely without a spotter while your muscles, "
            "tendons and coordination catch up. It's a great base before (or alongside) learning barbell lifts.",
        benefits=("Very low injury risk", "Easy to learn - seat settings are printed on most machines",
                  "Quick weight changes with the pin", "Joint-friendly volume for experienced lifters too"),
        plans=(
            DayPlan("Machines A", "Leg press, chest press and pulldown: the machine versions of squat, bench "
                    "and pull-up.", (
                S("leg_press", "main"), S("machine_chest_press", "main"), S("lat_pulldown", "comp"),
                S("machine_shoulder_press", "comp"), S("leg_extension"), S("seated_leg_curl", "acc", 1),
                S("cable_curl", "acc", 2), S("cable_crunch", "core"))),
            DayPlan("Machines B", "Hack squat and seated row lead; fly and leg curl isolate chest and hamstrings.", (
                S("hack_squat", "main", beginner="leg_press"), S("machine_row", "main"), S("pec_deck", "comp"),
                S("seated_leg_curl"), S("hip_abduction", "acc", 1), S("triceps_pushdown"),
                S("face_pull", "acc", 2), S("plank", "core"))),
        ),
        schedule=ALT,
        notes=("Ask staff to show you the seat settings once and write them down.",
               "Add a free-weight lift (goblet squat, dumbbell press) to each day as you get confident.",
               "Use machines for high-volume, joint-friendly work; go to failure safely on the last set.")),
    Program(
        "home", "Home - dumbbells & bodyweight", "No gym: a pair of adjustable dumbbells and a bench or "
        "sturdy chair.", "Beginner", "Dumbbells + bench",
        who="Anyone training at home or travelling.",
        why="Dumbbells train each side on its own, so weak sides catch up, and unilateral leg work (split "
            "squats, single-leg deadlifts) makes light weights hard enough to keep growing.",
        benefits=("No commute, no membership", "Fixes left/right imbalances", "Builds balance and core "
                  "stability", "Needs only about 2 m² of floor"),
        plans=(
            DayPlan("Home A", "Squat, push, row and press with dumbbells - full body in about 40 minutes.", (
                S("goblet_squat", "main"), S("push_up", "main", advanced="diamond_push_up"), S("db_row", "comp"),
                S("db_shoulder_press", "comp"), S("glute_bridge", advanced="hip_thrust"), S("db_curl", "acc", 1),
                S("db_kickback", "acc", 2), S("dead_bug", "core"))),
            DayPlan("Home B", "Single-leg day: split squats and single-leg deadlifts make light dumbbells heavy.", (
                S("bulgarian_split_squat", "main", beginner="lunge"), S("db_bench_press", "main"),
                S("single_leg_rdl", "comp"), S("lateral_raise"), S("hammer_curl"), S("bench_dip", "acc", 1),
                S("reverse_fly", "acc", 2), S("mountain_climber", "core"))),
        ),
        schedule=ALT,
        notes=("A chair against a wall works as a bench for split squats and dips.",
               "When you hit 15+ reps easily, slow the lowering to 3 seconds instead of buying heavier dumbbells.",
               "Use 1.5 reps and pauses at the hardest point to keep light weights challenging.")),
    Program(
        "calisthenics", "Bodyweight / calisthenics", "Your body is the gym - just a pull-up bar.", "Beginner",
        "Pull-up bar",
        who="People who like training outdoors or at home and want strength they can show off (pull-ups, "
            "dips, pistol-style legs).",
        why="Pushing and pulling your own body weight builds relative strength - strength for your size - and "
            "strong shoulders and core. Harder variations replace heavier weights.",
        benefits=("Free and can be done anywhere", "Great strength-to-weight ratio", "Strong core and grip",
                  "Easy on the joints when progressed slowly"),
        plans=(
            DayPlan("Bodyweight A", "Push-ups and pull-ups paired, then legs and core.", (
                S("push_up", "main", advanced="diamond_push_up"), S("pull_up", "main", beginner="inverted_row"),
                S("bodyweight_squat", "main", advanced="jump_squat"), S("glute_bridge", "comp"),
                S("bench_dip", "comp", 1, advanced="triceps_dip"), S("dead_hang", "core", 1), S("plank", "core"))),
            DayPlan("Bodyweight B", "Chin-ups, close push-ups and single-leg work; harder core.", (
                S("chin_up", "main", beginner="inverted_row"), S("diamond_push_up", "comp", beginner="push_up"),
                S("bulgarian_split_squat", "main", beginner="lunge"), S("single_leg_rdl", "comp", 1),
                S("nordic_curl", "comp", 2), S("wall_sit", "core"), S("superman", "core"),
                S("hanging_leg_raise", "core", 1))),
        ),
        schedule=ALT,
        notes=("Can't do a pull-up yet? Inverted rows now, slow 5-second negatives later.",
               "Add a backpack with books once you can do 15 clean reps.",
               "Use weighted vests or dipping belts, and slow tempos, to keep progressing.")),
    Program(
        "strength_5x5", "Strength 5×5", "Few lifts, heavy weights, steady weight increases.", "Beginner",
        "Barbell + rack",
        who="Anyone whose main goal is getting stronger on the big barbell lifts.",
        why="Sets of 5 are heavy enough to build maximal strength yet light enough to practise good technique. "
            "Squatting every session gives the biggest strength-building lift the most practice.",
        benefits=("Very simple to follow", "Fast strength gains", "Builds a solid base for any other program",
                  "Short sessions: 3 main lifts"),
        plans=(
            DayPlan("Strength A", "Squat, bench press, barbell row: legs, horizontal push and horizontal pull.", (
                S("back_squat", "main"), S("bench_press", "main"), S("barbell_row", "main"),
                S("chin_up", "acc", 1, sets=("", "3 × 6-10", "3 × 6-10")),
                S("triceps_dip", "acc", 2, sets=("", "", "3 × 8-12")), S("plank", "core"))),
            DayPlan("Strength B", "Squat again, overhead press and deadlifts. The deadlift is so taxing that "
                    "one hard set (a few heavy triples when advanced) is enough.", (
                S("back_squat", "main"), S("overhead_press", "main"),
                S("deadlift", "main", sets=("1 × 5", "1 × 5", "3 × 3")),
                S("pull_up", "acc", 1, beginner="lat_pulldown", sets=("", "3 × 6-10", "3 × 6-10")),
                S("hanging_leg_raise", "core", 2))),
        ),
        schedule=ALT, main_sets=("3 × 5", "5 × 5", "5 × 3-5"),
        notes=("Start light (an empty bar is fine) and add 2.5 kg every session (deadlift 5 kg).",
               "Add weight weekly instead of every session; use one heavy and one lighter (80 %) day.",
               "Heavy (3-5 reps) Monday, light (80 %) Wednesday, medium Friday - and run 4-week blocks.")),
    Program(
        "upper_lower", "Upper / lower", "Upper body one day, lower body the next - each twice a week.",
        "Intermediate", "Gym",
        who="Lifters past the beginner stage who can train 4 days a week.",
        why="Splitting the body in half allows more sets per muscle than full-body workouts while still hitting "
            "everything twice a week - the sweet spot for growth. Upper and lower days rest each other.",
        benefits=("More volume per muscle than full body", "Twice-a-week frequency for growth",
                  "Sessions stay under about 70 minutes", "Flexible: Mon/Tue/Thu/Fri or any 4 days"),
        plans=(
            DayPlan("Upper A", "Heavy horizontal push and pull (bench, row), then shoulders and arms.", (
                S("bench_press", "main"), S("barbell_row", "main", beginner="seated_cable_row"),
                S("overhead_press", "comp", beginner="db_shoulder_press"), S("lat_pulldown", "comp"),
                S("db_curl"), S("triceps_pushdown"), S("face_pull", "acc", 2))),
            DayPlan("Lower A", "Squat-focused: quads first, then hamstrings, calves and abs.", (
                S("back_squat", "main", beginner="goblet_squat"), S("romanian_deadlift", "comp"),
                S("leg_press", "comp"), S("seated_leg_curl"), S("standing_calf_raise"),
                S("hanging_leg_raise", "core", beginner="lying_leg_raise"))),
            DayPlan("Upper B", "Vertical push and pull (press and pull-ups) plus angles you skipped on day A.", (
                S("incline_db_press", "main"), S("pull_up", "main", beginner="lat_pulldown"),
                S("db_shoulder_press", "comp"), S("seated_cable_row", "comp"), S("lateral_raise"),
                S("incline_db_curl", "acc", 1), S("overhead_db_extension", "acc", 1))),
            DayPlan("Lower B", "Hinge-focused: deadlift and hip thrust for the back of the body, split squats "
                    "for each leg.", (
                S("deadlift", "main", beginner="romanian_deadlift", sets=("3 × 8", "3 × 5", "4 × 3-5")),
                S("bulgarian_split_squat", "comp", beginner="lunge"), S("hip_thrust", "comp"),
                S("leg_extension"), S("lying_leg_curl", "acc", 1), S("seated_calf_raise", "acc", 1),
                S("cable_crunch", "core"))),
        ),
        schedule=(0, 1, None, 2, 3, None, None),
        notes=("Use the lighter beginner swaps; 4 short sessions are easier to recover from than they look.",
               "Day A heavy, day B moderate - you train each pattern with two different rep ranges.",
               "Add a fifth day (upper or weak-point) only if recovery allows.")),
    Program(
        "power_size", "Power & size", "Two heavy strength days and two bodybuilding days each week.",
        "Intermediate", "Gym",
        who="Intermediate and advanced lifters who want to get both stronger and bigger.",
        why="Heavy low-rep days build maximal strength; moderate-rep 'size' days add the volume that drives "
            "muscle growth. Strength lets you use heavier weights for volume, volume builds muscle that lifts "
            "more - each half feeds the other.",
        benefits=("Strength and muscle in one plan", "Varied: no two days feel the same",
                  "Each muscle trained twice a week"),
        plans=(
            DayPlan("Upper power", "Heavy pressing and rowing in low reps.", (
                S("bench_press", "main"), S("barbell_row", "main"), S("overhead_press", "comp"),
                S("pull_up", "comp", beginner="lat_pulldown"), S("barbell_curl"), S("skull_crusher"))),
            DayPlan("Lower power", "Heavy squats and deadlifts - the strength foundation.", (
                S("back_squat", "main"), S("deadlift", "main", sets=("3 × 5", "3 × 3-5", "4 × 2-4")),
                S("leg_press", "comp"), S("lying_leg_curl"), S("standing_calf_raise"))),
            DayPlan("Upper size", "Moderate weights, higher reps, short rest - the 'pump' day for chest, back, "
                    "shoulders and arms.", (
                S("incline_db_press", "comp"), S("seated_cable_row", "comp"), S("db_shoulder_press", "comp"),
                S("lateral_raise"), S("cable_crossover"), S("incline_db_curl"), S("rope_pushdown"),
                S("reverse_fly", "acc", 2))),
            DayPlan("Lower size", "Front squats, split squats and machines for leg volume without the heavy "
                    "spinal load.", (
                S("front_squat", "comp", beginner="goblet_squat"), S("romanian_deadlift", "comp"),
                S("bulgarian_split_squat", "comp", beginner="lunge"), S("leg_extension"), S("seated_leg_curl"),
                S("seated_calf_raise"), S("cable_crunch", "core"))),
        ),
        schedule=(0, 1, None, 2, 3, None, None),
        main_sets=("3 × 5", "4 × 3-5", "5 × 3-5"),
        notes=("Best after a few months of a beginner plan; keep the power days at RPE 7.",
               "Power days: add weight every 1-2 weeks. Size days: double progression.",
               "Run 4-week blocks; on size days use drop sets on the last set of isolation exercises.")),
    Program(
        "ppl", "Push / pull / legs", "Pushing muscles, pulling muscles, legs - three to six days.",
        "Intermediate", "Gym",
        who="Lifters who enjoy training often; beginners can run it once a week (3 days).",
        why="Muscles that work together are trained together: chest, shoulders and triceps all push; back and "
            "biceps all pull. Each day tires one group fully while the others rest, so you can train many days "
            "in a row.",
        benefits=("Lots of focused volume per muscle", "Clear logic, easy to remember",
                  "Scales from 3 to 6 days a week", "Overlapping muscles never get trained two days in a row"),
        plans=(
            DayPlan("Push", "Chest, shoulders and triceps. Heaviest press first, isolation last.", (
                S("bench_press", "main"), S("overhead_press", "comp", beginner="db_shoulder_press"),
                S("incline_db_press", "comp"), S("lateral_raise"), S("triceps_pushdown"),
                S("overhead_db_extension", "acc", 1), S("cable_crossover", "acc", 2))),
            DayPlan("Pull", "Back and biceps, plus rear shoulders - balances all the pressing.", (
                S("deadlift", "main", 1, sets=("", "3 × 5", "3 × 3-5")),
                S("pull_up", "comp", beginner="lat_pulldown"), S("barbell_row", "comp", beginner="seated_cable_row"),
                S("face_pull"), S("barbell_curl"), S("hammer_curl", "acc", 1), S("barbell_shrug", "acc", 2))),
            DayPlan("Legs", "Quads, hamstrings, glutes and calves - the biggest muscles get a day of their own.", (
                S("back_squat", "main", beginner="goblet_squat"), S("romanian_deadlift", "comp"),
                S("leg_press", "comp"), S("lying_leg_curl"), S("leg_extension", "acc", 1),
                S("standing_calf_raise"), S("hanging_leg_raise", "core", 2))),
        ),
        schedule={"Beginner": (0, None, 1, None, 2, None, None), "Intermediate": (0, 1, 2, 0, 1, 2, None),
                  "Advanced": (0, 1, 2, 0, 1, 2, None)},
        notes=("Once through per week (Mon/Wed/Fri) - plenty for a beginner.",
               "Twice through per week. If six days is too much, run Push-Pull-Legs-rest on repeat.",
               "Make the second round lighter (8-12 reps) for an undulating heavy/light week.")),
    Program(
        "antagonist", "Chest-back / shoulders-arms / legs", "Opposing muscles paired in one session.",
        "Advanced", "Gym",
        who="Experienced lifters who want high volume and efficient sessions.",
        why="Pairing opposite muscles (chest with back, biceps with triceps) lets one side rest while the other "
            "works, so you can superset them and do more work in less time; many lifters are also slightly "
            "stronger on a press right after a pull.",
        benefits=("Very time-efficient with supersets", "Balanced front and back - good for posture",
                  "Huge pump on arm day"),
        plans=(
            DayPlan("Chest & back", "Superset each press with a pull: bench + pull-up, incline + row.", (
                S("bench_press", "main"), S("pull_up", "main", beginner="lat_pulldown"), S("incline_db_press", "comp"),
                S("barbell_row", "comp", beginner="seated_cable_row"), S("db_fly"),
                S("straight_arm_pulldown", "acc", 1), S("db_pullover", "acc", 2))),
            DayPlan("Shoulders & arms", "Overhead press, then biceps/triceps supersets.", (
                S("overhead_press", "main", beginner="db_shoulder_press"), S("lateral_raise"), S("reverse_fly"),
                S("close_grip_bench", "comp"), S("barbell_curl"), S("hammer_curl", "acc", 1),
                S("skull_crusher", "acc", 1), S("wrist_curl", "acc", 2))),
            DayPlan("Legs", "Squat, hinge, then isolation and abs.", (
                S("back_squat", "main", beginner="goblet_squat"), S("romanian_deadlift", "comp"),
                S("leg_press", "comp"), S("leg_extension"), S("lying_leg_curl"), S("standing_calf_raise"),
                S("ab_wheel", "core", beginner="plank"))),
        ),
        schedule={"Beginner": (0, None, 1, None, 2, None, None), "Intermediate": (0, 1, 2, None, 0, 1, None),
                  "Advanced": (0, 1, 2, 0, 1, 2, None)},
        notes=("Do the exercises one after another (no supersets) until form is solid.",
               "Superset the pairs with 60-90 s rest after each pair.",
               "Six days: first round heavy, second round higher reps with supersets.")),
    Program(
        "bro_split", "Body-part split", "One or two muscle groups per day, maximum volume for each.",
        "Intermediate", "Gym",
        who="Bodybuilding-minded lifters who like to focus on one area per session.",
        why="Training a muscle with lots of exercises from many angles once a week gives it a big growth "
            "stimulus, then a full week to recover. It works best when you can train 5 days consistently.",
        benefits=("Many exercise angles per muscle", "Each muscle fully rested for the next session",
                  "Lets you bring up a weak body part"),
        plans=(
            DayPlan("Chest", "Flat, incline and decline presses, then flys for the stretch.", (
                S("bench_press", "main"), S("incline_db_press", "comp"), S("decline_bench_press", "comp", 1),
                S("cable_crossover"), S("pec_deck", "acc", 2), S("chest_dip", "comp", 1, beginner="push_up"))),
            DayPlan("Back", "Width (pull-ups) and thickness (rows), plus traps.", (
                S("deadlift", "main", beginner="romanian_deadlift"), S("pull_up", "comp", beginner="lat_pulldown"),
                S("barbell_row", "comp"), S("seated_cable_row", "comp"), S("straight_arm_pulldown", "acc", 1),
                S("barbell_shrug", "acc", 1))),
            DayPlan("Shoulders", "Press for mass, raises for width, rear delts for balance.", (
                S("overhead_press", "main", beginner="db_shoulder_press"), S("arnold_press", "comp", 1),
                S("lateral_raise"), S("reverse_fly"), S("face_pull"), S("upright_row", "acc", 2))),
            DayPlan("Arms", "Biceps and triceps alternated, then forearms.", (
                S("barbell_curl", "comp"), S("close_grip_bench", "comp"), S("incline_db_curl"), S("skull_crusher"),
                S("hammer_curl", "acc", 1), S("rope_pushdown"), S("wrist_curl", "acc", 2))),
            DayPlan("Legs", "Quads, hamstrings, calves and abs.", (
                S("back_squat", "main", beginner="goblet_squat"), S("leg_press", "comp"), S("romanian_deadlift", "comp"),
                S("leg_extension"), S("lying_leg_curl"), S("standing_calf_raise"),
                S("hanging_leg_raise", "core", beginner="lying_leg_raise"))),
        ),
        schedule=(0, 1, 2, 3, 4, None, None),
        notes=("Not ideal for beginners - you'd learn the big lifts slowly. If you choose it, keep the volume low.",
               "Put your weakest body part on Monday when you're freshest.",
               "Rotate exercises every 4-6 weeks and use intensity techniques (drop sets, rest-pause).")),
    Program(
        "glutes_legs", "Glutes & legs focus", "Extra lower-body work, upper body kept strong.", "Beginner",
        "Gym",
        who="Anyone who wants stronger, bigger glutes and legs - very popular with women, also great for "
            "runners and team-sport athletes.",
        why="Glutes respond best to heavy hip extension (thrusts, deadlifts) plus lots of moderate-rep work. "
            "Three lower days attack them from different angles (hip thrust, squat, hinge) while one upper day "
            "keeps posture and the upper body strong.",
        benefits=("Shapes and strengthens glutes and legs", "Better posture and fewer knee and back niggles",
                  "Faster sprinting and jumping"),
        plans=(
            DayPlan("Glutes & hamstrings", "Hip thrust heavy first, then the hinge, then glute isolation.", (
                S("hip_thrust", "main", beginner="glute_bridge"), S("romanian_deadlift", "comp"),
                S("bulgarian_split_squat", "comp", beginner="lunge"), S("cable_kickback"), S("hip_abduction"),
                S("lying_leg_curl", "acc", 1))),
            DayPlan("Upper body", "One full upper session keeps the back, chest and shoulders strong.", (
                S("lat_pulldown", "comp", advanced="pull_up"), S("db_bench_press", "comp"),
                S("seated_cable_row", "comp"), S("db_shoulder_press", "comp"), S("lateral_raise", "acc", 1),
                S("face_pull", "acc", 1))),
            DayPlan("Quads & glutes", "Squat pattern day: squats, leg press and step-ups.", (
                S("back_squat", "main", beginner="goblet_squat"), S("leg_press", "comp"), S("step_up", "comp"),
                S("leg_extension"), S("standing_calf_raise", "acc", 1), S("dead_bug", "core"))),
            DayPlan("Glute pump", "Lighter, higher-rep glute work and a different hinge.", (
                S("sumo_deadlift", "main", beginner="glute_bridge"), S("hip_thrust", "comp"),
                S("single_leg_rdl", "comp"), S("cable_kickback"), S("hip_abduction"),
                S("hanging_leg_raise", "core", beginner="lying_leg_raise"))),
        ),
        schedule={"Beginner": (0, None, 1, None, 2, None, None), "Intermediate": (0, 1, None, 2, None, 3, None),
                  "Advanced": (0, 1, None, 2, None, 3, None)},
        notes=("Three days: glutes, upper, legs. Squeeze 1 s at the top of every thrust and bridge.",
               "Four days. Push hip thrusts heavy - they are the main lift of this program.",
               "Add pauses and 1.5 reps to thrusts; consider a second upper day if posture or upper strength lag.")),
]
PROGRAM_BY_KEY = {p.key: p for p in PROGRAMS}


def focus_day(group: str, n: int = 6) -> Day:
    """A single-muscle-group workout: compound lifts first, then isolation, 3-4 sets each."""
    exs = sorted(search(group=group), key=lambda e: (e.group != group, e.mechanic != "Compound",
                                                     e.level == "Advanced"))
    return Day(f"{GROUPS[group]} focus", tuple((e.key, e.reps) for e in exs[:n]))
