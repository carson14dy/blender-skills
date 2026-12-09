#!/usr/bin/env python3
"""make_standin.py - a stand-in roof and outline for the office until the roof lane's refit and the consensus outline land.

Reads inputs/roof_in.json (the desk roof from prep_inputs.py) and writes
    inputs/roof_in_standin.json   the desk planes re-cut to the stand-in shape (the garage planes moved), label Draft
    inputs/outline_standin.json   the outline polygon (roof drip edge, plan view, local frame)
Run build_body.py with --roof-in inputs/roof_in_standin.json --outline inputs/outline_standin.json. When the refit lands, run
prep_inputs.py on it and build_body.py with the consensus outline: nothing here is used then.

All in the roof's own axes (u along the main ridge, v across it, origin on the main ridge's west end). Rules - each a documented guess,
not a measurement, all Draft:
  1. deck removed: the state footprint ran out to the deck rail. The north slope is cut at the symmetric eave (north run = south run
     from the ridge); the lidar roof cells end there and the deck floor cells begin.
  2. east wall straight (owner fact): the garage's east edge is the main block's east gable line (the aerial agrees).
  3. garage: its west eave line stays (the aerial agrees); with the east edge fixed it is about 6.4 m wide (the county's 528 ft2 is
     22 ft wide, the wall plan here about 19 ft). The desk garage roof was 9 m wide with its ridge 2.5 m east of the middle, so the
     garage planes are moved along u until the ridge is centred.
  4. roof = the higher of the main and garage planes (a cross gable): overlaps are resolved so no two polygons share an area.
"""
import argparse, json, math, os, sys
import numpy as np
from shapely.affinity import translate
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from body_geom import Roof  # noqa: E402


def rect(p0, t, n, u0, u1, v0, v1):
    return Polygon([tuple(p0 + t * u + n * v) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))])


def eq_of(poly3):
    P = np.array(poly3, float)
    A = np.c_[P[:, 0], P[:, 1], np.ones(len(P))]
    return np.linalg.lstsq(A, P[:, 2], rcond=None)[0]


