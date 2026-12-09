"""Joint fit of a wings model to DSM cells and aerial edge lines (steps 2, 3 and 5).

Unknowns: roof axis angle theta; per wing the rectangle, eave height and slopes; the lean L of the aerial (image displacement of a
point per metre of height, x east / y north); the registration offset R between the aerial and the DSM frame.
Observations:
  * DSM cells (z above ground): z - H_model(x, y), cells within one cell of any roof line or edge left out;
  * every aerial edge line found along a model eave or rake piece (edgefit): an offset and a slope against the model piece's image
    position, where the image position of a 3D point is (x, y) + R + L z (so a rake that climbs bends in the image and the fit
    uses its height, which is how the lean and the rake lengths come out together).
The covariance of the unknowns follows from the Jacobian at the solution; line ± come from pushing it through the line lengths
(delta method), and `monte_carlo` repeats the whole fit on re-drawn inputs as an independent check.
"""
import math

import numpy as np
from scipy.optimize import least_squares
from shapely.geometry import LineString, MultiLineString
from shapely.ops import unary_union

from . import edgefit as E
from . import wings as WG

DSM_SIGMA = 0.07           # per-cell z sigma (m): point noise / sqrt(points per cell) plus a floor for quantisation and rough shingles
SIGMA_SYS_M = 0.0255       # per-edge position sigma not shown by the scatter (m); set from the answer-key tests, see precision study
KAPPA0 = 1.0 / 1000.0     # 1 / camera height above the ground (m): the lean of a point at (x, y, z) is z (L + kappa (x - centre))
KAPPA_SIGMA = 1.0 / 2000.0
OVH0 = 0.35                # wall inset under the roof edge (m): the wall base shows when the roof edge is not the strongest edge
OVH_SIGMA = 0.20
PITCH_TIE_SIGMA = 0.08
HYPS = (0, 1)              # edge hypotheses: 0 roof edge, 1 wall base
EXCLUDE_CELLS = 1.0        # cells within this many cells of a line or edge are left out of the plane fits


class Model:
    """Parameter vector <-> wings. `fixed` is a set of (wing index, param index) held at their start value."""

    NG = 7          # globals: theta, Lx, Ly, Rx, Ry, kappa (1 / camera height: the lean grows with the distance from the nadir point), ovh (wall inset under the roof edge, m)

    def __init__(self, wings, theta, L=(0.0, 0.0), R=(0.0, 0.0), fixed=(), kappa=KAPPA0, centre=None, ovh=OVH0):
        self.proto = [(w.axis, w.hip, w.name) for w in wings]
        self.centre = np.array(centre if centre is not None else (0.0, 0.0), float)    # where L applies (world metres)
        self.p0 = self.pack(wings, theta, L, R, kappa, ovh)
        self.fixed = set(fixed)
        self.names = None

    @staticmethod
    def pack(wings, theta, L, R, kappa=KAPPA0, ovh=OVH0):
        v = [theta, L[0], L[1], R[0], R[1], kappa, ovh]
        for w in wings:
            v += w.params()
        return np.array(v, float)

    def unpack(self, p):
        theta, L, R, kappa = p[0], p[1:3], p[3:5], p[5]
        self.ovh = p[6]
        k = self.NG
        ws = []
        for iw, (axis, hip, name) in enumerate(self.proto):
            n = 6
            ws.append(WG.Wing.from_params(p[k:k + n], axis, hip, name))
            k += n
        return theta, L, R, kappa, ws

    def free_index(self):
        idx = [0, 1, 2, 3, 4, 5, 6]
        k = self.NG
        for iw, (axis, hip, name) in enumerate(self.proto):
            n = 6
            for j in range(n):
                if (iw, j) not in self.fixed:
                    idx.append(k + j)
            k += n
        return np.array(idx)

    def param_names(self):
        names = ["theta", "Lx", "Ly", "Rx", "Ry", "kappa", "ovh"]
        for iw, (axis, hip, name) in enumerate(self.proto):
            names += ["W%d.%s" % (iw, s) for s in ["u0", "u1", "v0", "v1", "he", "t"]]
        return names


def to_roof(theta, x, y):
    c, s = math.cos(theta), math.sin(theta)
    return c * x + s * y, -s * x + c * y


