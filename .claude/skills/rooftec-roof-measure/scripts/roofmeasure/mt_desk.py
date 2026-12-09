"""Desk estimate of a roof from the state 3-ft surface raster and a building outline (no point cloud).

Pure computation: no network, no files. `estimate(inputs)` takes what `mt_pipeline.gather` collected and
returns the roof as faces that `planes.build_model` turns into planes and edges, the same way it does for
the Sioux Falls city solids, plus the per-plane fit statistics.

Method (all in a local frame: x true east, y true north, metres, z up above the ground):
1. Cells of the surface raster whose centres lie inside the outline (shrunk by 0.6 m, so edge cells that mix
   roof and ground are left out) are split into planes by RANSAC with a 0.12 m tolerance, each plane then
   fitted by least squares. A plane needs 5 cells (about 4 m2) that touch each other.
2. A 0.2 m grid inside the outline is labelled with the plane of the nearest fitted cell, then each pair of
   neighbouring planes has its border moved onto the line where the two planes cross (a ridge, hip or valley)
   unless the roof steps there. Convex pairs keep the lower plane, concave pairs the higher.
3. The labelled regions become polygons that tile the outline exactly (shapely `coverage_simplify` keeps
   shared borders shared). Every polygon corner is then solved to lie on all the planes that meet there and
   on the outline edge it sits on, so the faces share exact 3D corners.
4. Walls are added under every outer edge, and between two faces that meet with a height step, so that
   `planes.build_model` can tell an eave from a roof-to-wall joint.
"""
import math

import numpy as np

try:
    import shapely
    from shapely.geometry import Polygon, MultiPolygon
except ImportError as _e:   # pragma: no cover
    raise ImportError("the Missoula desk estimate needs shapely 2.1 or newer: pip install shapely") from _e

if int(shapely.__version__.split(".")[0]) < 2 or (int(shapely.__version__.split(".")[0]) == 2 and int(shapely.__version__.split(".")[1]) < 1):
    raise ImportError("shapely 2.1 or newer is needed (coverage_simplify); found %s" % shapely.__version__)

CELL_M = 0.9144           # raster cell (3 ft)
ERODE_M = 0.6             # raster cells closer than this to the outline are not used for fitting
RANSAC_TOL_M = 0.12
MIN_CELLS = 5
FINE_M = 0.2
SNAP_BAND_M = 1.8
STEP_LINE_DIST_M = 1.2
MIN_FACE_M2 = 0.8
SIMPLIFY_M = 0.5
MIN_PLANE_CELLS = 8        # a plane fitted on fewer cells is dropped; its area goes to the neighbouring planes
FLAT_DEG = 1.0
TIE_PITCH_DEG = 1.0
STEP_Z_M = 0.35           # two faces whose heights differ by more than this at a corner have a step wall there


# ------------------------------------------------------------------ plane fitting

def _fit(P):
    """Least-squares plane z = a x + b y + c through Nx3 points; returns (a, b, c), rms, covariance of (a, b, c)."""
    A = np.column_stack([P[:, 0], P[:, 1], np.ones(len(P))])
    sol, *_ = np.linalg.lstsq(A, P[:, 2], rcond=None)
    res = P[:, 2] - A @ sol
    dof = max(len(P) - 3, 1)
    s2 = float(res @ res) / dof
    try:
        cov = s2 * np.linalg.inv(A.T @ A)
    except np.linalg.LinAlgError:
        cov = np.full((3, 3), np.inf)
    return sol, float(np.sqrt(float(res @ res) / len(P))), cov


def _components(P, idx, link_m):
    """Connected groups (by distance <= link_m) of the points P[idx]; returns a list of index arrays."""
    idx = np.asarray(idx)
    left = set(range(len(idx)))
    groups = []
    while left:
        seed = left.pop()
        stack, grp = [seed], [seed]
        while stack:
            k = stack.pop()
            d = np.hypot(P[idx[list(left)], 0] - P[idx[k], 0], P[idx[list(left)], 1] - P[idx[k], 1]) if left else []
            near = [m for m, dd in zip(list(left), d) if dd <= link_m]
            for m in near:
                left.discard(m)
                stack.append(m)
                grp.append(m)
        groups.append(idx[grp])
    return groups


