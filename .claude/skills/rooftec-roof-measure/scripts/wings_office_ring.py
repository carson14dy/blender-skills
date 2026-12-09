#!/usr/bin/env python3
"""Fit the Missoula office on the roof-history consensus outline and write the spec, model and per-piece line tables.

    python3 scripts/wings_office_ring.py OUT_DIR [--facts references/office-example/owner-facts.json]

Input: tests/fixtures/wings_office_ring.json (outline ring, the 3-ft cells inside it, the desk RANSAC planes).
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from roofmeasure import wings as W  # noqa: E402
from shapely.geometry import Polygon  # noqa: E402

ROOT = os.path.dirname(HERE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--facts", default=os.path.join(ROOT, "references", "office-example", "owner-facts.json"))
    a = ap.parse_args()
    d = json.load(open(os.path.join(ROOT, "tests", "fixtures", "wings_office_ring.json")))
    facts = json.load(open(a.facts)) if a.facts and os.path.exists(a.facts) else {}
    planes = [{"idx": np.array(p["idx"]), "abc": np.array(p["abc"])} for p in d["planes"]]
    r = W.fit_desk(Polygon(d["ring"]), np.array(d["cells"], float), {"planes": planes}, facts=facts, outline_sigma=0.25)
    print(r.summary())
    os.makedirs(a.out, exist_ok=True)
    r.write_spec(a.out)
    json.dump({"frame": "roof.json local metres (x east, y north, z above ground)", "lines": r.lines, "checks": r.checks,
               "areaSqFt": round(r.area_m2 * 10.7639, 0), "planAreaSqFt": round(r.plan_area_m2 * 10.7639, 0),
               "edges": {k: r.edge_table(k) for k in ("valley", "ridge", "headwall", "step_flashing")}},
              open(os.path.join(a.out, "edges.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
