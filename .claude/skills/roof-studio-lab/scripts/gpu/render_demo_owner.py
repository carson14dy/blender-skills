#!/usr/bin/env python3
"""render_demo_owner.py - Blender-Suite's render_demo.py, unmodified, run with the owner's mandatory render settings and the
true-displacement shingle roof. gpu_job.sh calls it through its RENDER_DEMO variable with render_demo.py's own arguments.

    RENDER_DEMO_ORIG=<Blender-Suite>/property-model-pipeline/scripts/blender/render_demo.py python3 render_demo_owner.py BLEND OUTDIR --job JOB ...

What is added (nothing in render_demo.py is edited; its functions are wrapped):
  * every set renders at 128 samples (the job's own samples are overridden), adaptive threshold 0.1, viewport preview 128 + preview denoise;
  * GPU ONLY (owner_look.apply_owner_settings): the stage fails (exit 4) when no GPU device is active; CPU devices use=False;
  * the roof is replaced, in memory and for the render only, by the displaced shingle copy (OWNER_DISPLACEMENT=0 turns it off);
  * OUTDIR/owner_manifest.json: the settings read back at render time for EVERY image (samples, threshold, preview, device list,
    CPU devices active, denoise, dicing, time, GPU memory peak in MB from nvidia-smi), the displacement info and the sha256 of
    render_demo.py. owner_check.py asserts the manifest.
Final-render denoising is not on the owner's list: it stays as render_demo.py sets it (on; the manifest names the denoiser).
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

MANIFEST = {"schema": "owner_manifest/1", "render_demo_sha256": hashlib.sha256(open(ORIG, "rb").read()).hexdigest(),
            "required": OL.OWNER, "displacement": None, "images": [], "argv": sys.argv[1:], "note": {
                "final_denoise": "kept as render_demo.py sets it", "check_passes": "J2 flat-colour passes are measurement checks, not beauty renders: the owner list does not apply"}}
OUT = {"dir": None, "name": "owner_manifest.json"}


def write_manifest():
    if OUT["dir"]:
        tmp = os.path.join(OUT["dir"], OUT["name"] + ".tmp")
        with open(tmp, "w") as f:
            json.dump(MANIFEST, f, indent=1, default=float)
        os.replace(tmp, os.path.join(OUT["dir"], OUT["name"]))


atexit.register(write_manifest)

_apply_overrides = RDM.apply_overrides


def apply_overrides(job, a):
    job = _apply_overrides(job, a)
    for k in ("stills", "turntable", "train"):
        job.setdefault(k, {})["samples"] = OL.OWNER["samples"]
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
    if device != "gpu" and os.environ.get("OWNER_ALLOW_CPU") != "1":
        raise SystemExit("render_demo_owner: the owner's settings are GPU only (--device gpu)")
    kind = OL.apply_owner_settings(bpy, sc)
    names = sorted({d.name for d in bpy.context.preferences.addons["cycles"].preferences.devices if d.type == kind}) if kind else ["CPU (rehearsal)"]
    return f"GPU {kind}: " + ", ".join(names) if kind else "CPU (OWNER_ALLOW_CPU rehearsal)"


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
                                   "gpu_memory_peak_mb": vram.peak(), "size": rb["resolution"], **{k: rb[k] for k in (
                                       "engine", "samples", "use_adaptive_sampling", "adaptive_threshold", "preview_samples", "use_preview_denoising", "device",
                                       "compute_device_type", "cpu_devices_active", "gpu_devices_active", "final_denoise", "dicing_rate", "view_transform")}})
        if len(MANIFEST["images"]) % 10 == 0:
            write_manifest()
    bpy.app.handlers.render_pre.append(pre)
    bpy.app.handlers.render_post.append(post)
    try:
        return _render_sets(bpy, sc, plan, paths, a, out, timings, device_desc)
    finally:
        write_manifest()


RDM.apply_overrides = apply_overrides
RDM.open_scene = open_scene
RDM.setup_device = setup_device
RDM.render_sets = render_sets

if __name__ == "__main__":
    sys.exit(RDM.main(sys.argv[1:]))
