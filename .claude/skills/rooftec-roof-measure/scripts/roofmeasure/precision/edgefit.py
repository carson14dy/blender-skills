"""Step 1: fit each roof edge in an aerial image as one straight line, by least squares over all its gradient pixels.

A line is stored as a unit normal angle `th` and an offset `c` (n . x = c, n = (cos th, sin th), pixel coordinates with
pixel centres at +0.5 so (col + 0.5, row + 0.5) is the centre of pixel (col, row)). Every edge is given as a rough segment
(two approximate corners, a few pixels off is fine). The fit:

1. samples the brightness profile across the segment every `step_along` pixel, `band` pixels either side;
2. takes, per profile, the sub-pixel position of the strongest gradient of the right sign (parabola through the peak);
3. fits one straight line through those points with iteratively reweighted least squares (Tukey bisquare), then moves the
   band onto the fitted line and repeats (`passes` times);
4. reports the covariance of (offset at the segment middle, angle) from the residual scatter, inflated by the along-edge
   correlation of the residuals (shingle texture, shadow edges and blur make neighbouring points move together, so
   N points are not N independent readings).

`corner(l1, l2)` intersects two lines; `monte_carlo` draws the lines from their covariances and returns the corners and the
edge lengths with their spread. Nothing here knows about the lean of the photo or about heights: callers move the points
(`fit_line(..., shift_fn=...)`) before the fit when a height correction is available.
"""
import math

import numpy as np


# ------------------------------------------------------------------ image helpers

def to_gray(rgb):
    a = np.asarray(rgb, float)
    if a.ndim == 3:
        a = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    return a


