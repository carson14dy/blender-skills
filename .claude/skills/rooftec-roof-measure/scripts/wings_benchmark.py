#!/usr/bin/env python3
"""Run the review benchmark (references/benchmark.md) with the wing-model lines and compare them with the city solid.

    python3 scripts/wings_benchmark.py --out out/benchmark [--json handoffs/roof-lines/benchmark.json] [--offline]

One row per building: the city solid's line totals, the wing model's (with 1 sigma), whether the wing fit passed gate G3
(roof_z rms <= 0.10 m), the wing count and the time. Where the two disagree by more than 3 ft and 10% the row says so:
that is where somebody should look at the roof on the aerial. Needs lidar extras (laspy lazrs) and shapely.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from roofmeasure import cityapi, pipeline  # noqa: E402
from benchmark import BENCHMARK  # noqa: E402

KINDS = ("ridge", "hip", "valley", "eave", "rake", "step_flashing", "headwall")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default="out/benchmark")
    ap.add_argument("--json")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--only", help="comma separated footprint ids")
    a = ap.parse_args()
    http = cityapi.Http(offline=a.offline)
    ids = [int(x) for x in a.only.split(",")] if a.only else BENCHMARK
    res = {}
    for oid in ids:
        t = time.time()
        try:
            doc, _ = pipeline.run(http, a.out, oid=oid, with_lidar=True, wings=True)
        except Exception as e:      # a building the city has no solid for, etc.
            res[str(oid)] = {"error": "%s: %s" % (type(e).__name__, str(e)[:160])}
            print("%d: ERROR %s" % (oid, res[str(oid)]["error"]))
            continue
        s = doc["summary"]
        w = doc.get("wings", {})
        solid = s.get("edgeTotalsCitySolid") or s["edgeTotals"]
        row = {"slopedFt2": s["slopedAreaFt2"], "linesSource": s.get("linesSource"), "usable": w.get("usable"),
               "reason": w.get("reason") or None, "wings": [x["type"] for x in w.get("wings", [])],
               "g3": (w.get("gates") or {}).get("G3"), "seconds": round(time.time() - t, 1),
               "solidFt": {k: solid.get(k, {}).get("lengthFt") for k in KINDS},
               "wingsFt": {k: (s["edgeTotals"].get(k, {}).get("lengthFt") if s.get("linesSource") == "wings" else None) for k in KINDS},
               "wingsSigmaFt": {k: (s["edgeTotals"].get(k, {}).get("sigmaFt") if s.get("linesSource") == "wings" else None) for k in KINDS},
               "disagree": [k for k in KINDS if s.get("linesSource") == "wings" and solid.get(k) and
                            abs(s["edgeTotals"][k]["lengthFt"] - solid[k]["lengthFt"]) > max(3.0, 0.10 * max(s["edgeTotals"][k]["lengthFt"], solid[k]["lengthFt"]))],
               "siteCheck": any(f["severity"] == "site-check" for f in doc["flags"])}
        res[str(oid)] = row
        print("%d: %.0f sq ft | %s | wings %s | G3 %s | %s" % (
            oid, row["slopedFt2"], "WINGS" if row["usable"] else "solid (%s)" % (row["reason"] or "n/a"), ",".join(row["wings"]) or "-",
            (row["g3"] or {}).get("rmsM"), " ".join("%s %s/%s" % (k, row["solidFt"][k], row["wingsFt"][k]) for k in KINDS[:5])), flush=True)
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
