#!/usr/bin/env python3
"""detail_crops.py - close-ups of the displaced shingle roof near an eave and near a valley (owner: see the finer detail).

    python3 detail_crops.py MODEL.blend FACETS.json OUTDIR [--device gpu]      (rtx6000/1 profile, OptiX only, true displacement)

Writes OUTDIR/crop_eave.png and crop_valley.png (3840x2160 at the rtx6000/1 profile, the camera 1.3 m from the roof edge), the manifest owner_manifest_crops.json (settings read back, GPU memory peak) and crops.json (where the cameras are).
"""
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import owner_look as OL  # noqa: E402


def main(argv):
    blend, facets_p, out = argv[1:4]
    os.makedirs(out, exist_ok=True)
    fac = json.load(open(facets_p))
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(blend))
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    OL.apply_owner_settings(bpy, sc)
    if os.environ.get("RTX6000_ALLOW_CPU") == "1" and os.environ.get("CROP_SAMPLES"):        # CPU rehearsal only (the box never sets RTX6000_ALLOW_CPU)
        sc.cycles.device, sc.cycles.samples, sc.cycles.adaptive_threshold = "CPU", int(os.environ["CROP_SAMPLES"]), 0.0
        sc.cycles.use_denoising = False
        sc.render.resolution_x, sc.render.resolution_y = int(os.environ.get("CROP_W", "1600")), int(os.environ.get("CROP_H", "900"))
    info = OL.apply_roof_displacement(bpy, sc, HERE, dicing_px=1.0)
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.62, 0.72, 0.86, 1.0)
    bg.inputs[1].default_value = 0.65
    sd = bpy.data.lights.new("sun", "SUN")
    sd.energy = 3.5
    sd.angle = math.radians(1.5)
    so = bpy.data.objects.new("sun", sd)
    sc.collection.objects.link(so)
    so.rotation_euler = (math.radians(45), 0, math.radians(215))
    sc.render.use_file_extension = False            # the profile's 3840x2160 / 16-bit RGBA PNG stays as apply_owner_settings set it
    centres = {f["id"]: Vector(f["centre"]) for f in fac["facets"]}
    edges = fac["edges"]

    def pick(kinds):
        for k in kinds:
            es = [e for e in edges if e["kind"] == k]
            if es:
                return max(es, key=lambda e: e["length_m"])
        return None
    vram = OL.Vram()
    man = {"schema": "owner_manifest/1", "required": OL.OWNER, "displacement": {k: v for k, v in info.items() if k != "facets"}, "images": [],
           "static": OL.readback(bpy, sc), "profile": OL.RR.PROFILE_ID}
    where = {}
    for name, kinds, away in (("eave", ("eave",), True), ("valley", ("valley", "hip", "ridge"), False)):
        e = pick(kinds)
        if e is None:
            continue
        a, b = Vector(e["a"]), Vector(e["b"])
        t = (a + b) / 2
        d = (b - a).normalized()
        perp = Vector((-d.y, d.x, 0)).normalized()
        c0 = centres[e["facets"][0]]
        if (perp.dot(c0 - t) > 0) == away:      # eave: look from outside the roof; valley: from the roof side
            perp = -perp
        cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
        sc.collection.objects.link(cam)
        cam.data.lens = 35
        if name == "valley":
            # the first valley crop looked along the valley from 1.3 m beside it at a grazing angle, where the courses of a steep plane are foreshortened
            # to long diagonal bands and the tab slots read as floating dashes. Look at the valley from above, along the mean of the two planes' normals
            # (both planes seen at <= ~30 degrees off face-on), image up = up the valley. The pattern itself was verified per plane (UV frame check).
            nrm = Vector((0, 0, 0))
            normals = {f["id"]: Vector(f["normal"]) for f in fac["facets"]}
            for fid_ in e["facets"]:
                nrm += normals[fid_]
            nrm = nrm.normalized() if nrm.length > 1e-6 else Vector((0, 0, 1))
            up_dir = (d - nrm * d.dot(nrm)).normalized()
            if up_dir.z < 0:
                up_dir = -up_dir
            back = nrm
            right = up_dir.cross(back).normalized()
            from mathutils import Matrix
            cam.matrix_world = Matrix(((right.x, up_dir.x, back.x, 0), (right.y, up_dir.y, back.y, 0), (right.z, up_dir.z, back.z, 0), (0, 0, 0, 1)))
            cam.location = t + nrm * 1.7
        else:
            cam.location = t + perp * 1.3 + Vector((0, 0, 0.9))
            cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.camera = cam
        sc.render.filepath = os.path.join(out, f"crop_{name}.png")
        vram.reset()
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        rb = OL.readback(bpy, sc)
        man["images"].append({"image": f"crop_{name}.png", "seconds": round(time.time() - t0, 2), "gpu_memory_peak_mb": vram.peak(), "tier": "beauty", **rb})
        where[name] = {"edge_kind": e["kind"], "edge_length_m": e["length_m"], "target": list(t), "camera": list(cam.location)}
    json.dump(man, open(os.path.join(out, "owner_manifest_crops.json"), "w"), indent=1, default=float)
    json.dump(where, open(os.path.join(out, "crops.json"), "w"), indent=1)
    print("detail_crops: wrote", ", ".join(where))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
