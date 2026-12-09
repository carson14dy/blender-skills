#!/usr/bin/env python3
"""street_overlay.py - match a street-level photo to the model from hand-picked points, then overlay the model's edges.

For the coordinator / owner, on the owner's own street-view screenshot (a real photo: it stays on the machine that runs this,
never goes to a box or a third-party service).

    python3 street_overlay.py PHOTO.jpg PAIRS.json RESULTS_DIR --model m2 --out overlay.jpg [--f35 26] [--refine-focal]

PAIRS.json:  {"pairs": [{"px": [u, v], "xyz": [x, y, z]}, ...]}   at least 6 pairs (>= 4 if the focal length is known)
    px   pixel in the photo (u right, v down), xyz the same point on the MODEL in model-local metres (x east, y north, z up,
    origin = the model origin, the frame of facets.json): a roof corner, a gable apex, a wall corner at the ground, a chimney
    top. Pick points that are spread over the roof and the walls, and not all coplanar.
Camera resection is Blender-Suite's pm.py camera-match logic (propmodel.photo.solve_camera: DLT start, Levenberg-Marquardt,
optional focal refinement) when ../blender-suite is checked out next to this repo (or BLENDER_SUITE), else OpenCV solvePnP.
Prints the reprojection RMS in pixels (over 5 px: a wrong pair, or the model disagrees with the photo) and writes the overlay:
every roof edge from facets.json drawn on the photo in its kind colour (ridge red, hip orange, valley blue, eave green, rake
magenta, flashing cyan), the picked points as circles (photo pick) and crosses (model reprojected).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cmp_common as K  # noqa: E402

from PIL import Image, ImageDraw  # noqa: E402


def resect(uv, X, w, h, f35, refine):
    suite = os.environ.get("BLENDER_SUITE") or os.path.join(K.REPO, "..", "blender-suite")
    sys.path.insert(0, os.path.join(os.path.abspath(suite), "property-model-pipeline"))
    fx = f35 / 43.2666 * math.hypot(w, h) if f35 else None           # 35 mm-equivalent -> pixels (diagonal 43.27 mm)
    Kmat = np.array([[fx, 0, w / 2], [0, fx, h / 2], [0, 0, 1]]) if fx else None
    try:
        from propmodel import photo
        cam = photo.solve_camera(uv, X_list(X), K=Kmat, refine_focal=refine)
        return np.array(cam["K"]), np.array(cam["R"]), np.array(cam["t"]), float(cam["rms_px"]), "propmodel.photo.solve_camera"
    except Exception as e:                                         # noqa: BLE001
        print(f"(propmodel.photo not usable here: {e}; using OpenCV solvePnP)")
    import cv2
    if Kmat is None:
        Kmat = np.array([[1.2 * w, 0, w / 2], [0, 1.2 * w, h / 2], [0, 0, 1.0]])
    ok, rvec, tvec = cv2.solvePnP(np.array(X, np.float64), np.array(uv, np.float64), Kmat, None, flags=cv2.SOLVEPNP_ITERATIVE)
    R = cv2.Rodrigues(rvec)[0]
    proj, _ = cv2.projectPoints(np.array(X, np.float64), rvec, tvec, Kmat, None)
    rms = float(np.sqrt(((proj[:, 0, :] - np.array(uv)) ** 2).sum(1).mean()))
    return Kmat, R, tvec[:, 0], rms, "cv2.solvePnP"


def X_list(X):
    return [list(map(float, p)) for p in X]


def project(Kmat, R, t, P):
    P = np.atleast_2d(np.asarray(P, float))
    c = P @ R.T + t
    uv = (c[:, :2] / c[:, 2:3]) @ np.diag([Kmat[0, 0], Kmat[1, 1]]) + Kmat[:2, 2]
    return uv, c[:, 2]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photo")
    ap.add_argument("pairs")
    ap.add_argument("results")
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", default="street_overlay.jpg")
    ap.add_argument("--f35", type=float, default=None, help="35 mm-equivalent focal length if the photo has no EXIF (e.g. 26 for a phone)")
    ap.add_argument("--refine-focal", action="store_true")
    a = ap.parse_args(argv)
    d = json.load(open(a.pairs))["pairs"]
    if len(d) < 4:
        sys.exit("need at least 4 pairs (6 or more recommended)")
    uv = [p["px"] for p in d]
    global X
    X = [p["xyz"] for p in d]
    im = Image.open(a.photo).convert("RGB")
    w, h = im.size
    Kmat, R, t, rms, how = resect(uv, X, w, h, a.f35, a.refine_focal)
    M = K.Model(a.results, a.model)
    dr = ImageDraw.Draw(im)
    for e in M.facets["edges"]:
        pts, z = project(Kmat, R, t, [e["a"], e["b"]])
        if (z <= 0.1).any():
            continue
        dr.line([tuple(pts[0]), tuple(pts[1])], fill=tuple(M.colours["edges"][e["kind"]]), width=max(1, w // 700))
    pp, _ = project(Kmat, R, t, X)
    for (u, v), (pu, pv) in zip(uv, pp):
        r = max(4, w // 250)
        dr.ellipse([u - r, v - r, u + r, v + r], outline=(255, 255, 0), width=2)
        dr.line([pu - r, pv, pu + r, pv], fill=(255, 255, 255), width=2)
        dr.line([pu, pv - r, pu, pv + r], fill=(255, 255, 255), width=2)
    im.save(a.out, quality=92)
    print(json.dumps({"method": how, "rms_px": round(rms, 2), "focal_px": round(float(Kmat[0, 0]), 1), "pairs": len(d),
                      "camera_centre_model_m": [round(float(v), 2) for v in (-R.T @ t)], "overlay": a.out,
                      "verdict": "PASS" if rms <= 5 else "CHECK THE PAIRS (RMS over 5 px)"}))
    return 0 if rms <= 5 else 1


if __name__ == "__main__":
    sys.exit(main())