def to_world(theta, u, v):
    c, s = math.cos(theta), math.sin(theta)
    return c * u - s * v, s * u + c * v


def image_xy(P3, L, R, kappa, centre):
    """Image-frame (x, y) of world points (..., 3): displaced by the lean z (L + kappa (xy - centre)) and the registration offset R."""
    P3 = np.asarray(P3, float)
    return P3[..., :2] + R + P3[..., 2:3] * (L + kappa * (P3[..., :2] - centre))


def outer_edges(wings, theta, L, R, min_len=1.2, kappa=KAPPA0, centre=(0.0, 0.0)):
    """Eave and rake pieces with 3D ends in world metres and their image positions. Returns list of dict(id, a3, b3, ia, ib)."""
    out = []
    for ln in WG.lines(wings):
        if ln["type"] not in ("eave", "rake") or ln["lengthM"] < min_len:
            continue
        a, b = ln["a"], ln["b"]
        ax, ay = to_world(theta, a[0], a[1])
        bx, by = to_world(theta, b[0], b[1])
        A3 = np.array([ax, ay, a[2]])
        B3 = np.array([bx, by, b[2]])
        iu = ln["inward"]
        iw_, iv_ = to_world(theta, iu[0], iu[1])
        out.append({"id": ln["id"], "type": ln["type"], "a3": A3, "b3": B3, "inward": np.array([iw_, iv_]), "ia": image_xy(A3, L, R, kappa, centre), "ib": image_xy(B3, L, R, kappa, centre),
                    "lengthM": ln["lengthM"]})
    return out


# ------------------------------------------------------------------ image helpers (metric image frame: x east, y north)

class Ortho:
    def __init__(self, img, mpp, x0, y0):
        self.img = np.asarray(img, float)
        self.mpp, self.x0, self.y0 = mpp, x0, y0

    def px(self, X):
        """metric (x, y) arrays (..., 2) -> pixel (col, row) with centres at +0.5"""
        X = np.asarray(X, float)
        return np.stack([(X[..., 0] - self.x0) / self.mpp, (self.y0 - X[..., 1]) / self.mpp], axis=-1)

    def metric(self, P):
        P = np.asarray(P, float)
        return np.stack([self.x0 + P[..., 0] * self.mpp, self.y0 - P[..., 1] * self.mpp], axis=-1)


def facet_samples(wings, theta, spacing=0.3, shrink=0.25, ring=None):
    """Points inside every facet (shrunk from its edges), plus a ring of ground points just outside the outline: list of
    (name, xy (n,2) world, z (n,))."""
    import shapely
    from shapely import affinity
    out = []
    for f in WG.facets(wings):
        poly = f["poly"].buffer(-shrink)
        if poly.is_empty:
            continue
        minx, miny, maxx, maxy = poly.bounds
        gx, gy = np.meshgrid(np.arange(minx, maxx, spacing), np.arange(miny, maxy, spacing))
        ok = shapely.contains_xy(poly, gx, gy)
        if ok.sum() < 6:
            continue
        u, v = gx[ok], gy[ok]
        z = f["abc"][0] * u + f["abc"][1] * v + f["abc"][2]
        x, y = to_world(theta, u, v)
        out.append((f["name"], np.column_stack([x, y]), z))
    if ring:
        o = WG.outline(wings)
        annulus = o.buffer(ring[1]).difference(o.buffer(ring[0]))
        minx, miny, maxx, maxy = annulus.bounds
        gx, gy = np.meshgrid(np.arange(minx, maxx, spacing * 1.5), np.arange(miny, maxy, spacing * 1.5))
        ok = shapely.contains_xy(annulus, gx, gy)
        if ok.sum() > 10:
            x, y = to_world(theta, gx[ok], gy[ok])
            out.append(("ground", np.column_stack([x, y]), np.zeros(int(ok.sum()))))
    return out


