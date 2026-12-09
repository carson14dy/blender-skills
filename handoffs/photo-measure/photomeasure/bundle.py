"""Joint solve of several street photos against the desk model, with the model's own numbers free.

Unknowns: per photo a camera (position, heading, pitch, roll, focal length; principal point fixed at the image centre),
and a handful of model parameters (garage apex height and its position along the gable, the two garage eave heights,
the main ridge and front-eave heights, the fascia board drop, the rake overhang). Every unknown carries a prior (the
desk value and its sigma for the model, the viewer's habits for the camera), so a photo that says nothing about a
parameter leaves it at its prior and the result shows it. Garage and main pitch are derived from the solved heights.

Uncertainty: parametric bootstrap. Each draw jitters every pick by its sigma and every prior mean by its sigma, and
re-solves; the spread of the solutions is the sigma. ``info`` = 1 - sigma_post / sigma_prior says how much the photos
taught us about each parameter (0 = nothing).
"""
from __future__ import annotations

import math

import numpy as np

from . import model as MD

DEG = math.pi / 180.0


def rsd(x):
    """Robust spread (1.4826 x MAD): a ratio of drawn parameters has heavy tails that an rms would turn into noise."""
    x = np.asarray(x, float)
    return float(1.4826 * np.median(np.abs(x - np.median(x)))) if len(x) > 2 else float("nan")


def rot_world_to_cam(psi, theta, rho):
    """Rows right, down, forward. psi = heading clockwise from north, theta = pitch (up positive), rho = roll."""
    fwd = np.array([math.sin(psi) * math.cos(theta), math.cos(psi) * math.cos(theta), math.sin(theta)])
    right0 = np.cross(fwd, [0.0, 0.0, 1.0])
    right0 /= np.linalg.norm(right0)
    down0 = np.cross(fwd, right0)
    right = math.cos(rho) * right0 + math.sin(rho) * down0
    down = -math.sin(rho) * right0 + math.cos(rho) * down0
    return np.vstack([right, down, fwd])


def project(cam, X, W, H):
    """cam = [x, y, z, psi, theta, rho, ln f]; returns (u, v, depth) of a world point."""
    R = rot_world_to_cam(cam[3], cam[4], cam[5])
    Xc = R @ (np.asarray(X, float) - cam[:3])
    f = math.exp(cam[6])
    return W / 2 + f * Xc[0] / Xc[2], H / 2 + f * Xc[1] / Xc[2], Xc[2]


