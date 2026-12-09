"""Seeded synthetic houses with exact geometry, and synthetic sensors that mimic the real data.

THESE ARE TEST INPUTS FOR AN ALGORITHM AGAINST AN ANSWER KEY. They are never measurements of a real roof and nothing printed from
them may be labelled Measured.

House: a main block (gable or hip) with 0 to 2 wings (a lower gable wing that ties in with valleys, like the office garage, or an
L/T wing), random size, pitch, eave height and orientation. The truth is the exact `wings` model (see wings.py).

Sensors (both from the exact model):
  * `dsm`  : 8 points per m2 at random positions, 0.10 m vertical noise, binned to 0.9144 m (3 ft) cells on a random grid offset,
             statistic mean or max, cell centres reported (like the county raster).
  * `ortho`: a 5 cm class aerial with an off-nadir lean (the surface at height h appears displaced h * L away from the nadir point,
             the orthophoto of a bare-earth model), a sun, shingle-like texture, shadows, lens blur and noise.
Both are in the same local metres (x east, y north); the ortho is shifted by a registration offset R the algorithm must find.
"""
import math

import numpy as np
from shapely.geometry import Polygon

from . import wings as WG
from . import edgefit as E

CELL = 0.9144


class House:
    def __init__(self, wings, theta, seed=None, meta=None):
        self.wings = wings
        self.theta = theta
        self.seed = seed
        self.meta = meta or {}

    def to_world(self, u, v):
        c, s = math.cos(self.theta), math.sin(self.theta)
        return c * np.asarray(u) - s * np.asarray(v), s * np.asarray(u) + c * np.asarray(v)

    def to_roof(self, x, y):
        c, s = math.cos(self.theta), math.sin(self.theta)
        return c * np.asarray(x) + s * np.asarray(y), -s * np.asarray(x) + c * np.asarray(y)

    def height_world(self, x, y):
        u, v = self.to_roof(x, y)
        z = WG.roof_height(self.wings, u, v)
        return np.where(np.isfinite(z), z, 0.0)


def random_house(seed, kind=None):
    """kind: None (random), 'gable', 'hip', 'office' (main gable plus a lower gable garage wing that ties in with valleys), 'L', 'T'."""
    rng = np.random.default_rng(seed)
    kind = kind or rng.choice(["gable", "hip", "office", "L", "T", "office"])
    he = float(rng.uniform(2.5, 3.5))
    tan_main = math.tan(math.radians(rng.uniform(14, 30)))
    L = float(rng.uniform(11, 20))
    Wd = float(rng.uniform(7.5, 11.5))
    hip = kind == "hip"
    main = WG.Wing(0, L, 0, Wd, he, tan_main, tan_main, axis="u", hip=hip)
    wings = [main]
    ridge_main = he + main.ta * Wd / 2
    if kind in ("office", "L", "T"):
        span = float(rng.uniform(5.5, 7.5)) if kind == "office" else float(rng.uniform(5.5, Wd * 0.8))
        tw = tan_main if kind != "office" else tan_main * float(rng.uniform(0.9, 1.0))
        tw = tan_main if kind != "office" else tw
        he_w = he if kind != "office" else he
        ridge_w = he_w + tw * span / 2
        if ridge_w >= ridge_main - 0.12:       # the wing's ridge must stay below the main ridge so it ties in with valleys
            span = max(4.5, 2 * (ridge_main - 0.25 - he_w) / tw)
            ridge_w = he_w + tw * span / 2
        run_out = float(rng.uniform(5.0, 9.0))
        if L < span + 5.0:
            L = span + 5.0 + float(rng.uniform(0, 3))
            main.u1 = L
        if kind == "office":
            u0 = float(rng.uniform(L * 0.3, L - span - 0.5))
        elif kind == "L":
            u0 = L - span
        else:
            u0 = float(rng.uniform(1.0, L - span - 1.0))
        # the wing runs out of the south side (v < 0) and into the block up to the main ridge line (hidden under the main roof)
        wings.append(WG.Wing(u0, u0 + span, -run_out, Wd / 2, he_w, tw, axis="v", hip=False))
        if kind == "T" and rng.random() < 0.5 and L > 15:
            span2 = float(rng.uniform(5.0, 6.5))
            u1 = float(rng.uniform(0.5, L - span2 - 0.5))
            if u1 + span2 < u0 - 0.5 or u1 > u0 + span + 0.5:
                wings.append(WG.Wing(u1, u1 + span2, Wd / 2, Wd + float(rng.uniform(3.0, 5.0)), he, tw * 0.95, axis="v", hip=False))
                # this north wing's far end is a gable (rakes) and it ties in with the main roof's north slope
    # centre the outline on the origin so it sits in the middle of the sensor windows
    b = WG.outline(wings).bounds
    cu, cv = 0.5 * (b[0] + b[2]), 0.5 * (b[1] + b[3])
    for w in wings:
        w.u0 -= cu
        w.u1 -= cu
        w.v0 -= cv
        w.v1 -= cv
    hidden = []
    for iw, w in enumerate(wings):
        if iw == 0:
            continue
        # the end of a wing that runs under the main roof cannot be seen: v1 of a southern wing, v0 of a northern one
        hidden.append((iw, 3 if w.v0 < wings[0].v0 else 2))
    house = House(wings, float(rng.uniform(0, math.pi)), seed=seed, meta={"kind": str(kind), "he": he, "hidden": hidden})
    return house


