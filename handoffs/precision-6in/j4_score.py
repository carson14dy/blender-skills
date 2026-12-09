#!/usr/bin/env python3
"""Score a folder of J4 houses (h000, h001, ...) against their answer keys. Offline, deterministic, no Blender needed.

    python3 j4_score.py --dir j4_out --out j4_out/gate.json [--procs 4]

Prints per line type: how many lines, the share within 6 in (0.1524 m), the bias, whether the printed 95% half-width (1.96 sigma)
covered the real error, and how honest the "meets 6 in" claim was. roofmeasure.study.score (Stage 1 rule) is run on every house for the
area, pitch and line-total rows. The same function runs on the numpy houses: `python3 study_gate.py --houses 24`.
"""
import argparse
import glob
import json
import os
import sys
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".claude", "skills", "rooftec-roof-measure", "scripts"))

from roofmeasure.precision import gate  # noqa: E402


def one(a):
    return gate.run_dir(a[0], stat=a[1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--stat", default="mean", help="which DSM variant to score: mean, max or tin")
    a = ap.parse_args()
    dirs = sorted(glob.glob(os.path.join(a.dir, "h*")))
    with Pool(a.procs) as p:
        res = p.map(one, [(d, a.stat) for d in dirs])
    summ = gate.summarize(res)
    out = {"summary": summ, "houses": res}
    if a.out:
        json.dump(out, open(a.out, "w"), indent=1)
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
