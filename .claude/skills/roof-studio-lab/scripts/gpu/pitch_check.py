#!/usr/bin/env python3
"""pitch_check.py - the pitch of every roof face MEASURED FROM THE RENDERED SILHOUETTES vs the pitch the house reports.

    python3 pitch_check.py RESULTS_DIR --models m1,m2,m3 [--out pitch_check.json] [--tol 0.1]

For each orthographic elevation (id_elev_N/E/S/W.png, 80 px/m) the roof's upper silhouette is traced column by column;
a run of columns where one facet is the topmost thing is a straight profile line of that facet. The image slope of that
line is  -tan(pitch) * cos(theta),  theta = the angle between the facet's downslope direction and the image's horizontal
axis, so  tan(pitch) = -slope / cos(theta)  (only runs with |cos theta| >= 0.985 and >= 0.8 m long are used: a facet seen
face-on only shows its ridge; the spec adds one elevation pair along each family of roof contour lines so every face is seen edge-on). The estimate is compared with the pitch the house reports for that face:
    Missoula desk estimate  roof.json planes (nearest azimuth);  field example  the 4/12 that was typed;
    Sioux Falls house       detail.json: main 5.95/12, garage 5.9/12 (the nearer one).
Pass: |estimate - reported| <= --tol (default 0.1 in 12), else the mesh is wrong. A facet with no usable silhouette run is
cross-checked by fitting a plane to its depth pixels (depth_elev_*.exr, exact 3-D points); that row is marked 'depth'.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cmp_common as K  # noqa: E402



def reported_pitches(model, field_json=None):
    """[(facet id, reported in12, source)] for the model's facets."""
    key = model.key
    out = []
    facets = model.facets["facets"]
    if key == "sf":
        det = K.jload(os.path.join(K.SITE, "houses", "1601-s-discovery-ave", "detail.json"))
        main = float(det["pitch"]["main"].split("/")[0])
        gar = float(det["pitch"]["garage"].split("/")[0])
        for f in facets:
            near = main if abs(f["pitch_in12"] - main) <= abs(f["pitch_in12"] - gar) else gar
            out.append((f["id"], near, f"detail.json {'main' if near == main else 'garage'} {near}/12"))
    elif key in ("mo-desk", "mo-pipeline"):
        doc = K.jload(os.path.join(K.SITE, "houses", "missoula-office", "roof.json"))
        pl = [(p["azimuthDeg"], p["pitchIn12"], p["id"]) for p in doc["planes"]]
        for f in facets:
            j = min(pl, key=lambda p: abs((p[0] - (f["azimuth"] or 0) + 180) % 360 - 180))
            out.append((f["id"], j[1], f"roof.json plane {j[2]}"))
    else:
        for f in facets:
            out.append((f["id"], 4.0, "typed 4/12"))
    return out


def envelope_segments(L, min_len_px, tol_px=2.0):
    """The upper silhouette (topmost non-background pixel per column, whatever its label) as straight pieces:
    [(col0, col1, slope)] with slope = dz/dh in image units (rows grow downward, so slope = -d(row)/d(col))."""
    H, W = L.shape
    top = np.full(W, -1.0)
    for c in range(W):
        rows = np.nonzero(L[:, c] != K.BG)[0]
        if len(rows):
            top[c] = rows[0]
    segs = []

    def split(c0, c1):                      # Douglas-Peucker on columns c0..c1 (inclusive) of one connected stretch
        xs = np.arange(c0, c1 + 1, dtype=float)
        ys = top[c0:c1 + 1]
        p0, p1 = np.array([xs[0], ys[0]]), np.array([xs[-1], ys[-1]])
        d = p1 - p0
        n = np.hypot(*d) or 1.0
        dist = np.abs(d[0] * (ys - p0[1]) - d[1] * (xs - p0[0])) / n
        k = int(np.argmax(dist))
        if dist[k] > tol_px and 0 < k < len(xs) - 1:
            split(c0, c0 + k)
            split(c0 + k, c1)
        elif c1 - c0 + 1 >= min_len_px:
            cc = np.arange(c0 + 2, c1 - 1)
            if len(cc) >= 8:
                segs.append((c0, c1, float(-np.polyfit(cc, top[cc], 1)[0])))
    c = 0
    while c < W:
        if top[c] < 0:
            c += 1
            continue
        c1 = c
        while c1 + 1 < W and top[c1 + 1] >= 0 and abs(top[c1 + 1] - top[c1]) < 6:
            c1 += 1
        if c1 - c + 1 >= 8:
            split(c, c1)
        c = c1 + 1
    return segs


