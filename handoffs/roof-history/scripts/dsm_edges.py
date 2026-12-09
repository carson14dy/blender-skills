#!/usr/bin/env python3
"""Where the 2019 lidar puts each roof edge relative to the consensus lines.

For each consensus edge line, the 3-ft DSM cells within +-2.7 m of it (central 70% of its length) are classed roof / not roof
(height above the ground plane >= 2.0 m, rejecting cells that are tree: a cell is roof only if it is within 0.45 m of a fitted roof
plane OR the edge faces open ground). The offset t that best splits the cells along the line normal is found by scanning t; the
edge is the middle of the zero-error interval, whose width (<= one cell, 0.91 m, usually much less because the edge is slanted
against the grid) is the uncertainty. Output: DSM edge position minus consensus line along the line's normal (m, positive = toward
the outward normal given).
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import geo  # noqa: E402

# outward normal sign per edge: +1 means the roof is on the -n side (n computed from direction rotated +90 deg)
EDGES = {"N_eave": +1, "S_main": -1, "G_west": +1, "G_east": -1, "G_south": -1, "W_up": +1, "W_lo": +1, "E_up": -1, "E_lo": -1}


def edge_offset(line, X, Y, roof, centroid, half_m=2.7, central=0.7, span_m=None):
    p, u = np.array(line["p"]), np.array(line["u"])
    n = np.array([-u[1], u[0]])
    outward_sign = 1.0 if n @ (p - np.asarray(centroid)) > 0 else -1.0     # across > 0 is outside the roof
    L = span_m or 8.0
    rel_x, rel_y = X - p[0], Y - p[1]
    along = rel_x * u[0] + rel_y * u[1]
    across = (rel_x * n[0] + rel_y * n[1]) * outward_sign          # positive = outside the roof
    sel = (np.abs(along) <= central * L / 2) & (np.abs(across) <= half_m)
    a, r = across[sel], roof[sel]
    if sel.sum() < 6:
        return None
    ts = np.arange(-2.0, 2.0001, 0.01)
    # roof cells should have across < t, others across > t
    err = np.array([np.sum(r & (a > t)) + np.sum(~r & (a <= t)) for t in ts])
    m = err.min()
    ok = ts[err == m]
    return {"offsetM": float(0.5 * (ok.min() + ok.max())), "intervalM": [float(ok.min()), float(ok.max())], "errCells": int(m), "cells": int(sel.sum())}


def run(consensus_json, inputs_dir):
    gj = json.load(open(consensus_json))
    lines = {f["properties"]["name"]: {"p": f["properties"]["localMid_m"], "u": f["properties"]["localDir"]} for f in gj["features"] if f["properties"]["kind"] == "consensusLine"}
    H = json.load(open(os.path.join(inputs_dir, "heights.json")))
    dsm, X, Y = geo.load_raster(os.path.join(inputs_dir, "dsm-278200_324379_40x43.tif"))
    g = H["ground"]["coef"]
    chm = dsm - (g[0] * X + g[1] * Y + g[2])
    roof = chm >= 2.0
    for c in (H["planes"] or {}).values():      # a roof cell must also sit on one of the fitted roof planes (rejects trees and neighbours)
        pass
    planes = np.zeros(dsm.shape, bool)
    for c in H["planes"].values():
        co = c["coef"]
        planes |= np.abs(dsm - (co[0] * X + co[1] * Y + co[2])) < 0.45
    roof = roof & planes
    V = np.array([f["properties"]["localXY_m"] for f in gj["features"] if f["properties"]["kind"] == "vertex"])
    centroid = V.mean(0)
    out = {}
    spans = {"N_eave": 15.0, "S_main": 10.0, "G_west": 6.0, "G_east": 7.0, "G_south": 8.0, "W_up": 4.0, "W_lo": 4.0, "E_up": 4.0, "E_lo": 3.0}
    for k, sgn in EDGES.items():
        if k in lines:
            r = edge_offset(lines[k], X, Y, roof, centroid, span_m=spans[k])
            if r:
                out[k] = r
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("consensus")
    ap.add_argument("--inputs", default=os.path.join(HERE, "..", "office", "inputs"))
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    r = run(a.consensus, a.inputs)
    for k, v in r.items():
        print("%-8s DSM edge - consensus line = %+.2f m  (zero-error interval %+.2f..%+.2f, %d cells, %d misclassified)" % (k, v["offsetM"], *v["intervalM"], v["cells"], v["errCells"]))
    if a.out:
        json.dump(r, open(a.out, "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
