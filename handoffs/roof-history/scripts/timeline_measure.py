#!/usr/bin/env python3
"""Roof colour, leaf state and a contact sheet for every reachable epoch (analysis script; needs the cached imagery and pyproj for NAIP).

    python3 timeline_measure.py --city-cache CACHE --wayback-cache CACHE --naip-dir NAIPDIR --consensus office/consensus.geojson \
        --out office/timeline_measurements.json --sheet office/overlays/epochs-contact-sheet.jpg

Roof colour = median sRGB of the main-block roof (consensus polygon eroded 1 m for the City epochs, 2 m for the coarse ones), using the
20th..80th luminance percentile so shadows and the chimney do not count. Leaf state = excess-green index (2G-R-B)/(R+G+B) over the
tree and shrub zones east and north-west of the house (evergreens stay green, so only the change between epochs is meaningful).
Images are read, never copied; the sheet is a small crop of each epoch (credits in timeline.md).
"""
import argparse
import colorsys
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import geo  # noqa: E402
import wayback  # noqa: E402
import dsm_planes as dp  # noqa: E402

TREE_ZONES = [((11.0, 19.0), (-9.0, 7.0)), ((-13.0, -6.0), (7.0, 13.0))]      # east trees, north-west shrubs (local x, y ranges)


def exg(rgb):
    s = rgb.sum(-1) + 1e-6
    return (2 * rgb[..., 1] - rgb[..., 0] - rgb[..., 2]) / s


class Img:
    def __init__(self, name, rgb, to_px, m_per_px):
        self.name, self.rgb, self.to_px, self.mpp = name, rgb, to_px, m_per_px

    def sample(self, x, y):
        px, py = self.to_px(x, y)
        h, w = self.rgb.shape[:2]
        ix, iy = np.round(px).astype(int), np.round(py).astype(int)
        ok = (ix >= 0) & (ix < w) & (iy >= 0) & (iy < h)
        out = np.full(np.shape(x) + (3,), np.nan)
        out[ok] = self.rgb[iy[ok], ix[ok]]
        return out


def grid(xr, yr, step):
    xs, ys = np.arange(xr[0], xr[1], step), np.arange(yr[0], yr[1], step)
    X, Y = np.meshgrid(xs, ys)
    return X, Y


