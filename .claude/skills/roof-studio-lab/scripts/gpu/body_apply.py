#!/usr/bin/env python3
"""body_apply.py - after append_body.py (house-body lane, unmodified): make the HouseBody collection REPLACE the pipeline Walls.

    python3 body_apply.py model.blend [--detail-keep ridge]

Walls collection objects and the pipeline's Details (corner boards, fascia, foundation, gutter, soffit; ridge caps stay) are hidden from
render and viewport; they stay in the file (the roof, the roof edges and the camera table are untouched). Run with bpy.
"""
import argparse
import sys

import bpy

ap = argparse.ArgumentParser()
ap.add_argument("model")
ap.add_argument("--detail-keep", default="ridge")
a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
bpy.ops.wm.open_mainfile(filepath=a.model)
if "HouseBody" not in bpy.data.collections:
    print("body_apply: no HouseBody collection", file=sys.stderr)
    sys.exit(2)
n = 0
for cn in ("Walls", "Details"):
    col = bpy.data.collections.get(cn)
    if col is None:
        continue
    for o in col.objects:
        if cn == "Details" and o.name.startswith(a.detail_keep):
            continue
        o.hide_render = True
        o.hide_viewport = True
        n += 1
print("body_apply: hid", n, "pipeline objects (Walls, Details except", a.detail_keep + ")")
bpy.ops.wm.save_as_mainfile(filepath=a.model, compress=False, relative_remap=False)
