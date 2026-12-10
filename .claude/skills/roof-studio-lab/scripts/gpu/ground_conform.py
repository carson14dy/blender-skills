#!/usr/bin/env python3
"""ground_conform.py - put the house body's re-estimated bare earth INTO the terrain mesh (one welded surface), instead of cutting a
hole in the terrain and filling it with the body's loose 0.9 m patch cells.

    python3 ground_conform.py MODEL.blend BODY.json --terrain 'Terrain (LiDAR ground)' [--shift-xy DX DY] [--band 1.2] [--out MODEL.blend]
    (bpy; run AFTER the house-body lane's append_body.py WITHOUT --terrain, i.e. with the full terrain and the ground_patch object)

Why (render fault 3, rj-e72a46 and the Missoula office): append_body --terrain deletes the terrain triangles whose centre is inside the
patch polygon and the patch (477 separate flat 0.9 m quads, no shared vertices) fills the hole. The hole outline is a sawtooth and the
cells are stepped, so the renders show a jagged earth/grass edge with black cracks (the apron 3 m below shows through) and steps.

What it does (the body itself is not edited; the ground_patch object stays in the file, hidden from render and viewport):
  * terrain vertices inside the patch polygon get the patch height, linearly interpolated between the patch cell centres (the body
    lane's re-estimated bare earth, the same numbers, without the steps);
  * in a band of --band metres outside the polygon the height blends (smoothstep) from that estimate back to the raw LiDAR terrain;
  * objects draped on the raw terrain (Site collection, e.g. 'rock bed (draped)') move with the ground under them;
  * reports the largest change and the clearance of every wall/foundation bottom (a bottom above the new ground would float).
"""
import argparse
import json
import math
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def smoothstep(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("body_json")
    ap.add_argument("--terrain", default="Terrain (LiDAR ground)")
    ap.add_argument("--shift-xy", nargs=2, type=float, default=[0.0, 0.0])
    ap.add_argument("--band", type=float, default=1.2)
    ap.add_argument("--out")
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
    from shapely.geometry import Point, Polygon
    bpy.ops.wm.open_mainfile(filepath=a.model)
    body = json.load(open(a.body_json))
    dx, dy = a.shift_xy
    poly = Polygon([(x + dx, y + dy) for x, y in body["ground_patch_polygon_xy"]])
    ter = bpy.data.objects[a.terrain]
    patch = bpy.data.objects.get("ground_patch")
    if patch is None:
        print("ground_conform: no ground_patch object (append_body.py must run first, without --terrain)", file=sys.stderr)
        return 2
    pm = patch.matrix_world
    C = np.array([tuple(pm @ p.center) for p in patch.data.polygons])
    lin = LinearNDInterpolator(C[:, :2], C[:, 2])
    near = NearestNDInterpolator(C[:, :2], C[:, 2])

    def est(xy):
        z = lin(xy)
        bad = np.isnan(z)
        if bad.any():
            z[bad] = near(xy[bad])
        return z
    tm = ter.matrix_world
    tmi = tm.inverted()
    V = np.array([tuple(tm @ v.co) for v in ter.data.vertices])
    raw_tree = BVHTree.FromPolygons([Vector(v) for v in V], [tuple(p.vertices) for p in ter.data.polygons])
    xy = V[:, :2]
    # signed distance to the polygon: <= 0 inside
    bnd = poly.exterior
    near_mask = (xy[:, 0] > poly.bounds[0] - a.band - 1) & (xy[:, 0] < poly.bounds[2] + a.band + 1) & \
                (xy[:, 1] > poly.bounds[1] - a.band - 1) & (xy[:, 1] < poly.bounds[3] + a.band + 1)
    idx = np.nonzero(near_mask)[0]
    dist = np.full(len(V), np.inf)
    inside = np.zeros(len(V), bool)
    for i in idx:
        p = Point(xy[i, 0], xy[i, 1])
        inside[i] = poly.contains(p)
        dist[i] = 0.0 if inside[i] else bnd.distance(p)

    def new_z(xy_, zraw, inside_, dist_):
        w = np.where(inside_, 1.0, smoothstep(1.0 - dist_ / a.band))
        w = np.where(np.isfinite(dist_), w, 0.0)
        out = zraw.copy()
        m = w > 0
        if m.any():
            out[m] = w[m] * est(xy_[m]) + (1 - w[m]) * zraw[m]
        return out
    Z = new_z(xy, V[:, 2], inside, dist)
    dz = Z - V[:, 2]
    for i in np.nonzero(np.abs(dz) > 0)[0]:
        w = Vector((V[i, 0], V[i, 1], Z[i]))
        ter.data.vertices[i].co = tmi @ w
    ter.data.update()
    # draped site objects follow the ground under them
    moved = {}
    site = bpy.data.collections.get("Site")
    for o in (site.objects if site else []):
        if o is ter or o.type != "MESH":
            continue
        om, omi = o.matrix_world, o.matrix_world.inverted()
        P = np.array([tuple(om @ v.co) for v in o.data.vertices])
        if not len(P):
            continue
        zr = np.array([(raw_tree.ray_cast(Vector((p[0], p[1], 1e4)), Vector((0, 0, -1)))[0] or Vector((0, 0, p[2]))).z for p in P])
        ins = np.array([poly.contains(Point(p[0], p[1])) for p in P])
        ds = np.array([0.0 if k else bnd.distance(Point(p[0], p[1])) for p, k in zip(P, ins)])
        zn = new_z(P[:, :2], zr, ins, ds)
        d = zn - zr
        for i in np.nonzero(np.abs(d) > 0)[0]:
            o.data.vertices[i].co = omi @ Vector((P[i, 0], P[i, 1], P[i, 2] + d[i]))
        o.data.update()
        moved[o.name] = round(float(np.abs(d).max()), 3)
    patch.hide_render = True
    patch.hide_viewport = True
    # clearance: every foundation (wall_*.concrete) bottom must be at or below the new ground (else it floats)
    new_tree = BVHTree.FromPolygons([tm @ v.co for v in ter.data.vertices], [tuple(p.vertices) for p in ter.data.polygons])
    worst = []
    col = bpy.data.collections.get("HouseBody")
    for o in (col.objects if col else []):
        if o.type != "MESH" or o.hide_render or not (o.name.startswith("wall_") and o.name.endswith(".concrete")):
            continue
        W = [o.matrix_world @ v.co for v in o.data.vertices]
        zb = min(w.z for w in W)
        for w in W:
            if w.z > zb + 0.05:
                continue
            h = new_tree.ray_cast(Vector((w.x, w.y, 1e4)), Vector((0, 0, -1)))
            if h[0] is not None:
                worst.append((o.name, float(w.z - h[0].z)))
    worst.sort(key=lambda r: -r[1])
    rep = {"terrain_vertices_changed": int((np.abs(dz) > 1e-6).sum()), "max_abs_change_m": round(float(np.abs(dz).max()), 3),
           "inside_polygon": int(inside.sum()), "band_m": a.band, "draped_moved_max_m": moved,
           "wall_bottom_above_ground_worst_m": [(n, round(v, 3)) for n, v in worst[:5]],
           "floating_wall_bottoms": [(n, round(v, 3)) for n, v in worst if v > 0.01],
           "ground_patch": "hidden from render and viewport (kept in the file)"}
    print("ground_conform:", json.dumps(rep))
    if a.report:
        json.dump(rep, open(a.report, "w"), indent=1)
    bpy.ops.wm.save_as_mainfile(filepath=a.out or a.model, compress=False, relative_remap=False)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]))
