#!/usr/bin/env python3
"""make_house_owner.py - Blender-Suite's virtual-homes make_house.py, unmodified, with the owner's render settings applied.

    python3 make_house_owner.py --seed N --out DIR --long-side 1440 --samples 128 --device gpu ...    (make_house.py's own arguments)
    VH=<Blender-Suite>/virtual-homes python3 make_house_owner.py ...

blender_scene.setup_render is wrapped: after it runs (render samples from --samples, GPU only: CPU devices use=False, OptiX/CUDA)
the adaptive noise threshold is set to 0.1, viewport preview samples to 128 with preview denoising, and the device list and every
value read back are printed and written to <out>/house_NNN/owner_manifest.json. The stage fails if no GPU device is active
(make_house.py --device gpu already refuses to render on a CPU; OWNER_ALLOW_CPU=1 is a rehearsal-only switch). Final-render
denoising stays as vhomes sets it (OpenImageDenoise).
"""
import json
import os
import runpy
import sys

VH = os.environ.get("VH")
if not VH or not os.path.isdir(VH):
    sys.exit("make_house_owner: set VH to Blender-Suite's virtual-homes folder")
sys.path.insert(0, VH)
from vhomes import blender_scene  # noqa: E402

_orig = blender_scene.setup_render


def setup_render(samples=64, device="auto", seed=0):
    import bpy
    used = _orig(samples, device, seed)
    sc = bpy.context.scene
    cy = sc.cycles
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.1
    cy.preview_samples = 128
    cy.use_preview_denoising = True
    prefs = bpy.context.preferences.addons["cycles"].preferences
    devs = [{"type": d.type, "name": d.name, "use": bool(d.use)} for d in prefs.devices]
    for d in devs:
        print(f"owner_look: device {d['type']:6s} use={d['use']} {d['name']}", flush=True)
    cpu_on = [d["name"] for d in devs if d["type"] == "CPU" and d["use"]]
    gpu_on = [d["name"] for d in devs if d["type"] != "CPU" and d["use"]]
    rb = {"engine": sc.render.engine, "samples": cy.samples, "use_adaptive_sampling": cy.use_adaptive_sampling,
          "adaptive_threshold": round(float(cy.adaptive_threshold), 6), "preview_samples": cy.preview_samples,
          "use_preview_denoising": cy.use_preview_denoising, "device": cy.device, "compute_device_type": prefs.compute_device_type,
          "devices": devs, "cpu_devices_active": cpu_on, "gpu_devices_active": gpu_on, "final_denoise": {"use_denoising": cy.use_denoising, "denoiser": cy.denoiser}}
    if os.environ.get("OWNER_ALLOW_CPU") != "1" and (cy.device != "GPU" or cpu_on or not gpu_on):
        print("make_house_owner: GPU only: no GPU device is active (or a CPU device is): failing the stage", flush=True)
        raise SystemExit(4)
    out = None
    a = sys.argv
    if "--out" in a:
        out = a[a.index("--out") + 1]
    if out:
        os.makedirs(out, exist_ok=True)
        json.dump(rb, open(os.path.join(out, f"owner_manifest_seed{seed}.json"), "w"), indent=1)
    return used


blender_scene.setup_render = setup_render
sys.argv[0] = os.path.join(VH, "scripts", "make_house.py")
runpy.run_path(sys.argv[0], run_name="__main__")
