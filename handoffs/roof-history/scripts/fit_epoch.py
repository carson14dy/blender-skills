#!/usr/bin/env python3
"""Fit every edge listed in a spec file on one epoch's image and write the fitted lines + intersections.

    python3 fit_epoch.py office/lines/spec_2023.json --image CACHE/aerial_2023_z21.png --out office/lines/fit_2023.json

Spec: {"epoch", "image", "crop_origin":[ox,oy], "edges":[{"name","p0","p1" (crop px),"polarity","half_width","trim","min_contrast"}],
       "vertices":[{"name","edges":[nameA,nameB]}]}.  Pixel coordinates in the spec are crop pixels; fits are written in
mosaic pixels (crop + crop_origin) so they convert to ground metres with geo.py.
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import edgefit as ef  # noqa: E402


def luminance(path):
    a = np.asarray(Image.open(path).convert("RGB"), float)
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def run(spec, image, quiet=False):
    img = luminance(image)
    ox, oy = spec.get("crop_origin", [0, 0])
    fits = {}
    for e in spec["edges"]:
        p0 = np.array(e["p0"], float) + [ox, oy]
        p1 = np.array(e["p1"], float) + [ox, oy]
        f = ef.fit_edge(img, p0, p1, half_width=e.get("half_width", 8.0), step=e.get("step", 1.5), trim=e.get("trim", 0.06),
                        polarity=e.get("polarity", 0), min_contrast=e.get("min_contrast", 12.0), line=e.get("line", 0))
        f["name"] = e["name"]
        fits[e["name"]] = f
        if not quiet:
            if f["ok"]:
                print("%-12s ok  rms %.2f px  se_off %.2f px  se_ang %.2f deg  inl %d/%d  peak %.1f" % (
                    e["name"], f["rms_px"], f["se_offset_px"], f["se_angle_deg"], f["n_inlier"], f["n_profiles"], f["mean_peak"]))
            else:
                print("%-12s FAIL %s" % (e["name"], f["reason"]))
    verts = {}
    for v in spec.get("vertices", []):
        a, b = fits.get(v["edges"][0]), fits.get(v["edges"][1])
        if a and b and a["ok"] and b["ok"]:
            r = ef.intersect(a, b)
            if r:
                verts[v["name"]] = {"px": r[0], "cov_px2": r[1], "edges": v["edges"]}
    return {"epoch": spec.get("epoch"), "frame": spec.get("frame"), "crop_origin": [ox, oy], "edges": {k: {kk: vv for kk, vv in f.items() if kk not in ("s", "t")} for k, f in fits.items()},
            "profiles": {k: {"s": f.get("s"), "t": f.get("t")} for k, f in fits.items() if f.get("ok")}, "vertices": verts}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--image", required=True)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    spec = json.load(open(a.spec))
    res = run(spec, a.image)
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
