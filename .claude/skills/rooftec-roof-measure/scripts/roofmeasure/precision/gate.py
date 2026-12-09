"""The answer-key gate: seeded synthetic houses -> synthetic sensors -> `pipeline.measure` -> per-line errors against the exact geometry.

One function per house (`run_house`) and one summary (`summarize`). Everything is offline and seeded, so a re-run gives the same table.
The synthetic sensors are TEST inputs for the algorithm (see synth.py); the starting model is the truth perturbed by what a footprint
and a rough DSM read would give: rectangle edges +- 0.30 m, eave height +- 0.15 m, slope +- 0.03 in tan, roof axis +- 2 degrees.
"""
import math
import time

import numpy as np

from . import fit as F
from . import pipeline as P
from . import synth as S
from . import wings as WG

TARGET_M = 0.1524            # 6 in
FT = 3.280839895
KINDS = ["office", "gable", "T", "hip", "L", "office"]


def perturbed_init(house, seed, sd_edge=0.30, sd_he=0.15, sd_t=0.03, sd_theta_deg=2.0):
    rng = np.random.default_rng(seed + 100)
    ws = []
    for w in house.wings:
        p = np.array(w.params())
        p[:4] += rng.normal(0, sd_edge, 4)
        p[4] += rng.normal(0, sd_he)
        p[5] += rng.normal(0, sd_t)
        ws.append(WG.Wing.from_params(p, w.axis, w.hip, None))
    theta0 = house.theta + math.radians(rng.normal(0, sd_theta_deg))
    return ws, theta0


def footprint_for(house, seed):
    """A footprint as the state's lidar product gives it: the roof outline moved by a random 0.3 m, buffered by +-0.25 m, rotated +-1 degree. No topology."""
    from shapely import affinity
    rng = np.random.default_rng(seed + 300)
    o = WG.outline(house.wings)
    o = affinity.rotate(o, math.degrees(house.theta), origin=(0, 0))
    o = affinity.rotate(o, rng.normal(0, 1.0), origin=(0, 0))
    o = affinity.translate(o, *rng.normal(0, 0.3, 2))
    return o.buffer(float(rng.normal(0, 0.25))).simplify(0.2)


