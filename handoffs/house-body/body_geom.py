"""body_geom.py - pure numpy/shapely geometry for build_body.py (no bpy): meshes, the roof and terrain models.

Frame: x true east, y true north, z up, z = 0 at the lidar ground under the house (the roof.json frame).
"""
from __future__ import annotations

import math

import numpy as np
import shapely
from shapely.geometry import MultiPolygon, Point, Polygon, box as sbox
from shapely.ops import unary_union

EPS = 1e-9


# ----------------------------------------------------------------------------------------------------------- meshes
class Mesh:
    """Triangles and quads in one list. Faces are CCW seen from outside."""

    def __init__(self):
        self.v: list[tuple[float, float, float]] = []
        self.f: list[tuple[int, ...]] = []

    def vert(self, p):
        self.v.append((float(p[0]), float(p[1]), float(p[2])))
        return len(self.v) - 1

    def face(self, pts):
        ids = [self.vert(p) for p in pts]
        self.f.append(tuple(ids))

    def quad(self, a, b, c, d):
        self.face([a, b, c, d])

    def tri(self, a, b, c):
        self.face([a, b, c])

    def extend(self, other: "Mesh"):
        o = len(self.v)
        self.v.extend(other.v)
        self.f.extend(tuple(i + o for i in f) for f in other.f)
        return self

    def arrays(self):
        return np.array(self.v, float).reshape(-1, 3), self.f

    def triangles(self):
        t = []
        for f in self.f:
            for k in range(1, len(f) - 1):
                t.append((f[0], f[k], f[k + 1]))
        return np.array(t, int).reshape(-1, 3)

    def bounds(self):
        a = np.array(self.v, float)
        return a.min(0), a.max(0)

    def area(self):
        a = np.array(self.v, float)
        t = self.triangles()
        if not len(t):
            return 0.0
        c = np.cross(a[t[:, 1]] - a[t[:, 0]], a[t[:, 2]] - a[t[:, 0]])
        return float(np.linalg.norm(c, axis=1).sum() / 2)

    def empty(self):
        return not self.f


class Frame:
    """Wall frame: origin (x, y), unit tangent t (along the wall, CCW around the house), outward normal n = t rotated -90 deg.
    (s, d, z) -> (x, y, z): s along t, d along n (outward positive), z up."""

    def __init__(self, origin, t):
        self.o = np.array(origin[:2], float)
        t = np.array(t[:2], float)
        self.t = t / np.linalg.norm(t)
        self.n = np.array([self.t[1], -self.t[0]])

    def pt(self, s, d, z):
        p = self.o + self.t * s + self.n * d
        return (p[0], p[1], z)


def fbox(fr: Frame, s0, s1, d0, d1, z0, z1, m: Mesh | None = None):
    """Closed box in a wall frame (s along, d outward, z up). Faces face outward."""
    m = m if m is not None else Mesh()
    P = lambda s, d, z: fr.pt(s, d, z)
    # a frame (t, n, up) is left-handed (n = t rotated -90 deg), so build the faces for that handedness
    c = {(i, j, k): P((s0, s1)[i], (d0, d1)[j], (z0, z1)[k]) for i in (0, 1) for j in (0, 1) for k in (0, 1)}
    faces = [((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)),     # bottom
             ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)),     # top
             ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)),     # d0 side
             ((0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)),     # d1 side
             ((0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)),     # s0 side
             ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))]     # s1 side
    for f in faces:
        m.quad(*[c[k] for k in f])
    _fix_box_winding(m, 6)
    return m


def _fix_box_winding(m: Mesh, nfaces: int):
    """Make the last nfaces faces of a closed box point outward (checks the signed volume)."""
    fs = m.f[-nfaces:]
    pts = np.array(m.v, float)
    cen = np.mean([pts[i] for f in fs for i in f], axis=0)
    vol = 0.0
    for f in fs:
        p = pts[list(f)]
        n = np.cross(p[1] - p[0], p[2] - p[0])
        vol += float(np.dot(n, p.mean(0) - cen))
    if vol < 0:
        m.f[-nfaces:] = [tuple(reversed(f)) for f in fs]


