#!/usr/bin/env python3
"""Reconcile per-epoch roof traces into one consensus outline, from the committed traces only (offline, numpy only).

    python3 reconcile.py office/reconcile_config.json --out-dir office

Steps
 1. Read every epoch's fitted lines (office/traces/*.geojson: local metres, fit quality, height above ground).
 2. Relative registration b_e and lean a_e of each epoch against the reference epoch, from the lines good in every epoch
    (lean.relative_lean: d_e - d_ref = n.(b_e - b_ref) + h n.(a_e - a_ref)).
 3. Gauge: the common lean of the reference epoch is the one that makes the epochs' leans zero-mean (minimum norm), with sigma
    prior/sqrt(N). b_ref = 0 (the aerial placed with the measure lane's datum shift; common georeference sigma 0.5 m is reported,
    not applied).
 4. Every line of every epoch is moved to the lean-free frame (p - b_e - h a_e), then combined per physical line by inverse-variance
    weights; the edge-definition systematic (same gutter / fascia reading in every epoch) does not average down.
 5. Vertices = intersections of consensus lines; Monte Carlo for vertex covariance, edge lengths, area (including the gauge lean).
 6. Per vertex, the spread between epochs, and CONFLICT where an epoch's vertex or line sits more than 3 sigma from the consensus.
 7. Comparison with external outlines (Microsoft ML, FEMA/ORNL, OSM/Overture) and with the 2019 DSM roof mask.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import geo  # noqa: E402
import lean  # noqa: E402
import outline as ol  # noqa: E402

CRS = {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::6514"}}


# ---------------------------------------------------------------------------------------------------------------- reading
def read_trace(path):
    gj = json.load(open(path))
    gp = gj["metadata"].get("groundMPerPx", geo.GROUND_PX_M)
    lines = {}
    for f in gj["features"]:
        p = f["properties"]
        if p.get("kind") != "fittedLine":
            continue
        a, b = (np.array(v, float) for v in p["localEnds_m"])
        u = (b - a) / np.hypot(*(b - a))
        se_m = p["offsetSePx"] * gp
        lines[p["name"]] = {"p": 0.5 * (a + b), "u": u, "n": np.array([-u[1], u[0]]), "se_off_m": se_m,
                            "sig_fit_m": math.hypot(ol.FIT_INFLATE * se_m, 0.5 * p["rmsPx"] * gp),
                            "se_ang": math.radians(p["angleSeDeg"]), "h": float(p["heightAboveGroundM"]), "s_h": float(p.get("heightSlopePerM", 0.0)), "rms_px": p["rmsPx"],
                            "coverage": p["coverage"], "span_m": p["lengthSpanM"]}
    return {"epoch": gj["metadata"]["epoch"], "meta": gj["metadata"], "lines": lines, "path": path}


def good(l, max_rms=1.0, min_cov=0.6):
    return l["rms_px"] <= max_rms and l["coverage"] >= min_cov


# ---------------------------------------------------------------------------------------------------------------- lean
def relative_solutions(traces, ref, names=None, max_rms=1.0, check_max_rms=1.3):
    """Per epoch registration + lean against the reference. Check epochs (satellite imagery, usedInConsensus false) use a looser
    line quality limit and no offsets of sloped lines (their leans are too large for the mid-point approximation)."""
    R = traces[ref]["lines"]
    out = {}
    for e, t in traces.items():
        if e == ref:
            continue
        chk = not t["meta"].get("usedInConsensus", True)
        lim = check_max_rms if chk else max_rms
        use = [k for k in (names or R) if k in R and k in t["lines"] and good(R[k], max_rms) and good(t["lines"][k], lim)]
        if len(use) < 5:
            out[e] = None
            continue
        out[e] = lean.relative_lean(t["lines"], R, use, offset_max_slope=0.15 if chk else None)
        out[e]["n_lines"] = len(use)
    return out


def gauge(rel, prior_sigma_a=0.15):
    """Minimum-norm common lean: leans a_e = a_ref + da_e; choose a_ref so that sum a_e = 0."""
    das = [np.zeros(2)] + [r["da"] for r in rel.values() if r is not None]
    n = len(das)
    a_ref = -np.mean(das, axis=0)
    return a_ref, prior_sigma_a / math.sqrt(n), n


def move_line(l, shift, a=None):
    """Line moved by the image shift (b + h a) of its mid point; with the lean vector a also rotated back by the direction change
    a line whose height changes along it picks up (s_h * n.a radians)."""
    m = dict(l)
    m["p"] = l["p"] - shift
    if a is not None and abs(l.get("s_h", 0.0)) > 0:
        rot = l["s_h"] * float(l["n"] @ np.asarray(a))
        c, s_ = math.cos(-rot), math.sin(-rot)
        u = np.array([c * l["u"][0] - s_ * l["u"][1], s_ * l["u"][0] + c * l["u"][1]])
        m["u"], m["n"] = u, np.array([-u[1], u[0]])
    return m


# ---------------------------------------------------------------------------------------------------------------- combine
def rel_sigma_along(r, l):
    """Standard error (m) along the line normal of the epoch's move b_e + h a_e, from the regression covariance."""
    if r is None:
        return 0.0
    n = l["n"]
    v = np.array([n[0], n[1], l["h"] * n[0], l["h"] * n[1]])
    return float(math.sqrt(max(0.0, v @ r["cov"] @ v)))