def _run_house(seed, kind=None, stat="mean", sensor_kwargs=None, sigma_sys_m=F.SIGMA_SYS_M, log=None, tape_sigma_m=None, blind=False, tape_placement=False):
    t0 = time.time()
    house = S.random_house(seed, kind)
    dsm = S.make_dsm(house, seed, stat=stat)
    o = S.render_ortho(house, seed, **(sensor_kwargs or {}))
    ortho = F.Ortho(o["img"], o["mPerPx"], o["x0"], o["y0"])
    ws0, th0 = perturbed_init(house, seed)
    fixed = set(tuple(x) for x in house.meta["hidden"])
    out = {"seed": seed, "kind": house.meta["kind"], "stat": stat, "tiltDeg": o["tilt_deg"], "trueL": o["L"].tolist(), "trueR": o["R"].tolist(),
           "camH": 1.0 / o["kappa"]}
    try:
        tapes = ()
        if tape_sigma_m:
            # two tapes, read on the exact roof with a +-sigma error: the main block's span across the ridge (eave to eave) and one rake
            tl = WG.lines(house.wings)
            span_key = "W0.span"
            rake = ([l for l in tl if l["type"] == "rake" and l["id"].startswith("rake:W0.")] or [l for l in tl if l["id"].startswith("eave:W0.E")])[0]   # a hip roof has no rake: use a hip-end eave
            rng = np.random.default_rng(seed + 900)
            tapes = ((span_key, WG.plan_dims(house.wings)[span_key] + rng.normal(0, tape_sigma_m), tape_sigma_m),
                     (rake["id"], rake["lengthM"] + rng.normal(0, tape_sigma_m), tape_sigma_m))
        if blind:
            from . import blind as B
            r = B.measure_blind(dsm, ortho, footprint_for(house, seed), log=log)
            out["topology"] = r["topology"]
        else:
            if tape_sigma_m and tape_placement:
                # wing placement tapes on top of the two: the garage (wing) width and the main south eave piece west of the wing
                tl = {l["id"]: l for l in WG.lines(house.wings)}
                pd = WG.plan_dims(house.wings)
                extra = []
                if len(house.wings) > 1:
                    extra.append(("W1.span", pd["W1.span"] + rng.normal(0, tape_sigma_m), tape_sigma_m))
                if "eave:W0.A#0" in tl:
                    extra.append(("eave:W0.A#0", tl["eave:W0.A#0"]["lengthM"] + rng.normal(0, tape_sigma_m), tape_sigma_m))
                tapes = tuple(tapes) + tuple(extra)
            r = P.measure(ws0, th0, fixed, dsm, ortho, sigma_sys_m=sigma_sys_m, log=log, tapes=tapes)
    except Exception as ex:                       # a house the algorithm cannot handle is a failure, counted
        out["error"] = repr(ex)
        out["seconds"] = time.time() - t0
        return out
    truth = {l["id"]: l for l in WG.lines(house.wings)}
    rows = []
    for k, l in sorted(truth.items()):
        m = r["lengths"].get(k)
        rows.append({"id": k, "type": l["type"], "truthM": l["lengthM"], "measM": m, "sigmaM": r["sigma"].get(k) if m is not None else None, "check": r["check"].get(k) if m is not None else ["missing"]})
    out["lines"] = rows
    extra = sorted(set(r["lengths"]) - set(truth))
    out["extraLines"] = extra
    out["plan"] = [{"id": k, "truthM": v, "measM": r["plan"].get(k), "sigmaM": r["planSigma"].get(k)} for k, v in sorted(WG.plan_dims(house.wings).items())]
    out["fitted"] = {"L": r["L"].tolist(), "R": r["R"].tolist(), "kappa": r["kappa"], "chi2": r["chi2"]}
    out["pitch"] = [{"wing": i, "truthTan": w.ta, "measTan": r["wings"][i].ta, "sigmaTan": float(math.sqrt(max(r["fit"].cov[r["fit"].m.NG + 6 * i + 5, r["fit"].m.NG + 6 * i + 5], 0)))}
                    for i, w in enumerate(house.wings)]
    out["totalsTruthM"] = WG.totals(list(truth.values()))
    out["totalsMeasM"] = WG.totals([r["lines"][k] for k in r["lines"]])
    out["areaTruthM2"] = WG.sloped_area(house.wings)
    out["areaMeasM2"] = WG.sloped_area(r["wings"])
    out["tapes"] = [list(t) for t in tapes]
    out["seconds"] = time.time() - t0
    return out


def run_house(seed, kind=None, **kw):
    """One house; any exception anywhere (in the sensors, the fit or the scoring) becomes a failed house with its traceback, never a crashed run."""
    import traceback
    try:
        return _run_house(seed, kind, **kw)
    except Exception:
        return {"seed": seed, "kind": kind, "error": traceback.format_exc()[-600:], "seconds": 0.0}


def _stats(errs, sigs):
    errs = np.asarray(errs, float)
    n = len(errs)
    if n == 0:
        return None
    within = float(np.mean(np.abs(errs) <= TARGET_M))
    z = np.abs(errs) / np.maximum(np.asarray(sigs, float), 1e-6)
    return {"n": n, "within6in": round(within, 3), "biasM": round(float(np.mean(errs)), 4), "rmsM": round(float(np.sqrt(np.mean(errs ** 2))), 4),
            "p95AbsM": round(float(np.percentile(np.abs(errs), 95)), 4), "medianSigmaM": round(float(np.median(sigs)), 4),
            "cover95": round(float(np.mean(z <= 1.96)), 3), "kFor95": round(float(np.percentile(z, 95)) / 1.96, 2)}