def ransac_planes(P, tol=RANSAC_TOL_M, min_cells=MIN_CELLS, seed=1, tries=500, link_m=CELL_M * 1.6):
    """Split points (Nx3, local metres) into planes. Returns a list of dicts: idx (point indices), abc, rms, cov."""
    rng = np.random.default_rng(seed)
    remaining = np.arange(len(P))
    out = []
    while len(remaining) >= min_cells:
        Q = P[remaining]
        best = None
        n = len(Q)
        for _ in range(tries):
            i = int(rng.integers(n))
            d = np.hypot(Q[:, 0] - Q[i, 0], Q[:, 1] - Q[i, 1])
            near = np.argsort(d)[1:9]
            if len(near) < 2:
                break
            j, k = rng.choice(near, 2, replace=False)
            M = np.array([[Q[m, 0], Q[m, 1], 1.0] for m in (i, j, k)])
            if abs(np.linalg.det(M)) < 0.05:
                continue
            abc = np.linalg.solve(M, Q[[i, j, k], 2])
            res = np.abs(Q[:, 2] - (abc[0] * Q[:, 0] + abc[1] * Q[:, 1] + abc[2]))
            cnt = int((res < tol).sum())
            if best is None or cnt > best[0]:
                best = (cnt, abc)
        if best is None or best[0] < min_cells:
            break
        abc = best[1]
        inl = None
        for _ in range(4):
            res = np.abs(Q[:, 2] - (abc[0] * Q[:, 0] + abc[1] * Q[:, 1] + abc[2]))
            inl = np.where(res < tol)[0]
            if len(inl) < min_cells:
                break
            abc, _, _ = _fit(Q[inl])
        if inl is None or len(inl) < min_cells:
            break
        groups = _components(Q, inl, link_m)
        grp = max(groups, key=len)
        if len(grp) < min_cells:
            remaining = np.setdiff1d(remaining, remaining[inl])
            continue
        abc, rms, cov = _fit(Q[grp])
        out.append({"idx": remaining[grp], "abc": abc, "rms": rms, "cov": cov})
        remaining = np.setdiff1d(remaining, remaining[grp])
    return out


def _merge_similar(planes, P, ang_deg=2.0, off_m=0.12):
    """Merge fitted planes with nearly the same normal and offset whose cells touch."""
    changed = True
    while changed:
        changed = False
        for i in range(len(planes)):
            for j in range(i + 1, len(planes)):
                a, b = planes[i]["abc"], planes[j]["abc"]
                na = np.array([-a[0], -a[1], 1.0]) / math.sqrt(1 + a[0] ** 2 + a[1] ** 2)
                nb = np.array([-b[0], -b[1], 1.0]) / math.sqrt(1 + b[0] ** 2 + b[1] ** 2)
                if math.degrees(math.acos(min(1.0, float(na @ nb)))) > ang_deg:
                    continue
                pi, pj = P[planes[i]["idx"]], P[planes[j]["idx"]]
                c = np.vstack([pi, pj]).mean(0)
                if abs((c[0] * a[0] + c[1] * a[1] + a[2]) - c[2]) > off_m or abs((c[0] * b[0] + c[1] * b[1] + b[2]) - c[2]) > off_m:
                    continue
                dmin = np.min(np.hypot(pi[:, None, 0] - pj[None, :, 0], pi[:, None, 1] - pj[None, :, 1]))
                if dmin > CELL_M * 1.6:
                    continue
                idx = np.concatenate([planes[i]["idx"], planes[j]["idx"]])
                abc, rms, cov = _fit(P[idx])
                planes[i] = {"idx": idx, "abc": abc, "rms": rms, "cov": cov}
                del planes[j]
                changed = True
                break
            if changed:
                break
    return planes


def plane_stats(pl):
    """Pitch, azimuth (true north, direction the plane faces = downslope) and the pitch fit quality."""
    a, b, _ = pl["abc"]
    slope = math.hypot(a, b)
    pitch = math.degrees(math.atan(slope))
    az = None if pitch < FLAT_DEG else math.degrees(math.atan2(-a, -b)) % 360.0
    cov = pl["cov"]
    if slope > 1e-6 and np.all(np.isfinite(cov)):
        var_s = (a * a * cov[0, 0] + b * b * cov[1, 1] + 2 * a * b * cov[0, 1]) / (slope * slope)
        se = math.degrees(math.sqrt(max(var_s, 0.0)) / (1 + slope * slope))
    else:
        se = float("nan")
    return {"pitchDeg": pitch, "azimuthDeg": az, "pitchSeDeg": se, "cells": int(len(pl["idx"])), "rmsM": pl["rms"]}


# ------------------------------------------------------------------ labelling