def combine(traces, rel, a_ref, ref, names, sys_m=0.10, only=None):
    """Consensus line per name from the epochs in `only` (default all). Returns ({name: line}, {name: per-epoch info})."""
    R = traces[ref]["lines"]
    cons, info = {}, {}
    for k in names:
        members = []
        for e, t in traces.items():
            if only is not None and e not in only:
                continue
            if k not in t["lines"]:
                continue
            if e == ref:
                b, a = np.zeros(2), a_ref
            else:
                r = rel.get(e)
                if r is None:
                    continue
                b, a = r["db"], a_ref + r["da"]
            l = t["lines"][k]
            ml = move_line(l, b + l["h"] * a, a)
            ml["sig_fit_m"] = math.hypot(l["sig_fit_m"], rel_sigma_along(rel.get(e), l), ol.H_SIGMA_M * float(abs(a @ l["n"])))
            members.append((e, ml, l))
        if not members:
            continue
        base = members[0][1] if members[0][0] != ref else dict(next(m for m in members if m[0] == ref)[1])
        ds, ws, angs, wa = [], [], [], []
        for e, l, raw in members:
            ds.append(lean.offset(l, base))
            ws.append(1.0 / max(l["sig_fit_m"], 0.01) ** 2)
            ang = math.atan2(l["u"][1] * base["u"][0] - l["u"][0] * base["u"][1], l["u"] @ base["u"])
            angs.append(ang)
            wa.append(1.0 / max(l["se_ang"] * ol.FIT_INFLATE, math.radians(0.1)) ** 2)
        ds, ws, angs, wa = map(np.array, (ds, ws, angs, wa))
        dbar = float(np.sum(ws * ds) / np.sum(ws))
        sig_stat = 1.0 / math.sqrt(float(np.sum(ws)))
        spread = float(np.std(ds, ddof=1)) if len(ds) > 1 else None
        if spread is not None:
            sig_stat = max(sig_stat, spread / math.sqrt(len(ds)))     # epochs disagree more than their fits say: trust the spread
        abar = float(np.sum(wa * angs) / np.sum(wa))
        c, s = math.cos(abar), math.sin(abar)
        u = np.array([c * base["u"][0] - s * base["u"][1], s * base["u"][0] + c * base["u"][1]])
        line = {"p": base["p"] + base["n"] * dbar, "u": u, "n": np.array([-u[1], u[0]]),
                "se_off_m": sig_stat, "sig_fit_m": sig_stat, "se_ang": 1.0 / math.sqrt(float(np.sum(wa))),
                "h": float(np.mean([l["h"] for _, l, _ in members])), "rms_px": float(np.mean([r["rms_px"] for _, _, r in members])),
                "coverage": float(np.mean([r["coverage"] for _, _, r in members])), "n_epochs": len(members)}
        cons[k] = line
        flags = []
        for (e, l, raw), d in zip(members, ds):
            z = (d - dbar) / math.hypot(l["sig_fit_m"], sig_stat)
            if abs(z) > 3:
                flags.append(e)
        info[k] = {"epochs": [e for e, _, _ in members], "offsetsM": {e: round(float(d), 3) for (e, _, _), d in zip(members, ds)},
                   "consensusOffsetM": round(dbar, 3), "sdBetweenEpochsM": None if spread is None else round(spread, 3),
                   "sigmaStatM": round(sig_stat, 3), "conflictEpochs": flags}
    return cons, info


