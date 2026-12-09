"""Esri World Imagery Wayback tiles around the office (public, no key): release list, tile mosaics, pixel <-> local metres.

Wayback re-serves the same imagery under many release numbers; capture dates and resolution are in the release's metadata layer
(SRC_DATE2, SRC_RES). Tiles go to the git-ignored cache/ (the imagery is Esri / Maxar / Vantor / Microsoft; credit them, never commit).
Level 19 is the finest level that exists here (0.204 m ground per pixel).
"""
import io
import json
import math
import os
import time
import urllib.request

import numpy as np

import geo

CONFIG_URL = "https://s3-us-west-2.amazonaws.com/config.maptiles.arcgis.com/waybackconfig.json"
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache")
# release (a Wayback number that first carries the imagery) -> capture date, from the metadata layer at the office point
EPOCHS = {"2011-07-10": "10", "2018-08-13": "645", "2021-06-18": "42663", "2023-06-22": "60013", "2024-09-19": "6543",
          "2025-05-27": "49999", "2025-10-06": "49059"}


def mpp_merc(level):
    return 2 * math.pi * geo.R_EARTH / (256 * 2 ** level)


def mosaic_to_local(px, py, level, col0, row0):
    ox, oy = geo.tile_origin_merc(col0, row0, level)
    s = mpp_merc(level)
    mx, my = ox + (np.asarray(px, float) + 0.5) * s, oy - (np.asarray(py, float) + 0.5) * s
    return (mx - geo.MERC_ORIGIN_XY[0] - geo.MERC_SHIFT[0]) / geo.MERC_K, (my - geo.MERC_ORIGIN_XY[1] - geo.MERC_SHIFT[1]) / geo.MERC_K


def local_to_mosaic(x, y, level, col0, row0):
    ox, oy = geo.tile_origin_merc(col0, row0, level)
    s = mpp_merc(level)
    mx = np.asarray(x, float) * geo.MERC_K + geo.MERC_ORIGIN_XY[0] + geo.MERC_SHIFT[0]
    my = np.asarray(y, float) * geo.MERC_K + geo.MERC_ORIGIN_XY[1] + geo.MERC_SHIFT[1]
    return (mx - ox) / s - 0.5, (oy - my) / s - 0.5


def _get(url, tries=3):
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "roof-history/0.1 (public-data check; no key)"}), timeout=30) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.2 * (i + 1))
    raise RuntimeError("GET failed %s (%s)" % (url, last))


def fetch_mosaic(date, level=19, half_m=40.0):
    """3x3 (or more) tile mosaic around the office for a capture date in EPOCHS. Returns (PIL image, col0, row0)."""
    from PIL import Image
    cfg = json.loads(_get(CONFIG_URL))
    item = cfg[EPOCHS[date]]["itemURL"]
    x, y = geo.merc_of(*geo.ORIGIN_LONLAT) if hasattr(geo, "merc_of") else (geo.MERC_ORIGIN_XY[0], geo.MERC_ORIGIN_XY[1])
    h = half_m * geo.MERC_K
    ox_, oy_ = geo.tile_origin_merc(0, 0, level)
    s = mpp_merc(level) * 256
    c0, c1 = int((x - h - ox_) // s), int((x + h - ox_) // s)
    r0, r1 = int((oy_ - (y + h)) // s), int((oy_ - (y - h)) // s)
    mos = Image.new("RGB", ((c1 - c0 + 1) * 256, (r1 - r0 + 1) * 256))
    for r in range(r0, r1 + 1):
        for c in range(c0, c1 + 1):
            u = item.replace("{level}", str(level)).replace("{row}", str(r)).replace("{col}", str(c))
            mos.paste(Image.open(io.BytesIO(_get(u))).convert("RGB"), ((c - c0) * 256, (r - r0) * 256))
    os.makedirs(CACHE, exist_ok=True)
    mos.save(os.path.join(CACHE, "wb_%s_z%d.png" % (date, level)))
    return mos, c0, r0
