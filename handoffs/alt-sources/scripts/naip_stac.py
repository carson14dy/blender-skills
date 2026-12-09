#!/usr/bin/env python3
"""NAIP flights over a point from the Microsoft Planetary Computer STAC (public search; no key, no login).

    python3 naip_stac.py --out office/naip_catalogue.json
    python3 naip_stac.py --crop mt_m_4611416_ne_11_030_20250920 --half 30 --size 300 --png cache/naip_2025.png

Search: POST https://planetarycomputer.microsoft.com/api/stac/v1/search with {"collections":["naip"],"intersects":<point>}.
A small window is exported with the public data API (no SAS token needed for it):
  https://planetarycomputer.microsoft.com/api/data/v1/item/bbox/{minx},{miny},{maxx},{maxy}/{w}x{h}.png?collection=naip&item=<id>&assets=image&asset_bidx=image|1,2,3
NAIP is public domain (USDA FSA); credit "USDA Farm Service Agency NAIP, via Microsoft Planetary Computer". `leafSeasonFromMonth`
is a guess from the flight month, not an observation.
"""
import argparse
import json
import math
import os
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo  # noqa: E402

SEARCH = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
DATA = "https://planetarycomputer.microsoft.com/api/data/v1/item/bbox/%s/%dx%d.png?%s"


def leaf(date_iso):
    m = int(date_iso[5:7])
    return "bare (guess)" if m in (11, 12, 1, 2, 3) else ("transitional (guess)" if m in (4, 10) else "leaf-on (guess)")


def reduce_items(features):
    """STAC features -> rows sorted by date. Only public metadata fields."""
    rows = []
    for f in features:
        p = f["properties"]
        d = (p.get("datetime") or "")[:10]
        rows.append({"id": f["id"], "date": d, "gsdM": p.get("gsd"), "year": p.get("naip:year"), "state": p.get("naip:state"),
                     "leafSeasonFromMonth": leaf(d) if d else None, "assets": sorted(f.get("assets", {}).keys()),
                     "itemUrl": "https://planetarycomputer.microsoft.com/api/stac/v1/collections/naip/items/" + f["id"]})
    return sorted(rows, key=lambda r: r["date"])


def search(lon, lat):
    body = json.dumps({"collections": ["naip"], "intersects": {"type": "Point", "coordinates": [lon, lat]}, "limit": 50}).encode()
    req = urllib.request.Request(SEARCH, data=body, headers={"User-Agent": geo.UA, "Content-Type": "application/json"})
    return reduce_items(json.load(urllib.request.urlopen(req, timeout=90)).get("features", []))


def crop_url(item, lon, lat, half_m, size):
    dlon = half_m / (111320.0 * math.cos(math.radians(lat)))
    dlat = half_m / 111132.0
    bbox = "%.6f,%.6f,%.6f,%.6f" % (lon - dlon, lat - dlat, lon + dlon, lat + dlat)
    q = urllib.parse.urlencode({"collection": "naip", "item": item, "assets": "image", "asset_bidx": "image|1,2,3"}, safe="|,")
    return DATA % (bbox, size, size, q)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out")
    ap.add_argument("--crop")
    ap.add_argument("--half", type=float, default=30.0)
    ap.add_argument("--size", type=int, default=300)
    ap.add_argument("--png")
    ap.add_argument("--lon", type=float, default=geo.OFFICE_LON)
    ap.add_argument("--lat", type=float, default=geo.OFFICE_LAT)
    a = ap.parse_args(argv)
    if a.crop:
        raw = geo.http_get(crop_url(a.crop, a.lon, a.lat, a.half, a.size), timeout=90)
        open(a.png, "wb").write(raw)
        print("wrote", a.png, len(raw), "bytes")
        return 0
    rows = search(a.lon, a.lat)
    if a.out:
        json.dump({"point": [a.lon, a.lat], "source": SEARCH, "items": rows}, open(a.out, "w"), indent=1)
    for r in rows:
        print(r["date"], r["gsdM"], r["id"], r["leafSeasonFromMonth"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
