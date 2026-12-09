"""Projective geometry: homography, camera resection, pose from a plane, focal/aspect from one rectangle.

``homography``, ``apply_h``, ``solve_camera``, ``project``, ``blender_camera`` and the EXIF reader are the
Blender-Suite functions (propmodel/photo.py), kept numerically identical so both tools agree; the rest is new.

Conventions: pixels (u right, v down). A *wall plane* has x along the wall (to the right as seen from the
street), y up, z out of the wall toward the viewer; its origin is wherever the reference object puts it.
"""
from __future__ import annotations

import math
import re

import numpy as np

DIAG_35MM = math.hypot(36.0, 24.0)  # 43.27 mm


# ---------------------------------------------------------------------------
# EXIF / XMP (as Blender-Suite photo.exif; only what a ground photo needs)
# ---------------------------------------------------------------------------

def _rat(v):
    try:
        return float(v)
    except TypeError:
        return float(v[0]) / float(v[1])


def exif(path):
    from PIL import Image
    img = Image.open(path)
    W, H = img.size
    ex = img.getexif()
    sub = ex.get_ifd(0x8769)
    info = {"width": W, "height": H, "make": ex.get(0x010F), "model": ex.get(0x0110),
            "datetime": sub.get(0x9003) or ex.get(0x0132)}
    f_mm, f35 = sub.get(0x920A), sub.get(0xA405)
    info["focal_mm"] = _rat(f_mm) if f_mm else None
    info["focal_35mm"] = float(f35) if f35 else None
    fx = None
    if info["focal_35mm"]:
        fx = info["focal_35mm"] / DIAG_35MM * math.hypot(W, H)
        info["focal_source"] = "35mm-equivalent (diagonal)"
    info["fx_px"] = fx
    info["K"] = [[fx, 0, W / 2], [0, fx, H / 2], [0, 0, 1]] if fx else None
    info["has_gps"] = bool(ex.get_ifd(0x8825))
    return info


def f_from_hfov(width_px, hfov_deg):
    """Focal length in pixels from a horizontal field of view (Street View style screenshots)."""
    return (width_px / 2.0) / math.tan(math.radians(hfov_deg) / 2.0)


# ---------------------------------------------------------------------------
# homography
# ---------------------------------------------------------------------------

def _normalize(p):
    p = np.asarray(p, float)
    c = p.mean(0)
    s = math.sqrt(2) / max(np.mean(np.linalg.norm(p - c, axis=1)), 1e-12)
    T = np.array([[s, 0, -s * c[0]], [0, s, -s * c[1]], [0, 0, 1]])
    return T, (np.column_stack([p, np.ones(len(p))]) @ T.T)[:, :2]


def homography(src, dst):
    """DLT homography mapping src (N,2) -> dst (N,2), N >= 4, Hartley-normalised."""
    Ts, s = _normalize(src)
    Td, d = _normalize(dst)
    A = []
    for (x, y), (u, v) in zip(s, d):
        A.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        A.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    _, _, Vt = np.linalg.svd(np.array(A))
    Hn = Vt[-1].reshape(3, 3)
    H = np.linalg.inv(Td) @ Hn @ Ts
    return H / H[2, 2]


def apply_h(H, pts):
    pts = np.asarray(pts, float).reshape(-1, 2)
    p = np.column_stack([pts, np.ones(len(pts))]) @ np.asarray(H).T
    return p[:, :2] / p[:, 2:3]


def rect_corners(w, h):
    """Plane coordinates of a rectangle picked bottom-left, bottom-right, top-right, top-left."""
    return np.array([[0, 0], [w, 0], [w, h], [0, h]], float)


# ---------------------------------------------------------------------------
# one rectangle + focal length  ->  the true aspect (no door size needed), and the camera pose
# ---------------------------------------------------------------------------

def _kinv_cols(H_plane_to_img, f, cx, cy):
    K = np.array([[f, 0, cx], [0, f, cy], [0, 0, 1.0]])
    G = np.linalg.inv(K) @ H_plane_to_img
    return K, G


def focal_from_rectangle(H_img_to_plane, cx, cy):
    """Self-calibration: the focal length (px) that makes a rectangle's two plane axes orthogonal.
    Needs a view that is not square-on; returns None when the constraint has no positive solution."""
    Hp = np.linalg.inv(H_img_to_plane)
    h1, h2 = Hp[:, 0], Hp[:, 1]
    a1, b1 = h1[0] - cx * h1[2], h1[1] - cy * h1[2]
    a2, b2 = h2[0] - cx * h2[2], h2[1] - cy * h2[2]
    den = h1[2] * h2[2]
    if abs(den) < 1e-18:
        return None
    f2 = -(a1 * a2 + b1 * b2) / den
    return math.sqrt(f2) if f2 > 0 else None


