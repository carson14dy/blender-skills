#!/usr/bin/env python3
"""Make a rough-edge spec for another image (e.g. a Wayback epoch) from the 2023 trace: project every fitted line's end points into
the new image, shift by the roof-level cross-correlation of the gradient images, write spec JSON for fit_epoch.py.

    python3 auto_spec.py office/traces/city-2023-04-15.geojson --image CACHE/wb_2018-08-13_z19.png --frame wayback --level 19 \
        --col0 96067 --row0 184768 --epoch wayback-2018-08-13 --out office/lines/spec_wb2018.json
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo  # noqa: E402
import wayback  # noqa: E402


def gradient(path, sigma=1.2):
    from scipy import ndimage as ndi
    a = np.asarray(Image.open(path).convert("L"), float)
    a = ndi.gaussian_filter(a, sigma)
    return np.hypot(ndi.sobel(a, 0), ndi.sobel(a, 1))


def resample_city_to_frame(city_png, level, col0, row0, shape, scale_to=None):
    """City 2023 z21 gradient image resampled onto the pixel grid of a Wayback mosaic (via local metres)."""
    from scipy import ndimage as ndi
    g = gradient(city_png, sigma=6.0)
    h, w = shape
    jj, ii = np.mgrid[0:h, 0:w].astype(float)
    x, y = wayback.mosaic_to_local(ii, jj, level, col0, row0)
    px, py = geo.local_to_mosaic(x, y)
    return ndi.map_coordinates(g, [py, px], order=1, mode="constant", cval=0.0)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("trace")
    ap.add_argument("--image", required=True)
    ap.add_argument("--city-image", required=True)
    ap.add_argument("--level", type=int, default=19)
    ap.add_argument("--col0", type=int, required=True)
    ap.add_argument("--row0", type=int, required=True)
    ap.add_argument("--epoch", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--half-width", type=float, default=5.0)
    ap.add_argument("--search", type=int, default=14)
    a = ap.parse_args(argv)
    gj = json.load(open(a.trace))
    img = gradient(a.image, sigma=1.0)
    ref = resample_city_to_frame(a.city_image, a.level, a.col0, a.row0, img.shape)
    # roof box from the trace vertices
    V = np.array([f["properties"]["localXY_m"] for f in gj["features"] if f["properties"]["kind"] == "vertex"])
    px, py = wayback.local_to_mosaic(V[:, 0], V[:, 1], a.level, a.col0, a.row0)
    x0, x1, y0, y1 = int(px.min()) - 4, int(px.max()) + 4, int(py.min()) - 4, int(py.max()) + 4
    import cv2
    t = ref[y0:y1, x0:x1].astype(np.float32)
    S = a.search
    big = img[y0 - S:y1 + S, x0 - S:x1 + S].astype(np.float32)
    r = cv2.matchTemplate(big, t, cv2.TM_CCOEFF_NORMED)
    _, mx, _, loc = cv2.minMaxLoc(r)
    dx, dy = loc[0] - S, loc[1] - S
    spec = {"epoch": a.epoch, "frame": {"kind": "wayback", "level": a.level, "col0": a.col0, "row0": a.row0}, "crop_origin": [0, 0],
            "about": "rough edges = the 2023 fitted lines projected into this image and shifted by the roof-level cross-correlation (%d, %d) px (ncc %.2f); refined by fit_epoch.py" % (dx, dy, mx),
            "ncc": float(mx), "shiftPx": [int(dx), int(dy)], "edges": [], "vertices": []}
    for f in gj["features"]:
        p = f["properties"]
        if p["kind"] != "fittedLine" or p["name"] in ("E_main", "W_main"):
            continue
        e0, e1 = (np.array(v) for v in p["localEnds_m"])
        q0 = np.array(wayback.local_to_mosaic(e0[0], e0[1], a.level, a.col0, a.row0)) + [dx, dy]
        q1 = np.array(wayback.local_to_mosaic(e1[0], e1[1], a.level, a.col0, a.row0)) + [dx, dy]
        # keep the middle 80%: the ends sit near corners where other edges contaminate
        m = 0.5 * (q0 + q1)
        q0, q1 = m + 0.8 * (q0 - m), m + 0.8 * (q1 - m)
        ed = {"name": p["name"], "p0": [round(float(q0[0]), 1), round(float(q0[1]), 1)], "p1": [round(float(q1[0]), 1), round(float(q1[1]), 1)],
              "half_width": a.half_width, "step": 1.0, "trim": 0.05, "min_contrast": 6.0}
        if p["name"] == "Ridge":
            ed["line"] = 0
            ed["diagnostic"] = True
        spec["edges"].append(ed)
    json.dump(spec, open(a.out, "w"), indent=1)
    print("shift %d,%d px ncc %.2f, %d edges" % (dx, dy, mx, len(spec["edges"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