def epoch_vertices(traces, rel, a_ref, ref, pairs):
    """Per-epoch vertex positions in the lean-free frame (where both lines exist), for the spread."""
    out = {}
    for e, t in traces.items():
        if e == ref:
            b, a = np.zeros(2), a_ref
        elif rel.get(e) is not None:
            b, a = rel[e]["db"], a_ref + rel[e]["da"]
        else:
            continue
        mv = {k: move_line(l, b + l["h"] * a, a) for k, l in t["lines"].items()}
        vs = {}
        for name, (p, q) in pairs.items():
            if p in mv and q in mv:
                v = ol.intersect(mv[p], mv[q])
                if v is not None:
                    vs[name] = v
        out[e] = vs
    return out


def shoelace(V):
    return ol.shoelace(np.asarray(V))


def polygon_mask(poly, X, Y):
    import dsm_planes as dp
    return dp.point_in_poly(X, Y, np.asarray(poly))


def iou(polyA, polyB, step=0.05):
    A, B = np.asarray(polyA), np.asarray(polyB)
    lo = np.minimum(A.min(0), B.min(0)) - 0.5
    hi = np.maximum(A.max(0), B.max(0)) + 0.5
    xs = np.arange(lo[0], hi[0], step)
    ys = np.arange(lo[1], hi[1], step)
    X, Y = np.meshgrid(xs, ys)
    ma, mb = polygon_mask(A, X, Y), polygon_mask(B, X, Y)
    return float((ma & mb).sum() / max(1, (ma | mb).sum())), float(ma.sum() * step * step), float(mb.sum() * step * step)


def best_shift(poly, ref_poly, rng_m=2.0, step=0.05):
    """Translation of `poly` that maximises IoU with ref_poly (coarse-to-fine). Returns (dx, dy, iou)."""
    best = (0.0, 0.0, -1)
    for dx in np.arange(-rng_m, rng_m + 1e-9, 0.1):
        for dy in np.arange(-rng_m, rng_m + 1e-9, 0.1):
            v = iou(np.asarray(poly) + [dx, dy], ref_poly, step=0.1)[0]
            if v > best[2]:
                best = (float(dx), float(dy), v)
    return best


