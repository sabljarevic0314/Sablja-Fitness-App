"""Gym equipment as simple 3D models (runs inside Blender). All positions in the exercise frame (rig3d.bl).

Proportions follow real equipment: Olympic bar 2.2 m / 28 mm grip / 50 mm sleeves, 450 mm plates, inner
collars 1.31 m apart; dumbbell handles ~14 cm; flat bench pad ~28 cm wide at ~44 cm; rack uprights ~2.1 m;
cable stacks with a pulley, a steel cable and the attachment in the hand.
"""
from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from rig3d import bl

COLL = None          # bpy collection the parts go into (set by the renderer)
MAT: dict = {}       # material name -> bpy material


def _obj(name, bm, mat, bevel=0.0, smooth=False):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    me.materials.append(MAT[mat])
    o = bpy.data.objects.new(name, me)
    COLL.objects.link(o)
    if bevel:
        m = o.modifiers.new("bevel", "BEVEL")
        m.width = bevel
        m.segments = 3
        m.limit_method = "ANGLE"
    return o


def _basis(axis: Vector) -> Matrix:
    """Rotation taking +Z to axis."""
    return axis.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()


# ---- primitives (ex coordinates) ----------------------------------------------------------------------
def cyl(a, b, r, mat="steel", seg=28, smooth=True, bevel=0.0):
    a, b = bl(a), bl(b)
    d = b - a
    if d.length < 1e-6:
        return None
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=d.length)
    M = Matrix.Translation((a + b) / 2) @ _basis(d)
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
    o = _obj("cyl", bm, mat, bevel=bevel, smooth=False)
    if smooth:  # smooth sides, flat caps
        for p in o.data.polygons:
            n = Vector(p.normal)
            p.use_smooth = abs(n.dot(d.normalized())) < 0.5
    return o


def disc(c, axis, r, thick, mat="plate", seg=40, bevel=0.004):
    c, ax = Vector(c), Vector(axis).normalized()
    return cyl(tuple(c - ax * thick / 2), tuple(c + ax * thick / 2), r, mat, seg, bevel=bevel)


