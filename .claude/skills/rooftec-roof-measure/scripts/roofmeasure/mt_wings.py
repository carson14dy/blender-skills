"""Roof as the upper envelope of its wings: the cross-gable junction (the office's garage running on until it meets the house roof in valleys).

The cell-labelled faces of `mt_desk.estimate` cannot form an L-junction from 3-ft cells: where the garage ridge meets the house's south slope the cells
straddle both and the labels leave a short step instead of a valley. Here each fitted plane belongs to one wing and has the wing's footprint (its support);
the roof is the highest of the planes at every point, like the solids a framer sees: where the garage planes are higher than the house's south slope they
run on over it, and the crossing lines are valleys, with no wall.

`supports`: [{"name", "polygon": [[x, y]...] local metres, "azimuths": [face azimuths true]}]. A plane takes the support whose face azimuth is within 45 degrees of
its own. Planes the supports do not claim are ignored (they keep the support of the whole outline).
"""
import math

import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

TIE_MAX_DEG = 4.0          # a gable's two faces share one pitch when the fit has them within 4 degrees (the office garage: 2 to 3.3 degrees apart by outline; a gable is symmetric)


def apply_pitch(planes, stats, supports, wing_pitch):
    """Fix the pitch of every plane of the named wings: {wing name: (rise in 12, plus-minus in 12)}. The plane is turned about its own cell centroid
    with its azimuth kept (the same turn the tie makes). Used where the cells cannot decide a small face: the office garage reads 3.39 to 4.07 depending
    on which cells count, so the value comes from the sources taken together and carries their spread. Returns the plane indices changed."""
    done = []
    for i, (pl, st) in enumerate(zip(planes, stats)):
        if st["azimuthDeg"] is None:
            continue
        k = _wing_of(st["azimuthDeg"], supports)
        if k is None or supports[k]["name"] not in wing_pitch:
            continue
        rise, pm = wing_pitch[supports[k]["name"]]
        a, b, c = pl["abc"]
        f = (rise / 12.0) / max(math.hypot(a, b), 1e-9)
        cx, cy, cz = pl["centroid"]
        pl["abc"] = np.array([a * f, b * f, cz - a * f * cx - b * f * cy])
        pl["pitchFixed"] = (float(rise), float(pm))
        done.append(i)
    return done


def level_at_corner(planes, stats, supports, wing, other, corner, max_shift_m=0.25):
    """Level two wings' eaves at an inner corner. At `corner` (x, y) the roof of `wing` (its lowest plane there) and of `other` meet: when the wing's plane
    sits higher or lower than the other wing's roof by at most `max_shift_m` the wing's plane is moved straight up or down so the two are level and the
    valley ends at the corner (an eave that crosses the corner at a different height leaves a sliver of eave and rake past it). The plane moved is the one
    fitted to fewer cells. Returns {"plane", "shiftM", ...} or None."""
    names = [s["name"] for s in supports]
    cx, cy = corner

    def z(pl):
        a, b, c = pl["abc"]
        return a * cx + b * cy + c
    idx = {n: [] for n in (wing, other)}
    for i, st in enumerate(stats):
        if st["azimuthDeg"] is None:
            continue
        k = _wing_of(st["azimuthDeg"], supports)
        if k is not None and names[k] in idx:
            idx[names[k]].append(i)
    if not idx[wing] or not idx[other]:
        return None
    iw = min(idx[wing], key=lambda i: z(planes[i]))          # the wing's own roof at the corner is its lowest plane
    io = min(idx[other], key=lambda i: z(planes[i]))
    shift = z(planes[io]) - z(planes[iw])
    if abs(shift) > max_shift_m or abs(shift) < 1e-4:
        return {"plane": None, "shiftM": round(float(shift), 3), "applied": False}
    pick = iw if stats[iw]["cells"] <= stats[io]["cells"] else io
    sign = 1.0 if pick == iw else -1.0
    a, b, c = planes[pick]["abc"]
    planes[pick]["abc"] = np.array([a, b, c + sign * shift])
    planes[pick]["levelShiftM"] = round(float(sign * shift), 3)
    return {"plane": int(pick), "shiftM": round(float(sign * shift), 3), "applied": True, "wing": wing if pick == iw else other, "gapM": round(float(shift), 3)}


def _halfplane(a, b, c, R=500.0):
    """The region a x + b y + c > 0 as a big polygon."""
    n = np.array([a, b], float)
    L = float(np.hypot(*n))
    if L < 1e-9:
        return None
    u = n / L
    p0 = -c * n / (L * L)
    d = np.array([-u[1], u[0]])
    return Polygon([p0 + d * R, p0 - d * R, p0 - d * R + u * R, p0 + d * R + u * R])


def _wing_of(az, supports):
    best, bd = None, 45.0
    for k, s in enumerate(supports):
        for a in s["azimuths"]:
            d = abs(((az - a) + 180.0) % 360.0 - 180.0)
            if d < bd:
                best, bd = k, d
    return best


