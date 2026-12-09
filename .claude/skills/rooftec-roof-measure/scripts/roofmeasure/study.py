"""Accuracy study helper (plan experiment 027): compare a measured roof.json with ground truth.

Truth file (JSON, any subset of the keys):
    {"source": "tape and pitch gauge, 2026-11-20",
     "slopedAreaFt2": 3300, "predominantPitchIn12": 6,
     "edgesFt": {"ridge": 79, "hip": 0, "valley": 29, "eave": 135, "rake": 190}}

Targets are the plan's: area within 2 %, pitch within 1 degree, each line total within 3 % or 2 ft.

The second half of this file is the studio-jobs study (two roofs, see references/validation.md): `score` applies the
Stage 1 rule adapted for 2 roofs (and the desk method's own label), `desk_from_points` runs the Missoula desk method on
lidar points of any roof, and `run_study` ties the Sioux Falls and Missoula comparisons together.
"""
import math

AREA_PCT = 2.0
PITCH_DEG = 1.0
EDGE_PCT = 3.0
EDGE_FT = 2.0


def compare(doc, truth):
    """Return (rows, passed). Each row: dict(what, measured, truth, diff, limit, ok)."""
    rows = []
    s = doc["summary"]
    if truth.get("slopedAreaFt2"):
        t = float(truth["slopedAreaFt2"])
        d = 100 * (s["slopedAreaFt2"] - t) / t
        rows.append({"what": "Sloped area (sq ft)", "measured": s["slopedAreaFt2"], "truth": t, "diff": "%+.1f%%" % d,
                     "limit": "2%", "ok": abs(d) <= AREA_PCT})
    if truth.get("predominantPitchIn12") is not None:
        t = float(truth["predominantPitchIn12"])
        d = s["predominantPitchDeg"] - math.degrees(math.atan(t / 12))
        rows.append({"what": "Predominant pitch (x/12)", "measured": s["predominantPitchIn12"], "truth": t,
                     "diff": "%+.1f deg" % d, "limit": "1 deg", "ok": abs(d) <= PITCH_DEG})
    for k, t in (truth.get("edgesFt") or {}).items():
        if k not in s["edgeTotals"]:
            raise ValueError("unknown line type %r in truth file" % k)
        m = s["edgeTotals"][k]["lengthFt"]
        d = m - float(t)
        lim = max(EDGE_FT, EDGE_PCT / 100 * float(t))
        rows.append({"what": "%s (ft)" % k.capitalize(), "measured": m, "truth": float(t), "diff": "%+.1f ft" % d,
                     "limit": "%.1f ft" % lim, "ok": abs(d) <= lim})
    return rows, bool(rows) and all(r["ok"] for r in rows)


def markdown(doc, truth, rows, passed):
    L = ["# Accuracy check: footprint %s" % doc.get("footprintId"), "",
         "Truth source: %s. Result: **%s**." % (truth.get("source", "not stated"), "PASS" if passed else "FAIL"), "",
         "| What | Measured | Truth | Difference | Limit | OK |", "|---|---|---|---|---|---|"]
    for r in rows:
        L.append("| %s | %s | %s | %s | %s | %s |" % (r["what"], r["measured"], r["truth"], r["diff"], r["limit"], "yes" if r["ok"] else "NO"))
    L.append("")
    return "\n".join(L)


# ======================================================================================================================
# Studio jobs study (2 roofs). Pass rule: references/validation.md, "Pass rule for the accuracy study".
# ======================================================================================================================
import json
import os
import warnings

STAGE1_AREA_PCT = 3.0         # no roof more than 3 % off on area
STAGE1_PITCH_IN12 = 0.25      # main pitch within 1/4 in 12
STAGE1_EDGE_PCT = 3.0         # each line total within 3 % or 2 ft
STAGE1_EDGE_FT = 2.0
DESK_AREA_PCT = 10.0          # the desk label: "area within about 5 to 10%"
DESK_PITCH_IN12 = 1.0         # ... "pitch within about one step in twelve"
EDGE_TYPES = ("ridge", "hip", "valley", "eave", "rake")
LABELS = ("Draft", "Inferred", "Measured", "Illustrative")


def _edge_ft(summary, k):
    return float(summary["edgeTotals"][k]["lengthFt"])


def score(summary, truth, mode="stage1"):
    """Score one measured summary (a roof.json `summary` or `summarize`) against a truth dict.

    mode "stage1": the Stage 1 limits (area 3 %, pitch 1/4 in 12, each line 3 % or 2 ft).
    mode "desk": the desk method's own label (area 10 %, pitch 1 in 12); line limits are shown as reference only.
    Returns dict(rows, rules, pass_) where rules maps a short rule name to True/False and pass_ is all of them.
    Unknown truth is skipped, never read as 0: a truth key that is absent or None yields no row.
    """
    mode_desk = mode == "desk"
    rows = []
    rules = {}
    ar = summary.get("areaRange") or {}
    ta = truth.get("slopedAreaFt2")
    if ta:
        ta = float(ta)
        m = float(summary["slopedAreaFt2"])
        d = 100.0 * (m - ta) / ta
        lo, hi = ar.get("lowFt2"), ar.get("highFt2")
        inside = (lo is not None and hi is not None and lo <= ta <= hi)
        sig = float(truth.get("slopedAreaSigmaFt2") or 0.0)
        half = (hi - lo) / 2.0 if (lo is not None and hi is not None) else None
        overlap = half is not None and abs(m - ta) <= half + sig
        lim = DESK_AREA_PCT if mode_desk else STAGE1_AREA_PCT
        rows.append({"what": "Sloped area (sq ft)", "measured": m, "truth": ta, "diff": "%+.1f%%" % d, "errPct": round(d, 2),
                     "limit": "%g%%" % lim, "ok": abs(d) <= lim})
        rows.append({"what": "Truth inside the printed range", "measured": "%s to %s" % (lo, hi), "truth": ta,
                     "diff": "printed +-%s%%" % ar.get("plusMinusPct"), "limit": "inside", "ok": bool(inside),
                     "note": "ranges overlap (truth +-1 sigma): %s" % ("yes" if overlap else "no")})
        rules["areaInsideRange"] = bool(inside)
        rules["areaWithinLimit"] = abs(d) <= lim
        rules["rangesOverlap"] = bool(overlap)
    tp = truth.get("predominantPitchIn12")
    if tp is not None:
        tp = float(tp)
        m = float(summary["predominantPitchIn12"])
        d = m - tp
        lim = DESK_PITCH_IN12 if mode_desk else STAGE1_PITCH_IN12
        rows.append({"what": "Predominant pitch (x/12)", "measured": m, "truth": tp, "diff": "%+.2f in 12" % d, "errIn12": round(d, 3),
                     "limit": "%g in 12" % lim, "ok": abs(d) <= lim})
        rules["pitchWithinLimit"] = abs(d) <= lim
    line_ok = {}
    for k, t in (truth.get("edgesFt") or {}).items():
        if t is None or k not in summary["edgeTotals"]:
            continue
        t = float(t)
        m = _edge_ft(summary, k)
        d = m - t
        lim = max(STAGE1_EDGE_FT, STAGE1_EDGE_PCT / 100.0 * t)
        rows.append({"what": "%s (ft)" % k.capitalize(), "measured": m, "truth": t, "diff": "%+.1f ft" % d,
                     "errFt": round(d, 2), "errPct": None if t == 0 else round(100.0 * d / t, 1),
                     "limit": "%.1f ft" % lim, "ok": abs(d) <= lim, "reference": mode_desk})
        line_ok[k] = abs(d) <= lim
    te = truth.get("edgesFt") or {}
    if te.get("ridge") is not None and te.get("hip") is not None and "ridge" in summary["edgeTotals"] and "hip" in summary["edgeTotals"]:
        t = float(te["ridge"]) + float(te["hip"])
        m = _edge_ft(summary, "ridge") + _edge_ft(summary, "hip")
        lim = max(STAGE1_EDGE_FT, STAGE1_EDGE_PCT / 100.0 * t)
        rows.append({"what": "Ridge + hip, the cap run (ft)", "measured": round(m, 1), "truth": t, "diff": "%+.1f ft" % (m - t),
                     "errFt": round(m - t, 2), "errPct": round(100.0 * (m - t) / t, 1), "limit": "%.1f ft" % lim,
                     "ok": abs(m - t) <= lim, "diagnostic": True})
    rules["lines"] = line_ok
    rules["allLines"] = bool(line_ok) and all(line_ok.values())
    core = [rules.get("areaInsideRange"), rules.get("areaWithinLimit"), rules.get("pitchWithinLimit")]
    core = [c for c in core if c is not None]
    ok = bool(core) and all(core)
    if not mode_desk:
        ok = ok and rules["allLines"]
    return {"mode": mode, "rows": rows, "rules": rules, "pass": ok}


def scorecard_markdown(title, sc, truth):
    L = ["### %s" % title, "",
         "Truth: %s. Result against the %s rule: **%s**." % (truth.get("source", "not stated"),
                                                             "Stage 1" if sc["mode"] == "stage1" else "desk-label", "PASS" if sc["pass"] else "FAIL"), "",
         "| What | Measured | Truth | Difference | Limit | OK |", "|---|---|---|---|---|---|"]
    for r in sc["rows"]:
        ok = "yes" if r["ok"] else "NO"
        if r.get("reference"):
            ok += " (reference only)"
        if r.get("diagnostic"):
            ok += " (diagnostic, not scored)"
        L.append("| %s | %s | %s | %s | %s | %s |" % (r["what"], r["measured"], r["truth"], r["diff"], r["limit"], ok))
    L.append("")
    return "\n".join(L)


# ------------------------------------------------------------------ the Missoula desk method on any lidar points

