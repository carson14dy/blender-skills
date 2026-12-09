#!/usr/bin/env python3
"""Tests for render_rtx6000.py with a real Blender CLI (synthetic scenes only: a box house, a closed room, a caustics
sphere). No GPU is needed: the CPU rehearsal switch is used for everything except T1 (which checks the no-GPU stop) and
--gpu (on the box: OptiX must be active, no rehearsal switch).

    BLENDER=/path/to/blender python3 run_tests.py WORKDIR [--gpu]

T1 no OptiX GPU and no rehearsal switch -> exit 4 (skipped with --gpu)
T2 --no-render on exterior / interior / caustics: every setting reads back; samples 1024 / 2048 / 2048
T3 the saved .blend keeps the settings when reopened
T4 a 4K still: renders/output_0001.png is 3840x2160, 16-bit, RGBA; manifest has the frame
T5 --post: renders/output_0001.exr, half float RGBA, ZIP; look None
T6 --animation over frames 1-2: output_0001.png and output_0002.png
T7 the bpy-module form (python3 render_rtx6000.py BLEND) when BPY_PYTHON is set
T8 --tier dataset keeps the scene's 1440x960 and 96 samples
--gpu: T4 on the GPU with no rehearsal switch: compute_device_type OPTIX, an OptiX GPU listed, no CPU device in use,
       GPU memory peak recorded.
"""
import json
import os
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "render_rtx6000.py")
BL = os.environ.get("BLENDER", "blender")
WORK = os.path.abspath(sys.argv[1])
GPU = "--gpu" in sys.argv
FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)
    if not ok:
        FAILS.append(name)


def run(blend, *args, env=None, py=None):
    e = dict(os.environ, **(env or {}))
    cmd = [py, SCRIPT, blend, *args] if py else [BL, "-b", blend, "--python", SCRIPT, "--", *args]
    p = subprocess.run(cmd, capture_output=True, text=True, env=e, timeout=1800)
    return p.returncode, p.stdout + p.stderr


def settings(log):
    i = log.find('{\n "render_rtx6000_settings"')
    return json.JSONDecoder().raw_decode(log[i:])[0]["render_rtx6000_settings"] if i >= 0 else {}


def copy(name, sub):
    d = os.path.join(WORK, sub)
    os.makedirs(d, exist_ok=True)
    dst = os.path.join(d, name)
    shutil.copy(os.path.join(WORK, "scenes", name), dst)
    return dst


os.makedirs(os.path.join(WORK, "scenes"), exist_ok=True)
subprocess.run([BL, "-b", "--factory-startup", "--python", os.path.join(HERE, "make_scenes.py"), "--", os.path.join(WORK, "scenes")],
               capture_output=True, text=True, check=True)
print(subprocess.run([BL, "--version"], capture_output=True, text=True).stdout.splitlines()[0])
CPU = [] if GPU else ["--allow-cpu"]

if not GPU:
    rc, log = run(copy("exterior.blend", "t1"), "--no-render")
    check("T1 no GPU -> exit 4", rc == 4 and "NO OPTIX GPU" in log, f"rc {rc}")

for scene, want in (("exterior", 1024), ("interior", 2048), ("caustics", 2048)):
    b = copy(f"{scene}.blend", f"t2_{scene}")
    rc, log = run(b, "--no-render", *CPU)
    s = settings(log)
    check(f"T2 {scene} settings read back", rc == 0 and "all settings read back as required" in log, f"rc {rc}")
    check(f"T2 {scene} samples {want}", s.get("samples") == want, f"samples {s.get('samples')}")
    if scene == "exterior":
        out = subprocess.run([BL, "-b", b, "--python-expr",
                              "import bpy,sys;sys.path.insert(0,%r);import render_rtx6000 as R;import json;"
                              "print('RB'+json.dumps(R.readback(bpy,bpy.context.scene)))" % os.path.dirname(SCRIPT)],
                             capture_output=True, text=True).stdout
        rb = json.loads(out.split("RB", 1)[1].splitlines()[0])
        keep = all(rb[k] == s[k] for k in ("samples", "adaptive_threshold", "use_auto_tile", "use_persistent_data", "denoiser",
                                           "denoising_input_passes", "denoising_prefilter", "compositor_device", "view_transform",
                                           "look", "file_format", "color_depth", "color_mode", "resolution", "filepath"))
        check("T3 saved .blend keeps the settings", keep)