def register_facets(wings, theta, ortho, Lhalf=0.45, Lstep=0.1, Rhalf=1.5, Rstep=0.25, top=4):
    """Candidate lean L and offset R from the picture. A facet is one plane under one light, so its pixels should look alike, and the
    predicted roof edge should sit on a brightness step. For every candidate lean and offset the two are scored together (within-facet
    scatter, smaller is better, and inside-versus-outside contrast along the predicted eaves and rakes, larger is better; each as a
    z-score over the whole grid); a pattern search then refines the best few distinct candidates.
    Returns a list of (L, R, score), best first."""
    fs = facet_samples(wings, theta)
    es = EdgeSamples(wings, theta)
    img = E.gauss_blur(ortho.img, 1.0)
    img08 = E.gauss_blur(ortho.img, 0.8)

    def sse(L, R, sub=1):
        tot, n = 0.0, 0
        for nm, xy, z in fs:
            P = xy[::sub] + R[None, :] + z[::sub, None] * L[None, :]
            px = ortho.px(P)
            v = E.bilinear(img, px[:, 0], px[:, 1])
            tot += float(((v - v.mean()) ** 2).sum())
            n += len(v)
        return tot / n

    Rs = [np.array([rx, ry]) for rx in np.arange(-Rhalf, Rhalf + 1e-9, Rstep) for ry in np.arange(-Rhalf, Rhalf + 1e-9, Rstep)]
    grid = []
    for lx in np.arange(-Lhalf, Lhalf + 1e-9, Lstep):
        for ly in np.arange(-Lhalf, Lhalf + 1e-9, Lstep):
            L = np.array([lx, ly])
            for R in Rs:
                grid.append((L, R, sse(L, R, 4), edge_contrast(es, ortho, L, R, img=img08, stride=3, near=0.1, far=0.9)))
    s = np.array([g[2] for g in grid])
    c = np.array([g[3] for g in grid])
    z = (s - s.mean()) / (s.std() + 1e-9)          # shading alone: the eave contrast of a wide strip peaks at wrong places (a shadow edge) as often as at the roof edge
    order = np.argsort(z)
    picks = []
    for k in order[:400]:
        L, R = grid[k][0], grid[k][1]
        if all(np.hypot(*(L - p[0])) > 0.15 or np.hypot(*(R - p[1])) > 0.6 for p in picks):
            picks.append((L, R, z[k]))
        if len(picks) >= top:
            break
    out = []
    for L, R, zk in picks:
        L2, R2 = refine_joint(es, ortho, L, R, sse, img08)
        out.append((L2, R2, float(zk)))
    return out


def refine_joint(es, ortho, L, R, sse, img08, rounds=60):
    """Pattern search on (Lx, Ly, Rx, Ry) minimising within-facet scatter minus a weight times the edge contrast."""
    x = np.array(list(L) + list(R), float)
    step = np.array([0.04, 0.04, 0.10, 0.10])

    def f(x):
        return sse(x[:2], x[2:4], 1) - 0.05 * edge_contrast(es, ortho, x[:2], x[2:4], img=img08)

    fx = f(x)
    for _ in range(rounds):
        improved = False
        for i in range(4):
            for sg in (+1, -1):
                y = x.copy()
                y[i] += sg * step[i]
                fy = f(y)
                if fy < fx - 1e-9:
                    x, fx, improved = y, fy, True
        if not improved:
            step *= 0.5
            if step.max() < 0.004:
                break
    return x[:2], x[2:4]


class EdgeSamples:
    """Sample points along every predicted eave and rake (3D, world metres) with their inward direction, made once so that scoring
    many (L, R) candidates is one vectorised image lookup."""

    def __init__(self, wings, theta, spacing=0.25, min_len=1.0):
        P, inw = [], []
        for e in outer_edges(wings, theta, np.zeros(2), np.zeros(2), min_len=min_len):
            a, b = e["a3"], e["b3"]
            m = max(int(np.linalg.norm(b - a) / spacing), 3)
            t = (np.arange(m) + 0.5) / m
            P.append(a[None, :] + (b - a)[None, :] * t[:, None])
            inw.append(np.tile(e["inward"], (m, 1)))
        self.P = np.concatenate(P) if P else np.zeros((0, 3))
        self.inw = np.concatenate(inw) if inw else np.zeros((0, 2))


