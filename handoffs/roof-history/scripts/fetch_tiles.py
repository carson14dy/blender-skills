#!/usr/bin/env python3
"""Fetch the 60 m x 60 m window of City of Missoula aerial tiles around the office at XYZ level 21 into the git-ignored cache/.

    python3 fetch_tiles.py 2020 2023 2026          # -> cache/aerial_<year>_z21.png

Public ArcGIS tile services, no key, no login. Capture dates are on the service items, not in the tiles (see office/timeline.md).
Images are never committed: they carry the City's own terms.
"""
import io
import os
import sys
import time
import urllib.request

import geo

BASE = "https://tiles.arcgis.com/tiles/HfwHS0BxZBQ1E5DY/arcgis/rest/services/%s/MapServer/tile/%d/%d/%d"
SERVICES = {"2020": "2020_City_of_Missoula_Aerial_Photo", "2023": "2023_City_of_Missoula_Aerial_Photo", "2026": "CityOfMissoulaAerial2026"}
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache")


def get(url, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "roof-history/0.1 (public-data check; no login, no key)"})
            with urllib.request.urlopen(req, timeout=40) as r:
                data = r.read()
            time.sleep(0.3)
            return data
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError("GET failed: %s (%s)" % (url, last))


def fetch(year, ncols=6, nrows=6, level=21):
    from PIL import Image
    svc = SERVICES[year]
    mos = Image.new("RGB", (ncols * 256, nrows * 256))
    for r in range(nrows):
        for c in range(ncols):
            im = Image.open(io.BytesIO(get(BASE % (svc, level, geo.ROW0 + r, geo.COL0 + c)))).convert("RGB")
            mos.paste(im, (c * 256, r * 256))
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, "aerial_%s_z%d.png" % (year, level))
    mos.save(path)
    return path


if __name__ == "__main__":
    for y in (sys.argv[1:] or ["2023"]):
        print(fetch(y))
