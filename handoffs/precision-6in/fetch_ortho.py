#!/usr/bin/env python3
"""Refetch the 2023 City of Missoula aerial window around the office (public ArcGIS tile service, no key) and write the crop
used by step1_office_edges.py. Needs network; the committed crop in inputs/ makes everything else run offline.

    python3 fetch_ortho.py --out inputs/ortho2023_office_crop.jpg
"""
import argparse
import io
import json
import math
import os
import urllib.request

BASE = "https://tiles.arcgis.com/tiles/HfwHS0BxZBQ1E5DY/arcgis/rest/services/2023_City_of_Missoula_Aerial_Photo/MapServer/tile/%d/%d/%d"
LON, LAT, LEVEL = -114.0348359, 46.8294329, 21
HERE = os.path.dirname(os.path.abspath(__file__))


def tile_xy(lon, lat, z):
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def main():
    from PIL import Image
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "inputs", "ortho2023_office_crop.jpg"))
    a = ap.parse_args()
    meta = json.load(open(os.path.join(HERE, "inputs", "ortho2023_office_crop.json")))
    c0, r0 = meta["mosaicTileCol0"], meta["mosaicTileRow0"]
    x0, y0 = meta["cropOriginMosaicPx"]
    w, h = meta["cropSizePx"]
    cols = range(c0 + x0 // 256, c0 + (x0 + w) // 256 + 1)
    rows = range(r0 + y0 // 256, r0 + (y0 + h) // 256 + 1)
    mos = Image.new("RGB", (len(cols) * 256, len(rows) * 256))
    for j, r in enumerate(rows):
        for i, c in enumerate(cols):
            with urllib.request.urlopen(BASE % (LEVEL, r, c), timeout=40) as f:
                mos.paste(Image.open(io.BytesIO(f.read())).convert("RGB"), (i * 256, j * 256))
    ox = x0 - (x0 // 256) * 256
    oy = y0 - (y0 // 256) * 256
    mos.crop((ox, oy, ox + w, oy + h)).save(a.out, quality=92)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
