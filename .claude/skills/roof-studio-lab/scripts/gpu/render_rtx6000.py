"""render_rtx6000.py - the house render profile for an NVIDIA RTX PRO 6000 (96 GB): Cycles on OptiX RT cores only, 4K,
adaptive sampling, GPU OpenImageDenoise, GPU compositor, AgX, 16-bit output. Every beauty render uses it from now on.

Standalone (the owner's command; check the Blender version first with `blender --version`):

    blender -b HOUSE.blend --python render_rtx6000.py -- [--heavy | --samples N] [--post] [--animation]
                                                        [--out //renders/output_####] [--no-save] [--no-render]
                                                        [--tier beauty|dataset] [--allow-cpu]
    (or with the bpy module: python3 render_rtx6000.py HOUSE.blend [same flags])

What it sets (the beauty tier; every value is read back and checked before the render starts):
  1. OptiX + 96 GB VRAM: render.engine CYCLES, cycles.device GPU; Cycles preferences compute_device_type OPTIX;
     get_devices(); every OPTIX device use=True; every CPU device use=False (the CPU never slows the OptiX frame);
     render.use_persistent_data True (scene data stays in VRAM between frames); cycles.use_auto_tile False (the whole
     frame in one pass, no tile stitching). The compute_device_type and the enabled GPU names are printed.
  2. 4K photoreal: 3840x2160 at 100 %; adaptive sampling on, threshold 0.01, 1024 samples (2048 with --heavy, or when
     the scene is found to be heavy: shadow caustics flagged on an object or light, or the camera enclosed by geometry,
     i.e. an interior); denoising on, OPENIMAGEDENOISE, input passes RGB_ALBEDO_NORMAL, on the GPU, prefilter ACCURATE;
     render.compositor_device GPU (when this Blender has it); view transform AgX with look 'AgX - Medium High Contrast'
     ('None' with --post); output PNG 16-bit RGBA (OPEN_EXR 16-bit half float, ZIP, with --post).
     Viewport (the owner's earlier list, unchanged): preview_samples 128 with preview denoising.
  3. Run: the .blend is saved with these settings (--no-save to skip), then rendered to //renders/output_####
     (write_still for one frame, animation=True with --animation). renders/rtx6000_manifest.json gets the Blender
     version, every setting read back, the heavy-scene reason, seconds per frame and the GPU memory peak (nvidia-smi).

The dataset tier (--tier dataset: photogrammetry / training views) keeps the caller's resolution and samples and sets
everything else above. Measurement check passes (flat emission ids, synthetic sensors) use neither tier.

Exit codes: 0 done; 2 input error; 4 no OptiX GPU (the CPU is never used unless --allow-cpu or RTX6000_ALLOW_CPU=1,
which are for rehearsals on machines with no GPU, never on the box); 5 a setting did not read back as required.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import threading
import time

PROFILE_ID = "rtx6000/1"
BEAUTY = {
    "engine": "CYCLES", "device": "GPU", "compute_device_type": "OPTIX",
    "use_persistent_data": True, "use_auto_tile": False,
    "resolution": [3840, 2160], "resolution_percentage": 100,
    "use_adaptive_sampling": True, "adaptive_threshold": 0.01, "samples": 1024, "samples_heavy": 2048,
    "use_denoising": True, "denoiser": "OPENIMAGEDENOISE", "denoising_input_passes": "RGB_ALBEDO_NORMAL",
    "denoising_use_gpu": True, "denoising_prefilter": "ACCURATE",
    "compositor_device": "GPU",
    "view_transform": "AgX", "look": "AgX - Medium High Contrast", "look_post": "None",
    "file_format": "PNG", "color_depth": "16", "color_mode": "RGBA",
    "file_format_post": "OPEN_EXR", "exr_codec_post": "ZIP",
    "preview_samples": 128, "use_preview_denoising": True,
    "output": "//renders/output_####",
}
MIN_VERSION = (4, 2, 0)          # compositor_device, denoising_use_gpu, AgX looks: 4.2 or newer


def log(*a):
    print("render_rtx6000:", *a, flush=True)


# ------------------------------------------------------------------------------------------------ version
def blender_version(bpy) -> dict:
    v = tuple(bpy.app.version)
    info = {"version": bpy.app.version_string, "tuple": list(v), "ok": v >= MIN_VERSION,
            "build_hash": getattr(bpy.app, "build_hash", b"").decode() if isinstance(getattr(bpy.app, "build_hash", ""), bytes) else str(getattr(bpy.app, "build_hash", ""))}
    log(f"Blender {info['version']} (needs {'.'.join(map(str, MIN_VERSION))} or newer: {'ok' if info['ok'] else 'TOO OLD'})")
    return info


# ------------------------------------------------------------------------------------------------ OptiX
def enable_optix(bpy, scene, allow_cpu: bool = False) -> dict:
    """OptiX on every RTX device, CPU devices off. SystemExit(4) when there is no OptiX device (unless allow_cpu)."""
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "OPTIX"
    except TypeError as e:                     # this build has no OptiX backend
        log("OptiX is not available in this Blender build:", e)
    try:
        prefs.refresh_devices()
    except AttributeError:
        pass
    prefs.get_devices()
    gpus, cpus = [], []
    for d in prefs.devices:
        if d.type == "OPTIX":
            d.use = True
            gpus.append(d.name)
        else:
            d.use = False                      # CPU (and CUDA twins of the same cards): off
            if d.type == "CPU":
                cpus.append(d.name)
    if gpus:
        scene.cycles.device = "GPU"
    elif allow_cpu:
        scene.cycles.device = "CPU"
        log("REHEARSAL ONLY: no OptiX device here, rendering on the CPU (--allow-cpu / RTX6000_ALLOW_CPU=1)")
    else:
        log("NO OPTIX GPU: Cycles lists", [(d.type, d.name) for d in prefs.devices] or "no devices", "- stopping (exit 4)")
        raise SystemExit(4)
    log(f"compute_device_type = {prefs.compute_device_type}")
    log("OptiX GPUs enabled:", ", ".join(gpus) if gpus else "none (rehearsal on CPU)")
    log("CPU devices disabled:", ", ".join(cpus) if cpus else "none listed")
    return {"compute_device_type": prefs.compute_device_type, "gpus": gpus, "cpus_disabled": cpus}


# ------------------------------------------------------------------------------------------------ heavy scene
def detect_heavy(bpy, scene) -> tuple[bool, str]:
    """2048 samples when the scene is heavy: shadow caustics flagged, or the camera enclosed by geometry (an interior)."""
    def flag(o, name):                         # object.cycles.<flag> in 4.x/5.x (object.<flag> in older builds)
        return bool(getattr(getattr(o, "cycles", None), name, False) or getattr(o, name, False))
    casters = [o.name for o in scene.objects if flag(o, "is_caustics_caster")]
    receivers = [o.name for o in scene.objects if flag(o, "is_caustics_receiver")]
    clights = [o.name for o in scene.objects if o.type == "LIGHT" and getattr(getattr(o.data, "cycles", None), "is_caustics_light", False)]
    if (casters and receivers) or clights:
        return True, f"shadow caustics flagged (casters {casters[:3]}, receivers {receivers[:3]}, lights {clights[:3]})"
    cam = scene.camera
    if cam is not None:
        from mathutils import Vector
        dg = bpy.context.evaluated_depsgraph_get()
        o = cam.matrix_world.translation
        dirs = [Vector(d).normalized() for d in [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1),
                                                  (1, 1, 1), (1, 1, -1), (1, -1, 1), (1, -1, -1), (-1, 1, 1), (-1, 1, -1), (-1, -1, 1), (-1, -1, -1)]]
        hits = 0
        for d in dirs:
            hit = scene.ray_cast(dg, o, d, distance=60.0)
            hits += 1 if hit[0] else 0
        if hits >= 13:                          # an open sky gives at least 2 misses (straight up and the upper diagonals)
            return True, f"camera enclosed: {hits} of {len(dirs)} rays from the camera hit geometry within 60 m (interior)"
        return False, f"exterior: {hits} of {len(dirs)} camera rays hit geometry within 60 m; no shadow caustics flagged"
    return False, "no camera to test; no shadow caustics flagged"


# ------------------------------------------------------------------------------------------------ apply
def apply_profile(bpy, scene, tier: str = "beauty", samples: int | None = None, heavy: bool | None = None, post: bool = False,
                  set_output: bool = True, output: str | None = None, allow_cpu: bool | None = None) -> dict:
    """Set the profile on ``scene``. tier 'beauty' sets 4K and 1024/2048 samples; 'dataset' keeps the caller's
    resolution and samples. Returns {'optix':..., 'heavy':..., 'samples_reason':...}."""
    if tier not in ("beauty", "dataset"):
        raise ValueError(f"tier must be beauty or dataset, not {tier!r}")
    if allow_cpu is None:
        allow_cpu = os.environ.get("RTX6000_ALLOW_CPU") == "1"
    P = BEAUTY
    r, cy = scene.render, scene.cycles
    optix = enable_optix(bpy, scene, allow_cpu=allow_cpu)
    r.use_persistent_data = True
    cy.use_auto_tile = False
    info = {"profile": PROFILE_ID, "tier": tier, "optix": optix, "post": bool(post)}
    if tier == "beauty":
        r.resolution_x, r.resolution_y = P["resolution"]
        r.resolution_percentage = 100
        if samples:
            cy.samples, info["samples_reason"] = int(samples), f"--samples {int(samples)}"
        else:
            if heavy is None:
                heavy, why = detect_heavy(bpy, scene)
            else:
                why = "--heavy given" if heavy else "heavy=False given"
            cy.samples = P["samples_heavy"] if heavy else P["samples"]
            info["heavy"], info["samples_reason"] = bool(heavy), why
        log(f"samples {cy.samples} ({info['samples_reason']})")
    else:
        r.resolution_percentage = 100
        if samples:
            cy.samples = int(samples)
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = P["adaptive_threshold"]
    cy.preview_samples = P["preview_samples"]
    cy.use_preview_denoising = True
    cy.use_denoising = True
    cy.denoiser = P["denoiser"]
    cy.denoising_input_passes = P["denoising_input_passes"]
    cy.denoising_prefilter = P["denoising_prefilter"]
    if hasattr(cy, "denoising_use_gpu"):
        cy.denoising_use_gpu = True
    if hasattr(r, "compositor_device"):
        r.compositor_device = "GPU"
    else:
        log("this Blender has no render.compositor_device: compositor stays on its default device")
    vs = scene.view_settings
    vs.view_transform = P["view_transform"]
    vs.look = P["look_post"] if post else P["look"]
    im = r.image_settings
    if hasattr(im, "media_type"):
        im.media_type = "IMAGE"
    if post:
        im.file_format = P["file_format_post"]
        im.color_depth = "16"                   # half float
        im.color_mode = "RGBA"
        im.exr_codec = P["exr_codec_post"]
    else:
        im.file_format = P["file_format"]
        im.color_depth = P["color_depth"]
        im.color_mode = P["color_mode"]
    if set_output:
        r.filepath = output or P["output"]
        r.use_file_extension = True
    return info


def readback(bpy, scene) -> dict:
    r, cy, vs, im = scene.render, scene.cycles, scene.view_settings, scene.render.image_settings
    prefs = bpy.context.preferences.addons["cycles"].preferences
    devs = [{"type": d.type, "name": d.name, "use": bool(d.use)} for d in prefs.devices]
    return {
        "blender": bpy.app.version_string, "engine": r.engine, "device": cy.device, "compute_device_type": prefs.compute_device_type,
        "devices": devs, "gpu_devices_active": [d["name"] for d in devs if d["use"] and d["type"] != "CPU"],
        "cpu_devices_active": [d["name"] for d in devs if d["use"] and d["type"] == "CPU"],
        "use_persistent_data": r.use_persistent_data, "use_auto_tile": cy.use_auto_tile,
        "resolution": [r.resolution_x, r.resolution_y], "resolution_percentage": r.resolution_percentage,
        "use_adaptive_sampling": cy.use_adaptive_sampling, "adaptive_threshold": round(float(cy.adaptive_threshold), 6), "samples": cy.samples,
        "use_denoising": cy.use_denoising, "denoiser": cy.denoiser, "denoising_input_passes": cy.denoising_input_passes,
        "denoising_use_gpu": getattr(cy, "denoising_use_gpu", None), "denoising_prefilter": cy.denoising_prefilter,
        "compositor_device": getattr(r, "compositor_device", None),
        "view_transform": vs.view_transform, "look": vs.look,
        "file_format": im.file_format, "color_depth": im.color_depth, "color_mode": im.color_mode,
        "exr_codec": im.exr_codec if im.file_format == "OPEN_EXR" else None,
        "preview_samples": cy.preview_samples, "use_preview_denoising": cy.use_preview_denoising,
        "filepath": r.filepath,
    }


def verify(rb: dict, tier: str = "beauty", post: bool = False, allow_cpu: bool = False, samples: int | None = None) -> list[str]:
    """Every required value, read back. Returns the list of problems (empty = all as required). ``samples``: an explicit
    --samples the caller asked for (it replaces the 1024 minimum; a value under 1024 is reported as a warning)."""
    P, bad = BEAUTY, []

    def need(key, want):
        if rb.get(key) != want:
            bad.append(f"{key} = {rb.get(key)!r}, required {want!r}")
    need("engine", "CYCLES")
    if not (allow_cpu and not rb["gpu_devices_active"]):
        need("device", "GPU")
        need("compute_device_type", "OPTIX")
        if not rb["gpu_devices_active"]:
            bad.append("no OptiX GPU device is enabled")
        if any(d["use"] and d["type"] != "OPTIX" for d in rb["devices"]):
            bad.append("a non-OptiX device is enabled: " + ", ".join(d["name"] for d in rb["devices"] if d["use"] and d["type"] != "OPTIX"))
    if rb["cpu_devices_active"]:
        bad.append("CPU device enabled: " + ", ".join(rb["cpu_devices_active"]))
    for k in ("use_persistent_data", "use_adaptive_sampling", "use_denoising", "denoiser", "denoising_input_passes",
              "denoising_prefilter", "view_transform", "preview_samples", "use_preview_denoising"):
        need(k, P[k])
    need("use_auto_tile", False)
    need("adaptive_threshold", P["adaptive_threshold"])
    need("resolution_percentage", 100)
    if rb["denoising_use_gpu"] is not None:
        need("denoising_use_gpu", True)
    if rb["compositor_device"] is not None:
        need("compositor_device", "GPU")
    need("look", P["look_post"] if post else P["look"])
    if post:
        need("file_format", "OPEN_EXR"); need("color_depth", "16"); need("color_mode", "RGBA")
    else:
        need("file_format", "PNG"); need("color_depth", "16"); need("color_mode", "RGBA")
    if tier == "beauty":
        need("resolution", P["resolution"])
        if samples:
            need("samples", int(samples))
        elif rb["samples"] < P["samples"]:
            bad.append(f"samples = {rb['samples']}, required at least {P['samples']}")
    return bad


# ------------------------------------------------------------------------------------------------ GPU memory
class VramPeak:
    """Peak GPU memory in MB (nvidia-smi, sampled each second) between reset() and peak(); None without nvidia-smi."""

    def __init__(self):
        self._cur, self._run = 0.0, True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self._run:
            try:
                out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                     capture_output=True, text=True, timeout=5).stdout.split()
                if out:
                    self._cur = max(self._cur, max(float(x) for x in out))
            except Exception:                   # noqa: BLE001 - no nvidia-smi
                pass
            time.sleep(1.0)

    def reset(self):
        self._cur = 0.0

    def peak(self):
        return self._cur or None

    def stop(self):
        self._run = False


def still_path(pattern: str, frame: int) -> str:
    """'//renders/output_####' -> '//renders/output_0001' (Blender fills the '#' run only for animations)."""
    import re
    m = list(re.finditer(r"#+", pattern))
    if not m:
        return pattern
    last = m[-1]
    return pattern[:last.start()] + str(int(frame)).zfill(len(last.group())) + pattern[last.end():]


# ------------------------------------------------------------------------------------------------ standalone run
def _args(argv):
    ap = argparse.ArgumentParser(prog="render_rtx6000.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("blend", nargs="?", help="the .blend (only when run with the bpy module; under blender -b it is the opened file)")
    ap.add_argument("--heavy", action="store_true", help="2048 samples (heavy interior indirect light or caustics)")
    ap.add_argument("--samples", type=int, help="explicit sample count (overrides 1024 / 2048)")
    ap.add_argument("--post", action="store_true", help="for grading in post: look None, 16-bit half-float OpenEXR (ZIP)")
    ap.add_argument("--animation", action="store_true", help="render the frame range (animation=True)")
    ap.add_argument("--out", default=BEAUTY["output"], help="output path (default //renders/output_####)")
    ap.add_argument("--tier", default="beauty", choices=("beauty", "dataset"))
    ap.add_argument("--no-save", action="store_true", help="do not save the .blend")
    ap.add_argument("--no-render", action="store_true", help="set, check, save and stop (no render)")
    ap.add_argument("--allow-cpu", action="store_true", help="REHEARSAL ONLY on a machine with no GPU")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    import bpy
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ([] if bpy.app.binary_path and os.path.basename(sys.argv[0]).startswith("blender") else sys.argv[1:])
    a = _args(argv)
    ver = blender_version(bpy)
    if not ver["ok"]:
        log("this script needs Blender 4.2 or newer")
        return 2
    if a.blend:
        if not os.path.exists(a.blend):
            log("no such .blend:", a.blend)
            return 2
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.blend))
    if not bpy.data.filepath:
        log("open a saved .blend first (blender -b HOUSE.blend --python render_rtx6000.py)")
        return 2
    sc = bpy.context.scene
    if sc.camera is None:
        log("the scene has no camera")
        return 2
    allow_cpu = a.allow_cpu or os.environ.get("RTX6000_ALLOW_CPU") == "1"
    info = apply_profile(bpy, sc, tier=a.tier, samples=a.samples, heavy=True if a.heavy else None, post=a.post,
                         output=a.out, allow_cpu=allow_cpu)
    rb = readback(bpy, sc)
    problems = verify(rb, a.tier, a.post, allow_cpu=allow_cpu, samples=a.samples)
    if a.samples and a.samples < BEAUTY["samples"] and a.tier == "beauty":
        log(f"WARNING: --samples {a.samples} is under the profile's 1024 (a test or preview, not a final render)")
    print(json.dumps({"render_rtx6000_settings": rb}, indent=1), flush=True)
    if problems:
        log("SETTINGS DO NOT READ BACK AS REQUIRED:\n  " + "\n  ".join(problems))
        return 5
    log("all settings read back as required")
    if not a.no_save:
        bpy.ops.wm.save_mainfile()
        log("saved", bpy.data.filepath)
    manifest = {"profile": PROFILE_ID, "blender": ver, "blend": os.path.basename(bpy.data.filepath), "info": info,
                "settings": rb, "frames": [], "rehearsal_cpu": allow_cpu and not rb["gpu_devices_active"]}
    out_dir = os.path.dirname(bpy.path.abspath(a.out)) or "."
    os.makedirs(out_dir, exist_ok=True)
    man_path = os.path.join(out_dir, "rtx6000_manifest.json")
    if a.no_render:
        json.dump(manifest, open(man_path, "w"), indent=1)
        return 0
    vram, t = VramPeak(), {"t0": 0.0}

    def pre(scene, *_):
        t["t0"] = time.time()
        vram.reset()

    def post(scene, *_):
        manifest["frames"].append({"frame": scene.frame_current, "seconds": round(time.time() - t["t0"], 2),
                                   "gpu_memory_peak_mb": vram.peak(), "file": os.path.basename(scene.render.frame_path(frame=scene.frame_current)) if a.animation
                                   else os.path.basename(bpy.path.abspath(scene.render.filepath)) + scene.render.file_extension})
        json.dump(manifest, open(man_path, "w"), indent=1)
    bpy.app.handlers.render_pre.append(pre)
    bpy.app.handlers.render_post.append(post)
    t_all = time.time()
    if a.animation:
        bpy.ops.render.render(animation=True)
    else:
        pattern = sc.render.filepath
        sc.render.filepath = still_path(pattern, sc.frame_current)
        try:
            bpy.ops.render.render(write_still=True)
        finally:
            sc.render.filepath = pattern           # the saved .blend keeps the #### pattern
    vram.stop()
    manifest["seconds_total"] = round(time.time() - t_all, 2)
    json.dump(manifest, open(man_path, "w"), indent=1)
    log(f"done: {len(manifest['frames'])} frame(s) in {manifest['seconds_total']} s -> {out_dir}; manifest {man_path}")
    return 0


if __name__ == "__main__":
    rc = main()
    if rc:
        sys.exit(rc)
