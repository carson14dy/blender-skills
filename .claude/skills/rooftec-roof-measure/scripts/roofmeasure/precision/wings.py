"""A roof as a union of wings, with exact planes, facets and lines (the answer-key geometry and the fitted-model geometry use
this same code, so a measured model and its truth have the same line names).

Frame: roof axes (u, v), metres, z up (heights above the ground at the eaves' datum). A wing is a rectangle [u0,u1] x [v0,v1]
(the roof outline of that wing, overhang included) with a ridge along its long axis `axis`:
  - eave height `he` on both long sides, slopes tan = ta (from the v0 side or u0 side) and tb (from the other side);
  - gable ends (rakes) or hip ends (`hip`: end slope `te`).
The roof is the upper envelope (max) of the wings' roofs. Within a wing two planes meet in a ridge (gable) or hip; between wings
two planes meet in a valley. A boundary where the height jumps (a lower roof against a higher wall) is a wall line.

`lines(wings)` returns every line with an id, a type (ridge, hip, valley, eave, rake, wall), 3D end points and 3D length. Ids are
built from the plane names (`W0.A`, `W0.B`, `W0.E0`, `W0.E1` are wing 0's two long-side planes and two end planes), so a line has
the same id in the true and in the fitted model as long as both have the same wings and the same topology.
"""
import math

import numpy as np
from shapely.geometry import LineString, MultiLineString, Polygon, box
from shapely.ops import unary_union

TOL = 1e-7


class Wing:
    def __init__(self, u0, u1, v0, v1, he, ta, tb=None, axis=None, hip=False, te=None, name=None):
        self.u0, self.u1, self.v0, self.v1 = float(u0), float(u1), float(v0), float(v1)
        self.he, self.ta = float(he), float(ta)
        self.tb = float(ta if tb is None else tb)
        self.axis = axis or ("u" if (u1 - u0) >= (v1 - v0) else "v")
        self.hip = bool(hip)
        self.te = float((self.ta + self.tb) / 2 if te is None else te)
        self.name = name

    def params(self):
        """Fitted parameters: rectangle, eave height and ONE slope (both long-side slopes and the hip ends share it)."""
        return [self.u0, self.u1, self.v0, self.v1, self.he, self.ta]

    @staticmethod
    def from_params(p, axis, hip, name):
        return Wing(p[0], p[1], p[2], p[3], p[4], p[5], p[5], axis=axis, hip=hip, te=p[5], name=name)

    def rect(self):
        return box(self.u0, self.v0, self.u1, self.v1)

    def planes(self):
        """List of (name suffix, (a, b, c)) with z = a u + b v + c, for the planes whose minimum is the roof of this wing."""
        out = []
        if self.axis == "u":      # ridge along u; long-side planes slope in v
            out.append(("A", (0.0, self.ta, self.he - self.ta * self.v0)))
            out.append(("B", (0.0, -self.tb, self.he + self.tb * self.v1)))
            if self.hip:
                out.append(("E0", (self.te, 0.0, self.he - self.te * self.u0)))
                out.append(("E1", (-self.te, 0.0, self.he + self.te * self.u1)))
        else:                     # ridge along v; long-side planes slope in u
            out.append(("A", (self.ta, 0.0, self.he - self.ta * self.u0)))
            out.append(("B", (-self.tb, 0.0, self.he + self.tb * self.u1)))
            if self.hip:
                out.append(("E0", (0.0, self.te, self.he - self.te * self.v0)))
                out.append(("E1", (0.0, -self.te, self.he + self.te * self.v1)))
        return out

    def height(self, u, v):
        z = np.full(np.shape(u), np.inf)
        for _, (a, b, c) in self.planes():
            z = np.minimum(z, a * u + b * v + c)
        inside = (u >= self.u0) & (u <= self.u1) & (v >= self.v0) & (v <= self.v1)
        return np.where(inside, z, -np.inf)


def roof_height(wings, u, v):
    z = np.full(np.shape(u), -np.inf)
    for w in wings:
        z = np.maximum(z, w.height(u, v))
    return z


def _halfplane(a, b, c, big=1e4):
    """Polygon of {a u + b v + c <= 0} (clipped to a big square). a, b not both 0."""
    n = np.array([a, b], float)
    nn = np.hypot(*n)
    n /= nn
    p0 = -c / nn * n                         # a point on the line
    t = np.array([-n[1], n[0]])
    pts = [p0 - big * t, p0 + big * t, p0 + big * t - big * n, p0 - big * t - big * n]
    return Polygon(pts)


