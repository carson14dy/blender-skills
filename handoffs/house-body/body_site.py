"""body_site.py - the elements around the walls: deck, front stoops, east concrete steps, A/C condenser, foundation line, chimneys."""
from __future__ import annotations

import math

import numpy as np

from body_elements import Element, dim
from body_geom import Frame, Mesh, bar, fbox, fextrude, prism, rdp, zbox
from body_plan import FT, SKIRT, STEM_H, T_ROOF, WALL_T

IN = 0.0254
SIGMA_DTM = 0.10


def build_site_elements(H):
    els = []
    els += build_deck(H)
    els += build_stoops(H)
    els += build_east_steps(H)
    els += build_ac(H)
    els.append(build_foundation_line(H))
    els.append(build_ground_patch(H))
    return [e for e in els if e is not None]


# --------------------------------------------------------------------------------------------------------- deck
def build_deck(H):
    if H.deck is None or H.back is None:
        return []
    w = H.back
    f = w.fr
    D = H.deck
    s0, s1, dep = D["s0"], D["s1"], D["depth"]
    top = D["top_z"]
    L = s1 - s0
    info = D["info"]
    area_m2 = dep * L
    src_plan = ("plan: the %d lidar deck-floor and %d rail cells beside the back wall (floor %.2f m above the lidar zero, rail 1.4-1.6 m), "
                "depth 10 ft (rail line 2.9 m from the wall, +-0.9 m cell), length = county deck record 320 ft2 / depth; far end under tree canopy"
                % (info["cells_floor"], info["cells_rail"], top))
    lab = "Inferred"
    boards = Element("deck_boards", "deck", lab, src_plan + "; boards 5/4x6 along the wall, typical",
                     dims={"area": dim(area_m2, 0.15 * area_m2, "m2"), "length": dim(L, 1.0), "depth": dim(dep, 0.5),
                           "top_z": dim(top, 0.05), "board_thickness": dim(0.034, 0.005)},
                     notes="county record 320 ft2 may be stale; lidar east end anchors the plan; no stairs modelled (not seen: unknown)")
    mb = boards.part("wood_deck")
    bw, gap, th = 0.14, 0.006, 0.034
    nb = int(round(dep / (bw + gap)))
    pitch = dep / nb
    for k in range(nb):
        d0 = k * pitch
        fbox(f, s0, s1, d0 + gap / 2, d0 + pitch - gap / 2, top - th, top, mb)
    # frame: ledger, joists 2x8 at 16 in, rim, beam and posts
    fr = Element("deck_frame", "deck", lab, "joists, ledger, rim, beam and posts sized as a typical 10 ft deep deck; not seen from above (lidar sees the floor and rail only)",
                 dims={"joist_depth": dim(0.184, 0.02), "joist_spacing": dim(0.406, 0.05), "post": dim(0.14, 0.02)})
    mf = fr.part("wood_deck")
    jt, jb = top - th, top - th - 0.184
    fbox(f, s0, s1, 0.0, 0.045, jb, jt, mf)                                     # ledger on the wall
    fbox(f, s0, s1, dep - 0.038, dep, jb, jt, mf)                               # rim joist
    n_j = int(math.floor((L - 0.038) / 0.406)) + 1
    for k in range(n_j + 1):
        sc = min(s0 + 0.019 + k * (L - 0.038) / n_j, s1 - 0.019)
        fbox(f, sc - 0.019, sc + 0.019, 0.045, dep - 0.038, jb, jt, mf)
    d_beam = dep - 0.45
    fbox(f, s0 + 0.1, s1 - 0.1, d_beam - 0.0385, d_beam + 0.0385, jb - 0.24, jb, mf)    # doubled 2x10 beam
    npst = int(math.ceil(L / 2.5)) + 1
    posts = []
    ft = Element("deck_footings", "deck", lab, "concrete pads under the posts, typical 18 in square", dims={"pad": dim(0.457, 0.05)})
    mfc = ft.part("concrete")
    for k in range(npst):
        sc = s0 + 0.35 + k * (L - 0.7) / (npst - 1)
        x, y, _ = f.pt(sc, d_beam, 0)
        g = H.terrain.z(x, y)
        fbox(f, sc - 0.07, sc + 0.07, d_beam - 0.07, d_beam + 0.07, g, jb - 0.24, mf)
        fbox(f, sc - 0.23, sc + 0.23, d_beam - 0.23, d_beam + 0.23, g - 0.15, g + 0.12, mfc)
        posts.append(sc)
    # rail: 1.0 m (owner: about 1 m; lidar sees 1.0-1.1 m over the floor) on the outer side and both ends
    rl = Element("deck_rail", "deck", "Inferred",
                 "rail height about 1 m (owner), lidar rail cells 1.4-1.6 m above the zero = 0.95-1.15 m above the deck floor; posts, cap, rails and "
                 "4 in-gap balusters are typical", dims={"height": dim(1.0, 0.1), "baluster_gap": dim(0.1, 0.01)})
    mr = rl.part("wood_rail")
    rh = 1.0
    pw = 0.089
    sides = [("outer", (s0 + pw, dep - pw / 2), (s1 - pw, dep - pw / 2)), ("west", (s1 - pw / 2, 0.06), (s1 - pw / 2, dep - pw)), ("east", (s0 + pw / 2, 0.06), (s0 + pw / 2, dep - pw))]
    corner_posts = [(s0 + pw / 2, dep - pw / 2), (s1 - pw / 2, dep - pw / 2), (s0 + pw / 2, 0.06 + pw / 2), (s1 - pw / 2, 0.06 + pw / 2)]
    def run(pa, pb, name):
        # posts every <= 1.8 m, bottom rail, top cap, balusters
        A, Bp = np.array(pa), np.array(pb)
        Ln = float(np.linalg.norm(Bp - A))
        if Ln < 0.2:
            return
        u = (Bp - A) / Ln
        npst2 = int(math.ceil(Ln / 1.8)) + 1
        for k in range(npst2):
            c = A + u * (Ln * k / (npst2 - 1))
            fbox(f, c[0] - pw / 2, c[0] + pw / 2, c[1] - pw / 2, c[1] + pw / 2, top - 0.15, top + rh - 0.038, mr)
        # rails run along u: build as boxes in the wall frame (axis aligned in s or d)
        ax = 0 if abs(u[0]) > 0.5 else 1
        lo, hi = (min(A[ax], Bp[ax]), max(A[ax], Bp[ax]))
        c_other = A[1 - ax]
        if ax == 0:
            fbox(f, lo - pw / 2, hi + pw / 2, c_other - 0.07, c_other + 0.07, top + rh - 0.038, top + rh, mr)      # 2x6 cap, flat
            fbox(f, lo, hi, c_other - 0.019, c_other + 0.019, top + 0.09, top + 0.18, mr)                          # bottom rail 2x4 on edge
            n_b = int((hi - lo) / 0.138)
            for k in range(1, n_b):
                sc = lo + k * (hi - lo) / n_b
                fbox(f, sc - 0.019, sc + 0.019, c_other - 0.019, c_other + 0.019, top + 0.18, top + rh - 0.038, mr)
        else:
            fbox(f, c_other - 0.07, c_other + 0.07, lo - pw / 2, hi + pw / 2, top + rh - 0.038, top + rh, mr)
            fbox(f, c_other - 0.019, c_other + 0.019, lo, hi, top + 0.09, top + 0.18, mr)
            n_b = int((hi - lo) / 0.138)
            for k in range(1, n_b):
                dd = lo + k * (hi - lo) / n_b
                fbox(f, c_other - 0.019, c_other + 0.019, dd - 0.019, dd + 0.019, top + 0.18, top + rh - 0.038, mr)
    for name, pa, pb in sides:
        run(pa, pb, name)
    H.deck_info = {"s0": s0, "s1": s1, "depth": dep, "top_z": top, "area_m2": area_m2, "posts": npst}
    return [boards, fr, ft, rl]


