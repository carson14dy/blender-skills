#!/usr/bin/env python3
"""Which lidar projects cover a point? State inventory polygons and the USGS WESM index, point-in-polygon.

    python3 lidar_coverage.py --out office/lidar_coverage.json [--lon -114.0348359 --lat 46.8294329]

Sources (public, explicit fields only): mslgis.mt.gov GEOINFO/LidarInventory/MapServer/2 (ProjectName, CollectionStatus, Year_Collected,
QualityLevel, ExpectedMonthYear) and index.nationalmap.gov 3DEPElevationIndex/MapServer/24 (workunit, project, collect_start, collect_end, ql).
Polygons come back in EPSG:4326; Esri rings are combined even-odd (holes are real: the 2021 Missoula projects have a hole over the valley).
Distance outside is degrees converted at the point's latitude: good to a few percent over tens of km, which is enough to rank.
"""
import argparse
import datetime as dt
import json
import math
import os
import sys
import urllib.parse
import urllib.request

from shapely.geometry import Point, Polygon

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo  # noqa: E402

STATE = "https://mslgis.mt.gov/arcgishosting/rest/services/GEOINFO/LidarInventory/MapServer/2/query"
WESM = "https://index.nationalmap.gov/arcgis/rest/services/3DEPElevationIndex/MapServer/24/query"


def esri_geom(g):
    out = Polygon()
    for r in g["rings"]:
        out = out.symmetric_difference(Polygon(r).buffer(0))
    return out


def km_outside(geom, pt, lat):
    d = geom.distance(pt)
    return round(d * 111.0 * math.cos(math.radians(lat)), 1) if d else 0.0


def test_features(features, lon, lat, label_fields):
    """features: Esri JSON features. Returns rows sorted by distance: contains, distanceKm and the label fields."""
    pt = Point(lon, lat)
    rows = []
    for f in features:
        if not f.get("geometry"):
            continue
        g = esri_geom(f["geometry"])
        if g.is_empty:
            continue
        a = f["attributes"]
        rows.append({**{k: a.get(k) for k in label_fields}, "contains": bool(g.contains(pt)), "distanceKm": km_outside(g, pt, lat)})
    return sorted(rows, key=lambda r: r["distanceKm"])


def _page(url, params):
    out, off = [], 0
    while True:
        q = urllib.parse.urlencode({**params, "resultOffset": off, "resultRecordCount": 100, "f": "json", "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 4})
        r = json.load(urllib.request.urlopen(urllib.request.Request(url + "?" + q, headers={"User-Agent": geo.UA}), timeout=120))
        fs = r.get("features", [])
        out += fs
        off += len(fs)
        if not fs or (len(fs) < 100 and not r.get("exceededTransferLimit")):
            return out


def ms_date(v):
    return dt.datetime.fromtimestamp(v / 1000, dt.timezone.utc).date().isoformat() if v else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--lon", type=float, default=geo.OFFICE_LON)
    ap.add_argument("--lat", type=float, default=geo.OFFICE_LAT)
    a = ap.parse_args(argv)
    st = test_features(_page(STATE, {"where": "1=1", "outFields": "ProjectName,CollectionStatus,Year_Collected,QualityLevel,ExpectedMonthYear"}),
                       a.lon, a.lat, ["ProjectName", "CollectionStatus", "Year_Collected", "QualityLevel", "ExpectedMonthYear"])
    wf = _page(WESM, {"where": "workunit LIKE 'MT%' OR project LIKE 'MT%'", "outFields": "workunit,project,collect_start,collect_end,ql"})
    for f in wf:
        for k in ("collect_start", "collect_end"):
            f["attributes"][k] = ms_date(f["attributes"].get(k))
    we = test_features(wf, a.lon, a.lat, ["workunit", "project", "collect_start", "collect_end", "ql"])
    res = {"point": [a.lon, a.lat], "checked": dt.date.today().isoformat(), "stateProjects": len(st), "wesmUnits": len(we),
           "stateContaining": [r for r in st if r["contains"]], "wesmContaining": [r for r in we if r["contains"]],
           "stateNearest": st[:12], "wesmNearest": we[:12]}
    json.dump(res, open(a.out, "w"), indent=1)
    print("state projects %d, containing: %s" % (len(st), [r["ProjectName"] for r in res["stateContaining"]]))
    print("WESM units %d, containing: %s" % (len(we), [r["workunit"] for r in res["wesmContaining"]]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
