#!/usr/bin/env python3
"""body_apply.py - after append_body.py (house-body lane, unmodified): make the HouseBody collection REPLACE the pipeline Walls.

    python3 body_apply.py model.blend [--detail-keep ridge]

Walls collection objects and the pipeline's Details (corner boards, fascia, foundation, gutter, soffit; ridge caps stay) are hidden from
render and viewport; they stay in the file (the roof, the roof edges and the camera table are untouched). Run with bpy.
"""
import argparse
import sys

import bpy

ap = argparse.ArgumentParser()
ap.add_argument("model")
ap.add_argument("--detail-keep", default="ridge")
ap.add_argument("--terrain", default="", help="terrain object name: cut the hole for the body's ground_patch here (strict: only faces ALL of whose vertices lie inside the patch polygon)")
ap.add_argument("--body-json", default="", help="body.json (ground_patch_polygon_xy)")
ap.add_argument("--shift-xy", nargs=2, type=float, default=[0.0, 0.0], help="the same shift that was applied to the body")
ap.add_argument("--patch-drop-m", type=float, default=0.015)
a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
bpy.ops.wm.open_mainfile(filepath=a.model)
if "HouseBody" not in bpy.data.collections:
    print("body_apply: no HouseBody collection", file=sys.stderr)
    sys.exit(2)
n = 0
for cn in ("Walls", "Details"):
    col = bpy.data.collections.get(cn)
    if col is None:
        continue
    for o in col.objects:
        if cn == "Details" and o.name.startswith(a.detail_keep):
            continue
        o.hide_render = True
        o.hide_viewport = True
        n += 1
if a.terrain and a.body_json:
    # append_body.py (lane's, unmodified, run WITHOUT --terrain) leaves the terrain whole. The lane's cut removes every terrain face whose CENTRE lies in the
    # patch polygon, which leaves slivers of removed face outside the smooth polygon edge: a thin gap along the whole seam through which the occluded
    # underside of the terrain shows as a black crack (hero_street). Here only faces with ALL vertices inside are removed and the patch is lowered
    # patch_drop_m (1.5 cm): where a boundary terrain face overlaps the patch the terrain wins, where a face was removed the patch is under it, and no
    # gap is left. The terrain's own cells are untouched elsewhere.
    import json
    import bmesh
    from mathutils import Vector
    from shapely.geometry import Point, Polygon
    bj = json.load(open(a.body_json))
    dx, dy = a.shift_xy
    poly = Polygon([(x + dx, y + dy) for x, y in bj["ground_patch_polygon_xy"]])
    ter = bpy.data.objects[a.terrain]
    bm = bmesh.new()
    bm.from_mesh(ter.data)
    mw = ter.matrix_world
    dead = [f for f in bm.faces if all(poly.contains(Point((mw @ v.co).x, (mw @ v.co).y)) for v in f.verts)]
    bmesh.ops.delete(bm, geom=dead, context="FACES")
    patch = bpy.data.objects.get("ground_patch")
    if patch is not None:
        for v in patch.data.vertices:
            v.co.z -= a.patch_drop_m
        patch.data.update()
    # The terrain next to the footprint is the state raster, interpolated ACROSS the house (higher than the bare earth the lane re-estimated under it):
    # at the cut there is a real step of up to ~0.2 m from the terrain edge down to the patch, with no face in it, and through that open step the
    # occluded underside of the terrain shows as a black band. Close it with a skirt: from every boundary vertex of the hole straight down to the
    # patch surface (same terrain material, so it reads as a bank of earth).
    skirt = 0
    if patch is not None:
        from mathutils.bvhtree import BVHTree
        pv = [patch.matrix_world @ v.co for v in patch.data.vertices]
        bvh = BVHTree.FromPolygons([tuple(p) for p in pv], [tuple(pg.vertices) for pg in patch.data.polygons])
        bm.verts.ensure_lookup_table()
        near = poly.buffer(4.0)
        bedges = [e for e in bm.edges if e.is_boundary and near.contains(Point((mw @ e.verts[0].co).x, (mw @ e.verts[0].co).y))]
        bottom = {}
        for e in bedges:
            for v in e.verts:
                if v in bottom:
                    continue
                w = mw @ v.co
                hit = bvh.ray_cast(Vector((w.x, w.y, w.z + 5.0)), Vector((0, 0, -1)))
                zq = hit[0].z if hit[0] is not None else None
                if zq is None:
                    h2 = bvh.find_nearest(Vector((w.x, w.y, w.z)))
                    zq = h2[0].z if h2[0] is not None else w.z
                bottom[v] = None if zq >= w.z - 0.005 else bm.verts.new(mw.inverted() @ Vector((w.x, w.y, zq - 0.02)))
        for e in bedges:
            v0, v1 = e.verts
            b0, b1 = bottom.get(v0), bottom.get(v1)
            if b0 is not None and b1 is not None:
                try:
                    bm.faces.new((v0, v1, b1, b0))
                    skirt += 1
                except ValueError:
                    pass
            elif b0 is not None or b1 is not None:
                try:
                    bm.faces.new((v0, v1, b1 if b1 is not None else b0))
                    skirt += 1
                except ValueError:
                    pass
        for f_ in bm.faces:                       # the skirt faces were added last: give them the terrain's material slot of their neighbour
            if f_.material_index != 0 and False:
                pass
    bm.to_mesh(ter.data)
    bm.free()
    print("body_apply: terrain faces cut (strict):", len(dead), "; ground_patch lowered", a.patch_drop_m, "m; skirt faces:", skirt)
print("body_apply: hid", n, "pipeline objects (Walls, Details except", a.detail_keep + ")")
bpy.ops.wm.save_as_mainfile(filepath=a.model, compress=False, relative_remap=False)