def edge_contrast(es, ortho, L, R, kappa=KAPPA0, centre=(0.0, 0.0), near=0.12, far=0.45, img=None, stride=1):
    """Mean |inside - outside| brightness over strips either side of the predicted eaves and rakes: large when the predicted outline
    sits on the real roof edge."""
    img = ortho.img if img is None else img
    P = es.P[::stride]
    inw = es.inw[::stride]
    xy = image_xy(P, np.asarray(L), np.asarray(R), kappa, np.asarray(centre))
    vin = vout = 0.0
    offs = np.arange(near, far, 0.08)
    for off in offs:
        pi = ortho.px(xy + inw * off)
        po = ortho.px(xy - inw * off)
        vin = vin + E.bilinear(img, pi[:, 0], pi[:, 1])
        vout = vout + E.bilinear(img, po[:, 0], po[:, 1])
    return float(np.mean(np.abs(vin - vout) / len(offs)))


def polarity_for(ortho, ia, ib, near=0.07, far=0.24):
    """Sign of the brightness change along the edge normal as edgefit defines it (n = d rotated +90 in pixel coordinates), from the
    strips `near` to `far` metres either side of the predicted edge. 0 when the two sides look alike."""
    pa, pb = ortho.px(ia), ortho.px(ib)
    d = pb - pa
    d /= np.hypot(*d)
    n = np.array([-d[1], d[0]])
    mid = 0.5 * (pa + pb)
    ss = np.linspace(-0.3, 0.3, 9) * np.hypot(*(pb - pa))
    vals = {}
    for sg in (+1, -1):
        v = []
        for off in np.arange(near, far, 0.05) / ortho.mpp:
            P = mid[None, :] + ss[:, None] * d[None, :] + sg * off * n[None, :]
            v.append(E.bilinear(ortho.img, P[:, 0], P[:, 1]).mean())
        vals[sg] = float(np.mean(v))
    diff = vals[+1] - vals[-1]
    return 0 if abs(diff) < 2.0 else (1 if diff > 0 else -1)


def fit_edges(ortho, edges, band_m=0.45, margin_m=0.45, blur=1.2):
    """Fit one straight line along every predicted edge piece. Returns dict id -> dict(fit, th, c in metric frame, sigmas, t range)."""
    out = {}
    for e in edges:
        pa, pb = ortho.px(e["ia"]), ortho.px(e["ib"])
        length_px = np.hypot(*(pb - pa))
        if length_px < 2 * (margin_m / ortho.mpp) + 12:
            continue
        pol = polarity_for(ortho, e["ia"], e["ib"])
        inw = e.get("inward")
        f = E.fit_line(ortho.img, pa, pb, band=band_m / ortho.mpp, margin=margin_m / ortho.mpp, polarity=pol, blur=blur, max_drift=1.6 * band_m / ortho.mpp, search=True,
                       inward=None if inw is None else np.array([inw[0], -inw[1]]))
        if f is None or f["nInl"] < 0.4 * max(f["nPts"], 1) or f["rmsPx"] > 2.5:
            continue
        out[e["id"]] = {"fit": f, "pa": pa, "pb": pb, "polarity": pol}
    return out


def line_obs(ortho, edge, rec, sigma_sys_m):
    """Pseudo-observations of one image line against one predicted piece: (offset at the fit middle, slope) in the metric image frame.
    Returns dict(n, t, c_mid, p_mid, slope, sig_off, sig_slope)."""
    f = rec["fit"]
    # fit frame is pixel (x right, y down); metric (x east, y north) flips y: normal/tangent map by (x, -y)
    n_px, t_px = f["n"], f["t"]
    flip = np.array([1.0, -1.0])
    n = n_px * flip
    t = t_px * flip
    pm_px = t_px * f["smid"] + n_px * f["c"]
    p_mid = ortho.metric(pm_px)
    # slope of the observed line relative to its own frame is zero by construction (the fit frame is the line); the observed line is
    # (p_mid, direction t); the predicted piece is compared by its offset from the line at the piece mid and its angle
    cov = f["cov"].copy()
    sig_off = math.sqrt(cov[0, 0]) * ortho.mpp
    sig_slope = math.sqrt(cov[1, 1])
    return {"n": n, "t": t, "p_mid": p_mid, "sig_off": math.sqrt(sig_off ** 2 + sigma_sys_m ** 2),
            "sig_slope": math.sqrt(sig_slope ** 2 + (math.sqrt(2) * sigma_sys_m / max(edge["lengthM"], 1.0)) ** 2)}


# ------------------------------------------------------------------ the joint fit

