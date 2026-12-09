"""Roof lines from a few wings: "Model, don't trace".

A roof is a few wings (rectangular sections with a gable / hip / shed / flat roof). The exact geometry of a wing
is about 8 numbers (Blender-Suite ``propmodel/roofgeom.py``, vendored unchanged in ``_propmodel/``); valleys,
junctions and step flashing fall out of the model by themselves. The numbers are fitted to every observation
(each with a sigma, ``propmodel/fusion.py``): surface heights from lidar or the 3-ft DSM, the building outline,
optional gauge and tape readings. Lines are then read off the exact geometry, never traced from a raster.

Why: tracing ridge / hip / valley lines from a fitted-plane label raster moves with the sampling grid (the Sioux
Falls test house gave ridge 38-72 ft over 16 grid offsets, truth 66.1) because every plane border and every
hidden plane end is a guess. A wing has 8 numbers that the data pin down, and the topology is chosen by fit.

Pipeline (:func:`fit_roof`):

1. planes (normal, pitch, aspect, inliers, region) from the caller, or :func:`planes_from_points`;
2. wing proposals: opposite plane pairs -> gable, + end planes -> hip, a lone plane -> shed, flat -> flat; planes
   of different pitch / ridge height give separate wings; a projecting wing is run into its host roof (cross
   gable). Several candidate topologies (plane-extent variants, plus grow / prune moves) are compared by the fit
   residual plus a BIC-style simplicity penalty. Owner facts (garage gable faces the street, lower, ties in with
   valleys; ridge parallel to the street; same pitch) are honoured as ties, penalties and a checks table;
3. the winner is fitted by ``fusion`` (robust Levenberg-Marquardt, Huber) to the observations;
4. every line (ridge, hip, valley, eave, rake, step flashing = sidewall, headwall, transition) is the exact
   length from the wing geometry, with a 1-sigma from Monte-Carlo over the parameter covariance combined with the
   spread between the best topologies, and the label **Inferred (desk)** (or **Measured** when gauge / tape
   readings entered the fit). A line that cannot be computed is ``None``: unknown is never zero.

Integration (small, documented call, used by ``pipeline.py`` and, via ``handoffs/roof-lines/mt_desk.patch``, by
``mt_desk.py``)::

    from roofmeasure import wings
    res = wings.fit_roof(points_xyz, outline_polygon, planes=planes, mode="lidar" | "dsm", facts=owner_facts)
    if res.usable:                 # fit converged and passed gate G3
        lines = res.lines          # {"ridge": {"lengthM", "lengthFt", "sigmaM", "sigmaFt", "label", ...}, ...}
    res.write_spec(folder)         # spec.json + model.json for Blender-Suite ``pm.py blender``

Frame: local metres, x east, y north, z up above the ground at the origin (the frame of ``roof.json``).
Needs numpy and shapely >= 2.0 (imported lazily: the rest of the skill does not need shapely).
"""
from __future__ import annotations

import copy
import itertools
import json
import math
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np

FT = 0.3048
LABEL_INFERRED = "Inferred (desk)"
LABEL_MEASURED = "Measured"
LINE_KINDS = ("ridge", "hip", "valley", "eave", "rake", "step_flashing", "headwall", "transition")
_KIND_KEY = {"step_flashing": "sidewall"}          # roofgeom calls roof-to-wall step flashing "sidewall"

# default sigmas (accuracy-budget.md): lidar QL2 0.10-0.15 m; DSM cell a bit more; lidar outline spacing/2 + 0.15 m
Z_SIGMA = {"lidar": 0.10, "dsm": 0.15}
# gate G3: robust roof_z RMS. Lidar: 0.10 m (accuracy-budget "reading the fit"). 3-ft DSM: 0.20 m, because a 3-ft
# cell (0.91 m) of a 6/12 roof spans 0.46 m of height; the cell is modelled as a mean but the raster is a
# max/median of few returns, so about 2 x the lidar tolerance is the documented allowance.
G3_RMS_M = {"lidar": 0.10, "dsm": 0.20}
G3_INLIER_ABS = 0.35        # a point further than this from the model is not roof (tree, dormer, wire): excluded from the RMS
G3_MAX_OUTLIER_SHARE = 0.20
DEFAULT_OVERHANG = (0.45, 0.30)   # eave, rake (m): an assumed value, tagged as such; the outline sets the drip edge
GEOM_PRIOR_M = None               # m: optional weak prior on wing centre / size around the proposal (off: the covariance is truncated instead)
COV_RCOND = 1e-5                  # information below this fraction of the largest is not identifiable: no variance sampled there
MIN_LONE_PLANE_M2 = 8.0           # m2: a lone plane smaller than this does not become a shed wing
MIN_WING_AREA_M2 = 8.0            # m2 of roof a wing must show of its own (about 86 sq ft): less is a tree top, a chimney, a vent
G5_SIGMA_FT = 4.0                 # informative gate: ridge / hip / valley sigma at most this ...
G5_SIGMA_PCT = 0.08               # ... or this share of the line
NEAR_BIC = {"lidar": 12.0, "dsm": 25.0}   # topologies this close to the best (BIC units) set the topology sigma
MAX_GROW = 2                      # wing-adding rounds after the first fit
GROW_DZ_M = 0.30                  # m: a surface point this far from the model is unexplained
GROW_ACCEPT = 2.0                 # BIC units a new wing must gain
CLIP_TOL = 0.02                   # m: wing roofs are cut at the building outline grown by this
EXTEND_TOL = 3.0                  # chi2 units: a hidden extension may cost this much before the data object
PITCH_TIE = 0.04                  # rise/run (about 0.5 in 12): wings closer than this share one pitch


def _shp():
    try:
        import shapely
        from shapely.geometry import Polygon, MultiPoint, Point
        from shapely.ops import unary_union
    except ImportError as e:   # pragma: no cover
        raise ImportError("roofmeasure.wings needs shapely 2.0 or newer: pip install shapely") from e
    return shapely, Polygon, MultiPoint, Point, unary_union


def _pm():
    from ._propmodel import roofgeom, fusion
    return roofgeom, fusion


# ---------------------------------------------------------------------------------------------- planes

@dataclass
class PlaneFit:
    """A fitted roof plane z = a x + b y + c (local metres) with the points / region it was fitted on."""
    abc: tuple
    xy: Optional[np.ndarray] = None       # inlier xy (n, 2)
    region: object = None                 # shapely Polygon / MultiPolygon: where the plane is seen
    n: int = 0
    id: int = 0
    rms: float = 0.0
    tag: Optional[str] = None             # owner tag, e.g. "garage"

    @property
    def slope(self):
        return math.hypot(self.abc[0], self.abc[1])

    @property
    def pitch12(self):
        return 12.0 * self.slope

    @property
    def az(self):
        """Compass bearing (deg) of the downslope direction (roofgeom.plane_azimuth)."""
        if self.slope < 1e-9:
            return None
        return (math.degrees(math.atan2(-self.abc[0], -self.abc[1])) + 360.0) % 360.0

    def z(self, xy):
        xy = np.atleast_2d(xy)
        return self.abc[0] * xy[:, 0] + self.abc[1] * xy[:, 1] + self.abc[2]

    def plane(self):
        return tuple(float(v) for v in self.abc)


def _spacing(P):
    """Median nearest-neighbour distance of points (n, >=2)."""
    n = len(P)
    if n < 3:
        return 1.0
    Q = P[:min(n, 1500), :2]
    d = np.hypot(Q[:, None, 0] - Q[None, :, 0], Q[:, None, 1] - Q[None, :, 1])
    np.fill_diagonal(d, np.inf)
    return float(np.median(d.min(axis=1)))


def _region_of(xy, spacing, outline=None):
    shapely, Polygon, MultiPoint, Point, unary_union = _shp()
    if len(xy) == 0:
        return Polygon()
    mp = MultiPoint([tuple(p) for p in xy])
    try:
        hull = shapely.concave_hull(mp, ratio=0.4) if len(xy) >= 4 else mp.convex_hull
    except Exception:
        hull = mp.convex_hull
    reg = hull.buffer(0.65 * spacing)
    if outline is not None:
        reg = reg.intersection(outline.buffer(0.15))
    return reg


def _components(xy, link):
    """Connected groups (distance <= link) of points; list of index arrays (grid-hash flood fill)."""
    n = len(xy)
    cell = max(link, 1e-6)
    key = np.floor(xy / cell).astype(int)
    grid = {}
    for i, (a, b) in enumerate(key):
        grid.setdefault((a, b), []).append(i)
    seen = np.zeros(n, bool)
    out = []
    for s in range(n):
        if seen[s]:
            continue
        seen[s] = True
        stack, comp = [s], [s]
        while stack:
            i = stack.pop()
            a, b = key[i]
            for da in (-1, 0, 1):
                for db in (-1, 0, 1):
                    for j in grid.get((a + da, b + db), ()):
                        if not seen[j] and math.hypot(xy[i, 0] - xy[j, 0], xy[i, 1] - xy[j, 1]) <= link:
                            seen[j] = True
                            stack.append(j)
                            comp.append(j)
        out.append(np.array(comp))
    return out


def _ls_plane(P):
    A = np.column_stack([P[:, 0], P[:, 1], np.ones(len(P))])
    sol, *_ = np.linalg.lstsq(A, P[:, 2], rcond=None)
    res = P[:, 2] - A @ sol
    return sol, float(np.sqrt(np.mean(res ** 2)))


def planes_from_points(P, tol=0.12, min_pts=None, max_planes=14, seed=1, outline=None, spacing=None, tries=400,
                       max_slope=2.0):
    """Sequential RANSAC plane segmentation of roof points P (n, 3; local metres). Planes are connected sets of
    points; each is refitted by least squares. Returns a list of :class:`PlaneFit` (largest first)."""
    P = np.asarray(P, float)[:, :3]
    if len(P) < 6:
        return []
    rng = np.random.default_rng(seed)
    if len(P) > 3000:
        P = P[rng.choice(len(P), 3000, replace=False)]
    sp = spacing or _spacing(P)
    if min_pts is None:
        shapely_, Polygon_, MultiPoint_, Point_, _u = _shp()
        area = outline.area if outline is not None else MultiPoint_([tuple(p) for p in P[:, :2]]).convex_hull.area
        dens = len(P) / max(area, 1.0)                 # points per m^2 of roof outline
        min_pts = max(5, int(round(3.0 * dens)))      # a plane needs about 3 m^2 of points
    n = len(P)
    # neighbours (12 nearest) for triple sampling
    D = np.hypot(P[:, None, 0] - P[None, :, 0], P[:, None, 1] - P[None, :, 1])
    nn = np.argsort(D, axis=1)[:, 1:13]
    rem = np.ones(n, bool)
    out = []
    while rem.sum() >= min_pts and len(out) < max_planes:
        ridx = np.where(rem)[0]
        best = None
        for _ in range(tries):
            i = int(rng.choice(ridx))
            cand = [j for j in nn[i] if rem[j]]
            if len(cand) < 2:
                continue
            j, k = rng.choice(cand, 2, replace=False)
            M = np.array([[P[m, 0], P[m, 1], 1.0] for m in (i, j, k)])
            if abs(np.linalg.det(M)) < 1e-3:
                continue
            abc = np.linalg.solve(M, P[[i, j, k], 2])
            if math.hypot(abc[0], abc[1]) > max_slope:
                continue
            res = np.abs(P[ridx, 2] - (abc[0] * P[ridx, 0] + abc[1] * P[ridx, 1] + abc[2]))
            cnt = int((res < tol).sum())
            if best is None or cnt > best[0]:
                best = (cnt, abc)
        if best is None or best[0] < min_pts:
            break
        abc = best[1]
        inl = None
        for _ in range(4):
            res = np.abs(P[ridx, 2] - (abc[0] * P[ridx, 0] + abc[1] * P[ridx, 1] + abc[2]))
            inl = ridx[res < tol]
            if len(inl) < min_pts:
                break
            abc, _ = _ls_plane(P[inl])
        if inl is None or len(inl) < min_pts:
            break
        comps = _components(P[inl, :2], max(2.2 * sp, 1.0))
        grp = inl[max(comps, key=len)]
        if len(grp) < min_pts:
            rem[inl] = False
            continue
        abc, rms = _ls_plane(P[grp])
        out.append({"idx": grp, "abc": abc, "rms": rms})
        rem[grp] = False
    pl = _refine_planes(P, out, tol, sp, min_pts, outline)
    return _merge_planes(pl, sp, outline)


def _refine_planes(P, raw, tol, sp, min_pts, outline):
    """Competitive re-assignment of every point to its nearest plane (within 1.25 x tol), removal of thin tails
    along plane intersections (points with too few same-plane neighbours), largest connected piece, refit."""
    if not raw:
        return []
    link = max(2.2 * sp, 1.0)
    A = np.array([[o["abc"][0], o["abc"][1], o["abc"][2]] for o in raw])
    R = np.abs(P[:, 2:3] - (P[:, 0:1] * A[:, 0] + P[:, 1:2] * A[:, 1] + A[:, 2]))      # (n, planes)
    lab = np.argmin(R, axis=1)
    lab[R[np.arange(len(P)), lab] > 1.25 * tol] = -1
    out = []
    for k in range(len(raw)):
        idx = np.where(lab == k)[0]
        for _ in range(2):
            if len(idx) < min_pts:
                break
            xy = P[idx, :2]
            d = np.hypot(xy[:, None, 0] - xy[None, :, 0], xy[:, None, 1] - xy[None, :, 1])
            nb = (d < link).sum(axis=1) - 1
            need = 2 if sp > 0.7 else 4
            idx = idx[nb >= need]
        if len(idx) < min_pts:
            continue
        comps = _components(P[idx, :2], link)
        idx = idx[max(comps, key=len)]
        if len(idx) < min_pts:
            continue
        abc, rms = _ls_plane(P[idx])
        out.append(PlaneFit(abc=tuple(float(v) for v in abc), xy=P[idx, :2], n=len(idx), rms=rms,
                            region=_region_of(P[idx, :2], max(sp, 0.45), outline), id=k))
    return out