def _fine_grid(F, step=FINE_M, pad=0.4):
    x0, y0, x1, y1 = F.bounds
    xs = np.arange(x0 - pad, x1 + pad + step, step) + step / 2
    ys = np.arange(y0 - pad, y1 + pad + step, step) + step / 2
    X, Y = np.meshgrid(xs, ys)
    inside = shapely.contains_xy(F.buffer(0.3), X, Y)
    return xs, ys, X, Y, inside


def _zp(abc, X, Y):
    return abc[0] * X + abc[1] * Y + abc[2]


def label_grid(F, planes, P):
    """Label every fine cell inside the outline with a plane index (-1 = none). Returns (xs, ys, labels, info)."""
    xs, ys, X, Y, inside = _fine_grid(F)
    lab = np.full(X.shape, -1, dtype=int)
    pts = np.column_stack([X[inside], Y[inside]])
    owner = np.concatenate([[k] * len(pl["idx"]) for k, pl in enumerate(planes)])
    cells = np.concatenate([P[pl["idx"], :2] for pl in planes])
    d2 = (pts[:, None, 0] - cells[None, :, 0]) ** 2 + (pts[:, None, 1] - cells[None, :, 1]) ** 2
    lab[inside] = owner[np.argmin(d2, axis=1)]
    info = {"snapped": [], "steps": []}
    centroid = [P[pl["idx"], :2].mean(0) for pl in planes]
    for _ in range(2):
        pairs = _adjacent_pairs(lab)
        for (i, j), cnt in sorted(pairs.items(), key=lambda kv: -kv[1]):
            if cnt < 4:
                continue
            _snap_pair(lab, X, Y, planes, centroid, i, j, info)
    return xs, ys, lab, info


def _adjacent_pairs(lab):
    pairs = {}
    for a, b in ((lab[:, :-1], lab[:, 1:]), (lab[:-1, :], lab[1:, :])):
        m = (a != b) & (a >= 0) & (b >= 0)
        for u, v in zip(a[m], b[m]):
            k = (int(min(u, v)), int(max(u, v)))
            pairs[k] = pairs.get(k, 0) + 1
    return pairs


def _snap_pair(lab, X, Y, planes, centroid, i, j, info):
    ai, aj = planes[i]["abc"], planes[j]["abc"]
    da, db, dc = ai[0] - aj[0], ai[1] - aj[1], ai[2] - aj[2]
    norm = math.hypot(da, db)
    if norm < 0.03:          # parallel planes: a step or a coplanar split, no line to move the border to
        return
    mi, mj = lab == i, lab == j
    # border cells: cells of one that touch the other
    border = np.zeros(lab.shape, bool)
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        sh_i = np.roll(mi, (dy, dx), (0, 1))
        sh_j = np.roll(mj, (dy, dx), (0, 1))
        border |= (mi & sh_j) | (mj & sh_i)
    if not border.any():
        return
    dist = np.abs(da * X[border] + db * Y[border] + dc) / norm      # distance of the border cells to the crossing line
    if float(np.median(dist)) > STEP_LINE_DIST_M:
        info["steps"].append((i, j))
        return
    # convex (ridge, hip) when plane j rises above plane i on i's side
    ci = centroid[i]
    convex = _zp(aj, ci[0], ci[1]) > _zp(ai, ci[0], ci[1])
    near = _dilate(mi | mj, int(SNAP_BAND_M / FINE_M)) & (mi | mj)
    # restrict to the band around the border
    band = _dilate(border, int(SNAP_BAND_M / FINE_M)) & (mi | mj)
    zi, zj = _zp(ai, X, Y), _zp(aj, X, Y)
    pick_i = (zi <= zj) if convex else (zi >= zj)
    lab[band & pick_i] = i
    lab[band & ~pick_i] = j
    info["snapped"].append((i, j, "convex" if convex else "concave"))
    del near


def _dilate(mask, r):
    out = mask.copy()
    for _ in range(r):
        n = out.copy()
        n[1:, :] |= out[:-1, :]
        n[:-1, :] |= out[1:, :]
        n[:, 1:] |= out[:, :-1]
        n[:, :-1] |= out[:, 1:]
        out = n
    return out


def clean_labels(lab, min_cells):
    """Merge connected label patches smaller than min_cells into the neighbour they share most border with."""
    lab = lab.copy()
    for _ in range(3):
        comps = _label_components(lab)
        changed = False
        for cid, (lbl, cells) in comps.items():
            if len(cells) >= min_cells:
                continue
            counts = {}
            for (r, c) in cells:
                for dr, dc in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    rr, cc = r + dr, c + dc
                    if 0 <= rr < lab.shape[0] and 0 <= cc < lab.shape[1] and lab[rr, cc] >= 0 and lab[rr, cc] != lbl:
                        counts[lab[rr, cc]] = counts.get(lab[rr, cc], 0) + 1
            if counts:
                new = max(counts, key=counts.get)
                for (r, c) in cells:
                    lab[r, c] = new
                changed = True
        if not changed:
            break
    return lab


