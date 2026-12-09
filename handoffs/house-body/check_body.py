#!/usr/bin/env python3
"""check_body.py - offline checks of the house body. Reads out/body.glb + body.json and rebuilds the plan from the inputs (no network, no bpy).

    python3 check_body.py --out out [--inputs inputs] [--roof-in ...] [--outline ...] [--roof-glb roof.glb] [--write]

Checks (each prints PASS / FAIL / INFO with its numbers; exit 1 on any FAIL; --write adds them to body.json under "checks"):
  C1  walls meet the roof soffit: the wall top read back from body.glb is within 2 cm of the roof underside (roof - 0.20 m) every 2 cm
  C2  nothing pokes through the roof: every body vertex under the roof plan is at or below the roof surface (chimney bodies excepted)
  C3  wall height per side vs lidar eave minus ground, within the +-  (ground = re-estimated bare earth; the raw bare earth is reported too)
  C4  deck area vs the county 320 ft2, within +-15%; the lidar deck cells lie inside the deck plan
  C5  wall plan area vs the county first floor (REPORT ONLY, never forced)
  C6  no address, place, coordinate or path text in body.glb, body.json, body.blend
  C7  labels: every element has Draft | Inferred | Illustrative (never Measured), a source, and a +- on every dimension
  C8  plausible scale: wall heights, first floor, door and window sizes, deck rail, steps in typical ranges
  C9  openings sit inside their walls with a head below the wall top; nothing overlaps
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import struct
import sys

import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from body_geom import Roof, RoofMeshRef  # noqa: E402
from body_house import PM_HEIGHT, House  # noqa: E402
from body_plan import FT, T_ROOF, STEM_H  # noqa: E402

TOKENS = [r"discovery", r"(?<![\d.])1601(?![\d.])", r"sioux", r"missoula", r"\b42nd\b", r"(?<![\d.])2238(?![\d.])", r"montana",
          r"south dakota", r"rooftec", r"deyoung", r"43\.531\d", r"46\.829\d", r"-96\.82\d", r"-114\.03\d", r"/tmp/", r"/home/", r"scratchpad",
          r"claude", r"@[a-z0-9-]+\.(com|net|org)"]


# --------------------------------------------------------------------------------------------------------------- glb
def read_glb(path):
    b = open(path, "rb").read()
    magic, ver, ln = struct.unpack("<III", b[:12])
    assert magic == 0x46546C67, "not a glb"
    off, j, binch = 12, None, None
    while off < len(b):
        cl, ct = struct.unpack("<II", b[off:off + 8])
        data = b[off + 8:off + 8 + cl]
        if ct == 0x4E4F534A:
            j = json.loads(data)
        elif ct == 0x004E4942:
            binch = data
        off += 8 + cl
    return j, binch


def glb_objects(path):
    """{node name: {'tris': (n,3,3) in glTF axes, 'extras': dict, 'material': name}} (one mesh primitive per node here)."""
    j, binch = read_glb(path)
    out = {}
    for nd in j["nodes"]:
        if "mesh" not in nd:
            continue
        m = j["meshes"][nd["mesh"]]
        tris = []
        mats = []
        for p in m["primitives"]:
            acc = j["accessors"][p["attributes"]["POSITION"]]
            bv = j["bufferViews"][acc["bufferView"]]
            pos = np.frombuffer(binch, dtype=np.float32, count=acc["count"] * 3, offset=bv.get("byteOffset", 0) + acc.get("byteOffset", 0)).reshape(-1, 3)
            if "indices" in p:
                ia = j["accessors"][p["indices"]]
                ib = j["bufferViews"][ia["bufferView"]]
                dt = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32}[ia["componentType"]]
                idx = np.frombuffer(binch, dtype=dt, count=ia["count"], offset=ib.get("byteOffset", 0) + ia.get("byteOffset", 0)).astype(int)
            else:
                idx = np.arange(len(pos))
            tris.append(pos[idx].reshape(-1, 3, 3))
            mats.append(j["materials"][p["material"]]["name"] if "material" in p else None)
        T = np.array(nd.get("translation", [0, 0, 0]), float)
        if T.any() and len(tris):
            tris = [t + T.astype(np.float32) for t in tris]
        ex = dict(nd.get("extras") or {})
        ex.update(m.get("extras") or {})
        out[nd["name"]] = {"tris": np.concatenate(tris) if tris else np.zeros((0, 3, 3)), "extras": ex, "material": mats[0] if mats else None}
    return out, j


def gl_to_local(tris, cx, cy):
    """glTF (x, y up, z) -> local (x east, y north, z up) with the recentre added back."""
    t = np.array(tris, float)
    return np.stack([t[..., 0] + cx, -t[..., 2] + cy, t[..., 1]], axis=-1)


# --------------------------------------------------------------------------------------------------------------- helpers
class Report:
    def __init__(self):
        self.rows = []

    def add(self, cid, status, title, detail, **data):
        self.rows.append({"id": cid, "status": status, "title": title, "detail": detail, **data})
        print("%-4s %-5s %s - %s" % (cid, status, title, detail))

    @property
    def failed(self):
        return [r for r in self.rows if r["status"] == "FAIL"]


def ray_down(tris, x, y):
    """Highest z where a vertical line at (x, y) crosses a set of triangles (n,3,3), or None."""
    a, b, c = tris[:, 0, :2], tris[:, 1, :2], tris[:, 2, :2]
    d = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    ok = np.abs(d) > 1e-12
    dd = np.where(ok, d, 1)
    w1 = ((b[:, 1] - c[:, 1]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / dd
    w2 = ((c[:, 1] - a[:, 1]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / dd
    w3 = 1 - w1 - w2
    hit = ok & (w1 >= -1e-6) & (w2 >= -1e-6) & (w3 >= -1e-6)
    if not hit.any():
        return None
    z = w1 * tris[:, 0, 2] + w2 * tris[:, 1, 2] + w3 * tris[:, 2, 2]
    return float(z[hit].max())


# --------------------------------------------------------------------------------------------------------------- checks
def run_checks(out, H: House, roof_glb=None, report=None):
    R = report or Report()
    rec = json.load(open(os.path.join(out, "body.json")))
    glb_path = os.path.join(out, "body.glb")
    objs, jglb = glb_objects(glb_path)
    cx, cy = H.roof_in.get("glb_recentre_xy", [0.0, 0.0])
    loc = {k: gl_to_local(v["tris"], cx, cy) for k, v in objs.items()}
    # the roof reference: independent triangles (roof.glb if given, else the roof planes' triangulation)
    if roof_glb:
        ro, _ = glb_objects(roof_glb)
        tri_roof = gl_to_local(ro["Roof"]["tris"], cx, cy)
        roof_src = "roof.glb"
    else:
        tri_roof = H.roof.triangles()
        roof_src = "roof planes (triangulated)"
    # the stand-in roof overlaps nothing; take the highest surface where triangles overlap (cross gable)
    roof_ref = RoofMeshRef(tri_roof)
    plan = unary_union([Polygon(t[:, :2]) for t in tri_roof if abs(Polygon(t[:, :2]).area) > 1e-9])

    # ---- C1 walls meet the soffit
    worst, n_s, n_step, per_wall = 0.0, 0, 0, {}
    for w in H.walls:
        tris = np.concatenate([loc[k] for k in loc if k == "%s.siding" % w.id or k == w.id] or [np.zeros((0, 3, 3))])
        tris = tris[np.abs(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])[:, 2]) > 1e-6] if len(tris) else tris   # horizontal-ish faces
        ws = 0.0
        for s in np.arange(0.01, w.L - 0.01, 0.02):
            p_wall = w.a + w.fr.t * s
            p_in = p_wall - w.fr.n * 0.05
            zt = ray_down(tris, p_in[0], p_in[1])
            zr = roof_ref.z(p_wall[0], p_wall[1])
            if zt is None or zr is None:
                continue
            zn = [roof_ref.z(*(p_wall + w.fr.t * k)) for k in (0.02, -0.02)]
            if any(q is not None and abs(q - zr) > 0.03 for q in zn):
                n_step += 1                      # within 2 cm of a step between two roof planes: the soffit line is not defined there
                continue
            dz = abs(zt - (zr - T_ROOF))
            ws = max(ws, dz)
            n_s += 1
        per_wall[w.id] = round(ws, 4)
        worst = max(worst, ws)
    R.add("C1", "PASS" if worst <= 0.02 and n_s > 100 else "FAIL", "walls meet the roof soffit within 2 cm",
          "worst |wall top - (roof - %.2f)| = %.1f mm over %d samples every 2 cm; per wall (mm) %s; %d samples skipped at roof steps; roof from %s" % (
              T_ROOF, worst * 1000, n_s, {k: round(v * 1000, 1) for k, v in per_wall.items()}, n_step, roof_src), worst_mm=worst * 1000, samples=n_s)

    # ---- C2 nothing pokes through the roof
    maxx, bad, tested = -1e9, [], 0
    for k, t in loc.items():
        if k.startswith("chimney"):
            continue
        V = t.reshape(-1, 3)
        V = V[np.unique(np.round(V, 4), axis=0, return_index=True)[1]]
        for v in V:
            if not plan.buffer(-1e-3).contains(Point(v[0], v[1])):
                continue
            zr = roof_ref.z(v[0], v[1])
            if zr is None:
                continue
            tested += 1
            ex = v[2] - zr
            maxx = max(maxx, ex)
            if ex > 0.005:
                bad.append((k, [round(float(q), 3) for q in v], round(float(ex), 3)))
    R.add("C2", "PASS" if not bad else "FAIL", "nothing pokes through the roof",
          "%d vertices under the roof plan tested against %s; highest excess %.1f mm; %d above +5 mm%s" % (
              tested, roof_src, maxx * 1000, len(bad), (" e.g. %s" % bad[:3]) if bad else ""), vertices=tested, max_excess_mm=maxx * 1000)

    # ---- C3 wall heights per side vs lidar eave minus ground
    rows = []
    for side in "NESW":
        ws = [w for w in H.walls if w.facing == side]
        if not ws:
            continue
        num = den = 0.0
        body_h = lid_h = lid_raw = 0.0
        for w in ws:
            for s in np.arange(0.1, w.L, 0.25):
                p = w.a + w.fr.t * s
                pin = p - w.fr.n * 0.7
                zm_in = H.roof.z(pin[0], pin[1])
                zd = H.dsm.z(pin[0], pin[1])
                zg_raw = H.terrain_raw.z(p[0], p[1])
                if abs(zd - zm_in) > 0.6 or (zd - H.terrain_raw.z(pin[0], pin[1])) > 12:
                    continue                                   # canopy / chimney / other: not roof
                zr = H.roof.z(p[0], p[1]) + (zd - zm_in)        # eave roof height as the lidar sees it
                zg = float(np.interp(s, w.s, w.ground))
                zt = float(np.interp(s, w.s, w.top)) + T_ROOF   # body: roof surface at the wall line
                body_h += (zt - zg) * 1
                lid_h += (zr - zg)
                lid_raw += (zr - zg_raw)
                num += 1
        if num == 0:
            continue
        rows.append({"side": side, "samples": int(num), "body_eave_minus_ground_m": round(body_h / num, 3),
                     "lidar_eave_minus_ground_m": round(lid_h / num, 3), "lidar_eave_minus_raw_dtm_m": round(lid_raw / num, 3),
                     "pm_m": round(PM_HEIGHT, 2)})
    bad = [r for r in rows if abs(r["body_eave_minus_ground_m"] - r["lidar_eave_minus_ground_m"]) > PM_HEIGHT]
    info_raw = [r for r in rows if abs(r["body_eave_minus_ground_m"] - r["lidar_eave_minus_raw_dtm_m"]) > PM_HEIGHT]
    stand = H.roof_in.get("standin")
    R.add("C3", "PASS" if not bad else "FAIL", "wall height per side vs lidar eave minus ground (within +-%.2f m)" % PM_HEIGHT,
          "; ".join("%s body %.2f vs lidar %.2f (raw DTM %.2f)" % (r["side"], r["body_eave_minus_ground_m"], r["lidar_eave_minus_ground_m"],
                                                                  r["lidar_eave_minus_raw_dtm_m"]) for r in rows) +
          ("; OUT OF RANGE: %s" % [(r["side"], round(r["body_eave_minus_ground_m"] - r["lidar_eave_minus_ground_m"], 2)) for r in bad] if bad else "") +
          ("; sides where the raw bare earth differs by more than the +-: %s (state bare-earth model interpolates across the footprint and deck; "
           "see body.json ground)" % [r["side"] for r in info_raw] if info_raw else "") +
          ("; NOTE the roof here is the STAND-IN: the garage planes were moved %.1f m against the lidar roof cells so the east wall is straight (owner fact "
           "overrides lidar), so the east side is expected to disagree with the lidar until the refit lands" % abs(stand.get("garage_shift_m", 0)) if (stand and bad) else ""), sides=rows)

    # ---- C4 deck
    deck = rec.get("deck")
    if deck:
        a_ft2 = deck["area_m2"] / (FT * FT)
        boards = loc.get("deck_boards")
        # plan from the board mesh: union of board tops, closed across the 6 mm gaps
        pl = unary_union([Polygon(t[:, :2]).buffer(0.004) for t in boards if abs(Polygon(t[:, :2]).area) > 1e-9]).buffer(-0.004) if boards is not None else None
        a_mesh = pl.area / (FT * FT) if pl is not None else float("nan")
        within = abs(a_mesh - 320.0) <= 0.15 * 320.0
        cells = [c for c in H.deck_cells]
        inside = sum(1 for c in cells if pl is not None and pl.buffer(0.46).contains(Point(c["x"], c["y"])))
        frac = inside / len(cells) if cells else 0.0
        R.add("C4", "PASS" if within and frac >= 0.8 else "FAIL", "deck area vs county 320 ft2 (+-15%), lidar deck cells inside the plan",
              "mesh plan area %.0f ft2 (record 320 ft2, +-48); %d of %d lidar deck cells lie inside the plan (one cell of slack); anchor %s, depth %.2f m, "
              "length %.2f m; length is derived from the county area, so the area test is a consistency check, the cell test is the lidar test" % (
                  a_mesh, inside, len(cells), deck.get("anchor"), deck["depth_m"], deck["length_m"]), area_ft2=a_mesh, cells_inside=inside, cells=len(cells))
    else:
        R.add("C4", "FAIL", "deck area", "no deck in body.json")

    # ---- C5 wall plan area vs county first floor (report only)
    wl = Polygon(H.wall_line)
    gplanes = [pg for pg, tg in zip(H.roof.poly, H.roof.tags) if tg and "garage" in str(tg).lower()]
    g_area = wl.intersection(unary_union(gplanes)).area if gplanes else 0.0
    house_area = wl.area - g_area
    cty = H.county
    R.add("C5", "INFO", "wall plan area vs county first floor (report only, not forced)",
          "wall plan %.0f ft2 = house part %.0f ft2 + garage part %.0f ft2; county first floor %d ft2 (delta %+.0f%%), county garage %d ft2 (delta %+.0f%%), "
          "county porches %d ft2; the county 1,288 / 528 ft2 is a heated or assessed area, not the drip-edge footprint, so the difference is not a conflict; "
          "the plan here comes from the roof outline inset by the overhang" % (
              wl.area / FT ** 2, house_area / FT ** 2, g_area / FT ** 2, cty["first_floor_ft2"], 100 * (house_area / FT ** 2 / cty["first_floor_ft2"] - 1),
              cty["garage_ft2"], 100 * (g_area / FT ** 2 / cty["garage_ft2"] - 1), sum(cty["porches_ft2"])),
          wall_plan_ft2=wl.area / FT ** 2, house_ft2=house_area / FT ** 2, garage_ft2=g_area / FT ** 2)

    # ---- C6 no address text
    hits = []
    rx = re.compile("|".join(TOKENS), re.I)
    for fn in ("body.glb", "body.json", "body.blend"):
        p = os.path.join(out, fn)
        if not os.path.exists(p):
            continue
        data = open(p, "rb").read().decode("latin-1")
        for m in rx.finditer(data):
            hits.append((fn, m.group(0)))
    R.add("C6", "PASS" if not hits else "FAIL", "no address, place, coordinate or path text in the outputs",
          "scanned body.glb, body.json, body.blend as raw bytes for %d patterns: %s" % (len(TOKENS), hits[:5] if hits else "no hits"), hits=hits)

    # ---- C7 labels
    bad = []
    for e in rec["elements"]:
        if e["label"] not in ("Draft", "Inferred", "Illustrative"):
            bad.append((e["id"], "label %r" % e["label"]))
        if not e.get("source"):
            bad.append((e["id"], "no source"))
        for k, d in (e.get("dims") or {}).items():
            if not isinstance(d, dict) or d.get("pm") is None or d.get("value") is None:
                bad.append((e["id"], "dim %s without +-" % k))
        node_extras = [objs[n]["extras"] for n in e.get("objects", []) if n in objs]
        if not node_extras or any(x.get("hb_label") != e["label"] for x in node_extras):
            bad.append((e["id"], "glb object missing hb_label"))
    n_lab = {l: sum(1 for e in rec["elements"] if e["label"] == l) for l in ("Draft", "Inferred", "Illustrative")}
    R.add("C7", "PASS" if not bad else "FAIL", "every element has a label, a source and a +- on every dimension",
          "%d elements %s; %s" % (len(rec["elements"]), n_lab, ("problems: %s" % bad[:6]) if bad else "no problems; no Measured label, so nothing here prices"))

    # ---- C8 plausible scale
    prob = []
    for w in rec["walls"]:
        if not (2.0 <= w["height_mean_m"] <= 6.5):
            prob.append("%s height %.2f" % (w["id"], w["height_mean_m"]))
    if not (0.2 <= rec["first_floor"]["z_m"] <= 1.0):
        prob.append("first floor %.2f" % rec["first_floor"]["z_m"])
    for o in rec["openings"]:
        hgt = o["z1_m"] - o["z0_m"]
        if o["kind"] in ("door", "slider_door") and not (1.9 <= hgt <= 2.3):
            prob.append("%s door height %.2f" % (o["id"], hgt))
        if o["kind"] == "window" and not (0.5 <= hgt <= 1.6 and 0.5 <= o["width_m"] <= 2.0):
            prob.append("%s window %.2f x %.2f" % (o["id"], o["width_m"], hgt))
        if o["kind"] == "garage" and not (2.0 <= hgt <= 2.6 and 2.4 <= o["width_m"] <= 5.0):
            prob.append("garage door %.2f x %.2f" % (o["width_m"], hgt))
    for e in rec["elements"]:
        if e["id"] == "deck_rail" and not (0.9 <= e["dims"]["height"]["value"] <= 1.2):
            prob.append("rail height")
    bb = [np.array(e["bbox_min"]) for e in rec["elements"]], [np.array(e["bbox_max"]) for e in rec["elements"]]
    lo, hi = np.min(bb[0], 0), np.max(bb[1], 0)
    ext = hi - lo
    if not (10 <= ext[0] <= 40 and 10 <= ext[1] <= 40 and 3 <= ext[2] <= 12):
        prob.append("body extent %.1f x %.1f x %.1f m" % tuple(ext))
    R.add("C8", "PASS" if not prob else "FAIL", "plausible scale", "body %.1f x %.1f m in plan, %.1f m from lowest footing to the highest wall top; %s" % (
        ext[0], ext[1], ext[2], ("problems: %s" % prob) if prob else "wall heights, first floor, doors, windows, garage door, rail all in typical ranges"))

    # ---- C9 openings
    prob = []
    for o in H.openings:
        w = H.wall(o.wall)
        if o.s0 < 0.3 or o.s1 > w.L - 0.3:
            prob.append("%s near a corner" % o.id)
        tl, tr = float(np.interp(o.s0, w.s, w.top)), float(np.interp(o.s1, w.s, w.top))
        if o.z1 > min(tl, tr) - 0.12:
            prob.append("%s head %.2f vs wall top %.2f" % (o.id, o.z1, min(tl, tr)))
    for i, a in enumerate(H.openings):
        for b in H.openings[i + 1:]:
            if a.wall == b.wall and not (a.s1 + 0.2 < b.s0 or a.s0 - 0.2 > b.s1) and not (a.z1 < b.z0 or a.z0 > b.z1):
                prob.append("%s overlaps %s" % (a.id, b.id))
    R.add("C9", "PASS" if not prob else "FAIL", "openings inside their walls, heads below the wall top, no overlaps",
          "%d openings; dropped by the planner: %s; %s" % (len(H.openings), [d["id"] for d in H.dropped_openings] or "none", prob or "no problems"))
    return R


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--inputs", default=os.path.join(HERE, "inputs"))
    ap.add_argument("--roof-in", default=None)
    ap.add_argument("--outline", default=None)
    ap.add_argument("--roof-glb", default=None, help="the roof lane's roof.glb as the independent roof reference (its recentre must match roof_in.json)")
    ap.add_argument("--write", action="store_true", help="write the results into out/body.json under checks")
    a = ap.parse_args(argv)
    ri, ol = a.roof_in, a.outline
    for nm in ("outline_consensus.json", "outline_fused.json"):
        if ol is None and os.path.exists(os.path.join(a.inputs, nm)):
            ol = os.path.join(a.inputs, nm)
    H = House(a.inputs, ri, ol)
    rec = json.load(open(os.path.join(a.out, "body.json")))
    H.build(None)
    R = run_checks(a.out, H, a.roof_glb)
    if a.write:
        rec["checks"] = R.rows
        json.dump(rec, open(os.path.join(a.out, "body.json"), "w"), indent=1)
    print("%d checks, %d failed" % (len(R.rows), len(R.failed)))
    return 1 if R.failed else 0


if __name__ == "__main__":
    sys.exit(main())