def aspect_correction(H_img_to_plane, f, cx, cy):
    """Factor k so that plane x * k is metric when plane y is (the rectangle's true width/height ratio
    divided by the assumed one). Zhang's constraint |K^-1 h1| / k = |K^-1 h2|."""
    Hp = np.linalg.inv(H_img_to_plane)
    _, G = _kinv_cols(Hp, f, cx, cy)
    return float(np.linalg.norm(G[:, 0]) / np.linalg.norm(G[:, 1]))


def pose_from_plane(H_img_to_plane, f, cx, cy):
    """Camera pose in the wall frame from a metric plane homography. Returns (R, t, C) with
    X_cam = R @ X_plane + t and C the camera centre in plane coordinates (C[2] > 0 = in front of the wall)."""
    Hp = np.linalg.inv(H_img_to_plane)
    K, G = _kinv_cols(Hp, f, cx, cy)
    lam = 1.0 / np.linalg.norm(G[:, 0])
    r1, r2, t = lam * G[:, 0], lam * G[:, 1], lam * G[:, 2]
    r3 = np.cross(r1, r2)
    R = np.column_stack([r1, r2, r3])
    U, _, Vt = np.linalg.svd(R)           # nearest rotation
    R = U @ Vt
    C = -R.T @ t
    if C[2] < 0:                           # the plane was behind the camera: flip the sign of the solution
        t = -t
        r1, r2 = -r1, -r2
        R = np.column_stack([r1, r2, np.cross(r1, r2)])
        U, _, Vt = np.linalg.svd(R)
        R = U @ Vt
        C = -R.T @ t
    return R, t, C


def ray_hit_y(R, C, f, cx, cy, px, y_plane):
    """Intersect the ray through pixel ``px`` with the horizontal plane y = y_plane (wall frame).
    Returns the 3-D point in the wall frame (x along the wall, y, z out of the wall) or None."""
    d_cam = np.array([(px[0] - cx) / f, (px[1] - cy) / f, 1.0])
    d = R.T @ d_cam
    if abs(d[1]) < 1e-12:
        return None
    s = (y_plane - C[1]) / d[1]
    return C + s * d if s > 0 else None


# ---------------------------------------------------------------------------
# camera resection (Blender-Suite solve_camera, unchanged maths)
# ---------------------------------------------------------------------------

def rodrigues(r):
    th = np.linalg.norm(r)
    if th < 1e-12:
        return np.eye(3)
    k = r / th
    Kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(th) * Kx + (1 - math.cos(th)) * Kx @ Kx


def rot_to_vec(R):
    c = (np.trace(R) - 1) / 2
    th = math.acos(max(-1.0, min(1.0, c)))
    if th < 1e-9:
        return np.zeros(3)
    v = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * math.sin(th))
    return v * th


def project(K, R, t, X):
    Xc = np.asarray(X, float) @ R.T + t
    x = Xc @ np.asarray(K, float).T
    return x[:, :2] / x[:, 2:3], Xc[:, 2]


def _dlt_camera(img, X):
    Ti, imgn = _normalize(img)
    Xm = np.asarray(X, float).mean(0)
    sX = math.sqrt(3) / max(np.mean(np.linalg.norm(X - Xm, axis=1)), 1e-12)
    TX = np.diag([sX, sX, sX, 1.0])
    TX[:3, 3] = -sX * Xm
    Xn = (np.column_stack([X, np.ones(len(X))]) @ TX.T)[:, :3]
    A = []
    for (u, v), (x, y, z) in zip(imgn, Xn):
        A.append([x, y, z, 1, 0, 0, 0, 0, -u * x, -u * y, -u * z, -u])
        A.append([0, 0, 0, 0, x, y, z, 1, -v * x, -v * y, -v * z, -v])
    _, _, Vt = np.linalg.svd(np.array(A))
    P = np.linalg.inv(Ti) @ Vt[-1].reshape(3, 4) @ TX
    P = P * np.sign(np.linalg.det(P[:, :3]))
    M = P[:, :3]
    Qq, Rq = np.linalg.qr(np.flipud(M).T)
    Kd = np.flipud(np.fliplr(Rq.T))
    R = np.flipud(Qq.T)
    S = np.diag(np.sign(np.diag(Kd)))
    Kd, R = Kd @ S, S @ R
    t = np.linalg.solve(Kd, P[:, 3])
    Kd = Kd / Kd[2, 2]
    return Kd, R, t