class Model:
    """The desk geometry the picks refer to, with the free parameters named."""

    def __init__(self, doc):
        pts = MD.named_points(doc)
        self.L, self.Rr = np.array(pts["rake11.b"][:2]), np.array(pts["rake14.a"][:2])
        self.apex_plan0 = np.array(pts["ridge1.b"][:2])
        self.W = float(np.linalg.norm(self.Rr - self.L))
        self.ux = (self.Rr - self.L) / self.W
        self.e5a, self.e5b = np.array(pts["eave5.a"]), np.array(pts["eave5.b"])
        self.r0a, self.r0b = np.array(pts["ridge0.a"]), np.array(pts["ridge0.b"])
        d = (self.r0b - self.r0a)[:2]
        self.run_main = abs(d[0] * (self.e5a[1] - self.r0a[1]) - d[1] * (self.e5a[0] - self.r0a[0])) / float(np.hypot(*d))
        self.prior = {"zg": (pts["ridge1.b"][2], 0.30), "fa": (float((self.apex_plan0 - self.L) @ self.ux / self.W), 0.06),
                      "zl": (pts["rake11.b"][2], 0.30), "zr": (pts["rake14.a"][2], 0.30),
                      "zm": ((pts["ridge0.a"][2] + pts["ridge0.b"][2]) / 2, 0.30), "ze": ((self.e5a[2] + self.e5b[2]) / 2, 0.30)}
        self.fixed_prior = {"drop": (0.22, 0.08), "ro": (0.30, 0.15), "rk": (0.30, 0.15)}
        self.nin = np.array([-self.ux[1], self.ux[0]])      # horizontal unit vector from the gable face into the building

    def point(self, name, p, flag_drop=False):
        drop = p["drop"] if flag_drop else 0.0
        if name == "ridge1.b":
            xy = self.L + p["fa"] * self.W * self.ux
            return np.array([xy[0], xy[1], p["zg"] - drop])
        if name == "rake11.b":
            return np.array([self.L[0], self.L[1], p["zl"] - drop])
        if name == "rake14.a":
            return np.array([self.Rr[0], self.Rr[1], p["zr"] - drop])
        if name == "ridge0.a":
            return np.array([self.r0a[0], self.r0a[1], p["zm"] - drop])
        if name == "rake12.a":
            return np.array([self.e5b[0], self.e5b[1], p["ze"] - drop])
        raise KeyError(name)

    def on_edge(self, edge, s, p, flag_drop=False):
        drop = p["drop"] if flag_drop else 0.0
        if edge == "eave5":
            xy = self.e5b[:2] + s * (self.e5a[:2] - self.e5b[:2])
            return np.array([xy[0], xy[1], p["ze"] - drop])
        if edge == "ridge0":
            xy = self.r0a[:2] + s * (self.r0b[:2] - self.r0a[:2])
            return np.array([xy[0], xy[1], p["zm"] - drop])
        raise KeyError(edge)

    def wall_corner(self, side, p, z=1.5):
        """Outer corner of the gable wall: the eave overhang `ro` in from the outline's end, the rake overhang `rk` back from its face."""
        xy = (self.L + p["ro"] * self.ux if side == "left" else self.Rr - p["ro"] * self.ux) + p["rk"] * self.nin
        return np.array([xy[0], xy[1], z])

    def door_point(self, x, z, p):
        """A point on the gable wall face, `x` m along the wall from the left outline corner, at height z."""
        xy = self.L + x * self.ux + p["rk"] * self.nin
        return np.array([xy[0], xy[1], z])

    def pitches(self, p, W=None):
        W = W or self.W
        pl = (p["zg"] - p["zl"]) / (p["fa"] * W) * 12
        pr = (p["zg"] - p["zr"]) / ((1 - p["fa"]) * W) * 12
        return {"garage_left": pl, "garage_right": pr, "garage": (pl + pr) / 2, "main": (p["zm"] - p["ze"]) / self.run_main * 12}


