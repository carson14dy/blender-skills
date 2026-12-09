"""Roof planes from the 2019 state 3-ft DSM inside a traced outline (small RANSAC + least squares), and the ground plane.
Used only to give each traced feature a height above ground for the lean correction and to place ridge/valley lines in plan.
All coordinates local metres (x east, y north); z is the NAVD88 height of the DSM (m).
"""
import math
import numpy as np


def point_in_poly(x, y, poly):
    poly = np.asarray(poly, float)
    px, py = poly[:, 0], poly[:, 1]
    qx, qy = np.roll(px, -1), np.roll(py, -1)
    x = np.asarray(x, float)[..., None]
    y = np.asarray(y, float)[..., None]
    cond = ((py > y) != (qy > y)) & (x < (qx - px) * (y - py) / (qy - py + 1e-30) + px)
    return (np.count_nonzero(cond, axis=-1) % 2) == 1


def dist_to_poly_edges(x, y, poly):
    poly = np.asarray(poly, float)
    best = np.full(np.shape(x), np.inf)
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        ab = b - a
        t = np.clip(((x - a[0]) * ab[0] + (y - a[1]) * ab[1]) / (ab @ ab), 0, 1)
        d = np.hypot(x - (a[0] + t * ab[0]), y - (a[1] + t * ab[1]))
        best = np.minimum(best, d)
    return best


def fit_plane(X, Y, Z):
    A = np.stack([X, Y, np.ones_like(X)], 1)
    c, res, *_ = np.linalg.lstsq(A, Z, rcond=None)
    r = Z - A @ c
    return c, float(np.sqrt(np.mean(r ** 2)))


def ransac_planes(X, Y, Z, tol=0.12, min_cells=8, max_planes=6, seed=7):
    rng = np.random.default_rng(seed)
    idx = np.arange(len(X))
    planes = []
    left = idx.copy()
    for _ in range(max_planes):
        if len(left) < min_cells:
            break
        best = None
        for _ in range(600):
            s = rng.choice(left, 3, replace=False)
            A = np.stack([X[s], Y[s], np.ones(3)], 1)
            try:
                c = np.linalg.solve(A, Z[s])
            except np.linalg.LinAlgError:
                continue
            r = np.abs(Z[left] - (c[0] * X[left] + c[1] * Y[left] + c[2]))
            inl = left[r < tol]
            if best is None or len(inl) > len(best):
                best = inl
        if best is None or len(best) < min_cells:
            break
        for _ in range(3):
            c, rms = fit_plane(X[best], Y[best], Z[best])
            r = np.abs(Z[left] - (c[0] * X[left] + c[1] * Y[left] + c[2]))
            best = left[r < tol]
        c, rms = fit_plane(X[best], Y[best], Z[best])
        planes.append({"coef": c.tolist(), "cells": best.tolist(), "rms": rms})
        left = np.setdiff1d(left, best)
    return planes


def plane_info(c):
    gx, gy = c[0], c[1]
    pitch = math.degrees(math.atan(math.hypot(gx, gy)))
    az = (math.degrees(math.atan2(-gx, -gy)) + 360) % 360       # downslope direction, degrees clockwise from north
    return pitch, az


def plane_intersection(c1, c2):
    """Line of intersection of z = c1.(x,y,1) and z = c2.(x,y,1): point and unit direction in plan, with z at the point."""
    a = np.array([c1[0] - c2[0], c1[1] - c2[1]])
    d = c2[2] - c1[2]
    if np.hypot(*a) < 1e-9:
        return None
    p = a * d / (a @ a)
    u = np.array([-a[1], a[0]]) / np.hypot(*a)
    return p, u, c1[0] * p[0] + c1[1] * p[1] + c1[2]
