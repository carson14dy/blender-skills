"""photos_manifest.json: where each photo came from, its date and licence. The images themselves are never committed."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess

REQUIRED_PHOTO = ("id", "source", "licence", "status", "committed")
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".tif", ".tiff", ".heic", ".bmp")


def load(path):
    with open(path) as f:
        return json.load(f)


def check(manifest):
    """Return a list of problems (empty = fine)."""
    bad = []
    for p in manifest.get("photos", []):
        for k in REQUIRED_PHOTO:
            if k not in p:
                bad.append("photo %s lacks %r" % (p.get("id"), k))
        if p.get("committed") is not False:
            bad.append("photo %s: committed must be false (photos are copyrighted)" % p.get("id"))
        if not (p.get("url") or p.get("origin")):
            bad.append("photo %s needs a url or an origin" % p.get("id"))
        if "street view" in (p.get("source", "") + p.get("origin", "")).lower() and p.get("url"):
            bad.append("photo %s: Google Street View is never fetched; use the owner's screenshot" % p.get("id"))
        if p.get("people_visible") and not p.get("blurred"):
            bad.append("photo %s shows people and is not blurred" % p.get("id"))
    return bad


def tracked_images(repo_dir):
    """Image files that git tracks (or has staged) under repo_dir: there must be none."""
    out = subprocess.run(["git", "ls-files", "--cached", "--", repo_dir], capture_output=True, text=True, cwd=repo_dir).stdout.split("\n")
    return [f for f in out if f.lower().endswith(IMAGE_EXT)]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ingest(folder, manifest, origin, licence, source, prefix="walk", status="owner-supplied, own building"):
    """Register every image in ``folder`` (the git-ignored photos/ tree) in the manifest: id, size, EXIF capture date,
    sha256. Skips ids already present. GPS is never copied. Returns the number added."""
    from PIL import Image
    have = {p["id"] for p in manifest.setdefault("photos", [])}
    n = 0
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith(IMAGE_EXT):
            continue
        pid = "%s-%s" % (prefix, os.path.splitext(name)[0].lower().replace(" ", "-"))
        if pid in have:
            continue
        path = os.path.join(folder, name)
        with Image.open(path) as im:
            ex = im.getexif()
            date = (ex.get_ifd(0x8769).get(0x9003) or ex.get(0x0132) or "")[:10].replace(":", "-") or None
            size = im.size
        manifest["photos"].append({"id": pid, "origin": origin, "url": None, "source": source, "capture_date": date, "listing_date": None,
                                   "licence": licence, "status": status, "committed": False, "stored_locally": "photos/%s (git-ignored)" % name,
                                   "width": size[0], "height": size[1], "sha256": sha256(path), "people_visible": None, "measured": False})
        n += 1
    return n