b = copy("exterior.blend", "t4")
rc, log = run(b, *CPU, "--samples", "16" if GPU else "4")
png = os.path.join(WORK, "t4", "renders", "output_0001.png")
ok = os.path.exists(png)
if ok:
    w, h, bd, ct = struct.unpack(">IIBB", open(png, "rb").read(26)[16:26])
    ok = (w, h, bd, ct) == (3840, 2160, 16, 6)
man = json.load(open(os.path.join(WORK, "t4", "renders", "rtx6000_manifest.json"))) if os.path.exists(os.path.join(WORK, "t4", "renders", "rtx6000_manifest.json")) else {}
check("T4 4K 16-bit RGBA still at //renders/output_0001.png", rc == 0 and ok and len(man.get("frames", [])) == 1, f"rc {rc}")
if GPU:
    s = man.get("settings", {})
    check("GPU compute_device_type OPTIX", s.get("compute_device_type") == "OPTIX" and s.get("device") == "GPU", str(s.get("compute_device_type")))
    check("GPU OptiX device enabled", bool(s.get("gpu_devices_active")), ", ".join(s.get("gpu_devices_active", [])))
    check("GPU no CPU device in use", not s.get("cpu_devices_active"), str(s.get("cpu_devices_active")))
    check("GPU memory peak recorded", bool(man.get("frames") and man["frames"][0].get("gpu_memory_peak_mb")), str(man.get("frames")))
    print("GPU frame seconds:", [f["seconds"] for f in man.get("frames", [])])

if not GPU:
    b = copy("exterior.blend", "t5")
    rc, log = run(b, *CPU, "--samples", "2", "--post")
    exr = os.path.join(WORK, "t5", "renders", "output_0001.exr")
    ok = os.path.exists(exr)
    if ok:
        d = open(exr, "rb").read(4000)
        i = d.find(b"channels\x00chlist\x00") + len(b"channels\x00chlist\x00") + 4
        types = []
        while d[i] != 0:
            k = d.index(b"\x00", i)
            types.append(int.from_bytes(d[k + 1:k + 5], "little"))
            i = k + 17
        c = d.find(b"compression\x00compression\x00")
        ok = types == [1, 1, 1, 1] and d[c + 28] == 3
    check("T5 --post: half-float RGBA EXR, ZIP, look None", rc == 0 and ok and settings(log).get("look") == "None", f"rc {rc}")

    b = copy("exterior.blend", "t6")
    subprocess.run([BL, "-b", b, "--python-expr", "import bpy;s=bpy.context.scene;s.frame_start=1;s.frame_end=2;bpy.ops.wm.save_mainfile()"],
                   capture_output=True, check=True)
    rc, log = run(b, *CPU, "--samples", "2", "--animation")
    have = sorted(os.listdir(os.path.join(WORK, "t6", "renders"))) if os.path.isdir(os.path.join(WORK, "t6", "renders")) else []
    check("T6 --animation frames 1-2", rc == 0 and "output_0001.png" in have and "output_0002.png" in have, str(have))

    if os.environ.get("BPY_PYTHON"):
        b = copy("exterior.blend", "t7")
        rc, log = run(b, "--no-render", env={"RTX6000_ALLOW_CPU": "1"}, py=os.environ["BPY_PYTHON"])
        check("T7 bpy module form", rc == 0 and "all settings read back as required" in log, f"rc {rc}")
    else:
        print("SKIP T7 (set BPY_PYTHON to a python with the bpy module)")

    b = copy("exterior.blend", "t8")
    subprocess.run([BL, "-b", b, "--python-expr", "import bpy;s=bpy.context.scene;s.render.resolution_x=1440;s.render.resolution_y=960;"
                    "s.cycles.samples=96;bpy.ops.wm.save_mainfile()"], capture_output=True, check=True)
    rc, log = run(b, *CPU, "--tier", "dataset", "--no-render")
    s = settings(log)
    check("T8 dataset tier keeps 1440x960 / 96 samples", rc == 0 and s.get("resolution") == [1440, 960] and s.get("samples") == 96)

print(("ALL PASS" if not FAILS else "FAILED: " + ", ".join(FAILS)), flush=True)
sys.exit(1 if FAILS else 0)