def family_planes(R, slope, azimuths, tol=0.12, min_pts=3, spacing=1.0, outline=None, existing=()):
    """Planes of a known slope and downslope bearings (the roof's pitch and the house axes) through the points R
    (n, 3): per bearing the offsets c = z - a x - b y are clustered (window 2 tol), and a cluster of at least
    ``min_pts`` points that touch is a plane with a known slope. Far more sensitive than free RANSAC for a small
    plane (2-3 raster cells): a 3-parameter search becomes a 1-parameter one."""
    out = []
    R = np.asarray(R, float)
    for az in azimuths:
        t = math.radians(az)
        a, b = -slope * math.sin(t), -slope * math.cos(t)
        c = R[:, 2] - a * R[:, 0] - b * R[:, 1]
        used = np.zeros(len(R), bool)
        for i in np.argsort(c):
            if used[i]:
                continue
            sel = np.where((np.abs(c - c[i]) <= tol) & ~used)[0]
            if len(sel) < min_pts:
                continue
            comps = _components(R[sel, :2], max(1.8 * spacing, 1.0))
            grp = sel[max(comps, key=len)]
            if len(grp) < min_pts:
                continue
            c0 = float(np.median(c[grp]))
            used[grp] = True
            pf = PlaneFit(abc=(a, b, c0), xy=R[grp, :2], n=len(grp), rms=float(np.std(c[grp])),
                          region=_region_of(R[grp, :2], max(spacing, 0.45), outline))
            if not any(_same_plane(pf, q) for q in list(existing) + out):
                out.append(pf)
    out.sort(key=lambda p: -p.n)
    return out


def _merge_planes(planes, spacing, outline=None):
    """Merge planes with the same normal and offset that touch (the same face split by a gap or a tree)."""
    planes = list(planes)
    changed = True
    while changed:
        changed = False
        for i, j in itertools.combinations(range(len(planes)), 2):
            p, q = planes[i], planes[j]
            if abs(p.abc[0] - q.abc[0]) > 0.025 or abs(p.abc[1] - q.abc[1]) > 0.025:
                continue
            cen = np.vstack([p.xy, q.xy]).mean(0) if p.xy is not None and q.xy is not None else None
            if cen is not None and abs(p.z(cen[None])[0] - q.z(cen[None])[0]) > 0.10:
                continue
            # coplanar (same slope vector, same height) planes are one roof plane, wherever the gap between them
            if p.region is None or q.region is None or p.region.distance(q.region) > 8.0:
                continue
            xy = np.vstack([p.xy, q.xy])
            z = np.concatenate([p.z(p.xy), q.z(q.xy)])    # refit on the union (heights from the old planes)
            abc, rms = _ls_plane(np.column_stack([xy, z]))
            planes[i] = PlaneFit(abc=tuple(float(v) for v in abc), xy=xy, n=p.n + q.n, rms=rms,
                                 region=_region_of(xy, spacing, outline), id=p.id)
            del planes[j]
            changed = True
            break
    planes.sort(key=lambda p: -p.n)
    for k, p in enumerate(planes):
        p.id = k
    return planes


def planes_from_ransac(P, plane_dicts, spacing=None, outline=None):
    """Wrap ``mt_desk.ransac_planes`` output (dicts with ``idx`` and ``abc``) over cell centres P (n, 3)."""
    P = np.asarray(P, float)
    sp = spacing or _spacing(P)
    out = []
    for i, d in enumerate(plane_dicts):
        xy = P[np.asarray(d["idx"]), :2]
        out.append(PlaneFit(abc=tuple(float(v) for v in d["abc"]), xy=xy, n=len(xy), rms=float(d.get("rms", 0.0)),
                            region=_region_of(xy, sp, outline), id=i))
    out.sort(key=lambda p: -p.n)
    for k, p in enumerate(out):
        p.id = k
    return out


def planes_from_polygons(plane_rows, outline=None):
    """Planes from a measured model: rows are dicts with ``abc`` (z = a x + b y + c, local m), ``polygon``
    (plan ring [[x, y, ...], ...], optional ``holes``) and optionally ``n`` (points) / ``tag``; the city solid's
    planes (``planes.RoofModel.planes``) after :func:`city_plane_rows`."""
    shapely, Polygon, MultiPoint, Point, unary_union = _shp()
    out = []
    for i, r in enumerate(plane_rows):
        ring = np.asarray(r["polygon"], float)[:, :2]
        reg = Polygon(ring, [np.asarray(h, float)[:, :2] for h in r.get("holes", []) if len(h) >= 3]).buffer(0)
        out.append(PlaneFit(abc=tuple(float(v) for v in r["abc"]), xy=None, region=reg,
                            n=int(r.get("n", max(int(reg.area / 0.3), 5))), id=i, tag=r.get("tag")))
    out.sort(key=lambda p: -p.n)
    for k, p in enumerate(out):
        p.id = k
    return out


def city_plane_rows(model):
    """Rows for :func:`planes_from_polygons` from a ``planes.RoofModel`` (the city solid): plane as z = ax+by+c."""
    rows = []
    for P in model.planes:
        nrm = np.asarray(P["normal"], float)
        if abs(nrm[2]) < 1e-6:
            continue
        a, b = -nrm[0] / nrm[2], -nrm[1] / nrm[2]
        c0 = np.asarray(P["centroid"], float)
        rows.append({"abc": (a, b, float(c0[2] - a * c0[0] - b * c0[1])), "polygon": P["polygon"],
                     "holes": P.get("holes", []), "n": int(P["areaM2"] / 0.3)})
    return rows


# ---------------------------------------------------------------------------------------------- frames, axis

def _uv(az_deg):
    t = math.radians(az_deg)
    return np.array([math.sin(t), math.cos(t)]), np.array([-math.cos(t), math.sin(t)])


def _wrap(d, period):
    return (d + period / 2.0) % period - period / 2.0


def roof_axis_deg(planes, outline=None):
    """House axis theta in [0, 90): circular mean of 4 x azimuth over the sloped planes (weight = points); the
    outline's edge directions when no plane is sloped."""
    ang, w = [], []
    for p in planes:
        if p.slope >= 0.15 and p.az is not None:
            ang.append(math.radians(4 * p.az))
            w.append(p.n)
    if not ang and outline is not None:
        c = list(outline.exterior.coords)
        for a, b in zip(c[:-1], c[1:]):
            L = math.dist(a, b)
            if L > 1.0:
                ang.append(math.radians(4 * ((math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) + 360) % 360)))
                w.append(L)
    if not ang:
        return 0.0
    w = np.array(w, float)
    s, c = float(np.sum(w * np.sin(ang))), float(np.sum(w * np.cos(ang)))
    return (math.degrees(math.atan2(s, c)) / 4.0) % 90.0


def _snap_az(az, theta, tol=10.0):
    """Nearest theta + k x 90 within tol, else az unchanged."""
    k = round((az - theta) / 90.0)
    cand = theta + 90.0 * k
    return cand % 360.0 if abs(cand - az) <= tol else az % 360.0


def _coords(region):
    shapely, Polygon, MultiPoint, Point, unary_union = _shp()
    out = []
    geoms = getattr(region, "geoms", [region])
    for g in geoms:
        if g.is_empty:
            continue
        out.append(np.asarray(g.exterior.coords)[:, :2])
    return np.vstack(out) if out else np.zeros((0, 2))


# ---------------------------------------------------------------------------------------------- wing factories

def _opposite(p, q, tol=35.0):
    if p.az is None or q.az is None:
        return False
    return abs(_wrap(p.az - q.az - 180.0, 360.0)) <= tol


def _adjacent(p, q, dist):
    return p.region is not None and q.region is not None and p.region.distance(q.region) <= dist


def _ridge_bearing(A, B):
    """Compass bearing in [0, 180) of the line where planes A and B meet (horizontal projection of nA x nB)."""
    nA = np.array([-A.abc[0], -A.abc[1], 1.0])
    nB = np.array([-B.abc[0], -B.abc[1], 1.0])
    d = np.cross(nA, nB)
    if math.hypot(d[0], d[1]) < 1e-9:
        return None
    return (math.degrees(math.atan2(d[0], d[1])) + 360.0) % 180.0


def _rect_u_range(outline, u, v, v_lo, v_hi, u_seed, u_bounds, step=0.1, tol=0.35, reach=3.0):
    """Range [lo, hi] of u (contiguous around u_seed) over which the full cross-section v_lo..v_hi lies inside the
    outline (grown by tol): the longest wing rectangle that fits the outline, searched up to ``reach`` m beyond
    the planes' own extent."""
    shapely, Polygon, MultiPoint, Point, unary_union = _shp()
    grown = outline.buffer(tol)
    us = np.arange(u_bounds[0] - reach, u_bounds[1] + reach + 1e-9, step)
    a = us[:, None] * u[None, :] + v_lo * v[None, :]
    b = us[:, None] * u[None, :] + v_hi * v[None, :]
    inside = np.array([bool(shapely.contains(grown, shapely.linestrings(np.stack([p, q])))) for p, q in zip(a, b)])
    if not inside.any():
        return None
    k0 = int(np.argmin(np.abs(us - u_seed)))
    if not inside[k0]:
        cand = np.where(inside)[0]
        k0 = int(cand[np.argmin(np.abs(cand - k0))])
    lo = hi = k0
    while lo > 0 and inside[lo - 1]:
        lo -= 1
    while hi < len(us) - 1 and inside[hi + 1]:
        hi += 1
    return float(us[lo]), float(us[hi])


def _rect_v_range(outline, u, v, u_mid, v_lo, v_hi, step=0.1, tol=0.35, reach=3.0):
    """Extend [v_lo, v_hi] outward along v while the line at u_mid stays inside the outline (grown by tol)."""
    shapely, Polygon, MultiPoint, Point, unary_union = _shp()
    grown = outline.buffer(tol)

    def inside(vv):
        p = u_mid * u + vv * v
        return grown.contains(Point(float(p[0]), float(p[1])))
    hi = v_hi
    while hi - v_hi < reach and inside(hi + step):
        hi += step
    lo = v_lo
    while v_lo - lo < reach and inside(lo - step):
        lo -= step
    return hi, lo


def _pair_wing(wid, A, B, theta, ovh, u_mode="union", az=None, outline=None):
    """Gable wing from two opposite planes. Returns a wing dict (roofgeom.Wing fields) or None."""
    ovh_e, ovh_r = ovh
    if az is None:
        b = _ridge_bearing(A, B)
        if b is None:
            return None
        az = _snap_az(b, theta)
    az = az % 360.0
    u, v = _uv(az)
    # A is the +v side when its downslope points along +v
    dA = np.array([-A.abc[0], -A.abc[1]])
    if float(dA @ v) < 0:
        A, B = B, A
    CA, CB = _coords(A.region), _coords(B.region)
    if len(CA) == 0 or len(CB) == 0:
        return None
    ua = (float((CA @ u).min()), float((CA @ u).max()))
    ub = (float((CB @ u).min()), float((CB @ u).max()))
    if u_mode == "union":
        lo, hi = min(ua[0], ub[0]), max(ua[1], ub[1])
    elif u_mode == "inter":
        lo, hi = max(ua[0], ub[0]), min(ua[1], ub[1])
    elif u_mode == "A":
        lo, hi = ua
    elif u_mode == "B":
        lo, hi = ub
    else:
        lo, hi = min(ua[0], ub[0]), max(ua[1], ub[1])
    vA_hi = float((CA @ v).max())
    vB_lo = float((CB @ v).min())
    if u_mode == "rect":
        if outline is None:
            return None
        r = _rect_u_range(outline, u, v, vB_lo, vA_hi, 0.5 * (min(ua[0], ub[0]) + max(ua[1], ub[1])),
                          (min(ua[0], ub[0]), max(ua[1], ub[1])))
        if r is None:
            return None
        lo, hi = r
        # a plane seen only in part (a few raster cells): the wing's sides run on to the outline
        vA_hi, vB_lo = _rect_v_range(outline, u, v, 0.5 * (lo + hi), vB_lo, vA_hi)
    if hi - lo < 1.2:
        return None
    vA_w, vB_w = vA_hi - ovh_e, vB_lo + ovh_e
    W = vA_w - vB_w
    L = (hi - lo) - 2 * ovh_r
    if W < 1.5 or L < 0.8:
        return None
    c = ((lo + hi) / 2.0) * u + ((vA_w + vB_w) / 2.0) * v
    zA = float(A.z((c + (W / 2.0) * v)[None])[0])
    zB = float(B.z((c - (W / 2.0) * v)[None])[0])
    return {"id": wid, "type": "gable", "cx": float(c[0]), "cy": float(c[1]), "azimuth": az, "length": float(L),
            "width": float(W), "eave_height": zA, "eave_height_b": zB, "pitch": float(A.slope),
            "pitch_b": float(B.slope), "eave_overhang": ovh_e, "rake_overhang": ovh_r, "_planes": [A.id, B.id]}


def _hip_from_gable(w, endA, endB, ovh):
    """Convert a gable wing dict into a hip wing using the two end planes."""
    u, v = _uv(w["azimuth"])
    CA, CB = _coords(endA.region), _coords(endB.region)
    hi = float(max((CA @ u).max(), (CB @ u).max()))
    lo = float(min((CA @ u).min(), (CB @ u).min()))
    c0 = np.array([w["cx"], w["cy"]])
    uc0 = float(c0 @ u)
    vc = float(c0 @ v)
    L = (hi - lo) - 2 * ovh[0]
    if L < 0.8:
        return None
    h = dict(w)
    c = ((lo + hi) / 2.0) * u + vc * v
    h.update(type="hip", cx=float(c[0]), cy=float(c[1]), length=float(L), end_pitch=float((endA.slope + endB.slope) / 2),
             rake_overhang=ovh[0])
    h["_planes"] = list(w["_planes"]) + [endA.id, endB.id]
    return h