def _label_components(lab):
    comps, seen = {}, np.zeros(lab.shape, bool)
    cid = 0
    for r in range(lab.shape[0]):
        for c in range(lab.shape[1]):
            if lab[r, c] < 0 or seen[r, c]:
                continue
            l, stack, cells = lab[r, c], [(r, c)], []
            seen[r, c] = True
            while stack:
                rr, cc = stack.pop()
                cells.append((rr, cc))
                for dr, dc in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    r2, c2 = rr + dr, cc + dc
                    if 0 <= r2 < lab.shape[0] and 0 <= c2 < lab.shape[1] and not seen[r2, c2] and lab[r2, c2] == l:
                        seen[r2, c2] = True
                        stack.append((r2, c2))
            comps[cid] = (int(l), cells)
            cid += 1
    return comps


# ------------------------------------------------------------------ polygons

def region_polygons(F, xs, ys, lab, tol=SIMPLIFY_M):
    """One polygon per connected labelled region, tiling F exactly, borders simplified together.
    Returns a list of (plane index, Polygon)."""
    comps = _label_components(lab)
    polys, owners = [], []
    h = FINE_M / 2
    for cid, (l, cells) in comps.items():
        rr = np.array([c[0] for c in cells])
        cc = np.array([c[1] for c in cells])
        boxes = shapely.box(xs[cc] - h, ys[rr] - h, xs[cc] + h, ys[rr] + h)
        u = shapely.union_all(boxes)
        u = shapely.set_precision(u.intersection(F), 1e-6)
        for g in (list(u.geoms) if isinstance(u, MultiPolygon) else [u]):
            if isinstance(g, Polygon) and not g.is_empty and g.area > 1e-4:
                polys.append(g)
                owners.append(l)
    arr = np.array(polys, dtype=object)
    try:
        simp = shapely.coverage_simplify(arr, tol, simplify_boundary=False)
    except Exception:
        simp = arr
    out = []
    for o, g in zip(owners, simp):
        g = shapely.set_precision(g, 1e-6)
        if isinstance(g, Polygon) and g.area >= MIN_FACE_M2 * 0.25:
            out.append((o, g))
    return out


# ------------------------------------------------------------------ 3D corners and walls

def _outline_edges(F):
    c = np.asarray(F.exterior.coords)[:-1]
    e = []
    for k in range(len(c)):
        a, b = c[k], c[(k + 1) % len(c)]
        d = b - a
        L = float(np.hypot(*d))
        n = np.array([d[1], -d[0]]) / L
        e.append((a, b, n, float(n @ a)))
    return e


