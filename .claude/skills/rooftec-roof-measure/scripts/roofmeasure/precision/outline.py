"""Fit a whole roof outline in an aerial image: one straight line per roof edge, gable rakes as two hinged pieces, corners as
line intersections, spread by Monte Carlo.

An outline is a ring of seed corners (pixels) and a spec per edge i (from corner i to corner i+1):
    {"name": "N", "polarity": -1, "band": 6, "hinge": False, "sigma_sys_px": 1.0}
`hinge` True fits a two-piece line (a gable rake seen from a leaning camera); the pieces are named name+"1", name+"2" and the
hinge point is a corner of its own (the ridge end). `sigma_sys_px` is an extra, independent position error of the whole edge in
pixels (what the edge means: drip edge or shingle edge; registration of the mosaic) that the scatter of the gradient points cannot show.
"""
import math

import numpy as np

from . import edgefit as E


def lda_channel(rgb, p0, p1, margin=10.0, near=5.0, far=14.0):
    """Linear mix of the colour channels that best separates the two sides of a rough edge (Fisher discriminant over strips
    `near` to `far` pixels either side of the segment p0 -> p1), oriented so the side the normal points into is the larger value.
    Returns the weight vector (3,), scaled to sum |w| = 1. Needs no knowledge of which side is roof."""
    th, c = E.line_from_points(p0, p1)
    n, t = E._basis(th)
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    ss = np.arange(float(t @ p0) + margin, float(t @ p1) - margin, 1.0)
    offs = np.arange(near, far, 1.0)
    chans = [np.asarray(rgb[..., k], float) for k in range(3)]
    side = {}
    for sgn in (+1, -1):
        P = t[None, None, :] * ss[:, None, None] + n[None, None, :] * (c + sgn * offs)[None, :, None]
        side[sgn] = np.stack([E.bilinear(ch, P[..., 0], P[..., 1]).ravel() for ch in chans], axis=1)
    mu_in, mu_out = side[1].mean(0), side[-1].mean(0)
    Sw = np.cov(side[1].T) + np.cov(side[-1].T) + 1e-3 * np.eye(3)
    w = np.linalg.solve(Sw, mu_in - mu_out)
    w /= np.abs(w).sum()
    return w


def fit_outline(gray, seeds, specs, margin=10.0, blur=1.0, rgb=None):
    """Returns dict(fits, hinges, channels). fits[name] is an edgefit fit (for a hinged edge, the single-line fit it was started
    from), hinges[name] the hinge_fit result or None. With `rgb` (an H x W x 3 array) every edge is fitted on its own best
    colour mix (`lda_channel`, polarity then always +1: the roof side is the larger value); without it on `gray` with the
    polarity given in the spec."""
    seeds = np.asarray(seeds, float)
    m = len(seeds)
    fits, hinges, chans = {}, {}, {}
    for i, sp in enumerate(specs):
        a, b = seeds[i], seeds[(i + 1) % m]
        if rgb is not None and sp.get("channel", "gray") == "lda":
            # the normal of the edge as drawn points into the roof only for a ring drawn clockwise in the image; the
            # discriminant is oriented from the data so this needs no assumption beyond that the ring is clockwise
            w = lda_channel(rgb, a, b, margin=margin)
            g = np.asarray(rgb, float) @ w
            pol = 1
        else:
            w, g, pol = None, gray, sp.get("polarity", 0)
        hinge = bool(sp.get("hinge"))
        # a hinged edge wanders up to a few pixels either side of the straight seed: wide band, a flat prior, no shrinking
        f = E.fit_line(g, a, b, band=max(sp.get("band", 8), 12) if hinge else sp.get("band", 8), margin=margin, polarity=pol, blur=blur,
                       shrink=not hinge, prior_frac=2.0 if hinge else 0.5)
        if f is None:
            raise RuntimeError("edge %s could not be fitted" % sp["name"])
        fits[sp["name"]] = f
        chans[sp["name"]] = None if w is None else [round(float(v), 3) for v in w]
        hinges[sp["name"]] = E.hinge_fit(f) if sp.get("hinge") else None
    return {"fits": fits, "hinges": hinges, "channels": chans}


def line_draws(res, specs, k=4000, seed=0):
    """Samples of every line: dict name -> (th[k], c[k]). A hinged edge gives name+'1' and name+'2' (same random numbers for
    both pieces, so their correlation through the shared hinge is kept). Adds the edge-definition term (sigma_sys_px) as an
    independent normal shift of the offset of every line of the edge."""
    rng = np.random.default_rng(seed)
    out = {}
    hing = {}
    for sp in specs:
        nm = sp["name"]
        f = res["fits"][nm]
        sys_px = sp.get("sigma_sys_px", 0.0)
        shift = rng.normal(0.0, sys_px, size=k) if sys_px > 0 else np.zeros(k)
        h = res["hinges"].get(nm)
        if h is not None:
            (t1, c1), (t2, c2), sks = E.draw_hinge(f, h, rng, k)
            out[nm + "1"] = (t1, c1 + shift)
            out[nm + "2"] = (t2, c2 + shift)
            hing[nm] = sks
        else:
            th, c = E._draw_line(f, rng, k)
            out[nm] = (th, c + shift)
    return out, hing


def ring_of_lines(specs, res):
    """Ordered list of line names around the ring (hinged edges contribute two)."""
    out = []
    for sp in specs:
        if res["hinges"].get(sp["name"]) is not None:
            out += [sp["name"] + "1", sp["name"] + "2"]
        else:
            out.append(sp["name"])
    return out


def ring_corners(draws, ring):
    """corner i = intersection of ring[i-1] and ring[i]; returns array (k, m, 2)."""
    return np.stack([E.intersect(draws[ring[i - 1]], draws[ring[i]]) for i in range(len(ring))], axis=1)