def _shed_wing(wid, P, theta, ovh, outline=None):
    """Shed wing from a lone plane: low eave on +v (the downslope side)."""
    az_dn = P.az
    if az_dn is None:
        return None
    az = _snap_az((az_dn + 90.0) % 360.0, theta)
    u, v = _uv(az)
    C = _coords(P.region)
    if len(C) == 0:
        return None
    ulo, uhi = float((C @ u).min()), float((C @ u).max())
    vlo, vhi = float((C @ v).min()), float((C @ v).max())
    ovh_e, ovh_r = ovh
    W = (vhi - ovh_e) - (vlo + ovh_e)
    L = (uhi - ulo) - 2 * ovh_r
    if W < 1.0 or L < 1.0:
        return None
    c = ((ulo + uhi) / 2.0) * u + (((vhi - ovh_e) + (vlo + ovh_e)) / 2.0) * v
    zlow = float(P.z((c + (W / 2.0) * v)[None])[0])
    return {"id": wid, "type": "shed", "cx": float(c[0]), "cy": float(c[1]), "azimuth": az, "length": float(L),
            "width": float(W), "eave_height": zlow, "pitch": float(P.slope), "eave_overhang": ovh_e,
            "rake_overhang": ovh_r, "shed_high_overhang": ovh_e, "_planes": [P.id]}


def _flat_wing(wid, P, theta, ovh):
    C = _coords(P.region)
    if len(C) == 0:
        return None
    u, v = _uv(theta % 90.0)
    ulo, uhi, vlo, vhi = (C @ u).min(), (C @ u).max(), (C @ v).min(), (C @ v).max()
    L = (uhi - ulo) - 2 * ovh[0]
    W = (vhi - vlo) - 2 * ovh[0]
    if L < 1 or W < 1:
        return None
    c = ((ulo + uhi) / 2.0) * u + ((vlo + vhi) / 2.0) * v
    return {"id": wid, "type": "flat", "cx": float(c[0]), "cy": float(c[1]), "azimuth": theta % 90.0, "length": float(L),
            "width": float(W), "eave_height": float(P.z(c[None])[0]), "pitch": 0.0, "eave_overhang": ovh[0],
            "rake_overhang": ovh[1], "_planes": [P.id]}




# ---------------------------------------------------------------------------------------------- clipped wings

_CLIPPED = None


def _clipped_cls():
    """roofgeom.Wing whose roof stops at the building outline (``clip``): a wing rectangle that runs under a host
    roof or past a notch of the footprint (a cross gable run into the main roof) is cut where the building ends.
    The roof outline is rect ∩ clip, recomputed from the fitted numbers; exported specs carry it as ``outline``."""
    global _CLIPPED
    if _CLIPPED is not None:
        return _CLIPPED
    roofgeom, fusion = _pm()
    from dataclasses import dataclass as _dc
    import shapely as _sh

    @_dc
    class ClippedWing(roofgeom.Wing):
        clip: Optional[object] = None

        def _key(self):
            return tuple(getattr(self, f) for f in roofgeom.Wing.NUMERIC) + (self.type, id(self.clip))

        def roof_outline(self):
            k = self._key()
            c = self.__dict__.get("_ro")
            if c is not None and c[0] == k:
                return c[1]
            r = super().roof_outline()
            if self.clip is not None and not self.outline:
                r = roofgeom._ccw(r.intersection(self.clip))
            self.__dict__["_ro"] = (k, r)
            return r

        def surface_z(self, xy):
            if self.clip is None or self.outline:
                return super().surface_z(xy)
            xy = np.atleast_2d(np.asarray(xy, float))
            P = np.array(self.planes())
            z = (xy[:, :1] * P[:, 0] + xy[:, 1:2] * P[:, 1] + P[:, 2]).min(axis=1)
            ro = self.roof_outline()
            inside = _sh.contains_xy(ro.buffer(1e-9), xy[:, 0], xy[:, 1]) if not ro.is_empty else np.zeros(len(xy), bool)
            z[~inside] = np.nan
            return z

        def to_dict(self):
            d = super().to_dict()
            d.pop("clip", None)
            return d

    _CLIPPED = ClippedWing
    return _CLIPPED


def _wings_from_dicts(dicts, clip=None):
    C = _clipped_cls()
    names = {f for f in C.__dataclass_fields__}
    return [C(**{k: v for k, v in _strip(d).items() if k in names}, clip=clip) for d in dicts]


def _with_outlines(wings):
    """Wing dicts of clipped wings with the clipped roof outline written into ``outline`` (self-contained spec)."""
    out = []
    for w in wings:
        d = w.to_dict()
        ro = w.roof_outline()
        if getattr(w, "clip", None) is not None and not ro.is_empty and ro.geom_type == "Polygon":
            d["outline"] = [[round(float(x), 4), round(float(y), 4)] for x, y in list(ro.exterior.coords)[:-1]]
        out.append(d)
    return out


# ---------------------------------------------------------------------------------------------- coplanar snap

SNAP_SLOPE = 0.012     # rise/run: planes whose slope vectors differ less are the same plane (0.14 in 12, ~4 sigma of a pitch fit)
SNAP_Z = 0.12          # m: ... and whose heights differ less where the wings meet (1.2 sigma of a lidar height)


def _plane_params(w):
    """[(plane index, slope field, height field, wall point (u, v))] for the side / end planes of a wing."""
    t = w.type
    if t == "shed":
        return [(0, "pitch", "eave_height", (0.0, w.width / 2.0))]
    if t in ("gable", "hip"):
        out = [(0, "pitch", "eave_height", (0.0, w.width / 2.0)),
               (1, "pitch_b" if w.pitch_b is not None else "pitch", "eave_height_b" if w.eave_height_b is not None else "eave_height",
                (0.0, -w.width / 2.0))]
        if t == "hip":
            out += [(2, "end_pitch" if w.end_pitch is not None else "pitch", "eave_height", (w.length / 2.0, 0.0)),
                    (3, "end_pitch" if w.end_pitch is not None else "pitch", "eave_height", (-w.length / 2.0, 0.0))]
        return out
    return []


RIDGE_SNAP_M = 1.2     # m: a cross gable that ends this close to its host's ridge runs to it


def _run_to_host_ridge(ws):
    """A cross gable runs to the ridge of the roof it ties into: where the end of a gable / hip wing lies inside a
    perpendicular wing's walls and short of that wing's ridge line by at most RIDGE_SNAP_M, the end is moved to the
    ridge line (the wing's own ridge then meets the host ridge, the valleys start there). Modifies ``ws`` in place and
    returns the (cross gable, host) index pairs."""
    shapely, Polygon, MultiPoint, Point, unary_union = _shp()
    pairs = []
    for i, w in enumerate(ws):
        if w.type not in ("gable", "hip"):
            continue
        for end in (+1, -1):
            pt = np.array([w.cx, w.cy]) + end * (w.length / 2.0) * w.u
            for j, h in enumerate(ws):
                if i == j or h.type not in ("gable", "hip") or abs(float(w.u @ h.u)) > 0.35:
                    continue
                if not h.wall_polygon().buffer(0.05).contains(Point(*pt)):
                    continue
                rel = np.array([h.cx, h.cy]) - np.array([w.cx, w.cy])
                tu = float(rel @ w.u) + _ridge_u_offset(h, w)
                roof_end = w.length / 2.0 + w.rake_overhang     # the roof's end, with its rake overhang
                if np.sign(tu) == end and -0.25 <= abs(tu) - roof_end <= RIDGE_SNAP_M:
                    grow = abs(tu) - roof_end                    # the roof then ends exactly at the host ridge
                    if grow > 0.02:
                        w.length += grow
                        w.cx += float(end * grow / 2.0 * w.u[0])
                        w.cy += float(end * grow / 2.0 * w.u[1])
                    pairs.append((i, j))
                    break
    return pairs


RIDGE_HEIGHT_SNAP_M = 0.15     # m: ridges that meet within this height are one point


def _equalize_ridges(ws, pairs):
    """Where a cross gable's ridge runs into its host's ridge, the two meet in one point: a 0.08 m mismatch leaves a
    0.45 m sill at the junction (a sidewall piece) and both valleys stop short by that much. The host's planes are
    moved by the mismatch (at most RIDGE_HEIGHT_SNAP_M, about 1.5 sigma of a lidar height) to the cross gable's
    ridge height; the cross gable's own planes are left as they are (they are held by the plane it shares with the
    main roof)."""
    roofgeom, fusion = _pm()
    for i, j in pairs:
        w, h = ws[i], ws[j]
        d = float((w.eave_height + roofgeom._ridge_rise(w)) - (h.eave_height + roofgeom._ridge_rise(h)))
        if 0.003 < abs(d) <= RIDGE_HEIGHT_SNAP_M:
            h.eave_height += d
            if h.eave_height_b is not None:
                h.eave_height_b += d


GROW_TO_OUTLINE_M = 0.30   # m: a wing side this close to the building outline is grown past it (the clip trims it)


def _grow_to_outline(ws, reach=GROW_TO_OUTLINE_M):
    """Wings whose roof side lies within ``reach`` of the building outline are grown outward on that side, so that the
    outline (clip) cuts every wing along the same line. Without it, two wings that both end near one footprint edge
    leave a wedge between their own rectangle sides (a 0.1 m jog in the wall): the facet becomes two touching pieces
    and its edge is counted twice as eave. A grown +v / -v side keeps its plane (the plate height at the wall is
    lowered by pitch x growth); gable ends need nothing, hip ends and shed sides are left alone. Modifies ``ws``."""
    shapely, Polygon, MultiPoint, Point, unary_union = _shp()
    for w in ws:
        clip = getattr(w, "clip", None)
        if clip is None or w.outline or w.type not in ("gable", "hip"):
            continue
        ring = clip.exterior if clip.geom_type == "Polygon" else None
        if ring is None:
            continue
        if w.eave_height_b is None:
            w.eave_height_b = w.eave_height
        if w.pitch_b is None:
            w.pitch_b = w.pitch
        oa = w.eave_overhang
        ob = w.eave_overhang_b if w.eave_overhang_b is not None else oa
        sides = [("+v", w.v, w.width / 2.0 + oa), ("-v", -w.v, w.width / 2.0 + ob)]
        if w.type == "gable":
            sides += [("+u", w.u, w.length / 2.0 + w.rake_overhang), ("-u", -w.u, w.length / 2.0 + w.rake_overhang)]
        c = np.array([w.cx, w.cy])
        for name, nrm, off in sides:
            p = c + nrm * off
            if not clip.contains(Point(*p)) or ring.distance(Point(*p)) > reach:     # inside the outline and near it
                continue
            g = reach
            if name == "+v":
                w.width += g
                w.cx, w.cy = (c + 0.5 * g * w.v).tolist()
                w.eave_height -= w.pitch * g
            elif name == "-v":
                w.width += g
                w.cx, w.cy = (c - 0.5 * g * w.v).tolist()
                w.eave_height_b -= w.pitch_b * g
            else:
                w.length += g
                w.cx, w.cy = (c + 0.5 * g * nrm).tolist()
            c = np.array([w.cx, w.cy])


def snap_coplanar_wings(wings, tol_slope=SNAP_SLOPE, tol_z=SNAP_Z):
    """Wings are fitted one by one, so a roof plane that two wings share (a main slope continued by a second wing)
    comes out as two planes a few centimetres apart: a fake step with headwall and sidewall lines. Planes of
    wings whose roofs touch, with the same downslope direction, slope within ``tol_slope`` and height within
    ``tol_z`` where the roofs meet, are one plane: the smaller wing adopts the larger wing's plane exactly.
    Works on a list of roofgeom.Wing (returns a modified copy)."""
    roofgeom, fusion = _pm()
    shapely, Polygon, MultiPoint, Point, unary_union = _shp()
    ws = [copy.deepcopy(w) for w in wings]
    ridge_pairs = _run_to_host_ridge(ws)
    _grow_to_outline(ws)
    order = sorted(range(len(ws)), key=lambda k: -ws[k].length * ws[k].width)
    outlines = [w.roof_outline() for w in ws]
    for ai in range(len(order)):
        i = order[ai]
        for j in order[ai + 1:]:
            if outlines[i].distance(outlines[j]) > 0.35:
                continue
            Pi, Pj = ws[i].planes(), ws[j].planes()
            for (ki, sfi, hfi, _wi) in _plane_params(ws[i]):
                for (kj, sfj, hfj, wj) in _plane_params(ws[j]):
                    pi, pj = Pi[ki], Pj[kj]
                    if math.hypot(pi[0] - pj[0], pi[1] - pj[1]) > tol_slope:
                        continue
                    if math.hypot(pi[0], pi[1]) < 0.05:
                        continue
                    # height difference where the two roofs meet: at the middle of the overlap / closest points
                    inter = outlines[i].buffer(0.2).intersection(outlines[j].buffer(0.2))
                    if inter.is_empty:
                        continue
                    c = inter.centroid
                    if abs(roofgeom.plane_z(pi, c.x, c.y) - roofgeom.plane_z(pj, c.x, c.y)) > tol_z:
                        continue
                    # adopt i's plane in j: same slope, plane through i's height at j's wall point
                    setattr(ws[j], sfj, float(math.hypot(pi[0], pi[1])))
                    wp = ws[j].to_world([wj[0]], [wj[1]])[0]
                    setattr(ws[j], hfj, float(roofgeom.plane_z(pi, wp[0], wp[1])))
                    Pj = ws[j].planes()
    _equalize_ridges(ws, ridge_pairs)
    return ws


# ---------------------------------------------------------------------------------------------- observations / fit

class _Lite:
    """Outline-only stand-in for BuildingModel (the fit only needs outlines for outline observations)."""

    def __init__(self, wings):
        shapely, Polygon, MultiPoint, Point, unary_union = _shp()
        self._wings = wings
        self._ro = unary_union([w.roof_outline() for w in wings])
        self._fp = unary_union([w.wall_polygon() for w in wings if not w.roof_only])

    def roof_outline(self):
        return self._ro

    def footprint(self):
        return self._fp


