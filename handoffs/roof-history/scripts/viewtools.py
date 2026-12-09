"""Zoom crops with a labelled pixel grid, for reading approximate vertices by eye (analysis only; images are never committed)."""
import numpy as np
from PIL import Image, ImageDraw


def zoom(img, x0, y0, w, h, scale=4, grid=20, overlay=None, out=None, label_color=(255, 255, 0)):
    """img: PIL RGB. Crop (x0,y0,w,h) in img pixels, upscale bicubic, draw grid lines every `grid` px labelled in img pixels.
    overlay: list of (kind, pts, colour) with kind 'line'|'poly'|'pts' in img pixel coordinates."""
    c = img.crop((x0, y0, x0 + w, y0 + h)).resize((w * scale, h * scale), Image.BICUBIC)
    d = ImageDraw.Draw(c, "RGBA")
    gx = (x0 // grid + 1) * grid
    while gx < x0 + w:
        X = (gx - x0) * scale
        d.line([(X, 0), (X, h * scale)], fill=(255, 255, 255, 70))
        d.text((X + 2, 2), str(gx), fill=label_color + (255,))
        gx += grid
    gy = (y0 // grid + 1) * grid
    while gy < y0 + h:
        Y = (gy - y0) * scale
        d.line([(0, Y), (w * scale, Y)], fill=(255, 255, 255, 70))
        d.text((2, Y + 2), str(gy), fill=label_color + (255,))
        gy += grid
    for kind, pts, col in (overlay or []):
        P = [((x - x0 + 0.5) * scale, (y - y0 + 0.5) * scale) for x, y in pts]
        if kind == "poly":
            d.line(P + [P[0]], fill=col + (255,), width=1)
        elif kind == "line":
            d.line(P, fill=col + (255,), width=1)
        else:
            for p in P:
                d.ellipse([p[0] - 2, p[1] - 2, p[0] + 2, p[1] + 2], outline=col + (255,))
    if out:
        c.convert("RGB").save(out, quality=90)
    return c