def box(c, size, mat="frame", bevel=0.006, R: Matrix | None = None):
    """Box centred at c (ex) with size (dx, dy, dz) along ex axes, optionally rotated by R (ex frame)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    S = Matrix.Diagonal((size[1], size[0], size[2], 1))       # ex (x, y, z) -> Blender (y, x, z) extents
    Rb = Matrix.Identity(4)
    if R is not None:
        P = Matrix(((0, 1, 0), (-1, 0, 0), (0, 0, 1)))        # ex -> Blender
        Rb = (P @ R @ P.transposed()).to_4x4()
    bmesh.ops.transform(bm, matrix=Matrix.Translation(bl(c)) @ Rb @ S, verts=bm.verts)
    return _obj("box", bm, mat, bevel=bevel)


def slab(a, b, width, thick, up=(0, 0, 1), mat="pad", bevel=0.015):
    """Box from point a to b (ex), `width` across (perpendicular to a-b and up), `thick` along up."""
    a, b = Vector(a), Vector(b)
    d = (b - a)
    L = d.length
    d.normalize()
    u = Vector(up)
    u = (u - d * u.dot(d)).normalized()
    w = u.cross(d)
    R = Matrix((d, w, u)).transposed()           # columns: x->d, y->w, z->u   (ex frame)
    return box(tuple((a + b) / 2), (L, width, thick), mat, bevel=bevel, R=R)


def sphere(c, r, mat="steel"):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=16, radius=r)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(bl(c)), verts=bm.verts)
    return _obj("sphere", bm, mat, smooth=True)


def tube_path(points, r, mat="steel", seg=16):
    for a, b in zip(points, points[1:]):
        cyl(a, b, r, mat, seg)
    for p in points[1:-1]:
        sphere(p, r, mat)


def V(*a):
    return Vector(a)


# ---- free weights --------------------------------------------------------------------------------------
def dumbbell(c, axis, size=1.0):
    """Hex-free round dumbbell centred on the grip c, handle along axis."""
    c, ax = Vector(c), Vector(axis).normalized()
    hl = 0.07
    cyl(tuple(c - ax * (hl + 0.05)), tuple(c + ax * (hl + 0.05)), 0.016, "steel_dark", 20)
    for s in (-1, 1):
        cyl(tuple(c + ax * s * hl), tuple(c + ax * s * (hl + 0.012)), 0.032, "steel", 24)
        disc(tuple(c + ax * s * (hl + 0.03)), ax, 0.072 * size, 0.036, "plate")
        disc(tuple(c + ax * s * (hl + 0.064)), ax, 0.06 * size, 0.032, "plate")
        cyl(tuple(c + ax * s * (hl + 0.08)), tuple(c + ax * s * (hl + 0.092)), 0.03, "steel", 20)


def kettlebell(handle_c, axis, down):
    c, ax, dn = Vector(handle_c), Vector(axis).normalized(), Vector(down).normalized()
    w = 0.07
    a, b = c - ax * w, c + ax * w
    tube_path([tuple(a + dn * 0.07), tuple(a), tuple(b), tuple(b + dn * 0.07)], 0.014, "steel_dark")
    sphere(tuple(c + dn * 0.15), 0.11, "plate")
    cyl(tuple(c + dn * 0.23), tuple(c + dn * 0.26), 0.07, "plate")


def plate(c, axis, r=0.225, thick=0.045):
    c, ax = Vector(c), Vector(axis).normalized()
    disc(tuple(c), ax, r, thick, "plate", 48)
    disc(tuple(c), ax, r * 0.42, thick * 1.12, "plate_hub", 32)
    cyl(tuple(c - ax * thick * 0.6), tuple(c + ax * thick * 0.6), 0.026, "steel_dark", 20)


def barbell(c, axis, length=2.2, inner=0.655, plates=((0.225, 0.045),), bar_r=0.0145, ez=None):
    """Olympic-style bar centred at c along axis. plates: (radius, thickness) per side from the collar out.
    ez = fingers direction to bend an EZ curl bar's grip section."""
    c, ax = Vector(c), Vector(axis).normalized()
    half = length / 2
    if ez is not None:
        w = Vector(ez).normalized()
        pts = []
        for x, off in ((-inner, 0), (-0.27, 0), (-0.2, 0.025), (-0.13, -0.01), (-0.06, 0.02), (0.06, 0.02),
                       (0.13, -0.01), (0.2, 0.025), (0.27, 0), (inner, 0)):
            pts.append(tuple(c + ax * x + w * off))
        tube_path(pts, bar_r, "steel_dark")
    else:
        cyl(tuple(c - ax * inner), tuple(c + ax * inner), bar_r, "steel_dark", 20)
    for s in (-1, 1):
        cyl(tuple(c + ax * s * inner), tuple(c + ax * s * (inner + 0.03)), 0.038, "steel", 24)   # collar
        cyl(tuple(c + ax * s * (inner + 0.03)), tuple(c + ax * s * half), 0.025, "steel", 24)    # sleeve
        x = inner + 0.035
        for r, t in plates:
            plate(tuple(c + ax * s * (x + t / 2)), ax, r, t)
            x += t + 0.004
        cyl(tuple(c + ax * s * x), tuple(c + ax * s * (x + 0.03)), 0.036, "steel", 20)         # clip


# ---- benches, racks, frames ----------------------------------------------------------------------------
def _legs_under(x, top, y=0.0, width=0.36, foot=0.42):
    """Steel T-leg: post from the pad down to a foot bar across."""
    cyl((x, y, 0.04), (x, y, top - 0.06), 0.03, "frame", 20)
    box((x, y, 0.025), (0.07, foot, 0.05), "frame")


def bench(x0, x1, top=0.44, y=0.0, width=0.28):
    """Flat bench along x from x0 to x1, pad top at `top`."""
    slab((x0, y, top - 0.035), (x1, y, top - 0.035), width, 0.07, mat="pad")
    box(((x0 + x1) / 2, y, top - 0.09), (x1 - x0 - 0.1, 0.08, 0.05), "frame")
    for x in (x0 + 0.12, x1 - 0.12):
        _legs_under(x, top - 0.07, y)


def incline_bench(seat_x0, seat_x1, seat_top, back_deg, back_len=0.82, y=0.0, width=0.28, back_at=None):
    """Adjustable bench: seat from seat_x0..seat_x1, backrest hinged at back_at (default seat_x0) rising
    backwards (towards -x) at back_deg from horizontal (negative = decline, head lower, towards -x)."""
    slab((seat_x0, y, seat_top - 0.035), (seat_x1, y, seat_top - 0.035), width, 0.07, mat="pad")
    hx = seat_x0 if back_at is None else back_at
    a = math.radians(back_deg)
    d = Vector((-math.cos(a), 0, math.sin(a)))
    p0 = Vector((hx, y, seat_top - 0.035)) + Vector((0, 0, 0.0))
    p1 = p0 + d * back_len
    n = Vector((math.sin(a), 0, math.cos(a)))      # pad normal (towards the user)
    slab(tuple(p0 - n * 0.0), tuple(p1), width, 0.07, up=tuple(n), mat="pad")
    # support strut from the frame to the back of the backrest
    mid = p0 + d * back_len * 0.6 - n * 0.05
    base_x = min(seat_x0, p1.x) - 0.05
    cyl((mid.x, y, mid.z), (mid.x + 0.1, y, 0.05), 0.025, "frame")
    box(((seat_x1 + base_x) / 2, y, 0.03), (seat_x1 - base_x, 0.08, 0.05), "frame")
    _legs_under(seat_x1 - 0.1, seat_top - 0.07, y)
    _legs_under(base_x + 0.05, 0.1, y)
    return p0, p1, n