def build_faces(F, polys, planes, ground_walls=True):
    """3D roof faces and walls for planes.build_model. polys: [(plane index, Polygon)].
    Returns (faces, corner_log) with faces = list of Nx3 arrays (roof faces first, then walls)."""
    edges = _outline_edges(F)
    key = lambda x, y: (round(x * 1e4), round(y * 1e4))   # noqa: E731
    rings = []
    for pi, g in polys:
        ring = np.asarray(g.exterior.coords)[:-1]
        rings.append((pi, _drop_collinear(ring)))
    # which faces touch each 2D corner
    at = {}
    for fi, (pi, ring) in enumerate(rings):
        for v in ring:
            at.setdefault(key(*v), []).append(fi)
    # also corners that lie on the interior of another face's edge (T junctions): add them to that face's ring
    for fi, (pi, ring) in enumerate(rings):
        new = []
        for k in range(len(ring)):
            a, b = ring[k], ring[(k + 1) % len(ring)]
            new.append(a)
            L = float(np.hypot(*(b - a)))
            extra = []
            for kk, others in at.items():
                p = np.array([kk[0] / 1e4, kk[1] / 1e4])
                if fi in others:
                    continue
                t = float((p - a) @ (b - a)) / (L * L)
                if 1e-6 < t < 1 - 1e-6 and abs(_cross2(b - a, p - a)) / L < 2e-4:
                    extra.append((t, p))
            new.extend(p for _, p in sorted(extra, key=lambda e: e[0]))
        rings[fi] = (pi, np.array(new))
    at = {}
    for fi, (pi, ring) in enumerate(rings):
        for v in ring:
            at.setdefault(key(*v), []).append(fi)
    # solve each corner; a corner whose faces differ in height by more than STEP_Z_M is split per height group
    vert3d = {}        # (key, group) -> xyz
    face_vkey = []     # per face: list of (key, group)
    for fi, (pi, ring) in enumerate(rings):
        face_vkey.append([None] * len(ring))
    for kk, fl in at.items():
        x0, y0 = kk[0] / 1e4, kk[1] / 1e4
        zs = [(f, _zp(planes[rings[f][0]]["abc"], x0, y0)) for f in sorted(set(fl))]
        groups = []
        for f, z in sorted(zs, key=lambda t: t[1]):
            if groups and z - groups[-1][-1][1] <= STEP_Z_M:
                groups[-1].append((f, z))
            else:
                groups.append([(f, z)])
        on_edges = [e for e in edges if abs(float(e[2] @ np.array([x0, y0])) - e[3]) < 2e-3 and
                    -2e-3 <= float((np.array([x0, y0]) - e[0]) @ (e[1] - e[0])) / float(np.hypot(*(e[1] - e[0]))) <= float(np.hypot(*(e[1] - e[0]))) + 2e-3]
        for gi, grp in enumerate(groups):
            pls = sorted({rings[f][0] for f, _ in grp})
            xyz = _solve_corner(x0, y0, [planes[p]["abc"] for p in pls], on_edges)
            vert3d[(kk, gi)] = xyz
            for f, _ in grp:
                for q, v in enumerate(rings[f][1]):
                    if key(*v) == kk:
                        face_vkey[f][q] = (kk, gi)
    face_vkey = _drop_straight(face_vkey, vert3d)
    faces = []
    for fi, (pi, ring) in enumerate(rings):
        if len(face_vkey[fi]) < 3:
            continue
        pts = np.array([vert3d[k] for k in face_vkey[fi]])
        if np.linalg.norm(_newell(pts)) < 1e-6:
            continue
        faces.append(pts)
    # walls: outer edges down to the ground, and height steps between neighbouring faces
    edge_map = {}
    for fi, (pi, ring) in enumerate(rings):
        for q in range(len(face_vkey[fi])):
            a, b = face_vkey[fi][q], face_vkey[fi][(q + 1) % len(face_vkey[fi])]
            edge_map.setdefault((a[0], b[0]), []).append((fi, a, b))
    walls = []
    for (ka, kb), lst in edge_map.items():
        rev = edge_map.get((kb, ka))
        for fi, a, b in lst:
            pa, pb = vert3d[a], vert3d[b]
            if rev is None:
                if ground_walls:
                    walls.append(np.array([pa, pb, [pb[0], pb[1], 0.0], [pa[0], pa[1], 0.0]]))
            else:
                for fj, a2, b2 in rev:
                    qa, qb = vert3d[b2], vert3d[a2]      # the neighbour's corners at a and b
                    if (a2 != b or b2 != a) and (abs(qa[2] - pa[2]) > 0.02 or abs(qb[2] - pb[2]) > 0.02):
                        if (pa[2] + pb[2]) > (qa[2] + qb[2]):     # this face is the higher one: wall below its edge
                            walls.append(np.array([pa, pb, qb, qa]))
    return faces, walls


def _cross2(u, v):
    return float(u[0] * v[1] - u[1] * v[0])


def _drop_straight(face_vkey, vert3d, tol=0.03):
    """Drop corners that lie on a straight line between their neighbours in every face they belong to, when at most
    two faces meet there. Corners kept by one face but not another would split an edge, so the test is global."""
    faces = [list(v) for v in face_vkey]
    while True:
        users = {}
        for fi, vk in enumerate(faces):
            for k in vk:
                users.setdefault(k, set()).add(fi)
        drop = None
        for k, fs in users.items():
            if len({kk[0] for fi in fs for kk in faces[fi]} & {k[0]}) and len(fs) > 2:
                continue
            ok = True
            for fi in fs:
                vk = faces[fi]
                if len(vk) <= 3:
                    ok = False
                    break
                q = vk.index(k)
                a, b, c = vert3d[vk[q - 1]], vert3d[k], vert3d[vk[(q + 1) % len(vk)]]
                L = float(np.linalg.norm(c - a))
                if L < 1e-9 or float(np.linalg.norm(np.cross(c - a, b - a))) / L > tol:
                    ok = False
                    break
            if ok:
                drop = k
                break
        if drop is None:
            return faces
        for fi in users[drop]:
            faces[fi].remove(drop)


