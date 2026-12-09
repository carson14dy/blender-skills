"""body_elements.py - every element of the house body as meshes (pure numpy/shapely, no bpy).

Each Element has an id, a value label (Draft | Inferred | Illustrative; nothing here is Measured), a source sentence, dimensions with a
+- and a list of mesh parts keyed by material name. build_body.py turns them into the HouseBody collection.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import Polygon, box as sbox
from shapely.ops import unary_union

from body_geom import (Frame, Mesh, bar, fbox, fextrude, prism, quad_hint, rdp, strip, triangulate_with_holes, zbox)
from body_plan import (FLOOR_ZONE, FT, OVERHANG, SKIRT, STEM_H, T_ROOF, WALL_T, Wall)

IN = 0.0254


def dim(v, pm, unit="m"):
    return {"value": round(float(v), 3), "pm": round(float(pm), 3), "unit": unit}


@dataclass
class Element:
    id: str
    kind: str
    label: str
    source: str
    parts: dict = field(default_factory=dict)       # material -> Mesh
    dims: dict = field(default_factory=dict)
    notes: str = ""

    def part(self, mat) -> Mesh:
        return self.parts.setdefault(mat, Mesh())

    def empty(self):
        return all(m.empty() for m in self.parts.values())


@dataclass
class Opening:
    id: str
    wall: str
    kind: str                # window | door | slider | garage
    s_c: float               # centre along the wall
    w: float
    z0: float                # sill / threshold z (absolute)
    z1: float                # head z
    level: str = "upper"     # upper | basement | garage
    note: str = ""

    @property
    def s0(self):
        return self.s_c - self.w / 2

    @property
    def s1(self):
        return self.s_c + self.w / 2


# ------------------------------------------------------------------------------------------------------------ walls
def _tri_mesh(m: Mesh, polys, fr: Frame, d, flip=False):
    for P in polys:
        geoms = [P] if P.geom_type == "Polygon" else list(P.geoms)
        for g in geoms:
            if g.is_empty or g.area < 1e-9:
                continue
            for tri in triangulate_with_holes(g):
                pts = [fr.pt(s, d, z) for s, z in tri]
                m.face(pts[::-1] if flip else pts)


def wall_corner_trim(w: Wall):
    """inner offsets at both ends from the corner angle (convex corner trims the inner face)."""
    return None


def build_wall(B, w: Wall, holes):
    """Siding + concrete stem + reveals + hidden inner face and top, as one Element."""
    s, top, g = w.s, w.top, w.ground
    ti = rdp(s, top, 0.004)
    gi = rdp(s, g - SKIRT, 0.01)
    bottom = [(float(s[i]), float(g[i] - SKIRT)) for i in gi]
    topl = [(float(s[i]), float(top[i])) for i in ti[::-1]]
    wall_full = Polygon(bottom + topl)
    stem = w.stem_z
    si = rdp(w.stem_s, stem, 0.004)
    stem_pts = [(float(w.stem_s[i]), float(stem[i])) for i in si[::-1]]
    conc_full = Polygon(bottom + stem_pts)
    hole_boxes = [sbox(h.s0, h.z0, h.s1, h.z1) for h in holes]
    hu = unary_union(hole_boxes) if hole_boxes else None
    siding = wall_full.difference(conc_full)
    concrete = conc_full
    if hu is not None:
        siding = siding.difference(hu)
        concrete = concrete.difference(hu)
    e = Element(w.id, "wall", "Inferred", "", dims={})
    _tri_mesh(e.part("siding"), [siding], w.fr, 0.0)
    _tri_mesh(e.part("concrete"), [concrete], w.fr, 0.0)
    # hidden inner face (same shape, one wall thickness in, facing in), clipped by the corner mitre
    c0, c1 = B.corner_trim[w.idx]
    inner = wall_full.difference(hu) if hu is not None else wall_full
    inner = inner.intersection(sbox(c0, -50, w.L - c1, 50))
    _tri_mesh(e.part("interior"), [inner], w.fr, -WALL_T, flip=True)
    # reveals
    tm = e.part("trim")
    for h in holes:
        P = lambda ss, dd, zz: w.fr.pt(ss, dd, zz)
        quad_hint(tm, [P(h.s0, 0, h.z0), P(h.s1, 0, h.z0), P(h.s1, -WALL_T, h.z0), P(h.s0, -WALL_T, h.z0)], (0, 0, 1))      # sill
        quad_hint(tm, [P(h.s0, 0, h.z1), P(h.s1, 0, h.z1), P(h.s1, -WALL_T, h.z1), P(h.s0, -WALL_T, h.z1)], (0, 0, -1))    # head
        t = np.array([w.fr.t[0], w.fr.t[1], 0.0])
        quad_hint(tm, [P(h.s0, 0, h.z0), P(h.s0, -WALL_T, h.z0), P(h.s0, -WALL_T, h.z1), P(h.s0, 0, h.z1)], t)               # left jamb faces +t
        quad_hint(tm, [P(h.s1, 0, h.z0), P(h.s1, -WALL_T, h.z0), P(h.s1, -WALL_T, h.z1), P(h.s1, 0, h.z1)], -t)              # right jamb faces -t
    # top face (hidden under the roof)
    A = [w.fr.pt(float(s[i]), 0.0, float(top[i])) for i in ti]
    Bp = [w.fr.pt(float(s[i]), -WALL_T, float(top[i])) for i in ti]
    topm = e.part("siding")
    for i in range(len(A) - 1):
        quad_hint(topm, [A[i], A[i + 1], Bp[i + 1], Bp[i]], (0, 0, 1))
    return e


def corner_trims(walls):
    """Mitre offsets of the inner face at each end of each wall (m): convex corners trim by the thickness."""
    n = len(walls)
    out = []
    for i, w in enumerate(walls):
        p, q = walls[i - 1], walls[(i + 1) % n]
        def off(a, b):
            cr = a.fr.t[0] * b.fr.t[1] - a.fr.t[1] * b.fr.t[0]                    # >0 left turn = convex for a CCW outline
            ang = math.atan2(cr, float(a.fr.t @ b.fr.t))
            return WALL_T * math.tan(ang / 2) if abs(ang) < math.radians(150) else 0.0
        out.append((max(0.0, off(p, w)), max(0.0, off(w, q))))
    return out


def corner_boards(B):
    """White 3.5 in corner boards from the stem to the wall top, one per outline corner."""
    e = Element("corner_boards", "trim", "Illustrative",
                "Plain white corner boards at every outline corner (street-image description: white trim and corner boards); size is typical.",
                dims={"width": dim(0.09, 0.02), "proud": dim(0.025, 0.01)})
    m = e.part("trim")
    walls = B.walls
    n = len(walls)
    for i in range(n):
        wi, wj = walls[i], walls[(i + 1) % n]
        C = wi.b
        cr = wi.fr.t[0] * wj.fr.t[1] - wi.fr.t[1] * wj.fr.t[0]
        if abs(cr) < 0.05:
            continue
        bw, pr = 0.09, 0.025
        A0 = C - wi.fr.t * bw
        B0 = C + wj.fr.t * bw
        l1 = (A0 + wi.fr.n * pr, wi.fr.t)
        l2 = (B0 + wj.fr.n * pr, wj.fr.t)
        Co = _isect(C + wi.fr.n * pr, wi.fr.t, C + wj.fr.n * pr, wj.fr.t)
        if Co is None:
            continue
        pts = [tuple(A0), tuple(A0 + wi.fr.n * pr), tuple(Co), tuple(B0 + wj.fr.n * pr), tuple(B0), tuple(C)]
        if cr < 0:                                                                # reflex corner: board sits in the notch
            pts = [tuple(A0), tuple(A0 + wi.fr.n * pr), tuple(Co), tuple(B0 + wj.fr.n * pr), tuple(B0), tuple(C)]
        P = Polygon(pts)
        if not P.is_valid or P.area < 1e-6:
            continue
        zt = min(float(wi.top[-1]), float(wj.top[0])) - 0.01
        zb = max(float(wi.stem_z[-1]), float(wj.stem_z[0])) - 0.02
        zb = min(zb, zt - 0.5)
        prism(pts, zb, zt, m, cap_bottom=False)
    return e


def _isect(p1, d1, p2, d2):
    A = np.array([[d1[0], -d2[0]], [d1[1], -d2[1]]])
    if abs(np.linalg.det(A)) < 1e-9:
        return None
    t = np.linalg.solve(A, np.array(p2) - np.array(p1))
    return np.array(p1) + t[0] * np.array(d1)


# ------------------------------------------------------------------------------------------------------- openings
def _casing(m, w: Wall, o: Opening, bw=0.09, th=0.022, nose=True):
    f = w.fr
    s0, s1, z0, z1 = o.s0, o.s1, o.z0, o.z1
    fbox(f, s0 - bw, s0, 0, th, z0 - (0.06 if nose else 0), z1 + bw, m)          # left
    fbox(f, s1, s1 + bw, 0, th, z0 - (0.06 if nose else 0), z1 + bw, m)          # right
    fbox(f, s0, s1, 0, th, z1, z1 + bw, m)                                       # head
    if nose:
        fbox(f, s0 - bw - 0.02, s1 + bw + 0.02, 0, 0.055, z0 - 0.06, z0 - 0.02, m)   # sill with a nose


def build_opening(B, w: Wall, o: Opening):
    lab = "Illustrative"
    src = ("Position and size typical for a 1960s-70s ranch (street-image description: %s); not measured." % o.note) if o.note else \
        "Position and size typical for a 1960s-70s ranch; not measured."
    e = Element(o.id, o.kind, lab, src, dims={"width": dim(o.w, 0.15), "height": dim(o.z1 - o.z0, 0.1), "sill_z": dim(o.z0, 0.15),
                                               "along_wall_s": dim(o.s_c, 0.5)}, notes="level: %s; wall: %s" % (o.level, w.id))
    f = w.fr
    tr, gl, it = e.part("trim"), e.part("glass"), e.part("interior")
    fw = 0.055                                                                   # frame member width
    d_fr0, d_fr1 = -0.07, -0.13                                                  # frame depth (in the reveal)
    s0, s1, z0, z1 = o.s0, o.s1, o.z0, o.z1
    if o.kind in ("window", "slider"):
        _casing(tr, w, o)
        for (a, b, c, d_) in ((s0, s0 + fw, z0, z1), (s1 - fw, s1, z0, z1), (s0, s1, z0, z0 + fw), (s0, s1, z1 - fw, z1)):
            fbox(f, a, b, d_fr1, d_fr0, c, d_, tr)
        if o.kind == "window" or o.w > 1.0:
            fbox(f, (s0 + s1) / 2 - 0.025, (s0 + s1) / 2 + 0.025, d_fr1, d_fr0, z0, z1, tr)     # meeting stile of a slider
        fbox(f, s0 + fw, s1 - fw, -0.105, -0.098, z0 + fw, z1 - fw, gl)
        fbox(f, s0, s1, -WALL_T + 0.02, -WALL_T + 0.03, z0, z1, it)
    elif o.kind == "slider_door":
        _casing(tr, w, o, nose=False)
        for (a, b, c, d_) in ((s0, s0 + fw, z0, z1), (s1 - fw, s1, z0, z1), (s0, s1, z0, z0 + 0.09), (s0, s1, z1 - fw, z1)):
            fbox(f, a, b, d_fr1, d_fr0, c, d_, tr)
        fbox(f, (s0 + s1) / 2 - 0.035, (s0 + s1) / 2 + 0.035, d_fr1, d_fr0, z0, z1, tr)
        fbox(f, s0 + fw, s1 - fw, -0.105, -0.098, z0 + 0.09, z1 - fw, gl)
        fbox(f, s0, s1, -WALL_T + 0.02, -WALL_T + 0.03, z0, z1, it)
        fbox(f, s0 - 0.02, s1 + 0.02, 0, 0.10, z0 - 0.05, z0, tr)               # threshold / sill
    elif o.kind == "door":
        _casing(tr, w, o, nose=False)
        dr = e.part("door")
        fbox(f, s0 + 0.01, s1 - 0.01, -0.10, -0.055, z0 + 0.0, z1 - 0.005, dr)
        # a small window in the upper third, a plain frame around it and a lever
        ww, wh = 0.30, 0.55
        cz = z0 + (z1 - z0) * 0.62
        sc = (s0 + s1) / 2 - 0.0
        fbox(f, sc - ww / 2 - 0.03, sc + ww / 2 + 0.03, -0.055, -0.035, cz - wh / 2 - 0.03, cz + wh / 2 + 0.03, tr)
        fbox(f, sc - ww / 2, sc + ww / 2, -0.04, -0.034, cz - wh / 2, cz + wh / 2, gl)
        fbox(f, s1 - 0.12, s1 - 0.06, -0.055, -0.02, z0 + (z1 - z0) * 0.45, z0 + (z1 - z0) * 0.45 + 0.03, tr)
        fbox(f, s0 - 0.02, s1 + 0.02, 0, 0.10, z0 - 0.04, z0, tr)
    elif o.kind == "garage":
        # white barn-style door: vertical boards, a flat border and an X brace, set in a trimmed opening
        gd = e.part("door_garage")
        fbox(f, s0 - 0.12, s0, 0, 0.025, z0, z1 + 0.12, tr)
        fbox(f, s1, s1 + 0.12, 0, 0.025, z0, z1 + 0.12, tr)
        fbox(f, s0 - 0.12, s1 + 0.12, 0, 0.025, z1, z1 + 0.12, tr)
        fbox(f, s0 + 0.01, s1 - 0.01, -0.12, -0.07, z0, z1 - 0.005, gd)                  # door leaf
        nb = int(round((s1 - s0) / 0.20))
        for k in range(nb):                                                              # board lines: proud boards with a shadow gap
            a = s0 + 0.03 + k * (s1 - s0 - 0.06) / nb
            fbox(f, a + 0.004, a + (s1 - s0 - 0.06) / nb - 0.004, -0.07, -0.055, z0 + 0.02, z1 - 0.03, gd)
        bw_ = 0.12
        fbox(f, s0 + 0.01, s0 + 0.01 + bw_, -0.055, -0.035, z0 + 0.02, z1 - 0.03, tr)    # frame stiles
        fbox(f, s1 - 0.01 - bw_, s1 - 0.01, -0.055, -0.035, z0 + 0.02, z1 - 0.03, tr)
        fbox(f, s0 + 0.01, s1 - 0.01, -0.055, -0.035, z0 + 0.02, z0 + 0.02 + bw_, tr)    # bottom rail
        fbox(f, s0 + 0.01, s1 - 0.01, -0.055, -0.035, z1 - 0.03 - bw_, z1 - 0.03, tr)    # top rail
        a0, a1, b0, b1 = s0 + 0.01 + bw_, s1 - 0.01 - bw_, z0 + 0.02 + bw_, z1 - 0.03 - bw_
        for (p, q) in (((a0, b0), (a1, b1)), ((a0, b1), (a1, b0))):                      # X brace
            ds, dz = q[0] - p[0], q[1] - p[1]
            L = math.hypot(ds, dz)
            nx, nz = -dz / L * 0.055, ds / L * 0.055
            poly = [(p[0] + nx, p[1] + nz), (q[0] + nx, q[1] + nz), (q[0] - nx, q[1] - nz), (p[0] - nx, p[1] - nz)]
            fextrude(f, poly, -0.055, -0.035, tr)
    return e


# ------------------------------------------------------------------------------------------------------- roof line
def _sample_run(w: Wall, B, s0, s1, ext0, ext1, step=0.25):
    """Positions on the drip edge along [s0 - ext0, s1 + ext1]: returns s, z of the roof surface at the drip edge."""
    a = s0 - ext0 if abs(s0) < 1e-6 else s0
    b = s1 + ext1 if abs(s1 - w.L) < 1e-6 else s1
    n = max(2, int(math.ceil((b - a) / step)) + 1)
    ss = np.linspace(a, b, n)
    zz = []
    for si in ss:
        p = w.a + w.fr.t * si + w.fr.n * w.overhang
        zz.append(B.roof.z(p[0], p[1]))
    return ss, np.array(zz)


def build_roofline(B):
    """Fascia, barge boards, soffits, gutters (all eave runs) and downspouts."""
    fas = Element("fascia_soffit", "roofline", "Illustrative",
                  "Fascia, barge boards and soffit at the lidar-fitted roof edge: 12 in overhang (lane default), 7.25 in board; not measured.",
                  dims={"overhang": dim(OVERHANG, 0.1), "board_height": dim(T_ROOF, 0.03)})
    gut = Element("gutters", "roofline", "Illustrative",
                  "White 5 in K-style gutters on every level eave run (street image: gutters on the front eave; the other eaves are assumed alike).",
                  dims={"width": dim(0.125, 0.01)})
    dsp = Element("downspouts", "roofline", "Illustrative",
                  "White 2x3 in downspouts: one at the west front corner (street image); the rest at corners are typical placements, not seen.",
                  dims={"section": dim(0.064, 0.01)})
    ft, fs, gm, dm = fas.part("trim"), fas.part("soffit"), gut.part("gutter"), dsp.part("gutter")
    n = len(B.walls)
    ds_list = []
    for w in B.walls:
        i = w.idx
        # extension of the drip edge past the wall-line ends (mitre of the overhang at convex / reflex corners)
        e0, e1 = B.drip_ext[i]
        f = w.fr
        for (s0, s1, kind) in w.runs:
            ss, zr = _sample_run(w, B, s0, s1, e0, e1)
            if len(ss) < 2 or ss[-1] - ss[0] < 0.05:
                continue
            ov = w.overhang
            keep = rdp(ss, zr, 0.004)
            for k in range(len(keep) - 1):
                a, b = keep[k], keep[k + 1]
                poly = [(ss[a], zr[a] - T_ROOF), (ss[b], zr[b] - T_ROOF), (ss[b], zr[b] - 0.01), (ss[a], zr[a] - 0.01)]
                fextrude(f, poly, ov - 0.032, ov, ft)
            if kind == "level":
                zs = float(np.mean(zr)) - T_ROOF
                fbox(f, ss[0], ss[-1], 0.0, ov - 0.03, zs - 0.012, zs, fs)
                zg0, zg1 = float(np.mean(zr)) - 0.14, float(np.mean(zr)) - 0.02
                g0 = ss[0] + (0.0 if B.corner_convex[w.idx][0] or abs(s0) > 1e-6 else 0.4)       # stop short of a concave corner: the gutter
                g1 = ss[-1] - (0.0 if B.corner_convex[w.idx][1] or abs(s1 - w.L) > 1e-6 else 0.4)   # would run into the other roof there
                fbox(f, g0, g1, ov, ov + 0.12, zg0, zg1, gm)
                B.gutter_runs.append((w.id, ss[0], ss[-1], zg0, zs))
            else:
                # rake soffit: from the wall top out to the drip edge, parallel to the roof
                for k in range(len(keep) - 1):
                    a, b = keep[k], keep[k + 1]
                    p = [f.pt(ss[a], 0.0, float(np.interp(ss[a], w.s, w.top))), f.pt(ss[b], 0.0, float(np.interp(ss[b], w.s, w.top))),
                         f.pt(ss[b], ov - 0.032, zr[b] - T_ROOF), f.pt(ss[a], ov - 0.032, zr[a] - T_ROOF)]
                    quad_hint(fs, p, (0, 0, -1))
    return [fas, gut, dsp], (ft, fs, gm, dm)


# ----------------------------------------------------------------------------------------- downspouts, one by one
def build_downspouts(B, dsp: Element):
    gm = dsp.part("gutter")
    n_ok = 0
    for (wid, s0, s1, zg0, zs) in B.gutter_runs:
        w = B.wall(wid)
        cands = []
        L = s1 - s0
        e0, e1 = B.drip_ext[w.idx]
        if L < 2.5:
            continue
        # start end: convex corner at the wall start; end: convex corner at the wall end, or the front notch of the main wall
        if abs(s0 - (-e0)) < 1e-3 or abs(s0) < 1e-3:
            if B.corner_convex[w.idx][0]:
                cands.append(("start", 0.14))
        if abs(s1 - (w.L + e1)) < 1e-3 or abs(s1 - w.L) < 1e-3:
            if B.corner_convex[w.idx][1] or (w.facing == "S" and not w.garage):
                cands.append(("end", w.L - 0.14))
        for tag, sc in cands:
            if any(o.wall == wid and o.s0 - 0.25 <= sc <= o.s1 + 0.25 for o in B.openings):
                continue
            if B.deck is not None and wid == B.deck_wall and B.deck["s0"] - 0.3 <= sc <= B.deck["s1"] + 0.3:
                continue
            f = w.fr
            dpos = w.overhang + 0.06
            p0 = f.pt(sc, dpos, zg0)
            z_e = zs - 0.12                                         # just below the soffit
            gz = B.terrain.z(*(w.a + w.fr.t * sc + w.fr.n * 0.06)) + 0.30
            # outlet drop, offset to the wall under the soffit, run down the wall, kick out at the bottom
            fbox(f, sc - 0.032, sc + 0.032, dpos - 0.0375, dpos + 0.0375, z_e, zg0 + 0.01, gm)
            a = f.pt(sc, dpos, z_e)
            b = f.pt(sc, 0.05, z_e - 0.30)
            bar(a, b, 0.064, 0.075, ref=(f.t[0], f.t[1], 0), m=gm)
            fbox(f, sc - 0.032, sc + 0.032, 0.0125, 0.0875, gz, z_e - 0.30, gm)
            kb = f.pt(sc, 0.05, gz + 0.05)
            ke = f.pt(sc, 0.40, gz - 0.12)
            bar(kb, ke, 0.064, 0.075, ref=(f.t[0], f.t[1], 0), m=gm)
            n_ok += 1
    dsp.notes = "%d downspouts" % n_ok
    return n_ok