def summarize(model, fits, outline_area_m2=None):
    """The numbers the study compares, from a `planes.build_model` model and its per-plane fits, the way mt_export
    builds roof.json's summary (same area range, same predominant pitch rule, same line totals)."""
    from . import mt_export
    from .units import m2_to_ft2, m_to_ft
    sloped = model.sloped_area
    order = sorted(model.planes, key=lambda p: p["pitchDeg"])
    acc, pred = 0.0, None
    for p in order:
        acc += p["areaM2"]
        if acc >= sloped / 2:
            pred = p["pitchDeg"]
            break
    tot = model.totals()
    ar = mt_export.area_range_desk(model, fits)
    out = {"slopedAreaFt2": round(m2_to_ft2(sloped), 1), "squares": round(m2_to_ft2(sloped) / 100.0, 2),
           "planAreaFt2": round(m2_to_ft2(model.plan_area), 1),
           "predominantPitchIn12": round(12 * math.tan(math.radians(pred or 0.0)), 2),
           "edgeTotals": {t: {"lengthFt": round(m_to_ft(v["lengthM"]), 1), "count": v["count"]} for t, v in tot.items()},
           "areaRange": ar, "planeCount": len(model.planes),
           "planes": [{"pitchIn12": round(p["pitchIn12"], 2), "azimuthDeg": None if p["azimuthGridDeg"] is None else round(p["azimuthGridDeg"] % 360, 1),
                       "areaFt2": round(m2_to_ft2(p["areaM2"]), 1), "cells": f.get("cells")} for p, f in zip(model.planes, fits)]}
    if outline_area_m2:
        out["outlineAreaFt2"] = round(m2_to_ft2(outline_area_m2), 1)
    return out


def rasterize(x, y, z, x0, y0, nx, ny, cell, stat="max"):
    """Bin points into a north-up grid of nx x ny cells, upper-left corner (x0, y0), cell size `cell`. stat: "max" (highest
    point per cell, a first-return DSM) or "mean". Empty cells are NaN. Returns (grid, counts)."""
    import numpy as np
    ix = np.floor((np.asarray(x) - x0) / cell).astype(int)
    iy = np.floor((y0 - np.asarray(y)) / cell).astype(int)
    ok = (ix >= 0) & (ix < nx) & (iy >= 0) & (iy < ny)
    ix, iy, zz = ix[ok], iy[ok], np.asarray(z)[ok]
    cnt = np.zeros((ny, nx), int)
    np.add.at(cnt, (iy, ix), 1)
    if stat == "max":
        g = np.full((ny, nx), -np.inf)
        np.maximum.at(g, (iy, ix), zz)
        g[~np.isfinite(g)] = np.nan
    elif stat == "mean":
        s = np.zeros((ny, nx))
        np.add.at(s, (iy, ix), zz)
        g = np.where(cnt > 0, s / np.maximum(cnt, 1), np.nan)
    else:
        raise ValueError("stat must be max or mean")
    return g, cnt


def fill_voids(g, passes=2):
    """Fill empty cells with the mean of the filled cells among their 8 neighbours, up to `passes` times: what a published
    surface raster does with the few cells no pulse reached."""
    import numpy as np
    g = g.copy()
    for _ in range(passes):
        bad = np.isnan(g)
        if not bad.any():
            break
        pad = np.pad(g, 1, constant_values=np.nan)
        stack = np.stack([pad[dy:dy + g.shape[0], dx:dx + g.shape[1]] for dy in range(3) for dx in range(3) if (dy, dx) != (1, 1)])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            m = np.nanmean(stack, axis=0)
        g = np.where(bad & ~np.isnan(m), m, g)
    return g


def desk_from_points(ring_m, x_m, y_m, z_m, cls=None, cell=0.9144, phase=(0.0, 0.0), stat="max", thin=1.0, seed=0,
                     regularize=True, margin_m=8.0, fill=True):
    """Run the Missoula desk method on a roof for which only lidar points and an outline exist.

    ring_m: outline as Nx2 metres in a grid whose cell edges lie at multiples of `cell` plus `phase` (as the Montana
    raster's do). x_m, y_m, z_m: the points (all classes: a DSM includes trees and roofs). The points are binned into
    3-ft cells (`stat`), ground is the median of class 2 points 0.5 to 3.5 m outside the outline, the cells whose centres
    lie 0.6 m inside the outline feed `mt_desk.estimate` exactly as `mt_pipeline.run` does, including the tree-notch fill
    and the outline squaring. Cells no point reached are filled from their neighbours (`fill`), as a published DSM does. `thin` keeps that share of the points at random (a coarser flight).
    Returns dict(summary, info). Raises ValueError when the roof cannot be fitted.
    """
    import numpy as np
    import shapely
    import shapely.affinity
    from shapely.geometry import Polygon
    from . import mt_desk, mt_pipeline, planes as PL
    x_m, y_m, z_m = (np.asarray(a, float) for a in (x_m, y_m, z_m))
    if thin < 1.0:
        keep = np.random.default_rng(seed).random(len(x_m)) < thin
        x_m, y_m, z_m = x_m[keep], y_m[keep], z_m[keep]
        cls = None if cls is None else np.asarray(cls)[keep]
    F0 = Polygon(ring_m).buffer(0)
    c0 = np.array(F0.centroid.coords[0])
    ex = np.array(F0.exterior.coords)
    gx0 = math.floor((ex[:, 0].min() - margin_m - phase[0]) / cell) * cell + phase[0]
    gy1 = math.ceil((ex[:, 1].max() + margin_m - phase[1]) / cell) * cell + phase[1]
    nx = int(math.ceil((ex[:, 0].max() + margin_m - gx0) / cell)) + 1
    ny = int(math.ceil((gy1 - (ex[:, 1].min() - margin_m)) / cell)) + 1
    dsm, cnt = rasterize(x_m, y_m, z_m, gx0, gy1, nx, ny, cell, stat)
    n_empty = int((np.isnan(dsm)).sum())
    if fill:
        dsm = fill_voids(dsm)
    cx = gx0 + (np.arange(nx) + 0.5) * cell
    cy = gy1 - (np.arange(ny) + 0.5) * cell
    GX, GY = np.meshgrid(cx, cy)
    X, Y = GX - c0[0], GY - c0[1]                  # local frame: metres from the outline centroid
    F = shapely.affinity.translate(F0, -c0[0], -c0[1])
    ring_band = shapely.contains_xy(F.buffer(3.5), x_m - c0[0], y_m - c0[1]) & ~shapely.contains_xy(F.buffer(0.5), x_m - c0[0], y_m - c0[1])
    if cls is not None and (ring_band & (np.asarray(cls) == 2)).sum() >= 5:
        ground = float(np.median(z_m[ring_band & (np.asarray(cls) == 2)]))
    elif ring_band.sum() >= 5:
        ground = float(np.percentile(z_m[ring_band], 10))
    else:
        raise ValueError("no ground points around the outline")
    Z = dsm - ground
    inner = shapely.contains_xy(F.buffer(-mt_desk.ERODE_M), X, Y) & np.isfinite(Z)
    P = np.column_stack([X[inner], Y[inner], Z[inner]])
    voids = int((shapely.contains_xy(F.buffer(-mt_desk.ERODE_M), X, Y) & ~np.isfinite(Z)).sum())
    if len(P) < mt_desk.MIN_PLANE_CELLS:
        raise ValueError("only %d raster cells fall inside the outline" % len(P))
    res = mt_desk.estimate(F, P)
    F2, filled = mt_desk.canopy_fill(F, res["planes"], X, Y, Z)
    if filled:
        F = F2
        res = mt_desk.estimate(F, P)
    model = PL.build_model(res["faces"] + res["walls"], unit_m=1.0, origin=(0.0, 0.0, 0.0))
    reg = {"applied": False, "turnedDeg": 0.0}
    if regularize:
        axis = mt_desk.roof_axis_deg(res["stats"])
        F_reg, reg = mt_desk.regularize_outline(F, axis)
        if reg["applied"] or reg["turnedDeg"]:
            inner = shapely.contains_xy(F_reg.buffer(-mt_desk.ERODE_M), X, Y) & np.isfinite(Z)
            P = np.column_stack([X[inner], Y[inner], Z[inner]])
            res = mt_desk.estimate(F_reg, P)
            model = PL.build_model(res["faces"] + res["walls"], unit_m=1.0, origin=(0.0, 0.0, 0.0))
            F = F_reg
    mt_pipeline._drop_step_artifacts(model)
    fits = mt_pipeline._fits_for(model, res)
    summ = summarize(model, fits, F.area)
    summ["inputs"] = {"cell": cell, "phase": list(phase), "stat": stat, "thin": thin, "pointsPerM2OverRoof": round(
        float(shapely.contains_xy(F, x_m - c0[0], y_m - c0[1]).sum()) / max(F.area, 1e-9), 2),
        "cells": int(len(P)), "voidCells": voids, "emptyCellsFilled": n_empty if fill else 0, "groundM": round(ground, 2), "canopyFilled": len(filled),
        "regularised": bool(reg.get("applied")), "turnedDeg": reg.get("turnedDeg", 0.0)}
    return summ


def _median(v):
    v = sorted(v)
    n = len(v)
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def sweep(ring_m, x_m, y_m, z_m, cls=None, phases=4, stat="max", thin=1.0, seeds=(0,), regularize=True, cell=0.9144):
    """`desk_from_points` over a phases x phases grid of raster offsets (and random thinning seeds when thin < 1).
    The Montana raster is one fixed grid, so the real office run is one draw from this spread. Returns the list of
    summaries; runs that cannot be fitted are counted in the second return value."""
    out, failed = [], 0
    for sd in (seeds if thin < 1.0 else (0,)):
        for i in range(phases):
            for j in range(phases):
                ph = (cell * i / phases, cell * j / phases)
                try:
                    out.append(desk_from_points(ring_m, x_m, y_m, z_m, cls, cell=cell, phase=ph, stat=stat, thin=thin, seed=sd,
                                                regularize=regularize))
                except ValueError:
                    failed += 1
    return out, failed


