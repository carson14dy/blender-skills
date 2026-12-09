#!/usr/bin/env python3
"""render_demo_owner.py - Blender-Suite's render_demo.py, unmodified, run with the owner's mandatory render settings and the
true-displacement shingle roof. gpu_job.sh calls it through its RENDER_DEMO variable with render_demo.py's own arguments.

    RENDER_DEMO_ORIG=<Blender-Suite>/property-model-pipeline/scripts/blender/render_demo.py python3 render_demo_owner.py BLEND OUTDIR --job JOB ...

What is added (nothing in render_demo.py is edited; its functions are wrapped):
  * the owner's rtx6000/1 profile (render_rtx6000.py, unedited), beauty tier: every set at 3840x2160 and 1024 samples, adaptive threshold 0.01,
    OIDN on the GPU, AgX Medium High Contrast, 16-bit RGBA PNG, viewport preview 128 + denoise. It is applied in setup_device, i.e. AFTER
    render_demo's setup_look, which would otherwise leave 8-bit RGB PNG;
  * OptiX only: the stage fails (exit 4) when there is no OptiX GPU; every CPU device use=False;
  * the roof is replaced, in memory and for the render only, by the displaced shingle copy (OWNER_DISPLACEMENT=0 turns it off);
  * OUTDIR/owner_manifest_<set>.json: the full profile readback for EVERY image (render_rtx6000.readback + time + GPU memory peak in MB from
    nvidia-smi), the displacement info and the sha256 of render_demo.py. owner_check.py asserts render_rtx6000.verify() on each image.
"""
import atexit
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ORIG = os.environ.get("RENDER_DEMO_ORIG")
if not ORIG or not os.path.exists(ORIG):
    sys.exit("render_demo_owner: set RENDER_DEMO_ORIG to Blender-Suite's scripts/blender/render_demo.py")
sys.path.insert(0, os.path.dirname(ORIG))

import render_demo as RDM  # noqa: E402  (Blender-Suite's, unmodified)
import owner_look as OL  # noqa: E402

MANIFEST = {"schema": "owner_manifest/2", "profile": OL.RR.PROFILE_ID, "render_demo_sha256": hashlib.sha256(open(ORIG, "rb").read()).hexdigest(),
            "required": OL.OWNER, "displacement": None, "images": [], "argv": sys.argv[1:], "note": {
                "profile": "render_rtx6000.py rtx6000/1, beauty tier, unedited", "check_passes": "J2 flat-colour passes and the J4 synthetic sensor are measurement checks, not beauty renders: the profile does not apply"}}
OUT = {"dir": None, "name": "owner_manifest.json"}


def write_manifest():
    if OUT["dir"] and (MANIFEST["images"] or not os.path.exists(os.path.join(OUT["dir"], OUT["name"]))):   # a resumed run that skipped every frame keeps the earlier manifest
        tmp = os.path.join(OUT["dir"], OUT["name"] + ".tmp")
        with open(tmp, "w") as f:
            json.dump(MANIFEST, f, indent=1, default=float)
        os.replace(tmp, os.path.join(OUT["dir"], OUT["name"]))


atexit.register(write_manifest)

_apply_overrides = RDM.apply_overrides


def apply_overrides(job, a):
    job = _apply_overrides(job, a)
    # rtx6000/1 beauty tier: stills, turntable (and the crops) at 3840x2160 and 1024 samples (2048 with RTX6000_HEAVY=1); an explicit
    # --samples (a rehearsal) is kept
    n = a.samples or (2048 if os.environ.get("RTX6000_HEAVY") == "1" else OL.OWNER["samples_min"])
    for k in ("stills", "turntable"):
        job.setdefault(k, {})["samples"] = n
        job[k]["size"] = list(OL.OWNER["resolution"])
    job.setdefault("train", {})["samples"] = n
    return job


_open_scene = RDM.open_scene


def open_scene(bpy, blend):
    sc, terrain = _open_scene(bpy, blend)
    if os.environ.get("OWNER_DISPLACEMENT", "1") == "1":
        dpx = float(os.environ.get("OWNER_DICING_PX", "1.0"))
        MANIFEST["displacement"] = OL.apply_roof_displacement(bpy, sc, HERE, dicing_px=dpx)
        print("render_demo_owner: roof displacement:", json.dumps({k: v for k, v in MANIFEST["displacement"].items() if k != "facets"})[:400], flush=True)
    else:
        MANIFEST["displacement"] = {"displacement": "off (OWNER_DISPLACEMENT=0)"}
    return sc, terrain


