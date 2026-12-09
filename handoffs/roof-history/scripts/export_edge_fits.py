#!/usr/bin/env python3
"""Per-edge line fits for the precision lane: every epoch's fitted lines and the consensus line, in local metres and EPSG:6514.

    python3 export_edge_fits.py office/reconcile_config.json --out office/edge_fits.json

For each physical edge: the consensus line (point + unit direction + height above ground + sigma of its offset, lean-free frame),
its end points (intersections with its neighbours in the consensus outline), and per epoch the raw line (image frame, before lean and
registration) with fit quality. Positions of lines at height h are in the lean-free frame (the roof edge itself, not its image).
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import geo  # noqa: E402
import reconcile as rc  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("config")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    base = os.path.dirname(os.path.abspath(a.config))
    cfg = json.load(open(base and a.config))
    out = rc.run(cfg, base)
    traces = {}
    for p in cfg["traces"]:
        t = rc.read_trace(os.path.join(base, p))
        traces[t["epoch"]] = t
    res = {"about": "Edge lines of the Rooftec office roof. local = metres, x true east, y true north from the state address point; grid = EPSG:6514 (NAD83(2011) / Montana, m). Draft/Inferred, no Measured.",
           "gauge": out["gauge"], "edges": {}}
    order = out["order"]
    V = {n: np.array(v) for n, v in out["vertices"].items()}
    pairs = {v["name"]: v["lines"] for v in cfg["vertices"]}
    for k, c in out["consLines"].items():
        p, u = np.array(c["p"]), np.array(c["u"])
        ends = [V[n] for n in order if k in pairs[n]]
        item = {"consensus": {"pointLocal": p.round(3).tolist(), "directionLocal": u.round(5).tolist(), "heightAboveGroundM": round(c["h"], 2), "sigmaOffsetM": round(c["sigmaM"], 3),
                              "epochs": out["lines"][k]["epochs"], "offsetByEpochM": out["lines"][k]["offsetsM"]}, "perEpoch": {}}
        if len(ends) == 2:
            item["consensus"]["endsLocal"] = [e.round(3).tolist() for e in ends]
            item["consensus"]["endsGrid6514"] = [[round(float(v), 3) for v in geo.local_to_grid(*e)] for e in ends]
            item["consensus"]["lengthM"] = round(float(np.hypot(*(ends[0] - ends[1]))), 3)
        for e, t in traces.items():
            l = t["lines"].get(k)
            if l:
                item["perEpoch"][e] = {"pointLocal": l["p"].round(3).tolist(), "directionLocal": l["u"].round(5).tolist(), "sigmaFitM": round(l["sig_fit_m"], 3),
                                       "rmsPx": round(l["rms_px"], 2), "coverage": round(l["coverage"], 2), "reliable": bool(rc.good(l, 1.2))}
        res["edges"][k] = item
    er_path = os.path.join(base, "edge_reading_2023.json")
    if os.path.exists(er_path):
        er = json.load(open(er_path))
        for k, r in er.items():
            if k in res["edges"]:
                lip = r["reading"].startswith("outer lip")
                res["edges"][k]["edgeReading2023"] = dict(r, line="gutter outer lip (or fascia top)" if lip else ("roof/gutter boundary, lip further out" if r["reading"].startswith("lit band outside") else "plain roof edge or unresolved"),
                                                          inwardToDripEdgeM=[0.11, 0.03] if lip else [0.0, 0.0],
                                                          inwardNote="ASSUMED 4 to 5 in (0.11 +- 0.03 m) between a gutter's outer lip and the drip edge, per the coordinator; not measured here. 0 for lines that are not a gutter lip.")
    json.dump(res, open(a.out, "w"), indent=1)
    print("wrote %s (%d edges)" % (a.out, len(res["edges"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
