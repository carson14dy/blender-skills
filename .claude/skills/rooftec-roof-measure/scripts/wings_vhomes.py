#!/usr/bin/env python3
"""Score the wing-model lines on Blender-Suite virtual homes (seeded houses with an exact answer key).

    python3 scripts/wings_vhomes.py --vhomes ../pmp/virtual-homes --seeds 1-12 [--json out.json]

The answer key and the roof surface come from the generator's geometry (``vhomes.spec`` -> ``vhomes.geometry`` ->
``vhomes.answer_key``): no rendering, no bpy. Each house is sampled like 3DEP lidar (6 points per m2, 5 cm noise) and like
a 3-ft DSM (cell means, 8 cm noise, cells 0.6 m inside the roof outline); ``wings.fit_roof`` fits it with the roof outline
as the outline (the city footprint is the roof edge) and every line is compared with the key (3% or 2 ft).
The generator needs ``propmodel``; the vendored copy under ``roofmeasure/_propmodel`` is aliased to it.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from roofmeasure import wings as W  # noqa: E402
from roofmeasure._propmodel import roofgeom as R  # noqa: E402
import roofmeasure._propmodel as _pkg  # noqa: E402

sys.modules.setdefault("propmodel", _pkg)
sys.modules.setdefault("propmodel.roofgeom", R)

FT = 0.3048
KINDS = ("ridge", "hip", "valley", "eave", "rake")


def seeds(spec):
    out = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def sample(wings, mode, seed):
    import shapely
    rng = np.random.default_rng(seed)
    ws = [R.Wing.from_dict(w) for w in wings]
    model = R.build(ws)
    out = model.roof_outline()
    b = out.bounds
    if mode == "lidar":
        n = int(out.area * 6)
        xy = np.column_stack([rng.uniform(b[0], b[2], 2 * n), rng.uniform(b[1], b[3], 2 * n)])
        z = model.surface_z(xy)
        ok = np.isfinite(z)
        xy, z = xy[ok][:n], z[ok][:n]
        return np.column_stack([xy, z + rng.normal(0, 0.05, len(z))]), out
    cell = 0.9144
    off = rng.uniform(0, cell, 2)
    xs = np.arange(b[0] - cell + off[0], b[2] + cell, cell) + cell / 2
    ys = np.arange(b[1] - cell + off[1], b[3] + cell, cell) + cell / 2
    X, Y = np.meshgrid(xs, ys)
    xy = np.column_stack([X.ravel(), Y.ravel()])
    xy = xy[shapely.contains_xy(out.buffer(-0.6), xy[:, 0], xy[:, 1])]
    z = W._surface_cells(ws, xy, cell, n=5)
    ok = np.isfinite(z)
    return np.column_stack([xy[ok], z[ok] + rng.normal(0, 0.08, ok.sum())]), out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--vhomes", required=True, help="path to the virtual-homes folder (Blender-Suite)")
    ap.add_argument("--seeds", default="1-8")
    ap.add_argument("--modes", default="lidar,dsm")
    ap.add_argument("--json")
    a = ap.parse_args()
    sys.path.insert(0, os.path.abspath(a.vhomes))
    from vhomes import answer_key, geometry, spec as S
    rows = []
    for seed in seeds(a.seeds):
        sp = S.make_spec(seed)
        key = answer_key.compute(geometry.build_house(sp))
        truth = {k: 0.0 for k in KINDS}
        for ln in key["lines"]:
            if ln["kind"] in truth:
                truth[ln["kind"]] += ln["length_ft"]
        for mode in a.modes.split(","):
            P, out = sample(sp["wings"], mode, seed)
            res = W.fit_roof(P, out, mode=mode, mc=20)
            row = {"seed": seed, "mode": mode, "wings": [w["type"] for w in sp["wings"]], "pitch": round(12 * sp["wings"][0]["pitch"], 1),
                   "usable": res.usable, "reason": res.reason or None, "areaFt2Truth": float(key["totals"]["roof_area_ft2"])}
            if res.lines:
                row["areaPct"] = round(100 * (res.area_m2 / FT ** 2 / row["areaFt2Truth"] - 1), 2)
                row["lines"] = {k: {"truthFt": round(truth[k], 1), "wingsFt": res.lines[k]["lengthFt"], "sigmaFt": res.lines[k]["sigmaFt"],
                                    "ok": abs(res.lines[k]["lengthFt"] - truth[k]) <= max(2.0, 0.03 * truth[k])} for k in KINDS}
            rows.append(row)
            print("seed %2d %-5s %s | %s" % (seed, mode, "G3 ok" if res.usable else "NOT USED",
                  " ".join("%s %.1f/%.1f%s" % (k, v["wingsFt"], v["truthFt"], "" if v["ok"] else "!") for k, v in row.get("lines", {}).items())), flush=True)
    n = [(r["mode"], k, v["ok"]) for r in rows for k, v in r.get("lines", {}).items()]
    for mode in sorted({m for m, _, _ in n}):
        sel = [ok for m, _, ok in n if m == mode]
        print("%s: %d of %d lines within 3%% or 2 ft" % (mode, sum(sel), len(sel)))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