# ------------------------------------------------------------------ DSM

def make_dsm(house, seed, half=17.0, density=13.0, sigma=0.035, stat="mean", offset=None):
    """Synthetic 3-ft DSM from the exact roof. Defaults follow the Missoula 2019 project report (13 first returns per m2, RMSEz 0.035 m).
    stat: "mean" (mean of the points in a cell), "max" (highest hit per cell, the product's name) or "tin" (a TIN through all points
    sampled at the cell centre, the other reading of 'a surface expression of all points'). Grid offset: uniform in one cell from
    numpy default_rng(seed). Returns cell centres X, Y (world metres) and Z above ground (NaN where a cell has no point)."""
    rng = np.random.default_rng(seed)
    n = int(density * (2 * half) ** 2)
    x = rng.uniform(-half, half, n)
    y = rng.uniform(-half, half, n)
    z = house.height_world(x, y) + rng.normal(0, sigma, n)
    off = np.array(offset) if offset is not None else rng.uniform(0, CELL, 2)
    ix = np.floor((x - off[0]) / CELL).astype(int)
    iy = np.floor((y - off[1]) / CELL).astype(int)
    mx, my = ix.min(), iy.min()
    ix -= mx
    iy -= my
    nx, ny = ix.max() + 1, iy.max() + 1
    gx0 = off[0] + mx * CELL
    gy0 = off[1] + my * CELL
    X = gx0 + (np.arange(nx) + 0.5) * CELL
    Y = gy0 + (np.arange(ny) + 0.5) * CELL
    XX, YY = np.meshgrid(X, Y)
    if stat == "max":
        g = np.full((ny, nx), -np.inf)
        np.maximum.at(g, (iy, ix), z)
        g[~np.isfinite(g)] = np.nan
    elif stat == "tin":
        from scipy.interpolate import LinearNDInterpolator
        g = LinearNDInterpolator(np.column_stack([x, y]), z)(XX, YY)
    else:
        sm = np.zeros((ny, nx))
        ct = np.zeros((ny, nx))
        np.add.at(sm, (iy, ix), z)
        np.add.at(ct, (iy, ix), 1)
        g = np.where(ct > 0, sm / np.maximum(ct, 1), np.nan)
    return {"X": XX, "Y": YY, "Z": g, "cell": CELL, "stat": stat, "sigma": sigma, "offset": [float(v) for v in off]}


# ------------------------------------------------------------------ ortho

def _triangles(house, wall_inset=0.35):
    """All surface triangles in world metres: roof facets, walls under the roof edge (inset), ground. Each: (3,3) array of points."""
    tris = []
    tag = []
    F = WG.facets(house.wings)
    c, s = math.cos(house.theta), math.sin(house.theta)

    def w3(u, v, z):
        return np.array([c * u - s * v, s * u + c * v, z])

    for f in F:
        poly = f["poly"]
        polys = [poly] if poly.geom_type == "Polygon" else list(poly.geoms)
        for pg in polys:
            ring = list(pg.exterior.coords)[:-1]
            pts = [w3(u, v, WG._z(f["abc"], (u, v))) for u, v in ring]
            for i in range(1, len(pts) - 1):           # fan triangulation (facets are convex or near)
                tris.append(np.array([pts[0], pts[i], pts[i + 1]]))
                tag.append("roof")
    outline = WG.outline(house.wings)
    inner = outline.buffer(-wall_inset)
    # walls: vertical quads from the roof edge (at height z of the facet there) down to the ground, at the inset outline
    if not inner.is_empty:
        geoms = [inner] if inner.geom_type == "Polygon" else list(inner.geoms)
        for g in geoms:
            ring = list(g.exterior.coords)
            for a, b in zip(ring[:-1], ring[1:]):
                za = float(WG.roof_height(house.wings, np.array(a[0]), np.array(a[1])))
                zb = float(WG.roof_height(house.wings, np.array(b[0]), np.array(b[1])))
                za = za if np.isfinite(za) else house.meta.get('he', 2.8)
                zb = zb if np.isfinite(zb) else house.meta.get('he', 2.8)
                A0, B0 = w3(a[0], a[1], 0.0), w3(b[0], b[1], 0.0)
                A1, B1 = w3(a[0], a[1], za), w3(b[0], b[1], zb)
                tris.append(np.array([A0, B0, B1]))
                tris.append(np.array([A0, B1, A1]))
                tag += ["wall", "wall"]
    return tris, tag


