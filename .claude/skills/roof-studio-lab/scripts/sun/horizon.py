#!/usr/bin/env python3
"""Terrain horizon profile for one house (step 2b): the highest ground angle seen in every compass
direction, so the page can say when the sun is behind a ridge.

    python3 horizon.py --house-id 1601-s-discovery-ave --site handoffs/studio-lab/site
    python3 horizon.py --lat 46.8618 --lon -113.9840 --house-id test --site /tmp/scratch   # a public landmark

Reads lat, lon and ground elevation from <site>/lab/data/sun-<house-id>.json (written by locate.py) or from
--lat/--lon, then merges a "horizon" block into that file. Nothing else in the file is touched.

Data: USGS 3DEP seamless elevation (public domain, bare earth) through the National Map ImageServer
(elevation.nationalmap.gov), three requests at three scales so the near terrain is sharp and the far
ridges are still counted:
    0 - 3 km    10 m pixels        3 - 12 km    30 m pixels        12 - 40 km    100 m pixels
Method: for every degree of azimuth (4 sub-rays per degree, the highest wins, so a narrow ridge is not
missed) walk outward, sample the DEM bilinearly, and keep the largest angle
    atan2( ground - observer - drop(d), d ),   drop(d) = (1 - k) d^2 / (2 R),  k = 0.13 (average refraction)
which includes Earth's curvature. The horizon is floored at 0 deg (open ground). The DEM holds bare earth:
trees, buildings and neighbours are NOT in it, so on a flat site the answer is about 0 deg everywhere.
Politeness: 4 requests (3 images and their JSON), cached in $LAB_CACHE/sun. No key.
"""
import argparse
import datetime as dt
import io
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import locate  # noqa: E402  (UA, CACHE, cached_get)

BASE = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage"
R_EARTH = 6371008.8
K_REFRACTION = 0.13
M_LAT = 111132.0          # metres per degree of latitude (mid-latitude, good to 0.2 %)
M_LON0 = 111320.0         # metres per degree of longitude at the equator
# (inner radius m, outer radius m, image pixels across). Pixel size = 2 * outer / pixels.
TIERS = [(0, 3000, 600), (3000, 12000, 800), (12000, 40000, 800)]


def log(*a):
    print("[horizon]", *a, file=sys.stderr)


def fetch_dem(lat0, lon0, half_m, px):
    """One DEM image centred on the site. Returns (array[row,col] metres, lon_min, lat_max, dlon, dlat) with the
    extent the SERVER used (ArcGIS may adjust the box), so georeferencing is exact."""
    cos0 = math.cos(math.radians(lat0))
    dlat_h, dlon_h = half_m / M_LAT, half_m / (M_LON0 * cos0)
    w = px
    h = max(2, round(px * (dlat_h / dlon_h)))  # square pixels in degrees; ~cos(lat) taller in metres, which is handled below
    bbox = "%.6f,%.6f,%.6f,%.6f" % (lon0 - dlon_h, lat0 - dlat_h, lon0 + dlon_h, lat0 + dlat_h)
    q = urllib.parse.urlencode({"bbox": bbox, "bboxSR": 4326, "imageSR": 4326, "size": "%d,%d" % (w, h), "format": "tiff", "pixelType": "F32", "f": "json"})
    meta = locate.cached_get(BASE + "?" + q)
    ext = meta["extent"]
    href = meta["href"]
    cache = os.path.join(locate.CACHE, "dem-" + __import__("hashlib").sha1(q.encode()).hexdigest() + ".tif")
    if not os.path.exists(cache):
        last = None
        for attempt in range(4):  # the server's file store answers 502 now and then: wait and ask again
            time.sleep(1.0 + 2 * attempt)
            try:
                req = urllib.request.Request(href, headers={"User-Agent": locate.UA})
                with urllib.request.urlopen(req, timeout=120) as r:
                    data = r.read()
                open(cache, "wb").write(data)
                break
            except Exception as e:  # noqa: BLE001
                last = e
        else:
            raise SystemExit("DEM download failed after 4 tries: %s (%s)" % (href, last))
    im = Image.open(cache)
    a = np.array(im, dtype=np.float64)
    if a.shape != (meta["height"], meta["width"]):
        raise SystemExit("unexpected DEM size %s" % (a.shape,))
    a[a < -1000] = np.nan
    return a, ext["xmin"], ext["ymax"], (ext["xmax"] - ext["xmin"]) / meta["width"], (ext["ymax"] - ext["ymin"]) / meta["height"], ext


def bilinear(dem, lon, lat, lon_min, lat_max, dlon, dlat):
    """Bilinear sample at lon/lat arrays; NaN outside the image or on no-data."""
    cx = (lon - lon_min) / dlon - 0.5
    cy = (lat_max - lat) / dlat - 0.5
    h, w = dem.shape
    ok = (cx >= 0) & (cy >= 0) & (cx <= w - 1) & (cy <= h - 1)
    cx = np.clip(cx, 0, w - 1.0001)
    cy = np.clip(cy, 0, h - 1.0001)
    x0, y0 = np.floor(cx).astype(int), np.floor(cy).astype(int)
    fx, fy = cx - x0, cy - y0
    v = (dem[y0, x0] * (1 - fx) * (1 - fy) + dem[y0, x0 + 1] * fx * (1 - fy)
         + dem[y0 + 1, x0] * (1 - fx) * fy + dem[y0 + 1, x0 + 1] * fx * fy)
    return np.where(ok, v, np.nan)