def gauss_blur(a, sigma):
    if sigma <= 0:
        return np.asarray(a, float)
    r = max(1, int(math.ceil(3 * sigma)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    p = np.pad(np.asarray(a, float), r, mode="edge")
    p = np.apply_along_axis(lambda m: np.convolve(m, k, mode="valid"), 1, p)
    return np.apply_along_axis(lambda m: np.convolve(m, k, mode="valid"), 0, p)


def bilinear(a, x, y):
    """Sample array `a` at continuous pixel coordinates x (col + 0.5 convention), y (row + 0.5)."""
    x = np.asarray(x, float) - 0.5
    y = np.asarray(y, float) - 0.5
    x0 = np.clip(np.floor(x).astype(int), 0, a.shape[1] - 2)
    y0 = np.clip(np.floor(y).astype(int), 0, a.shape[0] - 2)
    fx = np.clip(x - x0, 0, 1)
    fy = np.clip(y - y0, 0, 1)
    return (a[y0, x0] * (1 - fx) * (1 - fy) + a[y0, x0 + 1] * fx * (1 - fy)
            + a[y0 + 1, x0] * (1 - fx) * fy + a[y0 + 1, x0 + 1] * fx * fy)


# ------------------------------------------------------------------ line from two points

def line_from_points(p0, p1):
    """(th, c) of the infinite line through p0, p1; the normal is the direction rotated +90 degrees (x right, y down)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0
    d /= np.hypot(*d)
    n = np.array([-d[1], d[0]])
    return math.atan2(n[1], n[0]), float(n @ p0)


def _basis(th):
    n = np.array([math.cos(th), math.sin(th)])
    t = np.array([n[1], -n[0]])
    return n, t


def corner(l1, l2):
    """Intersection of two lines given as (th, c). Returns an array (x, y)."""
    n1, _ = _basis(l1[0])
    n2, _ = _basis(l2[0])
    A = np.array([n1, n2])
    return np.linalg.solve(A, np.array([l1[1], l2[1]]))


# ------------------------------------------------------------------ the fit

def _tukey_line(s, o, scale_floor=0.05, iters=12):
    """IRLS (Tukey bisquare) fit o = a + b s. Returns (a, b, weights, sigma)."""
    w = np.ones_like(s)
    a = b = 0.0
    for _ in range(iters):
        W = w
        A = np.column_stack([np.ones_like(s), s])
        AtW = A.T * W
        try:
            beta = np.linalg.solve(AtW @ A, AtW @ o)
        except np.linalg.LinAlgError:
            break
        a, b = float(beta[0]), float(beta[1])
        r = o - (a + b * s)
        sc = max(1.4826 * float(np.median(np.abs(r - np.median(r)))), scale_floor)
        u = r / (4.685 * sc)
        w = np.where(np.abs(u) < 1, (1 - u ** 2) ** 2, 0.0)
        if w.sum() < 5:
            w = np.ones_like(s)
            break
    return a, b, w, sc


def _int_corr_factor(r, s, max_lag_px=60.0):
    """1 + 2 * sum of the residual autocorrelation (over lags where it stays positive), floored at 1, capped at 20.
    Residuals are on a regular s grid; gaps (rejected points) are filled with 0 (the mean residual)."""
    if len(r) < 20:
        return 3.0
    step = float(np.median(np.diff(s)))
    n = int(round((s.max() - s.min()) / step)) + 1
    g = np.zeros(n)
    idx = np.round((s - s.min()) / step).astype(int)
    g[idx] = r - r.mean()
    var = float((g ** 2).mean())
    if var <= 0:
        return 1.0
    tot = 0.0
    for k in range(1, min(n // 3, int(max_lag_px / step))):
        rho = float((g[:-k] * g[k:]).mean()) / var
        if rho <= 0.05:
            break
        tot += rho
    return float(min(20.0, max(1.0, 1.0 + 2.0 * tot)))


def _energy_search(g, p0, p1, th, c, t, n, s0, s1, band, polarity, step_along, step_o=0.25, prefer=None, kappa=0.12, k_dep=4.0, min_dep=5.0):
    """The straight line along which the (signed) gradient energy summed over the whole segment is largest, found over every offset
    and tilt in the band (a global search: one strong edge piece cannot win over a long weaker one). Returns the new (th, c)."""
    ss = np.arange(s0, s1, step_along)
    offs = np.arange(-band, band + 1e-9, step_o)
    P = t[None, None, :] * ss[:, None, None] + n[None, None, :] * (c + offs)[None, :, None]
    val = bilinear(g, P[..., 0], P[..., 1])
    d = np.gradient(val, step_o, axis=1)
    en = (np.maximum(d * polarity, 0.0) if polarity else np.abs(d)) ** 2
    if prefer is not None:
        # first departure from the roof: from the inside edge of the band outward, the first place the brightness leaves the roof's
        # own level (reference = a strip 1 to 10 px further inside, robust mean and scatter) by k sigma and at least min_dep grey levels.
        # Energy beyond it (+2 px) is dropped, so a stronger wall or shadow edge outside the roof edge cannot win.
        ref_offs = np.arange(band + 1.0, band + 10.0, 1.0) * prefer
        Pr = t[None, None, :] * ss[:, None, None] + n[None, None, :] * (c + ref_offs)[None, :, None]
        ref = bilinear(g, Pr[..., 0], Pr[..., 1])
        w = 15                                   # average along the edge so shingle texture averages out and a real step stands clear
        kern = np.ones(w) / w
        sm = lambda a: np.apply_along_axis(lambda col: np.convolve(np.pad(col, (w // 2, w // 2), mode="edge"), kern, mode="valid"), 0, a)
        ref_s = sm(ref)
        mu = np.median(ref_s, axis=1)
        sd = max(1.4826 * float(np.median(np.abs(ref_s - mu[:, None]))), 0.8)
        val_s = sm(val)
        dev = np.abs(val_s - mu[:, None]) > np.maximum(k_dep * sd, min_dep)
        order = range(len(offs) - 1, -1, -1) if prefer > 0 else range(len(offs))
        mask = np.ones_like(en, dtype=bool)
        for i in range(len(ss)):
            run = 0
            hit = None
            for j in order:
                if dev[i, j]:
                    run += 1
                    if run >= 3:
                        hit = j
                        break
                else:
                    run = 0
            if hit is not None:
                two = int(round(2.0 / step_o))
                if prefer > 0:      # inside is at larger offsets; outside beyond (smaller o) the hit
                    mask[i, :max(hit - two, 0)] = False
                else:
                    mask[i, min(hit + two, len(offs)):] = False
        en = en * mask
    # smooth across by ~1 px so sub-pixel offsets of the line still collect the ridge of energy
    k = np.exp(-0.5 * (np.arange(-4, 5) * step_o / 0.8) ** 2)
    k /= k.sum()
    en = np.apply_along_axis(lambda r: np.convolve(r, k, mode="same"), 1, en)
    smid = 0.5 * (ss[0] + ss[-1])
    half = 0.5 * (ss[-1] - ss[0])
    nb = 41
    slopes = np.linspace(-1.6 * band / max(half, 1.0), 1.6 * band / max(half, 1.0), nb)
    best = (-1.0, 0.0, 0.0)
    ds = ss - smid
    for b in slopes:
        o_i = offs[None, :] + b * ds[:, None] * 0            # placeholder to keep shapes obvious
        # candidate offsets a at the middle: the line is o = a + b ds; sample energy at that o for every s
        idx_all = (offs[None, :] + b * ds[:, None] + band) / step_o        # (ns, na) fractional column index into en
        ok = (idx_all >= 0) & (idx_all <= len(offs) - 1.001)
        i0 = np.clip(np.floor(idx_all).astype(int), 0, len(offs) - 2)
        fr = np.clip(idx_all - i0, 0, 1)
        rows = np.arange(len(ss))[:, None]
        v = en[rows, i0] * (1 - fr) + en[rows, i0 + 1] * fr
        v = np.where(ok, v, 0.0)
        tot = v.sum(axis=0)                                   # (na,)
        if prefer is not None:
            # the roof edge is the first strong edge met coming out of the roof: favour offsets toward the roof side
            tot = tot * np.exp(kappa * offs * prefer)
        j = int(np.argmax(tot))
        if tot[j] > best[0]:
            best = (float(tot[j]), float(offs[j]), float(b))
    _, a, b = best
    th_new = th + math.atan(b)
    n2, t2 = _basis(th_new)
    pm = t * smid + n * (c + a)
    return th_new, float(n2 @ pm)


def fit_line(gray, p0, p1, band=6.0, margin=12.0, polarity=0, blur=1.0, step_along=1.0, step_across=0.25,
             min_grad_frac=0.25, prior_frac=0.5, passes=3, shrink=True, max_drift=None, search=False, search_band=None, inward=None, inward_kappa=0.03, shift_fn=None, trim_px=0.0):
    """One straight edge from a rough segment p0 -> p1 (pixel coordinates, x right, y down).

    polarity: +1 take the strongest brightness increase along the normal (normal = direction rotated +90 degrees in the
    image, so for an edge drawn clockwise around a dark roof +1 means ground brighter than roof outside... see
    `_basis`), -1 the strongest decrease, 0 the strongest of either sign.
    margin: pixels cut from both ends of the segment (corner blobs and overlapping edges).
    shift_fn: optional f(points_xy, s) -> shift applied to every sampled edge point before the fit (height/lean correction).
    Returns dict(th, c, n, s0, s1, mid, offsetSigma, angleSigma, cov, resid, nPts, nInl, tau, rmsPx, line_pts) or None.
    """
    g = gauss_blur(gray, blur)
    p0 = np.asarray(p0, float)
    p1 = np.asarray(p1, float)
    th, c = line_from_points(p0, p1)
    c_seed, th_seed = c, th
    n, t = _basis(th)
    s0 = float(t @ p0) + margin
    s1 = float(t @ p1) - margin
    if s1 - s0 < 10:
        return None
    ss = np.arange(s0, s1, step_along)
    pts = None
    if search:
        th, c = _energy_search(g, p0, p1, th, c, t, n, s0, s1, band if search_band is None else search_band, polarity, step_along,
                               prefer=None if inward is None else float(np.sign(np.asarray(inward, float) @ n)), kappa=inward_kappa)
        n, t = _basis(th)
        s0 = float(t @ p0) + margin
        s1 = float(t @ p1) - margin
        ss = np.arange(s0, s1, step_along)
        band = min(band, 3.5)
    for it in range(passes):
        offs = np.arange(-band, band + 1e-9, step_across)
        # points on the current line: x(s, o) = t s + n (c + o)
        P = t[None, None, :] * ss[:, None, None] + n[None, None, :] * (c + offs)[None, :, None]
        val = bilinear(g, P[..., 0], P[..., 1])
        d = np.gradient(val, step_across, axis=1)
        sign = polarity if polarity else 0
        resp = d * sign if sign else np.abs(d)
        # prefer the peak near the current line: a Gaussian prior of sd band/2 (stops a strong unrelated edge in the
        # band, a shadow or a gutter, from winning over the weaker true one)
        prior = np.exp(-0.5 * (offs / (prior_frac * band)) ** 2)
        j = np.argmax(resp * prior[None, :], axis=1)
        pk = resp[np.arange(len(ss)), j]
        # parabolic interpolation around the peak
        jm = np.clip(j, 1, len(offs) - 2)
        ym, y0, yp = resp[np.arange(len(ss)), jm - 1], resp[np.arange(len(ss)), jm], resp[np.arange(len(ss)), jm + 1]
        den = ym - 2 * y0 + yp
        frac = np.where(np.abs(den) > 1e-9, 0.5 * (ym - yp) / den, 0.0)
        frac = np.clip(frac, -1, 1)
        edge_off = offs[jm] + frac * step_across
        # reject weak profiles and peaks at the band edge
        thr = min_grad_frac * float(np.percentile(pk, 90)) if len(pk) else 0
        ok = (pk > max(thr, 1e-6)) & (j > 1) & (j < len(offs) - 2)
        if ok.sum() < 8:
            return None
        s_ok = ss[ok]
        o_ok = edge_off[ok] + c
        pts_xy = t[None, :] * s_ok[:, None] + n[None, :] * o_ok[:, None]
        if shift_fn is not None:
            pts_xy = pts_xy + shift_fn(pts_xy, s_ok)
        # re-express in the (t, n) frame of the *current* line, fit o = a + b s
        sx = pts_xy @ t
        ox = pts_xy @ n
        a, b, w, scale = _tukey_line(sx, ox)
        # new line: passes through (0, a) in (s, o) with slope b
        ang = math.atan(b)
        th_new = th + ang
        n_new, t_new = _basis(th_new)
        # point on new line at s = mid
        smid = 0.5 * (s0 + s1)
        pm = t * smid + n * (a + b * smid)
        c_new = float(n_new @ pm)
        th, c = th_new, c_new
        n, t = n_new, t_new
        pts = (pts_xy, w, sx, ox, a, b, pk[ok])
        # shrink the band after the first pass
        if shrink:
            band = max(3.0, min(band, 4.0 * max(scale, 0.5) + 1.5))
        ss = np.arange(float(t @ p0) + margin, float(t @ p1) - margin, step_along)
        # re-seed: p0/p1 projections change slightly with the new t; keep the segment between the projected end points
    pts_xy, w, sx, ox, a, b, pk = pts
    if max_drift is not None:
        n_s, t_s = _basis(th_seed)
        mid_pt = 0.5 * (p0 + p1)
        if abs(float(n @ mid_pt) - c) > max_drift or abs(math.sin(th - th_seed)) * 0.5 * float(np.hypot(*(p1 - p0))) > max_drift:
            return None
    # final residuals about the final line in its own frame
    n, t = _basis(th)
    s_all = pts_xy @ t
    o_all = pts_xy @ n
    r = o_all - c
    inl = w > 0.05
    if inl.sum() < 8:
        return None
    s_i = s_all[inl]
    r_i = r[inl]
    # weighted LSQ covariance for (offset at the middle, slope), residual variance inflated by the correlation factor
    smid = float(s_i.mean())
    A = np.column_stack([np.ones_like(s_i), s_i - smid])
    W = w[inl]
    AtWA = (A.T * W) @ A
    sigma_r = float(math.sqrt(max(np.sum(W * r_i ** 2) / max(W.sum() - 2, 1.0), 1e-8)))
    tau = _int_corr_factor(r_i, s_i)
    cov = np.linalg.inv(AtWA) * sigma_r ** 2 * tau
    return {"th": th, "c": c, "n": n, "t": t, "s0": float(s_i.min()), "s1": float(s_i.max()), "smid": smid,
            "cov": cov,                                    # of (offset at smid in px, slope in px/px)
            "offsetSigmaPx": float(math.sqrt(cov[0, 0])), "slopeSigma": float(math.sqrt(cov[1, 1])),
            "rmsPx": sigma_r, "tau": tau, "nPts": int(len(s_all)), "nInl": int(inl.sum()),
            "gradMedian": float(np.median(pk)), "points": pts_xy[inl], "resid": r_i, "allPoints": pts_xy}


# ------------------------------------------------------------------ corners and lengths with spread

def _draw_line(fit, rng, k):
    """k samples of (th, c) from the fit covariance (th += slope, c at the corner computed by the caller through the
    middle point). Returns arrays th[k], c[k] with c referred to the origin (n . x with x the point at s = smid)."""
    cov = fit["cov"]
    L = np.linalg.cholesky(cov + 1e-12 * np.eye(2))
    z = rng.standard_normal((k, 2)) @ L.T          # (offset, slope)
    th0 = fit["th"]
    n0, t0 = _basis(th0)
    pm = t0 * fit["smid"] + n0 * (fit["c"])        # point on the fitted line at the middle
    th = th0 + np.arctan(z[:, 1])
    th = np.asarray(th)
    nn = np.column_stack([np.cos(th), np.sin(th)])
    # the line passes through pm + n0 * offset_error, with the new direction
    pm2 = pm[None, :] + n0[None, :] * z[:, [0]]
    c = np.einsum("ij,ij->i", nn, pm2)
    return th, c


def intersect(da, db):
    """Corner samples from two line draws (th[k], c[k]) each. Returns (k, 2)."""
    tha, ca = da
    thb, cb = db
    n1 = np.column_stack([np.cos(tha), np.sin(tha)])
    n2 = np.column_stack([np.cos(thb), np.sin(thb)])
    det = n1[:, 0] * n2[:, 1] - n1[:, 1] * n2[:, 0]
    return np.column_stack([(ca * n2[:, 1] - cb * n1[:, 1]) / det, (n1[:, 0] * cb - n2[:, 0] * ca) / det])


def draw_hinge(fit, h, rng, k):
    """k joint samples of the two straight pieces of a hinged edge. Returns ((th1, c1), (th2, c2), sk) with sk the hinge
    position (s along the fit's frame). The pieces share the hinge point, so they stay correlated."""
    n0, t0 = fit["n"], fit["t"]
    sk = h["sk"]
    z = rng.multivariate_normal([h["a"], h["b1"], h["kink"]], h["cov"], size=k)
    sks = rng.normal(sk, h["sSigma"], size=k)
    out = []
    for piece in (0, 1):
        b = z[:, 1] + (z[:, 2] if piece else 0.0)
        # the hinge point (sk, a) lies on both lines; direction = t0 + b n0
        sk_i = sks
        pt = t0[None, :] * sk_i[:, None] + n0[None, :] * (fit["c"] + z[:, 0])[:, None]
        d = t0[None, :] + b[:, None] * n0[None, :]
        d /= np.hypot(d[:, 0], d[:, 1])[:, None]
        # the fit's convention (see _basis): t = (n_y, -n_x), so n = (-t_y, t_x)
        nn = np.column_stack([-d[:, 1], d[:, 0]])
        th = np.arctan2(nn[:, 1], nn[:, 0])
        c = np.einsum("ij,ij->i", nn, pt)
        out.append((th, c))
    return out[0], out[1], sks


# ------------------------------------------------------------------ a gable rake: two straight pieces with a hinge

def hinge_fit(fit, min_piece_px=25.0, step_px=1.0, c_tukey=4.685):
    """Fit a continuous two-piece line to the edge points of `fit` (a gable rake seen from a leaning camera: it rises to the
    ridge end and falls again, and the lean turns that rise into a sideways kink). Use `shrink=False` when the single-line
    fit is made for this, so the band does not close on one piece.
    In the fit's own frame (s along the line, o across it, o = 0 on the single-line fit) the model is
        o = a + b1 (s - sk) + (b2 - b1) max(s - sk, 0).
    The hinge sk is found by a grid search on a Tukey-weighted residual sum of squares; (a, b1, b2) are then (weighted) linear
    least squares. Returns dict(sk, a, b1, b2, kink = b2 - b1, kinkSigma, sSigma, rmsPx, rms1Px, gain, n) or None. `gain` is the
    ratio of the one-line weighted residual sum of squares to the two-piece one (1 = no kink).
    """
    P = fit.get("allPoints", fit["points"])
    n, t, c = fit["n"], fit["t"], fit["c"]
    s = P @ t
    o = P @ n - c
    if len(s) < 30 or s.max() - s.min() < 2 * min_piece_px:
        return None

    def wls(A, w):
        beta = np.linalg.solve((A.T * w) @ A + 1e-9 * np.eye(A.shape[1]), (A.T * w) @ o)
        return beta, o - A @ beta

    def robust(A, iters=4):
        w = np.ones_like(s)
        for _ in range(iters):
            beta, r = wls(A, w)
            sc = max(1.4826 * float(np.median(np.abs(r - np.median(r)))), 0.15)
            u = r / (c_tukey * sc)
            w = np.where(np.abs(u) < 1, (1 - u ** 2) ** 2, 0.0)
            if w.sum() < 10:
                w = np.ones_like(s)
                break
        beta, r = wls(A, w)
        return beta, r, w

    best = None
    sks = np.arange(s.min() + min_piece_px, s.max() - min_piece_px, step_px)
    sse_k = []
    for sk in sks:
        A = np.column_stack([np.ones_like(s), s - sk, np.maximum(s - sk, 0.0)])
        beta, r, w = robust(A, iters=3)
        sse = float(np.sum(w * r ** 2))
        sse_k.append(sse)
        if best is None or sse < best[0]:
            best = (sse, sk, beta, A, w, r)
    sse, sk, beta, A, w, r = best
    nw = float(w.sum())
    sigma2 = sse / max(nw - 4, 1.0)
    keep = w > 0.05
    tau = _int_corr_factor(r[keep], s[keep])
    cov = np.linalg.inv((A.T * w) @ A) * sigma2 * tau
    sse_arr = np.array(sse_k)
    within = sks[sse_arr <= sse + sigma2 * tau]
    ssig = float((within.max() - within.min()) / 2.0) if len(within) else step_px
    A1 = np.column_stack([np.ones_like(s), s - s.mean()])
    b1_, r1, w1 = robust(A1, iters=4)
    sse1 = float(np.sum(w1 * r1 ** 2))
    return {"sk": float(sk), "a": float(beta[0]), "b1": float(beta[1]), "b2": float(beta[1] + beta[2]), "kink": float(beta[2]),
            "kinkSigma": float(math.sqrt(cov[2, 2])), "sSigma": max(ssig, step_px), "rmsPx": math.sqrt(sigma2),
            "rms1Px": float(math.sqrt(sse1 / max(float(w1.sum()) - 2, 1.0))), "gain": float(sse1 / sse), "n": int(nw),
            "cov": cov, "tau": tau}
