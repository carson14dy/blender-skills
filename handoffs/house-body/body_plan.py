"""body_plan.py - inputs, the wall plan and the heights (pure numpy/shapely, no bpy).

From the roof planes, an outline (the roof drip edge, plan view) and the 3-ft lidar ground it makes:
  * a clean outline (edges turned onto the roof axes, jogs and slivers dropped; the move is reported),
  * one Wall per outline edge: wall line (outline inset by the overhang), top profile (roof underside), ground profile (DTM),
  * the first-floor height, the deck rectangle and the garage flag.
Every number carries a source; build_body.py writes them to body.json.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from body_geom import Frame, Roof, Terrain, rdp

FT = 0.3048
# ---- constants (Illustrative unless a source is named in body.json) --------------------------------------------------
T_ROOF = 0.20        # roof assembly below the roof surface: rafter + sheathing + shingles; the wall stops at the underside
OVERHANG = 0.3048    # eave and rake overhang (12 in, the lane's typed default; not measured)
WALL_T = 0.20        # wall thickness: siding + 2x6 + drywall
SKIRT = 0.20         # wall goes this far below the DTM so no gap shows against the ground mesh
STEM_H = 0.40        # concrete foundation shows this far above grade (16 in)
FLOOR_ZONE = 0.30    # floor joists + subfloor between the basement ceiling and the first floor


def deg(a):
    return a % 360.0


def load_inputs(inputs_dir):
    roof_in = json.load(open(os.path.join(inputs_dir, "roof_in.json")))
    site = json.load(open(os.path.join(inputs_dir, "site.json")))
    roof = Roof(roof_in["planes"], roof_in.get("roof_z_sigma_m", 0.12))
    return roof_in, site, roof, Terrain(site, "dtm"), Terrain(site, "dsm")


# ------------------------------------------------------------------------------------------------------- outline
def outline_from_planes(roof: Roof):
    u = roof.union.buffer(0.03, join_style=2).buffer(-0.03, join_style=2)
    if u.geom_type == "MultiPolygon":
        u = max(u.geoms, key=lambda g: g.area)
    return [tuple(p) for p in orient(u, 1.0).exterior.coords][:-1]


def axis_theta(roof: Roof):
    """Dominant plan axis (math angle in degrees, mod 90): area-weighted circular mean of the plane contour directions."""
    sx = sy = 0.0
    for p, pg in zip(roof.planes, roof.poly):
        a = math.radians(4 * (90.0 - p["azimuth_deg"]))
        sx += pg.area * math.cos(a)
        sy += pg.area * math.sin(a)
    return (math.degrees(math.atan2(sy, sx)) / 4.0) % 90.0


def _drop_collinear(pts, ang_tol=4.0, min_edge=0.35):
    pts = list(pts)
    changed = True
    while changed and len(pts) > 3:
        changed = False
        n = len(pts)
        for i in range(n):
            a, b, c = np.array(pts[i - 1]), np.array(pts[i]), np.array(pts[(i + 1) % n])
            v1, v2 = b - a, c - b
            l1, l2 = np.linalg.norm(v1), np.linalg.norm(v2)
            if l1 < 1e-9 or l2 < 1e-9:
                pts.pop(i); changed = True; break
            turn = math.degrees(math.acos(max(-1.0, min(1.0, float(v1 @ v2) / (l1 * l2)))))
            if turn < ang_tol or min(l1, l2) < min_edge and turn < 100:
                # a very short edge between two long ones is a jog: drop the vertex with the shorter neighbour
                pts.pop(i); changed = True; break
    return pts


def _line_isect(p1, d1, p2, d2):
    A = np.array([[d1[0], -d2[0]], [d1[1], -d2[1]]])
    if abs(np.linalg.det(A)) < 1e-9:
        return None
    t = np.linalg.solve(A, np.array(p2) - np.array(p1))
    return np.array(p1) + t[0] * np.array(d1)


def snap_outline(pts, theta_deg, tol_deg=12.0):
    """Turn each edge onto the nearest roof axis (theta or theta+90) when within tol; keep its midpoint; rebuild corners."""
    pts = _drop_collinear(pts)
    for _ in range(3):
        n = len(pts)
        lines = []
        for i in range(n):
            a, b = np.array(pts[i]), np.array(pts[(i + 1) % n])
            d = b - a
            ang = math.degrees(math.atan2(d[1], d[0]))
            k = round((ang - theta_deg) / 90.0)
            tgt = theta_deg + 90.0 * k
            diff = ang - tgt
            if abs(diff) <= tol_deg:
                ang = tgt
            r = math.radians(ang)
            lines.append(((a + b) / 2, np.array([math.cos(r), math.sin(r)])))
        new = []
        for i in range(n):
            p = _line_isect(lines[i - 1][0], lines[i - 1][1], lines[i][0], lines[i][1])
            new.append(tuple(p) if p is not None else pts[i])
        new = _drop_collinear(new, ang_tol=3.0, min_edge=0.2)
        if len(new) == len(pts) and max(np.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(new, pts)) < 1e-6:
            pts = new
            break
        pts = new
    return pts


def hausdorff_move(a, b):
    """Largest distance between two polygon boundaries (m) - how far the clean-up moved the outline."""
    A, B = Polygon(a).exterior, Polygon(b).exterior
    return float(max(A.hausdorff_distance(B), B.hausdorff_distance(A)))


def offset_polygon(pts, dists):
    """Move edge i inward by dists[i] and rebuild the corners as line intersections (mitre). pts are CCW."""
    n = len(pts)
    lines = []
    for i in range(n):
        a, b = np.array(pts[i]), np.array(pts[(i + 1) % n])
        t = (b - a) / np.linalg.norm(b - a)
        inward = np.array([-t[1], t[0]])
        lines.append((a + inward * dists[i], t))
    out = []
    for i in range(n):
        p = _line_isect(lines[i - 1][0], lines[i - 1][1], lines[i][0], lines[i][1])
        out.append(tuple(p))
    return out


# ------------------------------------------------------------------------------------------------------------ walls
@dataclass
class Wall:
    id: str
    idx: int
    a: np.ndarray                      # wall-line start (outer face), x y
    b: np.ndarray
    fr: Frame
    L: float
    az_out: float                      # azimuth of the outward normal, degrees clockwise from north
    facing: str
    garage: bool
    kind: str                          # 'eave' (level top) or 'rake' (gable end / sloped top)
    s: np.ndarray = None               # sample positions along the wall
    top: np.ndarray = None             # wall top z (roof underside)
    ground: np.ndarray = None          # DTM z on the outer face
    roof_z: np.ndarray = None          # roof surface z above the wall line
    runs: list = field(default_factory=list)      # [(s0, s1, 'level'|'sloped')] on the wall line
    out_a: np.ndarray = None           # outline (drip edge) edge start/end
    out_b: np.ndarray = None
    overhang: float = OVERHANG
    stem_s: np.ndarray = None          # concrete stem top (stepped foundation line): positions and z
    stem_z: np.ndarray = None


def facing_of(az):
    return "NESW"[int(((az + 45.0) % 360.0) // 90.0)]


def profile(roof: Roof, terr: Terrain, a, b, step=0.1, inset=None, fr=None, jump=0.045, fine=0.0025):
    """Sample the roof and the ground along the segment a-b every `step`; where the roof surface jumps (a step between two roof planes,
    more than `jump` over one step) refine by bisection down to `fine` so the wall top keeps the step."""
    L = float(np.linalg.norm(b - a))
    n = max(2, int(math.ceil(L / step)) + 1)
    s = list(np.linspace(0.0, L, n))
    t = (b - a) / L
    zf = lambda si: roof.z(*(a + t * si))
    zs = {si: zf(si) for si in s}
    todo = [(s[i], s[i + 1]) for i in range(len(s) - 1) if abs(zs[s[i + 1]] - zs[s[i]]) > jump]
    # a roof slope of 0.32 over 0.1 m is 0.032, so a bigger change in one step is a jump between planes, not a slope
    while todo:
        lo, hi = todo.pop()
        if hi - lo <= fine:
            continue
        mid = (lo + hi) / 2
        zs[mid] = zf(mid)
        s.append(mid)
        for (x0, x1) in ((lo, mid), (mid, hi)):
            if abs(zs[x1] - zs[x0]) > 0.5 * jump * (x1 - x0) / step + 0.002:
                todo.append((x0, x1))
    s = np.array(sorted(set(s)))
    z = np.array([zs[si] for si in s])
    pts = [a + t * si for si in s]
    g = np.array([terr.z(p[0], p[1]) for p in pts])
    return s, pts, z, g


def level_runs(s, z, slope_tol=0.08, min_run=0.6):
    """Split a roof-height profile into level (eave) and sloped (rake) runs."""
    ds = np.gradient(s)
    dz = np.gradient(z, s)
    kind = np.where(np.abs(dz) < slope_tol, 0, 1)
    runs = []
    i = 0
    n = len(s)
    while i < n:
        j = i
        while j + 1 < n and kind[j + 1] == kind[i]:
            j += 1
        runs.append([float(s[i]), float(s[j]), "level" if kind[i] == 0 else "sloped"])
        i = j + 1
    # absorb runs shorter than min_run into the longer neighbour
    changed = True
    while changed and len(runs) > 1:
        changed = False
        for k, r in enumerate(runs):
            if r[1] - r[0] < min_run:
                nb = k - 1 if k > 0 and (k == len(runs) - 1 or runs[k - 1][1] - runs[k - 1][0] >= runs[k + 1][1] - runs[k + 1][0]) else k + 1
                runs[nb][0] = min(runs[nb][0], r[0]); runs[nb][1] = max(runs[nb][1], r[1])
                runs.pop(k)
                changed = True
                break
    merged = []
    for r in runs:
        if merged and merged[-1][2] == r[2]:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    for k in range(1, len(merged)):
        merged[k][0] = merged[k - 1][1]
    return [tuple(r) for r in merged]


def build_walls(roof: Roof, terr: Terrain, outline, overhang_eave=OVERHANG, overhang_rake=OVERHANG):
    pts = [np.array(p) for p in outline]
    n = len(pts)
    garage_planes = [pg for pg, tg in zip(roof.poly, roof.tags) if tg and "garage" in str(tg).lower()]
    garage_u = unary_union(garage_planes).buffer(0.35) if garage_planes else None
    # pass 1: eave or rake from the profile just inside the outline edge
    kinds, outs = [], []
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        t = (b - a) / np.linalg.norm(b - a)
        inward = np.array([-t[1], t[0]])
        s, _, z, _ = profile(roof, terr, a + inward * 0.15, b + inward * 0.15)
        runs = level_runs(s, z)
        lvl = sum(r[1] - r[0] for r in runs if r[2] == "level")
        kinds.append("eave" if lvl >= 0.5 * (s[-1] - s[0]) else "rake")
    dists = [overhang_eave if k == "eave" else overhang_rake for k in kinds]
    wl = offset_polygon([tuple(p) for p in pts], dists)
    walls = []
    for i in range(n):
        a, b = np.array(wl[i]), np.array(wl[(i + 1) % n])
        L = float(np.linalg.norm(b - a))
        fr = Frame(a, b - a)
        az = math.degrees(math.atan2(fr.n[0], fr.n[1])) % 360.0
        s, pp, z, g = profile(roof, terr, a, b)
        runs = level_runs(s, z)
        mid = (a + b) / 2 - fr.n * 0.15
        is_g = bool(garage_u is not None and garage_u.contains(Point(mid[0], mid[1])))
        walls.append(Wall(id="", idx=i, a=a, b=b, fr=fr, L=L, az_out=az, facing=facing_of(az), garage=is_g, kind=kinds[i],
                          s=s, top=z - T_ROOF, ground=g, roof_z=z, runs=runs, out_a=pts[i], out_b=pts[(i + 1) % n], overhang=dists[i]))
    counts = {}
    for w in walls:
        counts.setdefault((w.facing, w.garage), []).append(w)
    for (f, g), ws in counts.items():
        for k, w in enumerate(ws):
            base = "wall_%s%s" % (f, "_garage" if g else "")
            w.id = base if len(ws) == 1 else "%s_%d" % (base, k + 1)
    return walls, wl


def wall_summary(w: Wall):
    return {"id": w.id, "facing": w.facing, "azimuth_out_deg": round(w.az_out, 1), "length_m": round(w.L, 3), "kind": w.kind,
            "garage": w.garage, "top_mean_m": round(float(w.top.mean()), 3), "ground_mean_m": round(float(w.ground.mean()), 3),
            "height_mean_m": round(float((w.top - w.ground).mean()), 3)}


# ------------------------------------------------------------------------------------------------- floor and deck
def lidar_deck_cells(dsm: Terrain, dtm: Terrain, back: Wall, d_in=-0.4, d_out=4.4, s_pad=1.2):
    """DSM cells beside the back wall that read like a deck floor (0.2-0.8 m above the zero, 1.8 m or more above the bare earth)
    or like its rail (1.2-1.8 m above the zero, 3 m or more above the bare earth). Returns list of dicts."""
    x, y = dsm.cell_xy()
    out = []
    for r in range(dsm.ny):
        for c in range(dsm.nx):
            p = np.array([x[r, c], y[r, c]])
            rel = p - back.a
            s = float(rel @ back.fr.t)
            d = float(rel @ back.fr.n)
            if not (-s_pad <= s <= back.L + s_pad and d_in <= d <= d_out):
                continue
            zs, zg = dsm.z_grid[r, c], dtm.z_grid[r, c]
            if np.isnan(zs) or np.isnan(zg):
                continue
            up = zs - zg
            if 0.2 <= zs <= 0.8 and up >= 1.8:
                out.append({"kind": "floor", "x": float(p[0]), "y": float(p[1]), "s": s, "d": d, "z": float(zs)})
            elif 1.2 <= zs <= 1.8 and up >= 3.0:
                out.append({"kind": "rail", "x": float(p[0]), "y": float(p[1]), "s": s, "d": d, "z": float(zs)})
    return out


def fit_deck(back: Wall, cells, dsm: Terrain = None, dtm: Terrain = None, county_area_ft2=320.0, depth_ft=10.0):
    """Deck plan on the back wall, in the wall frame (s along, d outward).
    depth  = 10 ft (the lidar rail line sits at 2.9 +- 0.9 m from the wall; one 0.9 m cell of slack), snapped to a whole foot;
    length = county deck area / depth;
    anchor = the end of the lidar deck cells that lies nearest a wall corner; the other end is where the area runs out. The far end is
             then checked against the lidar: it should be hidden (tree canopy over the cells beyond the last deck cell)."""
    floors = [c for c in cells if c["kind"] == "floor"]
    rails = [c for c in cells if c["kind"] == "rail"]
    area = county_area_ft2 * FT * FT
    info = {"cells_floor": len(floors), "cells_rail": len(rails), "county_area_ft2": county_area_ft2}
    top = float(np.median([c["z"] for c in floors])) if len(floors) >= 3 else None
    info["floor_top_z_m"] = top
    info["floor_top_spread_m"] = float(np.std([c["z"] for c in floors])) if len(floors) >= 3 else None
    depth = depth_ft * FT
    if rails:
        info["rail_d_median_m"] = float(np.median([c["d"] for c in rails]))
        info["rail_d_p80_m"] = float(np.percentile([c["d"] for c in rails], 80))
    length = area / depth
    allc = floors + rails
    cell = 0.9144
    if allc:
        smin = min(c["s"] for c in allc) - cell / 2
        smax = max(c["s"] for c in allc) + cell / 2
        near_start = smin <= back.L - smax
        if near_start:
            s0, s1 = max(smin, 0.0), max(smin, 0.0) + length
        else:
            s1, s0 = min(smax, back.L), min(smax, back.L) - length
        info.update({"lidar_s_min_m": smin, "lidar_s_max_m": smax, "anchor": "start" if near_start else "end"})
        # hidden far end?  count canopy cells (>5 m over the bare earth) in the stretch beyond the last deck cell, beside the wall
        if dsm is not None and dtm is not None:
            x, y = dsm.cell_xy()
            hid = tot = 0
            for r in range(dsm.ny):
                for c in range(dsm.nx):
                    rel = np.array([x[r, c], y[r, c]]) - back.a
                    s, d = float(rel @ back.fr.t), float(rel @ back.fr.n)
                    lo, hi = (smax, s1) if near_start else (s0, smin)
                    if lo <= s <= hi and 0.0 <= d <= depth + 0.5:
                        tot += 1
                        if dsm.z_grid[r, c] - dtm.z_grid[r, c] > 5.0:
                            hid += 1
            info["far_end_cells"] = tot
            info["far_end_canopy_cells"] = hid
    else:
        s0 = (back.L - length) / 2
        s1 = s0 + length
        info["anchor"] = "centre (no lidar cells)"
    s0c, s1c = max(s0, 0.0), min(s1, back.L)
    info.update({"depth_m": depth, "length_m": s1c - s0c, "s0_m": s0c, "s1_m": s1c, "area_m2": depth * (s1c - s0c)})
    return {"s0": s0c, "s1": s1c, "depth": depth, "length": s1c - s0c, "top_z": top, "info": info}


def first_floor_z(deck_top, thresh=0.05):
    return (deck_top if deck_top is not None else 0.455) + thresh


def count_polygon_area(pts):
    return Polygon(pts).area


def stem_line(w: Wall, ffe, h=STEM_H, step=0.15, win=0.6):
    """Top of the visible concrete foundation along a wall: the bare earth smoothed over +-win, plus h, rounded up to `step`
    (a stepped foundation, not a line draped over every lidar wiggle), never above the rim joist (first floor - 0.12 m) or 0.3 m
    under the wall top."""
    s_u = np.arange(0.0, w.L + 1e-9, 0.05)
    if s_u[-1] < w.L:
        s_u = np.append(s_u, w.L)
    g_u = np.interp(s_u, w.s, w.ground)
    k = max(1, int(round(win / 0.05)))
    pad = np.pad(g_u, (k, k), mode="edge")
    gs = np.convolve(pad, np.ones(2 * k + 1) / (2 * k + 1), mode="valid")
    st = np.ceil((gs + h) / step - 1e-9) * step
    st = np.minimum(st, ffe - 0.12)
    st = np.minimum(st, np.interp(s_u, w.s, w.top) - 0.3)
    st = np.maximum(st, g_u + 0.12)             # never buried
    return s_u, st