def _newell(p):
    n = np.zeros(3)
    for i in range(len(p)):
        a, b = p[i], p[(i + 1) % len(p)]
        n += np.cross(a, b)
    return n


def _drop_collinear(ring, tol=0.03):
    ring = list(map(np.array, ring))
    changed = True
    while changed and len(ring) > 3:
        changed = False
        for k in range(len(ring)):
            a, b, c = ring[k - 1], ring[k], ring[(k + 1) % len(ring)]
            L = float(np.hypot(*(c - a)))
            if L < 1e-9 or abs(_cross2(c - a, b - a)) / L < tol:
                del ring[k]
                changed = True
                break
    return np.array(ring)


def _solve_corner(x0, y0, abcs, on_edges):
    """Point (x, y, z) on every given plane and on the outline edges it sits on, nearest to (x0, y0)."""
    rows, rhs, w = [], [], []
    for a, b, c in abcs:
        n = math.sqrt(1 + a * a + b * b)
        rows.append([a / n, b / n, -1.0 / n])
        rhs.append(-c / n)
        w.append(1.0)
    for _, _, n, d in on_edges[:2]:
        rows.append([n[0], n[1], 0.0])
        rhs.append(d)
        w.append(100.0)
    rows.append([1.0, 0.0, 0.0])
    rhs.append(x0)
    w.append(0.02)
    rows.append([0.0, 1.0, 0.0])
    rhs.append(y0)
    w.append(0.02)
    A = np.array(rows) * np.array(w)[:, None]
    b = np.array(rhs) * np.array(w)
    sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    return sol


# ------------------------------------------------------------------ the whole estimate

def tie_symmetric(planes, stats, max_diff_deg=None):
    """Opposite faces (about 180 degrees apart, pitches within TIE_PITCH_DEG) share one pitch: the cell-weighted mean.
    Returns the number of planes tied. The fit planes are rotated about their own centroid line (azimuth kept)."""
    tied = 0
    done = set()
    for i in range(len(planes)):
        for j in range(i + 1, len(planes)):
            if i in done or j in done:
                continue
            si, sj = stats[i], stats[j]
            if si["azimuthDeg"] is None or sj["azimuthDeg"] is None:
                continue
            dz = abs(((si["azimuthDeg"] - sj["azimuthDeg"]) + 180) % 360 - 180)
            if abs(dz - 180.0) > 12.0 or abs(si["pitchDeg"] - sj["pitchDeg"]) > (TIE_PITCH_DEG if max_diff_deg is None else max_diff_deg):
                continue
            wi, wj = si["cells"], sj["cells"]
            mean = (si["pitchDeg"] * wi + sj["pitchDeg"] * wj) / (wi + wj)
            for k, s in ((i, si), (j, sj)):
                a, b, c = planes[k]["abc"]
                slope_new = math.tan(math.radians(mean))
                f = slope_new / max(math.hypot(a, b), 1e-9)
                cx, cy, cz = planes[k]["centroid"]
                a2, b2 = a * f, b * f
                planes[k]["abc"] = np.array([a2, b2, cz - a2 * cx - b2 * cy])
                planes[k]["tied"] = True
            done |= {i, j}
            tied += 2
    return tied


def canopy_fill(F, planes, X, Y, Z, min_m2=1.5, max_m2=40.0, max_thick_m=3.0, canopy_m=1.2, share=0.6):
    """Fill small notches in the outline that sit under tree canopy. The lidar flight was in spring with leaves out of
    the way only in part: a roof under a tree is often missing from the footprint as a notch. A notch of the convex
    hull is filled when most raster cells in it stand more than `canopy_m` above the nearest fitted plane (a tree, not
    ground or a lower roof). Returns (new outline, list of dicts for the filled notches)."""
    hull = F.convex_hull
    diff = hull.difference(F)
    parts = list(diff.geoms) if diff.geom_type == "MultiPolygon" else [diff]
    filled, out = [], F
    cells = np.column_stack([X.ravel(), Y.ravel()])
    zc = Z.ravel()
    for g in parts:
        if g.is_empty or not (min_m2 <= g.area <= max_m2):
            continue
        if 2.0 * g.area / max(g.length, 1e-9) > max_thick_m:
            continue
        inside = shapely.contains_xy(g, cells[:, 0], cells[:, 1])
        if inside.sum() < 2:
            continue
        zp = np.empty(int(inside.sum()))
        pts = cells[inside]
        best = np.full(len(pts), np.inf)
        for pl in planes:
            a, b, c = pl["abc"]
            zz = a * pts[:, 0] + b * pts[:, 1] + c
            d = np.min(np.hypot(pts[:, None, 0] - pl["cellsxy"][None, :, 0], pts[:, None, 1] - pl["cellsxy"][None, :, 1]), axis=1)
            better = d < best
            zp = np.where(better, zz, zp)
            best = np.where(better, d, best)
        high = (zc[inside] - zp) > canopy_m
        if high.mean() >= share:
            out = out.union(g.buffer(0.01))
            filled.append({"areaM2": float(g.area), "cells": int(inside.sum()), "canopyShare": float(high.mean())})
    if out.geom_type == "MultiPolygon":
        out = max(out.geoms, key=lambda q: q.area)
    return shapely.set_precision(out, 1e-6), filled