def aggregate(runs):
    """Median and spread of the study numbers over a list of `summarize` dicts. The median summary can be scored like
    a single run (`score`); `spread` gives min and max for each value."""
    if not runs:
        return None
    med = {"slopedAreaFt2": round(_median([r["slopedAreaFt2"] for r in runs]), 1),
           "predominantPitchIn12": round(_median([r["predominantPitchIn12"] for r in runs]), 2),
           "edgeTotals": {}, "runs": len(runs)}
    spread = {"slopedAreaFt2": [min(r["slopedAreaFt2"] for r in runs), max(r["slopedAreaFt2"] for r in runs)],
              "predominantPitchIn12": [min(r["predominantPitchIn12"] for r in runs), max(r["predominantPitchIn12"] for r in runs)],
              "edgeTotals": {}}
    types = sorted({t for r in runs for t in r["edgeTotals"]})
    for t in types:
        vals = [r["edgeTotals"].get(t, {"lengthFt": 0.0})["lengthFt"] for r in runs]
        med["edgeTotals"][t] = {"lengthFt": round(_median(vals), 1)}
        spread["edgeTotals"][t] = [min(vals), max(vals)]
    ar = [r["areaRange"] for r in runs if r.get("areaRange")]
    if ar:
        pm = _median([a["plusMinusPct"] for a in ar])
        med["areaRange"] = {"plusMinusPct": round(pm, 1), "lowFt2": round(med["slopedAreaFt2"] * (1 - pm / 100)),
                            "highFt2": round(med["slopedAreaFt2"] * (1 + pm / 100))}
    return {"median": med, "spread": spread}


def share_passing(runs, truth, mode="desk"):
    """Share of runs for which each core check passes, plus how many runs pass everything."""
    n = len(runs)
    keys = {}
    full = 0
    for r in runs:
        sc = score(r, truth, mode)
        for k in ("areaInsideRange", "areaWithinLimit", "pitchWithinLimit"):
            if k in sc["rules"]:
                keys[k] = keys.get(k, 0) + (1 if sc["rules"][k] else 0)
        for k, v in sc["rules"].get("lines", {}).items():
            keys["line:" + k] = keys.get("line:" + k, 0) + (1 if v else 0)
        full += 1 if sc["pass"] else 0
    return {"runs": n, "passing": {k: v for k, v in keys.items()}, "passAll": full}


# ------------------------------------------------------------------ Sioux Falls: three comparisons against the model

def load_sioux_inputs(run_dir):
    """From a `roof.py measure --lidar` run folder: the city footprint ring (metres) and the lidar points (metres)."""
    import numpy as np
    from . import lidar as L
    from .units import FT_US
    raw = os.path.join(run_dir, "raw")
    with open(os.path.join(raw, "footprint.json"), encoding="utf-8") as f:
        fp = json.load(f)["features"][0]
    ring = np.array(fp["geometry"]["rings"][0]) * FT_US
    pts = L.load_points(os.path.join(raw, "lidar_points.npz"))
    return {"ring_m": ring, "x_m": pts["x_ft"] * FT_US, "y_m": pts["y_ft"] * FT_US, "z_m": pts["z_m"], "cls": pts["cls"],
            "footprintFt2": float(fp["attributes"].get("Shape.STArea()") or 0.0), "footprintId": fp["attributes"].get("OBJECTID")}


def _brief(r):
    return {"slopedAreaFt2": r["slopedAreaFt2"], "predominantPitchIn12": r["predominantPitchIn12"],
            "edges": {k: r["edgeTotals"][k]["lengthFt"] for k in EDGE_TYPES if k in r["edgeTotals"]},
            "planes": r["planeCount"], "rangePct": (r.get("areaRange") or {}).get("plusMinusPct")}


