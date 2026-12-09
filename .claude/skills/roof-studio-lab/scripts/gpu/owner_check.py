#!/usr/bin/env python3
"""owner_check.py - assert that every beauty image was rendered with the owner's settings (the J2 'settings check').

    python3 owner_check.py owner_manifest_stills.json owner_manifest_turntable.json [--out settings_check.json]

Required, per image, as READ BACK from the scene at render time: engine CYCLES, samples 128, adaptive sampling on with threshold
0.1, viewport preview 128 samples with preview denoising on, device GPU (OPTIX, or CUDA fallback), no CPU device active, at least
one GPU device active, true displacement on the roof (max 6 mm, midlevel 0). Exit 0 if all match, 1 otherwise. Also prints the
GPU memory peak per image and the denoiser state (not on the owner's list: reported, not required).
"""
import json
import sys


def main(argv):
    out = argv[argv.index("--out") + 1] if "--out" in argv else None
    paths = [a for a in argv[1:] if a.endswith(".json")]
    if out in paths:
        paths.remove(out)
    mans = [json.load(open(p)) for p in paths]
    m = dict(mans[0])
    m["images"] = [i for x in mans for i in x.get("images", [])]
    for x in mans:                                   # the displacement block comes from any manifest that has it
        if x.get("displacement"):
            m["displacement"] = x["displacement"]
    req = m["required"]
    bad = []
    imgs = m.get("images", [])
    if not imgs:
        bad.append("no image records in the manifest")
    for i in imgs:
        wrong = []
        if i["engine"] != "CYCLES": wrong.append("engine")
        if i["samples"] != req["samples"]: wrong.append(f"samples {i['samples']}")
        if not i["use_adaptive_sampling"]: wrong.append("adaptive off")
        if abs(i["adaptive_threshold"] - req["adaptive_threshold"]) > 1e-6: wrong.append(f"threshold {i['adaptive_threshold']}")
        if i["preview_samples"] != req["preview_samples"]: wrong.append(f"preview samples {i['preview_samples']}")
        if not i["use_preview_denoising"]: wrong.append("preview denoise off")
        if i["device"] != "GPU": wrong.append(f"device {i['device']}")
        if i["compute_device_type"] not in ("OPTIX", "CUDA"): wrong.append(f"compute {i['compute_device_type']}")
        if i["cpu_devices_active"]: wrong.append("CPU device active")
        if not i["gpu_devices_active"]: wrong.append("no GPU device active")
        if wrong:
            bad.append(f"{i['image']}: " + ", ".join(wrong))
    d = m.get("displacement") or {}
    if not str(d.get("displacement", "")).startswith("true") or d.get("max_height_mm", 99) > 6 or d.get("midlevel", 1) != 0:
        bad.append(f"displacement: {d.get('displacement')}")
    peaks = [i["gpu_memory_peak_mb"] for i in imgs if i.get("gpu_memory_peak_mb")]
    res = {"ok": not bad, "images": len(imgs), "violations": bad[:30], "gpu_memory_peak_mb_max": max(peaks) if peaks else None,
           "final_denoise": (imgs[0]["final_denoise"] if imgs else None), "required": req, "displacement": {k: v for k, v in d.items() if k != "facets"}}
    if out:
        json.dump(res, open(out, "w"), indent=1)
    print(("PASS" if res["ok"] else "FAIL"), json.dumps({k: res[k] for k in ("images", "gpu_memory_peak_mb_max")}), *bad[:5], sep="\n  " if bad else " ")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