def _make_predictor():
    """fusion.Predictor with (a) cell-mean roof_z for raster observations, (b) outline-only models when the
    observations need nothing else (about 8x faster)."""
    roofgeom, fusion = _pm()

    class _Pred(fusion.Predictor):
        def __init__(self, obs):
            super().__init__(obs)
            self._lite = all(o.target in ("roof_z", "outline") for o in obs)

        def _model(self, wings):
            if self._lite:
                if self._cur is None or self._cur[0] is not wings:
                    self._cur = [wings, _Lite(wings), None]
                return self._cur[1]
            return super()._model(wings)

        def residuals(self, wings, nuis, with_meta=False):
            """roof_z rows are computed here (cell means for rrasters; points the model roof does not cover get the
            extended planes' height plus the distance to the roof, so the cost is continuous across a roof edge);
            every other observation goes to fusion's own code."""
            z_idx = [k for k, o in enumerate(self.obs) if o.target == "roof_z"]
            o_idx = [k for k, o in enumerate(self.obs) if o.target == "outline"]
            other = [k for k in range(len(self.obs)) if k not in z_idx and k not in o_idx]
            saved = self.obs
            if other:
                self.obs = [saved[k] for k in other]
                try:
                    r, own = super().residuals(wings, nuis)
                finally:
                    self.obs = saved
                rows = [np.asarray(r, float)]
                owner = [np.array([other[i] for i in own], int)]
            else:
                self._cur = None
                rows, owner = [], []
            import shapely
            from shapely.ops import unary_union
            outline = None
            for k in o_idx:                                     # vectorised copy of fusion's outline residual
                o = saved[k]
                samp, infl = self._cache[id(o)]
                sh = o.raw.get("shift")
                if sh:
                    samp = samp + np.array([nuis.get(f"shift.{sh}.dx", 0.0), nuis.get(f"shift.{sh}.dy", 0.0)])
                model = self._model(wings)
                geom = model.roof_outline() if o.raw.get("which", "roof_outline") == "roof_outline" else model.footprint()
                d = shapely.distance(geom.boundary, shapely.points(samp))
                inside = shapely.contains_xy(geom, samp[:, 0], samp[:, 1])
                rr = np.where(inside, -d, d) / (o.sigma * infl)
                rows.append(rr)
                owner.append(np.full(len(rr), k, int))
            for k in z_idx:
                o = saved[k]
                pts = np.asarray(o.raw["points"], float)
                z = _surface_cells(wings, pts[:, :2], o.raw.get("cell_m"))
                out = np.isnan(z)
                rr = np.empty(len(z))
                rr[~out] = (z[~out] - pts[~out, 2]) / o.sigma
                if out.any():
                    if outline is None:
                        outline = unary_union([w.roof_outline() for w in wings])
                    d = shapely.distance(outline, shapely.points(pts[out, :2])) / float(o.raw.get("outside_sigma", 0.5))
                    ze = _surface_ext(wings, pts[out, :2])
                    dz = (ze - pts[out, 2]) / o.sigma
                    rr[out] = np.clip(dz, -8, 8) + d          # continuous at the roof edge (d = 0 there)
                rows.append(rr)
                owner.append(np.full(len(rr), k, int))
            return np.concatenate(rows), np.concatenate(owner)

    return _Pred


def _surface_cells(wings, xy, cell_m, n=3):
    """Mean model height over a cell_m x cell_m cell centred at each xy (n x n sub-samples; NaN where the model
    has no roof in more than half of the cell)."""
    if not cell_m:
        return _surface(wings, xy)
    off = (np.arange(n) + 0.5) / n * cell_m - cell_m / 2.0
    ox, oy = np.meshgrid(off, off)
    ox, oy = ox.ravel(), oy.ravel()
    xy = np.asarray(xy, float)
    sub = np.stack([xy[:, 0][:, None] + ox[None, :], xy[:, 1][:, None] + oy[None, :]], axis=-1).reshape(-1, 2)
    z = _surface(wings, sub).reshape(len(xy), n * n)
    cnt = np.isfinite(z).sum(axis=1)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)          # all-NaN cells are handled below
        m = np.nanmean(z, axis=1)
    m[cnt < (n * n) / 2.0] = np.nan
    return m


def _surface_ext(wings, xy):
    """Height at points outside every roof: the nearest wing's planes extended past its roof outline (lower envelope
    of that wing), so the cost is continuous where a point crosses a roof edge. Ties go to the higher wing."""
    import shapely
    xy = np.atleast_2d(np.asarray(xy, float))
    pts = shapely.points(xy)
    zs, ds = [], []
    for w in wings:
        P = np.array(w.planes())
        zs.append((xy[:, :1] * P[:, 0] + xy[:, 1:2] * P[:, 1] + P[:, 2]).min(axis=1))
        ro = w.roof_outline()
        ds.append(shapely.distance(ro, pts) if not ro.is_empty else np.full(len(xy), np.inf))
    zs, ds = np.stack(zs), np.stack(ds)
    dmin = ds.min(axis=0)
    near = ds <= dmin + 1e-6
    return np.where(near, zs, -np.inf).max(axis=0)


def _surface(wings, xy):
    zs = np.stack([w.surface_z(xy) for w in wings])
    with np.errstate(all="ignore"):
        allnan = np.all(np.isnan(zs), axis=0)
        z = np.nanmax(np.where(np.isnan(zs), -np.inf, zs), axis=0)
    z[allnan] = np.nan
    return z


def _strip(wing_dict):
    return {k: v for k, v in wing_dict.items() if not k.startswith("_")}


def _free_params(wings, ties_groups):
    """Free parameter names for a wing list, and the tie groups (shared pitches)."""
    free = []
    for w in wings:
        wid, t = w["id"], w["type"]
        free += [f"{wid}.cx", f"{wid}.cy", f"{wid}.length", f"{wid}.eave_height"]
        if t != "flat":
            free += [f"{wid}.width", f"{wid}.pitch"]
        else:
            free += [f"{wid}.width"]
        if t in ("gable", "hip") and abs(w.get("eave_height_b", w["eave_height"]) - w["eave_height"]) > 0.06:
            free.append(f"{wid}.eave_height_b")
        if t in ("gable", "hip") and f"{wid}.pitch_b" in {n for g in ties_groups for n in g}:
            pass
        elif t in ("gable", "hip") and w.get("pitch_b") is not None and abs(w["pitch_b"] - w["pitch"]) > PITCH_TIE:
            free.append(f"{wid}.pitch_b")
    return free


def _pitch_ties(wings, forced=None):
    """Tie groups: wings whose pitches are within PITCH_TIE share one pitch (all sides, hip ends)."""
    items = []   # (name, value)
    for w in wings:
        if w["type"] == "flat":
            continue
        items.append((f"{w['id']}.pitch", w["pitch"]))
        if w["type"] in ("gable", "hip") and w.get("pitch_b") is not None:
            items.append((f"{w['id']}.pitch_b", w["pitch_b"]))
        if w["type"] == "hip":
            items.append((f"{w['id']}.end_pitch", w.get("end_pitch", w["pitch"])))
    if not items:
        return []
    items.sort(key=lambda t: t[1])
    groups, cur = [], [items[0]]
    for it in items[1:]:
        if it[1] - cur[-1][1] <= PITCH_TIE or (forced and forced == "all"):
            cur.append(it)
        else:
            groups.append(cur)
            cur = [it]
    groups.append(cur)
    ties = [[n for n, _ in g] for g in groups if len(g) > 1]
    return ties


def _cross_wing_id(wings):
    """Id of the cross gable (the sloped wing across the biggest sloped wing's ridge), or None."""
    sl = [w for w in wings if w["type"] in ("gable", "hip")]
    if len(sl) < 2:
        return None
    main = max(sl, key=lambda w: w["length"] * w["width"])
    mu = np.array([math.sin(math.radians(main["azimuth"])), math.cos(math.radians(main["azimuth"]))])
    best = None
    for w in sl:
        if w is main:
            continue
        wu = np.array([math.sin(math.radians(w["azimuth"])), math.cos(math.radians(w["azimuth"]))])
        if abs(float(mu @ wu)) < 0.35 and (best is None or w["length"] * w["width"] > best["length"] * best["width"]):
            best = w
    return None if best is None else best["id"]


def _spec_for(wings, forced_ties=None, level_eaves=False):
    ws = [_strip(w) for w in wings]
    ties = _pitch_ties(wings, forced_ties)
    level_id = _cross_wing_id(wings) if level_eaves else None
    for w, w0 in zip(ws, wings):
        # a tied pitch_b must exist on the wing for fusion to read it
        if w["type"] in ("gable", "hip") and w.get("pitch_b") is None:
            w["pitch_b"] = w["pitch"]
    # pitches in a tie start at their group mean
    for g in ties:
        vals = []
        for name in g:
            wid, f = name.split(".", 1)
            wd = next(x for x in ws if x["id"] == wid)
            vals.append(wd.get(f, wd["pitch"]) if wd.get(f) is not None else wd["pitch"])
        m = float(np.mean(vals))
        for name in g:
            wid, f = name.split(".", 1)
            wd = next(x for x in ws if x["id"] == wid)
            wd[f] = m
    free = _free_params(wings, ties)
    if level_id is not None:                         # owner fact: the garage eave line is level (both sides at one height)
        wd = next(x for x in ws if x["id"] == level_id)
        wd["eave_height"] = wd["eave_height_b"] = (wd["eave_height"] + wd.get("eave_height_b", wd["eave_height"])) / 2.0
        free = [n for n in free if n != f"{level_id}.eave_height_b"]
        if f"{level_id}.eave_height" not in free:
            free.append(f"{level_id}.eave_height")
        ties = ties + [[f"{level_id}.eave_height", f"{level_id}.eave_height_b"]]
    # tied names that are not free yet: make the first one free (fusion needs a free name for the group)
    for g in ties:
        if not any(n in free for n in g):
            free.append(g[0])
    return {"wings": ws, "free": free, "ties": ties}


def _obs_list(points, outline, z_sigma, outline_sigma, cell_m, extra, outline_is):
    obs = []
    if len(points):
        o = {"target": "roof_z", "points": np.asarray(points, float)[:, :3].tolist(), "sigma": z_sigma,
             "source": "surface points", "kind": "lidar" if not cell_m else "dsm"}
        if cell_m:
            o["cell_m"] = float(cell_m)
        obs.append(o)
    if outline is not None and outline_sigma:
        ring = [list(c) for c in list(outline.exterior.coords)[:-1]]
        obs.append({"target": "outline", "which": "roof_outline" if outline_is == "roof" else "footprint",
                    "polygon": ring, "sigma": outline_sigma, "source": "building outline", "kind": "outline"})
    obs.extend(extra or [])
    return obs


def _prepare(observations):
    roofgeom, fusion = _pm()
    return fusion.prepare(fusion.active(observations))


def _residual_vector(wing_dicts, pred_cls, obs_prepared, clip=None):
    roofgeom, fusion = _pm()
    wings = _wings_from_dicts(wing_dicts, clip)
    pred = pred_cls(obs_prepared)
    r, own = pred.residuals(wings, {})
    return r


def _screen_cost(wing_dicts, pred_cls, obs_prepared, k_params, n_eff, clip=None):
    """Quick cost of a candidate at its initial parameters: sum of min(r^2, 16) + BIC penalty."""
    r = _residual_vector(wing_dicts, pred_cls, obs_prepared, clip)
    return float(np.sum(np.minimum(r * r, 16.0))) + k_params * math.log(max(n_eff, 10))


def _build(wings):
    """roofgeom.build with a retry: polygon overlays of exactly degenerate wing layouts (coincident edges) can fail
    in GEOS; a 0.1 mm nudge of the wing centres cures it."""
    roofgeom, fusion = _pm()
    last = None
    for k in range(4):
        try:
            return roofgeom.build(wings)
        except Exception as e:      # shapely.errors.GEOSException
            last = e
            wings = [copy.deepcopy(w) for w in wings]
            for i, w in enumerate(wings):
                w.cx += 1e-4 * (k + 1) * (1 if i % 2 == 0 else -1)
                w.cy += 1e-4 * (k + 1) * (1 if i % 3 == 0 else -1)
    raise last


def _fit_candidate(wing_dicts, observations, max_iter=22, mc=0, forced_ties=None, priors=None, clip=None, level_eaves=False):
    roofgeom, fusion = _pm()
    spec = _spec_for(wing_dicts, forced_ties, level_eaves)
    pri = {}
    for w in spec["wings"] if GEOM_PRIOR_M else ():
        for f in ("cx", "cy", "length", "width"):          # weak: only keeps parameters the data cannot see in place
            pri[f"{w['id']}.{f}"] = {"value": float(w[f]), "sigma": GEOM_PRIOR_M}
    pri.update(priors or {})
    spec["priors"] = pri
    spec_wings = spec["wings"]
    spec = dict(spec, wings=_wings_from_dicts(spec_wings, clip))
    fusion._GROUND = None
    orig, orig_build = fusion.Predictor, fusion.build
    fusion.Predictor = _make_predictor()
    rec = {"on": False, "n": 0, "models": []}                            # the Monte-Carlo models, kept for per-edge sigmas

    def _rec_build(wings):
        if rec["on"] and rec["n"] < mc:
            rec["n"] += 1
            try:
                m_ = _build(snap_coplanar_wings(wings))
            except Exception:
                raise
            rec["models"].append(m_)
            return m_
        return _build(snap_coplanar_wings(wings))                         # shared planes are one plane
    fusion.build = _rec_build
    rng0 = np.random.default_rng

    def _rng(*a, **k):
        rec["on"] = True                                                  # fusion draws its samples next
        return rng0(*a, **k)
    np.random.default_rng = _rng if mc else rng0
    pinv0 = np.linalg.pinv
    np.linalg.pinv = lambda a, *args, **kw: pinv0(a, rcond=COV_RCOND, hermitian=True)   # truncated: unseen directions stay put
    try:
        res = fusion._fit_once(spec, fusion.active(observations), max_iter=max_iter, robust=True, mc_samples=mc)
    finally:
        fusion.Predictor, fusion.build = orig, orig_build
        np.linalg.pinv = pinv0
        np.random.default_rng = rng0
    res["_spec"] = dict(spec, wings=spec_wings)
    res["_mc_models"] = rec["models"]
    return res


