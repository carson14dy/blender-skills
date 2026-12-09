#!/usr/bin/env python3
"""Fetch a square window of each City of Missoula aerial tile service around the office and stack them.

    python3 fetch_aerials.py --half 30 --level 21            # -> cache/aerial_<year>_z<level>.png + aerials.json

Tile services (ArcGIS cached MapServers, public, no key). Capture dates come from the service item, not guesswork:
    2020  March 2020, 3-inch                                         item 066681a4e8d64f50b2a4ad4e0142267d
    2023  "taken April 15, 2023"                                      item 2e19d9e80c8d402c8fd95c2fab99dbfa
    2026  no capture date on the item or service (published 2026-08-11)  item 15547ba3496140538227bea74a8dc4f7
The windows go to a git-ignored cache folder. Images are never committed.
"""
import argparse
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo  # noqa: E402

BASE = "https://tiles.arcgis.com/tiles/HfwHS0BxZBQ1E5DY/arcgis/rest/services/%s/MapServer/tile/%d/%d/%d"
SERVICES = {
    "2020": {"svc": "2020_City_of_Missoula_Aerial_Photo", "date": "2020-03", "dateBasis": "item description: captured in March 2020, 3-inch"},
    "2023": {"svc": "2023_City_of_Missoula_Aerial_Photo", "date": "2023-04-15", "dateBasis": "item snippet: taken April 15, 2023"},
    "2026": {"svc": "CityOfMissoulaAerial2026", "date": None, "dateBasis": "not stated on the item or the service"},
}


def window_tiles(lon, lat, half_m, level):
    """Tile columns/rows that cover +-half_m (ground metres) around lon, lat at `level`."""
    x, y = geo.merc(lon, lat)
    h = half_m / __import__("math").cos(__import__("math").radians(lat))       # Mercator metres
    c0, r0 = geo.tile_of(*geo.unmerc(x - h, y + h), level)
    c1, r1 = geo.tile_of(*geo.unmerc(x + h, y - h), level)
    return c0, r0, c1, r1


def fetch_window(year, lon, lat, half_m, level, out_dir):
    from PIL import Image
    svc = SERVICES[year]["svc"]
    c0, r0, c1, r1 = window_tiles(lon, lat, half_m, level)
    mos = Image.new("RGB", ((c1 - c0 + 1) * 256, (r1 - r0 + 1) * 256))
    blank = 0
    for r in range(r0, r1 + 1):
        for c in range(c0, c1 + 1):
            data = geo.http_get(BASE % (svc, level, r, c))
            im = Image.open(io.BytesIO(data)).convert("RGB")
            mos.paste(im, ((c - c0) * 256, (r - r0) * 256))
            if im.getextrema() == ((0, 0), (0, 0), (0, 0)) or im.getextrema() == ((255, 255), (255, 255), (255, 255)):
                blank += 1
    px, py = geo.pixel_of(lon, lat, level, c0, r0)
    path = os.path.join(out_dir, "aerial_%s_z%d.png" % (year, level))
    mos.save(path)
    return {"year": year, "level": level, "file": os.path.relpath(path, os.path.dirname(out_dir)), "col0": c0, "row0": r0,
            "size": mos.size, "officePx": [round(px, 1), round(py, 1)], "mercMPerPx": geo.mpp(level),
            "groundMPerPx": round(geo.ground_mpp(level, lat), 5), "blankTiles": blank, **SERVICES[year]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--half", type=float, default=30.0, help="half window in ground metres")
    ap.add_argument("--level", type=int, default=21)
    ap.add_argument("--years", default="2020,2023,2026")
    a = ap.parse_args(argv)
    os.makedirs(geo.CACHE, exist_ok=True)
    meta = []
    for y in a.years.split(","):
        m = fetch_window(y, geo.OFFICE_LON, geo.OFFICE_LAT, a.half, a.level, geo.CACHE)
        print(json.dumps(m))
        meta.append(m)
    with open(os.path.join(geo.CACHE, "aerials.json"), "w") as f:
        json.dump(meta, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
