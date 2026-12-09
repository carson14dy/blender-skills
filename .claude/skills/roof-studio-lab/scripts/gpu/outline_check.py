#!/usr/bin/env python3
"""outline_check.py - the rendered top-down roof outline of a model vs the REAL aerial it was measured from (local only).

    python3 outline_check.py RESULTS_DIR --model m2 --aerial aerial.jpg [--cam top_aerial] [--out DIR]
    python3 outline_check.py RESULTS_DIR --model m1 --naip [--cam top_naip] [--out DIR]     # Sioux Falls: NAIP 2025 crop

The Cycles ID render (id_<cam>.png, flat colours, no anti-aliasing) was made on the aerial's own pixel grid (same ground
sample distance and extent), so render pixel (row, col) and aerial pixel (row, col) are the same ground point. Real photos
stay here: the aerial is read from this repo's studio data (Missoula) or from public NAIP (Sioux Falls) and never goes to a box.

Measured, all in metres on the ground:
  1. IoU of the rendered roof mask with a roof mask segmented from the aerial. Method (cv2.grabCut, 6 iterations, colour
     only): pixels deeper than 1.0 m inside the render are 'sure roof', pixels farther than 3.0 m outside it are 'sure not
     roof', the 4 m band between is left for the colour model to decide. The result is therefore bounded to +-3 m and
     leans toward the render: read the edge offsets (2) as the independent number.
  2. Edge offset: along the outward normal of the rendered outline (sampled every ~0.3 m) the position of the strongest
     luminance edge within +-2 m (Gaussian sigma 0.5 px; kept only if it is >= 2.5x the profile median and >= 6 grey
     levels per pixel). Positive = the aerial edge lies outside the model outline. Median and 90th percentile of |offset|
     per side (N, E, S, W by outward normal) and per edge kind (eave, rake, flashing) from the model's own roof edges.
  3. The best single shift of the whole outline (grid search +-2.5 m, 5 cm steps) and the offsets with that shift removed.
     A uniform shift is roof lean / datum, not a wrong outline; the aerial is rectified to the ground, so roofs lean
     away from the nadir by up to about 1 m (accuracy-budget.md trap 3).
Verdict: PASS if the median |offset| <= 0.30 m (the desk outline's 2 sigma) after removing the best shift and the IoU >= 0.90;
WARN up to 1.0 m (lean allowance); else FAIL. Exit 0 unless FAIL.
"""
from __future__ import annotations

import argparse
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cmp_common as K  # noqa: E402

try:
    import cv2
except ImportError:                                           # pragma: no cover
    sys.exit("outline_check needs opencv-python-headless")


def side_of(nx, ny):
    """Compass side of an outward normal (x east, y north)."""
    if abs(ny) >= abs(nx):
        return "N" if ny > 0 else "S"
    return "E" if nx > 0 else "W"


def naip_on_grid(cam, scratch):
    """The NAIP 2025 crop sampled on the render's grid (Sioux Falls, via the studio lab's naip.py)."""
    sys.path.insert(0, os.path.join(K.REPO, ".claude", "skills", "roof-studio-lab", "scripts"))
    os.environ.setdefault("LAB_CACHE", os.path.join(scratch, "labcache"))
    import common
    import naip
    site = common.Site.load(os.path.join(K.SITE, "lab", "data", "site.json"))
    info, sampler = naip.naip_window(site, half_m=60, year="2025")
    x0, y0, m = K.ortho_grid(cam)
    w, h = cam["size"]
    E, N = np.meshgrid(x0 + (np.arange(w) + 0.5) * m, y0 - (np.arange(h) + 0.5) * m)
    rgb = sampler(E.ravel(), N.ravel()).reshape(h, w, 3).astype("uint8")
    return rgb, info