# ---------------------------------------------------------------------------------------------------------------- driver
def run(cfg, base_dir):
    traces = {}
    for p in cfg["traces"]:
        t = read_trace(os.path.join(base_dir, p))
        traces[t["epoch"]] = t
    ref = cfg["referenceEpoch"]
    rel = relative_solutions(traces, ref, max_rms=cfg.get("leanMaxRmsPx", 1.0))
    in_cons = [e for e, t in traces.items() if t["meta"].get("usedInConsensus", True)]
    # the zero-mean-lean gauge is for the City orthos only (satellite imagery has its own, much larger, off-nadir lean)
    a_ref, sig_gauge, n_ep = gauge({e: r for e, r in rel.items() if e in in_cons}, cfg.get("priorSigmaA", 0.15))
    pairs = {v["name"]: tuple(v["lines"]) for v in cfg["vertices"]}
    names = sorted({k for p in pairs.values() for k in p} | set(cfg.get("extraLines", [])))
    cons, info = combine(traces, rel, a_ref, ref, names, sys_m=cfg.get("edgeDefinitionSysM", 0.10), only=in_cons)
    order = [v["name"] for v in cfg["vertices"]]
    plist = [pairs[n] for n in order]
    res = ol.propagate(cons, plist, a_hat=(0.0, 0.0), sigma_a=(sig_gauge, sig_gauge), n=cfg.get("mcSamples", 3000),
                       sys_off_m=cfg.get("edgeDefinitionSysM", 0.10), h_sigma=ol.H_SIGMA_M)
    res_stat = ol.propagate(cons, plist, a_hat=(0.0, 0.0), sigma_a=(0.0, 0.0), n=cfg.get("mcSamples", 3000), sys_off_m=cfg.get("edgeDefinitionSysM", 0.10), h_sigma=0.0)
    ev = {e: v for e, v in epoch_vertices(traces, rel, a_ref, ref, pairs).items() if e in in_cons}
    reliable = {e: {n for n, (p, q) in pairs.items() if all(good(traces[e]["lines"][k], 1.2) for k in (p, q) if k in traces[e]["lines"]) and p in traces[e]["lines"] and q in traces[e]["lines"]} for e in ev}
    ev = {e: {n: v for n, v in vs.items() if n in reliable[e]} for e, vs in ev.items()}
    spread = {}
    V = {n: res["vertices"][i] for i, n in enumerate(order)}
    for i, n in enumerate(order):
        pts = {e: ev[e][n] for e in ev if n in ev[e]}
        dev = {e: float(np.hypot(*(p - V[n]))) for e, p in pts.items()}
        sd_c = math.sqrt(float(np.trace(res_stat["vertexCov"][i])))      # without the common lean: the part the epochs can disagree about
        spread[n] = {"epochsUsed": sorted(pts), "deviationFromConsensusM": {e: round(d, 3) for e, d in dev.items()},
                     "maxDeviationM": round(max(dev.values()), 3) if dev else None, "consensusSdM": round(sd_c, 3)}
    out = {"reference": ref, "gauge": {"aRef": a_ref.tolist(), "sigmaA": sig_gauge, "epochs": n_ep, "priorSigmaA": cfg.get("priorSigmaA", 0.15)},
           "relative": {e: (None if r is None else {"db_m": r["db"].tolist(), "da": r["da"].tolist(), "sdDa": np.sqrt(np.diag(r["cov"]))[2:].tolist(),
                                                    "sdDb_m": np.sqrt(np.diag(r["cov"]))[:2].tolist(), "chi2dof": r["chi2dof"], "lines": r["used"],
                                                    "residualM": {k: round(float(v), 3) for k, v in r["resid"].items()}}) for e, r in rel.items()},
           "lines": info, "order": order, "vertices": {n: V[n].tolist() for n in order},
           "vertexCov": {n: np.asarray(res["vertexCov"][i]).tolist() for i, n in enumerate(order)},
           "vertexCovStat": {n: np.asarray(res_stat["vertexCov"][i]).tolist() for i, n in enumerate(order)},
           "areaM2": res["area"], "areaM2Sd": res["areaSd"], "perimeterM": res["perimeter"], "perimeterMSd": res["perimeterSd"],
           "edgeLengthsM": {"%s-%s" % (order[i], order[(i + 1) % len(order)]): [float(res["lengths"][i]), float(res["lengthsSd"][i])] for i in range(len(order))},
           "vertexSpread": spread, "consLines": {k: {"p": l["p"].tolist(), "u": l["u"].tolist(), "h": l["h"], "sigmaM": l["sig_fit_m"], "nEpochs": l["n_epochs"]} for k, l in cons.items()}}
    conflicts = [("line", k, e) for k, i in info.items() for e in i["conflictEpochs"]]
    for n, s in spread.items():
        for e, d in s["deviationFromConsensusM"].items():
            sig = math.hypot(s["consensusSdM"], 0.15)
            if d > 3 * sig:
                conflicts.append(("vertex", n, e))
    out["conflicts"] = conflicts
    # check epochs: residual of each of their lines against the consensus line (after their own relative registration + lean)
    checks = {}
    for e, t in traces.items():
        if e in in_cons:
            continue
        r = rel.get(e)
        if r is None:
            checks[e] = {"used": False, "reason": "fewer than 5 good lines in common with the reference"}
            continue
        b, a = r["db"], a_ref + r["da"]
        res = {}
        for k, l in t["lines"].items():
            if k not in cons:
                continue
            ml = move_line(l, b + l["h"] * a, a)
            d = lean.offset(ml, cons[k])
            sig = math.hypot(l["sig_fit_m"], rel_sigma_along(r, l), cons[k]["sig_fit_m"])
            res[k] = {"residualM": round(float(d), 3), "sigmaM": round(sig, 3), "z": round(float(d / sig), 1), "rmsPx": round(l["rms_px"], 2)}
        checks[e] = {"used": True, "date": t["meta"].get("date"), "relLean": r["da"].tolist(), "relReg_m": r["db"].tolist(), "chi2dof": r["chi2dof"], "coreLines": r["used"], "lines": res,
                     "maxAbsResidualCoreM": max(abs(res[k]["residualM"]) for k in r["used"] if k in res)}
    out["checkEpochs"] = checks
    out["consensusEpochs"] = in_cons
    return out