def estimate(F, P, tie=True, wings=None, wing_pitch=None):
    """F: shapely outline polygon (local m). P: Nx3 raster cell centres inside the outline (local m, z above ground).
    Returns dict(faces, walls, planes, stats, labels, info) or raises ValueError when nothing could be fitted."""
    planes = ransac_planes(P)
    planes = _merge_similar(planes, P)
    dropped = [len(pl["idx"]) for pl in planes if len(pl["idx"]) < MIN_PLANE_CELLS]
    planes = [pl for pl in planes if len(pl["idx"]) >= MIN_PLANE_CELLS]
    if not planes:
        raise ValueError("no roof plane could be fitted: too few raster cells inside the outline")
    for pl in planes:
        pl["centroid"] = P[pl["idx"]].mean(0)
        pl["cellsxy"] = P[pl["idx"], :2]
    stats = [plane_stats(pl) for pl in planes]
    from . import mt_wings
    n_tied = tie_symmetric(planes, stats, mt_wings.TIE_MAX_DEG if wings else None) if tie else 0
    if n_tied:
        stats = [dict(plane_stats(pl), tied=bool(pl.get("tied"))) for pl in planes]
    wing_level = []
    if wings and wing_pitch:
        if mt_wings.apply_pitch(planes, stats, wings, wing_pitch):
            stats = [dict(plane_stats(pl), tied=bool(pl.get("tied")), pitchFixedIn12=pl.get("pitchFixed")) for pl in planes]
    for w in (wings or []):          # eaves of two wings level at their inner corner: the valley ends at the corner, no sliver of eave and rake past it
        ic = w.get("innerCorner")
        if ic:
            r = mt_wings.level_at_corner(planes, stats, wings, w["name"], ic["otherWing"], ic["xy"])
            if r:
                wing_level.append(dict(r, corner=ic["name"]))
    if any(r.get("applied") for r in wing_level):
        stats = [dict(plane_stats(pl), tied=bool(pl.get("tied")), pitchFixedIn12=pl.get("pitchFixed"), levelShiftM=pl.get("levelShiftM")) for pl in planes]
    xs, ys, lab, info = label_grid(F, planes, P)
    lab = clean_labels(lab, int(MIN_FACE_M2 / FINE_M ** 2))
    polys = region_polygons(F, xs, ys, lab)
    if wings:       # the roof as the upper envelope of its wings (cross-gable junction): faces from the planes, not from the cell labels
        polys, winfo = mt_wings.envelope_polys(F, planes, stats, wings, use={i for i, _ in polys})
        info = dict(info, wings=dict(winfo, levelled=wing_level))
    faces, walls = build_faces(F, polys, planes)
    return {"faces": faces, "walls": walls, "planes": planes, "stats": stats, "labels": lab, "grid": (xs, ys),
            "polys": polys, "info": dict(info, tied=n_tied, droppedPlaneCells=dropped)}


# ------------------------------------------------------------------ outline regularisation

def _wrap90(a):
    """Angle in (-45, 45]: the smallest turn that maps a direction onto the nearest of four right-angle directions."""
    return (a + 45.0) % 90.0 - 45.0


def roof_axis_deg(stats):
    """The roof's own axis (true azimuth of a contour line, modulo 90): the cell-weighted circular mean of every sloped
    plane's contour direction. Ridge, eave and rake directions of a gable or hip roof all fall on it or 90 degrees from it."""
    sx = sy = 0.0
    for s in stats:
        if s["azimuthDeg"] is None:
            continue
        a = math.radians(((s["azimuthDeg"] + 90.0) % 90.0) * 4.0)
        sx += s["cells"] * math.cos(a)
        sy += s["cells"] * math.sin(a)
    if sx == 0 and sy == 0:
        return None
    return (math.degrees(math.atan2(sy, sx)) / 4.0) % 90.0


