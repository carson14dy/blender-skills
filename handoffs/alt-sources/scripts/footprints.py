#!/usr/bin/env python3
"""Independent building outlines (OSM via Overture, Microsoft ML, FEMA/ORNL USA Structures) against the lane's roof.

    python3 footprints.py --inputs office/inputs/footprints.json --roof ROOF.json

Each outline is a lon/lat ring. They are moved to metres around the office point, then compared with the union of the
lane's roof planes: area, perimeter, centroid offset, the best-fit translation (grid search 0.1 m, +-3 m) and the
overlap (IoU) before and after it. A footprint from a model or a hand trace is a ROOF outline (drip edge), so it is
compared with the roof outline, never a wall line.

Fetch helpers (not run in tests): Overture `overturemaps download --bbox=W,S,E,N -f geojson --type=building`
(pip install overturemaps; reads the public Overture S3 release), Microsoft tile
`minedbuildings.z5.web.core.windows.net/global-buildings/<date>/global-buildings.geojsonl/RegionName=UnitedStates/quadkey=<z9>/part-*.csv.gz`
(listed in dataset-links.csv), FEMA `services2.arcgis.com/FiaPA4ga0iQKduv3/.../USA_Structures_View/FeatureServer/0/query`
with outFields BUILD_ID,OCC_CLS,PRIM_OCC,SQFEET,SQMETERS,HEIGHT,SOURCE (never PROP_ADDR).
"""
import argparse
import json
import math
import sys
import os

from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely import affinity

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo  # noqa: E402

FT2 = 10.7639


def ring_to_local(ring, origin_local=(0.0, 0.0)):
    out = []
    for lon, lat in ring:
        x = (lon - geo.OFFICE_LON) * 111320.0 * math.cos(math.radians(geo.OFFICE_LAT)) + origin_local[0]
        y = (lat - geo.OFFICE_LAT) * 111132.0 + origin_local[1]
        out.append((x, y))
    return Polygon(out)


def lane_outline(roof):
    return unary_union([Polygon([(x, y) for x, y, _ in p["polygon"]]).buffer(0) for p in roof["planes"]]).buffer(0)


def iou(a, b):
    u = a.union(b).area
    return a.intersection(b).area / u if u else 0.0


def best_shift(poly, ref, span=3.0, step=0.1):
    best = (-1.0, 0.0, 0.0)
    n = int(span / step)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            v = iou(affinity.translate(poly, i * step, j * step), ref)
            if v > best[0]:
                best = (v, i * step, j * step)
    return best


def compare(rec, ref, frame_shift):
    """rec: {name, ring (lon/lat), ...}. frame_shift: (dx, dy) metres of the lane's frame against plain lon/lat (datum/registration)."""
    p = ring_to_local(rec["ring"], frame_shift)
    v, dx, dy = best_shift(p, ref)
    return {"name": rec["name"], "areaFt2": round(p.area * FT2, 1), "perimeterFt": round(p.length * 3.28084, 1),
            "iou": round(iou(p, ref), 3), "bestIou": round(v, 3), "bestShiftM": [round(dx, 2), round(dy, 2)],
            "centroidOffsetM": [round(p.centroid.x - ref.centroid.x, 2), round(p.centroid.y - ref.centroid.y, 2)],
            "heightM": rec.get("heightM"), "date": rec.get("date"), "license": rec.get("license"), "source": rec.get("source")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inputs", required=True)
    ap.add_argument("--roof", required=True)
    a = ap.parse_args(argv)
    roof = json.load(open(a.roof))
    ref = lane_outline(roof)
    inp = json.load(open(a.inputs))
    # the lane's local origin is the footprint centroid; the office point is at (1.06, -0.77) in it (register_local on the 2026 aerial)
    shift = tuple(inp.get("officePointInLaneFrameM", [0.0, 0.0]))
    print(json.dumps([compare(r, ref, shift) for r in inp["outlines"]], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
