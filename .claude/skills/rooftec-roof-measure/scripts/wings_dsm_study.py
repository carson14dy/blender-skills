#!/usr/bin/env python3
"""The 3-ft DSM line study on one Sioux Falls house: lidar binned to a 3-ft raster over 16 grid offsets, lines from the
Missoula desk method (``mt_desk``: planes, then plane borders) and from the wing model, against a truth.

    python3 scripts/wings_dsm_study.py --house out/roofs/200151 [--truth truth.json] [--facts facts.json] [--procs 4]
                                       [--reducer mean|max|median] [--json study.json]

``--house`` is a folder written by ``roof.py measure --lidar`` (``roof.json`` for the origin, ``raw/footprint.json``,
``raw/lidar_points.npz``). The raster cells are the mean (or max / median) height of the non-ground returns in each 3-ft
cell, cell edges shifted by 4 x 4 offsets of a quarter cell; cells 0.6 m inside the city footprint are used (as
``mt_pipeline`` does). The default truth is the hand-fitted Blender-Suite model of 1601 S Discovery Ave
(``handoffs/studio-lab/site/houses/1601-s-discovery-ave/detail.json``), footprint 200151: ridge 66.1, valley 28.4, hip 0,
eave 100.0, rake 150.5 ft. Score: each line within 3% or 2 ft (the plan's rule). Needs shapely 2.1+ (mt_desk).
"""
import argparse
import json
import math
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FT = 0.3048
FT_US = 1200.0 / 3937.0
CELL = 0.9144
KINDS = ("ridge", "hip", "valley", "eave", "rake")
DEFAULT_TRUTH = {"ridge": 66.1, "hip": 0.0, "valley": 28.4, "eave": 100.0, "rake": 150.5}

_CTX = {}


def load_house(house):
    import shapely
    from shapely.geometry import Polygon
    doc = json.load(open(os.path.join(house, "roof.json")))
    o = doc["origin"]
    d = np.load(os.path.join(house, "raw", "lidar_points.npz"))
    pts = np.column_stack([(d["x_ft"] - o["eastingFtUS"]) * FT_US, (d["y_ft"] - o["northingFtUS"]) * FT_US,
                           d["z_m"] - o["elevationFtUS"] * FT_US, d["cls"]])
    fp = json.load(open(os.path.join(house, "raw", "footprint.json")))
    ring = np.asarray(fp["features"][0]["geometry"]["rings"][0], float)
    outline = Polygon(np.column_stack([(ring[:, 0] - o["eastingFtUS"]) * FT_US, (ring[:, 1] - o["northingFtUS"]) * FT_US])).buffer(0)
    return pts, outline


def cells(pts, outline, off, reducer="mean", hmin=1.5):
    import shapely
    q = pts[(pts[:, 2] > hmin) & (pts[:, 3] != 2)]
    q = q[shapely.contains_xy(outline.buffer(2.0), q[:, 0], q[:, 1])]
    ix = np.floor((q[:, 0] - off[0]) / CELL).astype(int)
    iy = np.floor((q[:, 1] - off[1]) / CELL).astype(int)
    key = ix * 100000 + iy
    order = np.argsort(key)
    key, qs, ixs, iys = key[order], q[order], ix[order], iy[order]
    u, start = np.unique(key, return_index=True)
    red = {"mean": np.mean, "max": np.max, "median": np.median}[reducer]
    out = []
    for k, s0 in enumerate(start):
        e = start[k + 1] if k + 1 < len(start) else len(key)
        out.append(((ixs[s0] + 0.5) * CELL + off[0], (iys[s0] + 0.5) * CELL + off[1], red(qs[s0:e, 2])))
    return np.array(out)


