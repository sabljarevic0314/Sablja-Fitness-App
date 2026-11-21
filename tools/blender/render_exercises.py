"""Render the exercise figures with a real 3D human (Blender + MPFB) - body layer only.

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --python tools/blender/render_exercises.py -- [filter] [--k 4]

For every exercise step the 2D pose (calorie_app.lifting / figure.resolve) gives the joint positions; each
bone of the MPFB skeleton is aimed along the matching 2D segment, so the poses (and their IK targets: hands
on the bar, feet on the floor) are reused unchanged. The camera maps 3D metres onto the 240 x 238 pose
canvas, so the app composites its own 2D equipment (bench, bar, cables) around the rendered body.

Writes assets/exercises3d/<key>_<step>.png (transparent RGBA, K x canvas) and <key>_<step>.json (the
projected 3D joint positions in pose coordinates, for attaching hand-held props). Muscles are coloured on
the mesh (muscles3d.MUSCLES: ellipsoids in rest-pose space), orange = primary, peach = secondary.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bl_ext.blender_org.mpfb.services.humanservice import HumanService  # noqa: E402

from calorie_app import figure, lifting  # noqa: E402
import muscles3d  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
K = int(ARGS[ARGS.index("--k") + 1]) if "--k" in ARGS else 4
FILTER = [a for a in ARGS if not a.startswith("--") and not a.isdigit()]
OUT = ROOT / "assets" / "exercises3d"
OUT.mkdir(parents=True, exist_ok=True)

S = 105.0                     # pose-canvas units per metre


# ---- scene -------------------------------------------------------------------------------------------
def srgb(h):
    def lin(c):
        c = int(c, 16) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (lin(h[1:3]), lin(h[3:5]), lin(h[5:7]), 1.0)


def emission_material(name, build):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], out.inputs[0])
    build(nt, em.inputs["Color"])
    return m


def body_material():
    """White skin; per-vertex attributes 'prim' / 'sec' / 'hair' (smoothed 0..1) thresholded at 0.5, so the
    colour borders are smooth curves on the subdivided mesh."""
    def build(nt, colour_in):
        col = nt.nodes.new("ShaderNodeRGB")
        col.outputs[0].default_value = srgb("#FFFFFF")
        cur = col.outputs[0]
        for attr, hexcol in (("sec", "#F9C6A0"), ("prim", "#FF7A1A"), ("hair", "#3F4A52")):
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
        nt.links.new(cur, colour_in)
    return emission_material("body", build)


def outline_material():
    def build(nt, colour_in):
        c = nt.nodes.new("ShaderNodeRGB")
        c.outputs[0].default_value = srgb("#37424A")
        nt.links.new(c.outputs[0], colour_in)
    m = emission_material("outline", build)
    m.use_backface_culling = True
    return m


OUTLINE_M = 0.0105            # outline thickness in metres (inverted hull)


def build_human():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    macro = {"gender": 1.0, "age": 0.5, "muscle": 1.0, "weight": 0.55, "proportions": 0.85, "height": 0.5,
             "cupsize": 0.5, "firmness": 0.5, "race": {"asian": 0.33, "caucasian": 0.34, "african": 0.33}}
    human = HumanService.create_human(macro_detail_dict=macro)
    rig = HumanService.add_builtin_rig(human, "default")
    human.data.materials.clear()
    human.data.materials.append(body_material())
    human.data.materials.append(outline_material())
    for p in human.data.polygons:
        p.use_smooth = True
    sub = human.modifiers.new("smooth", "SUBSURF")
    sub.levels = sub.render_levels = 2
    hull = human.modifiers.new("outline", "SOLIDIFY")
    hull.thickness = OUTLINE_M
    hull.offset = 1.0
    hull.use_flip_normals = True
    hull.use_rim = False
    hull.material_offset = 1
    # no outline around the mesh's holes (eye sockets, mouth): they would show the hull's inside as dark blobs
    me = human.data
    edge_faces = {}
    for p in me.polygons:
        for ek in p.edge_keys:
            edge_faces[ek] = edge_faces.get(ek, 0) + 1
    hole = {v for ek, n in edge_faces.items() if n == 1 for v in ek}
    nb = {}
    for e in me.edges:
        a, b = e.vertices
        nb.setdefault(a, []).append(b)
        nb.setdefault(b, []).append(a)
    for _ in range(3):
        hole |= {k for v in list(hole) for k in nb.get(v, ())}
    # nor on the front of the face (eyes, nostrils, lips would become dark blobs; the chart face is plain)
    face_bones = {g.index for g in human.vertex_groups if g.name.startswith(
        ("head", "jaw", "eye", "oris", "levator", "oculi", "orbicularis", "risorius", "special", "tongue"))}
    me.calc_normals_split() if hasattr(me, "calc_normals_split") else None
    for v in me.vertices:
        w = sum(g.weight for g in v.groups if g.group in face_bones)
        if w > 0.5 and v.normal.y < -0.25:
            hole.add(v.index)
    vg = human.vertex_groups.new(name="hull")
    vg.add([v.index for v in me.vertices if v.index not in hole], 1.0, "REPLACE")
    hull.vertex_group = "hull"
    hull.thickness_vertex_group = 0.0
    return human, rig


def setup_render():
    sc = bpy.context.scene
    engines = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    sc.render.resolution_x, sc.render.resolution_y = figure.W * K, figure.H * K
    sc.render.film_transparent = True
    sc.view_settings.view_transform = "Standard"
    sc.render.use_freestyle = False
    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = "ORTHO"
    cam = bpy.data.objects.new("cam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam_data.ortho_scale = max(figure.W, figure.H) / S
    return sc, cam


# ---- pose-canvas <-> 3D --------------------------------------------------------------------------------
CX, CY = figure.W / 2, (figure.H - 2 * figure.TOP) / 2  # canvas centre in pose coords (y from -TOP)


def to3d(view, u, v, depth=0.0) -> Vector:
    h, z = (u - CX) / S, (figure.GROUND - v) / S
    if view == "side":
        return Vector((depth, -h, z))
    if view == "front":
        return Vector((h, depth, z))
    return Vector((-h, depth, z))


def to2d(view, p: Vector) -> tuple[float, float]:
    h = -p.y if view == "side" else (p.x if view == "front" else -p.x)
    return CX + h * S, figure.GROUND - p.z * S


def place_camera(cam, view):
    centre = to3d(view, CX, CY)
    d = {"side": Vector((-1, 0, 0)), "front": Vector((0, -1, 0)), "back": Vector((0, 1, 0))}[view]
    cam.location = centre + d * 10
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()


def dir2d_to3d(view, d2, side, lateral=0.0, fwd=0.0) -> Vector:
    """2D segment direction (pose coords, y down) -> 3D unit vector. side = +1 .L / -1 .R."""
    dx, dy = d2
    if view == "side":
        v = Vector((side * lateral, -dx, -dy))
    elif view == "front":
        v = Vector((dx, -fwd, -dy))
    else:
        v = Vector((-dx, -fwd, -dy))
    return v.normalized() if v.length > 1e-6 else Vector((0, 0, -1))


# ---- posing --------------------------------------------------------------------------------------------
def aim(rig, name, d3: Vector):
    pb = rig.pose.bones[name]
    rest = pb.bone.matrix_local
    head = pb.matrix.translation.copy()
    rest_dir = (rest.to_3x3() @ Vector((0, 1, 0))).normalized()
    q = rest_dir.rotation_difference(d3)
    rot = q.to_matrix() @ rest.to_3x3()
    pb.matrix = Matrix.Translation(head) @ rot.to_4x4()
    bpy.context.view_layer.update()


def seg(j, a, b):
    pa, pb_ = j[a], j[b]
    return pb_[0] - pa[0], pb_[1] - pa[1]


def pose_rig(rig, p: figure.Pose, j: dict):
    for pb in rig.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    view = p.view
    if view == "side":
        torso, head = seg(j, "hip", "shoulder"), seg(j, "neck", "head")
        sides = {".R": "", ".L": "2"}          # camera at -X sees the right side
    else:
        torso, head = seg(j, "hipc", "shc"), seg(j, "neck", "head")
        sides = {".L": "", ".R": "2"} if view == "front" else {".R": "", ".L": "2"}
    for b in ("spine05", "spine04", "spine03", "spine02", "spine01"):
        aim(rig, b, dir2d_to3d(view, torso, 0))
    for b in ("neck01", "neck02", "neck03", "head"):
        aim(rig, b, dir2d_to3d(view, head, 0))
    for bs, sfx in sides.items():
        sgn = 1 if bs == ".L" else -1
        sh = "shoulder" + (sfx if view != "side" else "")
        hip = "hip" + (sfx if view != "side" else "")
        ua = dir2d_to3d(view, seg(j, sh, "elbow" + sfx), sgn, lateral=0.22, fwd=0.12)
        fa = dir2d_to3d(view, seg(j, "elbow" + sfx, "wrist" + sfx), sgn, lateral=0.1, fwd=0.12)
        hd = dir2d_to3d(view, seg(j, "wrist" + sfx, "hand" + sfx), sgn, lateral=0.05, fwd=0.1)
        th = dir2d_to3d(view, seg(j, hip, "knee" + sfx), sgn, lateral=0.1)
        sh_ = dir2d_to3d(view, seg(j, "knee" + sfx, "ankle" + sfx), sgn, lateral=0.05)
        ft = dir2d_to3d(view, seg(j, "ankle" + sfx, "toe" + sfx), sgn, lateral=0.12, fwd=0.6)
        for b, d in (("upperarm01", ua), ("upperarm02", ua), ("lowerarm01", fa), ("lowerarm02", fa),
                     ("wrist", hd), ("upperleg01", th), ("upperleg02", th), ("lowerleg01", sh_),
                     ("lowerleg02", sh_), ("foot", ft)):
            aim(rig, b + bs, d)


def bone_head(rig, name) -> Vector:
    return rig.matrix_world @ rig.pose.bones[name].matrix.translation


def bone_tail(rig, name) -> Vector:
    pb = rig.pose.bones[name]
    return rig.matrix_world @ (pb.matrix @ Vector((0, pb.bone.length, 0)))


def hip3d(rig):
    return (bone_head(rig, "upperleg01.L") + bone_head(rig, "upperleg01.R")) / 2


def place(rig, human, p, j):
    """Move the rig so its hip sits on the 2D hip; poses without a fixed hip stand on the floor."""
    view = p.view
    target = to3d(view, *(j["hip"] if view == "side" else j["hipc"]))
    rig.location += target - hip3d(rig)
    bpy.context.view_layer.update()
    if p.hip[1] is None:
        dg = bpy.context.evaluated_depsgraph_get()
        ev = human.evaluated_get(dg)
        mw = ev.matrix_world
        low = min((mw @ v.co).z for v in ev.data.vertices)
        rig.location.z -= low
        bpy.context.view_layer.update()


def joints2d(rig, view) -> dict:
    out = {}
    for sfx, bs in ((("", ".R"), ("2", ".L")) if view in ("side", "back") else (("", ".L"), ("2", ".R"))):
        out["shoulder" + sfx] = to2d(view, bone_head(rig, "upperarm01" + bs))
        out["elbow" + sfx] = to2d(view, bone_head(rig, "lowerarm01" + bs))
        out["wrist" + sfx] = to2d(view, bone_head(rig, "wrist" + bs))
        out["hand" + sfx] = to2d(view, bone_head(rig, "finger3-1" + bs))
        out["hip" + sfx] = to2d(view, bone_head(rig, "upperleg01" + bs))
        out["knee" + sfx] = to2d(view, bone_head(rig, "lowerleg01" + bs))
        out["ankle" + sfx] = to2d(view, bone_head(rig, "foot" + bs))
        out["toe" + sfx] = to2d(view, bone_tail(rig, "foot" + bs))
    out["head"] = to2d(view, (bone_head(rig, "head") + bone_tail(rig, "head")) / 2)
    out["neck"] = to2d(view, bone_head(rig, "neck01"))
    if view == "side":
        out["hip"] = to2d(view, hip3d(rig))
        out["shoulder"] = to2d(view, (bone_head(rig, "upperarm01.R") + bone_head(rig, "upperarm01.L")) / 2)
    else:
        out["hipc"] = to2d(view, hip3d(rig))
        out["shc"] = to2d(view, bone_head(rig, "neck01"))
    # the pose's own anchors (hand-held props follow the rendered hands)
    return {k: (round(v[0], 2), round(v[1], 2)) for k, v in out.items()}


# ---- main ----------------------------------------------------------------------------------------------
def main():
    human, rig = build_human()
    regions = muscles3d.face_regions(human)
    sc, cam = setup_render()
    todo = [e for e in lifting.EXERCISES if not FILTER or any(f in e.key for f in FILTER)]
    for e in todo:
        muscles3d.paint(human, regions, set(e.primary), set(e.secondary) - set(e.primary))
        for i, (_, p) in enumerate(e.steps):
            j = figure.resolve(p)
            pose_rig(rig, p, j)
            rig.location = (0, 0, 0)
            bpy.context.view_layer.update()
            place(rig, human, p, j)
            place_camera(cam, p.view)
            name = f"{e.key}_{i}"
            sc.render.filepath = str(OUT / f"{name}.png")
            bpy.ops.render.render(write_still=True)
            (OUT / f"{name}.json").write_text(json.dumps(joints2d(rig, p.view)))
            print("RENDERED", name)


main()