def zbox(cx, cy, sx, sy, z0, z1, yaw=0.0, m: Mesh | None = None):
    """Closed box centred at (cx, cy), size sx (along the yaw direction) x sy, from z0 to z1."""
    m = m if m is not None else Mesh()
    c, s = math.cos(yaw), math.sin(yaw)
    pts = []
    for dx, dy in ((-sx / 2, -sy / 2), (sx / 2, -sy / 2), (sx / 2, sy / 2), (-sx / 2, sy / 2)):
        pts.append((cx + dx * c - dy * s, cy + dx * s + dy * c))
    return prism(pts, z0, z1, m)


def prism(poly_xy, z0, z1, m: Mesh | None = None, cap_bottom=True):
    """Extrude a convex-or-simple polygon (list of (x, y), any winding) between z0 and z1. Triangulated caps."""
    m = m if m is not None else Mesh()
    P = Polygon(poly_xy)
    if P.area < 0:  # never (shapely area is unsigned) - keep for clarity
        pass
    pts = list(poly_xy)
    if _signed_area(pts) < 0:
        pts = pts[::-1]
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        m.quad((a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1))
    for tri in _triangulate_poly(pts):
        m.tri(*[(p[0], p[1], z1) for p in tri])
        if cap_bottom:
            m.tri(*[(p[0], p[1], z0) for p in reversed(tri)])
    return m


def _signed_area(pts):
    a = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        a += x0 * y1 - x1 * y0
    return a / 2


def _triangulate_poly(pts):
    P = Polygon(pts)
    if not P.is_valid:
        P = P.buffer(0)
    out = []
    t = shapely.constrained_delaunay_triangles(P)
    for g in t.geoms:
        c = list(g.exterior.coords)[:3]
        if _signed_area(c) < 0:
            c = c[::-1]
        out.append(c)
    return out


def triangulate_with_holes(poly: Polygon):
    """CCW triangles (list of 3 (x, y)) of a polygon with holes."""
    out = []
    t = shapely.constrained_delaunay_triangles(poly)
    for g in t.geoms:
        c = list(g.exterior.coords)[:3]
        if _signed_area(c) < 0:
            c = c[::-1]
        out.append(c)
    return out


def strip(m: Mesh, A, B):
    """Quads between two polylines A, B (same length); winding: A then B ahead -> normal = (A[i+1]-A[i]) x (B[i]-A[i])."""
    for i in range(len(A) - 1):
        m.quad(A[i], A[i + 1], B[i + 1], B[i])
    return m


