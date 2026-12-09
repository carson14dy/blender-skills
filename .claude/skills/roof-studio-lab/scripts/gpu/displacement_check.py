#!/usr/bin/env python3
"""displacement_check.py - displacement must not change the measured geometry: silhouette of the displaced roof vs the undisplaced one.

    python3 displacement_check.py MODEL.blend CHECK_SPEC.json OUTDIR [--device gpu|cpu]

Renders the N/E/S/W (and roof-contour) orthographic elevations of check_spec.json twice at the check resolution (80 px/m): all
geometry white emission on black, 1 sample, filter 0.01, once with the measured roof, once with the displaced shingle roof
(same material graph, emission instead of shading). Per view: the largest per-column difference of the top silhouette (px)
and the number of pixels that differ. Pass: every view <= 1 px. Writes OUTDIR/displacement_check.json.
The J2 check passes themselves always run on the UNDISPLACED mesh (check_passes.py never loads owner_look).
"""
import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402

import check_passes as CP  # noqa: E402
import owner_look as OL  # noqa: E402


def white_all():
    m = bpy.data.materials.new("white")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], out.inputs[0])
    for o in bpy.data.objects:
        if o.type == "MESH":
            if o.name.startswith("Ground"):
                o.hide_render = True
                continue
            o.data.materials.clear()
            o.data.materials.append(m)
            for p in o.data.polygons:
                p.material_index = 0


def render_mask(sc, cam, w, h, path):
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = w, h
    im = sc.render.image_settings
    im.media_type = "IMAGE"
    im.file_format, im.color_mode, im.color_depth = "PNG", "RGB", "8"
    sc.render.filepath = path
    sc.render.use_file_extension = False
    bpy.ops.render.render(write_still=True)
    return np.asarray(Image.open(path).convert("L")) > 127


def tops(mask):
    t = np.full(mask.shape[1], -1)
    for c in range(mask.shape[1]):
        r = np.nonzero(mask[:, c])[0]
        if len(r):
            t[c] = r[0]
    return t


def main(argv):
    blend, spec_p, out = argv[1:4]
    device = argv[argv.index("--device") + 1] if "--device" in argv else "gpu"
    os.makedirs(out, exist_ok=True)
    spec = json.load(open(spec_p))
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(blend))
    sc, desc = CP.setup_scene(spec, device, 1)
    white_all()
    cams = [c for c in spec["cameras"] if c["name"].startswith("elev_")]
    res = {"device": desc, "views": {}, "ok": True}
    plain = {}
    for c in cams:
        cam = CP.make_camera(c)
        plain[c["name"]] = render_mask(sc, cam, c["width"], c["height"], os.path.join(out, f"plain_{c['name']}.png"))
        bpy.data.objects.remove(cam, do_unlink=True)
    info = OL.apply_roof_displacement(bpy, sc, HERE, dicing_px=1.0, flat_white=True)
    for c in cams:
        cam = CP.make_camera(c)
        m = render_mask(sc, cam, c["width"], c["height"], os.path.join(out, f"displaced_{c['name']}.png"))
        a, b = tops(plain[c["name"]]), tops(m)
        both = (a >= 0) & (b >= 0)
        top_diff = int(np.abs(a[both] - b[both]).max()) if both.any() else 0
        n_over = int((np.abs(a[both] - b[both]) > 1).sum()) if both.any() else 0     # columns above the 1 px gate (isolated single columns = sampling noise, a run = real)
        xor = int((plain[c["name"]] ^ m).sum())
        # silhouette (any boundary): largest distance in px between the masks' boundaries (rows and columns)
        side = max(top_diff, 0)
        ok = top_diff <= 1
        res["views"][c["name"]] = {"top_silhouette_max_px": top_diff, "pixels_differing": xor, "ok": ok, "columns_over_1px": n_over, "columns": int(both.sum())}
        res["ok"] &= ok
        bpy.data.objects.remove(cam, do_unlink=True)
    res["displacement"] = {k: v for k, v in info.items() if k != "facets"}
    json.dump(res, open(os.path.join(out, "displacement_check.json"), "w"), indent=1)
    print("displacement_check:", "PASS" if res["ok"] else "FAIL", json.dumps({k: v["top_silhouette_max_px"] for k, v in res["views"].items()}))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
