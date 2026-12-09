#!/usr/bin/env python3
"""Shrink a Roof Studio Lab site folder so it stays under the 16 MB artifact limit. Safe to rerun.

    python3 shrink_site.py SITE_DIR            # shrink everything it knows, print before/after per file
    python3 shrink_site.py SITE_DIR --check    # report only (what a rerun would save), change nothing
    python3 shrink_site.py SITE_DIR --webp-quality 62   # also re-encode the map tiles (see below), opt in

What it does (all lossless except the map tiles):
  houses/*.gltf.json      the base64 buffer becomes data:application/gzip;base64,... (identical bytes after gunzip, so
                          every roof number stays the same). js/app.js embeddedGltfToGlb gunzips it with the native
                          DecompressionStream (no WebAssembly). A plain data:...;base64 buffer still loads.
  lab/**/*.glb.json       packed GLB tiles get "gzip": true and the base64 of the gzipped bytes (lab.js fetchPacked).
                          *.spz.json is already gzip inside, so it is left as is.
  map/sat-*.json          only with --webp-quality: JPEG tiles re-encoded as WebP (MapLibre sniffs the bytes, so no
                          loader change). Off by default: the q58 JPEGs are already tight, WebP q62 saves only 13 %
                          (0.7 MB) at 34 dB PSNR against the JPEG, a visible softening. Use it only if the budget needs it.
Run it after build_tileset.py / build_splat.py / add_missoula_house.py, before publishing. test/size.test.mjs
fails when the site passes 15 MB and lists the 10 largest files.
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
import os
import re
import sys

MIN_BYTES = 32768  # smaller files are not worth the churn (and stay readable by other tools)
GZ_URI = "data:application/gzip;base64,"
B64_URI = re.compile(r"^data:[^,]*;base64,")


def _dump(obj, path):
    with open(path, "w") as f:
        json.dump(obj, f, separators=(",", ":"))


def _gz(data):
    # mtime=0 keeps reruns byte-identical
    return gzip.compress(data, 9, mtime=0)


def shrink_gltf_json(path):
    """Embedded glTF: gzip its single base64 buffer. Returns True when the file was rewritten."""
    d = json.load(open(path))
    b = d["buffers"][0]
    uri = b.get("uri", "")
    if uri.startswith(GZ_URI) or not B64_URI.match(uri):
        return False
    raw = base64.b64decode(uri.split(",", 1)[1])
    gz = _gz(raw)
    if len(gz) >= len(raw) * 0.9:
        return False
    b["uri"] = GZ_URI + base64.b64encode(gz).decode("ascii")
    b["byteLength"] = len(raw)  # unzipped length, as glTF says
    _dump(d, path)
    return True


def shrink_packed(path):
    """name.glb.json from pack_json.py: gzip the payload when that helps (not for SPZ, already gzip)."""
    j = json.load(open(path))
    if j.get("packed") != "base64" or j.get("gzip"):
        return False
    raw = base64.b64decode(j["base64"])
    if raw[:2] == b"\x1f\x8b":
        return False
    gz = _gz(raw)
    if len(gz) >= len(raw) * 0.9:
        return False
    j["gzip"] = True
    j["bytes"] = len(raw)
    j["sha1"] = hashlib.sha1(raw).hexdigest()
    j["base64"] = base64.b64encode(gz).decode("ascii")
    _dump(j, path)
    return True


def shrink_map(path, quality):
    """map/sat-*.json: JPEG tiles to WebP where smaller."""
    try:
        from PIL import Image
    except ImportError:
        print("  Pillow missing, skipping map tiles")
        return False
    j = json.load(open(path))
    if j.get("format") == "webp":
        return False
    out = {}
    for k, b64 in j["tiles"].items():
        raw = base64.b64decode(b64)
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=quality, method=6)
        w = buf.getvalue()
        out[k] = base64.b64encode(w if len(w) < len(raw) else raw).decode("ascii")
    j["tiles"] = out
    j["format"] = "webp"
    _dump(j, path)
    return True


def sizes(site):
    return {os.path.relpath(os.path.join(r, f), site): os.path.getsize(os.path.join(r, f))
            for r, _, fs in os.walk(site) for f in fs}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("site")
    ap.add_argument("--check", action="store_true", help="work on a temporary copy semantics: report only")
    ap.add_argument("--webp-quality", type=int, default=0, help="re-encode map tiles as WebP at this quality (0 = leave the JPEGs)")
    a = ap.parse_args()
    site = a.site
    before = sizes(site)
    if a.check:
        import shutil
        import tempfile
        tmp = tempfile.mkdtemp()
        work = os.path.join(tmp, "site")
        shutil.copytree(site, work)
        site = work
    changed = []
    for r, _, fs in os.walk(site):
        for f in sorted(fs):
            p = os.path.join(r, f)
            rel = os.path.relpath(p, site)
            try:
                if os.path.getsize(p) < MIN_BYTES:
                    ok = False
                elif f.endswith(".gltf.json") and rel.startswith("houses"):
                    ok = shrink_gltf_json(p)
                elif f.endswith(".glb.json"):
                    ok = shrink_packed(p)
                elif a.webp_quality and re.match(r"sat-.*\.json$", f) and os.path.basename(r) == "map":
                    ok = shrink_map(p, a.webp_quality)
                else:
                    ok = False
            except Exception as e:  # keep going, report
                print("  FAILED %s: %s" % (rel, e))
                ok = False
            if ok:
                changed.append(rel)
    after = sizes(site)
    for rel in changed:
        print("%-55s %9d -> %9d" % (rel, before[rel], after[rel]))
    tb, ta = sum(before.values()), sum(after.values())
    print("site total %.2f MB (decimal) -> %.2f MB (%d files changed%s)" % (tb / 1e6, ta / 1e6, len(changed),
                                                                    ", dry run" if a.check else ""))


if __name__ == "__main__":
    sys.exit(main())
