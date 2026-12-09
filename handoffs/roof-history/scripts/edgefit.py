"""Sub-pixel straight-line fits along a whole roof edge (not clicked points).

For an edge given by two rough end points (pixels), sample intensity profiles perpendicular to it every `step` px along
its length, find the sub-pixel edge position in each profile (peak of the smoothed derivative, parabolic refinement),
reject outliers with a robust line fit, and report the line with the standard error of its offset and angle.
Pure numpy; images are float arrays (luminance) so the fit is testable on synthetic edges offline.
"""
import math
import numpy as np


def bilinear(img, x, y):
    """Bilinear sample of a 2-D float array at float pixel coords (pixel centres at integers)."""
    h, w = img.shape
    x = np.clip(np.asarray(x, float), 0, w - 1.001)
    y = np.clip(np.asarray(y, float), 0, h - 1.001)
    x0 = np.floor(x).astype(int)
    y0 = np.floor(y).astype(int)
    fx = x - x0
    fy = y - y0
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy)
            + img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy)


def _profile_edge(prof, ts, polarity, min_contrast):
    """Sub-pixel position of the strongest step in a 1-D profile sampled at ts. polarity +1 rising, -1 falling along the normal n = (-u_y, u_x), 0 either."""
    dt = ts[1] - ts[0]
    k = np.exp(-0.5 * (np.arange(-6, 7) * dt / 0.9) ** 2)
    k /= k.sum()
    sm = np.convolve(prof, k, mode="same")
    g = np.gradient(sm, dt)
    g[:7] = 0
    g[-7:] = 0
    score = g * polarity if polarity else np.abs(g)
    i = int(np.argmax(score))
    if score[i] * (ts[-1] - ts[0]) < min_contrast or i < 8 or i > len(ts) - 9:
        return None, 0.0
    # parabolic refinement of the derivative peak
    a, b, c = score[i - 1], score[i], score[i + 1]
    den = a - 2 * b + c
    off = 0.5 * (a - c) / den if den != 0 else 0.0
    return ts[i] + off * dt, float(score[i])


def _profile_line(prof, ts, sign, min_contrast):
    """Sub-pixel position of a thin dark (sign=-1) or bright (sign=+1) line in a profile (extremum of the smoothed profile)."""
    dt = ts[1] - ts[0]
    k = np.exp(-0.5 * (np.arange(-8, 9) * dt / 1.2) ** 2)
    k /= k.sum()
    sm = np.convolve(prof, k, mode="same")
    base = np.median(sm[8:-8])
    score = (sm - base) * sign
    score[:8] = -1e9
    score[-8:] = -1e9
    i = int(np.argmax(score))
    if score[i] < min_contrast * 0.5 or i < 9 or i > len(ts) - 10:
        return None, 0.0
    a, b, c = score[i - 1], score[i], score[i + 1]
    den = a - 2 * b + c
    off = 0.5 * (a - c) / den if den != 0 else 0.0
    return ts[i] + off * dt, float(score[i])


