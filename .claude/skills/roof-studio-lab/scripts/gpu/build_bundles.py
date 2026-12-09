#!/usr/bin/env python3
"""build_bundles.py - the neutral chain bundle (rj-<6 hex>.zip) for render_chain.sh. Plain Python (no bpy).

    python3 build_bundles.py MODELS_DIR OUT_DIR [--blender-suite ../blender-suite] [--scratch DIR] [--keep-ids]

MODELS_DIR holds build_models.py output (sf/, mo-desk/, mo-field/, each with model.blend, facets.json, g6.json,
check_spec.json). Writes OUT_DIR/rj-<chain>.zip containing, under rj-<chain>/:
    chain.json        model order, neutral model ids (rj-<6 hex>), what each model gets (beauty / check)
    SHA256SUMS        checked by the box before it uses anything
    kit/              check_passes.py, rg_common.py (the box clones only Blender-Suite, so our scripts ride in the bundle)
    models/m1..m3/    model_site.blend, render_job.json (what render_demo.py / gpu_job.sh read), check_spec.json,
                      facets.json, g6.json
No address text, coordinates, records or place names: every text member and the blend's raw bytes are scanned for the two
houses' address / place tokens and for map coordinates; a hit stops the build (exit 3). The neutral-id -> house mapping
goes only to SCRATCH/idmap.json (untracked; default: handoffs/gpu-render/scratch/, git-ignored).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = ("check_passes.py", "rg_common.py", "owner_look.py", "render_demo_owner.py", "make_house_owner.py", "owner_check.py", "detail_crops.py",
       "displacement_check.py", "render_rtx6000.py")
PIN_FILES = ("property-model-pipeline/scripts/gpu/gpu_job.sh", "property-model-pipeline/scripts/blender/render_demo.py",
             "property-model-pipeline/propmodel/rigs_demo.py", "property-model-pipeline/scripts/blender/measure_mesh.py",
             "virtual-homes/scripts/make_house.py", "virtual-homes/scripts/export_colmap.py", "virtual-homes/vhomes/blender_scene.py")
# key -> (front_az degrees, beauty renders?, neutral label)
MODELS = {"sf": (90.0, True), "mo-desk": (180.0, False), "mo-field": (180.0, False)}   # the office beauty comes from the pipeline bundle
TOKENS = [r"discovery", r"(?<![\d.])1601(?![\d.])", r"sioux", r"missoula", r"\b42nd\b", r"(?<![\d.])2238(?![\d.])", r"montana", r"south dakota",
          r"rooftec", r"43\.531\d", r"46\.829\d", r"-96\.82\d", r"-114\.03\d", r"/tmp/claude", r"/home/user", r"scratchpad"]


class Refused(Exception):
    pass


def scan(name, data, rx):
    m = rx.search(data.decode("latin-1"))
    if m:
        raise Refused(f"{name} contains {m.group(0)!r}")


def neutral(text, keys):
    """Replace the variant keys used while building (sf / mo-desk / mo-field) by the neutral model name."""
    for k, v in keys.items():
        text = text.replace(f'"{k}"', f'"{v}"')
    return text


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("models")
    ap.add_argument("out")
    ap.add_argument("--blender-suite", default=os.path.join(HERE, "..", "..", "..", "..", "..", "blender-suite"))
    ap.add_argument("--scratch", default=os.path.join(HERE, "..", "..", "..", "..", "handoffs", "gpu-render", "scratch"))
    ap.add_argument("--keep-ids", action="store_true", help="reuse the ids in SCRATCH/idmap.json")
    ap.add_argument("--j4-dir", help="folder with Worker P's J4 scripts, copied to kit/j4/")
    ap.add_argument("--j4-houses", type=int, default=24)
    ap.add_argument("--j4-spec", help="one-line description of the J4 script version (commit) for chain.json")
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(os.path.abspath(a.blender_suite), "property-model-pipeline"))
    from propmodel import rigs_demo as RD  # the defaults render_demo.py merges render_job.json over
    os.makedirs(a.scratch, exist_ok=True)
    idmap_p = os.path.join(a.scratch, "idmap.json")
    idmap = json.load(open(idmap_p)) if a.keep_ids and os.path.exists(idmap_p) else {}
    chain = idmap.get("chain") or "rj-" + secrets.token_hex(3)
    ids = idmap.get("models") or {f"m{i + 1}": "rj-" + secrets.token_hex(3) for i in range(len(MODELS))}
    keys = {k: f"m{i + 1}" for i, k in enumerate(MODELS)}
    rx = re.compile("|".join(TOKENS), re.I)
    rx_kit = re.compile("|".join(t for t in TOKENS if not re.search(r"sioux|missoula|montana|south dakota|rooftec", t)), re.I)
    tmp = tempfile.mkdtemp(prefix="rb_")
    try:
        root = os.path.join(tmp, chain)
        os.makedirs(os.path.join(root, "kit"))
        for k in KIT:
            shutil.copy2(os.path.join(HERE, k), os.path.join(root, "kit", k))
        shutil.copytree(os.path.join(HERE, "test_rtx6000"), os.path.join(root, "kit", "test_rtx6000"), ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        if a.j4_dir:
            shutil.copytree(a.j4_dir, os.path.join(root, "kit", "j4"), ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"))
        suite = os.path.abspath(a.blender_suite)
        import subprocess
        commit = subprocess.run(["git", "-C", suite, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        pins = {"blender_suite_commit": commit, "files": {f: hashlib.sha256(open(os.path.join(suite, f), "rb").read()).hexdigest() for f in PIN_FILES}}
        chain_json = {"schema": "render_chain/1", "chain_id": chain, "models_order": list(keys.values()), "models": {},
                      "note": "Deterministic Cycles renders of measured models; J1 beauty may be denoised, J2 check passes never.",
                      "pins": pins, "j4": {"houses": a.j4_houses, "spec": a.j4_spec}, "source": {"commit": os.environ.get("SOURCE_COMMIT", "")}}
        for key, (faz, beauty) in MODELS.items():
            m = keys[key]
            src = os.path.join(a.models, key)
            g6 = json.load(open(os.path.join(src, "g6.json")))
            fac = json.load(open(os.path.join(src, "facets.json")))
            md = os.path.join(root, "models", m)
            os.makedirs(md)
            shutil.copy2(os.path.join(src, "model.blend"), os.path.join(md, "model_site.blend"))
            bbw, bbr = fac["bbox"]["walls"], fac["bbox"]["roof"]
            house = [[min(bbw[0][i], bbr[0][i]) for i in range(3)], [max(bbw[1][i], bbr[1][i]) for i in range(3)]]
            job = {"schema": "render_job/1", "id": ids[m], "front_az": faz, "front_az_source": "house record (front side)",
                   "bbox": {"walls": bbw, "roof": bbr, "house": house}, "ground_z": fac["ground_z"],
                   **{k: {**dict(v), "samples": 1024, "size": [3840, 2160]} if k in ("stills", "turntable") else ({**dict(v), "samples": 1024} if k == "train" else dict(v))
                   for k, v in RD.DEFAULTS.items()},
                   "note": "Rendered from the measured model. Cameras are derived from the bbox and front_az by "
                           "scripts/blender/render_demo.py; the blend is the source of truth for geometry. Constant neutral sun."}
            json.dump(job, open(os.path.join(md, "render_job.json"), "w"), indent=1)
            for name in ("check_spec.json", "facets.json", "g6.json"):
                text = open(os.path.join(src, name)).read()
                text = neutral(text, keys).replace("sf-", "m-")
                text = re.sub(r'"(note|source)": "[^"]*"', lambda mm: '"%s": "%s"' % (mm.group(1), "see the repo handoffs/gpu-render docs"), text) \
                    if name == "check_spec.json" else text
                if name == "g6.json":
                    d = json.loads(text)
                    d["variant"] = m
                    for c in d["checks"]:
                        c.pop("source", None)
                    text = json.dumps(d, indent=1)
                if name == "facets.json":
                    d = json.loads(text)
                    d["variant"] = m
                    d.get("frame", {}).pop("house_slot", None)
                    d.get("frame", {}).pop("roof_json_to_model_shift_xy", None)     # the map transform stays in the container
                    d.get("frame", {}).pop("note", None)
                    text = json.dumps(d, indent=1)
                if name == "check_spec.json":
                    d = json.loads(text)
                    d["variant"] = m
                    text = json.dumps(d, indent=1)
                open(os.path.join(md, name), "w").write(text)
            chain_json["models"][m] = {"id": ids[m], "beauty": bool(beauty and g6["ok"]), "check": True, "g6_ok": bool(g6["ok"])}
        json.dump(chain_json, open(os.path.join(root, "chain.json"), "w"), indent=1)
        # scan every member (the blend as raw bytes: it is saved uncompressed so its strings are visible)
        sums = []
        for dp, _, fs in os.walk(root):
            for f in sorted(fs):
                p = os.path.join(dp, f)
                data = open(p, "rb").read()
                # the vendored J4 code (Worker P's, unmodified) may carry public place names in its docstrings; addresses and coordinates stay refused
                scan(os.path.relpath(p, root), data, rx_kit if os.path.relpath(p, root).startswith("kit/j4/") else rx)
                sums.append(f"{hashlib.sha256(data).hexdigest()}  {os.path.relpath(p, root)}")
        open(os.path.join(root, "SHA256SUMS"), "w").write("\n".join(sorted(sums, key=lambda s: s.split()[-1])) + "\n")
        os.makedirs(a.out, exist_ok=True)
        zp = os.path.join(a.out, chain + ".zip")
        with zipfile.ZipFile(zp + ".part", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for dp, _, fs in os.walk(root):
                for f in sorted(fs):
                    p = os.path.join(dp, f)
                    z.write(p, os.path.join(chain, os.path.relpath(p, root)))
        os.replace(zp + ".part", zp)
    except Refused as e:
        print(f"build_bundles: REFUSED: {e}", file=sys.stderr)
        return 3
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    mapping = {"chain": chain, "models": ids, "keys": keys, "note": "scratch only: never commit, never send"}
    json.dump(mapping, open(idmap_p, "w"), indent=1)
    print(json.dumps({"zip": zp, "bytes": os.path.getsize(zp), "chain": chain, "models": chain_json["models"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
