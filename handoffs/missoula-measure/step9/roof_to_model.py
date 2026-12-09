#!/usr/bin/env python3
"""Write a property-model-pipeline model.json from a Missoula desk roof.json, so the render bundle's roof is exactly the desk roof (same faces, same areas,
same valleys, no wall pieces): the facets are the roof.json planes, the walls go straight down from its outer edges (eaves and rakes), the edges are its edges.

    python3 roof_to_model.py ROOF_JSON JOB_DIR [RASTERS_NPZ GROUND_M]   # keeps wings / ground / site from JOB_DIR/model.json if there is one

OVERHANG: the walls stand inside the roof edge, as the framing does (the lidar outline is the roof's drip edge, not the wall line): 0.40 m at an eave and 0.30 m at a rake
(assumed, 12 to 16 in and 12 in typical; the lidar cannot see it, so the bodies shown are Illustrative). Each wall is its roof edge moved in, the corners are the crossing of
neighbouring moved lines, and the top of each wall is the roof plane's height there. Override with env OVERHANG_EAVE_M, OVERHANG_RAKE_M.

With RASTERS_NPZ (X, Y local metres and dtm, NAVD88 m) and GROUND_M (the local z = 0 height) each wall goes down to the bare earth 1 to 3 m outside it, not to a flat z = 0:
the office's back (north) side is a walkout about 2 m below the median ground.
"""
import json
import math
import os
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
    d_eave, d_rake = float(os.environ.get("OVERHANG_EAVE_M", 0.40)), float(os.environ.get("OVERHANG_RAKE_M", 0.30))
    outer = []
    for e in doc["edges"]:
        kind = {"step_flashing": "sidewall"}.get(e["type"], e["type"])
        if kind == "top":
            continue
        edges.append({"kind": kind, "facets": ["F%d" % (i + 1) for i in e["planes"]], "p0": e["a"], "p1": e["b"], "length_m": float(e["lengthM"])})
        if e["type"] in ("eave", "rake"):
            outer.append(e)
    # chain the outer edges into rings (their ends meet exactly), counter-clockwise
    def key(p):
        return (round(p[0], 3), round(p[1], 3))
    ring, used = [], set()
    nxt = {}
    for k, e in enumerate(outer):
        nxt.setdefault(key(e["a"]), []).append((k, 0))
        nxt.setdefault(key(e["b"]), []).append((k, 1))
    order = []
    k0 = 0
    cur_end = None
    k, flip = 0, 0
    while True:
        e = outer[k]
        a, b = (e["a"], e["b"]) if flip == 0 else (e["b"], e["a"])
        order.append((k, a, b))
        used.add(k)
        cand = [(kk, f) for kk, f in nxt.get(key(b), []) if kk not in used and f == 0] + [(kk, 1) for kk, f in nxt.get(key(b), []) if kk not in used and f == 1]
        if not cand:
            break
        k, flip = cand[0]
    if len(order) != len(outer):
        raise SystemExit("the outer edges do not make one ring (%d of %d chained)" % (len(order), len(outer)))
    pts = np.array([[a[0], a[1]] for _, a, _b in order])
    area2 = float(np.sum(pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1]))
    if area2 < 0:      # clockwise: walk it the other way
        order = [(k, b, a) for k, a, b in reversed(order)]
    lines = []
    for k, a, b in order:
        t = np.array([b[0] - a[0], b[1] - a[1]], float)
        t /= np.hypot(*t)
        n_in = np.array([-t[1], t[0]])                       # left of travel, inward for a counter-clockwise ring
        d = d_eave if outer[k]["type"] == "eave" else d_rake
        lines.append((np.array(a[:2], float) + n_in * d, t))
    def meet(l1, l2, v):
        (p1, d1), (p2, d2) = l1, l2
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) < 0.05:      # two edges in line in plan (the two rakes of a gable meet at the ridge end): each moved line passes the moved vertex; use the mean of the two feet
            v = np.array(v[:2], float)
            f1 = p1 + d1 * float((v - p1) @ d1)
            f2 = p2 + d2 * float((v - p2) @ d2)
            return (f1 + f2) / 2.0
        tt = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / den
        return p1 + tt * d1
    planes = {p["id"]: np.array(facets[i]["plane"]) for i, p in enumerate(doc["planes"])}
    from shapely.geometry import Point, Polygon
    polys = {p["id"]: Polygon(p["polygon"]) for p in doc["planes"]}

    def roof_z(p, own):
        """The roof's height over the inset point: the face that covers it (the nearest face when it falls on a border), so two walls meeting at a corner agree."""
        pt = Point(float(p[0]), float(p[1]))
        pid = min(polys, key=lambda k: (0.0 if polys[k].buffer(1e-6).contains(pt) else polys[k].distance(pt) + 1.0, 0 if k == own else 1))
        pl = planes[pid]
        return float(pl[0] * p[0] + pl[1] * p[1] + pl[2])
    corners = [meet(lines[i - 1], lines[i], order[i][1]) for i in range(len(lines))]      # corner i is the start of edge i
    for i, (k, a, b) in enumerate(order):
        e = outer[k]
        p0, p1 = corners[i], corners[(i + 1) % len(corners)]
        top = [[float(p[0]), float(p[1]), roof_z(p, e["planes"][0])] for p in (p0, p1)]
        bearing = (math.degrees(math.atan2(-(p1[1] - p0[1]), p1[0] - p0[0])) + 90.0) % 360.0
        base = 0.0
        if R is not None:
            t = np.array([p1[0] - p0[0], p1[1] - p0[1]])
            L = float(np.hypot(*t))
            t /= L
            out = np.array([t[1], -t[0]])            # right of travel: outward
            mid = (p0 + p1) / 2
            rel_x, rel_y = R["X"].ravel() - mid[0], R["Y"].ravel() - mid[1]
            al, di = rel_x * t[0] + rel_y * t[1], rel_x * out[0] + rel_y * out[1]
            sel = (np.abs(al) <= L / 2) & (di >= 1.0) & (di <= 3.0) & np.isfinite(R["dtm"].ravel())
            if sel.sum() >= 3:
                base = float(np.median(R["dtm"].ravel()[sel]) - ground)
        L = float(np.hypot(p1[0] - p0[0], p1[1] - p0[1]))
        walls.append({"wing": "M", "side": "outer", "bearing": bearing, "base_z": base, "profile": top,
                      "bottom": [[top[0][0], top[0][1], base], [top[1][0], top[1][1], base]],
                      "area_exposed_m2": float(L * ((top[0][2] + top[1][2]) / 2.0 - base)),
                      "inset_m": d_eave if e["type"] == "eave" else d_rake, "edge": e["type"]})
    out = dict(old, facets=facets, walls=walls, edges=edges)
    out.setdefault("wings", [])
    out.setdefault("ground", None)
    json.dump(out, open(job + "/model.json", "w"), indent=1)
    print("model.json written: %d facets, %d walls inset %.2f m (eave) %.2f m (rake), %d edges, roof %.2f m2" % (len(facets), len(walls), d_eave, d_rake, len(edges), sum(f["area_m2"] for f in facets)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None, float(sys.argv[4]) if len(sys.argv) > 4 else None)
