"""MPFB human + posing in 3D for the exercise pictures (runs inside Blender).

Coordinates in the exercise specs ("ex" frame): x = forward (the way the person faces when standing),
y = the person's left, z = up, metres, origin on the floor under the hips. Blender world = (y, -x, z), i.e. the
MPFB rest pose (facing -Y, left = +X).

A pose = pelvis position + orientation (pitch forward / roll sideways / yaw), spine and neck flexion, shoulder
girdle (elevation / protraction), and for every limb a target: the grip point (arms) or ankle (legs), the
direction the elbow / knee points, and the palm / foot orientation. Limbs are solved with analytic two-bone IK
in the bend plane given by the pole, so elbows and knees only ever bend the anatomical way; the grip is then
corrected until the closed hand sits on the target (bar, handle) within a few millimetres.
"""
from __future__ import annotations

import math

import bpy
from mathutils import Matrix, Quaternion, Vector

from bl_ext.blender_org.mpfb.services.humanservice import HumanService


# ---- frames ------------------------------------------------------------------------------------------
def bl(p) -> Vector:
    """ex -> Blender world."""
    return Vector((p[1], -p[0], p[2]))


def ex(v: Vector) -> tuple[float, float, float]:
    return (-v.y, v.x, v.z)


def frame(y: Vector, ref: Vector) -> Matrix:
    """Orthonormal 3x3 with Y = y and X = ref made orthogonal to y."""
    y = y.normalized()
    x = ref - y * ref.dot(y)
    if x.length < 1e-6:
        x = Vector((1, 0, 0)) - y * y.x
        if x.length < 1e-6:
            x = Vector((0, 0, 1)) - y * y.z
    x.normalize()
    z = x.cross(y)
    return Matrix((x, y, z)).transposed()


def rot_about(axis: Vector, deg: float) -> Matrix:
    return Matrix.Rotation(math.radians(deg), 3, axis.normalized())


# ---- human -------------------------------------------------------------------------------------------
MACRO = {"gender": 1.0, "age": 0.5, "muscle": 1.0, "weight": 0.55, "proportions": 0.85, "height": 0.5,
         "cupsize": 0.5, "firmness": 0.5, "race": {"asian": 0.33, "caucasian": 0.34, "african": 0.33}}


def build_human(body_material):
    human = HumanService.create_human(macro_detail_dict=MACRO)
    rig = HumanService.add_builtin_rig(human, "default")
    human.data.materials.clear()
    human.data.materials.append(body_material)
    for p in human.data.polygons:
        p.use_smooth = True
    sub = human.modifiers.new("smooth", "SUBSURF")
    sub.levels = sub.render_levels = 1
    rig.rotation_mode = "QUATERNION"
    return human, rig