def rdp(s, z, tol):
    """Ramer-Douglas-Peucker on a (s, z) polyline; returns kept indices."""
    s = np.asarray(s, float)
    z = np.asarray(z, float)
    keep = np.zeros(len(s), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(s) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        a = np.array([s[i], z[i]])
        b = np.array([s[j], z[j]])
        ab = b - a
        d = np.abs(ab[0] * (z[i + 1:j] - a[1]) - ab[1] * (s[i + 1:j] - a[0])) / max(np.linalg.norm(ab), EPS)
        k = int(np.argmax(d))
        if d[k] > tol:
            keep[i + 1 + k] = True
            stack.append((i, i + 1 + k))
            stack.append((i + 1 + k, j))
    return np.nonzero(keep)[0]


# ------------------------------------------------------------------------------------------------------------- roof
class Roof:
    """The roof planes (a surface, zero thickness). z(x, y) from the plane that contains the point (nearest plane if none)."""

    def __init__(self, planes, sigma=0.12):
        self.planes = planes
        self.sigma = sigma
        self.eq = []
        self.poly = []
        for p in planes:
            P = np.array(p["polygon"], float)
            A = np.c_[P[:, 0], P[:, 1], np.ones(len(P))]
            coef, *_ = np.linalg.lstsq(A, P[:, 2], rcond=None)
            self.eq.append(coef)       # z = a x + b y + c
            self.poly.append(Polygon(P[:, :2]).buffer(0))
        self.union = unary_union(self.poly)
        self.tags = [p.get("tag") for p in planes]

    def plane_index(self, x, y):
        """Index of the plane that holds the roof surface at (x, y): the highest of the planes whose polygon contains the point
        (a cross gable); the nearest polygon's plane when the point is outside every polygon."""
        pt = Point(x, y)
        best, bd = None, 1e18
        inside = []
        for i, pg in enumerate(self.poly):
            d = pg.distance(pt)
            if d <= 1e-6:
                inside.append(i)
            elif d < bd:
                best, bd = i, d
        if inside:
            if len(inside) == 1:
                return inside[0]
            return max(inside, key=lambda i: self.eq[i][0] * x + self.eq[i][1] * y + self.eq[i][2])
        return best

    def z(self, x, y):
        i = self.plane_index(x, y)
        a, b, c = self.eq[i]
        return float(a * x + b * y + c)

    def zs(self, pts):
        return np.array([self.z(x, y) for x, y in pts])

    def triangles(self):
        """Triangles (3x3) of the roof surface, from each polygon (CDT)."""
        out = []
        for p, pg in zip(self.planes, self.poly):
            a, b, c = self.eq[self.planes.index(p)]
            for g in shapely.constrained_delaunay_triangles(pg).geoms:
                tri = [(x, y, a * x + b * y + c) for x, y in list(g.exterior.coords)[:3]]
                out.append(tri)
        return np.array(out, float)

    def area_plan(self):
        return self.union.area


class RoofMeshRef:
    """An independent roof surface made of triangles (e.g. read back from roof.glb): z(x, y) by vertical ray cast."""

    def __init__(self, tris):
        self.t = np.asarray(tris, float).reshape(-1, 3, 3)

    def z(self, x, y):
        t = self.t
        a, b, c = t[:, 0, :2], t[:, 1, :2], t[:, 2, :2]
        p = np.array([x, y])
        d = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
        ok = np.abs(d) > 1e-12
        w1 = np.where(ok, ((b[:, 1] - c[:, 1]) * (p[0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (p[1] - c[:, 1])) / np.where(ok, d, 1), -1)
        w2 = np.where(ok, ((c[:, 1] - a[:, 1]) * (p[0] - c[:, 0]) + (a[:, 0] - c[:, 0]) * (p[1] - c[:, 1])) / np.where(ok, d, 1), -1)
        w3 = 1 - w1 - w2
        hit = ok & (w1 >= -1e-7) & (w2 >= -1e-7) & (w3 >= -1e-7)
        if not hit.any():
            return None
        z = w1 * t[:, 0, 2] + w2 * t[:, 1, 2] + w3 * t[:, 2, 2]
        return float(z[hit].max())


# --------------------------------------------------------------------------------------------------------- terrain
class Terrain:
    """The 3-ft lidar bare-earth cells (rotated grid) with bilinear interpolation between cell centres."""

    def __init__(self, site, key="dtm"):
        self.o = np.array(site["origin_xy"], float)
        self.ec = np.array(site["e_col"], float)
        self.er = np.array(site["e_row"], float)
        self.nx, self.ny = site["nx"], site["ny"]
        self.cell = site["cell_m"]
        self.M = np.array([[self.ec[0], self.er[0]], [self.ec[1], self.er[1]]])
        self.Minv = np.linalg.inv(self.M)
        a = np.array([[np.nan if v is None else v for v in row] for row in site[key]], float)
        self.z_grid = a

    def cell_xy(self):
        r, c = np.meshgrid(np.arange(self.ny), np.arange(self.nx), indexing="ij")
        x = self.o[0] + c * self.ec[0] + r * self.er[0]
        y = self.o[1] + c * self.ec[1] + r * self.er[1]
        return x, y

    def z(self, x, y):
        col, row = self.Minv @ (np.array([x, y]) - self.o)
        col = min(max(col, 0.0), self.nx - 1.000001)
        row = min(max(row, 0.0), self.ny - 1.000001)
        c0, r0 = int(math.floor(col)), int(math.floor(row))
        fc, fr = col - c0, row - r0
        g = self.z_grid
        v = (g[r0, c0] * (1 - fc) * (1 - fr) + g[r0, c0 + 1] * fc * (1 - fr) + g[r0 + 1, c0] * (1 - fc) * fr + g[r0 + 1, c0 + 1] * fc * fr)
        return float(v)

    def nearest(self, x, y):
        col, row = self.Minv @ (np.array([x, y]) - self.o)
        c, r = int(round(col)), int(round(row))
        if 0 <= c < self.nx and 0 <= r < self.ny:
            return float(self.z_grid[r, c])
        return None

    def refilled(self, mask_poly, k=8, power=2.0):
        """Copy with every cell whose centre lies inside mask_poly (shapely) re-estimated from the cells outside it (inverse-distance
        weights, k nearest). The state bare-earth model interpolates straight across buildings, so the cells at and under a footprint are
        not ground measurements."""
        import copy
        x, y = self.cell_xy()
        inside = np.zeros_like(self.z_grid, bool)
        for r in range(self.ny):
            for c in range(self.nx):
                inside[r, c] = mask_poly.contains(Point(x[r, c], y[r, c]))
        vx, vy, vz = x[~inside & ~np.isnan(self.z_grid)], y[~inside & ~np.isnan(self.z_grid)], self.z_grid[~inside & ~np.isnan(self.z_grid)]
        out = copy.copy(self)
        out.z_grid = self.z_grid.copy()
        for r, c in zip(*np.nonzero(inside)):
            d = np.hypot(vx - x[r, c], vy - y[r, c])
            idx = np.argsort(d)[:k]
            wgt = 1.0 / np.maximum(d[idx], 0.05) ** power
            out.z_grid[r, c] = float((wgt * vz[idx]).sum() / wgt.sum())
        out.refilled_cells = int(inside.sum())
        out.refilled_mask = inside
        return out

    def mesh(self, bounds, step=2):
        """A ground patch mesh of the cells whose centres lie in bounds (x0, y0, x1, y1) - for the preview only."""
        x, y = self.cell_xy()
        m = Mesh()
        x0, y0, x1, y1 = bounds
        ok = (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
        for r in range(0, self.ny - 1):
            for c in range(0, self.nx - 1):
                if ok[r, c] and ok[r + 1, c + 1]:
                    A = (x[r, c], y[r, c], self.z_grid[r, c])
                    B = (x[r, c + 1], y[r, c + 1], self.z_grid[r, c + 1])
                    C = (x[r + 1, c + 1], y[r + 1, c + 1], self.z_grid[r + 1, c + 1])
                    D = (x[r + 1, c], y[r + 1, c], self.z_grid[r + 1, c])
                    m.quad(A, D, C, B)      # row increases southward: CCW from above is A, D, C, B
        return m


def _orient_to(m: "Mesh", pts, hint):
    """Return pts ordered so the face normal points along hint."""
    p = np.array(pts, float)
    n = np.cross(p[1] - p[0], p[2] - p[0])
    if len(p) > 3:
        n = n + np.cross(p[2] - p[0], p[3] - p[0])
    return pts if float(np.dot(n, hint)) >= 0 else list(reversed(pts))


def quad_hint(m: "Mesh", pts, hint):
    m.face(_orient_to(m, pts, hint))


def bar(p0, p1, w, h, ref=(0, 0, 1), m: "Mesh | None" = None):
    """Closed square-section bar from p0 to p1 (section w x h, w across e1, h across e2)."""
    m = m if m is not None else Mesh()
    p0, p1 = np.array(p0, float), np.array(p1, float)
    a = p1 - p0
    a /= np.linalg.norm(a)
    ref = np.array(ref, float)
    if abs(float(a @ ref)) > 0.98:
        ref = np.array([1.0, 0, 0])
    e1 = np.cross(a, ref); e1 /= np.linalg.norm(e1)
    e2 = np.cross(a, e1)
    c = []
    for P in (p0, p1):
        c.append([P + e1 * sx * w / 2 + e2 * sy * h / 2 for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    n0 = len(m.f)
    m.face(c[0][::-1]); m.face(c[1])
    for i in range(4):
        m.quad(c[0][i], c[0][(i + 1) % 4], c[1][(i + 1) % 4], c[1][i])
    _fix_box_winding(m, 6)
    return m


def fextrude(fr: "Frame", poly_sz, d0, d1, m: "Mesh | None" = None):
    """Convex polygon given in wall (s, z) coordinates, extruded between d0 and d1 (outward) - a closed solid."""
    m = m if m is not None else Mesh()
    P = [fr.pt(s, d0, z) for s, z in poly_sz]
    Q = [fr.pt(s, d1, z) for s, z in poly_sz]
    n = len(P)
    m.face(P[::-1]); m.face(Q)
    for i in range(n):
        m.quad(P[i], P[(i + 1) % n], Q[(i + 1) % n], Q[i])
    _fix_box_winding(m, n + 2)
    return m
