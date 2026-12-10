#!/usr/bin/env python3
"""trim_fix.py - bundle time (v4.2, render fault B of rj-ab9b88): no eave trim on a roof-to-wall edge. bpy.

    python3 trim_fix.py MODEL.blend FACETS.json OUT_REPORT.json

The office garage plane has a 1.9 m level edge 1.3 m above its own eave, where it meets the house's east gable line (the measure lane's
'raised-eave-edge' flag: a roof-to-wall junction, wall flashing in reality). The house body lane's builder put an eave fascia, soffit
and gutter on it; in plan it continues the house's east rake straight past the garage/main junction and reads as a free-floating trim
stub: the pure-white GUTTER, hanging past the edge with a free end. Here every HouseBody gutter whose parent roof edge is such a
RAISED eave is removed, with its end pieces and any downspout hanging from it. The fascia and soffit on that edge stay: they are the edge's
closure (without them a 0.2 m x 0.3 m slot opens between the raised edge and the inset wall, seen as a dark gap: tried and rejected).
Nothing else is touched. The model is saved in place.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
import bmesh  # noqa: E402
import numpy as np  # noqa: E402

import trim_common as T  # noqa: E402

TRIM_OBJECTS = ("gutters",)      # fascia and soffit stay: they close the 0.2 x 0.3 m opening between that edge and the inset wall


def seg_dist3(p, a, b):
    d = b - a
    L2 = float(d @ d)
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, float((p - a) @ d) / L2))
    return float(np.linalg.norm(a + d * t - p))


def main(model, facets_p, out):
    bpy.ops.wm.open_mainfile(filepath=model)
    fac = json.load(open(facets_p))
    chains = T.roof_chains(fac["edges"])
    raised = [c for c in chains if c["raised"]]
    rep = {"raised_eave_edges": [{"a": [round(x, 2) for x in c["a"]], "b": [round(x, 2) for x in c["b"]], "length_m": round(c["length_m"], 2),
                                  "facets": c["facets"]} for c in raised], "removed": []}
    gone_segments = []
    for name in TRIM_OBJECTS:
        ob = bpy.data.objects.get(name)
        if ob is None or not raised:
            continue
        els = T.elements(ob)
        kill = set()
        for el in els:
            ch, info = T.match_chain(el, chains, ("eave", "rake"), max_plan_m=0.4)
            if ch is not None and ch["raised"]:
                kill.update(i for part in el["parts"] for i in part)
                gone_segments.append((el["a"], el["b"]))
                rep["removed"].append({"object": name, "length_m": round(el["length_m"], 2), "from": [round(x, 2) for x in el["a"]],
                                       "to": [round(x, 2) for x in el["b"]]})
        # the small closer pieces at the removed boards' ends (end caps, mitres): short parts within 0.2 m of a removed board's axis
        for P, idx in T.loose_parts(ob):
            if set(idx) & kill:
                continue
            ext = float(np.max(np.ptp(P, axis=0)))
            if ext < 0.35 and any(seg_dist3(P.mean(0), a, b) < 0.2 for a, b in gone_segments) and \
                    all(T.plan_dist_to_segment(P.mean(0), c["a"], c["b"]) > 0.05 for c in chains if not c["raised"] and c["kind"] in ("eave", "rake")):
                kill.update(idx)
                rep["removed"].append({"object": name, "closer_piece_at": [round(x, 2) for x in P.mean(0)]})
        if kill:
            bm = bmesh.new()
            bm.from_mesh(ob.data)
            bm.verts.ensure_lookup_table()
            bmesh.ops.delete(bm, geom=[bm.verts[i] for i in sorted(kill)], context="VERTS")
            bm.to_mesh(ob.data)
            bm.free()
            ob.data.update()
    ds = bpy.data.objects.get("downspouts")
    if ds is not None and gone_segments:
        kill = set()
        for P, idx in T.loose_parts(ds):
            top = P[np.argmax(P[:, 2])]
            if any(seg_dist3(top, a, b) < 0.4 for a, b in gone_segments):
                kill.update(idx)
                rep["removed"].append({"object": "downspouts", "top": [round(x, 2) for x in top]})
        if kill:
            bm = bmesh.new()
            bm.from_mesh(ds.data)
            bm.verts.ensure_lookup_table()
            bmesh.ops.delete(bm, geom=[bm.verts[i] for i in sorted(kill)], context="VERTS")
            bm.to_mesh(ds.data)
            bm.free()
    json.dump(rep, open(out, "w"), indent=1)
    print("trim_fix:", json.dumps({"raised_edges": len(raised), "removed": len(rep["removed"])}))
    bpy.ops.wm.save_as_mainfile(filepath=model, compress=False, relative_remap=False)
    return 0


if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.exit(main(*a[:3]))