def run_one(off):
    import shapely
    from roofmeasure import mt_desk, planes as PL, wings as W
    pts, outline, reducer, facts, mc = _CTX["pts"], _CTX["outline"], _CTX["reducer"], _CTX["facts"], _CTX["mc"]
    C = cells(pts, outline, off, reducer)
    P = C[shapely.contains_xy(outline.buffer(-mt_desk.ERODE_M), C[:, 0], C[:, 1])]
    row = {"offset": [round(float(off[0]), 3), round(float(off[1]), 3)], "cells": int(len(P))}
    try:
        res = mt_desk.estimate(outline, P)
        model = PL.build_model(res["faces"] + res["walls"], unit_m=1.0, origin=(0.0, 0.0, 0.0))
        t = model.totals()
        row["desk"] = {k: round(t[k]["lengthM"] / FT, 1) for k in KINDS}
        row["deskAreaFt2"] = round(model.sloped_area / FT ** 2, 0)
        planes = W.planes_from_ransac(P, [p for p in res["planes"]], spacing=CELL, outline=outline)
    except Exception as e:       # the baseline can fail on a bad offset: say so, still fit the wings
        row["desk"] = None
        row["deskError"] = "%s: %s" % (type(e).__name__, str(e)[:100])
        planes = None
    t0 = time.time()
    r = W.fit_roof(P, outline, planes=planes, mode="dsm", cell_m=CELL, facts=facts, mc=mc, outline_sigma=0.12)
    row["wings"] = None if not r.lines else {k: [r.lines[k]["lengthFt"], r.lines[k]["sigmaFt"]] for k in KINDS}
    row["wingsAreaFt2"] = None if r.area_m2 is None else round(r.area_m2 / FT ** 2, 0)
    row["wingCount"] = len(r.wings)
    row["g3"] = r.gates.get("G3")
    row["usable"] = r.usable
    row["reason"] = r.reason or None
    row["seconds"] = round(time.time() - t0, 1)
    return row


def summarize(rows, truth, key):
    out = {}
    for k in KINDS:
        v = [r[key][k][0] if key == "wings" else r[key][k] for r in rows if r.get(key)]
        if not v:
            continue
        lim = max(2.0, 0.03 * truth[k])
        out[k] = {"min": min(v), "max": max(v), "mean": round(sum(v) / len(v), 1), "spread": round(max(v) - min(v), 1),
                  "withinLimit": sum(abs(x - truth[k]) <= lim for x in v), "n": len(v), "truth": truth[k], "limitFt": round(lim, 1)}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--house", required=True)
    ap.add_argument("--truth", help="JSON {ridge, hip, valley, eave, rake} in ft (default: the 1601 S Discovery Ave hand fit)")
    ap.add_argument("--facts", help="owner facts JSON (see references/wings.md)")
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--reducer", default="mean", choices=("mean", "max", "median"))
    ap.add_argument("--mc", type=int, default=30)
    ap.add_argument("--json")
    a = ap.parse_args()
    truth = json.load(open(a.truth)) if a.truth else DEFAULT_TRUTH
    pts, outline = load_house(a.house)
    facts = json.load(open(a.facts)) if a.facts else None
    offs = [(i * CELL / 4, j * CELL / 4) for i in range(4) for j in range(4)]
    _CTX.update(pts=pts, outline=outline, reducer=a.reducer, facts=facts, mc=a.mc)
    with Pool(a.procs) as p:
        rows = p.map(run_one, offs)
    print("offset          desk (ft)                                  wings (ft)                                   G3  wings")
    for r in rows:
        d = r.get("desk") or {}
        w = r.get("wings") or {}
        print("%-14s %s   %s  %s %d" % (tuple(r["offset"]), " ".join("%s %5.1f" % (k[:3], d[k]) for k in KINDS) if d else "(failed)",
                                       " ".join("%s %5.1f" % (k[:3], w[k][0]) for k in KINDS) if w else "(not fitted)",
                                       "%.3f %s" % (r["g3"]["rmsM"], "ok" if r["usable"] else "FAIL") if r.get("g3") else "-", r["wingCount"]))
    summ = {"desk": summarize(rows, truth, "desk"), "wings": summarize(rows, truth, "wings")}
    for key in ("desk", "wings"):
        print("\n%s over %d offsets (truth, limit 3%% or 2 ft):" % (key, len(rows)))
        for k, v in summ[key].items():
            print("  %-6s %6.1f .. %6.1f  mean %6.1f  spread %5.1f  within limit %2d/%d   (truth %.1f, limit %.1f)" % (
                k, v["min"], v["max"], v["mean"], v["spread"], v["withinLimit"], v["n"], v["truth"], v["limitFt"]))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"rows": rows, "summary": summ, "truth": truth, "reducer": a.reducer}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
