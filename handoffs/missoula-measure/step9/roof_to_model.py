#!/usr/bin/env python3
"""Write a property-model-pipeline model.json from a Missoula desk roof.json, so the render bundle's roof is exactly the desk roof (same faces, same areas,
same valleys, no wall pieces): the facets are the roof.json planes, the walls go straight down from its outer edges (eaves and rakes), the edges are its edges.

    python3 roof_to_model.py ROOF_JSON JOB_DIR [RASTERS_NPZ GROUND_M]   # keeps wings / ground / site from JOB_DIR/model.json if there is one

With RASTERS_NPZ (X, Y local metres and dtm, NAVD88 m) and GROUND_M (the local z = 0 height) each wall goes down to the bare earth 1 to 3 m outside it, not to a flat z = 0:
the office's back (north) side is a walkout about 2 m below the median ground.
"""
import json
import math
import sys

import numpy as np


def main(roof_path, job, npz=None, ground=None):
    R = np.load(npz) if npz else None
    doc = json.load(open(roof_path, encoding="utf-8"))
    try:
        old = json.load(open(job + "/model.json", encoding="utf-8"))
    except OSError:
        old = {}
    facets = []
    for p in doc["planes"]:
        q = np.array(p["polygon"])
        A = np.column_stack([q[:, 0], q[:, 1], np.ones(len(q))])
        a, b, c = np.linalg.lstsq(A, q[:, 2], rcond=None)[0]
        facets.append({"id": "F%d" % (p["id"] + 1), "wings": [], "plane": [float(a), float(b), float(c)],
                       "polygons": [{"outer": [list(map(float, v)) for v in p["polygon"]], "holes": []}],
                       "pitch_rise_per_12": float(p["pitchIn12"]), "azimuth": float(p["azimuthDeg"] or 0.0),
                       "area_m2": float(p["areaM2"]), "hidden_from_above": False})
    walls, edges = [], []
    for e in doc["edges"]:
        kind = {"step_flashing": "sidewall"}.get(e["type"], e["type"])
        if kind == "top":
            continue
        edges.append({"kind": kind, "facets": ["F%d" % (i + 1) for i in e["planes"]], "p0": e["a"], "p1": e["b"], "length_m": float(e["lengthM"])})
        if e["type"] in ("eave", "rake"):
            a, b = e["a"], e["b"]
            bearing = (math.degrees(math.atan2(-(b[1] - a[1]), b[0] - a[0])) + 90.0) % 360.0
            base = 0.0
            if R is not None:
                t = np.array([b[0] - a[0], b[1] - a[1]])
                L = float(np.hypot(*t))
                t /= L
                out = np.array([t[1], -t[0]])
                mid = np.array([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2])
                cx, cy = np.mean([v[0] for p in doc["planes"] for v in p["polygon"]]), np.mean([v[1] for p in doc["planes"] for v in p["polygon"]])
                if (mid - np.array([cx, cy])) @ out < 0:
                    out = -out
                rel_x, rel_y = R["X"].ravel() - mid[0], R["Y"].ravel() - mid[1]
                al, di = rel_x * t[0] + rel_y * t[1], rel_x * out[0] + rel_y * out[1]
                sel = (np.abs(al) <= L / 2) & (di >= 1.0) & (di <= 3.0) & np.isfinite(R["dtm"].ravel())
                if sel.sum() >= 3:
                    base = float(np.median(R["dtm"].ravel()[sel]) - ground)
            walls.append({"wing": "M", "side": "outer", "bearing": bearing, "base_z": base, "profile": [a, b], "bottom": [[a[0], a[1], base], [b[0], b[1], base]],
                          "area_exposed_m2": float(np.hypot(b[0] - a[0], b[1] - a[1]) * ((a[2] + b[2]) / 2.0 - base))})
    out = dict(old, facets=facets, walls=walls, edges=edges)
    out.setdefault("wings", [])
    out.setdefault("ground", None)
    json.dump(out, open(job + "/model.json", "w"), indent=1)
    print("model.json written: %d facets, %d walls, %d edges, roof %.2f m2" % (len(facets), len(walls), len(edges), sum(f["area_m2"] for f in facets)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None, float(sys.argv[4]) if len(sys.argv) > 4 else None)
