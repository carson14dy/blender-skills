"""Draw the model's edges over a photo (or a blank canvas) from a solved camera. The result contains the photo,
so it is written only inside the git-ignored photos/ folder."""
from __future__ import annotations

import numpy as np

from . import geometry as G

COLOURS = {"ridge": (255, 255, 255), "hip": (255, 200, 0), "valley": (0, 200, 255), "eave": (255, 60, 60),
           "rake": (255, 160, 40), "wall": (120, 255, 120), "step_flashing": (200, 120, 255), "headwall": (200, 120, 255)}


def _clip_near(a, b, K, R, t, near=0.2):
    ca, cb = R @ a + t, R @ b + t
    if ca[2] < near and cb[2] < near:
        return None
    if ca[2] < near:
        s = (near - ca[2]) / (cb[2] - ca[2])
        a = a + s * (b - a)
    elif cb[2] < near:
        s = (near - cb[2]) / (ca[2] - cb[2])
        b = b + s * (a - b)
    return a, b


def draw(cam, edges, size=None, image_path=None, out_path=None, width=3):
    from PIL import Image, ImageDraw
    K, R, t = np.array(cam["K"]), np.array(cam["R"]), np.array(cam["t"])
    if image_path:
        img = Image.open(image_path).convert("RGB")
    else:
        img = Image.new("RGB", size, (30, 30, 30))
    d = ImageDraw.Draw(img)
    for a, b, kind in edges:
        seg = _clip_near(np.asarray(a, float), np.asarray(b, float), K, R, t)
        if seg is None:
            continue
        uv, _ = G.project(K, R, t, np.array(seg))
        d.line([tuple(uv[0]), tuple(uv[1])], fill=COLOURS.get(kind, (255, 0, 255)), width=width)
    if out_path:
        img.save(out_path)
    return img


def grid(image_path, out_path, crop=None, step=100, scale=1.0):
    """Copy of the photo (or a crop of it) with a labelled pixel grid, so picks can be read off by eye. Labels are
    in ORIGINAL image pixels. The output contains the photo: written only inside the git-ignored photos/ folder."""
    from PIL import Image, ImageDraw
    img = Image.open(image_path).convert("RGB")
    x0, y0, x1, y1 = crop or (0, 0, img.width, img.height)
    c = img.crop((x0, y0, x1, y1))
    if scale != 1.0:
        c = c.resize((int(c.width * scale), int(c.height * scale)), Image.LANCZOS)
    d = ImageDraw.Draw(c)
    gx = (x0 // step + 1) * step
    while gx < x1:
        X = (gx - x0) * scale
        d.line([(X, 0), (X, c.height)], fill=(255, 255, 0), width=1)
        d.text((X + 2, 2), str(gx), fill=(255, 255, 0))
        gx += step
    gy = (y0 // step + 1) * step
    while gy < y1:
        Y = (gy - y0) * scale
        d.line([(0, Y), (c.width, Y)], fill=(0, 255, 255), width=1)
        d.text((2, Y + 2), str(gy), fill=(0, 255, 255))
        gy += step
    c.save(out_path)
    return c.size


def marks(image_path, spec, out_path):
    """Draw every pick of a picks file on the photo, numbered, to check them before measuring."""
    from PIL import Image, ImageDraw
    img = Image.open(image_path).convert("RGB")
    d = ImageDraw.Draw(img)
    n = [0]

    def dot(p, col, label):
        if p is None or p[0] is None:
            return
        n[0] += 1
        d.ellipse([p[0] - 5, p[1] - 5, p[0] + 5, p[1] + 5], outline=col, width=2)
        d.text((p[0] + 7, p[1] - 6), label, fill=col)

    def line(a, b, col):
        if a and b and a[0] is not None and b[0] is not None:
            d.line([tuple(a), tuple(b)], fill=col, width=2)

    for pname, pl in spec.get("planes", {}).items():
        for i, p in enumerate((pl.get("ref") or {}).get("px", []) + (pl.get("scale") or {}).get("px", [])):
            dot(p, (255, 80, 80), "%s ref%d" % (pname, i))
        for key, col in (("horizontals", (80, 255, 80)), ("verticals", (80, 160, 255))):
            for i, ln in enumerate(pl.get(key, [])):
                line(ln[0], ln[1], col)
                dot(ln[0], col, "%s %s%d" % (pname, key[0], i))
                dot(ln[1], col, "")
    for m in spec.get("measure", []):
        pts = [(k, m[k]) for k in ("a", "b", "c", "low", "high", "fascia_px", "wall_top_px") if k in m]
        for k, p in pts:
            dot(p, (255, 255, 0), "%s:%s" % (m["name"][:18], k))
        if len(pts) >= 2:
            line(pts[0][1], pts[1][1], (255, 255, 0))
    img.save(out_path)
    return n[0]
