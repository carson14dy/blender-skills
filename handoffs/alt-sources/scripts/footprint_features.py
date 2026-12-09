#!/usr/bin/env python3
"""Does each outline include the deck or the east steps, and are its north and east edges straight?

    python3 footprint_features.py --inputs office/inputs --roof ROOF.json

Reference = the 2023 leaf-off aerial trace (roof edge only; no deck, no steps). For each source polygon (all in the lane's local
frame; lon/lat sources go through footprints.ring_to_local with the office point offset) the script reports plan area, the part
of the polygon outside the trace split into a NORTH piece (the deck side: y above the trace's north eave line) and an EAST piece
(x east of the trace's east edge), the overlap with the DECK zone (the north piece of the desk outline, the strip between the
trace's north eave and the desk outline's north edge), the share of the trace missing from the polygon, and straightness:
the largest distance of the polygon's north and east vertices from their best-fit line.
"""
import argparse
import json
import math
import os
import sys

from shapely.geometry import Polygon, box
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import footprints as FP  # noqa: E402
import outline_trace as OT  # noqa: E402

FT2 = 10.7639


def line_dev(pts):
    """Largest distance of points from their total-least-squares line, metres (0 if fewer than 3 points)."""
    if len(pts) < 3:
        return 0.0
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    syy = sum((p[1] - my) ** 2 for p in pts)
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts)
    th = 0.5 * math.atan2(2 * sxy, sxx - syy)
    nx, ny = -math.sin(th), math.cos(th)
    return max(abs((p[0] - mx) * nx + (p[1] - my) * ny) for p in pts)


def features(poly, trace, deck_zone):
    out = poly.difference(trace)
    miss = trace.difference(poly)
    tb = trace.bounds
    north = out.intersection(box(tb[0] - 5, trace.centroid.y + 3.0, tb[2] + 5, tb[3] + 10))
    east = out.intersection(box(trace.centroid.x + 4.0, tb[1] - 5, tb[2] + 10, trace.centroid.y + 3.0))
    pts = list(poly.exterior.coords)[:-1]
    n_pts = [p for p in pts if p[1] > trace.centroid.y + 3.0]
    e_pts = [p for p in pts if p[0] > trace.centroid.x + 4.0 and p[1] > tb[1] + 6]
    return {"areaFt2": round(poly.area * FT2), "corners": len(pts), "outsideTraceFt2": round(out.area * FT2),
            "northPieceFt2": round(north.area * FT2), "eastPieceFt2": round(east.area * FT2),
            "overlapDeckZoneFt2": round(poly.intersection(deck_zone).area * FT2), "deckZoneFt2": round(deck_zone.area * FT2),
            "traceMissingFt2": round(miss.area * FT2), "northVertexDevM": round(line_dev(n_pts), 2), "northVertices": len(n_pts),
            "eastVertexDevM": round(line_dev(e_pts), 2), "eastVertices": len(e_pts)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inputs", required=True)
    ap.add_argument("--roof", required=True)
    a = ap.parse_args(argv)
    roof = json.load(open(a.roof))
    reg = json.load(open(os.path.join(a.inputs, "reg_2026.json")))
    tr = json.load(open(os.path.join(a.inputs, "trace_2023.json")))
    _, tpoly = OT.trace_metrics(tr)
    trace = OT.to_local(tpoly, reg)
    lane = OT.lane_outline(roof)
    pieces = lane.difference(trace)
    gs = [pieces] if pieces.geom_type == "Polygon" else list(pieces.geoms)
    deck = max((g for g in gs if g.centroid.y > 4), key=lambda g: g.area)
    res = [dict(name="2023 aerial trace (reference)", **features(trace, trace, deck)),
           dict(name="desk outline (state footprint, regularised)", **features(lane, trace, deck))]
    st = json.load(open(os.path.join(a.inputs, "state_footprint_local.json")))
    res.append(dict(name="state 2019 footprint, raw", **features(Polygon(st["local"]), trace, deck)))
    fps = json.load(open(os.path.join(a.inputs, "footprints.json")))
    shift = tuple(fps.get("officePointInLaneFrameM", [0, 0]))
    from shapely import affinity
    for o in fps["outlines"]:
        poly = FP.ring_to_local(o["ring"], shift)
        r = dict(name=o["name"], **features(poly, trace, deck))
        v, dx, dy = FP.best_shift(poly, trace)            # most of these sources sit about 1 m off the lane's frame: repeat after the best shift
        r["bestShiftM"] = [round(dx, 2), round(dy, 2)]
        r["afterBestShift"] = features(affinity.translate(poly, dx, dy), trace, deck)
        r["iouWithTraceAfterShift"] = round(v, 3)
        res.append(r)
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