def measure(img, poly, erode, shift=(0.0, 0.0)):
    X, Y = grid((poly[:, 0].min(), poly[:, 0].max()), (poly[:, 1].min(), poly[:, 1].max()), max(0.1, img.mpp * 0.7))
    inside = dp.point_in_poly(X, Y, poly) & (dp.dist_to_poly_edges(X, Y, poly) > erode)
    c = img.sample(X[inside] + shift[0], Y[inside] + shift[1])
    c = c[np.isfinite(c).all(1)]
    lum = c @ np.array([0.299, 0.587, 0.114])
    lo, hi = np.percentile(lum, [20, 80])
    sel = c[(lum >= lo) & (lum <= hi)]
    med = np.median(sel, 0)
    h, s, v = colorsys.rgb_to_hsv(*(med / 255.0))
    tz = []
    for xr, yr in TREE_ZONES:
        Xz, Yz = grid(xr, yr, max(0.1, img.mpp * 0.7))
        z = img.sample(Xz.ravel() + shift[0], Yz.ravel() + shift[1])
        z = z[np.isfinite(z).all(1)]
        if len(z):
            tz.append(exg(z))
    e = np.concatenate(tz) if tz else np.array([np.nan])
    return {"roofRGB": [int(round(v_)) for v_ in med], "roofLuminance": round(float(med @ np.array([0.299, 0.587, 0.114])), 1), "roofHSV": [round(h * 360), round(s, 2), round(v, 2)],
            "roofPixels": int(len(c)), "treeZoneExG": round(float(np.nanmean(e)), 3), "treeZoneGreenFraction": round(float(np.nanmean(e > 0.08)), 2)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--city-cache", required=True)
    ap.add_argument("--wayback-cache", required=True)
    ap.add_argument("--naip-dir", required=True)
    ap.add_argument("--consensus", required=True)
    ap.add_argument("--wayback-meta", default=None, help="json with level/col0/row0 of the Wayback mosaics")
    ap.add_argument("--out", required=True)
    ap.add_argument("--sheet")
    a = ap.parse_args(argv)
    gj = json.load(open(a.consensus))
    V = {f["properties"]["name"]: np.array(f["properties"]["localXY_m"]) for f in gj["features"] if f["properties"]["kind"] == "vertex"}
    main_block = np.array([V[n] for n in ("NW", "NE", "E3", "J7", "SW")])
    imgs = []
    for y, name in (("2020", "city-2020"), ("2023", "city-2023-04-15"), ("2026", "city-2026")):
        im = np.asarray(Image.open(os.path.join(a.city_cache, "aerial_%s_z21.png" % y)).convert("RGB"), float)
        imgs.append((Img(name, im, lambda x, y_: geo.local_to_mosaic(x, y_), geo.GROUND_PX_M), 1.0))
    wm = json.load(open(a.wayback_meta)) if a.wayback_meta else {"level": 19, "col0": 96067, "row0": 184768}
    for d in sorted(wayback.EPOCHS):
        im = np.asarray(Image.open(os.path.join(a.wayback_cache, "wb_%s_z19.png" % d)).convert("RGB"), float)
        imgs.append((Img("wayback-" + d, im, (lambda x, y_, wm=wm: wayback.local_to_mosaic(x, y_, wm["level"], wm["col0"], wm["row0"])), wayback.mpp_merc(19) / geo.MERC_K), 2.0))
    from pyproj import Transformer
    for f in sorted(os.listdir(a.naip_dir)):
        if not f.startswith("naip_"):
            continue
        z = np.load(os.path.join(a.naip_dir, f))
        arr = z["arr"][:3].transpose(1, 2, 0).astype(float)
        T = z["transform"]
        tr = Transformer.from_crs(3857, int(z["epsg"]), always_xy=True)
        gsd = float(z["gsd"])

        def to_px(x, y_, T=T, tr=tr):
            mx = np.asarray(x, float) * geo.MERC_K + geo.MERC_ORIGIN_XY[0]
            my = np.asarray(y_, float) * geo.MERC_K + geo.MERC_ORIGIN_XY[1]
            E, N = tr.transform(mx, my)
            return (E - T[2]) / T[0] - 0.5, (N - T[5]) / T[4] - 0.5
        imgs.append((Img("naip-" + f[5:15], arr, to_px, gsd), 2.0))
    res = {}
    thumbs = []
    for im, er in imgs:
        res[im.name] = measure(im, main_block, er)
        res[im.name]["metersPerPixel"] = round(im.mpp, 3)
        # contact sheet crop: 24 m square around (0,-3)
        X, Y = grid((-12.0, 12.0), (-15.0, 9.0), max(0.05, im.mpp * 0.5))
        c = im.sample(X, Y)
        t = Image.fromarray(np.nan_to_num(c, nan=0).astype(np.uint8)).resize((150, 150), Image.BICUBIC)
        ImageDraw.Draw(t).text((3, 3), im.name.replace("city-", "City ").replace("wayback-", "WB ").replace("naip-", "NAIP "), fill=(255, 255, 0))
        thumbs.append(t)
    json.dump(res, open(a.out, "w"), indent=1)
    for k, v in res.items():
        print("%-20s roof RGB %s lum %5.1f  exg %.3f  green %.2f" % (k, v["roofRGB"], v["roofLuminance"], v["treeZoneExG"], v["treeZoneGreenFraction"]))
    if a.sheet:
        cols = 6
        rows = (len(thumbs) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * 150, rows * 150))
        for i, t in enumerate(thumbs):
            sheet.paste(t, ((i % cols) * 150, (i // cols) * 150))
        sheet.save(a.sheet, quality=80)
    return 0


if __name__ == "__main__":
    sys.exit(main())