def summarize(results):
    ok = [r for r in results if "lines" in r]
    rows = [(r["seed"], l) for r in ok for l in r["lines"]]
    by = {}
    for seed, l in rows:
        by.setdefault(l["type"], []).append(l)
    out = {"houses": len(results), "failedHouses": len(results) - len(ok), "types": {}, "missingLines": 0}
    allerr, allsig = [], []
    for typ, ls in sorted(by.items()):
        miss = [l for l in ls if l["measM"] is None]
        got = [l for l in ls if l["measM"] is not None]
        e = [l["measM"] - l["truthM"] for l in got]
        s = [l["sigmaM"] for l in got]
        st = _stats(e, s) or {}
        st["missing"] = len(miss)
        st["n_truth"] = len(ls)
        st["within6inCountingMissing"] = round(sum(abs(x) <= TARGET_M for x in e) / len(ls), 3)
        out["types"][typ] = st
        allerr += e
        allsig += s
        out["missingLines"] += len(miss)
    out["all"] = _stats(allerr, allsig)
    pl = [p for r in ok for p in r["plan"] if p["measM"] is not None]
    out["planDims"] = _stats([p["measM"] - p["truthM"] for p in pl], [p["sigmaM"] for p in pl])
    # honesty of the printed claim "meets 6 in": lines whose 95% half-width (1.96 sigma) is within 6 in
    claim = [(abs(l["measM"] - l["truthM"]) <= TARGET_M) for r in ok for l in r["lines"] if l["measM"] is not None and 1.96 * l["sigmaM"] <= TARGET_M]
    out["claimMeets6in"] = {"claimed": len(claim), "actuallyWithin": int(sum(claim)), "share": round(float(np.mean(claim)), 3) if claim else None}
    # with the gross-misfit flag: a line that prints "check" never claims 6 in
    allm = [l for r in ok for l in r["lines"] if l["measM"] is not None]
    flagged = [l for l in allm if l.get("check")]
    bad = [l for l in allm if abs(l["measM"] - l["truthM"]) > TARGET_M]
    caught = [l for l in bad if l.get("check")]
    claim2 = [(abs(l["measM"] - l["truthM"]) <= TARGET_M) for l in allm if not l.get("check") and 1.96 * l["sigmaM"] <= TARGET_M]
    out["checkFlag"] = {"lines": len(allm), "flaggedCheck": len(flagged), "wrongLines": len(bad), "wrongLinesFlagged": len(caught),
                        "wrongButUnflagged": len(bad) - len(caught), "claimsAfterFlag": len(claim2), "claimsActuallyWithin": int(sum(claim2)),
                        "claimShareAfterFlag": round(float(np.mean(claim2)), 3) if claim2 else None,
                        "withinShareOfUnflagged": round(float(np.mean([abs(l["measM"] - l["truthM"]) <= TARGET_M for l in allm if not l.get("check")])), 3) if len(allm) > len(flagged) else None}
    out["coverage95"] = out["all"]["cover95"] if out.get("all") else None
    ar = [100.0 * (r["areaMeasM2"] - r["areaTruthM2"]) / r["areaTruthM2"] for r in ok if "areaMeasM2" in r]
    out["areaErrPct"] = {"n": len(ar), "median": round(float(np.median(ar)), 2), "p95Abs": round(float(np.percentile(np.abs(ar), 95)), 2)} if ar else None
    pe = [math.degrees(math.atan(p["measTan"]) - math.atan(p["truthTan"])) for r in ok for p in r["pitch"]]
    out["pitchErrDeg"] = {"n": len(pe), "medianAbs": round(float(np.median(np.abs(pe))), 3), "p95Abs": round(float(np.percentile(np.abs(pe), 95)), 3)} if pe else None
    out["p95AbsIn"] = round(out["all"]["p95AbsM"] / 0.0254, 1) if out.get("all") else None
    return out


# ------------------------------------------------------------------ files (the J4 sensor writes one folder per house)