class Body:
    """Rest measurements + posing for one MPFB rig."""

    def __init__(self, human, rig):
        self.human, self.rig = human, rig
        B = rig.data.bones
        self.rest = {b.name: (b.head_local.copy(), b.tail_local.copy(), b.matrix_local.to_3x3().copy()) for b in B}
        self.pivot = (self.h0("upperleg01.L") + self.h0("upperleg01.R")) / 2
        self.limb = {}
        for s in ("L", "R"):
            S0, E0, W0 = self.h0(f"upperarm01.{s}"), self.h0(f"lowerarm01.{s}"), self.h0(f"wrist.{s}")
            self.limb["arm" + s] = (S0, E0, W0)
            H0, K0, A0 = self.h0(f"upperleg01.{s}"), self.h0(f"lowerleg01.{s}"), self.h0(f"foot.{s}")
            self.limb["leg" + s] = (H0, K0, A0)
        self.L1 = (self.limb["armL"][1] - self.limb["armL"][0]).length
        self.L2 = (self.limb["armL"][2] - self.limb["armL"][1]).length
        self.T1 = (self.limb["legL"][1] - self.limb["legL"][0]).length
        self.T2 = (self.limb["legL"][2] - self.limb["legL"][1]).length
        self.fingers = [b.name for b in B if b.name.startswith("finger")]
        self._calibrate_hands()
        self.warnings: list[str] = []

    # rest helpers
    def h0(self, n):
        return self.rest[n][0]

    def t0(self, n):
        return self.rest[n][1]

    def r0(self, n):
        return self.rest[n][2]

    def _calibrate_hands(self):
        """Palm normal (in the wrist's rest frame), finger flex signs and the grip point offset."""
        self.palm_local, self.grip_local, self.flat_local, self.flex_sign = {}, {}, {}, {}
        for s in ("L", "R"):
            d1 = (self.t0(f"finger3-1.{s}") - self.h0(f"finger3-1.{s}")).normalized()
            d3 = (self.t0(f"finger3-3.{s}") - self.h0(f"finger3-3.{s}")).normalized()
            mc = (self.t0(f"metacarpal2.{s}") - self.h0(f"metacarpal2.{s}")).normalized()
            curl = d3 - d1
            palm = (curl - mc * curl.dot(mc))
            # the palm faces away from the back of the hand: check against the thumb side as a tie-breaker
            palm.normalize()
            rw = self.r0(f"wrist.{s}")
            self.palm_local[s] = rw.transposed() @ palm
            knuck = sum((self.h0(f"finger{k}-1.{s}") for k in (2, 3, 4, 5)), Vector()) / 4
            base = sum((self.h0(f"metacarpal{k}.{s}") for k in (1, 2, 3, 4)), Vector()) / 4
            wrist = self.h0(f"wrist.{s}")
            centre = base * 0.35 + knuck * 0.65
            self.grip_local[s] = rw.transposed() @ (centre + palm * 0.026 - wrist)
            self.flat_local[s] = rw.transposed() @ (base * 0.5 + knuck * 0.5 - palm * 0.012 - wrist)
            for n in self.fingers:
                if n.endswith("." + s):
                    z = self.r0(n) @ Vector((0, 0, 1))
                    self.flex_sign[n] = 1.0 if z.dot(palm) >= 0 else -1.0

    # posed helpers (world)
    @property
    def mw(self) -> Matrix:
        return self.rig.matrix_world

    def head(self, n) -> Vector:
        return self.mw @ self.rig.pose.bones[n].head

    def tail(self, n) -> Vector:
        return self.mw @ self.rig.pose.bones[n].tail

    def rot(self, n) -> Matrix:
        return self.mw.to_3x3() @ self.rig.pose.bones[n].matrix.to_3x3()

    def rest_world(self, n) -> Matrix:
        return self.mw.to_3x3() @ self.r0(n)

    def set_rot(self, n, R: Matrix):
        pb = self.rig.pose.bones[n]
        R_arm = self.mw.to_3x3().inverted() @ R
        pb.matrix = Matrix.Translation(pb.matrix.translation) @ R_arm.to_4x4()
        bpy.context.view_layer.update()

    # ---- whole pose ------------------------------------------------------------------------------------
    def reset(self):
        for pb in self.rig.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
            pb.rotation_mode = "QUATERNION"
        self.rig.location = (0, 0, 0)
        self.rig.rotation_quaternion = (1, 0, 0, 0)
        bpy.context.view_layer.update()
        self.warnings = []

    def place(self, pelvis, pitch=0.0, roll=0.0, yaw=0.0):
        """Hip-joint centre at `pelvis` (ex), leaning forward by pitch (deg), sideways by roll (+ = towards
        the left side down), turned left by yaw."""
        R = (Matrix.Rotation(math.radians(yaw), 3, "Z") @ Matrix.Rotation(math.radians(pitch), 3, "X")
             @ Matrix.Rotation(math.radians(-roll), 3, "Y"))
        M = Matrix.Translation(bl(pelvis)) @ R.to_4x4() @ Matrix.Translation(-self.pivot)
        self.rig.matrix_world = M
        bpy.context.view_layer.update()

    def local_rot(self, n, axis: str, deg: float):
        pb = self.rig.pose.bones[n]
        q = Quaternion(Vector({"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[axis]), math.radians(deg))
        pb.rotation_quaternion = q @ pb.rotation_quaternion

    def spine(self, lumbar=0.0, thoracic=0.0, side=0.0, twist=0.0):
        for n, w in (("spine05", .25), ("spine04", .25), ("spine03", .5)):
            self.local_rot(n, "X", lumbar * w)
            self.local_rot(n, "Z", side * w * 0.5)
            self.local_rot(n, "Y", twist * w * 0.4)
        for n, w in (("spine02", .5), ("spine01", .5)):
            self.local_rot(n, "X", thoracic * w)
            self.local_rot(n, "Z", side * w * 0.5)
            self.local_rot(n, "Y", twist * w * 0.6)
        bpy.context.view_layer.update()

    def neck(self, flex=0.0, head=0.0, turn=0.0):
        for n in ("neck01", "neck02", "neck03"):
            self.local_rot(n, "X", flex / 3)
            self.local_rot(n, "Y", turn / 4)
        self.local_rot("head", "X", head)
        self.local_rot("head", "Y", turn / 4)
        bpy.context.view_layer.update()

    def girdle(self, side: str, elevate=0.0, protract=0.0):
        """Shoulder girdle: raise (shrug, + deg) and bring forward (protract, +) or pull back (retract, -)."""
        if not elevate and not protract:
            return
        n = f"clavicle.{side}"
        lm = self.landmarks()
        up, fwd = lm["_up"], lm["_fwd"]
        d0 = self.tail(n) - self.head(n)
        best, score = None, -1e9
        for se in (1, -1):
            for sp in (1, -1):
                Rm = rot_about(fwd, elevate * se) @ rot_about(up, protract * sp)
                d = Rm @ d0 - d0
                sc = d.dot(up) * (1 if elevate >= 0 else -1) * (elevate != 0) +                     d.dot(fwd) * (1 if protract >= 0 else -1) * (protract != 0)
                if sc > score:
                    best, score = Rm, sc
        self.set_rot(n, best @ self.rot(n))

    # ---- limbs ------------------------------------------------------------------------------------------
    def _two_bone(self, S: Vector, T: Vector, L1: float, L2: float, pole: Vector, what: str):
        d = T - S
        dist = d.length
        lo, hi = abs(L1 - L2) + 1e-4, (L1 + L2) * 0.9995
        if dist > hi + 0.01:
            self.warnings.append(f"{what}: target {dist - hi:.3f} m out of reach")
        dist = min(max(dist, lo), hi)
        u = d.normalized()
        a = (L1 * L1 - L2 * L2 + dist * dist) / (2 * dist)
        h = math.sqrt(max(0.0, L1 * L1 - a * a))
        v = pole - u * pole.dot(u)
        if v.length < 1e-6:
            v = Vector((0, 0, 1)) - u * u.z
        v.normalize()
        E = S + u * a + v * h
        Tn = S + u * dist
        return E, Tn, v

    def _segment_delta(self, Y0: Vector, n0: Vector, Y1: Vector, n1: Vector) -> Matrix:
        return frame(Y1, n1) @ frame(Y0, n0).transposed()

    def leg(self, s: str, ankle, knee=(1, 0, 0), foot="floor", toe=None, ankle_deg=0.0):
        """ankle = ex position of the ankle joint; knee = direction the knee points (ex);
        foot: 'floor' (sole flat on the floor, toes along `toe`), 'free' (relative to the shin, ankle_deg =
        plantar-flexion from rest), or 'sole' with toe + sole-normal given as (toe, normal)."""
        H0, K0, A0 = self.limb["leg" + s]
        R0 = self.mw.to_3x3()
        S = self.head(f"upperleg01.{s}")
        E, T, v = self._two_bone(S, bl(ankle), self.T1, self.T2, bl(knee), f"leg {s}")
        Yu0, Yf0 = R0 @ (K0 - H0).normalized(), R0 @ (A0 - K0).normalized()
        n0 = Yu0.cross(Yf0)
        Yu1, Yf1 = (E - S).normalized(), (T - E).normalized()
        n1 = Yu1.cross(-v)
        Du = self._segment_delta(Yu0, n0, Yu1, n1)
        Df = self._segment_delta(Yf0, n0, Yf1, n1)
        for b in ("upperleg01", "upperleg02"):
            self.set_rot(f"{b}.{s}", Du @ self.rest_world(f"{b}.{s}"))
        for b in ("lowerleg01", "lowerleg02"):
            self.set_rot(f"{b}.{s}", Df @ self.rest_world(f"{b}.{s}"))
        fb = f"foot.{s}"
        rest_foot = Df @ self.rest_world(fb)
        if foot == "free":
            self.set_rot(fb, rot_about(n1, -ankle_deg) @ rest_foot)
        else:
            if foot == "floor":
                tdir = bl(toe) if toe is not None else Yu1.cross(n1) * 0 + bl((1, 0, 0))
                tdir = Vector((tdir.x, tdir.y, 0)).normalized()
                normal = Vector((0, 0, 1))
            else:
                tdir, normal = bl(foot[0]).normalized(), bl(foot[1]).normalized()
            Y0f = (self.rest_world(fb) @ Vector((0, 1, 0)))
            up0 = R0 @ Vector((0, 0, 1))
            # rest foot: its own direction (30 deg down to the ball) with the floor normal as reference
            F0 = frame(Y0f, up0.cross(Y0f))
            pitch = math.asin(max(-1, min(1, (self.r0(fb) @ Vector((0, 1, 0))).z)))   # rest slope (negative)
            side = tdir.cross(normal).normalized()
            Y1f = (tdir * math.cos(pitch) + normal * math.sin(pitch)).normalized()
            F1 = frame(Y1f, normal.cross(Y1f))
            self.set_rot(fb, F1 @ F0.transposed() @ self.rest_world(fb))
            _ = side

    def arm(self, s: str, grip=None, elbow=(-1, 0, 0), palm=(0, 0, -1), hand="grip", fingers_dir=None,
            wrist_flex=0.0, iterations=4, at="grip"):
        """grip = ex point the closed hand holds (bar / handle centre) or, for hand='flat', the point under
        the palm; elbow = direction the elbow points; palm = direction the palm faces (ex).
        hand: 'grip' | 'flat' (palm on a surface, fingers along fingers_dir) | 'open' | 'fist' | 'relaxed'."""
        S0, E0, W0 = self.limb["arm" + s]
        R0 = self.mw.to_3x3()
        S = self.head(f"upperarm01.{s}")
        target = bl(grip)
        pole, pd = bl(elbow), bl(palm).normalized()
        Yu0, Yf0 = R0 @ (E0 - S0).normalized(), R0 @ (W0 - E0).normalized()
        n0 = Yu0.cross(Yf0)
        local = self.flat_local[s] if hand == "flat" else self.grip_local[s] if hand in ("grip", "fist") else None
        if at == "wrist":
            local = None
        wt = target.copy()
        if local is not None:
            wt = target - self.rest_world(f"wrist.{s}") @ local      # first guess
        for it in range(iterations):
            for b in ("upperarm01", "upperarm02", "lowerarm01", "lowerarm02", "wrist"):
                self.rig.pose.bones[f"{b}.{s}"].matrix_basis = Matrix.Identity(4)
            bpy.context.view_layer.update()
            E, T, v = self._two_bone(S, wt, self.L1, self.L2, pole, f"arm {s}")
            Yu1, Yf1 = (E - S).normalized(), (T - E).normalized()
            n1 = Yu1.cross(-v)
            if Yu1.cross(Yf1).length > 0.05:
                n1 = Yu1.cross(Yf1)
            Du = self._segment_delta(Yu0, n0, Yu1, n1)
            Df = self._segment_delta(Yf0, n0, Yf1, n1)
            for b in ("upperarm01", "upperarm02"):
                self.set_rot(f"{b}.{s}", Du @ self.rest_world(f"{b}.{s}"))
            self.set_rot(f"lowerarm01.{s}", Df @ self.rest_world(f"lowerarm01.{s}"))
            wrist0 = Df @ self.rest_world(f"wrist.{s}")
            pn = wrist0 @ self.palm_local[s]
            a = Yf1
            p1, p2 = pn - a * pn.dot(a), pd - a * pd.dot(a)
            ang = 0.0
            if p1.length > 1e-4 and p2.length > 1e-4:
                ang = math.degrees(math.atan2(p1.cross(p2).dot(a), p1.dot(p2)))
            if abs(ang) > 115:
                self.warnings.append(f"arm {s}: forearm twist {ang:.0f} deg")
                ang = max(-115.0, min(115.0, ang))
            self.set_rot(f"lowerarm02.{s}", rot_about(a, ang / 2) @ Df @ self.rest_world(f"lowerarm02.{s}"))
            W = rot_about(a, ang) @ wrist0
            if hand == "flat" and fingers_dir is not None:
                fd = bl(fingers_dir).normalized()
                # map (hand direction, palm normal) of the rest-hand onto (fingers_dir, palm)
                Yh = W @ Vector((0, 1, 0))
                F0 = frame(Yh, W @ self.palm_local[s])
                F1 = frame(fd, pd)
                W = F1 @ F0.transposed() @ W
            elif wrist_flex:
                hinge = (W @ self.palm_local[s]).cross(W @ Vector((0, 1, 0)))
                W = rot_about(hinge, wrist_flex) @ W
            self.set_rot(f"wrist.{s}", W)
            if local is None:
                break
            got = self.mw @ (self.rig.pose.bones[f"wrist.{s}"].matrix @ local)
            err = target - got
            if err.length < 0.002:
                break
            wt = wt + err
            reach = (self.L1 + self.L2) * 0.999
            if (wt - S).length > reach:                       # closest reachable point, keep correcting
                wt = S + (wt - S).normalized() * reach
        if local is not None:
            got = self.mw @ (self.rig.pose.bones[f"wrist.{s}"].matrix @ local)
            if (target - got).length > 0.02:
                self.warnings.append(f"arm {s}: hand {100 * (target - got).length:.1f} cm from the grip")
        self.hand_shape(s, hand)

    def hand_shape(self, s: str, hand: str):
        curls = {"grip": (52, 72, 48, 30, 40), "fist": (80, 95, 70, 40, 50), "open": (0, 0, 0, 0, 0),
                 "flat": (-4, -4, 0, 0, 0), "relaxed": (18, 25, 18, 8, 10)}[hand]
        f1, f2, f3, t1, t2 = curls
        for n in self.fingers:
            if not n.endswith("." + s):
                continue
            k = n[len("finger"):].split(".")[0]          # e.g. 3-2
            finger, joint = k.split("-")
            if finger == "1":
                ang = (0, t1, t2)[int(joint) - 1] if joint != "1" else t1 * 0.5
            else:
                ang = (f1, f2, f3)[int(joint) - 1]
            pb = self.rig.pose.bones[n]
            pb.rotation_quaternion = Quaternion((1, 0, 0), math.radians(ang * self.flex_sign[n]))
        bpy.context.view_layer.update()

    # ---- results ------------------------------------------------------------------------------------------
    def grip_point(self, s: str) -> Vector:
        return self.mw @ (self.rig.pose.bones[f"wrist.{s}"].matrix @ self.grip_local[s])

    def hand_axes(self, s: str):
        """(fingers direction, palm normal, handle axis) of a posed hand, world."""
        W = self.rot(f"wrist.{s}")
        fd = (W @ Vector((0, 1, 0))).normalized()
        pn = (W @ self.palm_local[s]).normalized()
        return fd, pn, fd.cross(pn).normalized()

    def landmarks(self) -> dict[str, Vector]:
        lm = {}
        for s in ("L", "R"):
            lm["shoulder" + s] = self.head(f"upperarm01.{s}")
            lm["hip" + s] = self.head(f"upperleg01.{s}")
            lm["knee" + s] = self.head(f"lowerleg01.{s}")
            lm["ankle" + s] = self.head(f"foot.{s}")
        lm["neck"] = self.head("neck01")
        lm["head"] = (self.head("head") + self.tail("head")) / 2
        lm["chest"] = (self.head("spine01") + self.head("neck01")) / 2
        lm["pelvis"] = (lm["hipL"] + lm["hipR"]) / 2
        # torso axes from the skeleton: up = hips -> neck, forward = across the shoulders x up
        up = (lm["neck"] - lm["pelvis"]).normalized()
        lat = (lm["shoulderL"] - lm["shoulderR"]).normalized()
        lm["_up"] = up
        lm["_fwd"] = lat.cross(up).normalized()
        return lm
