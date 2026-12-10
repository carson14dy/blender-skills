#!/usr/bin/env python3
"""body_build_v42.py - the house-body lane's build_body.py, UNMODIFIED, run with a foundation line of at most MAX_LEVELS level runs per wall.

    python3 body_build_v42.py BODY_LANE_DIR [--max-levels 3] -- <build_body.py arguments, e.g. --out out --check>

Why (render fault C of rj-ab9b88, the coordinator's review): the lane's stem_line() rounds the top of the visible concrete foundation to
0.15 m steps of the smoothed grade, so on a sloping side wall the water table (the siding/concrete line and its ledge) climbs in ~20 small
steps: a sawtooth. A water table is level, with at most a few real foundation steps; the parged concrete below it follows the grade.

What is replaced (nothing else; the lane's files are imported as they are, like render_demo_owner.py wraps render_demo.py):
  body_plan.stem_line (and body_house's imported name) by stem_line_levels(): the same inputs, the same bounds, applied the same way
  (above the smoothed grade + STEM_H where the caps allow, never above the rim joist (first floor - 0.12 m) or 0.3 m under the wall top,
  never buried: at least 0.12 m above the bare earth), but piecewise LEVEL with at most MAX_LEVELS runs (MAX_LEVELS - 1 steps) per wall.
  The runs are chosen by dynamic programming to expose the least concrete. Where a run cannot satisfy both bounds the "never buried"
  bound wins (as in the lane's own function) and the run is reported.
"""
import argparse
import os
import sys

import numpy as np

MAX_LEVELS = 3
STEP_COST_M2 = 0.6      # a foundation step must save at least this much exposed concrete (m2) to be worth a step
MERGE_M = 0.10          # neighbouring runs closer than this are one level (no 2-3 cm micro-steps)
SAMPLE_M = 0.05
REPORT = {}


def stem_line_levels(w, ffe, h=None, step=None, win=0.6, max_levels=None):
    import body_plan as BP
    h = BP.STEM_H if h is None else h
    k_max = max_levels or MAX_LEVELS
    s_u = np.arange(0.0, w.L + 1e-9, 0.05)
    if s_u[-1] < w.L:
        s_u = np.append(s_u, w.L)
    g_u = np.interp(s_u, w.s, w.ground)
    k = max(1, int(round(win / 0.05)))
    pad = np.pad(g_u, (k, k), mode="edge")
    gs = np.convolve(pad, np.ones(2 * k + 1) / (2 * k + 1), mode="valid")
    cap = np.minimum(ffe - 0.12, np.interp(s_u, w.s, w.top) - 0.3)
    lo = np.maximum(np.minimum(gs + h, cap), g_u + 0.12)        # where the line should be at least (the lane's target, capped, never buried)
    hi = np.maximum(cap, g_u + 0.12)                             # where it may be at most
    n = len(s_u)
    INF = 1e18
    # cost[i][j]: one level run over points i..j-1 (level = max lo), its exposed concrete; infeasible runs cost extra but stay possible
    cost = np.full((n + 1, n + 1), INF)
    lev = np.zeros((n + 1, n + 1))
    for i in range(n):
        mx, mn, sm = -INF, INF, 0.0
        for j in range(i + 1, n + 1):
            mx = max(mx, lo[j - 1])
            mn = min(mn, hi[j - 1])
            sm += lo[j - 1]
            over = max(0.0, mx - mn)
            cost[i, j] = mx * (j - i) - sm + 1000.0 * over
            lev[i, j] = mx
    best = np.full((k_max + 1, n + 1), INF)
    arg = np.zeros((k_max + 1, n + 1), int)
    best[0, 0] = 0.0
    for kk in range(1, k_max + 1):
        for j in range(1, n + 1):
            c = best[kk - 1, :j] + cost[:j, j] + (STEP_COST_M2 / SAMPLE_M if kk > 1 else 0.0)
            i = int(np.argmin(c))
            best[kk, j], arg[kk, j] = c[i], i
    kk = int(np.argmin(best[1:, n])) + 1
    cuts, j = [], n
    while kk > 0:
        i = arg[kk, j]
        cuts.append((i, j))
        j, kk = i, kk - 1
    cuts.reverse()
    runs = [[i, j, float(lev[i, j])] for i, j in cuts]
    merged = True
    while merged and len(runs) > 1:                              # merge runs whose levels are within MERGE_M (the higher level wins)
        merged = False
        for q in range(len(runs) - 1):
            if abs(runs[q][2] - runs[q + 1][2]) < MERGE_M:
                runs[q] = [runs[q][0], runs[q + 1][1], max(runs[q][2], runs[q + 1][2])]
                del runs[q + 1]
                merged = True
                break
    cuts = [(i, j) for i, j, _ in runs]
    for i, j, z in runs:
        lev[i, j] = z
    st = np.zeros(n)
    for (i, j) in cuts:
        st[i:j] = lev[i, j]
    st = np.maximum(st, g_u + 0.12)                              # never buried (the lane's last rule)
    REPORT[getattr(w, "id", "?")] = ({"wall": getattr(w, "id", "?"), "levels": len(cuts), "steps": len(cuts) - 1,
                   "runs_m": [round(float(s_u[j - 1] - s_u[i]), 2) for i, j in cuts],
                   "level_z": [round(float(lev[i, j]), 3) for i, j in cuts],
                   "exposed_concrete_mean_m": round(float(np.mean(st - g_u)), 3),
                   "bounds_conflict": bool(any(lev[i, j] > np.min(hi[i:j]) + 1e-6 for i, j in cuts))})
    return s_u, st


def main(argv):
    if "--" in argv:
        k = argv.index("--")
        mine, rest = argv[:k], argv[k + 1:]
    else:
        mine, rest = argv, []
    ap = argparse.ArgumentParser()
    ap.add_argument("body_dir", help="the lane's handoffs/house-body folder (build_body.py, body_plan.py, ...), unmodified")
    ap.add_argument("--max-levels", type=int, default=3)
    a = ap.parse_args(mine)
    global MAX_LEVELS
    MAX_LEVELS = a.max_levels
    sys.path.insert(0, os.path.abspath(a.body_dir))
    import body_plan
    import body_house
    body_plan.stem_line = stem_line_levels
    body_house.stem_line = stem_line_levels
    import build_body
    sys.argv = [os.path.join(a.body_dir, "build_body.py")] + rest
    rc = build_body.main()
    import json
    out = rest[rest.index("--out") + 1] if "--out" in rest else os.path.join(a.body_dir, "out")
    rep = {"wrapper": "body_build_v42.py", "replaced": "body_plan.stem_line -> stem_line_levels (at most %d level runs per wall)" % MAX_LEVELS,
           "step_cost_m2": STEP_COST_M2, "merge_m": MERGE_M, "walls": list(REPORT.values())}
    json.dump(rep, open(os.path.join(out, "stem_levels.json"), "w"), indent=1)
    print("body_build_v42: water table levels per wall:", json.dumps([(r["wall"], r["levels"]) for r in REPORT.values()]))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
