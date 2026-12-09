"""One call from sensors to roof lines: `measure(init_wings, theta0, fixed, dsm, ortho_img, ...)`."""
import math

import numpy as np

from . import edgefit as E
from . import fit as F
from . import wings as WG


CHECK_DISAGREE_M = 0.10        # two registrations that disagree by more than this on a line: print check, not a value
CHECK_RESIDUAL = 6.0           # an edge observation of the line's wing that the fit cannot reconcile (normalised)


def r_chi2_bad(c):
    return c > 2.5


def _run_passes(model0, wings0, theta0, L, R, dsm, ortho, sigma_sys_m, sigma_dsm, schedule, diag=None, reject=False, tapes=()):
    """The edge-fit / joint-fit loop from a starting lean and offset. Returns the last Fit (or None when nothing could be fitted)."""
    model = F.Model(wings0, theta0, fixed=model0.fixed, centre=model0.centre)
    p = model.p0.copy()
    p[1:3], p[3:5] = L, R
    model.p0 = p
    prior = (np.array(L, float), 0.25, np.array(R, float), 1.2)
    fitobj = None
    for it, band in enumerate(schedule):
        theta, L_, R_, kappa, ws = model.unpack(model.p0 if fitobj is None else fitobj.p)
        edges = F.outer_edges(ws, theta, L_, R_, kappa=kappa, centre=model.centre)
        recs = F.fit_edges(ortho, edges, band_m=band)
        obs = {}
        for e in edges:
            r = recs.get(e["id"])
            if r is None:
                continue
            r["obs"] = F.line_obs(ortho, e, r, sigma_sys_m)
            obs[e["id"]] = (e, r)
        if len(obs) < 3:
            return None
        mask = F.exclusion_mask(dsm, ws, theta)
        base = model
        if fitobj is not None:
            base = F.Model(ws, theta, L_, R_, fixed=model.fixed, kappa=kappa, centre=model.centre)
            base.p0 = fitobj.p.copy()
        fitobj = F.Fit(base, dsm, ortho, obs, sigma_dsm=sigma_dsm, sigma_sys_m=sigma_sys_m, cell_mask=mask, prior=prior, tapes=tapes)
        fitobj.solve()
        if reject:
            fitobj.reject_non_roof()
        fitobj.n_obs, fitobj.n_pred = len(obs), len(edges)
        if diag is not None:
            diag["pass%d" % it] = {"band": band, "edgesFitted": len(obs), "edgesPredicted": len(edges), "cells": int(mask.sum()), "cost": float(fitobj.sol.cost)}
        model = base
    return fitobj


def measure(wings0, theta0, fixed, dsm, ortho, sigma_sys_m=F.SIGMA_SYS_M, sigma_dsm=F.DSM_SIGMA, register_args=None, log=None, passes=4,
            register_cands=None, reject_non_roof=False, tapes=()):
    """wings0: initial Wing list (the hand-built / footprint model); fixed: set of (wing, param) held at their start value;
    ortho: fit.Ortho. Returns dict(fit, lines, sigma, plan, planSigma, chi2, L, R, diag)."""
    log = log or (lambda *a: None)
    centre = np.mean([[0.5 * (w.u0 + w.u1), 0.5 * (w.v0 + w.v1)] for w in wings0], axis=0)
    cw = np.array(F.to_world(theta0, centre[0], centre[1]))
    model = F.Model(wings0, theta0, fixed=fixed, centre=cw)
    theta, L0, R0, kappa, ws = model.unpack(model.p0)
    cands = register_cands if register_cands is not None else F.register_facets(ws, theta, ortho, **(register_args or {}))
    cands = [(np.asarray(c[0], float), np.asarray(c[1], float), float(c[2]) if len(c) > 2 else 0.0) for c in cands]
    log("register candidates:", [(c[0].round(3).tolist(), c[1].round(2).tolist(), round(c[2], 2)) for c in cands])
    diag = {"candidates": [{"L": c[0].tolist(), "R": c[1].tolist(), "z": c[2]} for c in cands]}
    scored = []
    for ci, (Lc, Rc, zc) in enumerate(cands):
        res = _run_passes(model, wings0, theta0, Lc, Rc, dsm, ortho, sigma_sys_m, sigma_dsm, schedule=[1.2, 0.6], diag=None, reject=reject_non_roof, tapes=tapes)
        if res is None:
            continue
        cost = 2.0 * float(res.sol.cost) / max(len(res.sol.fun), 1) + 0.5 * (res.n_pred - res.n_obs)      # per residual, so a candidate that masks away cells or loses edges does not win by having fewer terms
        log("candidate", ci, "score after 2 passes", round(cost, 2))
        scored.append((cost, ci, Lc, Rc))
    if not scored:
        raise RuntimeError("no registration candidate gave a fit")
    scored.sort(key=lambda t: t[0])
    best = scored[0]
    diag["chosen"] = {"L": best[2].tolist(), "R": best[3].tolist(), "scoreAfter2": best[0]}
    fitobj = _run_passes(model, wings0, theta0, best[2], best[3], dsm, ortho, sigma_sys_m, sigma_dsm, schedule=[1.2, 0.6, 0.3, 0.2], diag=diag, reject=reject_non_roof, tapes=tapes)
    # second opinion: the runner-up registration, taken through the same passes. A line on which the two disagree is not trusted.
    alt = None
    if len(scored) > 1:
        alt = _run_passes(model, wings0, theta0, scored[1][2], scored[1][3], dsm, ortho, sigma_sys_m, sigma_dsm, schedule=[1.2, 0.6, 0.3, 0.2], diag=None, reject=reject_non_roof, tapes=tapes)
    fitobj.covariance()
    base, sig, plan, plan_sig = F.line_sigmas(fitobj)
    theta, L, R, kappa, ws = fitobj.m.unpack(fitobj.p)
    lns = {ln["id"]: ln for ln in WG.lines(ws)}
    fitobj.residuals(fitobj.sol.x)
    alt_len = F.line_lengths(alt.p, alt.m) if alt is not None else None
    check = {}
    for k in lns:
        why = []
        if r_chi2_bad(fitobj.chi2):
            why.append("chi2 %.1f" % fitobj.chi2)
        if alt_len is None or k not in alt_len:
            why.append("no second registration agrees")
        elif abs(alt_len[k] - base[k]) > CHECK_DISAGREE_M:
            why.append("second registration differs by %.2f m" % abs(alt_len[k] - base[k]))
        worst = max([v for eid, v in fitobj._edge_res.items() if eid.split(":")[1].split(".")[0] in k] or [0.0])
        if worst > CHECK_RESIDUAL:
            why.append("an edge of this wing misfits by %.0f sigma" % worst)
        check[k] = why
    return {"check": check, "fit": fitobj, "wings": ws, "theta": theta, "L": L, "R": R, "kappa": kappa, "lines": lns, "lengths": base, "sigma": sig, "plan": plan,
            "planSigma": plan_sig, "chi2": fitobj.chi2, "diag": diag}
