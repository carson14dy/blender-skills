"""Small shared helpers: Web Mercator tile math, the office point, the polite HTTP getter.

Everything here is pure except `http_get`. The office is the owner's own building (2238 42nd St, Missoula MT).
"""
import math
import os
import time
import urllib.request

OFFICE_LON, OFFICE_LAT = -114.0348359, 46.8294329     # state point address, from the measure lane's roof.json
R = 6378137.0
UA = "alt-sources/0.1 (public-data check; no login, no key)"
CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache")


def merc(lon, lat):
    return R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def unmerc(x, y):
    return math.degrees(x / R), math.degrees(2 * math.atan(math.exp(y / R)) - math.pi / 2)


def mpp(level, tile=256):
    """Web Mercator metres per pixel at an XYZ level."""
    return 2 * math.pi * R / (tile * 2 ** level)


def ground_mpp(level, lat):
    """True ground metres per pixel: Web Mercator stretches by 1/cos(lat)."""
    return mpp(level) * math.cos(math.radians(lat))


def tile_of(lon, lat, level):
    x, y = merc(lon, lat)
    half = math.pi * R
    n = 2 ** level
    return int((x + half) / (2 * half) * n), int((half - y) / (2 * half) * n)


def tile_origin(col, row, level):
    """Mercator (x, y) of the top-left corner of tile (col, row)."""
    half = math.pi * R
    size = 2 * half / 2 ** level
    return -half + col * size, half - row * size


def pixel_of(lon, lat, level, col0, row0):
    """Pixel (px, py) of lon/lat inside a mosaic whose top-left tile is (col0, row0)."""
    x, y = merc(lon, lat)
    ox, oy = tile_origin(col0, row0, level)
    s = mpp(level)
    return (x - ox) / s, (oy - y) / s


def local_to_lonlat(e, n, lon0=OFFICE_LON, lat0=OFFICE_LAT):
    """Local metres (x true east, y true north) from the office point -> lon, lat (small-offset ellipsoid-free)."""
    dlat = n / 111132.0
    dlon = e / (111320.0 * math.cos(math.radians(lat0)))
    return lon0 + dlon, lat0 + dlat


def http_get(url, timeout=40, tries=3, pause=0.4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            time.sleep(pause)
            return data
        except Exception as e:  # noqa: BLE001 - report the last one
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError("GET failed: %s (%s)" % (url, last))