def run_sioux_falls(run_dir, truth, phases=4, seeds=(0, 1, 2)):
    """(a) the skill's own roof.json, (b) the desk method on the 2020 lidar binned to a 3-ft DSM, (c) the same on half the points.
    Every desk run is repeated over phases x phases raster offsets: the Montana raster is one fixed grid, so one office run is
    one draw from that spread. Returns a plain dict (JSON-safe)."""
    doc = None
    p = os.path.join(run_dir, "roof.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            doc = json.load(f)
    inp = load_sioux_inputs(run_dir)
    args = (inp["ring_m"], inp["x_m"], inp["y_m"], inp["z_m"], inp["cls"])
    out = {"truth": {k: truth.get(k) for k in ("id", "valueLabel", "source", "slopedAreaFt2", "slopedAreaSigmaFt2", "predominantPitchIn12", "edgesFt")},
           "footprintFt2": round(inp["footprintFt2"], 1), "footprintId": inp["footprintId"]}
    if doc:
        s = doc["summary"]
        out["a"] = {"label": "Inferred", "what": "Sioux Falls skill: city 3D solid + lidar pitch (roof.py measure --lidar)",
                    "summary": _brief(s) | {"range": [s["areaRange"]["lowFt2"], s["areaRange"]["highFt2"]],
                                              "extraEdges": {k: s["edgeTotals"][k]["lengthFt"] for k in s["edgeTotals"] if k not in EDGE_TYPES}},
                    "stage1": score(s, truth, "stage1")}
    variants = {"b": ("Inferred", "desk method, 3-ft DSM from the lidar (highest point per cell), city footprint",
                      dict(stat="max")),
                "b-mean": ("Inferred", "as b, cell value = mean of its points", dict(stat="mean")),
                "b-raw": ("Inferred", "as b, outline not squared", dict(stat="max", regularize=False)),
                "c": ("Inferred", "as b on a random half of the points (about 2.5 per m2), 3 draws",
                      dict(stat="max", thin=0.5, seeds=seeds))}
    for key, (label, what, kw) in variants.items():
        runs, failed = sweep(*args, phases=phases, **kw)
        ag = aggregate(runs)
        out[key] = {"label": label, "what": what, "runs": len(runs), "failed": failed,
                    "density": runs[0]["inputs"]["pointsPerM2OverRoof"] if runs else None,
                    "median": ag["median"], "spread": ag["spread"],
                    "desk": score(ag["median"], truth, "desk"), "stage1": score(ag["median"], truth, "stage1"),
                    "share": share_passing(runs, truth, "desk"),
                    "areaErrPct": sorted(round(100.0 * (r["slopedAreaFt2"] - truth["slopedAreaFt2"]) / truth["slopedAreaFt2"], 1) for r in runs),
                    "perRun": [_brief(r) for r in runs],
                    "sigmaCheck": sigma_check([_brief(r) for r in runs], truth),
                    "sixInch": six_inch_check([rec for r in runs for rec in totals_as_records(r, truth.get("edgesFt"))])}
    if "a" in out:
        out["a"]["sigmaCheck"] = sigma_check([out["a"]["summary"]], truth)
        out["a"]["sixInch"] = six_inch_check(totals_as_records({"edgeTotals": {k: {"lengthFt": v} for k, v in out["a"]["summary"]["edges"].items()}}, truth.get("edgesFt")))
    return out


# ======================================================================================================================
# Rooftec office, Missoula: aerial trace, outline comparison, owner facts against the surface raster
# ======================================================================================================================
M2_PER_FT2 = 0.09290304


def _gauss_blur(a, sigma):
    import numpy as np
    r = max(1, int(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    p = np.pad(a, r, mode="edge")
    p = np.apply_along_axis(lambda m: np.convolve(m, k, mode="valid"), 1, p)
    return np.apply_along_axis(lambda m: np.convolve(m, k, mode="valid"), 0, p)[:a.shape[0], :a.shape[1]]


def _bilinear(a, x, y):
    import numpy as np
    x0 = np.clip(np.floor(x).astype(int), 0, a.shape[1] - 2)
    y0 = np.clip(np.floor(y).astype(int), 0, a.shape[0] - 2)
    fx, fy = x - x0, y - y0
    return a[y0, x0] * (1 - fx) * (1 - fy) + a[y0, x0 + 1] * fx * (1 - fy) + a[y0 + 1, x0] * (1 - fx) * fy + a[y0 + 1, x0 + 1] * fx * fy


def axes_px(axis_deg):
    """Unit vectors (u, v) in image pixels (x right, y down) for a roof whose ridge descends to the right by axis_deg."""
    import numpy as np
    t = math.radians(axis_deg)
    return np.array([math.cos(t), math.sin(t)]), np.array([-math.sin(t), math.cos(t)])


def fit_edge(gray, axis_deg, along, a0, a1, off0, band=7.0, blur=1.0, min_gradient=3.0, step=0.5):
    """Position of one straight roof edge in an aerial image, from its brightness gradient.

    The edge runs along the roof axis `u` ("u") or across it ("v"), for coordinates a0..a1 along it, near offset `off0`
    across it (all in the rotated pixel frame of `axes_px`). At every pixel along the edge the profile across it is
    sampled within +-band pixels and the strongest brightness change is taken; the edge offset is the median of those
    positions after discarding any more than 1.5 px from it, twice. Returns dict(offset, samples, inliers, madPx, slopeDeg)
    or None. slopeDeg is the angle between the fitted points and the roof axis (a free check that the axis is right).
    """
    import numpy as np
    g = _gauss_blur(np.asarray(gray, float), blur)
    u, v = axes_px(axis_deg)
    d, n = (u, v) if along == "u" else (v, u)
    offs = np.arange(-band, band + 1e-9, step)
    pk = []
    for s in np.arange(a0, a1, 1.0):
        P = d[None, :] * s + n[None, :] * (off0 + offs)[:, None]
        val = _bilinear(g, P[:, 0], P[:, 1])
        gr = np.abs(np.gradient(val, step))
        j = int(np.argmax(gr))
        if gr[j] > min_gradient:
            pk.append((s, off0 + offs[j]))
    if len(pk) < 5:
        return None
    pk = np.array(pk)
    o = pk[:, 1]
    med = float(np.median(o))
    for _ in range(2):
        keep = np.abs(o - med) < 1.5
        if keep.sum() < 5:
            break
        med = float(np.median(o[keep]))
    keep = np.abs(o - med) < 1.5
    A = np.column_stack([pk[keep, 0], np.ones(int(keep.sum()))])
    slope = float(np.linalg.lstsq(A, o[keep], rcond=None)[0][0])
    return {"offset": round(med, 2), "samples": int(len(pk)), "inliers": int(keep.sum()),
            "madPx": round(float(np.median(np.abs(o[keep] - med))), 2), "slopeDeg": round(math.degrees(math.atan(slope)), 2)}


# the office: a main block (ridge along u) with a wing below it (ridge along v). Edge names:
#   N west-to-east top edge, W west edge, S south edge of the main block (west of the wing), ME main block east edge,
#   GW wing west edge, GS wing south edge, WE wing east edge. All in the rotated pixel frame of the roof axis.
OFFICE_AXIS_DEG = 13.46          # the roof's own axis from the DSM plane fits (mt_desk.roof_axis_deg on the office)
OFFICE_EDGES = {                 # name: (along, a0, a1, first guess of the offset, band px, how well it can be seen)
    "N": ("u", 125, 240, 38.5, 7, "clear"), "W": ("v", 50, 140, 118.0, 7, "clear"), "S": ("u", 122, 222, 145.5, 7, "clear"),
    "GW": ("v", 152, 245, 226.0, 7, "clear but half the profile is a shadow edge"), "GS": ("u", 230, 275, 204.5, 8, "weak"),
    "ME": ("v", 60, 140, 275.0, 10, "obscured by a tree"), "WE": ("v", 155, 200, 309.0, 10, "obscured by a tree")}
EDGE_SIGMA_M = {"clear": 0.3, "weak": 0.8, "obscured": 0.8}     # one standard deviation of the edge position, metres


def office_outline_uv(o):
    """The L-shaped outline in the rotated pixel frame from the edge offsets (a dict name -> offset). With one east edge "E"
    (the east wall runs straight from the deck to the garage, owner fact) the L has 6 corners; with separate main-block and
    wing east edges "ME" and "WE" it has 8."""
    if "E" in o:
        return [(o["W"], o["N"]), (o["E"], o["N"]), (o["E"], o["GS"]), (o["GW"], o["GS"]), (o["GW"], o["S"]), (o["W"], o["S"])]
    return [(o["W"], o["N"]), (o["ME"], o["N"]), (o["ME"], o["S"]), (o["WE"], o["S"]), (o["WE"], o["GS"]),
            (o["GW"], o["GS"]), (o["GW"], o["S"]), (o["W"], o["S"])]


def uv_to_px(uv, axis_deg=OFFICE_AXIS_DEG):
    u, v = axes_px(axis_deg)
    return [[round(float(a * u[0] + b * v[0]), 1), round(float(a * u[1] + b * v[1]), 1)] for a, b in uv]


def trace_office(gray, axis_deg=OFFICE_AXIS_DEG, edges=OFFICE_EDGES, m_per_px=0.10214, east_u=None, east_sigma_m=0.5, east_note=None, placed=None):
    """Fit the edges and build the outline. Returns dict(edges, outlinePx, planAreaFt2, planAreaSigmaFt2).
    An edge that cannot be fitted keeps its first guess and is marked `kept`. With east_u (pixels along the roof axis) the east
    wall is one straight edge "E" at that position, replacing the fitted ME and WE: the owner says the east wall runs straight
    from the deck to the garage, and the position of a wall under a tree has to come from other evidence (see `east_edge_from_raster`)."""
    fits, off = {}, {}
    for k, (along, a0, a1, o0, band, seen) in edges.items():
        if east_u is not None and k in ("ME", "WE"):
            continue
        r = fit_edge(gray, axis_deg, along, a0, a1, o0, band)
        fits[k] = dict(r or {"offset": o0, "samples": 0, "inliers": 0}, seen=seen, kept=r is None)
        off[k] = fits[k]["offset"]
    if east_u is not None:
        fits["E"] = {"offset": round(float(east_u), 1), "seen": "obscured by a tree", "kept": False, "samples": 0, "inliers": 0,
                     "note": east_note or "set from other evidence"}
        off["E"] = float(east_u)
    sig_over = {}
    for k, (pos, sig_m, note) in (placed or {}).items():
        # an edge the 2026 image cannot show (a tree) placed from another source, e.g. the leaf-off 2023 aerial
        fits[k] = {"offset": round(float(pos), 1), "seen": "obscured by a tree", "kept": False, "samples": 0, "inliers": 0, "placed": True, "note": note}
        off[k] = float(pos)
        sig_over[k] = sig_m / m_per_px
    uv = office_outline_uv(off)
    area_px = _poly_area(uv)
    sig = {k: EDGE_SIGMA_M[fits[k]["seen"].split(" ")[0]] / m_per_px for k in fits}
    sig.update(sig_over)
    if east_u is not None:
        sig["E"] = east_sigma_m / m_per_px
        Lm_u, Lm_v = off["E"] - off["W"], off["S"] - off["N"]
        Lw_u, Lw_v = off["E"] - off["GW"], off["GS"] - off["S"]
        var = ((Lm_u * sig["N"]) ** 2 + (Lm_v * sig["W"]) ** 2 + ((Lm_u - Lw_u) * sig["S"]) ** 2 + ((Lm_v + Lw_v) * sig["E"]) ** 2
               + (Lw_v * sig["GW"]) ** 2 + (Lw_u * sig["GS"]) ** 2)
    else:
        L_main_u = off["ME"] - off["W"]
        L_main_v = off["S"] - off["N"]
        L_wing_u = off["WE"] - off["GW"]
        L_wing_v = off["GS"] - off["S"]
        var = ((L_main_u * sig["N"]) ** 2 + (L_main_v * sig["W"]) ** 2 + ((L_main_u - L_wing_u) * sig["S"]) ** 2 + (L_main_v * sig["ME"]) ** 2
               + (L_wing_v * sig["GW"]) ** 2 + (L_wing_u * sig["GS"]) ** 2 + (L_wing_v * sig["WE"]) ** 2)
    k2 = (m_per_px ** 2) / M2_PER_FT2
    return {"axisDeg": axis_deg, "edges": fits, "outlineUv": [[round(a, 1), round(b, 1)] for a, b in uv], "outlinePx": uv_to_px(uv, axis_deg),
            "planAreaFt2": round(area_px * k2, 0), "planAreaSigmaFt2": round(math.sqrt(var) * k2, 0)}


def east_edge_from_raster(X, Y, Z, aerial, axis_deg=OFFICE_AXIS_DEG, eave_z=3.0, u_range=(268, 290), v_range=(152, 200), z_range=(3.2, 4.6)):
    """Where the garage wing's east eave must be, from the raster: the east slope's cells between the ridge and the first tree
    (roof height only), fitted as height against distance along the roof axis, solved for the eave height. Returns dict(uPx,
    cells, pitchIn12, rmsM). Under the tree the raster sees no roof; this extrapolates a slope that is seen over about 2 m."""
    import numpy as np
    u, v = axes_px(axis_deg)
    m = aerial["mPerPx"]
    col = (X - aerial["x0"]) / m
    row = (aerial["y0"] - Y) / m
    cu, cv = u[0] * col + u[1] * row, v[0] * col + v[1] * row
    s = (cu >= u_range[0]) & (cu < u_range[1]) & (cv >= v_range[0]) & (cv < v_range[1]) & (Z > z_range[0]) & (Z < z_range[1])
    if s.sum() < 6:
        return None
    A = np.column_stack([cu[s], np.ones(int(s.sum()))])
    k, c0 = np.linalg.lstsq(A, Z[s], rcond=None)[0]
    if k >= 0:
        return None
    res = Z[s] - A @ np.array([k, c0])
    return {"uPx": round(float((eave_z - c0) / k), 1), "cells": int(s.sum()), "pitchIn12": round(float(-k / m * 12), 2), "rmsM": round(float(res.std()), 3)}


def _poly_area(pts):
    a = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


def gather_office(cache_root, address="2238 42nd St, Missoula, MT", trace=None):
    """Offline: the office's frame, state footprint (local metres), surface raster in the local frame and the aerial,
    from a pipeline cache folder (tests/fixtures/mt/cache has one). Same steps as the start of `mt_pipeline.run`."""
    import numpy as np
    import shapely
    from shapely.geometry import Polygon
    from . import cityapi, mt_pipeline, mt_proj, mt_sources as S
    http = cityapi.Http(offline=True, log=lambda m: None, min_interval=0)
    probe = os.path.join(cache_root, "_probe", "raw")
    where = mt_pipeline.locate(http, address, None, probe)
    fps = S.footprints_near(http, where["lon"], where["lat"], 60.0, probe)
    fp, _ = S.pick_footprint(fps, where["lon"], where["lat"])
    ring = fp["rings"][0]
    cg = ring[:-1].mean(axis=0)
    clon, clat = (float(v) for v in mt_proj.mt_to_lonlat(*cg))
    frame = S.LocalFrame(clon, clat)
    raw = os.path.join(cache_root, "mt-%d" % fp["id"], "raw")
    dx, dy, _ = S.datum_shift(http, clon, clat, 40, raw)
    frame.merc_shift = (dx, dy)
    rx, ry = frame.from_grid(ring[:, 0], ring[:, 1])
    F = Polygon(np.column_stack([rx, ry])).buffer(0)
    ex = np.array(F.exterior.coords)
    gxs, gys = frame.to_grid(ex[:, 0], ex[:, 1])
    M = mt_pipeline.RASTER_MARGIN_M
    x0g, y0g, x1g, y1g = float(gxs.min()), float(gys.min()), float(gxs.max()), float(gys.max())
    nx = int(math.ceil((x1g - x0g + 2 * M) / S.NATIVE_PS)) + 1
    ny = int(math.ceil((y1g - y0g + 2 * M) / S.NATIVE_PS)) + 1
    dsm, gx0, gy1 = S.raster(http, "dsm", x0g - M, y0g - M, nx, ny, raw)
    dtm, _, _ = S.raster(http, "dtm", x0g - M, y0g - M, nx, ny, raw)
    cgx = gx0 + (np.arange(nx) + 0.5) * S.NATIVE_PS
    cgy = gy1 - (np.arange(ny) + 0.5) * S.NATIVE_PS
    GX, GY = np.meshgrid(cgx, cgy)
    X, Y = frame.from_grid(GX, GY)
    band = shapely.contains_xy(F.buffer(3.5), X, Y) & ~shapely.contains_xy(F.buffer(0.5), X, Y) & ((dsm - dtm) < 0.5)
    ground = float(np.median(dtm[band])) if band.sum() >= 5 else float(np.median(dtm))
    return {"frame": frame, "footprint": fp, "F": F, "X": X, "Y": Y, "Z": dsm - ground, "ground": ground}


def px_to_local(px, aerial):
    """Aerial pixels (col, row) to the run's local metres, from roof.json's `aerial` block."""
    return [(aerial["x0"] + c * aerial["mPerPx"], aerial["y0"] - r * aerial["mPerPx"]) for c, r in px]


def compare_outlines(F, T, X, Y, Z):
    """State footprint F against the aerial trace T (shapely polygons, local metres) with the surface raster: plan areas, the
    area in only one of them, and what the raster cells in each part are (roof height, low, or tree height). Z is metres
    above the ground. Roof height here is 2.2 to 5.0 m (the office's eave is 2.9 m, ridge 4.5 m)."""
    import numpy as np
    import shapely
    inF, inT = shapely.contains_xy(F, X, Y), shapely.contains_xy(T, X, Y)

    def comp(sel):
        z = Z[sel]
        return {"cells": int(sel.sum()), "areaFt2": round(float(sel.sum()) * 0.9144 ** 2 / M2_PER_FT2, 0),
                "low": int((z < 2.2).sum()), "roofHeight": int(((z >= 2.2) & (z <= 5.0)).sum()), "treeHeight": int((z > 5.0).sum())}
    return {"footprintPlanFt2": round(F.area / M2_PER_FT2, 0), "tracePlanFt2": round(T.area / M2_PER_FT2, 0),
            "traceVsFootprintPct": round(100.0 * (T.area - F.area) / F.area, 1),
            "onlyInFootprintFt2": round(F.difference(T).area / M2_PER_FT2, 0), "onlyInTraceFt2": round(T.difference(F).area / M2_PER_FT2, 0),
            "cellsOnlyInFootprint": comp(inF & ~inT), "cellsOnlyInTrace": comp(inT & ~inF), "cellsInBoth": comp(inF & inT)}


def _band(vals, lo=0.15, hi=0.85):
    import numpy as np
    v = np.sort(np.asarray(vals))
    k = max(1, int(round(len(v) * (1 - hi))))
    return float(v[-k:].mean()), float(v[:max(1, int(round(len(v) * lo)))].mean())


def owner_checks(T, wing, main, X, Y, Z, docs, tie_xy=None):
    """The owner's facts about the office against the surface raster (and the fitted planes of the desk runs).

    T, wing, main: shapely polygons (the traced outline and its two blocks, local metres). docs: the roof.json of a desk run
    (planes with azimuths and edges). Returns a list of dict(fact, result, numbers) with result consistent / inconsistent /
    can't tell. Raster cells are 3 ft, so heights are good to about 0.2 m and a ridge reads a little low."""
    import numpy as np
    import shapely
    out = []
    mC = shapely.contains_xy(main.buffer(-0.9), X, Y) & (Z < 5.0)
    wC = shapely.contains_xy(wing.buffer(-0.9), X, Y) & (Z < 5.0)
    mr, me = _band(Z[mC])
    wr, we = _band(Z[wC])
    both = shapely.contains_xy(T, X, Y)
    out.append({"fact": "the footprint includes the attached garage",
                "result": "consistent" if wC.sum() >= 8 and abs(me - we) < 0.5 else "can't tell",
                "numbers": "the wing's %d raster cells are at roof height (eave %.1f m, ridge %.1f m) and join the house block at the same eave height as the house (%.1f m): one roof, one footprint. What the wing is used for (a garage) cannot be seen from above." % (wC.sum(), we, wr, me)})
    drop = mr - wr
    out.append({"fact": "the garage roof is slightly lower than the house roof",
                "result": "consistent" if 0.05 <= drop <= 1.0 else ("inconsistent" if drop < -0.1 else "can't tell"),
                "numbers": "highest 15%% of cells: house %.2f m, wing %.2f m, so the wing ridge is %.2f m (%.1f ft) lower; lowest 15%%: house %.2f m, wing %.2f m (eaves level). One raster cell is 0.91 m. The 2019 report calls the state surface a highest-hit model, but whether a cell holds the highest point or a surface read at its centre is not stated; either way a ridge can read up to about 0.2 m off on both roofs, so only the difference is meaningful. The measure lane's plane fits give about 0.2 m, which also agrees with the owner's 0.7 ft." % (mr, wr, drop, drop / 0.3048, me, we)})
    planes = docs["planes"]
    az = [p for p in planes if p.get("azimuthDeg") is not None]
    main_az = max(az, key=lambda p: p["areaFt2"])["azimuthDeg"]
    wing_az = [p["azimuthDeg"] for p in az if p["azimuthDeg"] is not None and abs(((p["azimuthDeg"] - main_az) + 180) % 360 - 180) > 60 and abs(((p["azimuthDeg"] - main_az) + 180) % 360 - 180) < 120]
    if wing_az:
        wr_dir = (wing_az[0] + 90) % 180
        mr_dir = (main_az + 90) % 180
        diff = abs(((wr_dir - mr_dir) + 90) % 180 - 90)
        out.append({"fact": "the garage gable faces the street, so the garage ridge runs across the house ridge (perpendicular to the street)",
                    "result": "consistent" if abs(diff - 90) < 10 else "inconsistent",
                    "numbers": "fitted faces: house ridge runs %.1f deg true, wing ridge %.1f deg true, %.1f deg apart (90 = across). The wing has two faces (east and west) and no south face, so its south end is a gable end. The street's own direction is not in the data (the street is outside the raster), so 'faces the street' can't be checked beyond the aerial showing the driveway leaving the wing's south end." % (mr_dir, wr_dir, diff)})
    # valleys, not a wall, where the garage ties in: height steps between neighbouring cells of the house block and the wing
    inM = shapely.contains_xy(main, X, Y) & (Z >= 2.2) & (Z <= 5.0)
    inW = shapely.contains_xy(wing, X, Y) & (Z >= 2.2) & (Z <= 5.0)
    steps = []
    for dy, dx in ((0, 1), (1, 0)):
        for A_, B_ in ((inM, inW), (inW, inM)):
            ok = A_[:Z.shape[0] - dy, :Z.shape[1] - dx] & B_[dy:, dx:]
            steps += list(np.abs(Z[:Z.shape[0] - dy, :Z.shape[1] - dx] - Z[dy:, dx:])[ok])
    jump = float(max(steps)) if steps else float("nan")
    mean_step = float(np.mean(steps)) if steps else float("nan")
    valley = sum(e["lengthFt"] for e in docs["edges"] if e["type"] == "valley")
    walls = sum(e["lengthFt"] for e in docs["edges"] if e["type"] in ("step_flashing", "headwall"))
    out.append({"fact": "the garage ties in with valleys (no wall)",
                "result": ("can't tell" if not steps else ("consistent" if valley > 5 and walls == 0 and jump < 0.5 else "inconsistent")),
                "numbers": "the desk fit has %.1f ft of valley and %.1f ft of wall flashing; across the %d neighbouring cell pairs where the house block meets the wing, the height step is %.2f m on average and %.2f m at most (a wall between a lower garage roof and the house would show 0.5 m or more). The aerial shows a straight crease running up from the south-west corner of the house block where the wing joins." % (valley, walls, len(steps), mean_step, jump)})
    return out


def walkout_checks(T, X, Y, Z, trace, aerial, footprint_ring_px=None):
    """The owner's second set of facts (north wall one flat two-story wall, a large uncovered deck on the back, the east wall straight
    from the deck to the garage, steps and an air conditioner on the east side) against the raster. Z is metres above the median
    ground around the footprint; cells north of the house stand on lower ground."""
    import numpy as np
    u, v = axes_px(trace.get("axisDeg", OFFICE_AXIS_DEG))
    m = aerial["mPerPx"]
    col, row = (X - aerial["x0"]) / m, (aerial["y0"] - Y) / m
    cu, cv = u[0] * col + u[1] * row, v[0] * col + v[1] * row
    uv = trace["outlineUv"]
    uW, uE, vN = uv[0][0], max(p[0] for p in uv), uv[0][1]
    out = []
    north = (cu > uW) & (cu < uE) & (cv > vN - 60) & (cv < vN - 25)
    south = (cu > uW) & (cu < 200) & (cv > uv[-1][1] + 6) & (cv < uv[-1][1] + 50)
    n_ground, s_ground = float(np.median(Z[north])), float(np.median(Z[south]))
    drop = s_ground - n_ground
    out.append({"fact": "the north wall is one flat two-story wall (a walkout)",
                "result": "consistent" if 1.8 <= drop <= 4.0 else "can't tell",
                "numbers": "the ground north of the house is %.1f m below the ground south of it (median of %d and %d raster cells), about one story. The north eave is one straight line in the aerial (the edge fit follows it along its whole length, no jog)." % (drop, north.sum(), south.sum())})
    strip = (cu > uW + 5) & (cu < uE - 5) & (cv > vN - 22) & (cv < vN - 1) & (Z > -1.0) & (Z < 2.2)
    z = Z[strip]
    deck = int(((z > 0.2) & (z < 0.7)).sum())
    rail = int(((z > 1.2) & (z < 1.9)).sum())
    out.append({"fact": "a large uncovered deck on the back (north)",
                "result": "consistent" if deck >= 3 and rail >= 6 else "can't tell",
                "numbers": "between the roof's north edge and the footprint's north edge there are %d raster cells at 0.2 to 0.7 m (a level floor, about the height of the house floor) and %d at 1.2 to 1.9 m (a rail about 1 m above it): the 0.4 to 1.6 m strip is the deck and its rail, not a low roof. It is %.1f m wide in the raster and the footprint takes it as building." % (deck, rail, (vN - float(np.min(cv[strip]))) * m if strip.any() else 0.0)})
    ed = trace.get("edges", {})
    sb = None
    if "ME" in ed and "WE" in ed:
        sb = (ed["WE"]["offset"] - ed["ME"]["offset"]) * m
    out.append({"fact": "the east side is straight from the deck to the garage, and the garage sticks out east past it (steps behind it)",
                "result": "consistent" if sb and sb > 2.0 else "can't tell",
                "numbers": "the house block's east rake is one straight edge from the north corner to the garage (about 8.7 m in the 2023 trace, no jog), and the garage's east eave lies %s m east of it (3.4 m in the 2026 image alone, where a tree hides the garage's east eave; 4.65 ± 0.3 m in the City 2023 leaf-off aerial; 4.2 and 4.3 m in the Microsoft and OSM polygons). The raster cannot see this nook: its cells east of the house block are tree height (5 to 14 m). A flush east wall (the first trace of this study, now rejected) is contradicted by every aerial source except FEMA/ORNL." % ("%.1f" % sb if sb else "?")})
    out.append({"fact": "concrete steps and the air conditioner are on the east side and are not roof",
                "result": "can't tell",
                "numbers": "the raster cells east of the garage and house block are tree height (over 5 m) or ground; there is no low cell group (0.3 to 1.5 m) inside the footprint's east part to match steps or a condenser, so either they are outside it or the 3-ft cell hides them. The owner says the steps go around and behind the garage into the nook east of the house block, where the raster shows only tree height."})
    return out


def open_outline_table(frame, ref, outlines, search_m=2.5, step_m=0.1):
    """Open-data outlines (lon/lat rings) in the run's local frame against a reference polygon (the 2023 leaf-off trace): plan area,
    overlap as is, and overlap after the best shift (these data sit 1 to 2 m off the aerial's frame)."""
    import numpy as np
    from shapely import affinity
    from shapely.geometry import Polygon
    from . import mt_proj
    out = []
    for o in outlines:
        r = np.array(o["ring"])
        mx, my = mt_proj.lonlat_to_webmerc(r[:, 0], r[:, 1])
        x, y = frame.from_merc(mx, my)
        P = Polygon(np.column_stack([x, y])).buffer(0)
        best = (-1.0, 0.0, 0.0)
        for dx in np.arange(-search_m, search_m + 1e-9, step_m):
            for dy in np.arange(-search_m, search_m + 1e-9, step_m):
                Q = affinity.translate(P, dx, dy)
                i = Q.intersection(ref).area / Q.union(ref).area
                if i > best[0]:
                    best = (i, float(dx), float(dy))
        out.append({"name": o["name"], "planAreaFt2": round(P.area / M2_PER_FT2, 0),
                    "iou": round(P.intersection(ref).area / P.union(ref).area, 3), "iouAfterShift": round(best[0], 3),
                    "shiftM": [round(best[1], 1), round(best[2], 1)]})
    return out


def run_office(cache_root, out_root, trace_json, owner_facts=None, extra_cache=None, log=None, other_traces=None):
    """Offline: the desk estimate on the state footprint (as shipped and with the outline left raw), then on the aerial trace,
    and every comparison the study makes. cache_root is copied, so it is not changed. Returns a JSON-safe dict."""
    import shutil
    import numpy as np
    from shapely.geometry import Polygon
    from . import cityapi, mt_pipeline
    log = log or (lambda m: None)
    work = os.path.join(out_root, "office-cache")
    if os.path.exists(work):
        shutil.rmtree(work)
    shutil.copytree(cache_root, work)
    for extra in extra_cache or []:
        for dp, _, fs in os.walk(extra):
            for f in fs:
                rel = os.path.relpath(os.path.join(dp, f), extra)
                os.makedirs(os.path.dirname(os.path.join(work, rel)), exist_ok=True)
                shutil.copy2(os.path.join(dp, f), os.path.join(work, rel))
    http = cityapi.Http(offline=True, log=log, min_interval=0)
    runs = {}
    todo = [("footprint", {}), ("footprint-raw", {"regularize": False}), ("trace", {"trace": trace_json})]
    todo += [("trace-" + k, {"trace": v}) for k, v in (other_traces or {}).items()]
    for name, kw in todo:
        sub = os.path.join(work, "out-" + name)
        shutil.copytree(os.path.join(work, "_probe"), os.path.join(sub, "_probe"))
        shutil.copytree(os.path.join(work, "mt-83288"), os.path.join(sub, "mt-83288"))
        doc, _ = mt_pipeline.run(http, sub, address="2238 42nd St, Missoula, MT", owner=owner_facts, with_property=False, log=log, **kw)
        runs[name] = doc
    ctx = gather_office(work)
    out = {"desk": {k: _roof_brief(d) for k, d in runs.items()}}
    ar = runs["trace"]["aerial"]
    T = Polygon(px_to_local(trace_json["outline"], ar)) if trace_json.get("coords") == "aerial-px" else None
    out["outline"] = compare_outlines(ctx["F"], T, ctx["X"], ctx["Y"], ctx["Z"])
    outlines = {"footprint": ctx["F"], "trace": T}
    for k, v in (other_traces or {}).items():
        outlines["trace-" + k] = Polygon(px_to_local(v["outline"], ar)) if v.get("coords") == "aerial-px" else Polygon(v["outline"])
    ref = outlines.get("trace-alt-2023")
    if ref is not None:
        out["outlineVsAlt2023"] = {k: {"planAreaFt2": round(P.area / M2_PER_FT2, 0), "iou": round(P.intersection(ref).area / P.union(ref).area, 3),
                                       "onlyInItFt2": round(P.difference(ref).area / M2_PER_FT2, 0), "onlyInAltFt2": round(ref.difference(P).area / M2_PER_FT2, 0)}
                                   for k, P in outlines.items()}
    if ref is not None:
        op = os.path.join(SKILL_DIR, "references", "study", "office-outlines-open-data.json")
        if os.path.exists(op):
            out["openOutlines"] = open_outline_table(ctx["frame"], ref, _load(op)["outlines"])
    uv = trace_json.get("outlineUv")
    if uv:
        a = ar
        def blk(rect):
            return Polygon(px_to_local(uv_to_px(rect, trace_json.get("axisDeg", OFFICE_AXIS_DEG)), a))
        if len(uv) == 6:      # one straight east edge: (W,N) (E,N) (E,GS) (GW,GS) (GW,S) (W,S)
            main = blk([uv[0], uv[1], (uv[1][0], uv[4][1]), uv[5]])
            wing = blk([uv[4], (uv[2][0], uv[4][1]), uv[2], uv[3]])
        else:
            main = blk([uv[0], uv[1], uv[2], uv[7]])
            wing = blk([uv[6], uv[3], uv[4], uv[5]])
        out["ownerChecks"] = owner_checks(T, wing, main, ctx["X"], ctx["Y"], ctx["Z"], runs["footprint"])
        out["ownerChecks"] += walkout_checks(T, ctx["X"], ctx["Y"], ctx["Z"], trace_json, ar)
    return out


def _roof_brief(doc):
    s = doc["summary"]
    ar = s["areaRange"]
    return {"slopedAreaFt2": s["slopedAreaFt2"], "squares": s["squares"], "predominantPitchIn12": s["predominantPitchIn12"],
            "range": [ar["lowFt2"], ar["highFt2"]], "plusMinusPct": ar["plusMinusPct"],
            "edges": {k: s["edgeTotals"][k]["lengthFt"] for k in EDGE_TYPES if k in s["edgeTotals"]},
            "planAreaFt2": s["planAreaFt2"], "planes": s["planeCount"],
            "planeList": [{"id": p["id"], "pitchIn12": p["pitchIn12"], "azimuthDeg": p["azimuthDeg"], "areaFt2": p["areaFt2"]} for p in doc["planes"]]}


# ------------------------------------------------------------------ the office's field numbers: one command reruns the study

FIELD_TEMPLATE = {
    "about": "Fill in what you read or measured on site, in feet and in-12 pitch, then run: python3 scripts/roof.py study --office-field <this file>. Leave a value null if you did not take it: unknown is not zero.",
    "date": None,
    "gauges": {"0": None, "1": None, "2": None, "3": None},
    "gaugeFaces": {"0": "N face (back of the house block)", "1": "S face (front of the house block, toward the street)",
                   "2": "W face (garage wing, west slope)", "3": "E face (garage wing, east slope)"},
    "tapes": [{"edgeId": 4, "name": "T1: north eave, from the NE corner west", "lengthFt": None, "fullRunFt": None},
              {"edgeId": 6, "name": "T2: garage wing east eave, from the south corner north", "lengthFt": None, "fullRunFt": None}],
    "depthFt": {"name": "T3 (optional): house block depth at the west end, north eave to south eave, shingle edge to shingle edge", "lengthFt": None},
    "eastWallFt": {"name": "T4 (optional): how far the garage's east eave sticks out east past the house block's east rake (the set-back), at the shingle edge, measured square to the rake", "lengthFt": None},
    "counts": {"chimneys": None, "flues": None, "plumbingVents": None, "otherRoofPenetrations": None},
    "notes": ""}


def office_field_status(inp, doc):
    """(missing, gauges, tapes) from a filled field input and the desk roof.json. `missing` names every value still null."""
    need = [str(f["planeId"]) for f in doc.get("fieldConfirm", {}).get("faces", [])]
    g = {int(k): float(v) for k, v in (inp.get("gauges") or {}).items() if v not in (None, "")}
    missing = ["gauge on face %s" % k for k in need if int(k) not in g]
    tapes = []
    for i, t in enumerate(inp.get("tapes") or []):
        if t.get("lengthFt") in (None, ""):
            missing.append("tape T%d" % (i + 1))
        else:
            tapes.append({"edgeId": int(t["edgeId"]), "lengthFt": float(t["lengthFt"])})
    if len(inp.get("tapes") or []) < 2:
        missing.append("two tapes")
    return missing, g, tapes


def rerun_office_field(doc, inp, desk_runs, trace_ft=None):
    """The study with the owner's gauge and tape numbers: the field-confirmed roof (`mt_field.recompute`) becomes the truth for
    the office, and each desk estimate (state footprint, aerial trace) is scored against it with the desk label's rule.
    doc: the shipped desk roof.json; desk_runs: {name: brief} from `run_office`. Returns dict(status, ...)."""
    from . import mt_field
    missing, gauges, tapes = office_field_status(inp, doc)
    if missing:
        return {"status": "awaiting field confirm", "missing": missing,
                "text": "The office stays awaiting field confirm: %s still to enter. Unknown is not zero, so nothing is scored." % ", ".join(missing)}
    r = mt_field.recompute(doc, gauges, tapes)
    T, U = r["totals"], r["uncertainty"]
    order = sorted(r["planes"], key=lambda p: p["pitchDeg"])
    acc, pred = 0.0, None
    for p in order:
        acc += p["areaM2"]
        if acc >= T["areaM2"] / 2:
            pred = p["pitchIn12"]
            break
    ft = lambda m: m / 0.3048
    truth = {"id": "missoula-office-2238-42nd-st", "valueLabel": "Measured",
             "source": "field-confirmed: %d pitch-gauge readings and 2 tape lengths on the roof (date %s); the outline is the desk outline rescaled by the two tapes, so only the two taped edges are measured lengths and every other line is the model's" % (len(gauges), inp.get("date")),
             "slopedAreaFt2": round(T["areaFt2"], 1), "slopedAreaSigmaFt2": round(T["areaFt2"] * U["areaPct"] / 100.0, 1),
             "predominantPitchIn12": round(pred, 2),
             "edgesFt": {"ridge": round(ft(T["ridgeM"]), 1), "hip": round(ft(T["hipM"]), 1), "valley": round(ft(T["valleyM"]), 1),
                         "eave": round(ft(T["eaveM"]), 1), "rake": round(ft(T["rakeM"]), 1)}}
    out = {"status": "field-confirmed", "truth": truth, "warnings": r["warnings"], "conflicts": [c["text"] for c in r["conflicts"]],
           "scores": {}}
    for name, d in desk_runs.items():
        summ = {"slopedAreaFt2": d["slopedAreaFt2"], "predominantPitchIn12": d["predominantPitchIn12"],
                "edgeTotals": {k: {"lengthFt": v} for k, v in d["edges"].items()},
                "areaRange": {"lowFt2": d["range"][0], "highFt2": d["range"][1], "plusMinusPct": d["plusMinusPct"]}}
        out["scores"][name] = score(summ, truth, "desk")
    trace_ft = trace_ft or {}
    runs = []
    for i, t in enumerate(inp.get("tapes", [])):
        if t.get("fullRunFt") not in (None, ""):
            ref = trace_ft.get("T%d" % (i + 1))
            runs.append({"name": t.get("name"), "tapedFt": float(t["fullRunFt"]), "traceFt": ref,
                         "traceVsTapedPct": None if not ref else round(100.0 * (ref - float(t["fullRunFt"])) / float(t["fullRunFt"]), 1)})
    dp = (inp.get("depthFt") or {}).get("lengthFt")
    if dp not in (None, ""):
        runs.append({"name": "T3 house block depth", "tapedFt": float(dp), "traceFt": trace_ft.get("T3"), "footprintFt": trace_ft.get("T3footprint"),
                     "traceVsTapedPct": None if not trace_ft.get("T3") else round(100.0 * (trace_ft["T3"] - float(dp)) / float(dp), 1),
                     "footprintVsTapedPct": None if not trace_ft.get("T3footprint") else round(100.0 * (trace_ft["T3footprint"] - float(dp)) / float(dp), 1)})
    ew = (inp.get("eastWallFt") or {}).get("lengthFt")
    if ew not in (None, ""):
        runs.append({"name": "T4 garage set-back east of the house block", "tapedFt": float(ew), "traceFt": trace_ft.get("T4"),
                     "traceVsTapedPct": None if not trace_ft.get("T4") else round(100.0 * (trace_ft["T4"] - float(ew)) / float(ew), 1)})
    if runs:
        out["outlineChecks"] = runs
    return out


def office_trace_ft(trace, m_per_px, doc):
    """Lengths in feet the field input's whole runs are checked against: the traced north eave (T1), the traced garage east eave
    (T2), and the house block depth in the trace and in the shipped footprint outline (T3). Plan lengths, at the eave."""
    o = {k: v["offset"] for k, v in trace["edges"].items()}
    ft = m_per_px / 0.3048
    east = o["E"] if "E" in o else o["ME"]
    out = {"T1": round((east - o["W"]) * ft, 1), "T2": round((o["GS"] - o["S"]) * ft, 1), "T3": round((o["S"] - o["N"]) * ft, 1)}
    if "WE" in o and "ME" in o:
        out["T4"] = round((o["WE"] - o["ME"]) * ft, 1)
    edges = {e["id"]: e for e in doc["edges"]}
    if 4 in edges and 5 in edges:
        a, b, c = edges[4]["a"], edges[4]["b"], edges[5]["a"]
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        out["T3footprint"] = round(abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / d / 0.3048, 1)
    return out


# ------------------------------------------------------------------ the whole study, one call

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _p(*a):
    return os.path.join(SKILL_DIR, *a)


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def run_study(sioux_run=None, office_field=None, out_dir="out/study", phases=4, log=None):
    """Both roofs. Sioux Falls reads a `roof.py measure --lidar` run folder (default: the committed fixture, so it runs offline);
    the office reads the committed pipeline cache. Writes study.json and study.md into out_dir and returns the results."""
    log = log or (lambda m: None)
    os.makedirs(out_dir, exist_ok=True)
    res = {"generated": "roof.py study", "rule": "references/validation.md, 'Pass rule for the accuracy study'"}
    truth = _load(_p("references", "study", "truth-sioux-falls.json"))
    log("Sioux Falls: three comparisons against the hand-fitted model")
    res["sioux"] = run_sioux_falls(sioux_run or _p("tests", "fixtures", "study", "sf-200151"), truth, phases=phases)
    log("Missoula office: desk estimate on the footprint and on the aerial trace")
    trace = _load(_p("references", "study", "office-trace.json"))
    own = _load(_p("references", "office-example", "owner-facts.json"))
    others = {"v1": _load(_p("references", "study", "office-trace-v1-two-east-edges.json")),
              "v2-rejected": _load(_p("references", "study", "office-trace-v2-REJECTED-straight-east.json")),
              "alt-2023": _load(_p("references", "study", "office-trace-alt-2023.json")),
              "fused": _load(_p("references", "study", "office-trace-fused-measure-lane.json")),
              "roof-history-2023": _load(_p("references", "study", "office-trace-roof-history-2023.json"))}
    res["office"] = run_office(_p("tests", "fixtures", "mt", "cache"), os.path.join(out_dir, "work"), trace, own,
                               extra_cache=[_p("tests", "fixtures", "study", "mt-trace-extra")], log=log, other_traces=others)
    res["officeTruth"] = _load(_p("references", "study", "truth-missoula-office.json"))
    inp = _load(office_field) if office_field else dict(FIELD_TEMPLATE)
    shipped = _load(_p("references", "office-example", "roof.json"))
    res["field"] = rerun_office_field(shipped, inp, {"footprint": res["office"]["desk"]["footprint"], "trace": res["office"]["desk"]["trace"]},
                                      office_trace_ft(trace, shipped["aerial"]["mPerPx"], shipped))
    with open(os.path.join(out_dir, "study.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, default=float)
    with open(os.path.join(out_dir, "study.md"), "w", encoding="utf-8") as f:
        f.write(study_markdown(res))
    return res


def _pct(a, b):
    return "%+.1f%%" % (100.0 * (a - b) / b)


def study_markdown(res):
    """The tables of the study as text. Labels follow the measure lane's definitions: Draft = outline only, Inferred = fitted from public data, Measured = a model, gauge or tape; nothing is called verified."""
    tr = res["sioux"]["truth"]
    L = ["# Studio jobs study (2 roofs)", "",
         "Truth for Sioux Falls: %s (%s)." % (tr["id"], tr["valueLabel"]), "",
         "## Sioux Falls, 1601 S Discovery Ave", "",
         "| Run | Label | Area sq ft | vs model | Printed range | Model inside | Pitch /12 | Ridge | Hip | Valley | Eave | Rake | Verdict |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
         "| Model | Measured | %s +-%s | | | | %s | %s | %s | %s | %s | %s | |" % (
             tr["slopedAreaFt2"], tr["slopedAreaSigmaFt2"], tr["predominantPitchIn12"], tr["edgesFt"]["ridge"], tr["edgesFt"]["hip"],
             tr["edgesFt"]["valley"], tr["edgesFt"]["eave"], tr["edgesFt"]["rake"])]
    a = res["sioux"].get("a")
    if a:
        s = a["summary"]
        e = s["edges"]
        L.append("| (a) skill, city solid + lidar | %s | %s | %s | %s to %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            a["label"], s["slopedAreaFt2"], _pct(s["slopedAreaFt2"], tr["slopedAreaFt2"]), s["range"][0], s["range"][1],
            "yes" if a["stage1"]["rules"]["areaInsideRange"] else "no", s["predominantPitchIn12"], e["ridge"], e["hip"], e["valley"],
            e["eave"], e["rake"], "Stage 1: " + ("PASS" if a["stage1"]["pass"] else "FAIL")))
    for k in ("b", "b-mean", "b-raw", "c"):
        v = res["sioux"].get(k)
        if not v:
            continue
        m = v["median"]
        e = {t: m["edgeTotals"].get(t, {"lengthFt": 0.0})["lengthFt"] for t in EDGE_TYPES}
        ar = m.get("areaRange") or {}
        sh = v["share"]
        L.append("| (%s) %s | %s | %s | %s | %s to %s | %s of %s | %s | %s | %s | %s | %s | %s | desk label: %s |" % (
            k, v["what"], v["label"], m["slopedAreaFt2"], _pct(m["slopedAreaFt2"], tr["slopedAreaFt2"]), ar.get("lowFt2"), ar.get("highFt2"),
            sh["passing"].get("areaInsideRange", 0), sh["runs"], m["predominantPitchIn12"], e["ridge"], e["hip"], e["valley"], e["eave"], e["rake"],
            "PASS" if v["desk"]["pass"] else "FAIL"))
    L += ["", "Desk rows are the median of %d grid placements (draws for (c)); the spread is in study.json." % res["sioux"]["b"]["runs"], ""]
    o = res["office"]
    d = o["desk"]
    L += ["## Rooftec office, 2238 42nd St, Missoula (awaiting field confirm)", "",
          "| Desk run | Label | Area sq ft | Squares | Printed range | Pitch /12 | Ridge | Valley | Eave | Rake |", "|---|---|---|---|---|---|---|---|---|---|"]
    for k, name in (("footprint-raw", "state footprint, outline as drawn"), ("footprint", "state footprint, outline squared (shipped)"),
                    ("trace", "set-back trace v3 (current default)"), ("trace-alt-2023", "2023 leaf-off trace (alt-sources lane)"),
                    ("trace-fused", "measure lane's fused outline (not independent of the two traces it fuses)"),
                    ("trace-roof-history-2023", "roof-history lane's 2023 retrace (no lean correction)"),
                    ("trace-v1", "trace v1 (garage east eave from a weak 2026 fit)"), ("trace-v2-rejected", "REJECTED: trace v2, straight east wall")):
        if k not in d:
            continue
        r = d[k]
        L.append("| %s | Inferred | %s | %s | %s to %s (+-%s%%) | %s | %s | %s | %s | %s |" % (name, r["slopedAreaFt2"], r["squares"], r["range"][0], r["range"][1],
                                                                                         r["plusMinusPct"], r["predominantPitchIn12"], r["edges"]["ridge"], r["edges"]["valley"], r["edges"]["eave"], r["edges"]["rake"]))
    oc = o["outline"]
    L += ["", "Outline: footprint plan area %s sq ft, traced %s sq ft (%s). In the footprint only: %s sq ft, of whose raster cells %d are low (under 2.2 m), %d roof height, %d tree height. In the trace only: %s sq ft."
          % (oc["footprintPlanFt2"], oc["tracePlanFt2"], "%+.1f%%" % oc["traceVsFootprintPct"], oc["onlyInFootprintFt2"],
             oc["cellsOnlyInFootprint"]["low"], oc["cellsOnlyInFootprint"]["roofHeight"], oc["cellsOnlyInFootprint"]["treeHeight"], oc["onlyInTraceFt2"]), ""]
    for c in o.get("ownerChecks", []):
        L.append("- **%s**: %s. %s" % (c["result"], c["fact"], c["numbers"]))
    L += ["", "Field: %s" % res["field"].get("text", res["field"]["status"]), ""]
    return "\n".join(L)


# ======================================================================================================================
# 6-inch check (owner target: every roof line within +-6 in) and the sigma cross-check
# ======================================================================================================================
SIX_INCH_M = 0.152
FT_M = 0.3048


def _quantile(v, q):
    v = sorted(v)
    if not v:
        return None
    k = (len(v) - 1) * q
    lo, hi = int(math.floor(k)), int(math.ceil(k))
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def six_inch_check(records, tol_m=SIX_INCH_M):
    """The owner's 6-inch target, scored per line type, independently of whoever measured.

    records: list of dict(type, measuredM, truthM, printedPmM). `type` is ridge, hip, valley, eave, rake (or any label); the
    caller decides whether a record is one piece of line or a line total, and says which in its report. `printedPmM` is the
    printed 95% half-width of that line in metres (omit or None when the method prints none).
    Per type: n, fractionWithin (|error| <= tol_m), biasM (mean signed error), rmsM, maxAbsM, p95AbsM (the empirical 95% half-width:
    the +- that would have been honest on these lines), and coverage (the share of lines with a printed +- whose true value is inside
    it; None when none print one). Unknown truth is skipped, never read as 0."""
    by = {}
    for r in records:
        if r.get("truthM") is None or r.get("measuredM") is None:
            continue
        by.setdefault(r["type"], []).append(r)
    out = {}
    for t, rs in sorted(by.items()):
        err = [float(r["measuredM"]) - float(r["truthM"]) for r in rs]
        a = [abs(e) for e in err]
        cov = [abs(float(r["measuredM"]) - float(r["truthM"])) <= float(r["printedPmM"]) for r in rs if r.get("printedPmM") is not None]
        out[t] = {"n": len(rs), "fractionWithin": round(sum(1 for x in a if x <= tol_m) / len(a), 3), "withinCount": sum(1 for x in a if x <= tol_m),
                  "biasM": round(sum(err) / len(err), 4), "rmsM": round(math.sqrt(sum(e * e for e in err) / len(err)), 4),
                  "maxAbsM": round(max(a), 4), "p95AbsM": round(_quantile(a, 0.95), 4),
                  "coverage": None if not cov else round(sum(cov) / len(cov), 3), "printedN": len(cov)}
    return {"tolM": tol_m, "perType": out,
            "allWithin": bool(out) and all(v["withinCount"] == v["n"] for v in out.values())}


def totals_as_records(summary, truth_edges_ft, printed_pm_ft=None):
    """Line totals of one summary (edgeTotals lengthFt) as `six_inch_check` records, against truth line totals in feet."""
    rs = []
    for k, t in (truth_edges_ft or {}).items():
        if t is None or k not in summary["edgeTotals"]:
            continue
        pm = (printed_pm_ft or {}).get(k)
        rs.append({"type": k, "measuredM": _edge_ft(summary, k) * FT_M, "truthM": float(t) * FT_M, "printedPmM": None if pm is None else pm * FT_M})
    return rs


def sigma_check(runs, truth):
    """Realised error of a set of runs of one roof against the truth's own sigma. For each quantity (area, pitch, each line): the
    truth sigma, the mean error (bias), the spread of the runs (standard deviation), the rms error, and the rms error and the spread
    in units of the truth sigma. A pipeline whose printed sigma were realistic would give rms near 1 sigma; a value far above 1
    means the printed sigma is smaller than what the method delivers on this roof."""
    def one(vals, t, sig):
        n = len(vals)
        mean = sum(vals) / n
        sd = math.sqrt(sum((x - mean) ** 2 for x in vals) / (n - 1)) if n > 1 else None
        rms = math.sqrt(sum((x - t) ** 2 for x in vals) / n)
        return {"n": n, "truth": t, "sigmaTruth": sig, "bias": round(mean - t, 3), "spreadSd": None if sd is None else round(sd, 3),
                "rms": round(rms, 3), "rmsInSigma": None if not sig else round(rms / sig, 1), "spreadInSigma": None if not sig or sd is None else round(sd / sig, 1)}
    out = {}
    if truth.get("slopedAreaFt2"):
        out["area"] = one([r["slopedAreaFt2"] for r in runs], float(truth["slopedAreaFt2"]), truth.get("slopedAreaSigmaFt2"))
    if truth.get("predominantPitchIn12") is not None:
        out["pitch"] = one([r["predominantPitchIn12"] for r in runs], float(truth["predominantPitchIn12"]), truth.get("pitchSigmaIn12"))
    for k, t in (truth.get("edgesFt") or {}).items():
        if t is None:
            continue
        vals = [r["edges"][k] if "edges" in r else r["edgeTotals"][k]["lengthFt"] for r in runs if ("edges" in r and k in r["edges"]) or ("edgeTotals" in r and k in r["edgeTotals"])]
        if vals:
            out[k] = one(vals, float(t), (truth.get("edgesSigmaFt") or {}).get(k))
    return out


def six_inch_markdown(res, title="6-inch check"):
    """Text table of `six_inch_check` output: per line type, how many lines are within 6 in, the bias, the empirical 95% half-width
    and the coverage of the printed +-."""
    L = ["### %s (tolerance %.3f m = 6 in)" % (title, res["tolM"]), "",
         "| Type | Lines | Within 6 in | Bias m | RMS m | Max m | Honest 95% +- m | Printed +- covers |", "|---|---|---|---|---|---|---|---|"]
    for t, v in res["perType"].items():
        L.append("| %s | %d | %d (%.0f%%) | %+.3f | %.3f | %.3f | %.3f | %s |" % (
            t, v["n"], v["withinCount"], 100 * v["fractionWithin"], v["biasM"], v["rmsM"], v["maxAbsM"], v["p95AbsM"],
            "no +- printed" if v["coverage"] is None else "%.0f%% of %d" % (100 * v["coverage"], v["printedN"])))
    L += ["", "Every line within 6 in: **%s**." % ("yes" if res["allWithin"] else "no"), ""]
    return "\n".join(L)