# ------------------------------------------------------------------------------------------------------ stoops
def build_stoops(H):
    """Small frame porches (county: two open porches, 25 and 48 ft2) at the two south doors: platform at the door sill, 2-3 steps down."""
    els = []
    doors = [o for o in H.openings if o.id.startswith("door_S_")]
    areas = {1: (48, 8.0, 6.0), 2: (25, 5.0, 5.0)}
    for o in doors:
        k = int(o.id.split("_")[-1])
        if k not in areas:
            continue
        a_ft2, wft, dft = areas[k]
        w = H.wall(o.wall)
        f = w.fr
        pw, pd = wft * FT, dft * FT
        sc = o.s_c
        lo = max(sc - pw / 2, 0.45)
        hi = min(sc + pw / 2, w.L - 0.45)
        if hi - lo < 1.0:
            continue
        top = H.ffe - 0.03
        pts = [w.a + f.t * s + f.n * d for s in (lo, hi) for d in (0.03, pd)]
        gmin = min(H.terrain.z(p[0], p[1]) for p in pts)
        e = Element("porch_door_%d" % k, "porch", "Illustrative",
                    "county record: two open frame porches, 25 and 48 ft2; which door has which is not known (street image shows steps up to the doors). "
                    "Platform at the door sill, 5/4 boards, white skirt.", dims={"area": dim((hi - lo) * (pd - 0.03), 0.3, "m2"), "top_z": dim(top, 0.1),
                                                                                  "county_area_ft2": dim(a_ft2, a_ft2 * 0.3, "ft2")})
        mw, mt = e.part("porch_wood"), e.part("trim")
        th = 0.034
        nb = int(round((pd - 0.03) / 0.146))
        pitch = (pd - 0.03) / nb
        for i in range(nb):
            d0 = 0.03 + i * pitch
            fbox(f, lo, hi, d0 + 0.003, d0 + pitch - 0.003, top - th, top, mw)
        # skirt boards (white) down to the ground on the three open sides
        fbox(f, lo, hi, pd - 0.02, pd, gmin - 0.1, top - th, mt)
        fbox(f, lo, lo + 0.02, 0.03, pd, gmin - 0.1, top - th, mt)
        fbox(f, hi - 0.02, hi, 0.03, pd, gmin - 0.1, top - th, mt)
        # steps: width 1.1 m centred on the door
        sw0, sw1 = max(lo, sc - 0.55), min(hi, sc + 0.55)
        gout = H.terrain.z(*(w.a + f.t * sc + f.n * (pd + 0.6)))
        rise = top - gout
        n_st = max(1, int(math.ceil(rise / 0.19)))
        R = rise / n_st
        for i in range(n_st):
            zt = top - R * (i + 1) + 0.0
            d0 = pd + 0.0 + i * 0.28
            if i == n_st - 1 and False:
                pass
            fbox(f, sw0, sw1, d0, d0 + 0.28, min(gout, zt) - 0.15, zt + 0.0, mw if False else e.part("concrete"))
        els.append(e)
    return els