def render_ortho(house, seed, half=17.0, mpp=0.05107, tilt_deg=None, lean_dir_deg=None, sun_az=213.0, sun_el=49.0, blur=1.4, noise=2.5,
                 reg_offset=None, ground_shift_max=0.5, cam_h=None):
    """Returns dict(img (H,W) float 0..255, mPerPx, x0, y0 (x = x0 + (col+.5) m, y = y0 - (row+.5) m), L (lean vector, m per m), R (registration offset))."""
    rng = np.random.default_rng(seed)
    tilt = math.radians(tilt_deg if tilt_deg is not None else rng.uniform(7, 20))
    az = math.radians(lean_dir_deg if lean_dir_deg is not None else rng.uniform(0, 360))
    L = math.tan(tilt) * np.array([math.cos(az), math.sin(az)])        # displacement per metre of height, world x east y north
    R = np.array(reg_offset) if reg_offset is not None else rng.uniform(-ground_shift_max, ground_shift_max, 2)
    nrow = ncol = int(round(2 * half / mpp))
    x0, y0 = -half, half
    tris, tags = _triangles(house)
    # perspective: camera far above the nadir point N (ground), N = -L * H
    Hc = float(cam_h if cam_h is not None else rng.uniform(700, 1200))
    Npt = -L * Hc
    img_z = np.full((nrow, ncol), -np.inf)
    P3 = np.zeros((nrow, ncol, 3))
    kind = np.zeros((nrow, ncol), np.int8)       # 0 ground, 1 roof, 2 wall
    nrm = np.zeros((nrow, ncol, 3))
    cols_x = x0 + (np.arange(ncol) + 0.5) * mpp
    rows_y = y0 - (np.arange(nrow) + 0.5) * mpp

    def project(P):
        w = 1.0 - P[:, 2] / Hc
        return Npt[None, :] + (P[:, :2] - Npt[None, :]) / w[:, None], w

    # ground first: a big quad as two triangles
    gq = np.array([[-half * 3, -half * 3, 0], [half * 3, -half * 3, 0], [half * 3, half * 3, 0], [-half * 3, half * 3, 0]], float)
    tris = [gq[[0, 1, 2]], gq[[0, 2, 3]]] + tris
    tags = ["ground", "ground"] + tags
    for T, tg in zip(tris, tags):
        Xp, w = project(T)
        # to pixel (continuous, pixel centres at +.5): col = (x - x0)/mpp, row = (y0 - y)/mpp
        px = (Xp[:, 0] - x0) / mpp
        py = (y0 - Xp[:, 1]) / mpp
        c0, c1 = int(max(0, math.floor(px.min()))), int(min(ncol - 1, math.ceil(px.max())))
        r0, r1 = int(max(0, math.floor(py.min()))), int(min(nrow - 1, math.ceil(py.max())))
        if c1 < c0 or r1 < r0:
            continue
        gx, gy = np.meshgrid(np.arange(c0, c1 + 1) + 0.5, np.arange(r0, r1 + 1) + 0.5)
        d = (py[1] - py[2]) * (px[0] - px[2]) + (px[2] - px[1]) * (py[0] - py[2])
        if abs(d) < 1e-9:
            continue
        l0 = ((py[1] - py[2]) * (gx - px[2]) + (px[2] - px[1]) * (gy - py[2])) / d
        l1 = ((py[2] - py[0]) * (gx - px[2]) + (px[0] - px[2]) * (gy - py[2])) / d
        l2 = 1 - l0 - l1
        inside = (l0 >= -1e-9) & (l1 >= -1e-9) & (l2 >= -1e-9)
        if not inside.any():
            continue
        mu = np.stack([l0 / w[0], l1 / w[1], l2 / w[2]], axis=-1)
        mu /= mu.sum(-1, keepdims=True)
        pts = mu @ T                      # (h, w, 3)
        z = pts[..., 2]
        sub = img_z[r0:r1 + 1, c0:c1 + 1]
        better = inside & (z > sub + 1e-9)
        if not better.any():
            continue
        sub[better] = z[better]
        P3[r0:r1 + 1, c0:c1 + 1][better] = pts[better]
        kind[r0:r1 + 1, c0:c1 + 1][better] = {"ground": 0, "roof": 1, "wall": 2}[tg]
        n = np.cross(T[1] - T[0], T[2] - T[0])
        n /= np.linalg.norm(n) + 1e-12
        if n[2] < 0 and tg != "wall":
            n = -n
        nrm[r0:r1 + 1, c0:c1 + 1][better] = n
    # sun
    saz, sel = math.radians(sun_az), math.radians(sun_el)
    sun = np.array([math.sin(saz) * math.cos(sel), math.cos(saz) * math.cos(sel), math.sin(sel)])     # toward the sun (az from north, clockwise)
    # shadow map: orthographic along the sun
    e1 = np.cross(sun, [0, 0, 1.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(sun, e1)
    smp = 0.05
    smap = {}
    allpts = np.concatenate([T for T in tris[2:]], axis=0) if len(tris) > 2 else np.zeros((1, 3))
    a_min, a_max = (allpts @ e1).min() - 1, (allpts @ e1).max() + 1
    b_min, b_max = (allpts @ e2).min() - 1, (allpts @ e2).max() + 1
    sw, sh = int((a_max - a_min) / smp) + 2, int((b_max - b_min) / smp) + 2
    depth = np.full((sh, sw), -np.inf)
    for T in tris[2:]:
        A = ((T @ e1) - a_min) / smp
        B = ((T @ e2) - b_min) / smp
        D = T @ sun
        c0, c1 = int(max(0, math.floor(A.min()))), int(min(sw - 1, math.ceil(A.max())))
        r0, r1 = int(max(0, math.floor(B.min()))), int(min(sh - 1, math.ceil(B.max())))
        gx, gy = np.meshgrid(np.arange(c0, c1 + 1) + 0.5, np.arange(r0, r1 + 1) + 0.5)
        d = (B[1] - B[2]) * (A[0] - A[2]) + (A[2] - A[1]) * (B[0] - B[2])
        if abs(d) < 1e-9:
            continue
        l0 = ((B[1] - B[2]) * (gx - A[2]) + (A[2] - A[1]) * (gy - B[2])) / d
        l1 = ((B[2] - B[0]) * (gx - A[2]) + (A[0] - A[2]) * (gy - B[2])) / d
        l2 = 1 - l0 - l1
        ins = (l0 >= -1e-9) & (l1 >= -1e-9) & (l2 >= -1e-9)
        dd = l0 * D[0] + l1 * D[1] + l2 * D[2]
        sub = depth[r0:r1 + 1, c0:c1 + 1]
        upd = ins & (dd > sub)
        sub[upd] = dd[upd]
    valid = np.isfinite(img_z)
    Pa = (P3 @ e1 - a_min) / smp
    Pb = (P3 @ e2 - b_min) / smp
    ia = np.clip(Pa.astype(int), 0, sw - 1)
    ib = np.clip(Pb.astype(int), 0, sh - 1)
    dpt = P3 @ sun
    lit = dpt >= depth[ib, ia] - 0.08
    # texture and albedo
    X, Y = P3[..., 0], P3[..., 1]
    rr = np.random.default_rng(seed + 7)
    tex_n = rng.normal(0, 1, (nrow // 2 + 1, ncol // 2 + 1))
    tex_f = np.kron(tex_n, np.ones((2, 2)))[:nrow, :ncol]
    tex_c = E.gauss_blur(rng.normal(0, 1, (nrow, ncol)), 14)
    tex_c = tex_c / (tex_c.std() + 1e-9)
    # shingle courses along the roof axis (rows of tabs)
    u, v = house.to_roof(X, Y)
    cour = np.sin(2 * math.pi * (u * 0 + v) / 0.145) * 0.5 + 0.5
    tab = (np.floor(u / 0.30) * 0.7 + np.floor(v / 0.145) * 1.3)
    tabj = ((np.sin(tab * 12.9898) * 43758.5453) % 1.0) - 0.5
    roof_alb = rr.uniform(0.14, 0.34) * (1 + 0.06 * tex_f + 0.10 * tabj + 0.04 * (cour - 0.5))
    wall_alb = rr.uniform(0.35, 0.6)
    gr_alb = rr.uniform(0.22, 0.38) * (1 + 0.08 * tex_f + 0.18 * tex_c)
    alb = np.where(kind == 1, roof_alb, np.where(kind == 2, wall_alb, gr_alb))
    cosi = np.clip(nrm @ sun, 0, 1)
    sun_i = 1.0
    amb = 0.32
    shade = amb + sun_i * cosi * lit
    img = 255.0 * alb * shade * 1.5
    img = np.clip(img, 0, 255)
    img = E.gauss_blur(img, blur) + rng.normal(0, noise, img.shape)
    return {"img": np.clip(img, 0, 255), "mPerPx": mpp, "x0": x0 + R[0], "y0": y0 + R[1], "L": L, "R": R, "kappa": 1.0 / Hc, "kind": kind, "sun": [sun_az, sun_el], "blur": blur,
            "tilt_deg": math.degrees(tilt), "_R_note": "x0, y0 already include R: the image frame is the world frame shifted by R"}
