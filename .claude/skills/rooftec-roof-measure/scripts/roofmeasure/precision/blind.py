"""A real-job start: a footprint outline and the DSM only. No truth, no topology given.

From the footprint polygon and the DSM cells inside it this proposes a few candidate topologies (one gable block, one hip block, a
main block plus a wing on the south or north side), each with rectangles read off the footprint in roof axes, then `pipeline.measure`
runs on each and the one that fits its inputs best is kept. When the two best candidates are close, every line of the answer is marked
`check` (topology ambiguous). Roof axis: the dominant slope direction of the DSM cells (their gradient), turned 90 degrees.
"""
import math

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import box

from . import fit as F
from . import pipeline as P
from . import wings as WG


def roof_axis(dsm, footprint, min_z=1.8):
    """Angle theta (radians, counter-clockwise from east) of the ridge direction, and the median slope (tan)."""
    X, Y, Z = dsm["X"], dsm["Y"], dsm["Z"]
    inside = shapely.contains_xy(footprint.buffer(-0.5), X, Y) & np.isfinite(Z) & (Z > min_z)
    gy, gx = np.gradient(np.where(np.isfinite(Z), Z, 0.0), dsm["cell"])
    # y grows with the row index in these grids
    m = inside & (np.hypot(gx, gy) > 0.12)
    if m.sum() < 8:
        return None, 0.3
    ang = np.arctan2(gy[m], gx[m])                      # direction of steepest ascent
    # slopes come in opposite pairs: double the angle, average, halve (axial mean); then the ridge runs across it
    c, s = np.mean(np.cos(2 * ang)), np.mean(np.sin(2 * ang))
    slope_dir = 0.5 * math.atan2(s, c)
    theta = slope_dir + math.pi / 2
    return theta, float(np.median(np.hypot(gx[m], gy[m])))


def candidates(dsm, footprint, theta, tan0, he0=2.9):
    """List of (name, wings, fixed) in roof axes."""
    fp = affinity.rotate(footprint, -math.degrees(theta), origin=(0, 0))
    x0, y0, x1, y1 = fp.bounds
    # work with the long side as the ridge direction
    out = []
    long_u = (x1 - x0) >= (y1 - y0)
    if not long_u:                       # ridge along u still: turn the axes a quarter so u is the long side
        theta2 = theta + math.pi / 2
        fp = affinity.rotate(footprint, -math.degrees(theta2), origin=(0, 0))
        x0, y0, x1, y1 = fp.bounds
        theta = theta2
    main_gable = WG.Wing(x0, x1, y0, y1, he0, tan0, tan0, axis="u")
    out.append(("one gable block", [main_gable], set(), theta))
    out.append(("one hip block", [WG.Wing(x0, x1, y0, y1, he0, tan0, tan0, axis="u", hip=True)], set(), theta))
    # profile of the footprint along v: where is it as wide as the whole block?
    vs = np.linspace(y0, y1, 41)
    width = np.array([fp.intersection(box(x0 - 1, v - 0.05, x1 + 1, v + 0.05)).bounds for v in vs], dtype=object)
    wid = np.array([(b[2] - b[0]) if len(b) == 4 and b[2] > b[0] else 0.0 for b in width])
    full = vs[wid >= 0.8 * wid.max()]
    if len(full) and (full.min() - y0 > 3.0 or y1 - full.max() > 3.0):
        v_lo, v_hi = full.min(), full.max()
        # main block = the wide band; the wing = everything beyond it on the side that sticks out
        side_south = (v_lo - y0) > (y1 - v_hi)
        if side_south:
            wing_v = vs[vs < v_lo - 0.2]
            sel = fp.intersection(box(x0 - 1, y0 - 1, x1 + 1, v_lo - 0.3))
        else:
            wing_v = vs[vs > v_hi + 0.2]
            sel = fp.intersection(box(x0 - 1, v_hi + 0.3, x1 + 1, y1 + 1))
        if not sel.is_empty:
            wx0, wy0, wx1, wy1 = sel.bounds
            main = WG.Wing(x0, x1, v_lo - 0.1 if side_south else y0, y1 if side_south else v_hi + 0.1, he0, tan0, tan0, axis="u")
            main_mid = 0.5 * (main.v0 + main.v1)
            if side_south:
                wing = WG.Wing(wx0, wx1, wy0, main_mid, he0, tan0, tan0, axis="v")
                fixed = {(1, 3)}
            else:
                wing = WG.Wing(wx0, wx1, main_mid, wy1, he0, tan0, tan0, axis="v")
                fixed = {(1, 2)}
            out.append(("main block + %s wing" % ("south" if side_south else "north"), [main, wing], fixed, theta))
    return out


def measure_blind(dsm, ortho, footprint, log=None, **kw):
    """Returns the best candidate's measure() result with r['topology'] = {chosen, scores, ambiguous}."""
    theta, tan0 = roof_axis(dsm, footprint)
    if theta is None:
        raise RuntimeError("no roof cells inside the footprint")
    tan0 = float(np.clip(tan0, 0.2, 0.7))
    runs = []
    for name, wings0, fixed, th in candidates(dsm, footprint, theta, tan0):
        try:
            r = P.measure(wings0, th, fixed, dsm, ortho, log=log, reject_non_roof=True, **kw)
        except Exception as ex:
            if log:
                log("candidate topology", name, "failed:", repr(ex))
            continue
        fit = r["fit"]
        score = 2.0 * float(fit.sol.cost) / max(len(fit.sol.fun), 1) + 0.5 * (fit.n_pred - fit.n_obs) + 0.3 * max(r["chi2"] - 1.0, 0.0)
        runs.append((score, name, r))
        if log:
            log("topology", name, "score", round(score, 2), "chi2", round(r["chi2"], 2))
    if not runs:
        raise RuntimeError("no candidate topology could be fitted")
    runs.sort(key=lambda t: t[0])
    best = runs[0][2]
    ambiguous = len(runs) > 1 and (runs[1][0] - runs[0][0]) < 0.15 * max(runs[0][0], 0.2)
    best["topology"] = {"chosen": runs[0][1], "scores": [(n, round(s, 3)) for s, n, _ in runs], "ambiguous": bool(ambiguous)}
    if ambiguous:
        for k in best["check"]:
            best["check"][k] = best["check"][k] + ["topology ambiguous: %s vs %s" % (runs[0][1], runs[1][1])]
    return best