# ---------------------------------------------------------------------------------------------------- east steps
def build_east_steps(H):
    """Concrete landing at the garage back door (on the garage's north face, in the nook east of the house wall), then treads that follow
    the lidar ground north along the house's east wall down to basement level (owner: steps run behind the garage down to the basement)."""
    nk = getattr(H, "nook", None)
    if not nk:
        return []
    wd = H.wall(nk["door_wall"])
    wh = H.wall(nk["house_wall"])
    o = next(o for o in H.openings if o.id == "door_garage_back")
    f = wh.fr                                  # house east wall frame: s north, d east
    # the corner: start of the house east wall
    e = Element("east_steps", "steps", "Illustrative",
                "owner: concrete steps run behind the garage down to the basement level, in the nook north of the garage's east projection and east of "
                "the house wall; run, width and tread are not known - treads follow the 2019 lidar ground (17 cm risers) from the back-door landing north "
                "along the house wall", dims={})
    mc = e.part("concrete")
    z_land = o.z0 - 0.03
    # landing: d (east of the house wall) from 0.03 to the door centre + 0.9, s from just north of the garage face
    d_door = float(wd.L - o.s_c)                      # door centre measured from the corner along the garage face (m east of the house wall plane)
    d1 = d_door + 0.9
    s_g = float((wd.a + wd.fr.n * 0.0 - wh.a) @ f.t)      # garage face position along the house wall (s of the corner is ~0)
    s_lo, s_hi = 0.03, 1.45
    gmin = min(H.terrain.z(*(wh.a + f.t * s + f.n * d)) for s in (s_lo, s_hi) for d in (0.03, d1))
    fbox(f, s_lo, s_hi, 0.03, d1, min(gmin, z_land - 0.3) - 0.2, z_land, mc)
    wid = 1.10
    gcen = lambda s: H.terrain.z(*(wh.a + f.t * s + f.n * (0.03 + wid / 2)))
    R = 0.17
    s, z_cur, steps = s_hi, z_land, []
    s_end = wh.L - 1.0
    while s < s_end:
        g = gcen(s + 0.14)
        if z_cur - g > 0.30:
            z_cur -= R
            if steps:
                steps[-1][1] = s
            steps.append([s, None, z_cur])
            s += 0.28 if z_cur - gcen(s + 0.28) > 0.30 else 0.05
        else:
            s += 0.05
    if steps and steps[-1][1] is None:
        steps[-1][1] = min(max(s, steps[-1][0] + 0.28), s_end)
    n, prev = 0, s_hi
    for (a, b, zt) in steps:
        b = max(b, prev + 0.28)
        gg = min(gcen(prev), gcen(b))
        fbox(f, prev, b, 0.03, 0.03 + wid, gg - 0.2, zt, mc)
        prev = b
        n += 1
    e.dims = {"flight_width": dim(wid, 0.2), "landing": dim(1.4, 0.3), "treads": dim(n, 2, "count"), "riser": dim(R, 0.02)}
    e.notes = "%d treads from the landing at z=%.2f to z=%.2f" % (n, z_land, steps[-1][2] if steps else z_land)
    H.east_steps_info = {"treads": n, "z_top": z_land, "z_bottom": steps[-1][2] if steps else z_land, "s_end": prev}
    return [e]


