"""Render the exercise pictures: a posed 3D human + 3D equipment, toon-shaded with Freestyle outlines.

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --python tools/blender/render_exercises.py -- [filters] [--k 4]

then  .venv/Scripts/python tools/blender/shrink.py  (2x canvas palette PNGs, what the app ships).

Poses + equipment per exercise step live in exercises3d.py (see rig3d.py for the coordinate frame). Each
exercise is framed once for all its steps (same camera, same scale), so the movement reads from step to step.
Writes assets/exercises3d/<key>_<step>.png (RGBA, the app puts it on white) and prints posing warnings
(unreachable targets, hands off the grip) - those must be fixed in the specs, not ignored.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import rig3d  # noqa: E402
import equipment3d as E  # noqa: E402
import muscles3d  # noqa: E402
from rig3d import bl, ex  # noqa: E402

from calorie_app import figure, lifting  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
K = int(ARGS[ARGS.index("--k") + 1]) if "--k" in ARGS else 4
EXACT = "--exact" in ARGS
FILTER = [a for a in ARGS if not a.startswith("--") and not a.isdigit()]
OUT = Path(ARGS[ARGS.index("--out") + 1]) if "--out" in ARGS else ROOT / "assets" / "exercises3d"
OUT.mkdir(parents=True, exist_ok=True)

import exercises3d  # noqa: E402  (after the path setup)


# ---- materials ---------------------------------------------------------------------------------------
def srgb(h):
    def lin(c):
        c = int(c, 16) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (lin(h[1:3]), lin(h[3:5]), lin(h[5:7]), 1.0)


SHADE = 0.86          # brightness of the shaded side (two-tone toon shading)


def toon(name, base_socket_builder, shade=SHADE):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (shade, shade, shade * 1.01, 1)
    ramp.color_ramp.elements[1].position = 0.16
    ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(diff.outputs[0], s2r.inputs[0])
    nt.links.new(s2r.outputs[0], ramp.inputs[0])
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs["Factor"].default_value = 1.0
    base = base_socket_builder(nt)
    nt.links.new(base, mul.inputs[6])
    nt.links.new(ramp.outputs[0], mul.inputs[7])
    em = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(mul.outputs[2], em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs[0])
    return m


def flat_colour(hexcol):
    def build(nt):
        c = nt.nodes.new("ShaderNodeRGB")
        c.outputs[0].default_value = srgb(hexcol)
        return c.outputs[0]
    return build


def body_colour(nt):
    col = nt.nodes.new("ShaderNodeRGB")
    col.outputs[0].default_value = srgb("#FFFFFF")
    cur = col.outputs[0]
    for attr, hexcol in (("sec", "#FBC9A2"), ("prim", "#FF7A1A"), ("hair", "#3F4A52")):
        a = nt.nodes.new("ShaderNodeAttribute")
        a.attribute_name = attr
        gt = nt.nodes.new("ShaderNodeMath")
        gt.operation = "GREATER_THAN"
        gt.inputs[1].default_value = 0.5
        nt.links.new(a.outputs["Fac"], gt.inputs[0])
        c = nt.nodes.new("ShaderNodeRGB")
        c.outputs[0].default_value = srgb(hexcol)
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        nt.links.new(gt.outputs[0], mix.inputs["Factor"])
        nt.links.new(cur, mix.inputs[6])
        nt.links.new(c.outputs[0], mix.inputs[7])
        cur = mix.outputs[2]
    return cur


EQUIP_COLOURS = {
    "steel_dark": "#3B464E", "steel": "#A9B5BC", "plate": "#46525A", "plate_hub": "#8C99A1",
    "frame": "#9AA8B0", "pad": "#4F6B79", "rubber": "#2F383E", "cable": "#2A3237", "stack": "#5E6B73",
    "mat": "#9FD8D0", "box": "#D6DEE2", "rope": "#3E4A52", "floor": "#EDF1F3",
}


def make_materials():
    for k, h in EQUIP_COLOURS.items():
        if k == "floor":
            m = bpy.data.materials.new(k)
            m.use_nodes = True
            nt = m.node_tree
            nt.nodes.clear()
            em = nt.nodes.new("ShaderNodeEmission")
            em.inputs["Color"].default_value = srgb(h)
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            nt.links.new(em.outputs[0], out.inputs[0])
            E.MAT[k] = m
        else:
            E.MAT[k] = toon(k, flat_colour(h), 0.82)
    return toon("body", body_colour)


# ---- scene ---------------------------------------------------------------------------------------------
LINE = srgb("#37424A")[:3]


def setup_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y = figure.W * K, figure.H * K
    sc.render.film_transparent = True
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    colls = {}
    for name in ("body", "equip", "floor"):
        c = bpy.data.collections.new(name)
        sc.collection.children.link(c)
        colls[name] = c
    # Freestyle: outer silhouettes, inner contours (an arm in front of the chest), equipment creases
    sc.render.use_freestyle = True
    sc.render.line_thickness_mode = "ABSOLUTE"
    sc.render.line_thickness = 1.0
    vl = sc.view_layers[0]
    vl.use_freestyle = True
    fs = vl.freestyle_settings
    fs.crease_angle = math.radians(128)
    for ls in list(fs.linesets):
        fs.linesets.remove(ls)

    def lineset(name, coll, thick, crease, border):
        ls = fs.linesets.new(name)
        ls.select_by_visibility = True
        ls.visibility = "VISIBLE"
        ls.select_by_edge_types = True
        ls.select_silhouette = True
        ls.select_border = border
        ls.select_crease = crease
        ls.select_contour = True
        ls.select_external_contour = True
        ls.select_by_collection = True
        ls.collection = coll
        st = ls.linestyle
        st.color = LINE
        st.thickness = thick * K / 4
        st.thickness_position = "CENTER"
        st.caps = "ROUND"
        st.chaining = "PLAIN"
        st.use_same_object = True
        return ls

    lineset("body", colls["body"], 4.2, False, False)
    lineset("equip", colls["equip"], 3.4, True, True)
    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = "ORTHO"
    cam_data.clip_start, cam_data.clip_end = 0.1, 100
    cam = bpy.data.objects.new("cam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    sun_data = bpy.data.lights.new("sun", "SUN")
    sun_data.energy = 3.0
    sun_data.use_shadow = False
    sun = bpy.data.objects.new("sun", sun_data)
    sc.collection.objects.link(sun)
    return sc, cam, sun, colls


def cam_axes(az, el):
    """Camera position direction (from the subject) in Blender world for azimuth/elevation (deg).
    az 0 = from the person's right side (they face screen-right), 90 = from the front, -90 = from behind."""
    a, e = math.radians(az), math.radians(el)
    pos = bl((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    f = -pos.normalized()
    right = f.cross(Vector((0, 0, 1))).normalized()
    up = right.cross(f).normalized()
    return pos.normalized(), f, right, up


def scene_points(colls, skip_floor=True):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for name, c in colls.items():
        if skip_floor and name == "floor":
            continue
        for o in c.objects:
            if o.type != "MESH":
                continue
            ev = o.evaluated_get(dg)
            mw = ev.matrix_world
            vs = ev.data.vertices
            step = max(1, len(vs) // 4000)
            pts += [mw @ vs[i].co for i in range(0, len(vs), step)]
    return pts


def clear(coll):
    for o in list(coll.objects):
        me = o.data if o.type == "MESH" else None
        bpy.data.objects.remove(o, do_unlink=True)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)


# ---- the poser API used by exercises3d ---------------------------------------------------------------
class Poser:
    def __init__(self, body: rig3d.Body):
        self.b = body
        self.lm = {}

    # body
    def pose(self, pelvis=(0, 0, 0.93), pitch=0.0, roll=0.0, yaw=0.0, lumbar=0.0, thoracic=0.0, side=0.0,
             twist=0.0, neck=0.0, head=0.0, turn=0.0, shrug=0.0, protract=0.0, shrugL=None, shrugR=None,
             protractL=None, protractR=None):
        b = self.b
        b.reset()
        b.place(pelvis, pitch, roll, yaw)
        b.spine(lumbar, thoracic, side, twist)
        b.neck(neck, head, turn)
        b.girdle("L", shrug if shrugL is None else shrugL, protract if protractL is None else protractL)
        b.girdle("R", shrug if shrugR is None else shrugR, protract if protractR is None else protractR)
        self.lm = {k: v for k, v in b.landmarks().items()}

    def L(self, name) -> Vector:
        """Landmark in ex coordinates."""
        v = self.b.landmarks()[name]
        return Vector(ex(v))

    def rel(self, name, dx=0.0, dy=0.0, dz=0.0) -> tuple:
        p = self.L(name)
        return (p.x + dx, p.y + dy, p.z + dz)

    def up(self) -> Vector:
        return self.L("_up")

    def fwd(self) -> Vector:
        return self.L("_fwd")

    # limbs (L-side values, mirrored for R when both=True)
    @staticmethod
    def mirror(v):
        return None if v is None else (v[0], -v[1], v[2])

    def arms(self, grip, elbow=(-1, 0.3, 0), palm=(0, 0, -1), hand="grip", fingers_dir=None, wrist_flex=0.0,
             only=None, at="grip"):
        for s in ("L", "R") if only is None else (only,):
            m = (lambda v: v) if s == "L" else self.mirror
            self.b.arm(s, m(grip), m(elbow), m(palm), hand, m(fingers_dir), wrist_flex, at=at)

    def arm(self, s, grip, elbow=(-1, 0.3, 0), palm=(0, 0, -1), hand="grip", fingers_dir=None, wrist_flex=0.0,
            at="grip"):
        self.b.arm(s, grip, elbow, palm, hand, fingers_dir, wrist_flex, at=at)

    def legs(self, ankle, knee=(1, 0.08, 0), foot="floor", toe=(1, 0.12, 0), ankle_deg=0.0, only=None):
        for s in ("L", "R") if only is None else (only,):
            m = (lambda v: v) if s == "L" else self.mirror
            ft = foot if isinstance(foot, str) else (m(foot[0]), m(foot[1]))
            self.b.leg(s, m(ankle), m(knee), ft, m(toe), ankle_deg)

    def leg(self, s, ankle, knee=(1, 0.08, 0), foot="floor", toe=(1, 0.12, 0), ankle_deg=0.0):
        self.b.leg(s, ankle, knee, foot, toe, ankle_deg)

    def hang_arms(self, out=0.07, fwd=0.03, palm_in=True):
        """Relaxed arms hanging at the sides."""
        dn = -self.up()
        f = self.fwd()
        for s in ("L", "R"):
            sh = self.L("shoulder" + s)
            lat = Vector((0, 1 if s == "L" else -1, 0))
            g = sh + dn * 0.6 + lat * out + f * fwd
            palm = -lat if palm_in else -f
            self.b.arm(s, tuple(g), tuple(-f + lat * 0.3), tuple(palm), "relaxed")

    def stand(self, width=0.11, x=0.0, toe_out=0.15, knee_out=0.08):
        self.legs((x, width, rig3d.ANKLE_H), knee=(1, knee_out, 0), toe=(1, toe_out, 0))

    # results
    def g(self, s) -> Vector:
        return Vector(ex(self.b.grip_point(s)))

    def axes(self, s):
        fd, pn, ax = self.b.hand_axes(s)
        return Vector(ex(fd)), Vector(ex(pn)), Vector(ex(ax))

    def mid(self) -> Vector:
        return (self.g("L") + self.g("R")) / 2

    def bar_axis(self) -> Vector:
        return (self.g("L") - self.g("R")).normalized()


# ---- main -------------------------------------------------------------------------------------------------
def main():
    sc, cam, sun, colls = setup_scene()
    E.COLL = colls["equip"]
    body_mat = make_materials()
    human, rig = rig3d.build_human(body_mat)
    for c in human.users_collection:
        c.objects.unlink(human)
    colls["body"].objects.link(human)
    for c in rig.users_collection:
        c.objects.unlink(rig)
    colls["body"].objects.link(rig)
    body = rig3d.Body(human, rig)
    rig3d.ANKLE_H = body.h0("foot.L").z
    regions = muscles3d.face_regions(human)
    P = Poser(body)
    keys = [e.key for e in lifting.EXERCISES
            if not FILTER or any((f == e.key) if EXACT else (f in e.key) for f in FILTER)]
    problems = []
    for key in keys:
        spec = exercises3d.SCENES.get(key)
        e = lifting.BY_KEY[key]
        if spec is None:
            print("NO SPEC", key)
            problems.append(f"{key}: no 3D scene")
            continue
        if len(spec.steps) != len(e.steps):
            problems.append(f"{key}: {len(spec.steps)} scene steps for {len(e.steps)} captions")
        muscles3d.paint(human, regions, set(e.primary), set(e.secondary) - set(e.primary))
        pos, f, right, up = cam_axes(spec.az, spec.el)
        # pass 1: frame all steps together
        us, vs, xy = [], [], []
        for step in spec.steps:
            clear(colls["equip"])
            step(P, E)
            for p in scene_points(colls):
                us.append(p.dot(right))
                vs.append(p.dot(up))
                xy.append((p.x, p.y))
        clear(colls["floor"])
        if spec.floor:
            xs, ys = [p[0] for p in xy], [p[1] for p in xy]
            cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            r = max(max(xs) - min(xs), max(ys) - min(ys)) / 2 + 0.25
            E.COLL = colls["floor"]
            E.cyl(ex(Vector((cx, cy, -0.012))), ex(Vector((cx, cy, -0.002))), r, "floor", 64, smooth=False)
            E.COLL = colls["equip"]
            for k in range(48):
                a = 2 * math.pi * k / 48
                p = Vector((cx + r * math.cos(a), cy + r * math.sin(a), 0))
                us.append(p.dot(right))
                vs.append(p.dot(up))
        u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
        aspect = figure.W / figure.H
        scale = max(u1 - u0, (v1 - v0) * aspect) * (1 + spec.margin)
        scale = max(scale, spec.min_scale)
        cam.data.ortho_scale = scale
        centre = right * ((u0 + u1) / 2) + up * ((v0 + v1) / 2)
        cam.location = centre + pos * 30
        cam.rotation_euler = f.to_track_quat("-Z", "Y").to_euler()
        light = (-f * 0.55 - right * 0.65 + up * 0.9).normalized()   # from the viewer's upper left
        sun.rotation_euler = (-light).to_track_quat("-Z", "Y").to_euler()
        # pass 2: render
        for i, step in enumerate(spec.steps):
            clear(colls["equip"])
            step(P, E)
            for w in dict.fromkeys(body.warnings):
                problems.append(f"{key} step {i + 1}: {w}")
            sc.render.filepath = str(OUT / f"{key}_{i}.png")
            bpy.ops.render.render(write_still=True)
            print("RENDERED", key, i)
    print("\n".join(["PROBLEMS:"] + problems) if problems else "NO PROBLEMS")


main()