def _diff_plane(f, g):
    """(a, b, c) of plane_g - plane_f."""
    return tuple(np.array(g) - np.array(f))


def facets(wings):
    """Visible facets: list of dict(name, wing, abc, poly). Each wing's planes are first cut to their own convex region (where that
    plane is the minimum of the wing's planes), then cut by every other wing's higher roof."""
    own = []
    for iw, w in enumerate(wings):
        pls = w.planes()
        for k, (nm, abc) in enumerate(pls):
            poly = w.rect()
            for j, (nm2, abc2) in enumerate(pls):
                if j == k:
                    continue
                d = _diff_plane(abc2, abc)        # plane_k - plane_j <= 0 where k is below j  -> k is the min
                a, b, c = d
                if abs(a) < 1e-12 and abs(b) < 1e-12:
                    if c > TOL:
                        poly = Polygon()
                    continue
                poly = poly.intersection(_halfplane(a, b, c))
                if poly.is_empty:
                    break
            if not poly.is_empty and poly.area > 1e-9:
                own.append({"name": "W%d.%s" % (iw, nm), "wing": iw, "abc": abc, "poly": poly})
    out = []
    for f in own:
        poly = f["poly"]
        for g in own:
            if g["wing"] == f["wing"]:
                continue
            a, b, c = _diff_plane(f["abc"], g["abc"])      # g - f > 0 where g is above f
            if abs(a) < 1e-12 and abs(b) < 1e-12:
                # parallel: g above f everywhere or below
                if c > 1e-9:
                    poly = poly.difference(g["poly"])
                continue
            region = g["poly"].intersection(_halfplane(-a, -b, -c))
            if not region.is_empty:
                poly = poly.difference(region)
            if poly.is_empty:
                break
        if not poly.is_empty and poly.area > 1e-9:
            import shapely
            out.append({"name": f["name"], "wing": f["wing"], "abc": f["abc"], "poly": shapely.set_precision(poly, 1e-7)})
    return out


def _z(abc, p):
    return abc[0] * p[0] + abc[1] * p[1] + abc[2]


def _pieces(geom):
    if geom.is_empty:
        return []
    if isinstance(geom, LineString):
        return [geom]
    if isinstance(geom, MultiLineString):
        return list(geom.geoms)
    if hasattr(geom, "geoms"):
        out = []
        for g in geom.geoms:
            out += _pieces(g)
        return out
    return []


def _merge_collinear(pieces):
    """Join consecutive collinear LineStrings into straight segments (a 2-point line each)."""
    segs = []
    for p in pieces:
        cs = list(p.coords)
        for a, b in zip(cs[:-1], cs[1:]):
            if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-9:
                segs.append((np.array(a), np.array(b)))
    changed = True
    while changed:
        changed = False
        for i in range(len(segs)):
            for j in range(i + 1, len(segs)):
                a, b = segs[i]
                c, d = segs[j]
                da = (b - a) / np.hypot(*(b - a))
                dc = (d - c) / np.hypot(*(d - c))
                if abs(da[0] * dc[1] - da[1] * dc[0]) > 1e-6:
                    continue
                # collinear if c is on the line through a, b
                if abs((c - a)[0] * da[1] - (c - a)[1] * da[0]) > 1e-6:
                    continue
                pts = [a, b, c, d]
                ts = [float((p - a) @ da) for p in pts]
                # overlap or touching?
                lo1, hi1 = min(ts[0], ts[1]), max(ts[0], ts[1])
                lo2, hi2 = min(ts[2], ts[3]), max(ts[2], ts[3])
                if lo2 > hi1 + 1e-6 or lo1 > hi2 + 1e-6:
                    continue
                k0 = int(np.argmin(ts))
                k1 = int(np.argmax(ts))
                segs[i] = (pts[k0], pts[k1])
                del segs[j]
                changed = True
                break
            if changed:
                break
    return segs


