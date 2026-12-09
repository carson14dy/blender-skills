"""Shared helpers for the LOCAL compare scripts (outline_check, pitch_check, parity_check, street_overlay, vh_check).

They run in this container on the results that came back from the box (J2 check passes) and on the real aerials, which
never leave it. Needs numpy, pillow; OpenEXR (depth), opencv-python-headless (outline), pyproj + rasterio (NAIP) where noted.

Layout of a results folder (checks.zip unzipped):  j2/<m>/{id_*.png, depth_*.exr, edges_*.png, cam_*.json, passes.json},
models/<m>/{facets.json, g6.json, check_spec.json}, j1/<m>/media/*.jpg.  <m> is the neutral model name (m1, m2, m3);
IDMAP (handoffs/gpu-render/scratch/idmap.json, untracked) says which house each is.
"""
from __future__ import annotations

import json
import os

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
SITE = os.path.join(REPO, "handoffs", "studio-lab", "site")
KEYS = {"m1": "sf", "m2": "mo-desk", "m3": "mo-field", "o1": "mo-pipeline"}      # build order of build_bundles.MODELS (neutral -> variant)

WALL, PROPS, BG = 100, 101, -1


def jload(p):
    with open(p) as f:
        return json.load(f)


class Model:
    """One model's J2 results + spec."""

    def __init__(self, results, m):
        self.m = m
        self.dir = os.path.join(results, "j2", m)
        self.mdir = os.path.join(results, "models", m)
        self.facets = jload(os.path.join(self.mdir, "facets.json"))
        self.spec = jload(os.path.join(self.mdir, "check_spec.json"))
        self.g6 = jload(os.path.join(self.mdir, "g6.json"))
        col = self.facets["colours"]
        self.colours = {"facets": [tuple(c) for c in col["facets"]], "walls": tuple(col["walls"]),
                        "props": tuple(col["props"]), "background": tuple(col["background"]),
                        "edges": {k: tuple(v) for k, v in col["edges"].items()}}
        self.key = KEYS.get(m)

    def cam(self, name):
        return jload(os.path.join(self.dir, f"cam_{name}.json"))

    def labels(self, name):
        """Label image of id_<name>.png: facet index, WALL, PROPS or BG (-1); unknown colours -> -2."""
        a = np.asarray(Image.open(os.path.join(self.dir, f"id_{name}.png")).convert("RGB"))
        lab = np.full(a.shape[:2], -2, int)
        packed = (a[..., 0].astype(int) << 16) | (a[..., 1].astype(int) << 8) | a[..., 2].astype(int)
        def pk(c):
            return (c[0] << 16) | (c[1] << 8) | c[2]
        lab[packed == pk(self.colours["background"])] = BG
        lab[packed == pk(self.colours["walls"])] = WALL
        lab[packed == pk(self.colours["props"])] = PROPS
        for i, c in enumerate(self.colours["facets"]):
            lab[packed == pk(c)] = i
        return lab

    def depth(self, name):
        """Z pass (metres along the view axis) of depth_<name>.exr; background = +inf."""
        import OpenEXR
        f = OpenEXR.File(os.path.join(self.dir, f"depth_{name}.exr"))
        for p in f.parts:
            for k, v in p.channels.items():
                if k.endswith("Depth.Z") or k.endswith(".Z"):
                    z = np.array(v.pixels, float)
                    z[z > 1e9] = np.inf
                    return z
        raise KeyError("no Depth.Z in " + name)


def ortho_grid(cam):
    """Pixel (col,row) -> model (x, y) for an orthographic camera looking straight down (north up).
    Returns (x0, y0, m): x = x0 + (col + 0.5) * m, y = y0 - (row + 0.5) * m."""
    w, h = cam["size"]
    m = cam["ortho_scale"] / max(w, h)
    cx, cy = cam["matrix_world"][0][3], cam["matrix_world"][1][3]
    return cx - w * m / 2, cy + h * m / 2, m


def percentile(a, q):
    a = np.asarray(a, float)
    return float(np.percentile(a, q)) if len(a) else float("nan")


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, default=float)


def md_table(rows, header):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)
