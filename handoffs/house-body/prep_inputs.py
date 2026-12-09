#!/usr/bin/env python3
"""prep_inputs.py - turn the measure lane's office export + its offline lidar cache into the two small neutral
input files build_body.py reads. Run once per roof refit; build_body.py itself needs only these files (no network,
no measure-lane code, no addresses).

    python3 prep_inputs.py --lane PATH/.claude/skills/rooftec-roof-measure \
        [--roof PATH/roof.json] [--cache PATH/tests/fixtures/mt/cache/mt-83288/raw] --out inputs/

Writes
    inputs/outline_fused.json  the fused outline ring (if trace-fused.json sits beside roof.json), no coordinates
    inputs/roof_in.json   planes (polygon xyz, pitch, azimuth, tag), edges, owner facts, county record, glb recentre.
                          Local frame of roof.json: x true east, y true north, z up, z = 0 at the lidar ground under the house.
    inputs/site.json      the 2019 3-ft DTM and DSM cells in that frame (metres, z relative to the same zero): for each
                          cell the centre is origin + col*e_col + row*e_row (the state grid is turned by the grid convergence).
No address, coordinate, footprint id, owner or place name is written.
"""
import argparse, json, math, os, sys
import numpy as np
from PIL import Image


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lane", required=True, help="the rooftec-roof-measure skill folder")
    ap.add_argument("--roof", help="roof.json (default: lane/references/office-example/roof.json)")
    ap.add_argument("--cache", help="folder with dtm-*.tif / dsm-*.tif (default: the lane's office fixture)")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "inputs"))
    a = ap.parse_args()
    lane = os.path.abspath(a.lane)
    sys.path.insert(0, os.path.join(lane, "scripts"))
    from roofmeasure import mt_sources as ms
    roof_p = a.roof or os.path.join(lane, "references", "office-example", "roof.json")
    cache = a.cache or os.path.join(lane, "tests", "fixtures", "mt", "cache", "mt-83288", "raw")
    rj = json.load(open(roof_p))
    o = rj["origin"]
    fr = ms.LocalFrame(o["lon"], o["lat"])
    z0 = float(o["elevationM"])
    ps = ms.NATIVE_PS

    def tif(prefix):
        fs = [f for f in os.listdir(cache) if f.startswith(prefix + "-") and f.endswith(".tif")]
        if not fs:
            raise SystemExit("no %s-*.tif in %s" % (prefix, cache))
        name = max(fs, key=lambda f: int(f.rsplit("_", 1)[1].split("x")[0]) * int(f.rsplit("x", 1)[1].split(".")[0]))     # the largest block
        gx, gy, nxy = name[len(prefix) + 1:-4].split("_")[0], name[len(prefix) + 1:-4].split("_")[1], name[len(prefix) + 1:-4].split("_")[2]
        nx, ny = (int(v) for v in nxy.split("x"))
        arr = np.array(Image.open(os.path.join(cache, name)), dtype=np.float32)
        arr = np.where(np.abs(arr) > 1e6, np.nan, arr)
        assert arr.shape == (ny, nx), (arr.shape, nx, ny)
        return arr, int(gx) * ps, int(gy) * ps + ny * ps, nx, ny    # array, x_left, y_top (grid coordinates)

    dtm, x0, ytop, nx, ny = tif("dtm")
    dsm, x0b, ytopb, nxb, nyb = tif("dsm")
    assert (x0, ytop, nx, ny) == (x0b, ytopb, nxb, nyb)
    gx = x0 + (np.array([0, 1]) + 0.5) * ps
    gy = ytop - (np.array([0, 1]) + 0.5) * ps
    c00 = fr.from_grid(gx[0], gy[0]); c10 = fr.from_grid(gx[0], gy[1]); c01 = fr.from_grid(gx[1], gy[0])
    origin = [float(c00[0]), float(c00[1])]
    e_col = [float(c01[0] - c00[0]), float(c01[1] - c00[1])]
    e_row = [float(c10[0] - c00[0]), float(c10[1] - c00[1])]

    def rel(arr):
        return [[None if np.isnan(v) else round(float(v - z0), 3) for v in row] for row in arr]

    site = {"schema": "house-body-site/1",
            "about": "2019 state 3-ft lidar bare-earth (dtm) and surface (dsm) cells, metres relative to the lidar ground under the house; "
                     "cell (row, col) centre = origin + col*e_col + row*e_row in the roof.json local frame (x east, y north).",
            "source": "State lidar 2019 (3-ft rasters), flight 2019-04 to 2019-06, leaf-off/leaf-on mixed",
            "cell_m": ps, "origin_xy": origin, "e_col": e_col, "e_row": e_row, "nx": nx, "ny": ny,
            "dtm": rel(dtm), "dsm": rel(dsm),
            "sigma_dtm_m": 0.10, "sigma_dtm_note": "state QL1 vertical accuracy is about 0.10 m RMSE on open ground (a spec value, not measured here)"}
    planes = []
    for p in rj["planes"]:
        planes.append({"id": p["id"], "polygon": p["polygon"], "pitch_deg": p["pitchDeg"], "pitch_in12": p["pitchIn12"],
                       "azimuth_deg": p["azimuthDeg"], "tag": (p.get("givenTag") or {}).get("role")})
    edges = [{"id": e["id"], "type": e["type"], "a": e["a"], "b": e["b"], "planes": e["planes"]} for e in rj["edges"]]
    xs = [pt[0] for p in planes for pt in p["polygon"]]
    ys = [pt[1] for p in planes for pt in p["polygon"]]
    gf = rj.get("givenFacts", {})
    roof_in = {"schema": "house-body-roof/1",
               "about": "Roof planes and edges from the measure lane (desk estimate), local frame x east, y north, z up, z = 0 at the lidar ground. "
                        "Replace with the refit roof.json by rerunning prep_inputs.py.",
               "source_tier": rj["measurement"]["tier"], "created_on": rj.get("createdOn"),
               "roof_z_sigma_m": 0.12,
               "roof_z_sigma_note": "the lane fitted the 3-ft surface with sigma 0.12 m per cell; plane fit rms is 0.04 m",
               "glb_recentre_xy": [round((min(xs) + max(xs)) / 2, 4), round((min(ys) + max(ys)) / 2, 4)],
               "glb_recentre_note": "roof.glb is centred on the plane-vertex bounding box, Y up, z = -north; body.glb uses the same shift",
               "overhang_m": rj.get("assumptions", {}).get("overhangM", {}).get("value", 0.3048),
               "planes": planes, "edges": edges,
               "owner_facts": {k: gf.get(k) for k in ("frontFacesDeg", "garageAttached", "garageGableFacesStreet", "garageRoofLowerThanHouse",
                                                         "garageTiesInWithValleys", "mainRidgeParallelToStreet", "chimneys", "chimneySizesFt",
                                                         "flues", "plumbingVents", "reroofYear")},
               "county_record": {"note": "county record, may be stale", "first_floor_ft2": 1288, "basement_ft2": 1288, "basement_finished_ft2": 1200,
                                 "garage_ft2": 528, "deck_ft2": 320, "porches_ft2": [25, 48], "fireplace_openings": 2,
                                 "year_built": rj["building"].get("yearBuilt"), "stories": rj["building"].get("stories")}}
    os.makedirs(a.out, exist_ok=True)
    for fn, nm, src in (("trace-consensus.json", "outline_consensus.json", "roof-history consensus of the City aerial epochs (2020, 2023, 2026), traced roof edge, plan view, local ground metres"),
                        ("trace-fused.json", "outline_fused.json", "fused aerial traces (inverse-variance mean of two traces), roof drip edge, plan view, local ground metres")):
        tf = os.path.join(os.path.dirname(roof_p), fn)
        if os.path.exists(tf):
            t = json.load(open(tf))
            json.dump({"schema": "house-body-outline/1", "label": "Draft", "polygon": t["outline"], "corner_sigma_m": t.get("cornerSigmaM"),
                       "vertex_names": t.get("vertexNames"), "source": src}, open(os.path.join(a.out, nm), "w"), indent=1)
    # chimney caps from the roof lane (Inferred positions of the cap tops): one masonry stack carrying the caps
    caps = [p for k in rj.get("penetrations", []) if k.get("kind") == "chimney" for p in k.get("positions", [])]
    if caps:
        json.dump({"schema": "house-body-chimneys/1", "label": "Inferred", "source": "roof-history lane positions of the chimney cap tops (reading 0.15 m, common shift about 0.57 m), via roof.json penetrations",
                   "caps": [{"name": p["name"], "xy": p["xyM"], "top_z": p.get("topHeightAboveGroundM"), "sigma_m": [p["positionSigmaM"]["reading"], p["positionSigmaM"]["commonShift"]]} for p in caps],
                   "stack_footprint_m": [0.8, 1.4], "stack_note": "roof-history: chimney footprint about 0.8 x 1.4 m; the two caps may be one stack with two flues (owner count 2)"},
                  open(os.path.join(a.out, "chimneys.json"), "w"), indent=1)
    json.dump(roof_in, open(os.path.join(a.out, "roof_in.json"), "w"), indent=1)
    json.dump(site, open(os.path.join(a.out, "site.json"), "w"), separators=(",", ":"))
    print("wrote", a.out, "cells", nx, "x", ny, "planes", len(planes))


if __name__ == "__main__":
    main()