class Fit:
    def __init__(self, model, dsm, ortho, edge_obs, sigma_dsm=DSM_SIGMA, sigma_sys_m=SIGMA_SYS_M, cell_mask=None, loss="soft_l1", prior=None, tapes=()):
        self.m = model
        self.dsm = dsm
        self.ortho = ortho
        self.obs = edge_obs               # dict id -> (edge dict at fit time, rec)
        self.sd = sigma_dsm
        self.ss = sigma_sys_m
        self.mask = cell_mask
        self.loss = loss
        self.tapes = tuple(tapes)   # ((line id or plan key, value m, sigma m), ...): a tape reading as one more observation
        self.prior = prior      # (L0, sigma_L, R0, sigma_R): weak guards that stop the lean and the offset running away when few edges are seen
        self.free = model.free_index()
        self.base = model.p0.copy()

    def full(self, x):
        p = self.base.copy()
        p[self.free] = x
        return p

    def residuals(self, x):
        p = self.full(x)
        theta, L, R, kappa, ws = self.m.unpack(p)
        ovh = self.m.ovh
        self._edge_res = {}
        res = []
        # DSM
        X, Y, Z = self.dsm["X"][self.mask], self.dsm["Y"][self.mask], self.dsm["Z"][self.mask]
        u, v = to_roof(theta, X, Y)
        H = WG.roof_height(ws, u, v)
        H = np.where(np.isfinite(H), H, 0.0)
        res.append((Z - H) / self.sd)
        res.append(np.array([(kappa - KAPPA0) / KAPPA_SIGMA, (ovh - OVH0) / OVH_SIGMA]))
        if len(ws) > 1:
            # roofs of one house are almost always framed to one pitch: a loose pull of every wing's slope toward the first wing's
            # (sigma 0.08 in tan, about 1 in 12), so a narrow wing with a few DSM cells is not left to float
            res.append(np.array([(w.ta - ws[0].ta) / PITCH_TIE_SIGMA for w in ws[1:]]))
        if self.prior is not None:
            L0, sL, R0, sR = self.prior
            res.append(np.concatenate([(L - L0) / sL, (R - R0) / sR]))
        # edges
        lines = {ln["id"]: ln for ln in WG.lines(ws)}
        for eid, (e0, rec) in self.obs.items():
            ln = lines.get(eid)
            if ln is None:
                res.append(np.array([30.0, 30.0]))
                continue
            a, b = ln["a"], ln["b"]
            ax, ay = to_world(theta, a[0], a[1])
            bx, by = to_world(theta, b[0], b[1])
            o = rec["obs"]
            inw = np.array(to_world(theta, *ln["inward"])) if "inward" in ln else np.zeros(2)
            best = None
            for hyp in HYPS:
                if hyp == 0:      # the roof edge itself, lifted by its height and the lean
                    ia = image_xy(np.array([ax, ay, a[2]]), L, R, kappa, self.m.centre)
                    ib = image_xy(np.array([bx, by, b[2]]), L, R, kappa, self.m.centre)
                else:             # the base of the wall under it: inset by ovh, on the ground, no lean
                    ia = np.array([ax, ay]) + ovh * inw + R
                    ib = np.array([bx, by]) + ovh * inw + R
                mid = 0.5 * (ia + ib)
                d = ib - ia
                dd = d / np.hypot(*d)
                off = float(o["n"] @ (mid - o["p_mid"]))
                slope = float((o["n"] @ dd) / (o["t"] @ dd + 1e-12))
                r2 = np.array([off / o["sig_off"], slope / o["sig_slope"]])
                if best is None or r2 @ r2 < best @ best:
                    best = r2
            res.append(best)
            self._edge_res[eid] = float(np.max(np.abs(best)))
        if self.tapes:
            lens = {ln["id"]: ln["lengthM"] for ln in lines.values()}
            plan = WG.plan_dims(ws)
            for key, val, sg in self.tapes:
                m = lens.get(key, plan.get(key))
                res.append(np.array([30.0 if m is None else (m - val) / sg]))
        return np.concatenate(res)

    def solve(self, x0=None, max_nfev=60):
        x0 = self.base[self.free] if x0 is None else x0
        sol = least_squares(self.residuals, x0, loss=self.loss, f_scale=2.0, x_scale="jac", max_nfev=max_nfev, method="trf")
        self.sol = sol
        self.p = self.full(sol.x)
        return sol

    def cell_residuals(self):
        theta, L, R, kappa, ws = self.m.unpack(self.p)
        u, v = to_roof(theta, self.dsm["X"], self.dsm["Y"])
        H = WG.roof_height(ws, u, v)
        H = np.where(np.isfinite(H), H, 0.0)
        return self.dsm["Z"] - H

    def reject_non_roof(self, up=0.4, down=0.6):
        """Drop cells more than `up` above or `down` below the fitted roof (trees, the deck rail, chimneys, a fence) and fit again."""
        r = self.cell_residuals()
        keep = self.mask & (r < up) & (r > -down)
        self.n_rejected = int(self.mask.sum() - keep.sum())
        self.mask = keep
        return self.solve(x0=self.sol.x)

    def covariance(self):
        r = self.residuals(self.sol.x)
        J = self.sol.jac
        # unweighted JtJ of the normalised residuals; scale by the reduced chi-square when above 1 (model error)
        n, k = J.shape
        chi2 = float(r @ r) / max(n - k, 1)
        JtJ = J.T @ J
        cov = np.linalg.pinv(JtJ) * max(chi2, 1.0)
        full = np.zeros((len(self.base), len(self.base)))
        full[np.ix_(self.free, self.free)] = cov
        self.cov = full
        self.chi2 = chi2
        return full