def solve_camera(img_pts, world_pts, K=None, refine_focal=False, iters=50):
    """Resect a camera from >= 6 photo<->model points (>= 4 with K). rms_px > 5 = a wrong pick or model."""
    img = np.asarray(img_pts, float)
    X = np.asarray(world_pts, float)
    if len(img) < 6 and K is None:
        raise ValueError("need >= 6 points without intrinsics (>= 4 with K)")
    Kd, R, t = _dlt_camera(img, X) if len(img) >= 6 else (None, None, None)
    if K is None:
        K = Kd
    K = np.array(K, float)
    if R is None:
        c = X.mean(0)
        R, t = np.eye(3), -c + np.array([0, 0, 30.0])
    p = np.concatenate([rot_to_vec(R), t, [K[0, 0]] if refine_focal else []])

    def res(pv):
        Kk = K.copy()
        if refine_focal:
            Kk[0, 0] = Kk[1, 1] = pv[6]
        uv, _ = project(Kk, rodrigues(pv[:3]), pv[3:6], X)
        return (uv - img).ravel()

    lam = 1e-3
    r = res(p)
    for _ in range(iters):
        J = np.zeros((len(r), len(p)))
        for j in range(len(p)):
            h = 1e-6 if j < 3 else 1e-4 * max(1.0, abs(p[j]))
            dp = np.zeros_like(p)
            dp[j] = h
            J[:, j] = (res(p + dp) - res(p - dp)) / (2 * h)
        A, g = J.T @ J, J.T @ r
        done = False
        for _ in range(10):
            step = -np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), g)
            rn = res(p + step)
            if rn @ rn < r @ r:
                p, r = p + step, rn
                lam /= 3
                done = np.linalg.norm(step) < 1e-10
                break
            lam *= 5
        else:
            break
        if done:
            break
    Kf = K.copy()
    if refine_focal:
        Kf[0, 0] = Kf[1, 1] = p[6]
    Rf, tf = rodrigues(p[:3]), p[3:6]
    uv, depth = project(Kf, Rf, tf, X)
    err = np.linalg.norm(uv - img, axis=1)
    centre = -Rf.T @ tf
    return {"K": Kf.tolist(), "R": Rf.tolist(), "t": tf.tolist(), "centre": centre.tolist(),
            "rms_px": float(np.sqrt(np.mean(err ** 2))), "errors_px": err.tolist(),
            "mean_depth_m": float(np.mean(depth)),
            "rms_m_at_depth": float(np.sqrt(np.mean(err ** 2)) * np.mean(depth) / Kf[0, 0])}


# ---------------------------------------------------------------------------
# rectification from vanishing points (no reference size at all; needs the focal length)
# ---------------------------------------------------------------------------

def _line(p, q):
    return np.cross(np.array([p[0], p[1], 1.0]), np.array([q[0], q[1], 1.0]))


def vanishing_point(lines):
    """Homogeneous vanishing point of >= 2 image lines [[p, q], ...] (least squares for more than 2)."""
    L = np.array([_line(p, q) / np.linalg.norm(_line(p, q)) for p, q in lines])
    _, _, Vt = np.linalg.svd(L)
    return Vt[-1]


def vp_rectifier(horizontals, verticals, f, cx, cy):
    """Homography (3x3, image -> plane-parallel image, pixel units, x along the horizontals, y up) for a plane that
    holds two or more horizontal lines and two or more vertical lines. Preserves angles, so a pitch or any ratio
    is exact up to the picks and f; lengths are only known up to one common scale."""
    K = np.array([[f, 0, cx], [0, f, cy], [0, 0, 1.0]])
    Ki = np.linalg.inv(K)
    ex = Ki @ vanishing_point(horizontals)
    ey = Ki @ vanishing_point(verticals)
    ex, ey = ex / np.linalg.norm(ex), ey / np.linalg.norm(ey)
    if ex[0] < 0:
        ex = -ex                                  # to the right in the image
    if ey[1] > 0:
        ey = -ey                                  # up in the image (camera y points down)
    ez = np.cross(ex, ey)
    ez /= np.linalg.norm(ez)
    ey = np.cross(ez, ex)                         # exact orthogonality
    Rr = np.vstack([ex, ey, -ez])                 # rows: plane x, plane y, depth (toward the scene)
    return f * np.diag([1.0, 1.0, 1.0 / f]) @ Rr @ Ki