def rack(x, half=0.6, height=2.1, hooks=(1.4,), depth=0.0):
    """Squat stands: two uprights at y = +-half, J-hooks at the given heights (facing -x)."""
    for s in (-1, 1):
        y = s * half
        box((x, y, height / 2), (0.075, 0.075, height), "frame", bevel=0.004)
        box((x, y, 0.025), (0.55, 0.09, 0.05), "frame")
        for hz in hooks:
            box((x - 0.06, y, hz), (0.09, 0.04, 0.025), "steel")
            box((x - 0.1, y, hz + 0.03), (0.02, 0.04, 0.07), "steel")
    _ = depth


def pullup_bar(c_bar, half=0.7, height=None, x=None):
    """Bar at c_bar (ex, along y) on two posts; posts go behind the bar (towards -x)."""
    c = Vector(c_bar)
    z = c.z
    cyl((c.x, -half, z), (c.x, half, z), 0.016, "steel_dark", 20)
    for s in (-1, 1):
        y = s * half
        box((c.x - 0.1, y, z), (0.2, 0.06, 0.06), "frame")
        box((c.x - 0.2, y, (z + 0.03) / 2), (0.07, 0.07, z + 0.03), "frame")
        box((c.x - 0.2, y, 0.025), (0.7, 0.09, 0.05), "frame")


def dip_bars(z, x0, x1, half=0.27):
    for s in (-1, 1):
        y = s * half
        cyl((x0, y, z), (x1, y, z), 0.02, "steel_dark", 20)
        for x in (x0 + 0.05, x1 - 0.05):
            box((x, y, z / 2), (0.06, 0.06, z), "frame")
            box((x, y, 0.025), (0.08, 0.35, 0.05), "frame")


def mat(x0, x1, width=0.62, y=0.0):
    box(((x0 + x1) / 2, y, 0.008), (x1 - x0, width, 0.016), "mat", bevel=0.006)


def step_box(x0, x1, top, width=0.5, y=0.0):
    box(((x0 + x1) / 2, y, top / 2), (x1 - x0, width, top), "box", bevel=0.01)


# ---- cables ------------------------------------------------------------------------------------------
def cable_tower(foot, pulley_z, toward, height=2.15, show_stack=True):
    """Cable column standing at `foot` (ex x, y), pulley at pulley_z on the side facing `toward` (ex dir).
    Returns the pulley point."""
    fx, fy = foot
    t = Vector((toward[0], toward[1], 0)).normalized()
    w = Vector((-t.y, t.x, 0))
    base = Vector((fx, fy, 0))
    R = Matrix((t, w, Vector((0, 0, 1)))).transposed()
    box(tuple(base + Vector((0, 0, height / 2))), (0.28, 0.42, height), "frame", R=R)
    if show_stack:
        # the weight stack, seen through the open side
        for k in range(12):
            box(tuple(base + t * 0.15 + Vector((0, 0, 0.12 + k * 0.045))), (0.05, 0.3, 0.038), "stack", R=R, bevel=0.003)
    box(tuple(base + Vector((0, 0, 0.025))), (0.6, 0.6, 0.05), "frame", R=R)
    p = base + t * 0.2 + Vector((0, 0, pulley_z))
    disc(tuple(p - t * 0.02), w, 0.05, 0.03, "steel", 28)
    box(tuple(base + t * 0.16 + Vector((0, 0, pulley_z))), (0.1, 0.06, 0.14), "steel", R=R)
    return tuple(p)


def cable(a, b):
    cyl(a, b, 0.0045, "cable", 10, smooth=False)


def d_handle(grip_c, handle_axis, toward_cable):
    c, ax, tc = Vector(grip_c), Vector(handle_axis).normalized(), Vector(toward_cable).normalized()
    side = tc - ax * tc.dot(ax)
    side.normalize()
    a, b = c - ax * 0.065, c + ax * 0.065
    cyl(tuple(a), tuple(b), 0.017, "rubber", 20)
    tip = c + side * 0.1
    tube_path([tuple(a), tuple(tip), tuple(b)], 0.007, "steel")
    return tuple(tip)


