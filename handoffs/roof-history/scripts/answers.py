#!/usr/bin/env python3
"""The four disputed points, answered from reconcile.json, the epoch fits and the DSM planes.

    python3 answers.py office/reconcile.json --out office/answers.json

(a) east eave of the main block vs the garage east eave   (b) is the north eave straight   (c) where the garage sits
(d) where the ridges and valleys sit in plan. All distances in metres in the lean-corrected consensus frame.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dsm_planes as dp  # noqa: E402
import dsm_edges as de  # noqa: E402
import outline as ol  # noqa: E402


def L(out, k):
    c = out["consLines"][k]
    p, u = np.array(c["p"]), np.array(c["u"])
    return {"p": p, "u": u, "n": np.array([-u[1], u[0]]), "sig": c["sigmaM"], "h": c["h"]}


def dist_point_line(pt, line):
    return float(abs(line["n"] @ (np.asarray(pt) - line["p"])))


def mc(fn, lines, n=3000, seed=2, sys_m=0.10, lean_sigma=0.087, h_sigma=0.4):
    """Monte Carlo of a function of consensus lines: offsets ~ N(0, sig^2 + sys^2), a common lean error, height error."""
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        da = rng.normal(0, lean_sigma, 2)
        t = {}
        for k, l in lines.items():
            off = rng.normal(0, math.hypot(l["sig"], sys_m))
            hh = l["h"] + rng.normal(0, h_sigma)
            m = dict(l)
            m["p"] = l["p"] + l["n"] * off + hh * da
            t[k] = m
        vals.append(fn(t))
    return float(np.mean(vals)), float(np.std(vals))


def run(rec_path, inputs_dir, fit2023_path=None):
    out = json.load(open(rec_path))
    ans = {}
    ln = {k: L(out, k) for k in out["consLines"]}
    V = {k: np.array(v) for k, v in out["vertices"].items()}
    # (a) garage east eave vs the main block east wall
    def prot(t, wall):
        return dist_point_line(t[wall]["p"], t["G_east"])
    a = {}
    for wall in ("E_up", "E_lo"):
        m, s = mc(lambda t: prot(t, wall), {k: ln[k] for k in ("G_east", wall)})
        a[wall] = {"garageEastEaveBeyondWallM": round(m, 2), "sdM": round(s, 2), "ft": round(m * ol.M_TO_FT, 1), "sdFt": round(s * ol.M_TO_FT, 1)}
    # collinearity of the two halves of the main east wall in the lean-free frame
    ang = math.degrees(math.atan2(ln["E_up"]["u"][0] * ln["E_lo"]["u"][1] - ln["E_up"]["u"][1] * ln["E_lo"]["u"][0], ln["E_up"]["u"] @ ln["E_lo"]["u"]))
    a["eastWallHalvesAngleDiffDeg"] = round(ang, 2)
    a["eastWallHalvesOffsetM"] = round(float(ln["E_up"]["n"] @ (ln["E_lo"]["p"] - ln["E_up"]["p"])), 2)
    ans["a_east_eave"] = a
    # (b) north eave straightness from the 2023 profile residuals (rms and four quarter offsets), parallelism with the ridge and S eave
    b = {}
    if fit2023_path:
        f = json.load(open(fit2023_path))
        pr = f["profiles"]["N_eave"]
        s_, t_ = np.array(pr["s"]), np.array(pr["t"])
        A = np.stack([np.ones_like(s_), s_ - s_.mean()], 1)
        c, *_ = np.linalg.lstsq(A, t_, rcond=None)
        r = t_ - A @ c
        q = np.array_split(np.argsort(s_), 4)
        b = {"profilesUsed": int(len(s_)), "spanM": round(float((s_.max() - s_.min()) * ol.geo.GROUND_PX_M), 2), "rmsPx": round(float(np.sqrt(np.mean(r ** 2))), 2),
             "maxAbsPx": round(float(np.abs(r).max()), 2), "quarterMeanResidualPx": [round(float(r[i].mean()), 2) for i in q]}
    def a_of(k):
        return math.degrees(math.atan2(ln[k]["u"][1], ln[k]["u"][0]))
    b["angleNEaveDeg"], b["angleRidgeDeg"], b["angleSMainDeg"] = (round(a_of(k), 2) for k in ("N_eave", "Ridge", "S_main"))
    ans["b_north_eave"] = b
    # (c) garage position relative to the main block
    c = {}
    for nm, fn in (("garageWestEaveEastOfMainWestRake_m", lambda t: dist_point_line(t["G_west"]["p"], t["W_lo"])),
                   ("garageSouthEdgeSouthOfMainSouthEave_m", lambda t: dist_point_line(t["G_south"]["p"], t["S_main"])),
                   ("garageWidth_m", lambda t: dist_point_line(t["G_east"]["p"], t["G_west"]))):
        names = {"garageWestEaveEastOfMainWestRake_m": ("G_west", "W_lo"), "garageSouthEdgeSouthOfMainSouthEave_m": ("G_south", "S_main"), "garageWidth_m": ("G_east", "G_west")}[nm]
        m, s = mc(fn, {k: ln[k] for k in names})
        c[nm] = {"m": round(m, 2), "sd": round(s, 2), "ft": round(m * ol.M_TO_FT, 1), "sdFt": round(s * ol.M_TO_FT, 1)}
    # DSM raw-cell edges and the state footprint polygon, both in the same frame
    cons_gj = os.path.join(os.path.dirname(rec_path), "consensus.geojson")
    de_out = de.run(cons_gj, inputs_dir)
    c["dsmEdgeMinusConsensusM"] = {k: [round(v["offsetM"], 2), round(v["intervalM"][0], 2), round(v["intervalM"][1], 2), v["errCells"]] for k, v in de_out.items()}
    ans["c_garage"] = c
    # (d) ridges and valleys
    d = {}
    def apex(k1, k2):
        P = ol.intersect({"p": ln[k1]["p"], "u": ln[k1]["u"]}, {"p": ln[k2]["p"], "u": ln[k2]["u"]})
        return P
    wa, ea = apex("W_up", "W_lo"), apex("E_up", "E_lo")
    d["mainRidgeFromGableApexes"] = {"west": [round(float(v), 2) for v in wa], "east": [round(float(v), 2) for v in ea], "lengthM": round(float(np.hypot(*(ea - wa))), 2), "lengthFt": round(float(np.hypot(*(ea - wa))) * ol.M_TO_FT, 1)}
    rl = ln["Ridge"]
    d["mainRidgeLineFit"] = {"mid": [round(float(v), 2) for v in rl["p"]], "angleDeg": round(math.degrees(math.atan2(rl["u"][1], rl["u"][0])), 2), "sdM": round(rl["sig"], 3),
                              "apexOffFitLineM": [round(float(abs(rl["n"] @ (p - rl["p"]))), 2) for p in (wa, ea)]}
    H = json.load(open(os.path.join(inputs_dir, "heights.json")))
    pl = {k: np.array(v["coef"]) for k, v in H["planes"].items()}
    # DSM ridge vs fitted ridge: the offset between the lidar frame and the consensus frame along the ridge normal
    pr_ = dp.plane_intersection(pl["N"], pl["S"])
    dsm_ridge = {"p": pr_[0], "u": pr_[1]}
    n_r = np.array([-pr_[1][1], pr_[1][0]])
    off_r = float(n_r @ (rl["p"] - pr_[0]))
    d["dsmRidgeToConsensusRidgeM"] = round(off_r, 2)
    # least squares shift of the lidar frame relative to the consensus frame from the clean DSM edges (minus ~0.4 m cell dilation)
    rows, rhs = [], []
    for k in ("S_main", "G_south", "G_west"):
        if k in de_out:
            l = ln[k]
            cen = np.mean([V[n] for n in V], 0)
            nn = l["n"] if l["n"] @ (l["p"] - cen) > 0 else -l["n"]
            rows.append(nn)
            rhs.append(de_out[k]["offsetM"] - 0.40)
    rows.append(n_r)
    rhs.append(-off_r)
    t, *_ = np.linalg.lstsq(np.array(rows), np.array(rhs), rcond=None)
    d["lidarFrameShiftRelativeToConsensusM"] = [round(float(v), 2) for v in t]
    d["lidarFrameShiftNote"] = "least squares over 3 DSM edges (outward offset minus 0.40 m cell dilation, +-0.2) and the main ridge; +-0.4 m"
    # garage ridge and valleys from the DSM planes, moved into the consensus frame by -t
    def seg(c1, c2, ends):
        r = dp.plane_intersection(pl[c1], pl[c2])
        return r
    gr = dp.plane_intersection(pl["GW"], pl["GE"])
    v1 = dp.plane_intersection(pl["S"], pl["GW"])
    v2 = dp.plane_intersection(pl["N"], pl["GE"])
    d["garageRidgeDsm"] = {"point": [round(float(x), 2) for x in gr[0] - t], "angleDeg": round(math.degrees(math.atan2(gr[1][1], gr[1][0])), 1), "zM": round(float(gr[2]), 2)}
    d["valleyMainSouthSlopeToGarageWestDsm"] = {"point": [round(float(x), 2) for x in v1[0] - t], "angleDeg": round(math.degrees(math.atan2(v1[1][1], v1[1][0])), 1), "zM": round(float(v1[2]), 2)}
    # ends: garage ridge from the south gable line to the main S slope; valley from the garage W eave line to the main ridge line
    def end_with(p0, u0, line):
        # intersection of a plane-intersection line with a consensus line
        return ol.intersect({"p": p0, "u": u0}, {"p": line["p"], "u": line["u"]})
    g_south_end = end_with(gr[0] - t, gr[1], ln["G_south"])
    g_ridge_north = end_with(gr[0] - t, gr[1], {"p": rl["p"], "u": rl["u"]})
    v_bottom = end_with(v1[0] - t, v1[1], ln["G_west"])
    v_top = end_with(v1[0] - t, v1[1], {"p": rl["p"], "u": rl["u"]})
    seg_len = lambda a_, b_: round(float(np.hypot(*(np.array(a_) - np.array(b_)))), 2)
    d["garageRidgeEnds"] = {"southGable": [round(float(x), 2) for x in g_south_end], "northJunctionWithMainRidge": [round(float(x), 2) for x in g_ridge_north],
                            "lengthM": seg_len(g_south_end, g_ridge_north), "lengthFt": round(seg_len(g_south_end, g_ridge_north) * ol.M_TO_FT, 1)}
    d["valleyEnds"] = {"bottomAtGarageWestEave": [round(float(x), 2) for x in v_bottom], "topAtMainRidgeLine": [round(float(x), 2) for x in v_top],
                       "lengthM": seg_len(v_bottom, v_top), "lengthFt": round(seg_len(v_bottom, v_top) * ol.M_TO_FT, 1)}
    ans["d_ridges_valleys"] = d
    return ans


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reconcile")
    ap.add_argument("--inputs", default=os.path.join(HERE, "..", "office", "inputs"))
    ap.add_argument("--fit2023", default=os.path.join(HERE, "..", "office", "lines", "fit_2023.json"))
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    r = run(a.reconcile, a.inputs, a.fit2023)
    print(json.dumps(r, indent=1))
    if a.out:
        json.dump(r, open(a.out, "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