def consensus_geojson(out, cfg):
    order = out["order"]
    V = np.array([out["vertices"][n] for n in order])
    gx, gy = geo.local_to_grid(V[:, 0], V[:, 1])
    ring = [[float(gx[i]), float(gy[i])] for i in range(len(V))]
    ring.append(ring[0])
    feats = [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": {
        "kind": "roofOutline", "valueLabel": "Inferred", "planAreaFt2": round(out["areaM2"] * ol.M2_TO_FT2, 0), "planAreaFt2Sd": round(out["areaM2Sd"] * ol.M2_TO_FT2, 0),
        "planAreaM2": round(out["areaM2"], 2), "planAreaM2Sd": round(out["areaM2Sd"], 2), "perimeterFt": round(out["perimeterM"] * ol.M_TO_FT, 1),
        "perimeterFtSd": round(out["perimeterMSd"] * ol.M_TO_FT, 1), "epochs": sorted({e for i in out["lines"].values() for e in i["epochs"]}),
        "georefCommonSigmaM": ol.GEOREF_COMMON_M, "note": cfg.get("note", "")}}]
    for i, n in enumerate(order):
        c = np.array(out["vertexCov"][n])
        s = out["vertexSpread"][n]
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(gx[i]), float(gy[i])]}, "properties": {
            "kind": "vertex", "name": n, "localXY_m": [round(float(V[i, 0]), 3), round(float(V[i, 1]), 3)], "sdEast_m": round(math.sqrt(c[0][0]), 3),
            "sdNorth_m": round(math.sqrt(c[1][1]), 3), "covLocal_m2": c.round(5).tolist(),
            "sdEastWithoutCommonLean_m": round(math.sqrt(out["vertexCovStat"][n][0][0]), 3), "sdNorthWithoutCommonLean_m": round(math.sqrt(out["vertexCovStat"][n][1][1]), 3),
            "sdNote": "sdEast/sdNorth include the common lean (gauge) sigma and the height error; the WithoutCommonLean values are the shape-relative part", "epochsUsed": s["epochsUsed"],
            "maxEpochDeviation_m": s["maxDeviationM"], "valueLabel": "Inferred"}})
    for i, n in enumerate(order):
        j = (i + 1) % len(order)
        L, sd = out["edgeLengthsM"]["%s-%s" % (n, order[j])]
        feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[float(gx[i]), float(gy[i])], [float(gx[j]), float(gy[j])]]},
                      "properties": {"kind": "outlineEdge", "from": n, "to": order[j], "lengthFt": round(L * ol.M_TO_FT, 1), "lengthFtSd": round(sd * ol.M_TO_FT, 1),
                                     "lengthM": round(L, 3), "lengthMSd": round(sd, 3), "valueLabel": "Inferred"}})
    for k, l in out["consLines"].items():
        p, u = np.array(l["p"]), np.array(l["u"])
        a, b = p - u * 6.0, p + u * 6.0
        ga, gb = geo.local_to_grid(*a), geo.local_to_grid(*b)
        info = out["lines"][k]
        feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[float(ga[0]), float(ga[1])], [float(gb[0]), float(gb[1])]]},
                      "properties": {"kind": "consensusLine", "name": k, "sigmaOffsetM": round(l["sigmaM"], 3), "heightAboveGroundM": round(l["h"], 2),
                                     "epochs": info["epochs"], "offsetByEpochM": info["offsetsM"], "sdBetweenEpochsM": info["sdBetweenEpochsM"],
                                     "conflictEpochs": info["conflictEpochs"], "valueLabel": "Inferred", "localMid_m": [round(float(v), 3) for v in p],
                                     "localDir": [round(float(v), 5) for v in u]}})
    return {"type": "FeatureCollection", "crs": CRS, "name": "consensus", "metadata": {
        "about": "Consensus of the epoch traces after relative registration and lean (lean.py), per-line inverse-variance combination",
        "gauge": out["gauge"], "georef": "local frame = state address point; common georef sigma %.1f m not applied" % ol.GEOREF_COMMON_M}, "features": feats}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args(argv)
    cfg = json.load(open(a.config))
    out = run(cfg, os.path.dirname(os.path.abspath(a.config)))
    os.makedirs(a.out_dir, exist_ok=True)
    json.dump(consensus_geojson(out, cfg), open(os.path.join(a.out_dir, "consensus.geojson"), "w"), indent=1)
    json.dump(out, open(os.path.join(a.out_dir, "reconcile.json"), "w"), indent=1)
    print("consensus area %.0f +- %.0f ft2, perimeter %.1f +- %.1f ft; gauge aRef=(%.3f, %.3f) +- %.3f; conflicts: %s" % (
        out["areaM2"] * ol.M2_TO_FT2, out["areaM2Sd"] * ol.M2_TO_FT2, out["perimeterM"] * ol.M_TO_FT, out["perimeterMSd"] * ol.M_TO_FT,
        out["gauge"]["aRef"][0], out["gauge"]["aRef"][1], out["gauge"]["sigmaA"], out["conflicts"] or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