class Problem:
    def __init__(self, doc, spec, photos=("B", "C"), prior_scale=3.0, camera_prior=None, assume=(), shared_focal=None, shared_street=False, doors=False):
        self.model = Model(doc)
        self.spec = spec
        self.photos = list(photos)
        self.assume = set(assume)
        cp = dict(spec.get("viewer", {}))
        cp.update(camera_prior or {})
        self.cam_prior = {"z": tuple(cp.get("camera_height_m", (2.5, 0.8))), "theta": tuple(cp.get("pitch_deg", (0.0, 5.0))),
                          "rho": tuple(cp.get("roll_deg", (0.0, 1.5)))}
        self.shared_focal = shared_focal            # (hfov_lo, hfov_hi): one focal length for all photos, uniform in the field of view
        self.shared_street = shared_street          # camera z = street level (one shared unknown) + height above the street
        lo, hi = cp.get("hfov_deg_range", (45, 100))
        self.lnf_prior = (0.5 * (math.log(1 / math.tan(lo * DEG / 2)) + math.log(1 / math.tan(hi * DEG / 2))) + math.log(603.0), 0.3)
        self.names, self.mu, self.sig, self.init = [], [], [], []
        self.idx = {}
        for k, (m, s) in self.model.prior.items():
            self._add(k, m, s * prior_scale)
        for k, (m, s) in self.model.fixed_prior.items():
            self._add(k, m, s)
        if shared_street:
            self._add("zs", 0.0, 1.5)
        self.cam_idx = {}
        for ph in self.photos:
            base = len(self.names)
            self.cam_idx[ph] = base
            for nm, m, s in (("x", 0.0, 25.0), ("y", -28.0, 12.0), ("z", self.cam_prior["z"][0], None if shared_street else self.cam_prior["z"][1]), ("psi", 0.0, None),
                             ("theta", self.cam_prior["theta"][0] * DEG, self.cam_prior["theta"][1] * DEG),
                             ("rho", self.cam_prior["rho"][0] * DEG, self.cam_prior["rho"][1] * DEG), ("lnf", self.lnf_prior[0], None if shared_focal else self.lnf_prior[1])):
                self._add("%s.%s" % (ph, nm), m, s)
        self.obs = [o for o in spec["observations"] if o["photo"] in self.photos]
        self.zd_idx = None
        if doors:
            k = 0
            for ll in spec.get("level_lines", []):
                if ll["photo"] not in self.photos:
                    continue
                if self.zd_idx is None:
                    self._add("zd", 2.4, 1.0)
                    self.zd_idx = self.idx["zd"]
                for seg in ll["segments"]:
                    for end in seg:
                        self._add("xd%d" % k, 1.5 + 1.5 * k, None)
                        self.obs.append({"photo": ll["photo"], "name": "%s end %d" % (ll["name"], k), "px": end, "door_end": k, "px_sigma": ll.get("px_sigma", 3.0)})
                        k += 1
            self.n_doors = k
        self.lines = [o for o in spec.get("line_observations", []) if o["photo"] in self.photos]
        self.s_idx = {}
        for i, o in enumerate(self.obs):
            if "on_edge" in o:
                self.s_idx[i] = len(self.names)
                self._add("s%d" % i, 0.5, None)
        self.size = {k: (v["width"], v["height"]) for k, v in spec["photos"].items()}
        self.px_default = float(spec.get("px_sigma", 3.0))
        self.mu0 = np.array(self.mu, float)
        self.obs_noise = None

    def _add(self, name, mu, sig):
        self.idx[name] = len(self.names)
        self.names.append(name)
        self.mu.append(mu)
        self.sig.append(sig if sig is not None else np.nan)
        self.init.append(mu)

    # ----------------------------------------------------------------------------------------
    def params(self, v):
        return {n: v[self.idx[n]] for n in ("zg", "fa", "zl", "zr", "zm", "ze", "drop", "ro", "rk")}

    def cam(self, v, ph):
        b = self.cam_idx[ph]
        return v[b:b + 7]

    def _obs_xyz(self, i, o, p, v):
        if "door_end" in o:
            return self.model.door_point(v[self.idx["xd%d" % o["door_end"]]], v[self.zd_idx], p)
        if "on_edge" in o:
            s = v[self.s_idx[i]]
            return self.model.on_edge(o["on_edge"], s, p, o.get("fascia_drop", False))
        return self.model.point(o["model"], p, o.get("fascia_drop", False))

    def residuals(self, v, mu=None, picks=None):
        mu = self.mu0 if mu is None else mu
        p = self.params(v)
        r = []
        for i, o in enumerate(self.obs):
            W, H = self.size[o["photo"]]
            cam = self.cam(v, o["photo"])
            sg = float(o.get("px_sigma", self.px_default))
            if "u" in o:
                u, _, z = project(cam, self.model.wall_corner(o["gable_wall"], p), W, H)
                uo = o["u"] if picks is None else picks[i][0]
                r.append((u - uo) / sg if z > 0.5 else 1e3)
                continue
            u, vv, z = project(cam, self._obs_xyz(i, o, p, v), W, H)
            uo, vo = (o["px"] if picks is None else picks[i])
            r += [(u - uo) / sg, (vv - vo) / sg] if z > 0.5 else [1e3, 1e3]
            if i in self.s_idx:
                s = v[self.s_idx[i]]
                r.append(max(0.0, -s) / 0.05 + max(0.0, s - 1.0) / 0.05)
        for j, o in enumerate(self.lines):
            W, H = self.size[o["photo"]]
            cam = self.cam(v, o["photo"])
            a = next(k for k, q in enumerate(self.obs) if q["name"] == o["through"])
            pa = self._obs_xyz(a, self.obs[a], p, v)
            pb = self.model.point(o["toward"], p, o.get("fascia_drop", False))
            ua, va, _ = project(cam, pa, W, H)
            ub, vb, _ = project(cam, pb, W, H)
            slope = (vb - va) / (ub - ua) if abs(ub - ua) > 1e-6 else 1e3
            sl = o["slope_px_per_px"] if picks is None else self._slope_noise[j]
            r.append((slope - sl) / max(o["sigma"] * 1.5, 1e-3))
        m = ~np.isnan(np.array(self.sig, float))
        pr = (v[m] - mu[m]) / np.array(self.sig, float)[m]
        r += list(pr)
        pt = self.model.pitches(p)
        for k in ("garage_left", "garage_right", "main"):
            # a roof that is a roof: shingles want 2/12 or more, nothing here is steeper than 9/12 (soft walls, 0.3/12 wide)
            r.append(max(0.0, 2.0 - pt[k]) / 0.3 + max(0.0, pt[k] - 9.0) / 0.3)
        if self.shared_focal:
            lo, hi = (math.log(603 / math.tan(h * DEG / 2)) for h in self.shared_focal[::-1])
            fs = [v[self.cam_idx[ph] + 6] for ph in self.photos]
            for x in fs:
                r.append(max(0.0, lo - x) / 0.02 + max(0.0, x - hi) / 0.02)
            r += [(x - fs[0]) / 0.01 for x in fs[1:]]
        if self.shared_street:
            zs = v[self.idx["zs"]]
            for ph in self.photos:
                r.append((v[self.cam_idx[ph] + 2] - zs - self.cam_prior["z"][0]) / self.cam_prior["z"][1])
        if "equal-doors" in self.assume and self.zd_idx is not None and getattr(self, "n_doors", 0) >= 4:
            x = [v[self.idx["xd%d" % k]] for k in range(4)]
            r.append(((x[1] - x[0]) - (x[3] - x[2])) / 0.15)
        if "level-eaves" in self.assume:
            r.append((v[self.idx["zl"]] - v[self.idx["zr"]]) / 0.1)
        if "symmetric-gable" in self.assume:
            r.append((pt["garage_left"] - pt["garage_right"]) / 0.35)
        return np.array(r, float)

    # ----------------------------------------------------------------------------------------
    def lm(self, v0, mu=None, picks=None, iters=60):
        v = np.array(v0, float)
        f = lambda x: self.residuals(x, mu, picks)  # noqa: E731
        r = f(v)
        lam = 1e-2
        for _ in range(iters):
            J = np.zeros((len(r), len(v)))
            for j in range(len(v)):
                h = 1e-5 * max(1.0, abs(v[j]))
                d = np.zeros_like(v)
                d[j] = h
                J[:, j] = (f(v + d) - r) / h
            A, g = J.T @ J, J.T @ r
            ok = False
            for _ in range(8):
                try:
                    step = -np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-9), g)
                except np.linalg.LinAlgError:
                    lam *= 10
                    continue
                vn = v + step
                rn = f(vn)
                if rn @ rn < r @ r:
                    v, r, lam, ok = vn, rn, max(lam / 3, 1e-9), True
                    break
                lam *= 5
            if not ok or np.linalg.norm(step) < 1e-9:
                break
        return v, float(r @ r)

    def starts(self):
        out = []
        for psi in (-25, 0, 25):
            for x in (-15, 0, 15):
                for y in (-18, -30):
                    v = np.array(self.init, float)
                    for ph in self.photos:
                        b = self.cam_idx[ph]
                        v[b], v[b + 1], v[b + 3] = x, y, psi * DEG
                    out.append(v)
        return out

    def solve(self):
        best = None
        for v0 in self.starts():
            v, c = self.lm(v0, iters=40)
            if best is None or c < best[1]:
                best = (v, c)
        v, c = self.lm(best[0], iters=80)
        return v, c

    def derived(self, v, W=None):
        p = self.params(v)
        d = self.model.pitches(p, W)
        d["apex_fraction"] = p["fa"]
        d["garage_ridge_ft"] = p["zg"] / 0.3048
        d["main_ridge_ft"] = p["zm"] / 0.3048
        d["front_eave_ft"] = p["ze"] / 0.3048
        return d

    def rms_px(self, v):
        out = {}
        p = self.params(v)
        for ph in self.photos:
            e = []
            for i, o in enumerate(self.obs):
                if o["photo"] != ph or "px" not in o:
                    continue
                W, H = self.size[ph]
                u, vv, _ = project(self.cam(v, ph), self._obs_xyz(i, o, p, v), W, H)
                e.append(math.hypot(u - o["px"][0], vv - o["px"][1]))
            out[ph] = {"rms_px": float(np.sqrt(np.mean(np.square(e)))) if e else None, "n": len(e), "errors_px": [round(x, 1) for x in e]}
        return out

    def monte_carlo(self, v_best, n=60, seed=0):
        rng = np.random.default_rng(seed)
        sig = np.array(self.sig, float)
        rows, bad = [], 0
        base_c = float(self.residuals(v_best) @ self.residuals(v_best))
        for _ in range(n):
            picks = []
            for o in self.obs:
                sg = float(o.get("px_sigma", self.px_default))
                if "u" in o:
                    picks.append((o["u"] + rng.normal(0, sg), 0.0))
                else:
                    picks.append((o["px"][0] + rng.normal(0, sg), o["px"][1] + rng.normal(0, sg)))
            self._slope_noise = [o["slope_px_per_px"] + rng.normal(0, o["sigma"]) for o in self.lines]
            mu = np.where(np.isnan(sig), self.mu0, self.mu0 + np.nan_to_num(sig) * rng.normal(size=len(sig)))
            Wd = self.model.W + rng.normal(0, 0.2)
            v, c = self.lm(v_best, mu=mu, picks=picks, iters=40)
            if c > 6 * max(base_c, len(v) * 0.5) + 30:
                bad += 1
                continue
            rows.append(v)
        return np.array(rows), bad

    def run(self, n=60, seed=0):
        v, cost = self.solve()
        res_best = self.residuals(v)
        draws, bad = self.monte_carlo(v, n, seed)
        prior_draws = self.prior_draws(n * 5, seed + 1)
        out = {"photos": self.photos, "assume": sorted(self.assume), "chi2": cost, "n_resid": int(len(res_best)), "n_params": len(v),
               "n_draws": int(len(draws)), "n_failed_draws": bad, "fit": self.rms_px(v), "params": {}, "derived": {}}
        names = ("zg", "fa", "zl", "zr", "zm", "ze", "drop", "ro")
        for nm in names:
            j = self.idx[nm]
            sp = rsd(draws[:, j])
            pri = self.sig[j]
            out["params"][nm] = {"value": float(v[j]), "sigma": sp, "prior": float(self.mu0[j]), "prior_sigma": float(pri), "info": float(1 - sp / pri) if pri else None}
        cam = {}
        for ph in self.photos:
            b = self.cam_idx[ph]
            cam[ph] = {"x": float(v[b]), "y": float(v[b + 1]), "z": float(v[b + 2]), "heading_deg": float(v[b + 3] / DEG % 360), "pitch_deg": float(v[b + 4] / DEG),
                       "roll_deg": float(v[b + 5] / DEG), "f_px": float(math.exp(v[b + 6])), "hfov_deg": float(2 * math.atan(603 / math.exp(v[b + 6])) / DEG),
                       "pitch_prior_tension_sigma": float((v[b + 4] - self.mu0[b + 4]) / self.sig[b + 4]),
                       "sigma_f_px": rsd(np.exp(draws[:, b + 6]))}
        out["cameras"] = cam
        dv = [self.derived(r) for r in draws] if len(draws) else []
        pri = [self.derived(r) for r in prior_draws]
        for k, val in self.derived(v).items():
            sp = rsd([d[k] for d in dv])
            sq = rsd([d[k] for d in pri])
            out["derived"][k] = {"value": float(val), "sigma": sp, "prior_value": float(self.derived(self.prior_vec())[k]), "prior_sigma": sq,
                                 "info": float(1 - sp / sq) if sq else None}
        pr = (v - self.mu0) / np.array(self.sig, float)
        out["prior_tension"] = {n: round(float(x), 2) for n, x in zip(self.names, pr) if not np.isnan(x) and abs(x) > 2.0}
        return out

    def prior_vec(self):
        return np.array(self.mu0, float)

    def prior_draws(self, n, seed):
        rng = np.random.default_rng(seed)
        sig = np.nan_to_num(np.array(self.sig, float))
        return [self.mu0 + sig * rng.normal(size=len(sig)) for _ in range(n)]