def envelope_polys(F, planes, stats, supports, use=None):
    """[(plane index, Polygon)] tiling F: each plane keeps the part of its wing's support where it is the highest plane. Returns (polys, info)."""
    sup = [Polygon(s["polygon"]).buffer(0) for s in supports]
    wing = [None if st["azimuthDeg"] is None else _wing_of(st["azimuthDeg"], supports) for st in stats]
    use = set(range(len(planes))) if use is None else set(use)       # only the planes the cell labels used: a spurious plane (a tree) must not win
    empty = F.difference(F)
    # a wing's own roof is the LOWER envelope of its planes (a gable: each face only on its side of the ridge); wings combine as solids, the HIGHER wins
    own = []
    for i, pl in enumerate(planes):
        if i not in use or wing[i] is None:
            own.append(empty)
            continue
        R = F.intersection(sup[wing[i]])
        ai, bi, ci = pl["abc"]
        for i2, p2 in enumerate(planes):
            if i2 == i or i2 not in use or wing[i2] != wing[i]:
                continue
            a2, b2, c2 = p2["abc"]
            hp = _halfplane(a2 - ai, b2 - bi, c2 - ci)      # i2 higher than i: i lies under it here, so i keeps only where i2 is at least as high
            if hp is not None:
                R = R.intersection(hp.buffer(1e-9))
        own.append(R)
    out = []
    for i, pl in enumerate(planes):
        R = own[i]
        ai, bi, ci = pl["abc"]
        for j, pj in enumerate(planes):
            if j == i or R.is_empty or wing[j] is None or wing[j] == wing[i]:
                continue
            aj, bj, cj = pj["abc"]
            hp = _halfplane(aj - ai, bj - bi, cj - ci)       # the other wing's plane is higher here
            if hp is not None:
                R = R.difference(own[j].intersection(hp))
        out.append(R)
    # an opening drops the hairlines left along borders (a face thinner than 16 cm is not a face); what it frees goes to the neighbour it touches longest
    out = [r if r.is_empty else r.buffer(-0.08, join_style=2).buffer(0.08, join_style=2) for r in out]
    covered = unary_union([r for r in out if not r.is_empty])
    leftover = F.difference(covered.buffer(0.005))
    info = {"wings": [s["name"] for s in supports], "planeWing": wing, "uncoveredM2": round(float(leftover.area), 2)}
    polys = []
    for i, R in enumerate(out):
        geoms = [R] if R.geom_type == "Polygon" else [g for g in getattr(R, "geoms", []) if g.geom_type == "Polygon"]
        for g in geoms:
            if g.area > 0.3:
                polys.append((i, g))
    # leftover slivers join the plane they touch the longest
    for g in ([leftover] if leftover.geom_type == "Polygon" else list(getattr(leftover, "geoms", []))):
        if g.geom_type != "Polygon" or g.area < 1e-4:
            continue
        best, bl = None, 0.0
        for k, (i, p) in enumerate(polys):
            L = p.buffer(0.02).intersection(g.boundary).length
            if L > bl:
                best, bl = k, L
        if best is not None:
            i, p = polys[best]
            polys[best] = (i, p.union(g.buffer(0.01)).buffer(0).simplify(0.0))
    return conform(polys), info


def conform(polys, eps=1e-6):
    """Give neighbouring polygons the same vertices along a shared border: every vertex of any polygon that lies on another polygon's edge is inserted
    into that edge (the corner solver in `mt_desk.build_faces` matches faces by their corners). Returns [(plane index, Polygon)]."""
    import shapely
    polys = [(i, shapely.set_precision(g, eps)) for i, g in polys]
    verts = np.array([c for _, g in polys for c in g.exterior.coords[:-1]])
    out = []
    for i, g in polys:
        ring = np.array(g.exterior.coords)
        new = [tuple(ring[0])]
        for a, b in zip(ring[:-1], ring[1:]):
            d = b - a
            L2 = float(d @ d)
            ins = []
            if L2 > 0:
                t = ((verts - a) @ d) / L2
                cross = np.abs((verts[:, 0] - a[0]) * d[1] - (verts[:, 1] - a[1]) * d[0]) / np.sqrt(L2)
                for k in np.where((t > 1e-9) & (t < 1 - 1e-9) & (cross < 1e-5))[0]:
                    ins.append((float(t[k]), tuple(verts[k])))
            for _, pt in sorted(ins):
                if pt != new[-1]:
                    new.append(pt)
            new.append(tuple(b))
        out.append((i, Polygon(new).buffer(0) if not Polygon(new).is_valid else Polygon(new)))
    return out


def office_supports(v):
    """Supports for the Rooftec office from its eight outline corners (names NW NE E3 GNE GSE GSW J7 SW, local metres): the house block (a gable along the
    roof axis, its south eave line carried east under the garage) and the garage (a cross gable running north under the house roof)."""
    def P(n):
        return np.array(v[n], float)

    def meet(p1, d1, p2, d2):
        den = d1[0] * d2[1] - d1[1] * d2[0]
        t = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / den
        return p1 + t * d1
    NW, NE, E3, SW, J7, GSW, GSE, GNE = (P(k) for k in ("NW", "NE", "E3", "SW", "J7", "GSW", "GSE", "GNE"))
    south = (J7 - SW)
    se = meet(SW, south, NE, E3 - NE)                       # the house block's south-east corner, under the garage roof
    house = [NW, NE, se, SW]
    ga = (J7 - GSW) / np.hypot(*(J7 - GSW))                 # the garage's axis (south to north)
    north = 9.0                                              # far enough to run under the house roof; the highest plane decides
    garage = [GSW, GSE, GSE + ga * (north + 4.0), GSW + ga * (north + 4.0)]
    d_h = (NE - NW) / np.hypot(*(NE - NW))
    az_main = (math.degrees(math.atan2(d_h[0], d_h[1])) % 360.0)            # the house ridge direction; faces look 90 degrees either side
    az_g = math.degrees(math.atan2(ga[0], ga[1])) % 360.0
    garage_pt = [float(J7[0]), float(J7[1])]
    return [{"name": "house block", "polygon": [list(map(float, p)) for p in house], "azimuths": [(az_main + 90.0) % 360.0, (az_main - 90.0) % 360.0]},
            {"name": "attached garage", "polygon": [list(map(float, p)) for p in garage], "azimuths": [(az_g + 90.0) % 360.0, (az_g - 90.0) % 360.0],
             "innerCorner": {"xy": garage_pt, "otherWing": "house block", "name": "J7"}}]