# ---------------------------------------------------------------------------------------------- result

@dataclass
class WingsResult:
    ok: bool
    reason: str = ""
    mode: str = "lidar"
    wings: List[dict] = field(default_factory=list)
    spec: dict = field(default_factory=dict)
    params: dict = field(default_factory=dict)
    lines: Optional[Dict[str, dict]] = None       # None = unknown (never zeros)
    area_m2: Optional[float] = None
    plan_area_m2: Optional[float] = None
    pitch_in12: Optional[float] = None
    gates: dict = field(default_factory=dict)
    candidates: List[dict] = field(default_factory=list)
    checks: List[dict] = field(default_factory=list)   # owner-fact checks
    fit: dict = field(default_factory=dict)
    model: object = None
    mc_models: list = field(default_factory=list)   # models built from the parameter covariance (per-edge sigma)
    notes: List[str] = field(default_factory=list)

    @property
    def usable(self):
        """Fit converged and passed gate G3: the lines may replace the raster / solid lines."""
        return bool(self.ok and self.gates.get("G3", {}).get("pass") and self.lines)

    # ---- exports ----------------------------------------------------------------------------------
    def to_spec(self):
        """Blender-Suite ``spec.json`` (wings + free + ties) of the fitted model."""
        return {"wings": [_strip(w) for w in self.wings], "free": self.spec.get("free", []),
                "ties": self.spec.get("ties", []), "source": "roofmeasure.wings",
                "note": "wings fitted to surface points and the building outline; frame: local ENU metres, z = 0 at the ground"}

    def edge_table(self, kind="valley"):
        """Each piece of one line kind with its end points (x, y, z in the roof.json frame, m), length and 1 sigma.

        Sigma per piece: the spread of the same piece (same pair of wings, nearest mid point) over the Monte-Carlo models of the
        fit covariance, plus the placement of its two ends (``END_SIGMA_M``) and its share of the outline sigma. ``presence`` is the
        share of the models in which the piece exists at all."""
        k_ = _KIND_KEY.get(kind, kind)
        if self.model is None:
            return []
        def key(m, e):
            w_of = {f.id: set(f.wings) for f in m.facets}
            return frozenset().union(*[w_of.get(f, set()) for f in e.facets]) if e.facets else frozenset()
        def mid(e):
            return (np.asarray(e.p0, float) + np.asarray(e.p1, float)) / 2.0
        base = [e for e in real_edges(self.model, (k_,)) if e.length >= MIN_PIECE_M.get(kind, 0.0)]
        total = sum(e.length for e in base) or 1.0
        lt = (self.lines or {}).get(kind, {}).get("sigmaParts", {})
        out = []
        for e in sorted(base, key=lambda e: -e.length):
            kb, mb = key(self.model, e), mid(e)
            vals = []
            for m in self.mc_models:
                best, bd = None, 1.5
                for f in m.edges:
                    if f.kind != k_ or key(m, f) != kb:
                        continue
                    d = float(np.linalg.norm(mid(f)[:2] - mb[:2]))
                    if d < bd:
                        best, bd = f, d
                vals.append(best.length if best is not None else float("nan"))
            v = np.array(vals, float)
            ok = v[np.isfinite(v)]
            fit_s = float(1.4826 * np.median(np.abs(ok - np.median(ok)))) if len(ok) >= 5 else float("nan")
            share = e.length / total
            parts = [0.0 if not np.isfinite(fit_s) else fit_s, END_SIGMA_M * math.sqrt(2.0),
                     float(lt.get("outline", 0.0)) * share, float(lt.get("topology", 0.0)) * share]
            sg = math.sqrt(sum(x * x for x in parts))
            out.append({"kind": kind, "wings": sorted(kb), "start": [round(float(x), 3) for x in e.p0],
                        "end": [round(float(x), 3) for x in e.p1], "lengthM": round(float(e.length), 3),
                        "lengthFt": round(float(e.length) / FT, 2), "sigmaM": round(sg, 3), "sigmaFt": round(sg / FT, 2),
                        "presence": round(float(len(ok)) / max(len(vals), 1), 2) if vals else None,
                        "label": (self.lines or {}).get(kind, {}).get("label", "Inferred (desk)")})
        return out

    def to_model_json(self):
        """Blender-Suite ``model.json`` (facets, walls, edges, wings) for ``pm.py blender``."""
        roofgeom, fusion = _pm()
        return roofgeom.to_mesh_json(self.model)

    def write_spec(self, folder, name="spec.json"):
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            json.dump(self.to_spec(), f, indent=1)
        with open(os.path.join(folder, "model.json"), "w", encoding="utf-8") as f:
            json.dump(self.to_model_json(), f)
        return folder

    def summary(self):
        out = {"ok": self.ok, "usable": self.usable, "reason": self.reason, "mode": self.mode,
               "wings": [{"id": w["id"], "type": w["type"], "azimuth": round(w["azimuth"], 1),
                          "length": round(w["length"], 2), "width": round(w["width"], 2)} for w in self.wings],
               "areaM2": None if self.area_m2 is None else round(self.area_m2, 2),
               "pitchIn12": None if self.pitch_in12 is None else round(self.pitch_in12, 2),
               "gates": self.gates, "checks": self.checks, "notes": self.notes}
        if self.lines:
            out["lines"] = {k: ({kk: vv for kk, vv in v.items()} if v else None) for k, v in self.lines.items()}
        return out


# ---------------------------------------------------------------------------------------------- lines and sigma

# pieces shorter than this are fit noise where a hip / valley line meets the outline or two ridges meet (a 0.1 m height
# error over a 6/12 slope is 0.2 m of line): eave / rake under 0.4 m and wall flashing under 0.6 m are not counted
MIN_PIECE_M = {"eave": 0.4, "rake": 0.4, "step_flashing": 0.6, "headwall": 0.6, "transition": 0.6}
END_SIGMA_M = 0.15       # m: placement of one end of an interior line (a plane crossing: one lidar height error / slope)
INTERIOR_KINDS = ("ridge", "hip", "valley", "step_flashing", "headwall", "transition")


# a short piece of wall flashing where the step is small is the height mismatch of two roofs that meet at a ridge or a corner
# (a 0.2 m ridge difference over a gable end), not a roof meeting a wall: the desk lines drop these too (under 1.5 m and under 0.5 m)
STEP_ARTIFACT_M = 1.5
STEP_ARTIFACT_H = 0.5


def _step_height(model, e, d=0.15):
    """Height of the step across a flashing edge, from the top surface a little way to each side (NaN: not known)."""
    p0, p1 = np.asarray(e.p0[:2], float), np.asarray(e.p1[:2], float)
    t = p1 - p0
    n = np.hypot(*t)
    if n < 1e-9:
        return float("nan")
    nrm = np.array([-t[1], t[0]]) / n
    mid = (p0 + p1) / 2
    z = model.surface_z(np.array([mid + nrm * d, mid - nrm * d]))
    ze = (float(e.p0[2]) + float(e.p1[2])) / 2.0          # the edge itself sits on the lower roof
    ok = np.isfinite(z)
    return float(np.max(np.abs(z[ok] - ze))) if ok.any() else float("nan")


def real_edges(model, kinds=None):
    """The model's edges without the step artifacts (short, low wall flashing); ``kinds`` limits the result."""
    out = []
    for e in model.edges:
        if kinds is not None and e.kind not in kinds:
            continue
        if e.kind in ("headwall", "sidewall") and e.length < STEP_ARTIFACT_M:
            h = _step_height(model, e)
            if np.isfinite(h) and h < STEP_ARTIFACT_H:
                continue
        out.append(e)
    return out


def _line_table(model, sig, label, parts=None):
    """Every line from the exact wing geometry: total length, 1-sigma (fit covariance by Monte Carlo, outline
    position, spread between near-equal topologies, and for interior lines the placement of each end), the label."""
    out = {}
    for kind in LINE_KINDS:
        k_ = _KIND_KEY.get(kind, kind)
        keep = [e for e in real_edges(model, (k_,)) if e.length >= MIN_PIECE_M.get(kind, 0.0)]
        v = sum(e.length for e in keep)
        n = len(keep)
        comp = {"fit": float(sig.get("edge." + k_, 0.0))}
        for name, d in (parts or {}).items():
            comp[name] = float(d.get(kind, 0.0))
        if kind in INTERIOR_KINDS:
            comp["ends"] = END_SIGMA_M * math.sqrt(2.0 * n)
        s = math.sqrt(sum(x * x for x in comp.values()))
        out[kind] = {"lengthM": round(float(v), 3), "lengthFt": round(float(v) / FT, 1), "sigmaM": round(s, 3),
                     "sigmaFt": round(s / FT, 1), "count": n, "label": label,
                     "absent": n == 0,           # computed from a model that passed its gates: none of this line, not "unknown"
                     "sigmaParts": {k: round(x, 3) for k, x in comp.items()}}
    return out


# ---------------------------------------------------------------------------------------------- owner facts

def facts_checks(wings, model, facts):
    """Owner-fact table: [{fact, expected, found, status}] and a penalty (BIC units) for the ones that differ.
    Keys follow the Missoula ``owner-facts.json``."""
    rows, pen = [], 0.0
    if not facts:
        return rows, pen
    roofgeom, fusion = _pm()
    ws = [w for w in model.wings]
    if not ws:
        return rows, pen

    def ridge_h(w):
        return w.eave_height + roofgeom._ridge_rise(w)
    sloped = [w for w in ws if w.type in ("gable", "hip")]
    main = max(sloped, key=lambda w: w.length * w.width) if sloped else None
    garage = None
    if main is not None:
        mu = main.u
        for w in sloped:
            if w is main:
                continue
            perp = abs(float(mu @ w.u)) < 0.35
            if perp and (garage is None or w.length * w.width > garage.length * garage.width):
                garage = w
    wings_of = {f.id: set(f.wings) for f in model.facets}

    def at(e, wing):            # the edge touches a facet of this wing
        return wing is not None and any(wing.id in wings_of.get(f, ()) for f in e.facets)
    valleys = [e for e in model.edges if e.kind == "valley" and e.length >= 0.5 and at(e, garage)]   # not a corner sliver

    def add(fact, expected, found, ok, weight=30.0):
        nonlocal pen
        rows.append({"fact": fact, "expected": expected, "found": found, "status": "matches" if ok else "differs"})
        if not ok:
            pen += weight
    if facts.get("garageAttached") and (facts.get("garageGableFacesStreet") or facts.get("garageTiesInWithValleys")):
        add("garage is a cross gable of the main roof", "a gable wing across the main ridge",
            "none" if garage is None else f"wing {garage.id}", garage is not None)
    if garage is not None and facts.get("garageRoofLowerThanHouse") is not None:
        d = ridge_h(main) - ridge_h(garage)
        add("garage ridge lower than the house ridge", "lower", f"{d:+.2f} m", (d > 0.05) == bool(facts["garageRoofLowerThanHouse"]), 10.0)
    if facts.get("garageTiesInWithValleys"):
        add("garage ties in with valleys (two)", ">= 2 valley lines", f"{len(valleys)}", len(valleys) >= 2)
    if facts.get("frontFacesDeg") is not None and garage is not None and facts.get("garageGableFacesStreet"):
        # the garage gable end faces the street: ridge bearing equals the front-facing bearing (mod 180)
        d = abs(_wrap(garage.azimuth - float(facts["frontFacesDeg"]), 180.0))
        add("garage gable faces the street", f"ridge bearing = {facts['frontFacesDeg']:.0f} deg (mod 180)",
            f"{garage.azimuth % 180:.0f} deg", d <= 20.0, 15.0)
    if facts.get("frontFacesDeg") is not None and facts.get("mainRidgeParallelToStreet") and main is not None:
        d = abs(_wrap(main.azimuth - float(facts["frontFacesDeg"]) - 90.0, 180.0))
        add("main ridge parallel to the street", f"ridge bearing = {(float(facts['frontFacesDeg']) + 90) % 180:.0f} deg",
            f"{main.azimuth % 180:.0f} deg", d <= 20.0, 15.0)
    # a cross gable ties in with valleys, never with a wall: no wall flashing wanted where valleys are expected
    if facts.get("garageTiesInWithValleys"):
        flash = sum(e.length for e in real_edges(model, ("headwall", "sidewall")) if at(e, garage))
        add("no wall flashing at the garage tie-in", "0 ft", f"{flash / FT:.1f} ft", flash < 0.6, 10.0)
    return rows, pen


# ---------------------------------------------------------------------------------------------- the main call

def _dedupe_wings(cands):
    seen, out = set(), []
    for c in cands:
        key = tuple((w["type"], round(w["cx"], 1), round(w["cy"], 1), round(w["length"], 1), round(w["width"], 1),
                     round(w["azimuth"], 0)) for w in sorted(c, key=lambda w: (w["cx"], w["cy"])))
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


