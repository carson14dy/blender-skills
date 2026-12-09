#!/usr/bin/env python3
"""Compare the consensus outline with external outlines (Microsoft ML, FEMA/ORNL, OSM via Overture) and with the 2019 lidar DSM roof.

    python3 compare.py office/consensus.geojson --out office/compare.json

External rings are lon/lat; they are placed in the local frame with the Web Mercator of NAD83(2011)-read-as-WGS84, no aerial shift.
The DSM roof mask is the set of 3-ft cells whose height fits one of the fitted roof planes within 0.35 m (trees are rejected because
they fit no plane); each polygon part is slid (+-3 m) to the position that best matches the mask. All numbers are shifts in true
east / north metres; a positive dx means the polygon has to move east to match the lidar.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import geo  # noqa: E402
import dsm_planes as dp  # noqa: E402
import reconcile as rc  # noqa: E402


def lonlat_to_local(lon, lat):
    x = geo.R_EARTH * np.radians(np.asarray(lon, float))
    y = geo.R_EARTH * np.log(np.tan(np.pi / 4 + np.radians(np.asarray(lat, float)) / 2))
    return (x - geo.MERC_ORIGIN_XY[0]) / geo.MERC_K, (y - geo.MERC_ORIGIN_XY[1]) / geo.MERC_K


def ring_stats(poly, ref):
    iou, a_poly, a_ref = rc.iou(poly, ref)
    dx, dy, iou_s = rc.best_shift(poly, ref, rng_m=3.0)
    c1, c2 = np.mean(np.asarray(poly)[:-1] if np.allclose(poly[0], poly[-1]) else poly, 0), np.mean(ref, 0)
    return {"areaFt2": round(a_poly * 10.7639, 0), "iou": round(iou, 3), "bestShiftM": [round(dx, 2), round(dy, 2)], "iouAfterShift": round(iou_s, 3),
            "centroidOffsetM": [round(float(c1[0] - c2[0]), 2), round(float(c1[1] - c2[1]), 2)]}


def dsm_roof_mask(heights_json, inputs_dir, tol=0.35):
    H = json.load(open(heights_json))
    dsm, X, Y = geo.load_raster(os.path.join(inputs_dir, "dsm-278200_324379_40x43.tif"))
    mask = np.zeros(dsm.shape, bool)
    for nm, p in H["planes"].items():
        c = p["coef"]
        mask |= np.abs(dsm - (c[0] * X + c[1] * Y + c[2])) < tol
    return mask, X, Y


def part_shift(poly, X, Y, mask, rng_m=3.0, near_m=2.5, sub=6):
    """Shift of `poly` (local metres) that best explains the DSM roof mask in cells near the polygon (cell = 0.9144 m square)."""
    poly = np.asarray(poly)
    cell = 0.9144
    d = dp.dist_to_poly_edges(X, Y, poly)
    inside = dp.point_in_poly(X, Y, poly)
    sel = (d < near_m) | inside
    cx, cy = X[sel], Y[sel]
    m = mask[sel].astype(float)
    off = (np.arange(sub) + 0.5) / sub * cell - cell / 2
    ox, oy = np.meshgrid(off, off)
    ox, oy = ox.ravel(), oy.ravel()
    SX = cx[:, None] + ox[None, :]
    SY = cy[:, None] + oy[None, :]

    def score(dx, dy):
        f = dp.point_in_poly(SX - dx, SY - dy, poly).mean(1)
        return float(np.sum((f - m) ** 2))

    best = (0, 0, score(0, 0))
    for dx in np.arange(-rng_m, rng_m + 1e-9, 0.15):
        for dy in np.arange(-rng_m, rng_m + 1e-9, 0.15):
            s = score(dx, dy)
            if s < best[2]:
                best = (dx, dy, s)
    for dx in np.arange(best[0] - 0.15, best[0] + 0.151, 0.03):
        for dy in np.arange(best[1] - 0.15, best[1] + 0.151, 0.03):
            s = score(dx, dy)
            if s < best[2]:
                best = (dx, dy, s)
    return {"shiftM": [round(float(best[0]), 2), round(float(best[1]), 2)], "mismatchCells": round(best[2], 2), "mismatchAtZero": round(score(0, 0), 2), "cells": int(sel.sum())}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("consensus")
    ap.add_argument("--out")
    ap.add_argument("--inputs", default=os.path.join(HERE, "..", "office", "inputs"))
    a = ap.parse_args(argv)
    gj = json.load(open(a.consensus))
    verts = {f["properties"]["name"]: np.array(f["properties"]["localXY_m"]) for f in gj["features"] if f["properties"]["kind"] == "vertex"}
    order = [f["properties"]["name"] for f in gj["features"] if f["properties"]["kind"] == "vertex"]
    poly = np.array([verts[n] for n in order])
    res = {"consensusAreaFt2": round(rc.shoelace(poly) * 10.7639, 0), "external": {}, "dsm": {}}
    ext = json.load(open(os.path.join(a.inputs, "outlines_external.json")))
    for o in ext["outlines"]:
        lx, ly = lonlat_to_local([p[0] for p in o["ring"][:-1]], [p[1] for p in o["ring"][:-1]])
        res["external"][o["name"]] = ring_stats(np.stack([lx, ly], 1), poly)
    mask, X, Y = dsm_roof_mask(os.path.join(a.inputs, "heights.json"), a.inputs)
    parts = {"whole": order, "garage": [n for n in ("GNE", "GSE", "GSW", "J7") if n in verts], "main block": [n for n in ("NW", "NE", "E3", "J7", "SW") if n in verts]}
    for k, names in parts.items():
        pp = np.array([verts[n] for n in names])
        res["dsm"][k] = part_shift(pp, X, Y, mask)
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