def lines(wings):
    """All roof lines. Each: dict(id, type, a (x,y,z), b (x,y,z), lengthM, planes, planM)."""
    F = facets(wings)
    out = []
    used = {}
    # lines between two facets
    for i in range(len(F)):
        for j in range(i + 1, len(F)):
            f, g = F[i], F[j]
            inter = f["poly"].boundary.intersection(g["poly"].boundary)
            segs = _merge_collinear(_pieces(inter))
            for (a, b) in segs:
                if np.hypot(*(b - a)) < 1e-4:
                    continue
                m = 0.5 * (a + b)
                za, zb = _z(f["abc"], a), _z(f["abc"], b)
                zg_m, zf_m = _z(g["abc"], m), _z(f["abc"], m)
                if abs(zg_m - zf_m) > 1e-3:
                    # a jump: a wall. The line runs along the lower roof.
                    low = f if zf_m < zg_m else g
                    za, zb = _z(low["abc"], a), _z(low["abc"], b)
                    typ = "wall"
                elif f["wing"] == g["wing"]:
                    typ = "ridge" if (f["name"].split(".")[1] in "AB" and g["name"].split(".")[1] in "AB") else "hip"
                else:
                    typ = "valley"
                A = np.array([a[0], a[1], za])
                B = np.array([b[0], b[1], zb])
                out.append({"type": typ, "a": A, "b": B, "planes": (f["name"], g["name"])})
    # free edges of facets: eave / rake on the outline
    union = unary_union([f["poly"] for f in F])
    for f in F:
        free = f["poly"].boundary
        for g in F:
            if g is f:
                continue
            free = free.difference(g["poly"].boundary.buffer(1e-7))
        for (a, b) in _merge_collinear(_pieces(free)):
            if np.hypot(*(b - a)) < 1e-4:
                continue
            za, zb = _z(f["abc"], a), _z(f["abc"], b)
            typ = "eave" if abs(za - zb) < 1e-6 else "rake"
            d = (b - a) / np.hypot(*(b - a))
            nrm = np.array([-d[1], d[0]])
            m = 0.5 * (a + b)
            from shapely.geometry import Point
            inward = nrm if f["poly"].buffer(1e-6).contains(Point(*(m + 0.05 * nrm))) else -nrm
            out.append({"type": typ, "a": np.array([a[0], a[1], za]), "b": np.array([b[0], b[1], zb]), "planes": (f["name"],), "inward": inward})
    # ids: type + plane names, numbered along the line direction when several share the same names
    groups = {}
    for ln in out:
        ln["lengthM"] = float(np.linalg.norm(ln["b"] - ln["a"]))
        # canonical orientation: a before b in (u, v)
        if (ln["b"][0], ln["b"][1]) < (ln["a"][0], ln["a"][1]):
            ln["a"], ln["b"] = ln["b"], ln["a"]
        groups.setdefault((ln["type"], ln["planes"]), []).append(ln)
    for (typ, pl), lst in groups.items():
        lst.sort(key=lambda L: (round(L["a"][0], 6), round(L["a"][1], 6)))
        for k, ln in enumerate(lst):
            ln["id"] = "%s:%s#%d" % (typ, "|".join(pl), k)
    out.sort(key=lambda L: L["id"])
    return out


def outline(wings):
    F = facets(wings)
    return unary_union([f["poly"] for f in F])


def plan_dims(wings):
    """Named plan dimensions (metres): each wing's length and width, the outline's bounding box in roof axes, the perimeter and area."""
    out = {}
    for iw, w in enumerate(wings):
        L, W = (w.u1 - w.u0, w.v1 - w.v0)
        out["W%d.length" % iw] = max(L, W) if w.axis == ("u" if L >= W else "v") else L if w.axis == "u" else W
        out["W%d.span" % iw] = (w.v1 - w.v0) if w.axis == "u" else (w.u1 - w.u0)       # across the ridge
        out["W%d.runAlongRidge" % iw] = (w.u1 - w.u0) if w.axis == "u" else (w.v1 - w.v0)
    o = outline(wings)
    minx, miny, maxx, maxy = o.bounds
    out["outline.width_u"] = maxx - minx
    out["outline.depth_v"] = maxy - miny
    out["outline.perimeter"] = o.length
    out["outline.area"] = o.area
    return out


def sloped_area(wings):
    tot = 0.0
    for f in facets(wings):
        a, b, _ = f["abc"]
        tot += f["poly"].area * math.sqrt(1 + a * a + b * b)
    return tot


def totals(lns):
    t = {k: 0.0 for k in ("ridge", "hip", "valley", "eave", "rake", "wall")}
    for L in lns:
        t[L["type"]] += L["lengthM"]
    return t