def propose(planes, outline, facts=None, ovh=DEFAULT_OVERHANG, adj_m=None):
    """Wing structures from fitted planes: one entry per structure (an opposite plane pair -> gable, with hip
    variants when end planes exist; a lone plane -> shed; a flat plane -> flat), each a list of alternative wing
    dicts (plane-extent variants). Returns (structures, theta)."""
    facts = facts or {}
    theta = roof_axis_deg(planes, outline)
    sloped = [p for p in planes if p.slope >= 0.12 and p.n >= 4]
    flat = [p for p in planes if p.slope < 0.12 and p.n >= 8]
    sp = adj_m or 1.4
    pair_opts = []      # one entry per structure: list of alternative wing dicts
    used_end = set()
    paired = set()
    pairs = []
    for A, B in itertools.combinations(sloped, 2):
        if _opposite(A, B) and _adjacent(A, B, sp):
            pairs.append((A, B))
    # a plane in several pairs (a long slope shared by two gables) is allowed: wings overlap like solids
    ids = iter(f"W{i}" for i in range(1, 40))
    for A, B in pairs:
        variants = []
        for mode in ("union", "inter", "A", "B", "rect"):
            w = _pair_wing("?", A, B, theta, ovh, mode, outline=outline)
            if w is None:
                continue
            variants.append(w)
        # hip: both end planes exist and touch the ends
        for w in list(variants):
            u, v = _uv(w["azimuth"])
            ends = []
            for P in sloped:
                if P in (A, B) or P.az is None:
                    continue
                dn = np.array([math.sin(math.radians(P.az)), math.cos(math.radians(P.az))])
                if abs(float(dn @ v)) > 0.4:
                    continue
                cen = np.array(P.region.centroid.coords[0])
                # an end plane lies along u beyond the wing's pair planes
                ends.append((float(dn @ u), P))
            # an end plane lies at an end of the pair's ridge: its centre is not inside the pair's own u range
            uA = np.concatenate([_coords(A.region) @ u, _coords(B.region) @ u])
            lo_p, hi_p = float(uA.min()), float(uA.max())
            uc = lambda P_: float(np.array(P_.region.centroid.coords[0]) @ u)
            half_w = 0.5 * w["width"]            # a hip end plane reaches half the wing width in from the end
            plus = [P for s, P in ends if s > 0.6 and uc(P) >= hi_p - half_w]
            minus = [P for s, P in ends if s < -0.6 and uc(P) <= lo_p + half_w]
            if plus and minus and not facts.get("noHips"):
                pe = max(plus, key=lambda p: p.n)
                me = max(minus, key=lambda p: p.n)
                if _adjacent(pe, A, sp) and _adjacent(me, A, sp) or _adjacent(pe, B, sp) and _adjacent(me, B, sp):
                    h = _hip_from_gable(w, pe, me, ovh)
                    if h is not None:
                        variants.append(h)
                        used_end.update([pe.id, me.id])
        # drop variants that are exact duplicates
        pair_opts.append(variants)
        paired.update([A.id, B.id])
    # lone planes: shed (unless an end plane of a hip)
    for P in sloped:
        if P.id in paired or P.id in used_end:
            continue
        if P.region.area < MIN_LONE_PLANE_M2 and (pair_opts or len(sloped) > 1):
            continue            # a small plane with no partner: a tree top, a chimney, a vent stack, not a shed wing
        w = _shed_wing("?", P, theta, ovh)
        if w is not None:
            pair_opts.append([w])
    for P in flat:
        w = _flat_wing("?", P, theta, ovh)
        if w is not None:
            pair_opts.append([w])
    if not pair_opts:
        return [], theta
    return [[_dedupe_variants(v) for v in [vs]][0] for vs in pair_opts], theta


def _dedupe_variants(vs):
    out, seen = [], set()
    for w in vs:
        key = (w["type"], round(w["cx"], 1), round(w["cy"], 1), round(w["length"], 1), round(w["width"], 1))
        if key not in seen:
            seen.add(key)
            out.append(w)
    return out


def extension_options(wings, into=1.2):
    """Cross-gable extensions: one option per wing end that touches (<= 0.6 m) or lies inside the walls of another
    gable / hip wing across it. Returns [(wing index, end, grown wing dict)]: the end lengthened into the host,
    up to the host's ridge line when the end lies inside the host, else by ``into`` metres. The part under the
    host roof is hidden when the extended wing is lower than the host, so the data decide: the caller keeps an
    extension only if the fit residual does not get worse (a closed sliver gap, valleys that run to where the
    planes cross). Takes and returns wing dicts."""
    roofgeom, fusion = _pm()
    shapely, Polygon, MultiPoint, Point, unary_union = _shp()
    ws = [roofgeom.Wing.from_dict(_strip(w)) for w in wings]
    out = []
    for i, w in enumerate(ws):
        if w.type not in ("gable", "hip"):
            continue
        for end in (+1, -1):
            pt = np.array([w.cx, w.cy]) + end * (w.length / 2.0) * w.u
            for j, h in enumerate(ws):
                if i == j or h.type not in ("gable", "hip"):
                    continue
                walls = h.wall_polygon()
                if walls.distance(Point(*pt)) > 0.6:
                    continue
                perp = abs(float(w.u @ h.u)) < 0.35
                inside = walls.buffer(0.05).contains(Point(*pt))
                rel = np.array([h.cx, h.cy]) - np.array([w.cx, w.cy])
                tu = float(rel @ w.u) + _ridge_u_offset(h, w)        # the host's ridge line along this wing's ridge
                cur = w.length / 2.0
                if inside:
                    if not (perp and np.sign(tu) == end and abs(tu) > cur):
                        continue
                    new_half = abs(tu) - w.rake_overhang              # a cross gable's roof runs to the host's ridge
                else:
                    new_half = cur + into                             # a wing butting a wall runs into it

                grow = new_half - cur
                if 0.02 < grow < 0.9 * h.width + 0.5:
                    out.append((i, end, apply_extension(wings[i], end, grow)))
                    break
    return out


def apply_extension(wing, end, grow):
    """Copy of wing dict ``wing`` with its ``end`` (+1 / -1 along u) lengthened by ``grow`` metres."""
    g = dict(wing)
    u = _uv(g["azimuth"])[0]
    g["length"] = g["length"] + grow
    g["cx"] += float(end * grow / 2.0 * u[0])
    g["cy"] += float(end * grow / 2.0 * u[1])
    return g


def _extend_cross(wings, outline=None, into=1.2):
    """All extensions at once (see :func:`extension_options`); returns the changed copy of the wing dict list."""
    out = [dict(w) for w in wings]
    for i, end, g in extension_options(wings, into):
        out[i]["length"] = max(out[i]["length"], g["length"])
        out[i]["cx"], out[i]["cy"] = g["cx"], g["cy"]
    return out


def _ridge_u_offset(host, w):
    """Offset (m, along w.u, from the host's centre) of the host's ridge line."""
    v = host.v
    s = float(abs(v @ w.u))
    # host's ridge is offset by (hA-hB)/(2*pitch) across its width along host.v
    hb = host.eave_height_b if host.eave_height_b is not None else host.eave_height
    pb = host.pitch_b if host.pitch_b is not None else host.pitch
    off_v = (host.eave_height - hb) / (host.pitch + pb) if (host.pitch + pb) > 1e-6 else 0.0
    vec = off_v * host.v
    return float(vec @ w.u)


def _visible_area(wings, idx, step=0.25, tol=0.12):
    """Plan area (m2) where wing ``idx`` is the top surface of the building by more than ``tol`` (12 cm, about one lidar
    height sigma) over every other wing: a copy of a neighbour's plane, or a plane that differs from it by noise,
    shows nothing of its own."""
    w = wings[idx]
    ro = w.roof_outline()
    if ro.is_empty:
        return 0.0
    x0, y0, x1, y1 = ro.bounds
    gx, gy = np.meshgrid(np.arange(x0, x1, step) + step / 2, np.arange(y0, y1, step) + step / 2)
    xy = np.column_stack([gx.ravel(), gy.ravel()])
    zi = w.surface_z(xy)
    others = [o for k, o in enumerate(wings) if k != idx]
    zo = _surface(others, xy) if others else np.full(len(xy), np.nan)
    ok = np.isfinite(zi) & (~np.isfinite(zo) | (zi > zo + tol))      # exclusive: no other wing within 12 cm of it
    return float(ok.sum()) * step * step


def _same_plane(p, q, slope=0.03, dz=0.12):
    """Two fitted planes with the same slope vector and height at their joint centre are one plane."""
    if abs(p.abc[0] - q.abc[0]) > slope or abs(p.abc[1] - q.abc[1]) > slope:
        return False
    pts = [r.xy for r in (p, q) if r.xy is not None and len(r.xy)]
    if not pts:
        return False
    cen = np.vstack(pts).mean(0)[None]
    return abs(float(p.z(cen)[0] - q.z(cen)[0])) <= dz


def _outline_edges(outline, min_len=1.5):
    """Straight exterior outline edges: [(p0, p1, outward unit normal)] (collinear vertices merged)."""
    shapely, Polygon, MultiPoint, Point, unary_union = _shp()
    ring = shapely.geometry.polygon.orient(outline, 1.0).exterior       # counter-clockwise: outward = right of travel
    c = np.asarray(ring.coords)[:-1]
    n = len(c)
    edges = []
    for i in range(n):
        a, b = c[i], c[(i + 1) % n]
        d = b - a
        L = float(np.hypot(*d))
        if L < 1e-6:
            continue
        edges.append([a, b, np.array([d[1], -d[0]]) / L, L])
    merged = []
    for e in edges:
        if merged and abs(float(merged[-1][2][0] * e[2][1] - merged[-1][2][1] * e[2][0])) < 0.05 and float(merged[-1][2] @ e[2]) > 0:
            merged[-1][1] = e[1]
            merged[-1][3] = float(np.hypot(*(e[1] - merged[-1][0])))
        else:
            merged.append(e)
    return [(e[0], e[1], e[2]) for e in merged if e[3] >= min_len]


def _edge_partner_variants(q, wings, outline, theta, ovh):
    """Gable wings that give plane ``q`` its missing partner slope, anchored on the outline: for each straight outline
    edge that faces up the slope of q (outward normal opposite to q's downslope), a wing whose eave is at that
    edge and whose other side is q's own far eave (so q is its other slope, plane for plane). The partner plane
    has q's pitch and the dominant plate height; the fit moves the height and the ridge. This is how a small gable
    wing that the raster sees in only two or three cells (a bay, a cross gable) gets proposed."""
    ovh_e, ovh_r = ovh
    if q.az is None or q.region is None or q.region.is_empty:
        return []
    heights = [w["eave_height"] for w in wings] + [w.get("eave_height_b", w["eave_height"]) for w in wings]
    h_guess = float(np.median(heights)) if heights else 3.0
    CQ = _coords(q.region)
    out = []
    for p0, p1, nrm in _outline_edges(outline):
        beta = (math.degrees(math.atan2(nrm[0], nrm[1])) + 360.0) % 360.0
        if abs(_wrap(beta - (q.az + 180.0), 360.0)) > 15.0:
            continue
        az = _snap_az((beta + 90.0) % 360.0, theta)
        u, v = _uv(az)
        if float(v @ nrm) < 0.9:
            continue
        v_edge = float(p0 @ v)
        v_far = float((CQ @ v).min())
        W = (v_edge - ovh_e) - (v_far + ovh_e)
        if W < 1.5:
            continue
        us = sorted([float(p0 @ u), float(p1 @ u)])
        L = (us[1] - us[0]) - 2 * ovh_r
        if L < 0.8:
            continue
        c = 0.5 * (us[0] + us[1]) * u + 0.5 * ((v_edge - ovh_e) + (v_far + ovh_e)) * v
        wall_far = c - (W / 2.0) * v
        out.append({"id": "?", "type": "gable", "cx": float(c[0]), "cy": float(c[1]), "azimuth": az, "length": float(L),
                    "width": float(W), "eave_height": h_guess, "eave_height_b": float(q.z(wall_far[None])[0]),
                    "pitch": float(q.slope), "pitch_b": float(q.slope), "eave_overhang": ovh_e, "rake_overhang": ovh_r,
                    "_planes": [q.id]})
    return out


def _grow_variants(p, planes, theta, outline, ovh, adj):
    """Wing dicts that could explain the new plane ``p``: a gable with each opposite adjacent plane (all
    plane-extent variants) and a shed."""
    out = []
    for q in planes:
        if _opposite(p, q) and _adjacent(p, q, adj):
            for mode in ("union", "inter", "A", "B", "rect"):
                w = _pair_wing("?", p, q, theta, ovh, mode, outline=outline)
                if w is not None:
                    out.append(w)
    w = _shed_wing("?", p, theta, ovh)
    if w is not None:
        out.append(w)
    return _dedupe_variants(out)


