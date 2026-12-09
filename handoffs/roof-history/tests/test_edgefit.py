import os, sys, math
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import numpy as np
import edgefit as ef


def synth(w=200, h=200, p0=(20, 60), p1=(180, 100), sigma=1.0, noise=2.0, seed=3, dark=60, light=140):
    """Dark half-plane above the line p0-p1 (y smaller), light below, blurred by gaussian sigma, plus noise."""
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    d = (p1[0] - p0[0]), (p1[1] - p0[1])
    L = math.hypot(*d)
    # signed distance (positive below the line, i.e. y larger)
    sd = ((xx - p0[0]) * -d[1] + (yy - p0[1]) * d[0]) / L
    from math import erf
    img = dark + (light - dark) * 0.5 * (1 + np.vectorize(erf)(sd / (sigma * math.sqrt(2))))
    return img + np.random.default_rng(seed).normal(0, noise, img.shape)


def test_straight_edge_subpixel():
    img = synth()
    f = ef.fit_edge(img, (30, 64), (170, 96), half_width=8)
    assert f["ok"]
    # true line passes through (20,60) with slope 40/160: at the fitted mid point the distance to the true line is < 0.15 px
    m = np.array(f["mid"])
    d = ((m[0] - 20) * -40 + (m[1] - 60) * 160) / math.hypot(160, 40)
    assert abs(d) < 0.15, d
    ang = math.degrees(math.atan2(f["dir"][1], f["dir"][0]))
    assert abs(ang - math.degrees(math.atan2(40, 160))) < 0.2


def test_outliers_rejected():
    img = synth()
    img[55:75, 90:110] = 200          # a bright blob (chimney-like) on the edge
    f = ef.fit_edge(img, (30, 64), (170, 96), half_width=8)
    m = np.array(f["mid"])
    d = ((m[0] - 20) * -40 + (m[1] - 60) * 160) / math.hypot(160, 40)
    assert abs(d) < 0.3, d
    assert f["n_inlier"] < f["n_profiles"]


def test_intersection():
    img = np.full((200, 200), 40.0)
    img[60:, :] = 140.0              # horizontal edge at y = 59.5
    img[:, 120:] += 40.0             # vertical step at x = 119.5 on the lower half
    img[:60, 120:] -= 0.0
    f1 = ef.fit_edge(img, (10, 59.5), (110, 59.5), half_width=6, polarity=1)
    f2 = ef.fit_edge(img, (119.5, 70), (119.5, 190), half_width=6, polarity=-1)  # normal n=(-1,0): the step is falling along n
    P, cov = ef.intersect(f1, f2)
    assert abs(P[0] - 119.5) < 0.4 and abs(P[1] - 59.5) < 0.4, P


def test_dark_line_centre():
    img = np.full((120, 200), 120.0)
    yy = np.arange(120)[:, None] + 0 * np.arange(200)[None, :]
    line_y = 60.3 + 0.1 * np.arange(200)[None, :]
    img -= 40 * np.exp(-0.5 * ((yy - line_y) / 1.3) ** 2)
    f = ef.fit_edge(img, (20, 62.3), (180, 78.3), half_width=6, line=-1)
    m = np.array(f["mid"])
    assert abs(m[1] - (60.3 + 0.1 * m[0])) < 0.15, m
