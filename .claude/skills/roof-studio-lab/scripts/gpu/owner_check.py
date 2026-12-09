#!/usr/bin/env python3
"""owner_check.py - assert that every beauty image was rendered with the owner's RTX PRO 6000 profile (the J2 'settings check').

    python3 owner_check.py MANIFEST.json [MANIFEST2.json ...] [--out settings_check.json] [--tier beauty|dataset]

Each manifest (owner_manifest_<set>.json from render_demo_owner.py / detail_crops.py, owner_manifest_seed<N>.json from make_house_owner.py) holds,
per image, the settings READ BACK from the scene at render time. Every image is passed through render_rtx6000.verify() (profile rtx6000/1):
Cycles, OptiX only, no CPU device, persistent data on, auto tile off, adaptive threshold 0.01, OIDN RGB_ALBEDO_NORMAL on the GPU with ACCURATE
prefilter, GPU compositor, AgX Medium High Contrast, 16-bit RGBA PNG, preview 128 + denoise, and for the beauty tier 3840x2160 at >= 1024
samples. The displacement block must be true displacement (<= 6 mm, midlevel 0). Exit 0 if all match, 1 otherwise (the FAIL text names the
profile). Prints the GPU memory peak and the seconds per image.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_rtx6000 as RR  # noqa: E402


def main(argv):
    out = argv[argv.index("--out") + 1] if "--out" in argv else None
    tier = argv[argv.index("--tier") + 1] if "--tier" in argv else None
    paths = [a for a in argv[1:] if a.endswith(".json") and a != out]
    mans = [json.load(open(p)) for p in paths]
    imgs = [i for m in mans for i in m.get("images", [])]
    disp = next((m["displacement"] for m in mans if m.get("displacement")), None)
    bad = []
    if not imgs:
        bad.append(f"{RR.PROFILE_ID}: no image records in the manifest")
    for i in imgs:
        t = tier or i.get("tier", "beauty")
        for p in RR.verify(i, t):
            bad.append(f"{i.get('image')}: {RR.PROFILE_ID} {t}: {p}")
    if disp is not None and not any(m.get("tier_only_dataset") for m in mans):
        if not str(disp.get("displacement", "")).startswith("true") or disp.get("max_height_mm", 99) > 6 or disp.get("midlevel", 1) != 0:
            bad.append(f"displacement: {disp.get('displacement')}")
    if disp is not None and disp.get("uv_check_ok") is False:
        bad.append("displacement: shingle UV frame check failed (courses not parallel to a plane's eave, or the pattern is stretched/sheared): " +
                   json.dumps({k: v for k, v in (disp.get("uv_check") or {}).items() if not v.get("ok")}))
    peaks = [i["gpu_memory_peak_mb"] for i in imgs if i.get("gpu_memory_peak_mb")]
    secs = [i["seconds"] for i in imgs if i.get("seconds") is not None]
    res = {"profile": RR.PROFILE_ID, "ok": not bad, "images": len(imgs), "violations": bad[:40], "gpu_memory_peak_mb_max": max(peaks) if peaks else None,
           "seconds_mean": round(sum(secs) / len(secs), 2) if secs else None, "blender": imgs[0].get("blender") if imgs else None,
           "displacement": {k: v for k, v in (disp or {}).items() if k != "facets"}}
    if out:
        json.dump(res, open(out, "w"), indent=1)
    print(("PASS" if res["ok"] else f"FAIL: {RR.PROFILE_ID} profile violated"), json.dumps({k: res[k] for k in ("images", "gpu_memory_peak_mb_max", "seconds_mean")}),
          *bad[:5], sep="\n  " if bad else " ")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
