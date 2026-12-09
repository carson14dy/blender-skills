#!/usr/bin/env python3
"""Roof outline traced on a City aerial: area, perimeter, edge lengths, and the difference from the measure lane's roof.

    python3 outline_trace.py --trace office/inputs/trace_2023.json --roof ROOF.json [--reg cache/reg_2026.json]

The trace file holds pixel picks read off a zoom of the aerial (corner order clockwise), the metres-per-pixel of the
mosaic and the pixel shift of that year against the registered 2026 mosaic. The lane's roof.json planes give the
comparison polygon (union of the plan polygons). Output: JSON with the numbers and the area of each piece of the lane's
outline that lies outside the trace (and the reverse). A piece that is a few metres wide and the size of the county's
deck is not a pitch or an eave: it is a different building part.

Edge length sigma: each corner is read to +-`cornerSigmaPx` pixels (default 4 px = 0.2 m at 5 cm/px), so a length has
sqrt(2) times that; the area sigma adds a systematic edge placement term (`edgeSystematicM`) along the perimeter.
"""
import argparse
import json
import math
import sys

from shapely.geometry import Polygon
from shapely.ops import unary_union

FT = 3.28084
FT2 = 10.7639


def trace_metrics(tr):
    m = tr["mPerPx"]
    sx, sy = tr.get("pixelShift", [0, 0])
    pts = [((p[0] + sx) * m, -(p[1] + sy) * m) for p in tr["pointsPx"]]   # local-ish metres (y up), shifted to the 2026 mosaic
    poly = Polygon(pts)
    sig = tr.get("cornerSigmaPx", 4) * m
    edges = []
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        L = math.dist(a, b)
        edges.append({"from": tr["names"][i], "to": tr["names"][(i + 1) % n], "lengthM": round(L, 3), "lengthFt": round(L * FT, 2),
                      "azDeg": round(math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360, 1), "sigmaM": round(math.sqrt(2) * sig, 3)})
    sys_m = tr.get("edgeSystematicM", 0.1)
    per = poly.length
    area_sig = math.sqrt((per * sys_m) ** 2 + (math.sqrt(n) * sig * per / n) ** 2)
    return {"polyPx": pts, "areaM2": round(poly.area, 2), "areaFt2": round(poly.area * FT2, 1), "perimeterM": round(per, 2),
            "perimeterFt": round(per * FT, 1), "areaSigmaM2": round(area_sig, 2), "areaSigmaPct": round(100 * area_sig / poly.area, 1),
            "perimeterSigmaM": round(math.sqrt(n) * math.sqrt(2) * sig, 2), "edges": edges}, poly


def to_local(poly, reg):
    """The trace polygon is in mosaic-metre coordinates (x right, y up from the mosaic's top-left). Convert to the lane's local frame."""
    pts = [(reg["x0"] + x, reg["y0"] + y) for x, y in poly.exterior.coords]
    return Polygon(pts)


def lane_outline(roof):
    return unary_union([Polygon([(x, y) for x, y, _ in p["polygon"]]).buffer(0) for p in roof["planes"]]).buffer(0)


def compare(trace_local, lane):
    only_lane = lane.difference(trace_local)
    only_trace = trace_local.difference(lane)
    def pieces(g):
        gs = [g] if g.geom_type == "Polygon" else list(getattr(g, "geoms", []))
        return sorted(({"areaFt2": round(p.area * FT2, 1), "centroidLocalM": [round(p.centroid.x, 2), round(p.centroid.y, 2)]}
                       for p in gs if p.area * FT2 > 15), key=lambda r: -r["areaFt2"])
    return {"laneAreaFt2": round(lane.area * FT2, 1), "traceAreaFt2": round(trace_local.area * FT2, 1),
            "laneOnlyFt2": round(only_lane.area * FT2, 1), "traceOnlyFt2": round(only_trace.area * FT2, 1),
            "laneOnlyPieces": pieces(only_lane), "traceOnlyPieces": pieces(only_trace)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trace", required=True)
    ap.add_argument("--roof", required=True)
    ap.add_argument("--reg", help="registration json of the 2026 mosaic (x0, y0, mPerPx); the trace is placed with it")
    ap.add_argument("--emit-lane-trace", help="write the traced outline in the measure lane's --trace format (coords local); needs --reg")
    a = ap.parse_args(argv)
    tr = json.load(open(a.trace))
    met, poly = trace_metrics(tr)
    out = {"year": tr.get("year"), "date": tr.get("date"), "metrics": {k: v for k, v in met.items() if k != "polyPx"}}
    if a.reg:
        reg = json.load(open(a.reg))
        # mosaic px (0,0) is local (x0, y0); our polygon already has y flipped to up
        loc = to_local(poly, reg)
        out["vsLane"] = compare(loc, lane_outline(json.load(open(a.roof))))
        if a.emit_lane_trace:
            pts = [[round(x, 3), round(y, 3)] for x, y in list(loc.exterior.coords)[:-1]]
            note = ("outline of the roof edge (drip line) read off the City of Missoula %s aerial at 5 cm/px by the alt-sources lane; "
                    "corners good to about 0.2 m; the 2023 mosaic sits about 0.26 m from the 2026 one (not applied); leaves out the roofless deck"
                    % tr.get("date"))
            json.dump({"coords": "local", "outline": pts, "note": note}, open(a.emit_lane_trace, "w"), indent=1)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
