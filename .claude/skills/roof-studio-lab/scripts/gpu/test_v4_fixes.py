#!/usr/bin/env python3
"""test_v4_fixes.py - regression tests for the v4 render fixes (bpy==5.3.0, no GPU, a few seconds).

    python3 test_v4_fixes.py

F1 seam: a roof plane made of a sliver-triangle fan with a T-junction (the rj-e72a46 main slope) -> after apply_roof_displacement the
   edge guard (dmask < 1) exists only within 2 cm of the plane's OUTER outline, never along an internal edge; the T-junction is welded.
F1b two coplanar facets that touch only at a T-junction are one plane group (one course frame, no guard band between them).
F2 courses: on every plane (gable pair, a hip-like 45-degree plane, a low 2/12 plane) the course direction u is parallel to the plane's
   eave (0 deg) and v increases up the slope; lane E's UV frame check (eave angle, 1 UV = 1 m, no shear) passes.
F2b a plane whose measured eave is NOT level (0.9 deg, the office garage): the courses follow the eave, the UV frame check passes.
F3 skirt: a 60 m tile with a 3 m tilt gets a welded skirt: no boundary edge left inside 1 km, every skirt face faces up, the tile's
   vertices unchanged.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402  (first: bmesh and mathutils come with it)
import bmesh  # noqa: E402
from mathutils import Vector  # noqa: E402

import owner_look as OL  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)
    if not ok:
        FAILS.append(name)


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    col = bpy.data.collections.new("Roof facets")
    bpy.context.scene.collection.children.link(col)
    return col


def obj(col, name, verts, faces):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    return o


def plane_z(x, y, pitch12, az_deg, z0=3.0):
    """height of a plane falling toward compass bearing az_deg at pitch12 in 12, z0 at the origin"""
    r = math.radians(az_deg)
    d = x * math.sin(r) + y * math.cos(r)
    return z0 - d * pitch12 / 12.0


def displaced():
    o = bpy.data.objects["Roof (displaced)"]
    me = o.data
    dm = me.attributes["dmask"].data
    return o, me, [dm[i].value for i in range(len(me.vertices))]


def dist_to_outline(p, outline):
    best = 1e9
    for i in range(len(outline)):
        a, b = Vector(outline[i]), Vector(outline[(i + 1) % len(outline)])
        d = b - a
        t = max(0.0, min(1.0, (p - a).dot(d) / d.length_squared))
        best = min(best, (a + d * t - p).length)
    return best


def test_seam():
    col = reset()
    # one 10 x 8 m plane, 4/12 falling south, cut as a fan of slivers from one corner, plus a T-junction on an internal edge
    P = lambda x, y: Vector((x, y, plane_z(x, y, 4, 180)))   # noqa: E731
    outline = [P(0, 0), P(10, 0), P(10, 8), P(0, 8)]
    pts = [P(0, 0), P(10, 0), P(10, 2), P(10, 4), P(10, 6), P(10, 8), P(0, 8)]
    faces = [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 5), (0, 5, 6)]
    # T-junction: split face (0,3,4) by a vertex on the edge 0-4 only on one side
    m = (pts[0] + pts[4]) / 2
    pts.append(m)                                                         # index 7 lies on edge 0-4
    faces = [(0, 1, 2), (0, 2, 3), (0, 3, 7), (7, 3, 4), (0, 4, 5), (0, 5, 6)]
    obj(col, "Roof F1", pts, faces)
    sc = bpy.context.scene
    info = OL.apply_roof_displacement(bpy, sc, HERE)
    o, me, dm = displaced()
    bad = [i for i, v in enumerate(me.vertices) if dm[i] < 1.0 and dist_to_outline(Vector(v.co), outline) > 0.021]
    check("F1 guard band only on the plane outline (no seam along internal edges)", not bad, f"{len(bad)} inner vertices with dmask<1")
    check("F1 T-junction welded", info["rebuild"]["t_junctions_fixed"] >= 1, f"fixed {info['rebuild']['t_junctions_fixed']}")
    tri_ok = all(len(p.vertices) <= 4 for p in me.polygons)
    check("F1 interior re-triangulated (no n-gons left for Cycles to fan)", tri_ok)


def test_coplanar_split():
    col = reset()
    P = lambda x, y: Vector((x, y, plane_z(x, y, 6, 90)))   # noqa: E731
    # two facets on ONE plane, touching only through a T-junction (vertex of B on the edge of A)
    obj(col, "Roof A", [P(0, 0), P(6, 0), P(6, 6), P(0, 6)], [(0, 1, 2, 3)])
    obj(col, "Roof B", [P(0, 6), P(3, 6), P(3, 9), P(0, 9)], [(0, 1, 2, 3)])
    info = OL.apply_roof_displacement(bpy, bpy.context.scene, HERE)
    groups = info["rebuild"]["plane_groups"]
    check("F1b coplanar facets are one plane group", len(groups) == 1, str(groups))
    outline = [P(0, 0), P(6, 0), P(6, 6), P(3, 6), P(3, 9), P(0, 9)]
    o, me, dm = displaced()
    bad = [i for i, v in enumerate(me.vertices) if dm[i] < 1.0 and dist_to_outline(Vector(v.co), outline) > 0.021]
    check("F1b no guard band along the split", not bad, f"{len(bad)} vertices")


def test_courses():
    col = reset()
    planes = {"N gable": (4, 0), "S gable": (4, 180), "45 deg": (8, 45), "low 2/12": (2, 300)}
    for k, (p12, az) in planes.items():
        r = math.radians(az)
        c = Vector((math.sin(r), math.cos(r), 0)) * 30            # well apart from each other
        e = Vector((math.cos(r), -math.sin(r), 0))                 # the eave direction (horizontal, across the fall)
        f = Vector((math.sin(r), math.cos(r), 0))                  # the fall direction
        corners = [c - e * 4, c + e * 4, c + e * 4 - f * 5, c - e * 4 - f * 5]
        pts = [Vector((q.x, q.y, plane_z(q.x - c.x, q.y - c.y, p12, az, 5.0))) for q in corners]
        obj(col, "Roof " + k, pts, [(0, 3, 2, 1)])               # counter-clockwise from above: the normal points up
    info = OL.apply_roof_displacement(bpy, bpy.context.scene, HERE)
    check("F2 all 4 test planes are roof planes (the test is not vacuous)", len(info["uv_check"]) == 4 and len(info["facets"]) == 4,
          f"{len(info['facets'])} facets, {len(info['uv_check'])} checked")
    o, me, dm = displaced()
    uv = me.uv_layers["UVMap"].data
    worst_u, worst_v = 0.0, 0.0
    for poly in me.polygons:
        ls = list(poly.loop_indices)
        for i in range(len(ls)):
            a, b = ls[i], ls[(i + 1) % len(ls)]
            va, vb = Vector(me.vertices[me.loops[a].vertex_index].co), Vector(me.vertices[me.loops[b].vertex_index].co)
            if (vb - va).length < 0.05:
                continue
            du, dv = uv[b].uv[0] - uv[a].uv[0], uv[b].uv[1] - uv[a].uv[1]
            dz = vb.z - va.z
            if abs(dz) < 1e-6:                                      # a level edge (an eave or a course line): v must not change
                worst_u = max(worst_u, abs(dv))
            elif dz > 0.05:                                         # going up the slope: v grows
                worst_v = min(worst_v, dv) if dv < 0 else worst_v
    check("F2 courses parallel to every plane's eave (v constant along level edges)", worst_u < 1e-4, f"worst dv on a level edge {worst_u:.2e} m")
    check("F2 v increases up the slope on every plane", worst_v >= 0.0)
    uvc = info["uv_check"]
    check("F2 lane-E UV frame check (eave angle <= 0.1 deg, 1 UV = 1 m, no shear) on every plane", info["uv_check_ok"],
          str({k: round(v["max_eave_angle_deg"], 4) for k, v in uvc.items()}))


def test_tilted_eave():
    """the office garage plane: its measured eave is not level (drops 0.9 deg): the courses must follow the eave, not the level contour"""
    col = reset()
    tilt = math.radians(0.9)
    e = Vector((math.cos(tilt), 0, -math.sin(tilt)))            # the eave line, falling 0.9 deg toward +x
    up = Vector((0, 1, 0)) * math.cos(math.radians(18)) + Vector((0, 0, 1)) * math.sin(math.radians(18))
    up = (up - e * up.dot(e)).normalized()                       # up the slope, inside the plane, perpendicular to the eave
    o = Vector((0, 0, 3))
    pts = [o, o + e * 8.4, o + e * 8.4 + up * 5, o + up * 5]
    obj(col, "Roof G", pts, [(0, 1, 2, 3)])
    info = OL.apply_roof_displacement(bpy, bpy.context.scene, HERE)
    o_, me, dm = displaced()
    uv = me.uv_layers["UVMap"].data
    # v along the eave: every loop on the eave line (distance to it < 1 mm) must have the same v
    vs = [uv[li].uv[1] for p in me.polygons for li in p.loop_indices
          if ((Vector(me.vertices[me.loops[li].vertex_index].co) - o) - e * (Vector(me.vertices[me.loops[li].vertex_index].co) - o).dot(e)).length < 1e-3]
    check("F2b courses parallel to a NON-level eave (0.9 deg)", len(vs) >= 2 and max(vs) - min(vs) < 1e-4, f"{len(vs)} eave loops, v spread {max(vs) - min(vs) if vs else -1:.2e} m")
    check("F2b lane-E UV frame check passes on the tilted-eave plane", info["uv_check_ok"], str({k: round(v["max_eave_angle_deg"], 4) for k, v in info["uv_check"].items()}))


def test_skirt():
    reset()
    n = 31
    verts, faces = [], []
    for j in range(n):
        for i in range(n):
            x, y = -30 + 60 * i / (n - 1), -30 + 60 * j / (n - 1)
            verts.append((x, y, 0.05 * y + 0.08 * math.sin(x * 3.1)))      # a 3 m tilt plus a ripple on the edge
    for j in range(n - 1):
        for i in range(n - 1):
            a = j * n + i
            faces.append((a, a + 1, a + n + 1, a + n))
    me = bpy.data.meshes.new("t")
    me.from_pydata(verts, [], faces)
    t = bpy.data.objects.new("Terrain (LiDAR ground)", me)
    bpy.context.scene.collection.objects.link(t)
    before = [tuple(v.co) for v in me.vertices]
    info = OL.add_terrain_skirt(bpy, [t])["terrain_skirt"][0]
    bm = bmesh.new()
    bm.from_mesh(t.data)
    inner_bnd = [e for e in bm.edges if e.is_boundary and max(abs(c) for v in e.verts for c in v.co.xy) < 1000]
    down = [f for f in bm.faces if f.normal.z <= 0]
    bm.free()
    check("F3 skirt welded to the tile (no open edge inside 1 km)", not inner_bnd, f"{len(inner_bnd)} open edges; {info}")
    check("F3 every skirt face faces up", not down, f"{len(down)} faces down")
    check("F3 tile vertices unchanged", [tuple(t.data.vertices[i].co) for i in range(len(before))] == before)


if __name__ == "__main__":
    test_seam()
    test_coplanar_split()
    test_courses()
    test_tilted_eave()
    test_skirt()
    print(f"{'ALL PASS' if not FAILS else 'FAILED: ' + ', '.join(FAILS)}")
    sys.exit(1 if FAILS else 0)
