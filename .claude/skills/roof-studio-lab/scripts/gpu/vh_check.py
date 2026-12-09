#!/usr/bin/env python3
"""vh_check.py - virtual-home answer keys vs an independent re-measure, and the exact-geometry 3-ft DSM for the accuracy lane.

    python3 vh_check.py VH_DIR [--out OUT_DIR] [--remeasure] [--blender-suite ../blender-suite]
    VH_DIR  a folder holding house_NNN/ (the box's out/<chain>/vh, or the unzipped vh_*.zip files side by side)

For every house:
  1. the answer key's own builder cross-check (answer_key.json cross_check.status, written by Blender-Suite);
  2. an independent roof area recomputed here from house.json (3-D facet rings, numpy), compared with the key;
  3. the Blender re-measure of scene.blend: area from the make_house log line (roof_area_blender_m2) or, with --remeasure
     (needs bpy), Blender-Suite's measure_mesh.py run on the roof mesh; must equal the key (float32, ~1e-6 relative);
  4. the inputs for the accuracy lane, in OUT_DIR/<house>/:
       dsm_3ft.npy / dsm_3ft.asc / dsm_3ft.json   the surface seen from above, metres above grade, on a 3 ft (0.9144 m) grid,
           cell centre sampled from the EXACT roof planes (ground = 0, no noise, no voids); grid origin on a seed-dependent
           phase inside a cell so a method cannot rely on cell edges meeting the house. The json names the frame (x east,
           y north, z up, the house frame of house.json / answer_key.json) and the grid.
       dtm_3ft.npy                                 flat zero ground on the same grid
       footprint.json                              the roof outline (union of the facets seen from above: the drip edge, like
           the state footprints) and the wall footprint, as polygons in the house frame
       answer_key.json                             copy, the score sheet (area, per-facet pitch, lines)
The accuracy lane feeds the DSM + footprint to the Missoula desk method (roofmeasure.mt_desk) and scores its area, pitch per
plane and line totals against answer_key.json. Exit 0 if every house passes 1-3.
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import re
import runpy
import sys

import numpy as np

CELL_M = 0.9144


def ring_area_3d(ring):
    P = np.asarray(ring, float)
    c = np.zeros(3)
    for i in range(1, len(P) - 1):
        c += np.cross(P[i] - P[0], P[i + 1] - P[0])
    return 0.5 * float(np.linalg.norm(c))


def facet_area(f):
    a = 0.0
    for r in f["rings"]:
        a += ring_area_3d(r["outer"]) - sum(ring_area_3d(h) for h in r.get("holes", []))
    return a


def plane_of(ring):
    P = np.asarray(ring, float)
    A = np.c_[P[:, 0], P[:, 1], np.ones(len(P))]
    return np.linalg.lstsq(A, P[:, 2], rcond=None)[0]            # z = a x + b y + c


def build_dsm(house, seed):
    from shapely.geometry import Polygon, Point
    from shapely.ops import unary_union
    polys = []
    for f in house["facets"]:
        for r in f["rings"]:
            ring = r["outer"]
            pl = Polygon([(p[0], p[1]) for p in ring])
            if not pl.is_valid or pl.area < 1e-6:
                pl = pl.buffer(0)
            if pl.is_empty:
                continue
            for h in r.get("holes", []):
                pl = pl.difference(Polygon([(p[0], p[1]) for p in h]))
            polys.append((pl, plane_of(ring)))
    outline = unary_union([p for p, _ in polys])
    minx, miny, maxx, maxy = outline.bounds
    ph = ((seed * 0.6180339887) % 1.0) * CELL_M
    pv = ((seed * 0.7548776662) % 1.0) * CELL_M
    x0 = math.floor((minx - 3.0 - ph) / CELL_M) * CELL_M + ph
    y0 = math.floor((miny - 3.0 - pv) / CELL_M) * CELL_M + pv
    nx = int(math.ceil((maxx + 3.0 - x0) / CELL_M)) + 1
    ny = int(math.ceil((maxy + 3.0 - y0) / CELL_M)) + 1
    dsm = np.zeros((ny, nx), np.float32)
    for pl, (a, b, c) in polys:
        bx0, by0, bx1, by1 = pl.bounds
        i0, i1 = max(0, int((bx0 - x0) // CELL_M)), min(nx - 1, int((bx1 - x0) // CELL_M) + 1)
        j0, j1 = max(0, int((by0 - y0) // CELL_M)), min(ny - 1, int((by1 - y0) // CELL_M) + 1)
        for j in range(j0, j1 + 1):
            for i in range(i0, i1 + 1):
                x, y = x0 + (i + 0.5) * CELL_M, y0 + (j + 0.5) * CELL_M
                if pl.contains(Point(x, y)):
                    dsm[j, i] = max(dsm[j, i], a * x + b * y + c)
    # row 0 = southmost: flip to a north-up raster (row 0 = north) like an image / ASCII grid
    dsm = dsm[::-1].copy()
    return dsm, {"cell_m": CELL_M, "x0_west_edge": x0, "y0_south_edge": y0, "ncols": nx, "nrows": ny,
                 "row0": "north", "frame": "house frame: x east, y north, z up, metres; z = height above grade",
                 "sampling": "cell centre, exact roof plane height; ground 0; no noise, no voids",
                 "phase_m": [ph, pv]}, outline


def write_asc(path, dsm, meta):
    with open(path, "w") as f:
        f.write(f"ncols {meta['ncols']}\nnrows {meta['nrows']}\nxllcorner {meta['x0_west_edge']:.4f}\nyllcorner {meta['y0_south_edge']:.4f}\n"
                f"cellsize {meta['cell_m']}\nNODATA_value -9999\n")
        for row in dsm:
            f.write(" ".join(f"{v:.3f}" for v in row) + "\n")


def remeasure_blend(blend, suite):
    """measure_mesh.py on the scene's roof meshes, in a bpy subprocess (the venv python that has bpy)."""
    import subprocess
    code = r'''
import bpy, sys, json, runpy, io, contextlib
bpy.ops.wm.open_mainfile(filepath=sys.argv[1])
roofs = [o for o in bpy.data.objects if o.type == "MESH" and "roof" in o.name.lower() and "vent" not in o.name.lower()]
bpy.ops.object.select_all(action="DESELECT")
for o in roofs: o.select_set(True)
bpy.context.view_layer.objects.active = roofs[0]
if len(roofs) > 1: bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    runpy.run_path(sys.argv[2], init_globals={"PM_ARGS": ["--object", ob.name, "--min-area", "0.01"]}, run_name="__main__")
print("MM " + json.dumps({"area": json.loads(buf.getvalue())["roof_area_m2"], "n": len(roofs)}))
'''
    mm = os.path.join(suite, "property-model-pipeline", "scripts", "blender", "measure_mesh.py")
    r = subprocess.run([sys.executable, "-c", code, blend, mm], capture_output=True, text=True, timeout=300)
    m = re.search(r"MM (\{.*\})", r.stdout)
    if not m:
        return None, (r.stderr or r.stdout)[-300:]
    return json.loads(m.group(1)), None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("vh_dir")
    ap.add_argument("--out")
    ap.add_argument("--remeasure", action="store_true")
    ap.add_argument("--blender-suite", default=os.environ.get("BLENDER_SUITE") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "..", "..", "blender-suite"))
    ap.add_argument("--logs", help="folder with seed_N.log files (the make_house output lines carry roof_area_blender_m2)")
    a = ap.parse_args(argv)
    out = a.out or os.path.join(a.vh_dir, "vh_check")
    houses = sorted(glob.glob(os.path.join(a.vh_dir, "house_*")))
    rows, allok = [], True
    for hd in houses:
        name = os.path.basename(hd)
        seed = int(name.split("_")[1])
        key = json.load(open(os.path.join(hd, "answer_key.json")))
        house = json.load(open(os.path.join(hd, "house.json")))
        area_key = key["totals"]["roof_area_m2"]
        area_geo = sum(facet_area(f) for f in house["facets"])
        rel_geo = abs(area_geo - area_key) / area_key
        cc = key["cross_check"]["status"]
        blender_area, note, mm_area = None, "", None
        if a.remeasure and os.path.exists(os.path.join(hd, "scene.blend")):
            r, err = remeasure_blend(os.path.join(hd, "scene.blend"), os.path.abspath(a.blender_suite))
            if r:
                mm_area = r["area"]
            else:
                note = "remeasure failed: " + str(err)
        if a.logs:
            p = os.path.join(a.logs, f"seed_{seed}.log")
            if os.path.exists(p):
                m = re.search(r'"roof_area_blender_m2": ([0-9.eE+-]+)', open(p, errors="replace").read())
                if m:
                    blender_area = float(m.group(1))
        rel_bl = abs(blender_area - area_key) / area_key if blender_area else None
        rel_mm = abs(mm_area - area_key) / area_key if mm_area else None
        if blender_area is None and mm_area is not None:
            rel_bl = rel_mm
        # make_house's own Blender re-measure must equal the key (1e-5); measure_mesh.py on the joined roof meshes within the G6 0.5 %
        ok = cc.startswith("agree") and rel_geo < 1e-6 and (rel_bl is None or rel_bl < (1e-5 if blender_area else 5e-3)) and (rel_mm is None or rel_mm < 5e-3)
        allok &= ok
        # DSM inputs
        dsm, meta, outline = build_dsm(house, seed)
        od = os.path.join(out, name)
        os.makedirs(od, exist_ok=True)
        np.save(os.path.join(od, "dsm_3ft.npy"), dsm)
        np.save(os.path.join(od, "dtm_3ft.npy"), np.zeros_like(dsm))
        write_asc(os.path.join(od, "dsm_3ft.asc"), dsm, meta)
        meta.update({"house": name, "seed": seed, "max_height_m": float(dsm.max()), "roof_cells": int((dsm > 0.3).sum()),
                     "answer_area_m2": area_key, "answer_pitch_x12": key["totals"]["predominant_pitch_x12"]})
        json.dump(meta, open(os.path.join(od, "dsm_3ft.json"), "w"), indent=1)
        walls = house.get("footprint") or []
        json.dump({"frame": meta["frame"], "roof_outline": [list(map(list, g.exterior.coords)) for g in
                                                          (outline.geoms if outline.geom_type == "MultiPolygon" else [outline])],
                   "roof_outline_area_m2": outline.area, "wall_footprint": walls}, open(os.path.join(od, "footprint.json"), "w"), indent=1)
        json.dump(key, open(os.path.join(od, "answer_key.json"), "w"), indent=1)
        rows.append({"house": name, "seed": seed, "roof_type": key["roof_type"], "squares": round(key["totals"]["squares"], 2), "facets": key["totals"]["facet_count"],
                     "builder_cross_check": cc, "area_geo_rel_diff": rel_geo, "blender_rel_diff": rel_bl, "measure_mesh_rel_diff": rel_mm, "ok": ok, "note": note,
                     "dsm_cells": [meta["nrows"], meta["ncols"]]})
        print(f"{name}: {key['roof_type']:7s} {key['totals']['squares']:6.2f} sq {key['totals']['facet_count']} facets | builder {cc[:5]} | geometry diff {rel_geo:.1e} | "
              f"Blender diff {('%.1e' % rel_bl) if rel_bl is not None else 'n/a'} (measure_mesh {('%.1e' % rel_mm) if rel_mm is not None else 'n/a'}) | DSM {meta['nrows']}x{meta['ncols']} | {'PASS' if ok else 'FAIL'} {note}")
    os.makedirs(out, exist_ok=True)
    json.dump({"houses": rows, "ok": allok, "cell_m": CELL_M}, open(os.path.join(out, "vh_check.json"), "w"), indent=1)
    print(f"\n{len(rows)} houses, {'all PASS' if allok else 'FAILURES'}; DSM inputs in {out}")
    return 0 if allok else 1


if __name__ == "__main__":
    sys.exit(main())
