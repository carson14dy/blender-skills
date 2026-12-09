#!/usr/bin/env python3
"""Garage ridge as a line in local metres and EPSG:6514 with sigma, from the lit/unlit boundary on the City 2026 aerial.

    python3 garage_ridge.py --image CACHE/aerial_2026_z21.png --out office/garage_ridge.json

The ridge is fitted like every other edge (edgefit, rms 0.36 px), moved to the lean-free frame with the 2026 registration and lean from
reconcile (b + h a, direction corrected by s_h n.a), its south end is where it meets the consensus garage south gable edge, its north end
where it meets the consensus main ridge line. A second estimate, the intersection of the two lidar garage planes moved by the lidar-frame
shift, is given for comparison. Monte Carlo over the fit, the relative lean covariance, the common lean (sigma 0.087), the ridge height
(+-0.4 m) and the consensus lines' own sigma.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import edgefit as ef  # noqa: E402
import geo  # noqa: E402
import outline as ol  # noqa: E402
import dsm_planes as dp  # noqa: E402
import reconcile as rc  # noqa: E402
from fit_epoch import luminance  # noqa: E402

OFFICE = os.path.join(HERE, "..", "office")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--p0", default="476,470")
    ap.add_argument("--p1", default="459,585")
    a = ap.parse_args(argv)
    o = np.array([371, 379.0])
    img = luminance(a.image)
    p0 = np.array([float(v) for v in a.p0.split(",")]) + o
    p1 = np.array([float(v) for v in a.p1.split(",")]) + o
    f = ef.fit_edge(img, p0, p1, half_width=9, polarity=-1, min_contrast=8)
    assert f["ok"], f
    cfg = json.load(open(os.path.join(OFFICE, "reconcile_config.json")))
    traces = {}
    for p in cfg["traces"]:
        t = rc.read_trace(os.path.join(OFFICE, p))
        traces[t["epoch"]] = t
    ref = cfg["referenceEpoch"]
    rel = rc.relative_solutions(traces, ref)
    in_c = [e for e, t in traces.items() if t["meta"].get("usedInConsensus", True)]
    a_ref, sg, _ = rc.gauge({e: r for e, r in rel.items() if e in in_c}, cfg.get("priorSigmaA", 0.15))
    r26 = rel["city-2026"]
    b, aa = r26["db"], a_ref + r26["da"]
    H = json.load(open(os.path.join(OFFICE, "inputs", "heights.json")))
    P = {k: np.array(v["coef"]) for k, v in H["planes"].items()}
    G = np.array(H["ground"]["coef"])
    m_px, u_px = np.array(f["mid"]), np.array(f["dir"])
    m_l = np.array(geo.mosaic_to_local(*m_px))
    q_l = np.array(geo.mosaic_to_local(*(m_px + 10 * u_px)))
    u = (q_l - m_l) / np.hypot(*(q_l - m_l))
    zr = P["GW"][0] * m_l[0] + P["GW"][1] * m_l[1] + P["GW"][2]
    h = float(zr - (G[0] * m_l[0] + G[1] * m_l[1] + G[2]))
    s_h = float((P["GW"][0] * u[0] + P["GW"][1] * u[1]) - (G[0] * u[0] + G[1] * u[1])) * 0 + float(np.polyfit([0, 1], [0, (np.array([P["GW"][0], P["GW"][1]]) - np.array([G[0], G[1]])) @ u], 1)[0])
    line = {"p": m_l, "u": u, "n": np.array([-u[1], u[0]]), "h": h, "s_h": s_h, "se_off_m": f["se_offset_px"] * geo.GROUND_PX_M,
            "sig_fit_m": math.hypot(ol.FIT_INFLATE * f["se_offset_px"] * geo.GROUND_PX_M, 0.5 * f["rms_px"] * geo.GROUND_PX_M), "se_ang": math.radians(f["se_angle_deg"])}
    base = rc.move_line(line, b + h * aa, aa)
    rec = json.load(open(os.path.join(OFFICE, "reconcile.json")))
    G_s = rec["consLines"]["G_south"]
    R_m = rec["consLines"]["Ridge"]
    lines_c = {"G_south": {"p": np.array(G_s["p"]), "u": np.array(G_s["u"])}, "Ridge": {"p": np.array(R_m["p"]), "u": np.array(R_m["u"])}}
    rng = np.random.default_rng(5)
    S_end, N_end, offs = [], [], []
    for _ in range(3000):
        dab = rng.multivariate_normal(np.zeros(4), r26["cov"])
        com = rng.normal(0, sg, 2)
        hh = h + rng.normal(0, 0.4)
        shift = b + dab[:2] + hh * (aa + dab[2:]) + hh * com
        ang = rng.normal(0, base["se_ang"] * ol.FIT_INFLATE + 0.004)
        c, s = math.cos(ang), math.sin(ang)
        uu = np.array([c * base["u"][0] - s * base["u"][1], s * base["u"][0] + c * base["u"][1]])
        pp = m_l - shift + np.array([-uu[1], uu[0]]) * rng.normal(0, math.hypot(line["sig_fit_m"], 0.10))
        gs = dict(lines_c["G_south"]); gs["p"] = gs["p"] + np.array([-gs["u"][1], gs["u"][0]]) * rng.normal(0, G_s["sigmaM"])
        S_end.append(ol.intersect({"p": pp, "u": uu}, gs))
        N_end.append(ol.intersect({"p": pp, "u": uu}, lines_c["Ridge"]))
    S_end, N_end = np.array(S_end), np.array(N_end)
    S, N = ol.intersect(base, lines_c["G_south"]), ol.intersect(base, lines_c["Ridge"])
    V = {k: np.array(v) for k, v in rec["vertices"].items()}
    GSW, GSE = V["GSW"], V["GSE"]
    frac = float(((S - GSW) @ (GSE - GSW)) / np.sum((GSE - GSW) ** 2))
    fracs = ((S_end - GSW) @ (GSE - GSW)) / np.sum((GSE - GSW) ** 2)
    # lidar-plane ridge for comparison, moved by the lidar-frame shift of answers.json
    ans = json.load(open(os.path.join(OFFICE, "answers.json")))
    t = np.array(ans["d_ridges_valleys"]["lidarFrameShiftRelativeToConsensusM"])
    gr = dp.plane_intersection(P["GW"], P["GE"])
    S2 = ol.intersect({"p": gr[0] - t, "u": gr[1]}, lines_c["G_south"])
    N2 = ol.intersect({"p": gr[0] - t, "u": gr[1]}, lines_c["Ridge"])

    def g(pt):
        return [round(float(v), 3) for v in geo.local_to_grid(*pt)]

    def e(pt, arr):
        c = np.cov(arr.T)
        return {"local_m": [round(float(v), 2) for v in pt], "grid6514": g(pt), "sdEastNorth_m": [round(float(math.sqrt(c[0, 0])), 2), round(float(math.sqrt(c[1, 1])), 2)]}
    out = {"about": "Garage ridge line from the City 2026 aerial (lit/unlit boundary), lean-free, Inferred. Local frame x east, y north (m) from the state address point; grid = EPSG:6514 (m).",
           "valueLabel": "Inferred", "epoch": "city-2026", "fitRmsPx": round(f["rms_px"], 2), "profiles": f"{f['n_inlier']}/{f['n_profiles']}", "heightAboveGroundM": round(h, 2),
           "pointLocal_m": [round(float(v), 3) for v in base["p"]], "directionLocal": [round(float(v), 5) for v in base["u"]],
           "angleFromEastDeg": round(math.degrees(math.atan2(base["u"][1], base["u"][0])), 2),
           "offsetSdAcrossM": round(float(np.std([(np.array([-base["u"][1], base["u"][0]]) @ (x - S)) for x in S_end])), 2),
           "southEndAtGableEdge": e(S, S_end), "northEndAtMainRidgeLine": e(N, N_end), "lengthM": round(float(np.hypot(*(S - N))), 2), "lengthFt": round(float(np.hypot(*(S - N))) * ol.M_TO_FT, 1),
           "gableFractionFromWestCorner": [round(frac, 3), round(float(np.std(fracs)), 3)],
           "lidarPlanesEstimate": {"southEnd_local_m": [round(float(v), 2) for v in S2], "northEnd_local_m": [round(float(v), 2) for v in N2], "note": "intersection of the two garage planes moved by the lidar-frame shift (±0.5 m)",
                                   "gableFraction": round(float(((S2 - GSW) @ (GSE - GSW)) / np.sum((GSE - GSW) ** 2)), 3)},
           "note": "Sloped line: its height falls toward the south end, so the lean-free direction is corrected by s_h n.a. The north end depends on where the ridge ends (it joins the main south slope below the main ridge), so use the south end and the direction; the north end is where the line crosses the main ridge line, an upper bound on length."}
    json.dump(out, open(a.out, "w"), indent=1)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