def study_rows(truth_lines, meas_lines, area_t, area_m, area_sigma, pitch_t, pitch_m):
    """One house against roofmeasure.study.score (Stage 1 limits; the 6 in per-line test is in `summarize`)."""
    from .. import study
    from ..units import m2_to_ft2, m_to_ft
    def tot(lns):
        t = {k: 0.0 for k in ("ridge", "hip", "valley", "eave", "rake")}
        for l in lns:
            if l["type"] in t:
                t[l["type"]] += l["lengthM"]
        return t
    tt, mm = tot(truth_lines), tot(meas_lines)
    summary = {"slopedAreaFt2": m2_to_ft2(area_m), "predominantPitchIn12": 12 * pitch_m,
               "edgeTotals": {k: {"lengthFt": m_to_ft(v)} for k, v in mm.items()},
               "areaRange": {"lowFt2": m2_to_ft2(area_m - 2 * area_sigma), "highFt2": m2_to_ft2(area_m + 2 * area_sigma), "plusMinusPct": round(200 * area_sigma / area_m, 2)}}
    truth = {"source": "synthetic answer key", "slopedAreaFt2": m2_to_ft2(area_t), "predominantPitchIn12": 12 * pitch_t,
             "edgesFt": {k: m_to_ft(v) for k, v in tt.items()}}
    return study.score(summary, truth, mode="stage1")


def run_dir(d, stat="mean", sigma_sys_m=F.SIGMA_SYS_M, log=None):
    """Score one J4 house folder (truth.json, dsm.npz, ortho.png, meta.json) with the same pipeline as `run_house`."""
    import json
    import os
    from PIL import Image
    t0 = time.time()
    truth = json.load(open(os.path.join(d, "truth.json")))
    meta = json.load(open(os.path.join(d, "meta.json")))
    z = np.load(os.path.join(d, "dsm_%s.npz" % stat))
    dsm = {"X": z["X"], "Y": z["Y"], "Z": z["Z"], "cell": float(z["cell"])}
    img = np.array(Image.open(os.path.join(d, "ortho.png")).convert("L"), float)
    ortho = F.Ortho(img, meta["mPerPx"], meta["x0"], meta["y0"])
    wings = [WG.Wing(w["u0"], w["u1"], w["v0"], w["v1"], w["he"], w["t"], w["t"], axis=w["axis"], hip=w["hip"]) for w in truth["wings"]]

    class H:                      # just what perturbed_init needs
        pass
    h = H()
    h.wings, h.theta = wings, truth["theta"]
    ws0, th0 = perturbed_init(h, truth["seed"])
    fixed = set(tuple(x) for x in truth["hidden"])
    out = {"seed": truth["seed"], "kind": truth["kind"], "tiltDeg": math.degrees(math.atan(math.hypot(*meta["L"]))), "trueL": meta["L"], "trueR": meta["R"],
           "camH": meta["cameraHeightM"]}
    try:
        r = P.measure(ws0, th0, fixed, dsm, ortho, sigma_sys_m=sigma_sys_m, log=log)
    except Exception as ex:
        out["error"] = repr(ex)
        out["seconds"] = time.time() - t0
        return out
    tl = {l["id"]: l for l in truth["lines"]}
    out["lines"] = [{"id": k, "type": l["type"], "truthM": l["lengthM"], "measM": r["lengths"].get(k), "sigmaM": r["sigma"].get(k) if k in r["lengths"] else None, "check": r["check"].get(k) if k in r["lengths"] else ["missing"]}
                    for k, l in sorted(tl.items())]
    out["plan"] = [{"id": k, "truthM": v, "measM": r["plan"].get(k), "sigmaM": r["planSigma"].get(k)} for k, v in sorted(truth["plan"].items())]
    out["fitted"] = {"L": r["L"].tolist(), "R": r["R"].tolist(), "kappa": r["kappa"], "chi2": r["chi2"]}
    out["pitch"] = [{"wing": i, "truthTan": w.ta, "measTan": r["wings"][i].ta} for i, w in enumerate(wings)]
    area_t = WG.sloped_area(wings)
    area_m = WG.sloped_area(r["wings"])
    out["areaTruthM2"], out["areaMeasM2"], out["areaSigmaM2"] = area_t, area_m, getattr(r["fit"], "area_sigma", 0.0)
    try:
        out["studyScore"] = study_rows([dict(type=l["type"], lengthM=l["lengthM"]) for l in tl.values()],
                                       [dict(type=l["type"], lengthM=l["lengthM"]) for l in r["lines"].values()],
                                       area_t, area_m, out["areaSigmaM2"], wings[0].ta, r["wings"][0].ta)["rules"]
    except Exception as ex:
        out["studyScore"] = {"error": repr(ex)}
    out["seconds"] = time.time() - t0
    return out