def setup_device(bpy, sc, device):
    if device != "gpu" and os.environ.get("RTX6000_ALLOW_CPU") != "1":
        raise SystemExit("render_demo_owner: the owner's profile is OptiX GPU only (--device gpu)")
    kind = OL.apply_owner_settings(bpy, sc)        # AFTER setup_look (PNG 8-bit RGB / its AgX look): the profile has the last word
    names = sorted({d.name for d in bpy.context.preferences.addons["cycles"].preferences.devices if d.type == kind}) if kind else ["CPU (rehearsal)"]
    return f"GPU {kind}: " + ", ".join(names) if kind else "CPU (RTX6000_ALLOW_CPU rehearsal)"


_render_sets = RDM.render_sets


def render_sets(bpy, sc, plan, paths, a, out, timings, device_desc):
    OUT["dir"] = out
    OUT["name"] = "owner_manifest_" + "-".join(a.only) + ".json"        # one manifest per render_demo process (stills, turntable)
    vram = OL.Vram()
    state = {"t": 0.0}
    MANIFEST["static"] = OL.readback(bpy, sc)

    def pre(scene, *_):
        state["t"] = time.time()
        vram.reset()

    def post(scene, *_):
        rb = OL.readback(bpy, scene)
        MANIFEST["images"].append({"image": os.path.basename(scene.render.filepath).replace(".part.png", ".png"), "seconds": round(time.time() - state["t"], 2),
                                   "gpu_memory_peak_mb": vram.peak(), "tier": "beauty", **rb})
        if len(MANIFEST["images"]) % 10 == 0:
            write_manifest()
    bpy.app.handlers.render_pre.append(pre)
    bpy.app.handlers.render_post.append(post)
    try:
        return _render_sets(bpy, sc, plan, paths, a, out, timings, device_desc)
    finally:
        write_manifest()


_scene_bboxes = RDM.scene_bboxes


def scene_bboxes(bpy):
    """render_demo takes the walls bbox from the Walls collection's NON-hidden meshes. With the house body the pipeline Walls are hidden
    (the body replaces them), so the walls bbox is the body's own wall_* objects (same frame, same height reference)."""
    wb, rb, cb = _scene_bboxes(bpy)
    col = bpy.data.collections.get("HouseBody")
    if col is not None and wb is None:
        ws = [o for o in col.all_objects if o.type == "MESH" and not o.hide_render and o.name.startswith("wall_")]
        wb = RDM.world_bbox(ws) if ws else None
        MANIFEST["walls_bbox_source"] = "HouseBody wall_* objects (%d)" % len(ws)
    return wb, rb, cb


_make_ground_fn = RDM.make_ground_fn


def make_ground_fn(bpy, terrain, fallback_z):
    """render_demo's ground function returns the terrain minimum for any xy outside the terrain tile, which puts an eye-height camera that
    sits beyond the tile (the street hero is ~8 m outside a 60 m tile) UNDER the terrain's rim. Clamp xy to the tile (0.5 m inside), so
    the eye is 1.7 m above the nearest tile-edge ground."""
    fn, zmin = _make_ground_fn(bpy, terrain, fallback_z)
    box = RDM.world_bbox([o for o in terrain if o.data.vertices]) if terrain else None
    if not box:
        return fn, zmin
    lo, hi = box
    MANIFEST["ground_fn"] = "terrain, xy clamped to the tile (%.1f..%.1f, %.1f..%.1f)" % (lo[0], hi[0], lo[1], hi[1])
    return (lambda x, y: fn(min(max(x, lo[0] + 0.5), hi[0] - 0.5), min(max(y, lo[1] + 0.5), hi[1] - 0.5))), zmin


RDM.make_ground_fn = make_ground_fn
RDM.scene_bboxes = scene_bboxes
RDM.apply_overrides = apply_overrides
RDM.open_scene = open_scene
RDM.setup_device = setup_device
RDM.render_sets = render_sets

if __name__ == "__main__":
    sys.exit(RDM.main(sys.argv[1:]))
