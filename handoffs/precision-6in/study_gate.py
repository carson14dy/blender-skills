#!/usr/bin/env python3
"""The answer-key gate on the numpy-rendered houses. One command, offline, seeded:

    python3 study_gate.py --houses 24 --out gate_numpy_mean.json [--stat mean|max] [--procs 4]

For each seed a house with exact geometry is made, a synthetic DSM and a leaning 5 cm aerial are drawn from it, the precision pipeline
measures it from a perturbed starting model, and every line is compared with the truth. Prints the per-line-type table.
"""
import argparse
import json
import os
import sys
import time
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".claude", "skills", "rooftec-roof-measure", "scripts"))

from roofmeasure.precision import gate  # noqa: E402


def one(a):
    return gate.run_house(a[0], a[1], stat=a[2], tape_sigma_m=a[3], blind=a[4], tape_placement=a[5])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--houses", type=int, default=24)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--stat", default="mean")
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--blind", action="store_true", help="real-job start: footprint + DSM + aerial only, topology not given, no truth start")
    ap.add_argument("--tape_placement", action="store_true", help="with --tape_sigma_in: also tape the second wing's width and the main south eave piece west of it")
    ap.add_argument("--tape_sigma_in", type=float, default=None, help="add two tape readings (main span across the ridge, one rake) with this sigma in inches")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    jobs = [(s, gate.KINDS[s % len(gate.KINDS)], a.stat, a.tape_sigma_in * 0.0254 if a.tape_sigma_in else None, a.blind, a.tape_placement) for s in range(a.first, a.first + a.houses)]
    t = time.time()
    with Pool(a.procs) as p:
        res = p.map(one, jobs)
    summ = gate.summarize(res)
    summ["seconds"] = round(time.time() - t)
    if a.out:
        json.dump({"summary": summ, "houses": res}, open(a.out, "w"), indent=1)
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