# ------------------------------------------------------------------------------------------------------------ A/C
def build_ac(H):
    ws = [w for w in H.walls if w.facing == "E" and w.garage]
    if not ws:
        ws = [w for w in H.walls if w.facing == "E"]
    if not ws:
        return []
    w = max(ws, key=lambda x: x.L)
    f = w.fr
    s_ac = w.L * 0.5
    d_c = 1.45
    x, y, _ = f.pt(s_ac, d_c, 0)
    g = H.terrain.z(x, y)
    e = Element("ac_condenser", "equipment", "Illustrative",
                "owner: the A/C condenser is on the east side; position along the wall is not known. Typical 30 x 30 x 34 in unit on a 3 in pad.",
                dims={"width": dim(0.76, 0.05), "height": dim(0.86, 0.05), "pad": dim(0.9, 0.05)})
    pad = e.part("concrete")
    unit = e.part("metal_ac")
    fbox(f, s_ac - 0.46, s_ac + 0.46, d_c - 0.46, d_c + 0.46, g - 0.05, g + 0.075, pad)
    fbox(f, s_ac - 0.38, s_ac + 0.38, d_c - 0.38, d_c + 0.38, g + 0.075, g + 0.075 + 0.84, unit)
    fbox(f, s_ac - 0.33, s_ac + 0.33, d_c - 0.33, d_c + 0.33, g + 0.075 + 0.84, g + 0.075 + 0.87, e.part("interior"))
    H.ac_info = {"s": s_ac, "d": d_c, "wall": w.id}
    return [e]