def straight_handle(gl, gr, toward_cable, extra=0.12, bent=0.0):
    """Bar between the two grips (pushdown bar / lat bar). Returns the cable attachment point."""
    a, b = Vector(gl), Vector(gr)
    ax = (b - a).normalized()
    a2, b2 = a - ax * extra, b + ax * extra
    tc = Vector(toward_cable).normalized()
    if bent:
        tc2 = tc - ax * tc.dot(ax)
        tc2.normalize()
        tube_path([tuple(a2 + tc2 * bent), tuple(a - ax * 0.02), tuple(b + ax * 0.02), tuple(b2 + tc2 * bent)],
                  0.015, "steel_dark")
    else:
        cyl(tuple(a2), tuple(b2), 0.015, "steel_dark", 20)
    mid = (a + b) / 2
    return tuple(mid + tc * 0.03)


def rope_handle(gl, gr, attach):
    for g in (gl, gr):
        cyl(attach, g, 0.013, "rope", 12)
        sphere(tuple(Vector(g) + (Vector(g) - Vector(attach)).normalized() * 0.04), 0.022, "rope")
    return attach


def v_handle(gl, gr, toward_cable):
    a, b = Vector(gl), Vector(gr)
    tc = Vector(toward_cable).normalized()
    mid = (a + b) / 2
    tip = mid + tc * 0.2
    for g in (a, b):
        d = (g - mid)
        cyl(tuple(g - (tc * 0.06)), tuple(g + tc * 0.05), 0.016, "rubber", 16)
        tube_path([tuple(g + tc * 0.05), tuple(tip)], 0.012, "steel")
    _ = d
    return tuple(tip)


# ---- machines ----------------------------------------------------------------------------------------
def seat(x0, x1, top, y=0.0, width=0.36):
    slab((x0, y, top - 0.04), (x1, y, top - 0.04), width, 0.08, mat="pad")
    cyl(((x0 + x1) / 2, y, 0.05), ((x0 + x1) / 2, y, top - 0.08), 0.035, "frame")
    box(((x0 + x1) / 2, y, 0.025), (0.5, 0.45, 0.05), "frame")


def backrest(bottom, top, y=0.0, width=0.34, normal=(1, 0, 0)):
    slab(bottom, top, width, 0.08, up=normal, mat="pad")


def frame_post(x, y, z0, z1, w=0.07):
    box((x, y, (z0 + z1) / 2), (w, w, z1 - z0), "frame", bevel=0.004)


def stack_tower(x, y=0.0, height=1.9, facing=(1, 0, 0)):
    """Weight-stack column (guide rods + plates + top pulley housing) for selectorised machines."""
    t = Vector(facing)
    w = Vector((-t.y, t.x, 0))
    R = Matrix((t, w, Vector((0, 0, 1)))).transposed()
    base = Vector((x, y, 0))
    for s in (-1, 1):
        box(tuple(base + w * s * 0.2 + Vector((0, 0, height / 2))), (0.07, 0.07, height), "frame", R=R)
    box(tuple(base + Vector((0, 0, height))), (0.12, 0.5, 0.08), "frame", R=R)
    box(tuple(base + Vector((0, 0, 0.025))), (0.5, 0.55, 0.05), "frame", R=R)
    for k in range(14):
        box(tuple(base + Vector((0, 0, 0.1 + k * 0.042))), (0.09, 0.3, 0.036), "stack", R=R, bevel=0.003)
    for s in (-1, 1):
        cyl(tuple(base + w * s * 0.1 + Vector((0, 0, 0.05))), tuple(base + w * s * 0.1 + Vector((0, 0, height))),
            0.009, "steel", 10)


def lever_handles(pivot, grips, mat_arm="frame"):
    """Plate-loaded style lever arms: a tube from the pivot to each handle; vertical handle at the grip."""
    for g in grips:
        g = Vector(g)
        tube_path([pivot, tuple(g + Vector((0, 0, -0.08)))], 0.025, mat_arm)
        cyl(tuple(g + Vector((0, 0, -0.08))), tuple(g + Vector((0, 0, 0.08))), 0.018, "rubber", 16)


def roller(c, axis, r=0.06, length=0.26):
    c, ax = Vector(c), Vector(axis).normalized()
    cyl(tuple(c - ax * length / 2), tuple(c + ax * length / 2), r, "pad", 28)


def floor_plate(c, size, R=None):
    box(c, size, "frame", R=R)
