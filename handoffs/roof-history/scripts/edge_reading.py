#!/usr/bin/env python3
"""What did each fitted line follow: the gutter's outer lip, the boundary between roof and gutter, or the roof edge itself?

    python3 edge_reading.py --image CACHE/aerial_2023_z21.png --fit office/lines/fit_2023.json --consensus office/consensus.geojson \
        --out office/edge_reading_2023.json

For each edge the mean intensity profile across it (central 80% of the span) is taken, the brightest band near the fitted position is
located and its half-maximum extent measured along the outward normal (t > 0 outside the roof; the fit is at t = 0). A lit band on the
roof side whose outer half-maximum is within 1 px of t = 0 means the line is the outer lip of a gutter (or fascia top); a band on the
outside means the line is the roof/gutter boundary; no band within 6 px means a plain roof edge (rake, drip edge or shingle edge).
Plan view cannot tell a gutter from a fascia board or a drip edge: this is a reading of the image, to be checked on site.
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import edgefit as ef  # noqa: E402
from fit_epoch import luminance  # noqa: E402

PX_CM = 5.107


def reading(img, e, centroid_px):
    m, u = np.array(e["mid"]), np.array(e["dir"])
    n = np.array([-u[1], u[0]])
    if n @ (m - centroid_px) < 0:
        n = -n                                     # n points outside
    L = e["len_px"]
    ts = np.arange(-14, 14.01, 0.5)
    acc = np.zeros(len(ts))
    k = 0
    for s in np.arange(-0.4 * L, 0.4 * L, 2.0):
        c = m + u * s
        acc += ef.bilinear(img, c[0] + ts * n[0], c[1] + ts * n[1])
        k += 1
    p = acc / k
    base = float(p[(ts >= -14) & (ts <= -8)].mean())             # roof level, well inside the line
    near = (ts >= -6) & (ts <= 7)
    ib = int(np.argmax(np.where(near, p, -1)))
    half = base + 0.5 * (p[ib] - base)
    a = ib
    while a > 0 and p[a] > half:
        a -= 1
    b = ib
    while b < len(p) - 1 and p[b] > half:
        b += 1
    inner, outer = float(ts[a]), float(ts[b])
    contrast = float(p[ib] - base)
    if contrast < 15 or (outer - inner) > 9:
        kind = "no clear lit band: plain roof edge (rake, drip edge or shingle edge), or shadow"
    elif abs(outer) <= 1.0 and inner < 0:
        kind = "outer lip of a lit band on the roof side: gutter (or fascia top); the line is the outer edge"
    elif inner >= -1.0 and outer > 1.0:
        kind = "lit band outside the line: the line is the roof/gutter boundary; the outer lip is further out"
    else:
        kind = "ambiguous"
    return {"bandInnerPx": inner, "bandOuterPx": outer, "bandWidthCm": round((outer - inner) * PX_CM, 0), "bandOuterBeyondLineCm": round(outer * PX_CM, 0),
            "bandContrast": round(contrast, 0), "reading": kind}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", required=True)
    ap.add_argument("--fit", required=True)
    ap.add_argument("--consensus", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    img = luminance(a.image)
    f = json.load(open(a.fit))
    gj = json.load(open(a.consensus))
    sys.path.insert(0, HERE)
    import geo
    V = np.array([f_["properties"]["localXY_m"] for f_ in gj["features"] if f_["properties"]["kind"] == "vertex"])
    cen = np.array(geo.local_to_mosaic(*V.mean(0)))
    out = {}
    for k in ("N_eave", "S_main", "G_west", "G_east", "G_south", "G_north", "W_lo", "E_lo", "W_up", "E_up"):
        e = f["edges"].get(k)
        if e and e.get("ok"):
            out[k] = reading(img, e, cen)
            print("%-7s %s" % (k, out[k]))
    json.dump(out, open(a.out, "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
