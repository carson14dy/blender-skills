"""The office model (houses/missoula-office.gltf.json + its roof.json) as named 3-D points and edges, for picking
photo<->model pairs (camera match) and drawing the overlay. Frame: x true east, y true north, z up, metres, z = 0
at the lidar ground. The glTF is y-up and re-centred; ``load_gltf`` returns it in the roof.json frame."""
from __future__ import annotations

import base64
import json
import math
import struct

import numpy as np

DEFAULT_GLTF = None


def load_gltf(path):
    """Return {"Roof": (N,3,3) triangles, "Walls": (M,3,3)} in glTF axes (x east, y up, z south)."""
    with open(path) as fh:
        d = json.load(fh)
    uri = d["buffers"][0]["uri"]
    raw = base64.b64decode(uri.split(",", 1)[1])
    out = {}
    for mesh in d["meshes"]:
        acc = d["accessors"][mesh["primitives"][0]["attributes"]["POSITION"]]
        bv = d["bufferViews"][acc["bufferView"]]
        n = acc["count"]
        a = np.frombuffer(raw, dtype="<f4", count=n * 3, offset=bv.get("byteOffset", 0)).reshape(n, 3).astype(float)
        out[mesh["name"]] = a.reshape(-1, 3, 3)
    return out


def gltf_to_local(tri, centre_xy):
    """glTF (x, y up, z) -> local (x east, y north = -z, z up), shifted by the model's centre."""
    t = np.asarray(tri, float).copy()
    x, y, z = t[..., 0], t[..., 1], t[..., 2]
    return np.stack([x + centre_xy[0], -z + centre_xy[1], y], axis=-1)


def centre_from_roof(doc, roof_tri):
    """The glTF is centred on its bounding box; find the shift that puts it on roof.json's vertices."""
    v = np.array([p for pl in doc["planes"] for p in pl["polygon"]], float)
    g = roof_tri.reshape(-1, 3)
    gl = np.stack([g[:, 0], -g[:, 2], g[:, 1]], axis=1)
    shift = (v.min(0) + v.max(0)) / 2 - (gl.min(0) + gl.max(0)) / 2
    return shift[:2], float(np.max([np.min(np.linalg.norm(v[:, None, :] - (gl + shift)[None, :, :], axis=2), axis=0).max(), 0.0]))


def named_points(doc):
    """name -> xyz (roof.json frame): both ends of every classified edge, e.g. 'ridge0.a', 'eave5.b', 'rake11.a'."""
    pts = {}
    for e in doc["edges"]:
        for end in ("a", "b"):
            pts["%s%d.%s" % (e["type"], e["id"], end)] = [float(c) for c in e[end]]
    return pts


def wall_edges(walls_local, tol=0.02):
    """Vertical and level edges of the Walls mesh (the quad diagonals are dropped)."""
    seen, out = set(), []
    for tri in walls_local:
        for i in range(3):
            a, b = tri[i], tri[(i + 1) % 3]
            vertical = abs(a[0] - b[0]) < tol and abs(a[1] - b[1]) < tol
            level = abs(a[2] - b[2]) < tol
            if not (vertical or level):
                continue
            key = tuple(sorted([tuple(np.round(a, 2)), tuple(np.round(b, 2))]))
            if key in seen:
                continue
            seen.add(key)
            out.append((a.copy(), b.copy(), "wall"))
    return out


def edge_list(doc, walls_local=None):
    es = [(np.array(e["a"], float), np.array(e["b"], float), e["type"]) for e in doc["edges"]]
    if walls_local is not None:
        es += wall_edges(walls_local)
    return es