def fit_edge(img, p0, p1, half_width=10.0, step=1.5, trim=0.06, polarity=0, min_contrast=12.0, iters=3, corr_len=3.0, line=0):
    """Fit one straight edge. p0, p1: rough end points (x, y) in pixels; the fit uses the span between them minus `trim`
    at each end. Returns a dict with the fitted line, its quality and the per-profile data.
    line=-1 / +1 fits the centre of a thin dark / bright line (ridge, gutter) instead of a step edge.
    Line: point m (mid of the span, on the fitted line), unit direction u, normal n = (-u_y, u_x). Edge position along n
    is t(s) = a + b*(s - s_mid) where s runs along u from p0."""
    p0 = np.asarray(p0, float)
    p1 = np.asarray(p1, float)
    L = float(np.hypot(*(p1 - p0)))
    u = (p1 - p0) / L
    n = np.array([-u[1], u[0]])
    a, b = 0.0, 0.0
    s_all = np.arange(L * trim, L * (1 - trim) + 1e-9, step)
    s_mid = L / 2.0
    ts = np.arange(-half_width, half_width + 1e-9, 0.25)
    keep = np.ones(len(s_all), bool)
    t_meas = np.full(len(s_all), np.nan)
    peak = np.zeros(len(s_all))
    for it in range(iters):
        for j, s in enumerate(s_all):
            c = p0 + u * s + n * (a + b * (s - s_mid))
            xs = c[0] + ts * n[0]
            ys = c[1] + ts * n[1]
            prof = bilinear(img, xs, ys)
            t, pk = _profile_line(prof, ts, line, min_contrast) if line else _profile_edge(prof, ts, polarity, min_contrast)
            t_meas[j] = np.nan if t is None else (a + b * (s - s_mid)) + t
            peak[j] = pk
        ok = np.isfinite(t_meas)
        if ok.sum() < 6:
            return {"ok": False, "reason": "too few profiles with an edge (%d)" % int(ok.sum())}
        # robust line fit t = a + b (s - s_mid): iteratively reweighted (Tukey biweight)
        S = s_all[ok] - s_mid
        T = t_meas[ok]
        w = np.ones(len(S))
        for _ in range(12):
            A = np.stack([np.ones_like(S), S], 1)
            W = np.sqrt(w)[:, None]
            coef, *_ = np.linalg.lstsq(A * W, T * W[:, 0], rcond=None)
            r = T - A @ coef
            mad = 1.4826 * np.median(np.abs(r - np.median(r))) + 1e-6
            z = r / (4.685 * max(mad, 0.15))
            w = np.where(np.abs(z) < 1, (1 - z ** 2) ** 2, 0.0)
            if w.sum() < 4:
                break
        a, b = float(coef[0]), float(coef[1])
        keep = np.zeros(len(s_all), bool)
        keep[np.where(ok)[0][w > 0]] = True
    inl = keep
    S = s_all[inl] - s_mid
    T = t_meas[inl]
    A = np.stack([np.ones_like(S), S], 1)
    r = T - A @ np.array([a, b])
    rms = float(np.sqrt(np.mean(r ** 2))) if len(r) else float("nan")
    ninl = int(inl.sum())
    # standard error with effective independent samples: spacing `step` but profiles correlate over ~corr_len px
    n_eff = max(3.0, ninl * min(1.0, step / corr_len))
    sig = max(rms, 0.1)
    span = (S.max() - S.min()) if ninl > 1 else 1.0
    se_a = sig / math.sqrt(n_eff)
    se_b = sig / (math.sqrt(n_eff) * max(span, 1.0) / math.sqrt(12.0))
    m = p0 + u * s_mid + n * a
    ang_u = u + n * b
    ang_u = ang_u / np.hypot(*ang_u)
    return {"ok": True, "mid": m.tolist(), "dir": ang_u.tolist(), "len_px": L, "n_profiles": int(len(s_all)),
            "n_edge": int(np.isfinite(t_meas).sum()), "n_inlier": ninl, "rms_px": rms, "se_offset_px": se_a, "se_slope": se_b,
            "se_angle_deg": math.degrees(se_b), "coverage": ninl / max(1, len(s_all)),
            "mean_peak": float(np.mean(peak[inl])) if ninl else 0.0,
            "s": (s_all[inl]).tolist(), "t": T.tolist(), "p0": p0.tolist(), "p1": p1.tolist(), "span_px": float(span),
            "a": a, "b": b, "s_mid": s_mid, "u0": u.tolist(), "n0": n.tolist()}


def line_endpoints(fit, s0=None, s1=None):
    """End points of the fitted line over the span of the original rough segment (or s0..s1 along the line)."""
    m = np.array(fit["mid"])
    u = np.array(fit["dir"])
    h = fit["len_px"] / 2.0
    return (m - u * (h if s0 is None else s0)).tolist(), (m + u * (h if s1 is None else s1)).tolist()


def intersect(f1, f2):
    """Intersection of two fitted lines (pixels), and its covariance from the two (offset, angle) standard errors."""
    m1, u1 = np.array(f1["mid"]), np.array(f1["dir"])
    m2, u2 = np.array(f2["mid"]), np.array(f2["dir"])
    A = np.array([u1, -u2]).T
    if abs(np.linalg.det(A)) < 1e-6:
        return None
    s, t = np.linalg.solve(A, m2 - m1)
    P = m1 + u1 * s
    # Monte Carlo propagation (offset along the normal, angle) - cheap and exact enough
    rng = np.random.default_rng(1)
    pts = []
    for _ in range(400):
        d1 = rng.normal(0, f1["se_offset_px"])
        d2 = rng.normal(0, f2["se_offset_px"])
        g1 = rng.normal(0, math.radians(f1["se_angle_deg"]))
        g2 = rng.normal(0, math.radians(f2["se_angle_deg"]))
        n1 = np.array([-u1[1], u1[0]])
        n2 = np.array([-u2[1], u2[0]])
        uu1 = u1 * math.cos(g1) + n1 * math.sin(g1)
        uu2 = u2 * math.cos(g2) + n2 * math.sin(g2)
        B = np.array([uu1, -uu2]).T
        if abs(np.linalg.det(B)) < 1e-6:
            continue
        ss, tt = np.linalg.solve(B, (m2 + n2 * d2) - (m1 + n1 * d1))
        pts.append(m1 + n1 * d1 + uu1 * ss)
    cov = np.cov(np.array(pts).T) if len(pts) > 10 else np.full((2, 2), np.nan)
    return P.tolist(), cov.tolist()