def horizon_profile(lat0, lon0, observer_height_m, step_deg=1.0, sub=4):
    cos0 = math.cos(math.radians(lat0))
    tiers = []
    for inner, outer, px in TIERS:
        dem, lon_min, lat_max, dlon, dlat, ext = fetch_dem(lat0, lon0, outer, px)
        tiers.append(dict(inner=inner, outer=outer, dem=dem, lon_min=lon_min, lat_max=lat_max, dlon=dlon, dlat=dlat, ext=ext,
                          step=2 * outer / px))
        log("DEM %5.1f km box, %d x %d px, %.0f m pixels, %.0f..%.0f m" % (outer / 500, dem.shape[1], dem.shape[0], 2 * outer / px, np.nanmin(dem), np.nanmax(dem)))
    t1 = tiers[0]
    ground = float(bilinear(t1["dem"], np.array([lon0]), np.array([lat0]), t1["lon_min"], t1["lat_max"], t1["dlon"], t1["dlat"])[0])
    z_obs = ground + observer_height_m
    n = int(round(360 / step_deg))
    az_sub = (np.arange(n)[:, None] * step_deg + (np.arange(sub)[None, :] - (sub - 1) / 2) * (step_deg / sub)).ravel()  # n*sub rays
    best = np.full(az_sub.shape, 0.0)
    where = np.zeros(az_sub.shape)
    for t in tiers:
        d = np.arange(max(t["inner"], t["step"]) + t["step"] * 0.5, t["outer"] * 0.98, t["step"])
        a = np.radians(az_sub)[:, None]
        east, north = d[None, :] * np.sin(a), d[None, :] * np.cos(a)
        lon = lon0 + east / (M_LON0 * cos0)
        lat = lat0 + north / M_LAT
        z = bilinear(t["dem"], lon, lat, t["lon_min"], t["lat_max"], t["dlon"], t["dlat"])
        ang = np.degrees(np.arctan2(z - z_obs - (1 - K_REFRACTION) * d[None, :] ** 2 / (2 * R_EARTH), d[None, :]))
        ang = np.where(np.isnan(ang), -90.0, ang)
        m = ang.max(axis=1)
        arg = d[ang.argmax(axis=1)]
        upd = m > best
        best = np.where(upd, m, best)
        where = np.where(upd, arg, where)
    prof = best.reshape(n, sub).max(axis=1)
    dist = where.reshape(n, sub)[np.arange(n), best.reshape(n, sub).argmax(axis=1)]
    return prof, dist, ground, z_obs, tiers


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--house-id", required=True)
    ap.add_argument("--site", default="handoffs/studio-lab/site")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--observer-height-m", type=float, default=5.0, help="eye height above the DEM ground: roof edge (default 5 m)")
    a = ap.parse_args()
    path = os.path.join(a.site, "lab", "data", "sun-%s.json" % a.house_id)
    doc = json.load(open(path)) if os.path.exists(path) else {"houseId": a.house_id}
    lat = a.lat if a.lat is not None else doc.get("lat")
    lon = a.lon if a.lon is not None else doc.get("lon")
    if lat is None or lon is None:
        raise SystemExit("no location: run locate.py first, or give --lat and --lon")
    doc.setdefault("lat", round(lat, 6))
    doc.setdefault("lon", round(lon, 6))
    prof, dist, ground, z_obs, tiers = horizon_profile(lat, lon, a.observer_height_m)
    i = int(np.argmax(prof))
    log("ground %.1f m; highest horizon %.2f deg at azimuth %d (%.0f m away); mean %.2f deg" % (ground, prof[i], i, dist[i], prof.mean()))
    doc["horizon"] = {
        "stepDeg": 1, "azimuthFrom": "true north, clockwise",
        "elevDeg": [round(float(v), 2) for v in prof],
        "distM": [int(round(float(v))) for v in dist],
        "maxElevDeg": round(float(prof[i]), 2), "maxAzDeg": i,
        "observer": {"groundM": round(ground, 1), "heightAboveGroundM": a.observer_height_m, "datum": "NAVD88"},
        "radiusKm": 40, "curvatureRefractionK": K_REFRACTION,
        "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "source": {"name": "USGS 3DEP seamless elevation (bare earth) via the National Map ImageServer", "url": "https://elevation.nationalmap.gov/",
                   "license": "public domain",
                   "tiers": [{"fromM": t["inner"], "toM": t["outer"], "pixelM": round(t["step"])} for t in tiers]},
        "notes": "Terrain only: trees, buildings and neighbours are not in a bare-earth DEM. Floored at 0 deg (open ground).",
    }
    with open(path, "w") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")
    log("wrote horizon into", path)


if __name__ == "__main__":
    main()