def halfspace(c_diff, region_hint, far=300.0):
    """Polygon {(x,y): a x + b y + c >= 0} for c_diff = (a, b, c)."""
    a, b, c = c_diff
    nn = np.array([a, b]); L = np.linalg.norm(nn)
    if L < 1e-12:
        return None
    nn = nn / L
    o = -c / L * nn                      # point on the line
    d = np.array([-nn[1], nn[0]])
    pts = [o + d * far, o - d * far, o - d * far + nn * far, o + d * far + nn * far]
    return Polygon([tuple(p) for p in pts])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", default=os.path.join(HERE, "inputs"))
    a = ap.parse_args()
    ri = json.load(open(os.path.join(a.inputs, "roof_in.json")))
    roof = Roof(ri["planes"], ri.get("roof_z_sigma_m", 0.12))
    garage = {i for i, t in enumerate(roof.tags) if t and "garage" in str(t).lower()}
    ridges = [e for e in ri["edges"] if e["type"] == "ridge" and not (set(e["planes"]) & garage)]
    e = max(ridges, key=lambda e: np.linalg.norm(np.array(e["a"][:2]) - np.array(e["b"][:2])))
    p0 = np.array(e["a"][:2]); d = np.array(e["b"][:2]) - p0
    ang = math.atan2(d[1], d[0])
    t = np.array([math.cos(ang), math.sin(ang)])
    if t[0] < 0:
        t = -t
        p0 = np.array(e["b"][:2])
    n = np.array([-t[1], t[0]])
    if n[1] < 0:
        n = -n
    U = lambda p: float(t @ (np.array(p[:2]) - p0))
    V = lambda p: float(n @ (np.array(p[:2]) - p0))
    # main block extent: the main planes' vertices
    mp = [q for i, p in enumerate(ri["planes"]) if i not in garage for q in p["polygon"]]
    u_w0 = min(U(q) for q in mp)
    u_e = max(U(q) for q in mp)
    south = [x for x in ri["edges"] if x["type"] == "eave" and not (set(x["planes"]) & garage) and V(x["a"]) < 0]
    v_s = float(np.mean([V(x["a"]) for x in south]))
    v_cut = -v_s
    # main plane equations (desk): the north and south slope
    main_idx = [i for i in range(len(ri["planes"])) if i not in garage]
    eqs = {i: eq_of(ri["planes"][i]["polygon"]) for i in range(len(ri["planes"]))}
    north_i = max(main_idx, key=lambda i: np.mean([V(q) for q in ri["planes"][i]["polygon"]]))
    south_i = min(main_idx, key=lambda i: np.mean([V(q) for q in ri["planes"][i]["polygon"]]))
    # garage: ridge, west eave line, south edge
    gp = sorted(garage)
    gr = [x for x in ri["edges"] if x["type"] == "ridge" and (set(x["planes"]) & garage)]
    u_ridge = float(np.mean([U(x[k]) for x in gr for k in ("a", "b")]))
    gw = [x for x in ri["edges"] if x["type"] == "eave" and (set(x["planes"]) & garage) and np.mean([U(x["a"]), U(x["b"])]) < u_ridge]
    u_w = float(np.mean([U(x[k]) for x in gw for k in ("a", "b")]))
    v_gs = min(V(q) for i in gp for q in ri["planes"][i]["polygon"])
    u_rn = (u_w + u_e) / 2
    shift = u_ridge - u_rn
    # garage plane equations shifted by -shift along t
    def moved(eq):
        dx = -shift * t
        return np.array([eq[0], eq[1], eq[2] - eq[0] * dx[0] - eq[1] * dx[1]])
    west_i = min(gp, key=lambda i: np.mean([U(q) for q in ri["planes"][i]["polygon"]]))
    east_i = max(gp, key=lambda i: np.mean([U(q) for q in ri["planes"][i]["polygon"]]))
    M = {north_i: rect(p0, t, n, u_w0, u_e, 0.0, v_cut), south_i: rect(p0, t, n, u_w0, u_e, v_s, 0.0)}
    G = {west_i: rect(p0, t, n, u_w, u_rn, v_gs, 0.0), east_i: rect(p0, t, n, u_rn, u_e, v_gs, 0.0)}
    geq = {i: moved(eqs[i]) for i in G}
    outline = unary_union(list(M.values()) + list(G.values()))
    # resolve overlaps: garage keeps where it is higher than the main plane it overlaps, main keeps the rest
    out = []
    main_left = dict(M)
    garage_parts = {}
    for gi, gpoly in G.items():
        part = gpoly
        for mi, mpoly in M.items():
            ov = gpoly.intersection(mpoly)
            if ov.is_empty or ov.area < 1e-6:
                continue
            diff = geq[gi] - eqs[mi]                         # garage minus main
            hs = halfspace(diff, ov)
            higher = ov.intersection(hs) if hs is not None else ov
            lower = ov.difference(higher)
            main_left[mi] = main_left[mi].difference(higher)
            part = part.difference(lower)
        garage_parts[gi] = part

    def emit(poly, eq, src_i, note):
        geoms = [poly] if poly.geom_type == "Polygon" else [g for g in poly.geoms if g.geom_type == "Polygon"]
        for g in geoms:
            if g.area < 0.3:
                continue
            ring = list(orient(g, 1.0).exterior.coords)[:-1]
            q = dict(ri["planes"][src_i])
            q["polygon"] = [[round(x, 4), round(y, 4), round(float(eq[0] * x + eq[1] * y + eq[2]), 4)] for x, y in ring]
            q["standin"] = note
            out.append(q)
    for mi, poly in main_left.items():
        emit(poly, eqs[mi], mi, "main slope re-cut to u,v rectangle" + (" (north cut at the symmetric eave)" if mi == north_i else ""))
    for gi, poly in garage_parts.items():
        emit(poly, geq[gi], gi, "garage slope moved %.2f m along the main axis, cut to %.1f m wide" % (-shift, u_e - u_w))
    for k, q in enumerate(out):
        q["id"] = k
    u = outline.buffer(0.02, join_style=2).buffer(-0.02, join_style=2)
    pts = [[round(x, 4), round(y, 4)] for x, y in list(orient(u, 1.0).exterior.coords)[:-1]]
    pts = [p for i, p in enumerate(pts) if not (abs(p[0] - pts[i - 1][0]) < 1e-3 and abs(p[1] - pts[i - 1][1]) < 1e-3)]
    ri2 = dict(ri)
    ri2["planes"] = out
    ri2["edges"] = []
    ri2["about"] = "STAND-IN roof (Draft): desk planes re-cut by make_standin.py. Replace with the refit roof.json via prep_inputs.py."
    ri2["standin"] = {"north_cut_v_m": round(v_cut, 3), "south_eave_v_m": round(v_s, 3), "east_line_u_m": round(u_e, 3), "main_west_u_m": round(u_w0, 3),
                      "garage_west_u_m": round(u_w, 3), "garage_south_v_m": round(v_gs, 3), "garage_shift_m": round(-shift, 3),
                      "garage_outline_width_m": round(u_e - u_w, 3), "main_ridge_axis_deg_math": round(math.degrees(ang), 2)}
    json.dump(ri2, open(os.path.join(a.inputs, "roof_in_standin.json"), "w"), indent=1)
    json.dump({"schema": "house-body-outline/1", "label": "Draft", "source": "make_standin.py rules 1-3 on the desk roof (stand-in until the refit)",
               "polygon": pts}, open(os.path.join(a.inputs, "outline_standin.json"), "w"), indent=1)
    print("stand-in: %d planes, outline %d points, area %.1f m2, garage shift %.2f m" % (len(out), len(pts), outline.area, -shift))


if __name__ == "__main__":
    main()