def nearest_kind(edges, x, y):
    best, bd = "other", 0.6
    for e in edges:
        if e["kind"] not in ("eave", "rake", "flashing"):
            continue
        a, b = np.array(e["a"][:2]), np.array(e["b"][:2])
        ab = b - a
        t = np.clip(np.dot(np.array([x, y]) - a, ab) / max(np.dot(ab, ab), 1e-12), 0, 1)
        d = float(np.hypot(*(a + t * ab - np.array([x, y]))))
        if d < bd:
            best, bd = e["kind"], d
    return best


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("results")
    ap.add_argument("--model", required=True)
    ap.add_argument("--aerial")
    ap.add_argument("--naip", action="store_true")
    ap.add_argument("--cam", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--search", type=float, default=2.0, help="edge search distance each side, m")
    a = ap.parse_args(argv)
    M = K.Model(a.results, a.model)
    cam_name = a.cam or ("top_aerial" if "top_aerial" in [c["name"] for c in M.spec["cameras"]] else "top_naip")
    cam = M.cam(cam_name)
    x0, y0, m = K.ortho_grid(cam)
    out = a.out or os.path.join(a.results, "compare", a.model)
    os.makedirs(out, exist_ok=True)
    L = M.labels(cam_name)
    R = (L >= 0) & (L < K.WALL)
    info = {}
    if a.naip:
        rgb, info = naip_on_grid(cam, out)
    else:
        rgb = np.asarray(Image.open(a.aerial).convert("RGB"))
    if rgb.shape[:2] != R.shape:
        sys.exit(f"aerial is {rgb.shape[:2]} but the render grid is {R.shape}: they must be the same pixel grid")
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    px = lambda metres: max(1, int(round(metres / m)))                      # noqa: E731
    # 1. segmentation
    core = cv2.erode(R.astype(np.uint8), np.ones((2 * px(1.0) + 1,) * 2, np.uint8)) > 0
    far = cv2.dilate(R.astype(np.uint8), np.ones((2 * px(3.0) + 1,) * 2, np.uint8)) > 0
    gc = np.full(R.shape, cv2.GC_PR_BGD, np.uint8)
    gc[R] = cv2.GC_PR_FGD
    gc[core] = cv2.GC_FGD
    gc[~far] = cv2.GC_BGD
    bgd, fgd = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(bgr, gc, None, bgd, fgd, 6, cv2.GC_INIT_WITH_MASK)
    S = (gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD)
    iou = float((R & S).sum() / max((R | S).sum(), 1))
    # 2. edge offsets along the outward normal
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)[..., 0].astype(np.float32)
    g = cv2.GaussianBlur(lab, (0, 0), 0.5)
    gy, gx = np.gradient(g)
    G = np.hypot(gx, gy)
    cnts, _ = cv2.findContours(R.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    edges = M.facets["edges"]
    samples = []
    step = max(1, px(0.3))
    ts = np.arange(-a.search, a.search + 1e-9, 0.05)
    for cnt in cnts:
        pts = cnt[:, 0, :].astype(float)                                     # (col,row)
        if len(pts) < 20:
            continue
        k = 5
        sm = np.stack([np.convolve(np.r_[pts[-k:, i], pts[:, i], pts[:k, i]], np.ones(2 * k + 1) / (2 * k + 1), "valid")[:len(pts)]
                       for i in range(2)], axis=1)
        for i in range(0, len(pts), step):
            t = sm[(i + 3) % len(sm)] - sm[(i - 3) % len(sm)]
            n = np.array([t[1], -t[0]])
            if np.hypot(*n) < 1e-9:
                continue
            n /= np.hypot(*n)
            c0 = np.round(pts[i]).astype(int)
            # outward: the side where the mask is empty
            probe = np.round(pts[i] + n * 3).astype(int)
            if 0 <= probe[1] < R.shape[0] and 0 <= probe[0] < R.shape[1] and R[probe[1], probe[0]]:
                n = -n
            q = pts[i][None] + (ts / m)[:, None] * n[None]                   # pixel coords of the profile
            prof = cv2.remap(G, q[:, 0].astype(np.float32).reshape(1, -1) + 0.5 - 0.5, q[:, 1].astype(np.float32).reshape(1, -1),
                             cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[0]
            j = int(np.argmax(prof))
            ok = prof[j] >= 2.5 * max(np.median(prof), 1e-3) and prof[j] >= 6.0
            # x east, y north of the sample (model frame) and its outward normal in that frame
            mx, my = x0 + (pts[i][0] + 0.5) * m, y0 - (pts[i][1] + 0.5) * m
            nm = (n[0], -n[1])
            samples.append({"x": mx, "y": my, "nx": nm[0], "ny": nm[1], "off": float(ts[j]) if ok else None,
                            "side": side_of(*nm), "kind": nearest_kind(edges, mx, my)})
    have = [s for s in samples if s["off"] is not None]
    # 3. best uniform shift (the aerial's edge relative to the model, east/north metres)
    best = (0.0, 0.0, -1.0)
    if have:
        offs = np.array([s["off"] for s in have])
        N = np.array([[s["nx"], s["ny"]] for s in have])
        for dx in np.arange(-2.5, 2.5001, 0.05):
            for dy in np.arange(-2.5, 2.5001, 0.05):
                r = offs - (N @ np.array([dx, dy]))
                score = -float(np.median(np.abs(r)))
                if score > best[2] or best[2] < -1e8:
                    best = (dx, dy, score)
        if best[2] == -1.0:
            best = (0.0, 0.0, -float(np.median(np.abs(offs))))
        dx, dy = best[0], best[1]
        for s in have:
            s["off_shifted"] = s["off"] - (s["nx"] * dx + s["ny"] * dy)
    else:
        dx = dy = 0.0

    def stats(sel, key):
        v = np.array([s[key] for s in sel if s.get(key) is not None])
        if not len(v):
            return {"n": 0}
        return {"n": int(len(v)), "median_abs_m": round(float(np.median(np.abs(v))), 3), "p90_abs_m": round(K.percentile(np.abs(v), 90), 3),
                "median_signed_m": round(float(np.median(v)), 3)}
    per_side = {sd: {"raw": stats([s for s in have if s["side"] == sd], "off"),
                     "shift_removed": stats([s for s in have if s["side"] == sd], "off_shifted")} for sd in "NESW"}
    per_kind = {kd: {"raw": stats([s for s in have if s["kind"] == kd], "off"),
                     "shift_removed": stats([s for s in have if s["kind"] == kd], "off_shifted")} for kd in ("eave", "rake", "flashing", "other")}
    allst = {"raw": stats(have, "off"), "shift_removed": stats(have, "off_shifted")}
    med = allst["shift_removed"].get("median_abs_m", float("nan"))
    verdict = "PASS" if (med <= 0.30 and iou >= 0.90) else ("WARN" if med <= 1.0 else "FAIL")
    res = {"model": a.model, "variant": M.key, "camera": cam_name, "gsd_m": m, "grid": {"x0": x0, "y0": y0, "size": cam["size"]},
           "aerial": a.aerial or "NAIP 2025 (public)", "naip": info or None, "mask_iou": round(iou, 4),
           "render_roof_m2": round(float(R.sum() * m * m), 1), "aerial_mask_m2": round(float(S.sum() * m * m), 1),
           "samples": len(samples), "samples_with_edge": len(have), "best_shift_m": {"east": round(dx, 2), "north": round(dy, 2),
                                                                                  "length": round(math.hypot(dx, dy), 2)},
           "all": allst, "per_side": per_side, "per_kind": per_kind, "verdict": verdict}
    K.write_json(os.path.join(out, "outline_check.json"), res)
    # overlay
    sc = 4 if cam["size"][0] < 300 else 2
    big = cv2.resize(bgr, None, fx=sc, fy=sc, interpolation=cv2.INTER_CUBIC)
    cv2.drawContours(big, [(c * sc).astype(np.int32) for c in cnts], -1, (0, 0, 255), 1)
    sc_cnt, _ = cv2.findContours(S.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(big, [(c * sc).astype(np.int32) for c in sc_cnt], -1, (255, 160, 0), 1)
    for s in have:
        col, row = (s["x"] - x0) / m - 0.5, (y0 - s["y"]) / m - 0.5
        px_, py_ = col + (s["nx"] * s["off"]) / m, row - (s["ny"] * s["off"]) / m
        cv2.circle(big, (int(px_ * sc), int(py_ * sc)), 2, (0, 255, 255), -1)
    cv2.imwrite(os.path.join(out, "outline_overlay.png"), big)
    print(f"\n== {a.model} ({M.key}) outline vs aerial [{verdict}]  grid {cam_name} {m:.3f} m/px  aerial: {res['aerial']}")
    print(f"mask IoU {iou:.3f} (render {res['render_roof_m2']} m2, aerial mask {res['aerial_mask_m2']} m2); edge found at {len(have)}/{len(samples)} samples")
    print(f"best uniform shift of the aerial edge: east {dx:+.2f} m, north {dy:+.2f} m ({math.hypot(dx, dy):.2f} m)")
    rows = [[k, v["raw"].get("n", 0), v["raw"].get("median_abs_m", "-"), v["raw"].get("p90_abs_m", "-"), v["shift_removed"].get("median_abs_m", "-"),
             v["shift_removed"].get("p90_abs_m", "-")] for k, v in [("all", allst)] + list(per_side.items()) + list(per_kind.items())]
    rows = [[r[0], r[1], r[2], r[3], r[4], r[5]] for r in rows]
    print(K.md_table([[("all" if r[0] == "all" else (("side " + r[0]) if r[0] in "NESW" and len(r[0]) == 1 else "kind " + r[0]))] + r[1:] for r in rows],
                     ["group", "n", "median |off| m", "p90 |off| m", "median after shift", "p90 after shift"]))
    return 0 if verdict != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
