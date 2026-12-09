#!/usr/bin/env python3
"""make_check_spec.py - the camera table (check_spec.json) for check_passes.py, one house model. Plain Python + numpy.

    python3 make_check_spec.py KEY MODEL_DIR STUDIO_CAMS.json SITE_DIR OUT.json

All coordinates are model-local metres (x east, y north, z up, origin = the model's own origin). The transform to map
coordinates is NOT in the file and never leaves the container. Cameras:
    top_aerial | top_naip, top_fine    orthographic, straight down, north up, at the GSD and extent of the aerial this house
                                       is compared with (Missoula city aerial 2026: 0.10214 m/px, 345 px; Sioux Falls:
                                       NAIP 2025 0.30 m/px, plus a 0.15 m/px render for a finer registration)
    elev_N, elev_E, elev_S, elev_W     orthographic elevations seen FROM that side (elev_N sits north of the house looking
                                       south), 80 px/m, for the pitch from the silhouettes
    studio, studio_wide                the studio's own default camera (position, target, vertical fov, aspect read from the
                                       live three.js page; scene frame converted: model = scene - model root position, then
                                       (x, y, z)_three -> (x, -z, y)_blender); studio = the canvas size it had, studio_wide 1280x800
"""
import json
import math
import os
import sys

import numpy as np

PX_PER_M_ELEV = 80.0


def look_at_matrix(pos, target, up=(0.0, 0.0, 1.0)):
    pos, target, up = (np.asarray(v, float) for v in (pos, target, up))
    f = target - pos
    f /= np.linalg.norm(f)
    r = np.cross(f, up)
    if np.linalg.norm(r) < 1e-9:
        r = np.cross(f, (0.0, 1.0, 0.0))
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = r, u, -f, pos
    return m.tolist()


def three_to_blender(p, root_pos):
    x, y, z = (float(p[0]) - root_pos[0], float(p[1]) - root_pos[1], float(p[2]) - root_pos[2])
    return [x, -z, y]


