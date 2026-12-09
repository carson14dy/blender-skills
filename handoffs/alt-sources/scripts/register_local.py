"""Pixel <-> local-metre mapping for a z21 aerial mosaic, found by matching the measure lane's own aerial.jpg.

The measure lane's roof.json says: local x = x0 + col*mPerPx, local y = y0 - row*mPerPx for its 345-px aerial.jpg
(City 2026, level 20). Our z21 mosaic of the same service is exactly twice as fine, so upsample aerial.jpg by 2 and
find it in the mosaic by normalised cross-correlation (FFT). The best peak gives the mosaic pixel of the aerial's
top-left corner; every later mapping (pixel -> local metres) follows with no datum guesswork.
"""
import json
import numpy as np
from PIL import Image


def ncc_locate(big, small):
    """(row, col, peak) where `small` best matches inside `big` (both 2-D float arrays), normalised x-correlation."""
    H, W = big.shape
    h, w = small.shape
    s = (small - small.mean()) / (small.std() + 1e-9)
    F = np.fft.rfft2
    n = h * w
    # sliding mean and variance of big via integral images
    ii = np.pad(big, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    ii2 = np.pad(big * big, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    def box(a):
        return a[h:, w:] - a[:-h, w:] - a[h:, :-w] + a[:-h, :-w]
    mean = box(ii) / n
    var = np.maximum(box(ii2) / n - mean ** 2, 1e-9)
    pad = np.zeros_like(big)
    pad[:h, :w] = s
    corr = np.fft.irfft2(F(big) * np.conj(F(pad)), s=big.shape)[: H - h + 1, : W - w + 1]
    score = corr / (n * np.sqrt(var))
    r, c = np.unravel_index(int(np.argmax(score)), score.shape)
    return int(r), int(c), float(score[r, c])


def register(mosaic_path, aerial_path, roof_json_path):
    rj = json.load(open(roof_json_path))["aerial"]
    mos = np.asarray(Image.open(mosaic_path).convert("L"), float)
    a = Image.open(aerial_path).convert("L")
    a2 = np.asarray(a.resize((a.width * 2, a.height * 2), Image.LANCZOS), float)
    r, c, peak = ncc_locate(mos, a2)
    m = rj["mPerPx"] / 2.0         # local metres per mosaic pixel
    # mosaic pixel (px, py) -> local: x = x0 + (px - c) * m, y = y0 - (py - r) * m
    return {"x0": rj["x0"] - c * m, "y0": rj["y0"] + r * m, "mPerPx": m, "peak": peak, "match_col": c, "match_row": r}


def to_local(reg, px, py):
    return reg["x0"] + px * reg["mPerPx"], reg["y0"] - py * reg["mPerPx"]


def to_pixel(reg, x, y):
    return (x - reg["x0"]) / reg["mPerPx"], (reg["y0"] - y) / reg["mPerPx"]
