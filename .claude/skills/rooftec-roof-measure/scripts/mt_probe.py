#!/usr/bin/env python3
"""Data-access check for a Missoula-area address: can we reach every public source the desk estimate needs?

    python3 mt_probe.py --address "2238 42nd St, Missoula, MT" --out /tmp/probe

Prints one line per source (host, status, what came back) and exits 1 if a needed source failed.
Needs Python 3.9+, numpy and pillow. Makes about 15 small requests, once; repeat runs use the cache.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from roofmeasure import mt_proj, mt_sources as S  # noqa: E402
from roofmeasure.cityapi import Http  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--address", required=True)
    ap.add_argument("--out", default="out/probe")
    a = ap.parse_args(argv)
    http = Http(min_interval=0.3)
    raw = os.path.join(a.out, "raw")
    ok = True
    rows = []

    def step(name, fn):
        nonlocal ok
        t = time.time()
        try:
            msg = fn()
            rows.append((name, "OK", msg, time.time() - t))
        except Exception as e:  # report every failure, then carry on
            ok = False
            rows.append((name, "FAIL", "%s: %s" % (type(e).__name__, e), time.time() - t))

    st = {}

    def g():
        st["geo"] = S.geocode(http, a.address, raw)
        r = st["geo"]
        return "%s (%s, score %s) at %.6f, %.6f" % (r["matched"], r["addrType"], r["score"], r["lon"], r["lat"])
    step("1 geocode (Montana state address locator, gisservice.mt.gov)", g)
    if "geo" not in st:
        print("\n".join("%-4s %s: %s" % (r[1], r[0], r[2]) for r in rows))
        return 1
    lon, lat = st["geo"]["lon"], st["geo"]["lat"]
    gx, gy = (float(v) for v in mt_proj.lonlat_to_mt(lon, lat))

    def f():
        fps = S.footprints_near(http, lon, lat, 40, raw)
        st["fp"], d = S.pick_footprint(fps, lon, lat)
        if not st["fp"]:
            raise RuntimeError("no state lidar footprint within 15 m (%d near)" % len(fps))
        r = st["fp"]
        return "footprint %s, %.0f sq ft, mean height %.1f ft, %d points, %.1f m from the point (EPSG 6514 m, mslgis.mt.gov)" % (
            r["id"], r["areaFt2"], r["avgHeightFt"], len(r["rings"][0]), d)
    step("2 state lidar building footprint", f)

    for kind, label in (("dsm", "surface DSM"), ("dtm", "ground DTM"), ("chm", "canopy height CHM")):
        def r(kind=kind):
            arr, x0, y1 = S.raster(http, kind, gx - 22, gy - 22, 48, 48, raw)
            return "48x48 cells of 0.9144 m, z %.1f to %.1f m, %d nodata (mslgis.mt.gov ImageServer, EPSG 6514)" % (
                np_min(arr), np_max(arr), int(arr.size - (arr == arr).sum()))
        step("3 %s 3-ft raster" % label, r)

    def ae():
        img, geo = S.aerial(http, lon, lat, 40, raw)
        return "%dx%d px mosaic, level %d = %.3f m/px on the ground (tiles.arcgis.com, Web Mercator)" % (
            img.size[0], img.size[1], geo["level"], geo["res"] * mt_proj.np.cos(mt_proj.np.radians(lat)))
    step("4 City of Missoula 2026 aerial tiles", ae)

    def pr():
        gc = S.parcel_geocode(http, lon, lat, raw)
        if not gc:
            raise RuntimeError("no parcel at the point")
        rec = S.property_record(http, gc, raw)
        flag, why = S.survey_predates(rec)
        res = rec.get("Residentials") or []
        return "parcel found; year built %s, %s story, %d permit(s); survey predates building: %s %s (gis.missoulacounty.us)" % (
            res[0].get("YearBuilt") if res else "n/a", res[0].get("StoryHeight") if res else "n/a",
            len(rec.get("Permits") or []), flag, why or "")
    step("5 Missoula County property record", pr)

    for r in rows:
        print("%-4s %s\n       %s  [%.1fs]" % (r[1], r[0], r[2], r[3]))
    print("\n%d requests made. %s" % (http.requests_made, "ALL REACHABLE" if ok else "SOME FAILED"))
    return 0 if ok else 1


def np_min(a):
    import numpy as np
    return float(np.nanmin(a))


def np_max(a):
    import numpy as np
    return float(np.nanmax(a))


if __name__ == "__main__":
    sys.exit(main())