# ------------------------------------------------------------------------------------------------ foundation line
def build_foundation_line(H):
    """A thin concrete ledge at the top of the stem all round (the visible foundation / grade line), skipped across openings."""
    e = Element("foundation_grade_line", "foundation", "Inferred",
                "stem line = 2019 lidar bare earth + %.2f m; concrete shows below, siding above (street image: siding down to a low concrete line)" % STEM_H,
                dims={"stem_height": dim(STEM_H, 0.15), "ledge": dim(0.03, 0.01)})
    m = e.part("concrete")
    for w in H.walls:
        stem_s, stem = w.stem_s, w.stem_z
        idx = rdp(stem_s, stem, 0.004)
        gaps = [(o.s0 - 0.02, o.s1 + 0.02) for o in H.openings if o.wall == w.id and o.z0 < float(np.interp((o.s0 + o.s1) / 2, stem_s, stem)) + 0.25]
        for k in range(len(idx) - 1):
            a, b = idx[k], idx[k + 1]
            sa, sb = float(stem_s[a]), float(stem_s[b])
            # split around the openings
            segs = [(sa, sb)]
            for (g0, g1) in gaps:
                new = []
                for (x0, x1) in segs:
                    if g1 <= x0 or g0 >= x1:
                        new.append((x0, x1))
                    else:
                        if g0 > x0:
                            new.append((x0, g0))
                        if g1 < x1:
                            new.append((g1, x1))
                segs = new
            for (x0, x1) in segs:
                if x1 - x0 < 0.02:
                    continue
                za = float(np.interp(x0, stem_s, stem)); zb = float(np.interp(x1, stem_s, stem))
                poly = [(x0, za - 0.03), (x1, zb - 0.03), (x1, zb + 0.02), (x0, za + 0.02)]
                fextrude(w.fr, poly, 0.0, 0.03, m)
    return e


# ---------------------------------------------------------------------------------------------------- chimneys
def default_chimneys(H):
    """Two chimneys on the north slope near the ridge, from the owner-supplied back view (qualitative): a red-brick one with a light cap at about
    centre-east, a wider box one with a metal top at about centre-west. Positions are Illustrative until the roof-history lane gives them."""
    best = None
    for p, eq in zip(H.roof.planes, H.roof.eq):
        g = np.array([eq[0], eq[1]])
        if g[1] < -0.05:                                   # z falls toward +y: a north-facing slope
            a = Polygon_area(p["polygon"])
            if best is None or a > best[0]:
                best = (a, p, eq)
    if best is None:
        return []
    _, p, eq = best
    P = np.array(p["polygon"], float)
    top = P[np.argsort(-P[:, 2])[:2]]
    ra, rb = (top[0][:2], top[1][:2]) if top[0][0] < top[1][0] else (top[1][0:2], top[0][0:2])
    ridge_z = float(top[:, 2].mean())
    t = (rb - ra) / np.linalg.norm(rb - ra)
    down = -np.array([eq[0], eq[1]]); down /= np.linalg.norm(down)
    yaw = math.degrees(math.atan2(t[1], t[0]))
    src = "owner-supplied 3D view of the back, qualitative: chimneys on the north slope near the ridge; exact positions and sizes pending the roof-history lane (owner count: 2 chimneys, about 2x2 and 2x3 ft)"
    items = []
    for fid, frac, w_, d_, shaft, cap, nm in (("chimney_brick", 0.66, 0.61, 0.61, "brick", "masonry", "red brick, light cap, centre-east"),
                                             ("chimney_box", 0.34, 0.91, 0.61, "masonry", "metal_ac", "wider box, metal top, centre-west")):
        c = ra + t * np.linalg.norm(rb - ra) * frac + down * 0.9
        items.append({"id": fid, "x": float(c[0]), "y": float(c[1]), "w": w_, "d": d_, "yaw_deg": yaw, "top_z": ridge_z + 0.75, "shaft": shaft,
                      "cap": cap, "label": "Illustrative", "source": src + "; " + nm})
    return items


def Polygon_area(poly3):
    from shapely.geometry import Polygon as SP
    return SP([(q[0], q[1]) for q in poly3]).area