def edge_axis_deg(F):
    """Length-weighted dominant edge direction of the outline (true azimuth modulo 90)."""
    c = np.asarray(F.exterior.coords)
    sx = sy = 0.0
    for a, b in zip(c[:-1], c[1:]):
        L = float(np.hypot(*(b - a)))
        az = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 90.0
        sx += L * math.cos(math.radians(az * 4.0))
        sy += L * math.sin(math.radians(az * 4.0))
    return (math.degrees(math.atan2(sy, sx)) / 4.0) % 90.0


def _line(p, az_deg):
    return np.array(p, float), np.array([math.sin(math.radians(az_deg)), math.cos(math.radians(az_deg))])


def _meet(l1, l2):
    (p1, d1), (p2, d2) = l1, l2
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(den) < 1e-6:
        return None
    t = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / den
    return p1 + t * d1


def regularize_outline(F, axis_deg, max_turn=12.0, snap_deg=8.0, notch_m=1.0, move_m=1.5):
    """Turn the outline onto the roof's own axes and square its edges. The state footprint is drawn from lidar and is
    jagged and often a few degrees off the roof (the office: 6 degrees). Steps:
    1. rotate about the centroid by the difference between the roof axis and the outline's dominant edge direction (1 to 12 degrees);
    2. snap every edge within 15 degrees of an axis (or 90 degrees from it) onto it, keeping its midpoint;
    3. rebuild corners as the crossing of neighbouring snapped lines (a corner that would move over 1.5 m stays);
    4. drop jogs shorter than 1 m (the two corners of a short edge become their midpoint) and straight-through corners.
    Returns (outline, info). The outline is the input when nothing applies or the result is not a valid polygon."""
    info = {"turnedDeg": 0.0, "edgesSnapped": 0, "jogsDropped": 0, "applied": False}
    if axis_deg is None:
        return F, info
    delta = _wrap90(axis_deg - edge_axis_deg(F))
    G = F
    if 1.0 <= abs(delta) <= max_turn:
        from shapely import affinity
        G = affinity.rotate(F, -delta, origin=F.centroid)      # compass degrees run clockwise, shapely's run counter-clockwise
        info["turnedDeg"] = round(delta, 2)
    ring = np.asarray(G.exterior.coords)[:-1]
    n = len(ring)
    lines = []
    snapped = 0
    for k in range(n):
        a, b = ring[k], ring[(k + 1) % n]
        mid = (a + b) / 2.0
        az = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 180.0
        d_ax = abs(_wrap90(az - axis_deg))
        if d_ax <= snap_deg:
            tgt = axis_deg if abs(((az - axis_deg + 90) % 180) - 90) <= 45 else axis_deg + 90.0
            # which of the two perpendicular axes is nearer in the 180-degree sense
            cand = [axis_deg % 180.0, (axis_deg + 90.0) % 180.0]
            tgt = min(cand, key=lambda c: abs(((az - c) + 90.0) % 180.0 - 90.0))
            if abs(((az - tgt) + 90.0) % 180.0 - 90.0) <= snap_deg:
                lines.append(_line(mid, tgt))
                snapped += 1
                continue
        lines.append(_line(mid, az))
    new = []
    for k in range(n):
        v = _meet(lines[k - 1], lines[k])
        if v is None or float(np.hypot(*(v - ring[k]))) > move_m:
            v = ring[k]
        new.append(v)
    new = _drop_jogs(np.array(new), notch_m, info)
    new = _drop_collinear(new, tol=0.05)
    try:
        R = Polygon(new)
        if not R.is_valid:
            R = R.buffer(0)
        if R.geom_type != "Polygon" or R.is_empty or abs(R.area - F.area) / F.area > 0.08:
            return G if info["turnedDeg"] else F, info
    except Exception:
        return F, info
    info.update(edgesSnapped=snapped, applied=True)
    return shapely.set_precision(R, 1e-6), info


def _drop_jogs(ring, min_len, info):
    ring = [np.array(p) for p in ring]
    changed = True
    while changed and len(ring) > 4:
        changed = False
        for k in range(len(ring)):
            a, b = ring[k], ring[(k + 1) % len(ring)]
            if float(np.hypot(*(b - a))) < min_len:
                mid = (a + b) / 2.0
                ring[k] = mid
                del ring[(k + 1) % len(ring)]
                info["jogsDropped"] += 1
                changed = True
                break
    return np.array(ring)
