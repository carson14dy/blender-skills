#!/usr/bin/env python3
"""make_house_owner.py - Blender-Suite's virtual-homes make_house.py, unmodified, with the owner's render settings applied.

    python3 make_house_owner.py --seed N --out DIR --long-side 1440 --samples 128 --device gpu ...    (make_house.py's own arguments)
    VH=<Blender-Suite>/virtual-homes python3 make_house_owner.py ...

blender_scene.setup_render is wrapped: after it runs, render_rtx6000.apply_profile(tier="dataset") sets the owner's rtx6000/1 profile except
the resolution and samples (the dataset tier keeps vhomes' own 1440 long side and --samples). Every value is read back, verified, printed
and written to <out>/owner_manifest_seed<N>.json; exit 4 without an OptiX GPU, 5 if a setting does not read back (RTX6000_ALLOW_CPU=1 is a
rehearsal-only switch, never set on the box).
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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_rtx6000 as RR  # noqa: E402

_orig = blender_scene.setup_render


def setup_render(samples=64, device="auto", seed=0):
    import bpy
    used = _orig(samples, device, seed)
    sc = bpy.context.scene
    # dataset tier: keeps vhomes' own 1440 long side and --samples; sets everything else of the rtx6000/1 profile (threshold 0.01, OptiX only,
    # GPU OIDN accurate, GPU compositor, AgX MHC, 16-bit RGBA PNG, preview 128 + denoise). Exit 4 (SystemExit) without an OptiX GPU.
    info = RR.apply_profile(bpy, sc, tier="dataset", set_output=False)
    rb = RR.readback(bpy, sc)
    rb["profile"] = RR.PROFILE_ID
    rb["tier"] = "dataset"
    rb["image"] = f"seed{seed}"
    allow = os.environ.get("RTX6000_ALLOW_CPU") == "1"
    bad = RR.verify(rb, "dataset", allow_cpu=allow)
    for d in rb["devices"]:
        print(f"owner_look: device {d['type']:6s} use={d['use']} {d['name']}", flush=True)
    if bad:
        print("make_house_owner: rtx6000/1 profile violated: " + "; ".join(bad), flush=True)
        raise SystemExit(5)
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None
    if out:
        os.makedirs(out, exist_ok=True)
        json.dump({"schema": "owner_manifest/2", "profile": RR.PROFILE_ID, "images": [rb], "tier_only_dataset": True,
                   "note": "dataset tier: the caller's resolution and samples are kept"}, open(os.path.join(out, f"owner_manifest_seed{seed}.json"), "w"), indent=1)
    return used


blender_scene.setup_render = setup_render
sys.argv[0] = os.path.join(VH, "scripts", "make_house.py")
runpy.run_path(sys.argv[0], run_name="__main__")
