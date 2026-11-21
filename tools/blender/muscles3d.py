"""Muscle regions on the MPFB body mesh (rest pose): muscle key -> polygon indices.

Each muscle is a set of surface patches chosen by position (near a bone segment, or inside a box measured
from skeleton landmarks) and by which way the surface faces (front / back / side / inner), so the regions
follow the body whatever the pose. Defined for the left side and mirrored. Tune with
render_exercises.py -- <exercise> and look at the PNGs.
"""
from __future__ import annotations

import bpy
from mathutils import Vector
from mathutils.geometry import intersect_point_line

SKIN, PRIMARY, SECONDARY, HAIR = 0, 1, 2, 3


def _rest_polys(human):
    """Polygon centres + normals with shape keys (macros) applied but no armature / mask."""
    mods = [(m, m.show_viewport) for m in human.modifiers]
    for m, _ in mods:
        m.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get()
    ev = human.evaluated_get(dg)
    me = ev.to_mesh()
    polys = [(p.center.copy(), p.normal.copy()) for p in me.polygons]
    ev.to_mesh_clear()
    for m, v in mods:
        m.show_viewport = v
    bpy.context.view_layer.update()
    return polys


def face_regions(human) -> dict[str, set[int]]:
    rig = human.parent
    B = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in rig.data.bones}

    def h(n):
        return B[n][0]

    def t(n):
        return B[n][1]

    polys = _rest_polys(human)
    # landmarks (left side, x > 0)
    neck_z = h("neck01").z
    sh = h("upperarm01.L")                     # shoulder joint
    hip = h("upperleg01.L")
    waist_z = h("spine03").z
    chest_low = h("spine02").z + 0.04
    scalp = {i for i, g in enumerate(human.vertex_groups) if g.name == "scalp"}
    scalp_idx = next(iter(scalp)) if scalp else None
    in_scalp = set()
    if scalp_idx is not None:
        vin = {v.index for v in human.data.vertices for g in v.groups if g.group == scalp_idx and g.weight > 0.5}
        in_scalp = {p.index for p in human.data.polygons if all(v in vin for v in p.vertices)}

    # which bone moves each polygon (dominant skin weight) - hands, feet and head are never muscle
    names = {g.index: g.name for g in human.vertex_groups}
    bones = set(B)
    vbone = []
    for v in human.data.vertices:
        best = max((g for g in v.groups if names[g.group] in bones), key=lambda g: g.weight, default=None)
        vbone.append(names[best.group] if best else "")
    SKIN_ONLY = ("wrist", "finger", "metacarpal", "foot", "toe", "head", "jaw", "neck02", "neck03", "eye",
                 "oris", "levator", "oculi", "orbicularis", "risorius", "temporalis", "tongue", "special")
    def skin_only(pi):
        vs = human.data.polygons[pi].vertices
        hits = sum(1 for v in vs if vbone[v].startswith(SKIN_ONLY))
        return hits * 2 >= len(vs)

    def near_seg(c, a, b, r, t0=0.0, t1=1.0):
        pt, tt = intersect_point_line(c, a, b)
        return t0 <= tt <= t1 and (c - pt).length <= r

    regions: dict[str, set[int]] = {k: set() for k in (
        "chest", "front_delts", "side_delts", "rear_delts", "biceps", "triceps", "forearms", "abs", "obliques",
        "lats", "upper_back", "traps", "lower_back", "glutes", "hip_flexors", "quads", "hamstrings", "adductors",
        "abductors", "calves", "tibialis")}
    regions["_hair"] = in_scalp

    for i, (c0, n0) in enumerate(polys):
        if skin_only(i):
            continue
        c = Vector((abs(c0.x), c0.y, c0.z))          # mirror to the left side
        n = Vector((n0.x if c0.x >= 0 else -n0.x, n0.y, n0.z))
        fwd, back, out, inner = -n.y, n.y, n.x, -n.x
        x, y, z = c
        bn = lambda name: name + ".L"  # noqa: E731

        # --- arms ---
        ua_a, ua_b = h(bn("upperarm01")), t(bn("upperarm02"))
        fa_a, fa_b = h(bn("lowerarm01")), t(bn("lowerarm02"))
        on_ua = near_seg(c, ua_a, ua_b, 0.075, 0.12, 0.92)
        if (c - sh).length < 0.095 and z > sh.z - 0.11 and x > sh.x - 0.05:
            if fwd > 0.8:
                regions["front_delts"].add(i)
            elif back > 0.8:
                regions["rear_delts"].add(i)
            else:
                regions["side_delts"].add(i)
            continue
        if on_ua:
            if fwd > 0.25:
                regions["biceps"].add(i)
            elif back > 0.25:
                regions["triceps"].add(i)
            continue
        if near_seg(c, fa_a, fa_b, 0.06, 0.02, 0.75):
            regions["forearms"].add(i)
            continue
        if near_seg(c, fa_a, fa_b, 0.07, -0.2, 1.3) or near_seg(c, ua_a, ua_b, 0.08, -0.1, 1.1):
            continue                                   # rest of the arm / hand: skin

        # --- torso ---
        if hip.z + 0.06 < z < neck_z and x < sh.x + 0.02:
            u = x / sh.x                                # 0 = sternum, 1 = shoulder joint
            if (fwd > 0.45 and 0.012 < x < sh.x - 0.035
                    and chest_low - 0.015 + 0.075 * u * u < z < sh.z - 0.005 - 0.02 * (1 - u)):
                regions["chest"].add(i)
            elif fwd > 0.55 and x < 0.075 and hip.z + 0.07 < z < chest_low:
                regions["abs"].add(i)
            elif fwd > -0.2 and out > 0.25 and hip.z + 0.1 < z < chest_low + 0.03:
                regions["obliques"].add(i)
            elif (back > 0.2 or n.z > 0.45) and z > sh.z - 0.02 and 0.0 < x < sh.x - 0.02 and fwd < 0.5:
                regions["traps"].add(i)                  # back + the top of the shoulders (seen from the front)
            elif back > 0.5 and x < 0.12 and sh.z - 0.16 < z <= sh.z - 0.02:
                regions["upper_back"].add(i)
            elif (back > 0.15 or out > 0.6) and x > 0.05 and waist_z - 0.02 < z <= sh.z - 0.03:
                regions["lats"].add(i)
            elif back > 0.4 and x < 0.08 and hip.z + 0.09 < z <= waist_z + 0.04:
                regions["lower_back"].add(i)
            continue
        if z >= neck_z - 0.02 and back > 0.3 and z < neck_z + 0.07 and x < 0.06:
            regions["traps"].add(i)
            continue

        # --- hips / legs ---
        th_a, th_b = h(bn("upperleg01")), t(bn("upperleg02"))
        sh_a, sh_b = h(bn("lowerleg01")), t(bn("lowerleg02"))
        if hip.z - 0.14 < z < hip.z + 0.07 and back > 0.3:
            regions["glutes"].add(i)
            continue
        if hip.z - 0.06 < z < hip.z + 0.06 and out > 0.6:
            regions["abductors"].add(i)
            continue
        if hip.z - 0.05 < z < hip.z + 0.06 and fwd > 0.5 and 0.03 < x < 0.13:
            regions["hip_flexors"].add(i)
            continue
        if near_seg(c, th_a, th_b, 0.13, 0.15, 0.9):
            if inner > 0.55:
                regions["adductors"].add(i)
            elif fwd > -0.15:
                regions["quads"].add(i)
            elif back > 0.25:
                regions["hamstrings"].add(i)
            continue
        if near_seg(c, sh_a, sh_b, 0.09, 0.06, 0.62) and back > 0.15:
            regions["calves"].add(i)
            continue
        if near_seg(c, sh_a, sh_b, 0.09, 0.1, 0.8) and fwd > 0.3 and out > -0.1:
            regions["tibialis"].add(i)
            continue
    return regions


