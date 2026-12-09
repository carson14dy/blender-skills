"""Relative registration + lean between epochs from the same physical lines, and a gauge from DSM-known lines.

Model: an edge at height h above ground, seen in epoch e, is displaced in the image by b_e + h * a_e (b_e registration of the
epoch's mosaic, a_e = lean vector: image shift per metre of height, pointing away from the camera nadir). Only the component
along each line's normal is observable. For epoch e and the reference r, on line i with unit normal n_i and height h_i:

    d_{i,e} - d_{i,r} = n_i . (b_e - b_r)  +  h_i * n_i . (a_e - a_r)         (1)

(1) is solved by weighted least squares per epoch. It gives relative leans only. The common lean of the reference epoch is
fixed separately from lines whose plan position is known from the lidar (plane intersections), or by a prior.
"""
import numpy as np


def offset(l, ref):
    """Signed distance along the reference line's normal from the reference mid point to line l (foot of the perpendicular)."""
    m = ref["p"]
    q = l["p"] + l["u"] * ((m - l["p"]) @ l["u"])
    return float(ref["n"] @ (q - m))


def angle_diff(l, ref):
    """Rotation (rad, counter-clockwise) of line l relative to the reference line."""
    return float(np.arctan2(ref["u"][0] * l["u"][1] - ref["u"][1] * l["u"][0], ref["u"] @ l["u"]))


def relative_lean(lines_e, lines_r, names, sys_m=0.05, angle_rows=True, offset_max_slope=None, ang_sys=0.004, min_slope=0.05):
    """Solve (1) for one epoch against the reference, plus the direction equations: a line whose height changes along it by s_h
    per metre is rotated in the image by s_h * n.(a_e - a_ref) (rad), which separates lean from registration without needing the
    line's absolute plan position. Offsets of lines steeper than offset_max_slope are skipped (large lean: the mid points
    are no longer the same physical point); None keeps all. Returns dict(db, da, cov (4x4), resid, used, chi2dof)."""
    rows, y, w, used = [], [], [], []
    for k in names:
        if k not in lines_e or k not in lines_r:
            continue
        r, e = lines_r[k], lines_e[k]
        n = r["n"]
        h = 0.5 * (r["h"] + e["h"])
        sloped = abs(r.get("s_h", 0.0)) >= min_slope
        if offset_max_slope is None or abs(r.get("s_h", 0.0)) < offset_max_slope:
            rows.append([n[0], n[1], h * n[0], h * n[1]])
            y.append(offset(e, r))
            w.append(1.0 / (e["se_off_m"] ** 2 + r["se_off_m"] ** 2 + sys_m ** 2))
            used.append(k)
        if angle_rows and sloped:
            sh = r["s_h"]
            rows.append([0.0, 0.0, sh * n[0], sh * n[1]])
            y.append(angle_diff(e, r))
            w.append(1.0 / ((3 * e["se_ang"]) ** 2 + (3 * r["se_ang"]) ** 2 + ang_sys ** 2))
            used.append(k + ":angle")
    A, y, W = np.array(rows), np.array(y), np.diag(w)
    N = A.T @ W @ A
    cov = np.linalg.inv(N)
    x = cov @ A.T @ W @ y
    res = y - A @ x
    dof = max(1, len(y) - 4)
    chi2 = float(res @ W @ res / dof)
    cov = cov * max(1.0, chi2)
    return {"db": x[:2], "da": x[2:], "cov": cov, "resid": dict(zip(used, res)), "used": used, "chi2dof": chi2}