def _fit_roof(points, outline, planes=None, *, mode="lidar", facts=None, z_sigma=None, outline_sigma=0.12,
             cell_m=None, extra_obs=None, outline_is="roof", overhang=DEFAULT_OVERHANG, seed=1, mc=120,
             max_wings=6, verbose=False, top_n=2, label=None, prefilter=True, fit_iters=22, clip_to_outline=True):
    """Fit a wing model to roof surface points and an outline, and read every line off it.

    points  (n, 3) local metres, z above ground (lidar returns on the roof, or 3-ft DSM cell centres);
    outline shapely Polygon or ring (local metres); planes list[PlaneFit] (None: RANSAC on the points);
    mode    "lidar" | "dsm" (sets sigma, cell averaging and the gate G3 tolerance);
    facts   owner facts dict (see :func:`facts_checks`), extra_obs fusion observations (tape / gauge readings:
            their presence makes the lines "Measured"), label overrides the value label.
    Returns a :class:`WingsResult`; ``.lines`` is None when nothing usable could be fitted."""
    shapely, Polygon, MultiPoint, Point, unary_union = _shp()
    roofgeom, fusion = _pm()
    res = WingsResult(ok=False, mode=mode)
    P = np.asarray(points, float)[:, :3] if len(points) else np.zeros((0, 3))
    if outline is not None and not hasattr(outline, "exterior"):
        outline = Polygon(outline).buffer(0)
    if outline is not None and outline.geom_type == "MultiPolygon":
        outline = max(outline.geoms, key=lambda g: g.area)
    zs = z_sigma or Z_SIGMA.get(mode, 0.12)
    if cell_m is None and mode == "dsm":
        cell_m = 0.9144
    ovh = tuple(overhang)
    facts = facts or {}
    if len(P) < 12:
        res.reason = "too few surface points"
        return res
    if prefilter and outline is not None:
        keep = shapely.contains_xy(outline.buffer(0.5), P[:, 0], P[:, 1])
        P = P[keep]
        if len(P) < 12:
            res.reason = "too few surface points inside the outline"
            return res
    sp = _spacing(P)
    if planes is None:
        planes = planes_from_points(P, outline=outline, seed=seed, spacing=sp)
    planes = [p for p in planes if p.region is not None and not p.region.is_empty]
    if not planes:
        res.reason = "no roof plane found"
        return res
    clip = outline.buffer(CLIP_TOL, join_style="mitre", mitre_limit=4.0) if (outline is not None and clip_to_outline) else None
    adj = max(1.4, 2.0 * sp)
    structures, theta = propose(planes, outline, facts, ovh, adj_m=adj)
    extra = list(extra_obs or [])
    observations = _obs_list(P, outline, zs, outline_sigma, cell_m, extra, outline_is)
    obs_prep = _prepare(observations)
    pred_cls = _make_predictor()
    n_eff = len(P) + 8
    area0 = outline.area if outline is not None else MultiPoint([tuple(p) for p in P[:, :2]]).convex_hull.area
    min_pts = max(5, int(round(3.0 * len(P) / max(area0, 1.0))))
    fam_min = max(2, int(round(1.0 * len(P) / max(area0, 1.0))))        # a plane of the known slope needs about 1 m^2 (2 raster cells)

    def renumber(ws):
        ws = [dict(w) for w in ws]
        for i, w in enumerate(ws, 1):
            w["id"] = f"W{i}"
        return ws

    forced_pitch = "all" if facts.get("samePitch") else None      # owner fact: one pitch on the whole roof
    level_eaves = bool(facts.get("garageEavesLevel"))   # owner fact (explicit only): the garage eave line is level

    def cost_of(ws):
        ws = renumber(ws)
        spec = _spec_for(ws, forced_pitch)
        return _screen_cost(ws, pred_cls, obs_prep, len(spec["free"]), n_eff, clip)

    scored = {}

    def remember(ws, c):
        key = tuple(sorted((w["type"], round(w["cx"], 1), round(w["cy"], 1), round(w["length"], 1), round(w["width"], 1),
                            round(w["azimuth"])) for w in ws))
        scored[key] = (c, [dict(w) for w in ws])
        return c

    def extend_greedy(cur, cbest):
        """Cross-gable extensions, one wing end at a time; kept when the residual does not get worse."""
        ext, cext = [dict(w) for w in cur], cbest
        for i, end, g in extension_options(cur):
            trial = list(ext)
            trial[i] = apply_extension(ext[i], end, g["length"] - cur[i]["length"])
            c = cost_of(trial)
            if c <= cext + EXTEND_TOL:
                ext, cext = trial, c
        return ext, cext

    def fit_score(c, cost=None):
        c = renumber(c)
        try:
            r = _fit_candidate(c, observations, max_iter=fit_iters, mc=0, clip=clip, forced_ties=forced_pitch, level_eaves=level_eaves)
            k = len(r["params"])
            wings_obj = snap_coplanar_wings(_wings_from_dicts(r["wings"], clip))
            model = _build(wings_obj)
        except Exception as e:   # pragma: no cover - defensive
            if verbose:
                print("candidate failed:", e)
            return None
        rows, pen = facts_checks(wings_obj, model, facts)
        score = float(r["chi2"]) + k * math.log(max(n_eff, 10)) + pen
        return {"score": score, "chi2": float(r["chi2"]), "k": k, "penalty": pen, "fit": r, "model": model,
                "checks": rows, "start_cost": cost}

    if not structures:
        res.reason = "no wing could be proposed from the planes"
        return res
    # coordinate descent over the plane-extent variants of each structure, then extensions and pruning
    cur = [vs[0] for vs in structures]
    cbest = remember(cur, cost_of(cur))
    for _ in range(2):
        changed = False
        for i, vs in enumerate(structures):
            for v in vs:
                trial = cur[:i] + [v] + cur[i + 1:]
                c = remember(trial, cost_of(trial))
                if c < cbest - 1e-6:
                    cur, cbest, changed = trial, c, True
        if not changed:
            break
    ext, cext = extend_greedy(cur, cbest)
    remember(ext, cext)
    for base in (cur, ext):
        if len(base) > 1:
            for i in range(len(base)):
                trial = base[:i] + base[i + 1:]
                remember(trial, cost_of(trial))
    ranked = sorted(scored.values(), key=lambda t: t[0])
    fitted = [f for f in (fit_score(c, cost) for cost, c in ranked[:top_n + 1]) if f]
    if not fitted:
        res.reason = "no candidate topology could be fitted"
        return res
    fitted.sort(key=lambda t: t["score"])
    best = fitted[0]
    # grow: points the model does not explain (a small plane the segmentation missed, a lower wing) may need a wing
    all_planes = list(planes)
    for rnd in range(MAX_GROW):
        if len(best["fit"]["wings"]) >= max_wings:
            break
        wc = snap_coplanar_wings(_wings_from_dicts(best["fit"]["wings"], clip))
        dz = P[:, 2] - _surface_cells(wc, P[:, :2], cell_m)
        bad = ~np.isfinite(dz) | (np.abs(dz) > max(GROW_DZ_M, 3.0 * zs))
        edge_trials = []
        if outline is not None:
            for q in sorted(all_planes, key=lambda p: -p.n)[:4]:
                if q.slope >= 0.12 and q.n >= min_pts:
                    edge_trials += _edge_partner_variants(q, best["fit"]["wings"], outline, theta, ovh)
        newp = [p for p in planes_from_points(P[bad], outline=outline, seed=seed + 7 + rnd, spacing=sp, min_pts=min_pts)
                if not any(_same_plane(p, q) for q in all_planes)]
        big = [p for p in all_planes if p.n >= 2 * min_pts and p.slope >= 0.12]
        if big and fam_min:
            s0 = float(np.average([p.slope for p in big], weights=[p.n for p in big]))
            newp += family_planes(P[bad], s0, [(theta + 90.0 * k) % 360.0 for k in range(4)], min_pts=fam_min, spacing=sp,
                                  outline=outline, existing=list(all_planes) + newp)
        base = [dict(w) for w in best["fit"]["wings"]]
        trials = [(cost_of(base + [v]), base + [v]) for v in _dedupe_variants(edge_trials)]
        if not newp and not trials:
            break
        for p in newp[:3]:
            p.id = 1000 + 10 * rnd + p.id
            for v in _grow_variants(p, all_planes, theta, outline, ovh, adj):
                trial = base + [v]
                trials.append((cost_of(trial), trial))
        if not trials:
            break
        trials.sort(key=lambda t: t[0])
        new_fits = []
        for c0, trial in trials[:2]:
            e, ce = extend_greedy(trial, c0)
            for cc, ww in ((c0, trial), (ce, e)):
                f = fit_score(ww, cc)
                if f:
                    new_fits.append(f)
        # a wing that shows less than MIN_WING_AREA_M2 of roof is a tree top, a vent or a gutter, not a wing
        new_fits = [f for f in new_fits if _visible_area(snap_coplanar_wings(_wings_from_dicts(f["fit"]["wings"], clip)),
                                                         len(f["fit"]["wings"]) - 1) >= MIN_WING_AREA_M2]
        new_fits.sort(key=lambda t: t["score"])
        if verbose:
            print("grow round", rnd, "best", round(best["score"], 1), "trials",
                  [(round(c, 1), [(w["type"][0], round(w["cx"], 1), round(w["cy"], 1), round(w["length"], 1), round(w["width"], 1)) for w in t[-1:]])
                   for c, t in trials[:6]], "fits", [round(f["score"], 1) for f in new_fits])
        fitted.extend(new_fits)             # rejected ones stay as alternatives: they set the topology sigma
        if new_fits and new_fits[0]["score"] < best["score"] - GROW_ACCEPT:
            fitted.sort(key=lambda t: t["score"])
            best = fitted[0]
            all_planes.extend(newp)
        else:
            break
    # prune: a wing that shows less than MIN_WING_AREA_M2 of roof (tree top, vent stack) is dropped, once
    for _ in range(max_wings):
        wc = snap_coplanar_wings(_wings_from_dicts(best["fit"]["wings"], clip))
        areas = [_visible_area(wc, i) for i in range(len(wc))]
        tiny = [i for i, a in enumerate(areas) if a < MIN_WING_AREA_M2]
        if len(wc) <= 1 or not tiny:
            break
        drop = min(tiny, key=lambda i: areas[i])          # the least visible first, one at a time
        f = fit_score([dict(w) for i, w in enumerate(best["fit"]["wings"]) if i != drop])
        if not f:
            break
        fitted.append(f)
        best = f
    # final fit of the best with Monte-Carlo sigma
    final = _fit_candidate([dict(w) for w in best["fit"]["wings"]], observations, max_iter=fit_iters, mc=mc, clip=clip,
                           forced_ties=forced_pitch, level_eaves=level_eaves)
    wings_obj = snap_coplanar_wings(_wings_from_dicts(final["wings"], clip))
    model = _build(wings_obj)
    # model-selection spread: other topologies within 12 BIC units of the best
    alt_sigma = {}
    near_bic = NEAR_BIC.get(mode, 12.0)
    near = [f for f in fitted if f is not best and f["score"] - best["score"] <= near_bic]
    for kind in LINE_KINDS:
        key = _KIND_KEY.get(kind, kind)
        vals = [best["model"].edge_total(key)] + [f["model"].edge_total(key) for f in near]
        alt_sigma[kind] = (max(vals) - min(vals)) / 2.0 if len(vals) > 1 else 0.0
    measured = any(str(o.get("kind", "")).lower() in ("gauge", "tape") for o in extra)
    lab = label or (LABEL_MEASURED if measured else LABEL_INFERRED)
    res.wings = _with_outlines(wings_obj)
    res.spec = final["_spec"]
    res.params = final["params"]
    res.fit = {k: final[k] for k in ("chi2", "dof", "variance_factor", "iterations", "residuals", "nuisance")}
    res.model = model
    res.mc_models = list(final.get("_mc_models") or [])
    res.area_m2 = float(model.roof_area())
    res.plan_area_m2 = float(model.roof_area_plan())
    meas = model.measurements()
    res.pitch_in12 = float(meas.get("roof.pitch_weighted", 0.0)) * 12.0
    res.candidates = [{"wings": [(w["type"], round(w["azimuth"]), round(w["length"], 1), round(w["width"], 1))
                                 for w in f["fit"]["wings"]], "score": round(f["score"], 1), "chi2": round(f["chi2"], 1),
                       "k": f["k"], "penalty": f["penalty"]} for f in fitted]
    res.checks = best["checks"]
    # gate G3: robust roof_z rms over roof points
    zmodel = _surface_cells(wings_obj, P[:, :2], cell_m)
    dz = P[:, 2] - zmodel
    on = np.isfinite(dz)
    inl = on & (np.abs(dz) <= G3_INLIER_ABS)
    rms = float(np.sqrt(np.mean(dz[inl] ** 2))) if inl.any() else float("inf")
    out_share = 1.0 - float(inl.sum()) / max(len(P), 1)
    tol = G3_RMS_M.get(mode, 0.12)
    g3 = {"rmsM": round(rms, 3), "tolM": tol, "outlierShare": round(out_share, 3), "points": int(len(P)),
          "pass": bool(rms <= tol and out_share <= G3_MAX_OUTLIER_SHARE)}
    conv = {"iterations": final["iterations"], "varianceFactor": round(float(final["variance_factor"]), 2)}
    res.gates = {"G3": g3, "fit": conv}
    outline_sigma_parts = {}
    if clip is not None and outline_sigma:
        lo, hi = {}, {}
        for sgn, store in ((-1.0, lo), (1.0, hi)):
            c2 = outline.buffer(CLIP_TOL + sgn * outline_sigma, join_style="mitre", mitre_limit=4.0)
            w2 = []
            for w in wings_obj:
                w = copy.deepcopy(w)
                w.clip = c2
                w2.append(w)
            try:
                m2 = _build(w2)
                for kind in LINE_KINDS:
                    store[kind] = m2.edge_total(_KIND_KEY.get(kind, kind))
            except Exception:    # pragma: no cover
                pass
        if lo and hi:
            outline_sigma_parts = {kind: abs(hi[kind] - lo[kind]) / 2.0 for kind in LINE_KINDS}
    res.lines = _line_table(model, final["measurement_sigma"], lab,
                            {"outline": outline_sigma_parts, "topology": alt_sigma})
    # G5 (informative, never blocks): the topology is settled when the interior lines are known to a few feet
    worst = {}
    for kind in ("ridge", "hip", "valley"):
        ln = res.lines[kind]
        if ln["sigmaFt"] > max(G5_SIGMA_FT, G5_SIGMA_PCT * ln["lengthFt"]):
            worst[kind] = {"lengthFt": ln["lengthFt"], "sigmaFt": ln["sigmaFt"]}
    res.gates["G5"] = {"pass": not worst, "uncertainLines": worst,
                       "rule": "ridge, hip and valley each known to max(%.0f ft, %.0f%%)" % (G5_SIGMA_FT, 100 * G5_SIGMA_PCT)}
    res.ok = True
    if not g3["pass"]:
        res.reason = "gate G3 failed: roof_z rms %.3f m (tolerance %.2f m), %.0f%% of points off the model" % (
            rms, tol, 100 * out_share)
    return res


