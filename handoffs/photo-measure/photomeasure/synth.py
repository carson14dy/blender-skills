"""Synthetic scenes with known answers (used by the tests; no photo involved)."""
import math

import numpy as np

from . import geometry as G

FT, IN = 0.3048, 0.0254


def look_at(C, target, f, W, H, up=(0, 1, 0)):
    """Pinhole camera at C (wall frame: x along the wall, y up, z toward the viewer) looking at target."""
    C, target, up = (np.asarray(v, float) for v in (C, target, up))
    z = target - C
    z /= np.linalg.norm(z)
    x = np.cross(z, up)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)                # camera y points down in the image
    Rm = np.vstack([x, y, z])
    t = -Rm @ C
    K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1.0]])
    return K, Rm, t


def shoot(K, Rm, t, pts3):
    uv, depth = G.project(K, Rm, t, np.atleast_2d(np.asarray(pts3, float)))
    assert (depth > 0).all()
    return uv


def rect3(x0, y0, w, h, z=0.0):
    """Bottom-left, bottom-right, top-right, top-left of a rectangle on the plane z (wall frame)."""
    return np.array([[x0, y0, z], [x0 + w, y0, z], [x0 + w, y0 + h, z], [x0, y0 + h, z]], float)


def gable_scene(pitch_in12=3.8, span_m=9.4, apex_fraction=0.6, eave_y=2.5, door_w=16 * FT, door_h=7 * FT):
    """A gable wall (plane z = 0): corners at y = eave_y, apex above; a garage door at the bottom."""
    run_l, run_r = span_m * apex_fraction, span_m * (1 - apex_fraction)
    s = pitch_in12 / 12.0
    apex = np.array([run_l, eave_y + s * run_l, 0.0])
    # a consistent roof would have equal slopes: the apex height from the left slope; the right eave is then
    # placed on the right slope at the same pitch
    left = np.array([0.0, eave_y, 0.0])
    right = np.array([span_m, apex[1] - s * run_r, 0.0])
    door = rect3((span_m - door_w) / 2, 0.0, door_w, door_h)
    return {"left": left, "apex": apex, "right": right, "door": door}
