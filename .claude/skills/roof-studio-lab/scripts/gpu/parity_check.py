#!/usr/bin/env python3
"""parity_check.py - the three.js studio vs the Cycles render of the same model, at the studio's own default camera.

    NODE_PATH=$(npm root -g) node studio_flat.js SITE_DIR STUDIO_FLAT_DIR            # the studio side (flat colours)
    python3 parity_check.py RESULTS_DIR STUDIO_FLAT_DIR --models m1,m2,m3 [--out parity_check.json]

Cycles side: id_studio.png (deterministic, from the box). Studio side: the live page under the artifact CSP, the same
camera (position, target, vertical fov, canvas size), flat class colours, the studio's own material sides (a face the studio
culls is not drawn), roof = the roof build-up layers + the Roof mesh, walls, everything else.
Reported per model:
  * camera match (position / target difference, fov, size);
  * pixel agreement per class (roof, walls, other, background) and the silhouette IoU (any non-background pixel);
    pixels on a class boundary (1 px band) are ignored: the studio anti-aliases, Cycles does not;
  * per roof face: the share of the face's Cycles pixels that the studio also draws as roof. Below 90 % the face is
    MISSING (the studio draws background there), MISPLACED (it draws a wall or other object there) or, if the studio's
    Roof triangles disagree with their normals, FLIPPED (backface culled).
Pass: silhouette IoU >= 0.97 and no face below 90 %.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cmp_common as K  # noqa: E402

try:
    import cv2
except ImportError:                                           # pragma: no cover
    cv2 = None

CLS = {"bg": 0, "roof": 1, "wall": 2, "other": 3}


def studio_classes(png):
    a = np.asarray(Image.open(png).convert("RGB")).astype(int)
    c = np.zeros(a.shape[:2], int)
    # nearest pure colour (anti-aliased edge pixels land on the nearest one; they are masked out later)
    pal = np.array([[0, 0, 0], [255, 0, 0], [0, 255, 0], [0, 0, 255]])
    d = ((a[:, :, None, :] - pal[None, None]) ** 2).sum(-1)
    c = d.argmin(-1)
    pure = d.min(-1) < 30 ** 2
    return c, pure


def cycles_classes(L):
    c = np.zeros(L.shape, int)
    c[(L >= 0) & (L < K.WALL)] = CLS["roof"]
    c[L == K.WALL] = CLS["wall"]
    c[L == K.PROPS] = CLS["other"]
    return c


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("results")
    ap.add_argument("studio_dir")
    ap.add_argument("--models", default="m1,m2,m3")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    res = {"models": {}}
    allok = True
    for m in a.models.split(","):
        M = K.Model(a.results, m)
        key = M.key
        sj = K.jload(os.path.join(a.studio_dir, f"studio_flat_{key}.json"))
        cam = M.cam("studio")
        L = M.labels("studio")
        S, pure = studio_classes(os.path.join(a.studio_dir, f"studio_flat_{key}.png"))
        if S.shape != L.shape:
            sys.exit(f"{m}: studio canvas {S.shape} vs Cycles {L.shape}: not the same camera size")
        C = cycles_classes(L)
        # the same camera? (Blender frame <- three: model = scene - root, then x, -z, y)
        root = sj["root"]
        pos = [sj["position"][0] - root[0], -(sj["position"][2] - root[2]), sj["position"][1] - root[1]]
        tgt = [sj["target"][0] - root[0], -(sj["target"][2] - root[2]), sj["target"][1] - root[1]]
        dpos = float(np.linalg.norm(np.array(pos) - np.array(cam["position"])))
        dtgt = float(np.linalg.norm(np.array(tgt) - np.array(cam["target"])))
        # boundary band: ignore pixels next to a class change in either image
        def edge(x):
            e = np.zeros(x.shape, bool)
            e[1:, :] |= x[1:, :] != x[:-1, :]
            e[:-1, :] |= x[1:, :] != x[:-1, :]
            e[:, 1:] |= x[:, 1:] != x[:, :-1]
            e[:, :-1] |= x[:, 1:] != x[:, :-1]
            return e
        band = edge(C) | edge(S) | ~pure
        if cv2 is not None:
            band = cv2.dilate(band.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        use = ~band
        per_class = {}
        for name, i in CLS.items():
            a_ = (C == i) & use
            b_ = (S == i) & use
            per_class[name] = {"cycles_px": int(a_.sum()), "studio_px": int(b_.sum()),
                               "iou": round(float((a_ & b_).sum() / max((a_ | b_).sum(), 1)), 4)}
        sil = float(((C > 0) & (S > 0)).sum() / max(((C > 0) | (S > 0)).sum(), 1))
        faces = []
        flipped = sj["stats"]["flippedRoofTriangles"]
        for f in M.facets["facets"]:
            sel = (L == f["id"]) & use
            n = int(sel.sum())
            if n < 20:
                faces.append({"facet": f["id"], "cycles_px": n, "status": "not visible at this camera"})
                continue
            share = float((S[sel] == CLS["roof"]).sum() / n)
            what = "ok"
            if share < 0.9:
                other = np.bincount(S[sel], minlength=4)
                what = ("FLIPPED" if flipped else ("MISSING" if other[0] >= other[2] + other[3] else "MISPLACED"))
            faces.append({"facet": f["id"], "area_m2": f["area_m2"], "azimuth": f["azimuth"], "cycles_px": n, "studio_roof_share": round(share, 4), "status": what})
        bad = [f for f in faces if f["status"] not in ("ok", "not visible at this camera")]
        ok = sil >= 0.97 and not bad and dpos < 0.01 and dtgt < 0.01
        allok &= ok
        res["models"][m] = {"variant": key, "ok": ok, "camera": {"position_diff_m": dpos, "target_diff_m": dtgt, "fov": sj["fovV"], "canvas": sj["canvas"]},
                            "silhouette_iou": round(sil, 4), "per_class": per_class, "faces": faces,
                            "studio_flipped_roof_triangles": flipped, "studio_roof_triangles": sj["stats"]["roofTriangles"]}
        # a side-by-side picture
        vis = np.zeros(L.shape + (3,), np.uint8)
        vis[(C > 0) & (S > 0)] = (120, 120, 120)
        vis[(C > 0) & (S == 0)] = (230, 40, 40)       # Cycles only
        vis[(C == 0) & (S > 0)] = (40, 90, 230)       # studio only
        Image.fromarray(vis).save(os.path.join(a.studio_dir, f"parity_{key}.png"))
        print(f"\n== {m} ({key}) studio vs Cycles at the studio camera [{'PASS' if ok else 'FAIL'}]  camera diff {dpos:.4f} m / {dtgt:.4f} m, canvas {sj['canvas']}")
        print(f"silhouette IoU {sil:.4f}; studio roof triangles {sj['stats']['roofTriangles']}, flipped {flipped}")
        print(K.md_table([[k, v["cycles_px"], v["studio_px"], v["iou"]] for k, v in per_class.items()], ["class", "Cycles px", "studio px", "IoU"]))
        print(K.md_table([[f["facet"], f.get("area_m2", "-") if "area_m2" not in f else round(f["area_m2"], 1), f["cycles_px"], f.get("studio_roof_share", "-"), f["status"]] for f in faces],
                         ["face", "m2", "Cycles px", "studio roof share", "status"]))
    res["ok"] = allok
    if a.out:
        K.write_json(a.out, res)
    return 0 if allok else 1


if __name__ == "__main__":
    sys.exit(main())