def fit_roof(points, outline, planes=None, *, raise_errors=False, **kw):
    """:func:`_fit_roof` that never raises: any failure is a :class:`WingsResult` with ``ok`` False, ``lines`` None
    (unknown, never zero) and the reason. See ``_fit_roof`` (arguments listed below) for the parameters:

    points  (n, 3) local metres, z above ground (lidar returns on the roof, or 3-ft DSM cell centres);
    outline shapely Polygon or ring (local metres); planes list[PlaneFit] (None: RANSAC on the points);
    mode    "lidar" | "dsm" (sets sigma, cell averaging and the gate G3 tolerance);
    facts   owner facts dict (see :func:`facts_checks`), extra_obs fusion observations (tape / gauge readings:
            their presence makes the lines "Measured"), label overrides the value label;
    overhang (eave, rake) metres assumed for the wall lines (default the Blender-Suite 0.45 / 0.30 m);
    outline_sigma position sigma of the outline (m): 0.12 for the city footprint, spacing/2 + 0.15 for a lidar hull.
    """
    try:
        return _fit_roof(points, outline, planes, **kw)
    except Exception as e:   # noqa: BLE001 - the contract is "never raise"
        if raise_errors:
            raise
        r = WingsResult(ok=False, mode=kw.get("mode", "lidar"))
        r.reason = "wings fit failed: %s: %s" % (type(e).__name__, str(e)[:200])
        return r


# ---------------------------------------------------------------------------------------------- Sioux Falls path

_FT_US = 1200.0 / 3937.0
_NON_SURFACE = (2, 3, 4, 5, 7, 9, 18)     # ground, vegetation, noise, water


def to_roof_axes(spec, theta_deg=None):
    """The fitted wings in roof axes, for a joint fitter that wants rectangles in one frame.

    ``spec`` is ``WingsResult.to_spec()`` (or a spec.json). Returns ``{"theta": ..., "origin": [0, 0], "wings": [...]}``.
    ``theta`` is the roof axis angle in degrees, counter-clockwise from east (the longest wing's ridge direction unless given).
    A wing's ``axis`` is ``"u"`` when its ridge runs along that axis and ``"v"`` when it runs across it (a cross gable);
    a wing more than 10 degrees off either is returned with ``axis`` ``"off"`` and its own ``theta``. ``u0, u1, v0, v1`` are the
    roof outline of the wing (walls grown by the eave and rake overhangs) in roof-axes metres (x east, y north rotated by -theta,
    z up above the ground), before clipping to the building outline. ``he`` / ``he_b`` are the eave heights of the +v / -v side
    (the +v side is left of the ridge azimuth) and ``tan`` / ``tan_b`` the rise per run of each side (the fit ties them within
    0.04); ``hip`` is true for a hip wing. ``clipped_outline`` is the wing's roof outline after clipping, in the same axes.
    """
    ws = spec["wings"]
    if not ws:
        return {"theta": 0.0, "origin": [0.0, 0.0], "wings": []}
    main = max(ws, key=lambda w: w["length"] * w["width"])
    th = math.radians(90.0 - main["azimuth"]) if theta_deg is None else math.radians(theta_deg)
    c, s_ = math.cos(th), math.sin(th)
    def to_uv(x, y):
        return (x * c + y * s_, -x * s_ + y * c)
    out = []
    for w in ws:
        a = math.radians(90.0 - w["azimuth"])
        d = (math.degrees(a - th) + 90.0) % 180.0 - 90.0            # ridge direction relative to the roof axis, -90..90
        axis = "u" if abs(d) < 10 else ("v" if abs(abs(d) - 90) < 10 else "off")
        ea, ra = w.get("eave_overhang", DEFAULT_OVERHANG[0]), w.get("rake_overhang", DEFAULT_OVERHANG[1])
        L, W = w["length"] / 2 + ra, w["width"] / 2 + ea
        u, v = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
        corners = [to_uv(w["cx"] + su * L * u[0] + sv * W * v[0], w["cy"] + su * L * u[1] + sv * W * v[1])
                   for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        us = [p[0] for p in corners]; vs = [p[1] for p in corners]
        rec = {"id": w["id"], "type": w["type"], "axis": axis, "u0": min(us), "u1": max(us), "v0": min(vs), "v1": max(vs),
               "he": w["eave_height"], "he_b": w.get("eave_height_b", w["eave_height"]),
               "tan": w["pitch"], "tan_b": w.get("pitch_b", w["pitch"]), "hip": w["type"] in ("hip", "hip_gable"),
               "base_z": w.get("base_z", 0.0)}
        if axis == "off":
            rec["theta"] = math.degrees(a)
        if w.get("outline"):
            rec["clipped_outline"] = [list(to_uv(px, py)) for px, py in w["outline"]]
        out.append(rec)
    return {"theta": math.degrees(th), "origin": [0.0, 0.0], "wings": out}




def city_inputs(model, footprint, lidar_pts, min_height=1.5):
    """Inputs of :func:`fit_roof` for a Sioux Falls house: (points (n, 3), outline Polygon, planes, info).

    model      ``planes.RoofModel`` of the city solid (frame: local metres, z = 0 at the city ground elevation);
    footprint  the city footprint feature (esri JSON, EPSG 32164 feet) = the roof outline (its metadata and
               ``assumptions.overhangM`` say the city outline already is the roof edge);
    lidar_pts  dict from ``lidar.load_points`` / ``fetch_points`` (x_ft, y_ft, z_m, cls)."""
    shapely, Polygon, MultiPoint, Point, unary_union = _shp()
    ox, oy, oz = model.origin_ft
    ring = np.asarray(footprint["geometry"]["rings"][0], float)
    outline = Polygon(np.column_stack([(ring[:, 0] - ox) * _FT_US, (ring[:, 1] - oy) * _FT_US])).buffer(0)
    pts = np.zeros((0, 3))
    if lidar_pts is not None and len(lidar_pts.get("x_ft", [])):
        x = (np.asarray(lidar_pts["x_ft"]) - ox) * _FT_US
        y = (np.asarray(lidar_pts["y_ft"]) - oy) * _FT_US
        z = np.asarray(lidar_pts["z_m"]) - oz * _FT_US
        keep = (z > min_height) & ~np.isin(np.asarray(lidar_pts["cls"]), _NON_SURFACE)
        pts = np.column_stack([x[keep], y[keep], z[keep]])
    planes = planes_from_polygons(city_plane_rows(model), outline)
    n0 = len(pts)
    if n0:
        pts = _on_planes(pts, planes)
    return pts, outline, planes, {"outlineAreaM2": float(outline.area), "pointsBefore": int(n0), "points": int(len(pts)),
                                  "planes": len(planes)}


def _on_planes(pts, planes, above=0.5, below=0.6, grow=0.4):
    """Roof points only: within ``grow`` m of a city plane's polygon and between ``below`` under and ``above`` over
    that plane (canopy, chimneys, a neighbour's tree and ground returns do not enter the fit)."""
    shapely, Polygon, MultiPoint, Point, unary_union = _shp()
    keep = np.zeros(len(pts), bool)
    for p in planes:
        if p.region is None or p.region.is_empty:
            continue
        inside = shapely.contains_xy(p.region.buffer(grow), pts[:, 0], pts[:, 1])
        dz = pts[:, 2] - p.z(pts[:, :2])
        keep |= inside & (dz < above) & (dz > -below)
    return pts[keep]


def fit_city(model, footprint, lidar_pts, **kw):
    """Wing model of a Sioux Falls house from the city planes (proposals), the city footprint (outline, sigma 0.12 m,
    about the 4 in the skill quotes) and the lidar points (heights, sigma 0.10 m). Returns a WingsResult."""
    pts, outline, planes, info = city_inputs(model, footprint, lidar_pts)
    kw.setdefault("mode", "lidar")
    kw.setdefault("outline_sigma", 0.12)
    res = fit_roof(pts, outline, planes=planes, **kw)
    res.notes.append("Sioux Falls: city footprint outline, city solid planes as proposals, USGS 3DEP lidar heights")
    return res


def apply_to_roof_json(doc, res, spec_dir=None, solid_totals_key="edgeTotalsCitySolid", compare_label="city solid",
                       own_label=None):
    """Put the wing lines into a ``roof.json`` document (in place): ``summary.edgeTotals`` becomes the wing lines
    (with sigma and label) when the fit is usable (converged, gate G3 passed); the solid's totals are kept in
    ``summary.edgeTotalsCitySolid``. The roof area, planes and the individual edges stay the skill's own. Adds
    ``wings`` (the model, gates, checks) and flags. Returns True when the wing lines were used."""
    s = doc["summary"]
    block = res.summary()
    if spec_dir and res.ok and res.model is not None:
        res.write_spec(spec_dir)
        block["specDir"] = os.path.basename(spec_dir.rstrip("/\\"))
    doc["wings"] = block
    flags = doc.setdefault("flags", [])
    if not res.usable:
        flags.append({"code": "wings-not-used", "severity": "info",
                      "message": "the wing model was not used for the lines: %s" % (res.reason or "no usable fit")})
        s["linesSource"] = "city-solid"
        return False
    solid = s["edgeTotals"]
    s[solid_totals_key] = solid
    new, diffs = {}, []
    for kind in ("ridge", "hip", "valley", "eave", "rake", "step_flashing", "headwall"):
        w = res.lines[kind]
        old = solid.get(kind, {"lengthFt": 0.0, "lengthM": 0.0, "count": 0})
        new[kind] = {"lengthM": w["lengthM"], "lengthFt": w["lengthFt"], "count": w["count"],
                     "sigmaM": w["sigmaM"], "sigmaFt": w["sigmaFt"], "label": w["label"], "source": "wings",
                     "citySolidFt": old["lengthFt"]}
        if abs(w["lengthFt"] - old["lengthFt"]) > max(3.0, 0.10 * max(old["lengthFt"], w["lengthFt"])):
            diffs.append("%s %.1f ft (wings) against %.1f ft (%s)" % (kind, w["lengthFt"], old["lengthFt"], compare_label))
    for k, v in solid.items():
        new.setdefault(k, dict(v, source="city-solid"))          # 'top' and anything the wing model has no class for
    s["edgeTotals"] = new
    s["linesSource"] = "wings"
    flags.append({"code": "wings-lines", "severity": "info",
                  "message": "ridge, hip, valley, eave, rake and wall-flashing totals come from the fitted wing model "
                             "(roof_z rms %.3f m, gate G3 passed); the roof area, pitches and planes stay the %s's"
                             % (res.gates["G3"]["rmsM"], own_label or compare_label)})
    for q in doc.get("quantities", []) or []:                    # Missoula roof.json: one record per line total
        kind = str(q.get("id", ""))[5:] if str(q.get("id", "")).startswith("line-") else None
        if kind in res.lines and res.lines[kind]["count"]:
            w = res.lines[kind]
            q.update({"value": round(w["lengthFt"], 2), "plusMinus": round(2 * w["sigmaFt"], 2), "sigma": round(w["sigmaFt"], 2),
                      "valueLabel": w["label"].split(" (")[0], "pieces": w["count"],
                      "method": "wing-model fit: a few rectangular roof sections fitted to the 3-ft surface cells and the outline, "
                               "lines read off the exact geometry (roofmeasure/wings.py)"})
    g5 = res.gates.get("G5") or {}
    if g5 and not g5.get("pass"):
        flags.append({"code": "wings-uncertain", "severity": "review",
                      "message": "the wing model is not settled on %s (sigma over %.0f ft or %.0f%%): two or more topologies fit about equally; "
                                 "an owner fact, a tape or the aerial decides" % (
                                     ", ".join("%s %.0f +-%.0f ft" % (k, v["lengthFt"], v["sigmaFt"]) for k, v in g5["uncertainLines"].items()),
                                     G5_SIGMA_FT, 100 * G5_SIGMA_PCT)})
    if diffs:
        flags.append({"code": "wings-disagree", "severity": "review",
                      "message": "the wing model and the %s disagree: " % compare_label + "; ".join(diffs) +
                                 ". The wing model is used; look at the roof on the aerial before relying on either"})
    return True


NON_ROOF_DZ_M = 0.5      # m: a cell this far above or below every desk plane is not roof (tree crown, deck, chimney)


def non_roof_cells(cells, desk_planes, tol=None):
    """Cells that are not on any desk plane (vertical distance over ``tol`` m from all of them): returns (kept cells, dropped mask)."""
    tol = NON_ROOF_DZ_M if tol is None else tol
    cells = np.asarray(cells, float)
    if not desk_planes:
        return cells, np.zeros(len(cells), bool)
    dz = np.min([np.abs(cells[:, 2] - (p["abc"][0] * cells[:, 0] + p["abc"][1] * cells[:, 1] + p["abc"][2]))
                 for p in desk_planes], axis=0)
    drop = dz > tol
    return cells[~drop], drop


def remap_idx(desk_planes, dropped):
    """The desk planes' cell indices after the dropped cells are removed."""
    if not dropped.any():
        return desk_planes
    new = np.cumsum(~dropped) - 1
    out = []
    for p in desk_planes:
        q = dict(p)
        idx = np.asarray(p["idx"], int)
        q["idx"] = new[idx[~dropped[idx]]]
        out.append(q)
    return out


def fit_desk(outline, cells, desk_result, facts=None, cell_m=0.9144, outline_sigma=0.35, **kw):
    """Wing model of a Missoula desk estimate: ``cells`` are the raster cell centres inside the outline (Nx3, local m,
    z above ground: ``mt_pipeline``'s ``P``), ``desk_result`` is ``mt_desk.estimate(F, P)`` (its RANSAC planes are the
    proposals), ``outline`` the (regularised) footprint polygon, ``facts`` the owner facts (``--owner-facts``).
    The state footprint is the roof drip edge, good to about 0.35 m (1 ft) before field tapes. Returns a WingsResult."""
    cells = np.asarray(cells, float)
    cells, dropped = non_roof_cells(cells, desk_result["planes"])
    planes = planes_from_ransac(cells, remap_idx(desk_result["planes"], dropped), spacing=cell_m, outline=outline)
    kw.setdefault("mode", "dsm")
    res = fit_roof(cells, outline, planes=planes, cell_m=cell_m, facts=facts, outline_sigma=outline_sigma, **kw)
    res.notes.append("Missoula desk: 3-ft surface cells (cell means), footprint outline, mt_desk RANSAC planes as proposals")
    if dropped.any():
        res.notes.append("%d cell(s) more than %.1f m off every desk plane (a tree top, a deck, a chimney) were left out of the wing fit"
                         % (int(dropped.sum()), NON_ROOF_DZ_M))
    return res
