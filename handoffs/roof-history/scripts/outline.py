"""Fitted lines (mosaic pixels) -> local-metre lines, outline vertices, edge lengths, plan area, and Monte Carlo uncertainty.

Pure numpy. Uncertainty sources, all per epoch:
  fit      : edgefit standard error of each line's offset (x FIT_INFLATE: profiles along an edge are correlated), plus half the
             along-edge scatter (rms) for edges whose profiles disagree (shadow, vegetation), and the angle error
  edgedef  : SYS_OFF_M per line (gutter / fascia / drip edge: which transition is "the edge"), independent per line
  lean     : one common vector a (m of image shift per m of height), N(0, sigma_a^2) after the correction a_hat is applied.
             A line at height h above ground moves h * da along its own normal. Heights come from the DSM (Inferred, +-0.4 m).
Lean moves every edge the same way if all edges sat at the same height, so it changes shape and area only through height
differences between edges (north eave 4.6 m, south eave 3.6 m, garage eaves 3.7 m).
"""
import math
import numpy as np

import geo

FIT_INFLATE = 2.0
SYS_OFF_M = 0.10
H_SIGMA_M = 0.4
GEOREF_COMMON_M = 0.5


def frame_converter(frame):
    """(to_local(px, py), ground metres per pixel) for an image frame dict: None / city-z21 (default) or a Wayback mosaic."""
    if not frame or frame.get("kind", "city-z21") == "city-z21":
        return geo.mosaic_to_local, geo.GROUND_PX_M
    import wayback
    lv, c0, r0 = frame["level"], frame["col0"], frame["row0"]
    return (lambda px, py: wayback.mosaic_to_local(px, py, lv, c0, r0)), wayback.mpp_merc(lv) / geo.MERC_K


def lines_from_fit(fit, names, heights, ground_px=None, slopes=None):
    """fit: dict from fit_epoch.run; heights: {edge: h metres}. Returns {name: line dict in local metres}."""
    to_local, gp = frame_converter(fit.get("frame"))
    ground_px = gp if ground_px is None else ground_px
    out = {}
    for nm in names:
        f = fit["edges"].get(nm)
        if not f or not f.get("ok"):
            continue
        m = np.array(f["mid"], float)
        u = np.array(f["dir"], float)
        p = np.array(to_local(m[0], m[1]), float)
        q = np.array(to_local(m[0] + u[0] * 10, m[1] + u[1] * 10), float)
        d = (q - p) / np.hypot(*(q - p))
        se_m = f["se_offset_px"] * ground_px
        out[nm] = {"p": p, "u": d, "n": np.array([-d[1], d[0]]), "se_off_m": se_m,
                   "sig_fit_m": math.hypot(FIT_INFLATE * se_m, 0.5 * f["rms_px"] * ground_px),
                   "se_ang": math.radians(f["se_angle_deg"]), "h": float(heights.get(nm, 4.0)), "s_h": float((slopes or {}).get(nm, 0.0)),
                   "rms_px": f["rms_px"], "coverage": f["n_inlier"] / max(1, f["n_profiles"]), "len_px": f["len_px"],
                   "span_px": f["span_px"], "sdir_px": f["dir"]}
    return out


def intersect(l1, l2):
    A = np.array([l1["u"], -l2["u"]]).T
    if abs(np.linalg.det(A)) < 1e-9:
        return None
    s, _ = np.linalg.solve(A, l2["p"] - l1["p"])
    return l1["p"] + l1["u"] * s


def vertices(lines, pairs):
    """pairs: list of (edge name, edge name) around the polygon, one per vertex (a vertex may use a different fitted segment
    of the same physical edge, e.g. the east rake is fitted in two halves because lean bends it in the image)."""
    return np.array([intersect(lines[a], lines[b]) for a, b in pairs])


def shoelace(V):
    x, y = V[:, 0], V[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def edge_lengths(V):
    return np.hypot(*(np.roll(V, -1, axis=0) - V).T)


def apply_lean(lines, a_hat):
    """Image position -> true position: a point at height h moved by +h*a in the image, so subtract it."""
    out = {}
    a_hat = np.asarray(a_hat, float)
    for k, l in lines.items():
        l2 = dict(l)
        l2["p"] = l["p"] - l["h"] * a_hat
        out[k] = l2
    return out


def propagate(lines, pairs, a_hat=(0.0, 0.0), sigma_a=(0.12, 0.12), n=2000, seed=11, sys_off_m=SYS_OFF_M, h_sigma=H_SIGMA_M,
              extra_pairs=None):
    """Return dict with deterministic result (lean-corrected by a_hat) and Monte Carlo SDs."""
    rng = np.random.default_rng(seed)
    base = apply_lean(lines, a_hat)
    V0 = vertices(base, pairs)
    res = {"vertices": V0, "area": shoelace(V0), "lengths": edge_lengths(V0), "perimeter": float(edge_lengths(V0).sum())}
    Vs, As, Ls = [], [], []
    names = sorted({k for pr in pairs for k in pr})
    for _ in range(n):
        da = rng.normal(0, 1, 2) * np.asarray(sigma_a, float)
        trial = {}
        for k in names:
            l = base[k]
            off = rng.normal(0, math.hypot(l.get("sig_fit_m", l["se_off_m"] * FIT_INFLATE), sys_off_m))
            ang = rng.normal(0, l["se_ang"] * FIT_INFLATE)
            hh = l["h"] + rng.normal(0, h_sigma)
            # residual lean after correction: da on true h, plus the error of correcting with a_hat at the wrong height
            shift = hh * da + (hh - l["h"]) * np.asarray(a_hat, float) * -1.0
            c, s = math.cos(ang), math.sin(ang)
            u = np.array([c * l["u"][0] - s * l["u"][1], s * l["u"][0] + c * l["u"][1]])
            t = dict(l)
            t["u"] = u
            t["p"] = l["p"] + l["n"] * off + shift
            trial[k] = t
        V = vertices(trial, pairs)
        Vs.append(V)
        As.append(shoelace(V))
        Ls.append(edge_lengths(V))
    Vs = np.array(Vs)
    res["vertexCov"] = [np.cov(Vs[:, i, :].T) for i in range(len(pairs))]
    res["areaSd"] = float(np.std(As))
    res["lengthsSd"] = np.std(np.array(Ls), axis=0)
    res["perimeterSd"] = float(np.std(np.array(Ls).sum(1)))
    return res


M2_TO_FT2 = 10.763910417
M_TO_FT = 3.280839895
