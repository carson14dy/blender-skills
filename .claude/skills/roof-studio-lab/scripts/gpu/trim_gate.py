#!/usr/bin/env python3
"""trim_gate.py - the v4.2 trim / accessory gate (the coordinator's review of rj-ab9b88). CPU, bpy, a few seconds.

    python3 trim_gate.py MODEL.blend FACETS.json OUT.json [--overhang 0.3048]     exit 0 = PASS, 1 = FAIL

Checks every trim element on the scene the beauty renders see (the bundle model + the render-time ridge caps of owner_look):
  T1 parent edge: every ridge cap, fascia / barge board and gutter lies within 2 cm (plan) of its parent roof-edge line (it touches the
     line within 2 cm, or its faces straddle it), and stands no further beyond the roof edge than a fascia (10 cm) or gutter (25 cm) does; an element that no eave, rake or ridge line
     claims (a free-floating board) fails; a gutter on a RAISED eave (a roof-to-wall junction) fails (fascia and soffit there are the edge's closure).
  T2 ends: no element extends more than overhang + 2 cm past its parent edge's end points.
  T3 floating ends: no element end (the last 3 cm of it) stands more than 1 cm above a roof plane that is not its own parent plane
     (a cap that stops in mid-air over the main roof, a board over a lower roof).
  T4 water table: the foundation / water-table line (foundation_grade_line) has at most 3 steps per wall (level runs; a step = a change
     of more than 3 cm between neighbouring runs).
Soffits are checked by T2 and T3 only (they reach in to the wall by design).
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
import bmesh  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

import owner_look as OL  # noqa: E402
import rg_common as C  # noqa: E402
import trim_common as T  # noqa: E402

OFFSET_M = 0.02
END_TOL_M = 0.02
FLOAT_M = 0.01
SHINGLE_M = 0.006
MAX_STEPS = 3


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("facets")
    ap.add_argument("out")
    ap.add_argument("--overhang", type=float, default=0.3048)
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.model)
    sc = bpy.context.scene
    fac = json.load(open(a.facets))
    chains = T.roof_chains(fac["edges"])
    centres = {f["id"]: np.array(f["centre"]) for f in fac["facets"]}
    caps_info = OL.build_ridge_caps(bpy, sc)                    # the caps exactly as the beauty renders build them
    roofs = OL._roof_objects(bpy)
    bm, _, _ = C.merged_bmesh(roofs)
    res = C.roof_facets(bm)
    bm.faces.ensure_lookup_table()
    trees = {}
    for f in res["facets"]:
        vs = []
        polys = []
        for i in f["faces"]:
            base = len(vs)
            vs += [v.co.copy() for v in bm.faces[i].verts]
            polys.append(tuple(range(base, len(vs))))
        trees[f["id"]] = (BVHTree.FromPolygons(vs, polys), Vector(f["normal"]).normalized(), Vector(f["centre"]))
    bm.free()
    fails, rows = [], []
    lim_end = a.overhang + END_TOL_M
    OUT_MAX = {"fascia_soffit.trim": 0.10, "gutters": 0.25}     # how far a board's outermost face may stand beyond the roof edge
    specs = [("Ridge caps (render)", ("ridge",), True), ("fascia_soffit.trim", ("eave", "rake"), True), ("gutters", ("eave",), True),
             ("fascia_soffit.soffit", ("eave", "rake"), False)]
    for name, kinds, check_offset in specs:
        ob = bpy.data.objects.get(name)
        if ob is None or ob.hide_render:
            continue
        for el in T.elements(ob):
            if el["length_m"] < 0.35 or abs(el["ax"][2]) > 0.7:      # closers, end caps, vertical pieces: checked through their boards
                continue
            ch, info = T.match_chain(el, chains, kinds, max_plan_m=0.45 if not check_offset else 0.35, facet_centres=centres)
            row = {"object": name, "length_m": round(el["length_m"], 2), "from": [round(x, 2) for x in el["a"]], "to": [round(x, 2) for x in el["b"]]}
            if ch is None:
                row["fail"] = "T1 no parent roof edge (free-floating)"
                fails.append(row)
                rows.append(row)
                continue
            row.update({"parent": ch["kind"] + (" RAISED" if ch["raised"] else ""), "parent_length_m": round(ch["length_m"], 2),
                        **{k: round(v, 3) for k, v in info.items()}})
            if ch["raised"] and name == "gutters":                # fascia + soffit are that edge's closure; a gutter there is the floating stub
                row["fail"] = "T1 gutter on a raised eave (roof-to-wall junction)"
            elif ch["raised"]:
                pass
            elif check_offset and ch["kind"] == "ridge" and info["min_plan_offset_m"] > OFFSET_M:
                row["fail"] = "T1 %.3f m from its ridge line (> %.2f)" % (info["min_plan_offset_m"], OFFSET_M)
            elif check_offset and ch["kind"] != "ridge" and not (info["inner_face_signed_m"] <= 0.0 <= info["outer_face_signed_m"]
                                                                 or info["min_plan_offset_m"] <= OFFSET_M):
                row["fail"] = "T1 %.3f m from its parent edge line (> %.2f, and it does not straddle it)" % (info["min_plan_offset_m"], OFFSET_M)
            elif check_offset and ch["kind"] != "ridge" and info["outer_face_signed_m"] > OUT_MAX[name]:
                row["fail"] = "T1 stands %.3f m beyond the roof edge (> %.2f)" % (info["outer_face_signed_m"], OUT_MAX[name])
            elif max(info["overrun_start_m"], info["overrun_end_m"]) > lim_end:
                row["fail"] = "T2 runs %.3f m past its edge end (> overhang + %.2f = %.3f)" % (max(info["overrun_start_m"], info["overrun_end_m"]), END_TOL_M, lim_end)
            # T3 floating ends: the last 3 cm of the element at each end, against every roof plane that is not its parent's
            if "fail" not in row:
                t = (el["P"] - el["a"]) @ el["ax"]
                for end_sel in (t < 0.03, t > el["length_m"] - 0.03):
                    worst = -1.0
                    for p in el["P"][end_sel]:
                        for fid, (tree, n, c) in trees.items():
                            if fid in ch["facets"]:
                                continue
                            h = tree.ray_cast(Vector(p) + Vector((0, 0, 0.02)), Vector((0, 0, -1)), 1.0)
                            if h[0] is not None:
                                worst = max(worst, float(p[2] - h[0].z) - SHINGLE_M)
                    if worst > FLOAT_M:
                        row["fail"] = "T3 an end stands %.3f m above a roof plane that is not its own" % worst
                        break
            if "fail" in row:
                fails.append(row)
            rows.append(row)
    # T4 water table steps per wall
    wt = []
    fl = bpy.data.objects.get("foundation_grade_line")
    walls = [o for o in bpy.data.collections["HouseBody"].objects if o.name.startswith("wall_") and o.name.endswith(".siding") and not o.hide_render] \
        if "HouseBody" in bpy.data.collections else []
    if fl is not None and walls:
        WP = {w.name: np.array([tuple(w.matrix_world @ v.co) for v in w.data.vertices]) for w in walls}
        segs = {}                                               # each wall's plan segment (its siding's long axis)
        for k, W in WP.items():
            c0 = W[:, :2].mean(0)
            ax_ = np.linalg.svd(W[:, :2] - c0, full_matrices=False)[2][0]
            sv = (W[:, :2] - c0) @ ax_
            segs[k] = (c0 + ax_ * sv.min(), c0 + ax_ * sv.max())
        per = {}
        for P, idx in T.loose_parts(fl):
            c = P.mean(0)
            wname = min(segs, key=lambda k: T.plan_dist_to_segment(c, np.append(segs[k][0], 0), np.append(segs[k][1], 0)))
            per.setdefault(wname, []).append(P)
        for wname, parts in per.items():
            W = WP[wname]
            c0 = W[:, :2].mean(0)
            ax = np.linalg.svd(W[:, :2] - c0, full_matrices=False)[2][0]
            nrm = np.array([-ax[1], ax[0]])
            ws = (W[:, :2] - c0) @ ax
            runs = []
            for P in parts:
                sP = (P[:, :2] - c0) @ ax
                if sP.max() - sP.min() < 0.2 or np.max(np.abs((P[:, :2] - c0) @ nrm)) > 0.3 + np.ptp((W[:, :2] - c0) @ nrm) / 2:
                    continue                                    # end faces, corner pieces of the neighbouring walls
                if sP.max() < ws.min() - 0.1 or sP.min() > ws.max() + 0.1:
                    continue
                runs.append((float(sP.min()), float(sP.max()), float((P[:, 2].min() + P[:, 2].max()) / 2), float(np.ptp(P[:, 2]))))
            runs.sort()
            grouped = []                                        # the faces of one ledge run (top, bottom, front, back) -> one run
            for r in runs:
                for g in grouped:
                    ov = min(g[1], r[1]) - max(g[0], r[0])
                    if ov > 0.5 * min(g[1] - g[0], r[1] - r[0]) and abs(g[4] - r[2]) < 0.08:
                        g[0], g[1] = min(g[0], r[0]), max(g[1], r[1])
                        g[5].append(r)
                        break
                else:
                    grouped.append([r[0], r[1], r[2], r[3], r[2], [r]])
            runs = []
            for g in grouped:
                zl = min(x[2] - x[3] / 2 for x in g[5])
                zh = max(x[2] + x[3] / 2 for x in g[5])
                runs.append((g[0], g[1], (zl + zh) / 2, max(x[3] for x in g[5] if x[3] > 0) if any(x[3] > 0 for x in g[5]) else 0.0))
            runs.sort()
            levels = []                                         # in order along the wall; faces of one ledge run (top/front/back) merge
            sloped = 0
            for s0, s1, zm, zr in runs:
                if zr > 0.08:                                   # a ledge that climbs (not level) counts as a step
                    sloped += 1
                if levels and abs(levels[-1][2] - zm) < 0.03 and s0 <= levels[-1][1] + 0.6:
                    levels[-1] = (levels[-1][0], max(levels[-1][1], s1), levels[-1][2])
                elif levels and abs(levels[-1][2] - zm) < 0.03:
                    levels[-1] = (levels[-1][0], s1, levels[-1][2])          # same level across an opening
                else:
                    levels.append((s0, s1, zm))
            steps = max(0, len(levels) - 1) + sloped
            row = {"wall": wname.split(".")[0], "ledge_runs": len(runs), "levels_z": [round(l[2], 3) for l in levels], "sloped_runs": sloped, "steps": steps}
            if steps > MAX_STEPS:
                row["fail"] = "T4 water table steps %d (> %d)" % (steps, MAX_STEPS)
                fails.append(row)
            wt.append(row)
    res_ = {"ok": not fails, "fails": fails, "elements": rows, "water_table": wt, "raised_eave_edges": sum(1 for c in chains if c["raised"]),
            "limits": {"offset_m": OFFSET_M, "fascia_out_max_m": 0.10, "gutter_out_max_m": 0.25, "past_end_m": lim_end, "float_m": FLOAT_M, "max_steps_per_wall": MAX_STEPS},
            "ridge_caps": caps_info.get("ridge_caps")}
    json.dump(res_, open(a.out, "w"), indent=1)
    print("trim_gate:", "PASS" if not fails else "FAIL", json.dumps({"elements": len(rows), "fails": len(fails), "water_table_steps": {r["wall"]: r["steps"] for r in wt}}))
    for f in fails[:12]:
        print("  FAIL", json.dumps(f)[:260])
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]))
