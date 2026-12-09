#!/usr/bin/env python3
"""Does a USGS 3DEP EPT collection really hold points over a place, and how dense are they?

    python3 ept_probe.py --lon -114.0348359 --lat 46.8294329 MT_Statewide_P3_1_B21 MT_Statewide_P3_4_B21

A project's ept.json `bounds` are a loose rectangle (the Montana ones are hundreds of km wide), so they say nothing
about coverage. This walks the EPT hierarchy down the octree cell that holds the point and reports the deepest node
with points, its cell size, point count and the points per square metre that implies. Reads only ept.json and the
small hierarchy pages (a few KB each) from the public usgs-lidar-public bucket. No points are downloaded.

Pure functions (`node_path`, `deepest`) take plain dicts so the tests need no network.
"""
import argparse
import json
import math
import sys
import urllib.request

BUCKET = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/"
UA = "alt-sources/0.1 (public-data check)"


def lonlat_to_3857(lon, lat):
    r = 6378137.0
    return r * math.radians(lon), r * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def node_path(bounds, x, y, z, depth):
    """EPT key 'D-X-Y-Z' of the depth-`depth` cell of cube `bounds` (minx,miny,minz,maxx,maxy,maxz) holding x,y,z."""
    minx, miny, minz, maxx, maxy, maxz = bounds
    n = 2 ** depth
    ix = min(n - 1, max(0, int((x - minx) / (maxx - minx) * n)))
    iy = min(n - 1, max(0, int((y - miny) / (maxy - miny) * n)))
    iz = min(n - 1, max(0, int((z - minz) / (maxz - minz) * n)))
    return "%d-%d-%d-%d" % (depth, ix, iy, iz), (ix, iy, iz)


def deepest(bounds, x, y, fetch_page, max_depth=24):
    """Walk the hierarchy for the column above (x, y). `fetch_page(key)` returns {node key: count} or None.

    A count of -1 means "a page rooted at this key holds the subtree": it is fetched and merged. The z cell is
    unknown (the roof height inside the cube is not known), so every z cell of a depth is tried. Returns
    (deepest depth with points, key, count there, pages read); depth -1 when nothing holds points."""
    known = dict(fetch_page("0-0-0-0") or {})
    reads = 1
    best = (-1, None, 0)
    minx, miny, minz, maxx, maxy, maxz = bounds
    for depth in range(0, max_depth + 1):
        n = 2 ** depth
        ix = min(n - 1, max(0, int((x - minx) / (maxx - minx) * n)))
        iy = min(n - 1, max(0, int((y - miny) / (maxy - miny) * n)))
        present = False
        for iz in range(n):
            key = "%d-%d-%d-%d" % (depth, ix, iy, iz)
            if key not in known:
                continue
            present = True
            if known[key] == -1:
                known.update(fetch_page(key) or {})
                reads += 1
            if known.get(key, 0) > 0 and depth > best[0]:
                best = (depth, key, known[key])
        if not present:
            break
    return best[0], best[1], best[2], reads


def cell_size(bounds, depth):
    return (bounds[3] - bounds[0]) / (2 ** depth)


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        return json.load(urllib.request.urlopen(req, timeout=40))
    except Exception:
        return None


def probe(project, lon, lat):
    ept = fetch_json(BUCKET + project + "/ept.json")
    if not ept:
        return {"project": project, "error": "ept.json not readable"}
    x, y = lonlat_to_3857(lon, lat)
    b = ept["bounds"]
    if not (b[0] <= x <= b[3] and b[1] <= y <= b[4]):
        return {"project": project, "inBounds": False, "points": ept["points"]}
    fetch = lambda key: fetch_json(BUCKET + project + "/ept-hierarchy/" + key + ".json")
    depth, key, cnt, reads = deepest(b, x, y, fetch)
    out = {"project": project, "inBounds": True, "points": ept["points"], "deepestDepth": depth, "key": key,
           "nodePoints": cnt, "pageReads": reads}
    if depth >= 0:
        cs = cell_size(b, depth)   # Mercator metres; ground metres = x cos(lat)
        ground = cs * math.cos(math.radians(lat))
        out["cellGroundM"] = round(ground, 2)
        # a node holds at most a sampled subset of the cell's column; density only meaningful at a leaf
        out["ptsPerM2Floor"] = round(cnt / (ground * ground), 3)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("projects", nargs="+")
    a = ap.parse_args(argv)
    for p in a.projects:
        print(json.dumps(probe(p, a.lon, a.lat)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