def main(key, model_dir, studio_json, site, out):
    fac = json.load(open(os.path.join(model_dir, "facets.json")))
    bb = fac["bbox"]
    lo = np.minimum(bb["walls"][0], bb["roof"][0])
    hi = np.maximum(bb["walls"][1], bb["roof"][1])
    c = (lo + hi) / 2
    cams = []
    top_z = float(hi[2]) + 60.0
    if key.startswith("mo"):
        roof = json.load(open(os.path.join(site, "houses", "missoula-office", "roof.json")))
        ae = roof["aerial"]
        m, w, h = ae["mPerPx"], ae["widthPx"], ae["heightPx"]
        sx, sy = fac["frame"]["roof_json_to_model_shift_xy"]
        cx = ae["x0"] + w / 2 * m - sx
        cy = ae["y0"] - h / 2 * m - sy
        mat = np.eye(4)
        mat[:3, 3] = [cx, cy, top_z]
        cams.append({"name": "top_aerial", "type": "ortho", "ortho_scale": max(w, h) * m, "width": w, "height": h,
                     "matrix_world": mat.tolist(), "passes": ["id", "depth", "edges"], "gsd_m": m,
                     "extent_m": {"x": [cx - w / 2 * m, cx + w / 2 * m], "y": [cy - h / 2 * m, cy + h / 2 * m]},
                     "note": "same pixel grid as the Missoula 2026 city aerial of this house (roof.json aerial block, shifted into the model frame)"})
    else:
        for name, m, span in (("top_naip", 0.30, 48.0), ("top_fine", 0.15, 48.0)):
            n = int(round(span / m))
            mat = np.eye(4)
            mat[:3, 3] = [c[0], c[1], top_z]
            cams.append({"name": name, "type": "ortho", "ortho_scale": n * m, "width": n, "height": n, "matrix_world": mat.tolist(),
                         "passes": ["id", "depth", "edges"], "gsd_m": m,
                         "extent_m": {"x": [c[0] - n * m / 2, c[0] + n * m / 2], "y": [c[1] - n * m / 2, c[1] + n * m / 2]},
                         "note": "orthographic, north up, centred on the house; registered to the aerial locally"})
    # elevations: wide enough for the house plus 2 m each side
    span_x, span_y, span_z = hi[0] - lo[0] + 4, hi[1] - lo[1] + 4, hi[2] - lo[2] + 4
    D = 80.0
    for nm, d, (wspan) in (("N", (0, 1, 0), span_x), ("S", (0, -1, 0), span_x), ("E", (1, 0, 0), span_y), ("W", (-1, 0, 0), span_y)):
        d = np.asarray(d, float)
        pos = c + d * D
        tgt = c.copy()
        wpx, hpx = int(math.ceil(wspan * PX_PER_M_ELEV)), int(math.ceil(span_z * PX_PER_M_ELEV))
        cams.append({"name": f"elev_{nm}", "type": "ortho", "ortho_scale": max(wpx, hpx) / PX_PER_M_ELEV, "width": wpx, "height": hpx,
                     "matrix_world": look_at_matrix(pos, tgt), "passes": ["id", "depth", "edges"], "px_per_m": PX_PER_M_ELEV,
                     "looking_from": nm, "far": 400.0,
                     "extent_m": {"horizontal": wspan, "vertical": span_z, "centre": c.tolist()}})
    # elevations along the roof's own contour lines: a facet seen along its contours is edge-on, and its profile is its true
    # pitch. One pair of views (from both ends) per family of facets that share a contour direction.
    fam = []
    for f in fac["facets"]:
        if f["azimuth"] is None:
            continue
        phi = (f["azimuth"] + 90.0) % 180.0           # compass bearing of the contour lines (mod 180)
        if not any(abs((phi - q + 90) % 180 - 90) < 2.0 for q in fam):
            fam.append(phi)
    corners = np.array([[x, y] for x in (lo[0], hi[0]) for y in (lo[1], hi[1])])
    for phi in fam:
        for end, ang in (("a", phi), ("b", phi + 180.0)):
            nearest = min((0, 90, 180, 270), key=lambda q: abs((ang - q + 180) % 360 - 180))
            if abs((ang - nearest + 180) % 360 - 180) < 1.5:
                continue                              # already a cardinal elevation
            d = np.array([math.sin(math.radians(ang)), math.cos(math.radians(ang)), 0.0])
            right = np.array([d[1], -d[0], 0.0])      # looking towards -d: image right
            wspan = float((corners @ right[:2]).max() - (corners @ right[:2]).min()) + 4
            wpx, hpx = int(math.ceil(wspan * PX_PER_M_ELEV)), int(math.ceil(span_z * PX_PER_M_ELEV))
            cams.append({"name": f"elev_R{int(round(ang)) % 360:03d}", "type": "ortho", "ortho_scale": max(wpx, hpx) / PX_PER_M_ELEV,
                         "width": wpx, "height": hpx, "matrix_world": look_at_matrix(c + d * D, c), "passes": ["id", "depth", "edges"],
                         "px_per_m": PX_PER_M_ELEV, "looking_from": f"bearing {ang:.1f}", "far": 400.0,
                         "extent_m": {"horizontal": wspan, "vertical": span_z, "centre": c.tolist()},
                         "note": "along the contour lines of a family of roof faces (their profile = true pitch)"})
    st = json.load(open(studio_json))[key]
    rp = st["rootPosition"]
    pos = three_to_blender(st["position"], rp)
    tgt = three_to_blender(st["target"], rp)
    cw, ch = st["canvas"]
    base = {"type": "persp", "fov_v_deg": st["fovV"], "matrix_world": look_at_matrix(pos, tgt), "near": st["near"], "far": st["far"],
            "passes": ["id", "edges"], "position": pos, "target": tgt, "studio_aspect": st["aspect"]}
    cams.append({**base, "name": "studio", "width": cw, "height": ch,
                 "note": "the studio's default camera at the canvas size it had (aspect %.3f)" % st["aspect"]})
    cams.append({**base, "name": "studio_wide", "width": 1280, "height": 800, "passes": ["id"],
                 "note": "same camera at 1280x800 (aspect 1.6): same vertical fov, wider than the studio canvas"})
    spec = {"schema": "check_spec/1", "variant": key, "units": "metres, model-local, x east y north z up",
            "colours": fac["colours"], "cameras": cams, "facets": [{k: f[k] for k in ("id", "area_m2", "pitch_in12", "azimuth")} for f in fac["facets"]]}
    json.dump(spec, open(out, "w"), indent=1)
    print(f"{key}: {len(cams)} cameras -> {out}")


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    main(*sys.argv[1:])