def facet_columns(M, fid, cam):
    """Image column range of a facet's outline in this elevation (from its roof edges)."""
    mw = np.array(cam["matrix_world"])
    r, o = mw[:3, 0], mw[:3, 3]
    W, ppm = cam["size"][0], cam["px_per_m"]
    cs = []
    for e in M.facets["edges"]:
        if fid in e["facets"]:
            for q in (e["a"], e["b"]):
                cs.append(W / 2 + float(np.dot(np.array(q) - o, r)) * ppm - 0.5)
    return (min(cs), max(cs)) if cs else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("results")
    ap.add_argument("--models", default="m1,m2,m3")
    ap.add_argument("--out")
    ap.add_argument("--tol", type=float, default=0.1)
    a = ap.parse_args(argv)
    res = {"tolerance_in12": a.tol, "models": {}}
    allok = True
    for m in a.models.split(","):
        M = K.Model(a.results, m)
        rep = {fid: (p, src) for fid, p, src in reported_pitches(M)}
        est = {f["id"]: [] for f in M.facets["facets"]}
        views = [c["name"][5:] for c in M.spec["cameras"] if c["name"].startswith("elev_")]
        for v in views:
            cam = M.cam(f"elev_{v}")
            L = M.labels(f"elev_{v}")
            ppm = cam["px_per_m"]
            r = np.array(cam["matrix_world"])[:3, 0]
            hx, hy = r[0], r[1]
            segs = envelope_segments(L, int(0.8 * ppm))
            for f in M.facets["facets"]:
                fid = f["id"]
                if f["azimuth"] is None:
                    continue
                az = math.radians(f["azimuth"])
                cos_t = math.sin(az) * hx + math.cos(az) * hy
                if abs(cos_t) < 0.985:
                    continue                        # not seen edge-on in this view
                rng = facet_columns(M, fid, cam)
                if rng is None:
                    continue
                best = None
                for (c0, c1, sl) in segs:
                    ov = min(c1, rng[1]) - max(c0, rng[0])
                    if ov < 0.8 * ppm or ov < 0.6 * (c1 - c0):
                        continue
                    if sl * cos_t > 0 or abs(sl) < 0.05:     # a face dropping to the right has negative slope when cos > 0
                        continue
                    if best is None or ov > best[0]:
                        best = (ov, c0, c1, sl)
                if best:
                    ov, c0, c1, sl = best
                    est[fid].append({"view": v, "in12": 12 * (-sl * cos_t), "cols": int(c1 - c0 + 1),
                                     "len_m": round(ov / ppm, 2), "cos_theta": round(cos_t, 3)})
        rows_out = []
        ok_model = True
        for f in M.facets["facets"]:
            fid = f["id"]
            p_rep, src = rep[fid]
            e = est[fid]
            kind = "silhouette"
            if not e:
                # depth-plane fallback: exact 3-D points of the facet in the elevations
                pts = []
                for v in views:
                    cam = M.cam(f"elev_{v}")
                    L = M.labels(f"elev_{v}")
                    sel = np.argwhere(L == fid)
                    if len(sel) < 50:
                        continue
                    Z = M.depth(f"elev_{v}")
                    mw = np.array(cam["matrix_world"])
                    ppm = cam["px_per_m"]
                    Hh, Ww = L.shape
                    rows, cols = sel[:, 0], sel[:, 1]
                    z = Z[rows, cols]
                    good = np.isfinite(z)
                    h = (cols[good] + 0.5 - Ww / 2) / ppm
                    u = -(rows[good] + 0.5 - Hh / 2) / ppm
                    P = mw[:3, 3][None] + mw[:3, 0][None] * h[:, None] + mw[:3, 1][None] * u[:, None] - mw[:3, 2][None] * z[good][:, None]
                    pts.append(P)
                if pts:
                    P = np.vstack(pts)
                    c = P.mean(0)
                    sv = np.linalg.svd(P - c, full_matrices=False)
                    n = sv[2][-1]
                    degenerate = sv[1][1] / max(sv[1][0], 1e-9) < 0.05
                    if n[2] < 0:
                        n = -n
                    est[fid] = e = [{"view": "depth", "in12": 12 * math.hypot(n[0], n[1]) / n[2], "cols": len(P)}]
                    kind = "depth (sliver: unreliable)" if degenerate else "depth"
            if e:
                w = np.array([x["len_m"] if "len_m" in x else 1.0 for x in e])
                val = float(np.average([x["in12"] for x in e], weights=w))
                spread = float(max(x["in12"] for x in e) - min(x["in12"] for x in e)) if len(e) > 1 else 0.0
                diff = val - p_rep
                ok = abs(diff) <= a.tol
            else:
                val, diff, ok, spread, kind = None, None, None, 0.0, "not visible in any elevation"
            if ok is False:
                ok_model = False
            rows_out.append({"facet": fid, "area_m2": f["area_m2"], "azimuth": f["azimuth"], "reported_in12": p_rep,
                             "reported_source": src, "measured_in12": val, "diff_in12": diff, "ok": ok, "method": kind,
                             "views": e, "view_spread_in12": spread, "modelled_in12": f["pitch_in12"]})
        res["models"][m] = {"variant": M.key, "ok": ok_model, "facets": rows_out}
        allok &= ok_model
        print(f"\n== {m} ({M.key}): pitch from rendered silhouettes vs reported  [{'PASS' if ok_model else 'FAIL'}]")
        print(K.md_table([[r["facet"], f"{r['azimuth']:.0f}" if r["azimuth"] is not None else "flat", f"{r['reported_in12']:.2f}",
                           "-" if r["measured_in12"] is None else f"{r['measured_in12']:.3f}",
                           "-" if r["diff_in12"] is None else f"{r['diff_in12']:+.3f}", f"{r['modelled_in12']:.3f}", r["method"],
                           {True: "PASS", False: "FAIL", None: "n/a"}[r["ok"]]] for r in rows_out],
                         ["facet", "az", "reported /12", "measured /12", "diff", "mesh /12 (Blender)", "method", ""]))
    res["ok"] = allok
    if a.out:
        K.write_json(a.out, res)
    return 0 if allok else 1


if __name__ == "__main__":
    sys.exit(main())
