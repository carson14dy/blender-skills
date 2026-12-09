"""body_house.py - assemble the house body: plan, openings, elements, record. Pure numpy/shapely (no bpy)."""
from __future__ import annotations

import math

import numpy as np
from shapely.geometry import Polygon

import body_elements as BE
from body_elements import Element, Opening, dim
from body_geom import Frame, Mesh, bar, fbox, fextrude, prism, quad_hint, rdp, zbox
from body_plan import (stem_line, FLOOR_ZONE, FT, OVERHANG, SKIRT, STEM_H, T_ROOF, WALL_T, axis_theta, build_walls, fit_deck, first_floor_z,
                       hausdorff_move, lidar_deck_cells, load_inputs, outline_from_planes, snap_outline, wall_summary)

SIGMA_ROOF = 0.12
SIGMA_DTM = 0.10
PM_HEIGHT = 2 * math.hypot(SIGMA_ROOF, SIGMA_DTM)      # ~0.31 m: about two sigma of roof plane + bare earth


class House:
    mask_halo = 0.9

    def __init__(self, inputs_dir, roof_in_path=None, outline_path=None, county_deck_ft2=None):
        import json, os
        self.inputs_dir = inputs_dir
        self.roof_in, self.site, self.roof, self.terrain, self.dsm = None, None, None, None, None
        ri = json.load(open(roof_in_path or os.path.join(inputs_dir, "roof_in.json")))
        site = json.load(open(os.path.join(inputs_dir, "site.json")))
        from body_geom import Roof, Terrain
        self.roof_in = ri
        self.site = site
        self.roof = Roof(ri["planes"], ri.get("roof_z_sigma_m", SIGMA_ROOF))
        self.terrain = Terrain(site, "dtm")
        self.dsm = Terrain(site, "dsm")
        self.county = ri["county_record"]
        self.notes = []
        # ---- outline: given (consensus / stand-in) or the union of the roof planes
        if outline_path:
            o = json.load(open(outline_path))
            from shapely.geometry.polygon import orient as _orient
            raw = [tuple(p) for p in _orient(Polygon(o.get("polygon") or o["outline"]), 1.0).exterior.coords][:-1]      # CCW
            self.outline_info = {"source": o.get("source", outline_path), "label": o.get("label", "Draft"), "corner_sigma_m": o.get("corner_sigma_m") or o.get("cornerSigmaM")}
        else:
            raw = outline_from_planes(self.roof)
            self.outline_info = {"source": "union of the roof planes in plan view (no consensus outline given)", "label": "Draft"}
        self.theta = axis_theta(self.roof)
        self.outline_raw = raw
        self.outline = snap_outline(raw, self.theta)
        self.outline_info["moved_by_cleanup_m"] = round(hausdorff_move(raw, self.outline), 3)
        self.outline_info["points_raw"] = len(raw)
        self.outline_info["points"] = len(self.outline)
        self.outline_info["roof_axis_deg_math"] = round(self.theta, 2)
        self.terrain_raw = self.terrain
        self.walls, self.wall_line = build_walls(self.roof, self.terrain_raw, self.outline)
        # ---- back wall, deck and first floor (deck cells are tested against the raw bare earth: 1.8 m or more above it)
        back = [w for w in self.walls if w.facing == "N" and not w.garage]
        self.back = max(back, key=lambda w: w.L) if back else None
        self.deck, self.deck_wall, self.deck_cells = None, None, []
        self.ffe, self.ffe_info = 0.505, {"label": "Draft", "note": "no deck cells: default"}
        if self.back is not None:
            self.deck_cells = lidar_deck_cells(self.dsm, self.terrain_raw, self.back)
            self.deck = fit_deck(self.back, self.deck_cells, self.dsm, self.terrain_raw,
                                 county_area_ft2=county_deck_ft2 or self.county.get("deck_ft2", 320))
            self.deck_wall = self.back.id
            if self.deck["top_z"] is not None:
                self.ffe = first_floor_z(self.deck["top_z"])
                self.ffe_info = {"label": "Inferred", "note": "median lidar deck-floor cell (%d cells) + 0.05 m threshold" % self.deck["info"]["cells_floor"]}
            else:
                self.deck["top_z"] = self.ffe - 0.05
        # ---- ground: the bare-earth cells under and beside the footprint (and the deck) are interpolated by the state model, so
        #      re-estimate them from the cells outside (inverse distance) and build the walls on that
        from shapely.ops import unary_union
        mask_parts = [Polygon(self.outline)]
        if self.deck is not None:
            b, D = self.back, self.deck
            mask_parts.append(Polygon([tuple(b.a + b.fr.t * s_ + b.fr.n * d_) for s_, d_ in ((D["s0"], 0), (D["s1"], 0), (D["s1"], D["depth"]), (D["s0"], D["depth"]))]))
        self.ground_mask = unary_union(mask_parts).buffer(self.mask_halo, join_style=2)
        self.terrain = self.terrain_raw.refilled(self.ground_mask)
        self.walls, self.wall_line = build_walls(self.roof, self.terrain, self.outline)
        n = len(self.walls)
        self.corner_trim = BE.corner_trims(self.walls)
        self.corner_convex, self.drip_ext = [], []
        for i, w in enumerate(self.walls):
            p, q = self.walls[i - 1], self.walls[(i + 1) % n]
            cs = p.fr.t[0] * w.fr.t[1] - p.fr.t[1] * w.fr.t[0]
            ce = w.fr.t[0] * q.fr.t[1] - w.fr.t[1] * q.fr.t[0]
            self.corner_convex.append((cs > 0.05, ce > 0.05))
            e0 = -float((w.out_a - w.a) @ w.fr.t)
            e1 = float((w.out_b - w.a) @ w.fr.t) - w.L
            self.drip_ext.append((e0, e1))
        self.gutter_runs = []
        if self.back is not None:
            self.back = next(w for w in self.walls if w.id == self.back.id)
        for w in self.walls:
            w.stem_s, w.stem_z = stem_line(w, self.ffe)
        self.openings = []
        self.dropped_openings = []
        self.elements = []
        self.records = {}

    def wall(self, wid) -> "Wall":
        for w in self.walls:
            if w.id == wid:
                return w
        raise KeyError(wid)

    # ---------------------------------------------------------------------------------------------------- openings
    def plan_openings(self):
        ffe = self.ffe
        ops = []
        W = lambda role: [w for w in self.walls if role(w)]
        front = max(W(lambda w: w.facing == "S" and not w.garage), key=lambda w: w.L, default=None)
        gfront = max(W(lambda w: w.facing == "S" and w.garage), key=lambda w: w.L, default=None)
        west = max(W(lambda w: w.facing == "W" and not w.garage), key=lambda w: w.L, default=None)
        east = max(W(lambda w: w.facing == "E"), key=lambda w: w.L, default=None)
        sill_up = ffe + 1.05
        # --- front (south) wall of the main block: sliders and two doors, west to east
        if front is not None:
            seq = [("window", 4), ("window", 4), ("door", 3), ("window", 4), ("window", 4), ("door", 3)]
            while True:
                widths = [v * FT for _, v in seq]
                free = front.L - 2 * 0.5 - sum(widths)
                gap = free / (len(seq) - 1)
                if gap >= 0.36 or len(seq) <= 4:
                    break
                k = max(i for i, (kd, _) in enumerate(seq) if kd == "window")
                seq.pop(k)
            x = 0.5
            wi = di = 0
            for (kd, ft), wd in zip(seq, widths):
                sc = x + wd / 2
                if kd == "window":
                    wi += 1
                    ops.append(Opening("win_S_%d" % wi, front.id, "window", sc, wd, sill_up, sill_up + 3 * FT, "upper",
                                       "about 4-5 horizontal sliders on the front, 3x4 to 3x5 ft; positions Illustrative"))
                else:
                    di += 1
                    ops.append(Opening("door_S_%d" % di, front.id, "door", sc, wd, ffe, ffe + 2.03, "upper",
                                       ("light-coloured front door with a small window, left of centre" if di == 1 else
                                        "second light door further east near the garage") + "; positions Illustrative"))
                x += wd + gap
        # --- garage gable: the wide barn-style door, centred
        if gfront is not None:
            wd = min(16 * FT, gfront.L - 1.5)
            zg = float(np.interp(gfront.L / 2, gfront.s, gfront.ground)) + 0.04
            ops.append(Opening("door_garage", gfront.id, "garage", gfront.L / 2, wd, zg, zg + 7 * FT, "garage",
                               "wide white barn-style door with an X brace on the street-facing gable"))
        # --- back (north) wall: sliders on the upper floor (onto the deck) and at basement level, nearly centred, plus windows
        if self.back is not None and self.deck is not None:
            b = self.back
            sc = (self.deck["s0"] + self.deck["s1"]) / 2
            ops.append(Opening("slider_N_upper", b.id, "slider_door", sc, 6 * FT, ffe, ffe + 2.03, "upper",
                               "owner: one sliding door on the upper floor onto the deck, nearly centred"))
            g = float(np.interp(sc, b.s, b.ground))
            ops.append(Opening("slider_N_basement", b.id, "slider_door", sc, 6 * FT, g + 0.12, g + 0.12 + 2.03, "basement",
                               "owner: one sliding door at basement level, nearly centred"))
            for k, off in enumerate((-3.6, 3.6, -6.6, 6.6)):
                s2 = sc + off
                if s2 - 0.61 < 0.6 or s2 + 0.61 > b.L - 0.6:
                    continue
                ops.append(Opening("win_N_up_%d" % (k + 1), b.id, "window", s2, 4 * FT, sill_up, sill_up + 3 * FT, "upper",
                                   "window on the back wall, typical"))
                g2 = float(np.interp(s2, b.s, b.ground))
                if abs(off) < 5:
                    ops.append(Opening("win_N_bsmt_%d" % (k + 1), b.id, "window", s2, 4 * FT, g2 + 0.95, g2 + 0.95 + 3 * FT, "basement",
                                       "basement window on the walkout wall, typical"))
        # --- west gable end
        if west is not None:
            for k, f in enumerate((0.3, 0.7)):
                ops.append(Opening("win_W_%d" % (k + 1), west.id, "window", west.L * f, 4 * FT, sill_up, sill_up + 3 * FT, "upper",
                                   "west end window, typical"))
            g2 = float(np.interp(west.L * 0.3, west.s, west.ground))
            ops.append(Opening("win_W_bsmt", west.id, "window", west.L * 0.3, 3 * FT, g2 + 0.95, g2 + 0.95 + 2.5 * FT, "basement",
                               "basement window on the west end, typical"))
        # --- the garage's north face (the jog: the garage sticks out east past the house wall, owner-confirmed): back door near the
        #     house/garage corner, opening onto a landing in the nook; the concrete steps run north along the house's east wall
        self.nook = None
        for w in self.walls:
            if w.garage and w.facing == "N" and w.L > 1.8:
                nxt = self.walls[(w.idx + 1) % len(self.walls)]          # CCW: the garage north face runs west into the corner, then the house east wall
                if nxt.facing == "E" and not nxt.garage or nxt.facing == "E":
                    sd = w.L - 1.25                                      # door centre 1.25 m from the corner
                    zl = self._garage_slab()
                    ops.append(Opening("door_garage_back", w.id, "door", sd, 3 * FT, zl, zl + 2.03, "garage",
                                       "owner: a door at the back of the garage near the house/garage corner"))
                    self.nook = {"door_wall": w.id, "house_wall": nxt.id, "door_s": sd}
                    break
        self.openings = self._validate(ops)

    def _garage_slab(self):
        g = [w for w in self.walls if w.garage and w.facing == "S"]
        if not g:
            return 0.15
        w = g[0]
        return float(np.interp(w.L / 2, w.s, w.ground)) + 0.04

    def _validate(self, ops):
        ok = []
        for o in ops:
            w = self.wall(o.wall)
            reason = None
            if o.s0 < 0.35 or o.s1 > w.L - 0.35:
                reason = "too close to a corner"
            top_l = float(np.interp(o.s0, w.s, w.top)); top_r = float(np.interp(o.s1, w.s, w.top))
            if o.z1 > min(top_l, top_r) - 0.15:
                reason = "head %.2f too close to the wall top %.2f" % (o.z1, min(top_l, top_r))
            g_l = float(np.interp(o.s0, w.s, w.ground)); g_r = float(np.interp(o.s1, w.s, w.ground))
            if o.kind == "window" and o.z0 < float(np.max(np.interp([o.s0, o.s1], w.stem_s, w.stem_z))) + 0.2:
                reason = "sill below the foundation stem"
            if o.kind in ("window",) and o.level == "basement" and o.z1 > self.ffe - FLOOR_ZONE - 0.05:
                reason = "head into the floor system"
            for p in ok:
                if p.wall == o.wall and not (o.s1 + 0.3 < p.s0 or o.s0 - 0.3 > p.s1) and not (o.z1 < p.z0 or o.z0 > p.z1):
                    reason = "overlaps %s" % p.id
            if reason:
                self.dropped_openings.append({"id": o.id, "reason": reason})
            else:
                ok.append(o)
        return ok

    # ---------------------------------------------------------------------------------------------------- assembly
    def build(self, roof_items=None, chimneys_path=None):
        import os
        cp = chimneys_path or os.path.join(self.inputs_dir, "chimneys.json")
        self.chimney_items = BS_chimneys(self, cp)
        self.plan_openings()
        els = []
        by_wall = {}
        for o in self.openings:
            by_wall.setdefault(o.wall, []).append(o)
        for w in self.walls:
            e = BE.build_wall(self, w, by_wall.get(w.id, []))
            h = (w.top - w.ground)
            e.label = "Inferred"
            e.source = ("wall height = roof underside (roof planes minus %.2f m of rafter and sheathing) down to the 2019 3-ft lidar bare earth; "
                        "plan from the outline inset %.2f m (assumed overhang); thickness %.2f m typical" % (T_ROOF, w.overhang, WALL_T))
            e.dims = {"length": dim(w.L, 0.3), "height_mean": dim(h.mean(), PM_HEIGHT), "height_max": dim(h.max(), PM_HEIGHT),
                      "top_mean_z": dim(w.top.mean(), 0.2), "ground_mean_z": dim(w.ground.mean(), SIGMA_DTM * 2),
                      "thickness": dim(WALL_T, 0.05), "facing_deg": dim(w.az_out, 3.0, "deg")}
            e.notes = "kind %s%s; stem %.2f m of concrete above the bare earth, siding above; %d openings" % (
                w.kind, ", garage" if w.garage else "", STEM_H, len(by_wall.get(w.id, [])))
            els.append(e)
        els.append(BE.corner_boards(self))
        for o in self.openings:
            els.append(BE.build_opening(self, self.wall(o.wall), o))
        rl, parts = BE.build_roofline(self)
        BE.build_downspouts(self, rl[2])
        els.extend(rl)
        import body_site as BS
        els.extend(BS.build_site_elements(self))
        els.extend(BS.build_chimneys(self, roof_items if roof_items else self.chimney_items))
        self.elements = [e for e in els if not e.empty()]
        return self.elements


def BS_chimneys(H, path):
    import os
    import body_site as BS
    return BS.chimneys_from_lane(H, path) if os.path.exists(path) else []


def _line_isect(p1, d1, p2, d2):
    A = np.array([[d1[0], -d2[0]], [d1[1], -d2[1]]])
    if abs(np.linalg.det(A)) < 1e-9:
        return None
    t = np.linalg.solve(A, np.array(p2) - np.array(p1))
    return np.array(p1) + t[0] * np.array(d1)