def _neighbours(human, _cache={}):
    if human.name not in _cache:
        nb = [[] for _ in human.data.vertices]
        for e in human.data.edges:
            a, b = e.vertices
            nb[a].append(b)
            nb[b].append(a)
        _cache[human.name] = nb
    return _cache[human.name]


def _vertex_values(human, faces: set, rounds: int = 2) -> list:
    """1 on the vertices of the faces, then neighbour averaging -> rounded borders at the 0.5 threshold."""
    me = human.data
    val = [0.0] * len(me.vertices)
    for f in faces:
        for v in me.polygons[f].vertices:
            val[v] = 1.0
    nb = _neighbours(human)
    for _ in range(rounds):
        val = [(val[i] + sum(val[k] for k in nb[i])) / (1 + len(nb[i])) if nb[i] else val[i]
               for i in range(len(val))]
        val = [min(1.0, v * 1.5) for v in val]
    return val


def _set_attr(human, name, values):
    me = human.data
    attr = me.attributes.get(name) or me.attributes.new(name, "FLOAT", "POINT")
    attr.data.foreach_set("value", values)


def paint(human, regions, primary: set, secondary: set) -> None:
    prim = set().union(*(regions.get(k, set()) for k in primary))
    sec = set().union(*(regions.get(k, set()) for k in secondary))
    _set_attr(human, "prim", _vertex_values(human, prim))
    _set_attr(human, "sec", _vertex_values(human, sec))
    _set_attr(human, "hair", _vertex_values(human, regions.get("_hair", set()), 1))
    human.data.update()
