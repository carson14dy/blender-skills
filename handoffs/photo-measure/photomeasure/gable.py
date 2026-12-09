"""Where the apex sits along a gable, when the wall's yaw to the camera is unknown.

Three points on one wall line (left corner, apex projected down onto the corner line, right corner) have image
columns u_l, u_a, u_r. If the camera's vertical axis is plumb, a vertical through the apex keeps its column, so the
three columns are collinear points on the wall's horizontal line, whose vanishing column is u_h = cx + f / tan(a)
(a = angle between the wall and the image plane). The fraction (apex from the left) is then the cross-ratio with that
vanishing point. We do not know a (the 'yaw') or f, so we draw both from wide ranges and report the spread, which is
a bound on the fraction that needs no door size and no camera pitch other than 'verticals are vertical'.
"""
from __future__ import annotations

import math

import numpy as np


def fraction(u_l, u_a, u_r, u_h):
    """Apex fraction from the left for a wall line whose vanishing column is u_h (inf = square-on)."""
    if not np.isfinite(u_h):
        return (u_a - u_l) / (u_r - u_l)
    lam = lambda u: 1.0 / (u_h - u)  # noqa: E731
    return (lam(u_a) - lam(u_l)) / (lam(u_r) - lam(u_l))


def bound(u_l, u_a, u_r, cx, hfov_deg=(45.0, 100.0), yaw_deg=60.0, n=4000, seed=0, sigma_px=3.0):
    """Mean, robust spread and 2.5 / 97.5 % of the apex fraction over unknown f (uniform in hfov) and wall angle
    (uniform in +-yaw_deg), with column noise sigma_px on each of the three picks. Returns a dict."""
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        hf = rng.uniform(*hfov_deg)
        f = cx / math.tan(math.radians(hf) / 2)
        a = math.radians(rng.uniform(-yaw_deg, yaw_deg))
        u_h = cx + f / math.tan(a) if abs(a) > 1e-4 else float("inf")
        ul, ua, ur = (u + rng.normal(0, sigma_px) for u in (u_l, u_a, u_r))
        out.append(fraction(ul, ua, ur, u_h))
    x = np.array(out)
    x = x[np.isfinite(x)]
    return {"mean": float(np.mean(x)), "sigma": float(1.4826 * np.median(np.abs(x - np.median(x)))), "lo": float(np.percentile(x, 2.5)),
            "hi": float(np.percentile(x, 97.5)), "square_on": float((u_a - u_l) / (u_r - u_l)), "yaw_deg": yaw_deg}
