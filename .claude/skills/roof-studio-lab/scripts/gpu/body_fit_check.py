#!/usr/bin/env python3
"""body_fit_check.py - does the house body sit under the measured roof? (bpy)

    python3 body_fit_check.py MODEL.blend OUT.json

On the bundle's model (after append_body.py + body_apply.py), against the measured roof facets (collection 'Roof facets'):
  * pokes: every visible HouseBody vertex (chimney stacks excluded: they are meant to stand through the roof) with a roof surface straight
    below it within 0.5 m must be under the shingle top (plane + 6 mm). Reported per object: count and the worst height above it (cm).
    Pass = 0 vertices, i.e. trim, barge, gutters and downspouts are 0 cm above the shingles.
  * overhang: for each wall_*.siding, the plan distance of its top vertices from the roof's outer edge (min, median): the walls must sit
    under the overhang (> 0.15 m), never flush with the drip edge.
  * wall tops: the gap from each wall top up to the roof (the body's design value is 0.20 m of rafter + sheathing).
"""
import json
import statistics
import sys

import bpy  # noqa: I001  (first: bmesh and mathutils come with it)
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

SHINGLE_TOP_M = 0.006


def main(model, out):
    bpy.ops.wm.open_mainfile(filepath=model)
    bm = bmesh.new()
    for o in bpy.data.collections["Roof facets"].objects:
        if o.type != "MESH" or o.name.endswith(("(displaced)", "(render)")):
            continue
        t = bmesh.new()
        t.from_mesh(o.data)
        t.transform(o.matrix_world)
        me = bpy.data.meshes.new("t")
        t.to_mesh(me)
        bm.from_mesh(me)
        t.free()
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.002)
    bvh = BVHTree.FromBMesh(bm)
    bnd = [(e.verts[0].co.copy(), e.verts[1].co.copy()) for e in bm.edges if len(e.link_faces) == 1]

    def d2(p, a, b):
        a2, b2, p2 = a.xy, b.xy, p.xy
        d = b2 - a2
        t = max(0.0, min(1.0, (p2 - a2).dot(d) / d.length_squared)) if d.length_squared else 0.0
        return (a2 + d * t - p2).length
    pokes, walls = {}, []
    for o in bpy.data.collections["HouseBody"].objects:
        if o.type != "MESH" or o.hide_render or o.name.startswith(("chimney", "ground_patch")):
            continue
        mw = o.matrix_world
        P = [mw @ v.co for v in o.data.vertices]
        for p in P:
            h = bvh.ray_cast(p + Vector((0, 0, 0.02)), Vector((0, 0, -1)), 0.52)
            if h[0] is not None and p.z - h[0].z - SHINGLE_TOP_M > 0:
                r = pokes.setdefault(o.name, {"vertices": 0, "max_cm": 0.0})
                r["vertices"] += 1
                r["max_cm"] = max(r["max_cm"], round((p.z - h[0].z - SHINGLE_TOP_M) * 100, 2))
        if o.name.startswith("wall_") and o.name.endswith(".siding") and P:
            top = max(p.z for p in P)
            tops = [p for p in P if p.z > top - 1.5]
            ins = [min(d2(p, a, b) for a, b in bnd) for p in tops]
            gaps = []
            for p in tops:
                h = bvh.ray_cast(p + Vector((0, 0, -0.01)), Vector((0, 0, 1)), 20)
                if h[0] is not None:
                    gaps.append(h[0].z - p.z)
            walls.append({"wall": o.name, "inset_from_roof_edge_m": {"min": round(min(ins), 3), "median": round(statistics.median(ins), 3)},
                          "roof_above_wall_top_m": {"min": round(min(gaps), 3), "max": round(max(gaps), 3)} if gaps else None})
    res = {"pokes_above_shingles": pokes, "pokes_ok": not pokes, "shingle_top_m": SHINGLE_TOP_M, "walls": walls,
           "overhang_ok": all(w["inset_from_roof_edge_m"]["min"] > 0.15 for w in walls),
           "wall_tops_ok": all(w["roof_above_wall_top_m"] and w["roof_above_wall_top_m"]["min"] >= 0.15 for w in walls),
           "excluded": "chimney stacks (they stand through the roof by design), the hidden ground_patch"}
    res["ok"] = res["pokes_ok"] and res["overhang_ok"] and res["wall_tops_ok"]
    json.dump(res, open(out, "w"), indent=1)
    print("body_fit_check:", json.dumps({k: res[k] for k in ("ok", "pokes_ok", "overhang_ok", "wall_tops_ok")}), json.dumps(pokes))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.exit(main(a[0], a[1]))