def build_chimneys(H, items):
    """Chimney bodies: shaft from 0.3 m below the roof surface at its lowest corner up to top_z, plus a cap. Positions from the roof lane when
    given (items = [{id, x, y, w, d, yaw_deg, top_z | top_above_roof_m, shaft, cap, label, source}]), else default_chimneys."""
    els = []
    for it in items:
        x, y = it["x"], it["y"]
        w, d = it["w"], it["d"]
        yaw = math.radians(it.get("yaw_deg", 0.0))
        c, s = math.cos(yaw), math.sin(yaw)
        corners = [(x + dx * c - dy * s, y + dx * s + dy * c) for dx, dy in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]
        zr = [H.roof.z(*p) for p in corners]
        top = it["top_z"] if "top_z" in it else max(zr) + it.get("top_above_roof_m", 0.9)
        e = Element(it.get("id", "chimney"), "chimney", it.get("label", "Illustrative"), it.get("source", "position from the roof lane"),
                    dims={"width": dim(w, 0.15), "depth": dim(d, 0.15), "top_z": dim(top, 0.25), "x": dim(x, 1.0), "y": dim(y, 1.0)})
        zbox(x, y, w, d, min(zr) - 0.3, top, yaw, e.part(it.get("shaft", "masonry")))
        zbox(x, y, w + 0.1, d + 0.1, top, top + 0.07, yaw, e.part(it.get("cap", "masonry")))
        els.append(e)
    return els



# ---------------------------------------------------------------------------------------------------- ground patch
def build_ground_patch(H):
    """The bare earth under and beside the house, re-estimated from the cells outside it (the state bare-earth model interpolates
    straight across the footprint and deck). The walls and steps stand on this surface. It joins the raw 3-ft cells at its edge, so the
    GPU lane cuts its own terrain inside H.ground_patch_polygon and uses this instead (or skips it if its terrain is already re-estimated)."""
    from shapely.geometry import Polygon as SP
    from shapely.ops import unary_union as uu
    T = H.terrain
    mask = T.refilled_mask
    ny, nx = mask.shape
    S = mask.copy()
    for r in range(ny):                      # one extra ring so the patch edge sits on unchanged cells
        for c in range(nx):
            if mask[r, c]:
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if 0 <= r + dr < ny and 0 <= c + dc < nx:
                            S[r + dr, c + dc] = True
    x, y = T.cell_xy()
    e = Element("ground_patch", "ground", "Inferred",
                "2019 3-ft bare-earth cells; the cells under and within %.1f m of the footprint and deck are re-estimated from the cells outside "
                "(inverse distance, 8 nearest) because the state model interpolates across buildings (raw DTM at the north wall is 0.5 m too high)" % H.mask_halo,
                dims={"cells": dim(int(S.sum()), 0, "count"), "re_estimated_cells": dim(int(mask.sum()), 0, "count"), "sigma": dim(SIGMA_DTM * 2, 0.0)})
    m = e.part("earth")
    quads = []
    for r in range(ny - 1):
        for c in range(nx - 1):
            if S[r, c] and S[r + 1, c] and S[r, c + 1] and S[r + 1, c + 1]:
                A = (x[r, c], y[r, c], T.z_grid[r, c]); B = (x[r, c + 1], y[r, c + 1], T.z_grid[r, c + 1])
                C = (x[r + 1, c + 1], y[r + 1, c + 1], T.z_grid[r + 1, c + 1]); D = (x[r + 1, c], y[r + 1, c], T.z_grid[r + 1, c])
                m.quad(A, D, C, B)
                quads.append(SP([A[:2], B[:2], C[:2], D[:2]]))
    poly = uu(quads).buffer(1e-4) if quads else None
    if poly is not None and poly.geom_type == "MultiPolygon":
        poly = max(poly.geoms, key=lambda g: g.area)
    if poly is not None:
        poly = poly.simplify(0.03)
    H.ground_patch_polygon = [[round(float(a), 3), round(float(b), 3)] for a, b in list(poly.exterior.coords)] if poly is not None else None
    return e