def exclusion_mask(dsm, wings, theta, cells=EXCLUDE_CELLS):
    """Cells inside the outline, at least `cells` cell widths from any roof line or edge, with a finite value."""
    from shapely.geometry import Point
    import shapely
    lns = WG.lines(wings)
    segs = []
    for ln in lns:
        ax, ay = to_world(theta, ln["a"][0], ln["a"][1])
        bx, by = to_world(theta, ln["b"][0], ln["b"][1])
        segs.append(LineString([(ax, ay), (bx, by)]))
    outl = WG.outline(wings)
    from shapely import affinity
    outw = affinity.rotate(outl, math.degrees(theta), origin=(0, 0))
    allseg = unary_union(segs + [outw.boundary])
    X, Y, Z = dsm["X"], dsm["Y"], dsm["Z"]
    ok = np.isfinite(Z) & shapely.contains_xy(outw, X, Y)
    d = shapely.distance(shapely.points(X, Y), allseg)
    return ok & (d > cells * dsm["cell"])


def line_lengths(p, model, ids=None):
    ws = model.unpack(p)[4]
    return {ln["id"]: ln["lengthM"] for ln in WG.lines(ws)}


def line_sigmas(fit, eps=1e-4):
    """Delta-method sigma of every line length (and plan dimension) from the parameter covariance."""
    p = fit.p
    base = line_lengths(p, fit.m)
    plan0 = WG.plan_dims(fit.m.unpack(p)[4])
    ids = sorted(base)
    J = np.zeros((len(ids), len(p)))
    Jp_keys = sorted(plan0)
    Jp = np.zeros((len(Jp_keys), len(p)))
    for k in fit.free:
        q = p.copy()
        h = eps * max(1.0, abs(p[k]))
        q[k] += h
        ln = line_lengths(q, fit.m)
        pl = WG.plan_dims(fit.m.unpack(q)[4])
        for i, idl in enumerate(ids):
            J[i, k] = (ln.get(idl, np.nan) - base[idl]) / h
        for i, kk in enumerate(Jp_keys):
            Jp[i, k] = (pl.get(kk, np.nan) - plan0[kk]) / h
    cov = fit.cov
    A0 = WG.sloped_area(fit.m.unpack(p)[4])
    Ja = np.zeros(len(p))
    for k in fit.free:
        q = p.copy()
        h = eps * max(1.0, abs(p[k]))
        q[k] += h
        Ja[k] = (WG.sloped_area(fit.m.unpack(q)[4]) - A0) / h
    fit.area_sigma = float(math.sqrt(max(Ja @ cov @ Ja, 0.0)))
    sig = {idl: float(math.sqrt(max(J[i] @ cov @ J[i], 0.0))) for i, idl in enumerate(ids)}
    sigp = {kk: float(math.sqrt(max(Jp[i] @ cov @ Jp[i], 0.0))) for i, kk in enumerate(Jp_keys)}
    return base, sig, plan0, sigp
