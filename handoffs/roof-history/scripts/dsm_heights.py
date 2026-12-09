#!/usr/bin/env python3
"""Roof/eave heights above ground for each outline edge, from the 2019 state 3-ft DSM and DTM (local copies in office/inputs).

    python3 dsm_heights.py office/lines/fit_2023.json --out office/inputs/heights.json

Planes are fitted to DSM cells inside the traced outline (eroded 0.9 m); the ground is a plane fitted to DTM cells within 7 m
outside the outline (the walkout side is lower, so the DTM under the house is not used). Height of an edge = mean over the
edge of (roof plane z - ground z) where the roof plane is the one that owns that edge. All values are Inferred (2019 lidar,
cells 0.91 m): sigma 0.4 m is used downstream.
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo  # noqa: E402
import dsm_planes as dp  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
INP = os.path.join(HERE, "..", "office", "inputs")
# which fitted plane (by downslope azimuth) owns each outline edge; rakes list both planes they touch
OWNER = {"N_eave": ["N"], "E_main": ["N", "S"], "G_north": ["GE"], "G_east": ["GE"], "G_south": ["GW", "GE"],
         "G_west": ["GW"], "S_main": ["S"], "W_main": ["N", "S"], "E_up": ["N"], "E_lo": ["S", "GE"], "W_up": ["N"], "W_lo": ["S"],
         "Ridge": ["N", "S"]}


def classify(planes):
    """name each plane by its downslope azimuth: N slope (~13), S slope (~193), garage W (~283), garage E (~105)."""
    out = {}
    for p in planes:
        pitch, az = dp.plane_info(p["coef"])
        for nm, tgt in (("N", 13), ("S", 193), ("GW", 284), ("GE", 105)):
            d = abs((az - tgt + 180) % 360 - 180)
            if d < 25 and len(p["cells"]) >= 6 and nm not in out:
                out[nm] = {"coef": p["coef"], "pitchDeg": pitch, "azDeg": az, "cells": len(p["cells"]), "rms": p["rms"]}
    return out


def run(fit_json):
    fj = json.load(open(fit_json))
    order = ["NW", "NE", "E3", "GNE", "GSE", "GSW", "J7", "SW"]
    P = np.array([geo.mosaic_to_local(*fj["vertices"][k]["px"]) for k in order]).T.T
    a, X, Y = geo.load_raster(os.path.join(INP, "dsm-278200_324379_40x43.tif"))
    d, _, _ = geo.load_raster(os.path.join(INP, "dtm-278200_324379_40x43.tif"))
    ch = a - d
    inside = dp.point_in_poly(X, Y, P)
    dist = dp.dist_to_poly_edges(X, Y, P)
    sel = inside & (dist > 0.9)
    planes = classify(dp.ransac_planes(X[sel], Y[sel], a[sel], tol=0.15, min_cells=6))
    out = (~inside) & (dist < 7) & (dist > 1.5) & (ch < 0.25) & np.isfinite(d)
    gc, grms = dp.fit_plane(X[out], Y[out], d[out])
    res = {"about": "heights above ground (m) of each outline edge from the 2019 lidar DSM planes and a ground plane; Inferred, sigma 0.4 m",
           "planes": planes, "ground": {"coef": gc.tolist(), "rmsM": grms, "cells": int(out.sum())}, "edges": {}}
    edges = fj["edges"]
    for nm, own in OWNER.items():
        f = edges[nm]
        m = np.array(f["mid"])
        u = np.array(f["dir"])
        h = f["len_px"] / 2
        ts = np.linspace(-h, h, 21)
        pts = m[None, :] + ts[:, None] * u[None, :]
        lx, ly = geo.mosaic_to_local(pts[:, 0], pts[:, 1])
        zs = []
        for o in own:
            if o in planes:
                c = planes[o]["coef"]
                zs.append(c[0] * lx + c[1] * ly + c[2])
        if not zs:
            continue
        z = np.min(zs, axis=0)      # a gable roof is the lower envelope of its two planes (ridge = convex)
        g = gc[0] * lx + gc[1] * ly + gc[2]
        hh = z - g
        along = np.hypot(lx - lx[0], ly - ly[0])
        slope = float(np.polyfit(along, hh, 1)[0])      # dh/ds along the fitted line direction (the order of the end points)
        res["edges"][nm] = {"meanM": float(np.mean(hh)), "midM": float(hh[len(hh) // 2]), "minM": float(np.min(hh)), "maxM": float(np.max(hh)), "slopePerM": slope, "planes": own}
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fit")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    r = run(a.fit)
    for k, v in r["planes"].items():
        print("plane %-2s pitch %.1f az %.0f cells %d rms %.3f" % (k, v["pitchDeg"], v["azDeg"], v["cells"], v["rms"]))
    for k, v in r["edges"].items():
        print("%-8s h mean %.2f mid %.2f (%.2f..%.2f) slope %+.2f/m" % (k, v["meanM"], v["midM"], v["minM"], v["maxM"], v["slopePerM"]))
    if a.out:
        json.dump(r, open(a.out, "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
