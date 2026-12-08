#!/usr/bin/env python3
"""Make web-ready logos: only .png .jpg .svg are served, rasters are at most 96 px high.
Usage: python3 -I make_logos.py SRC_DIR [SRC_DIR ...] OUT_DIR
.ico/.webp/.gif -> png; big png/jpg -> resized; small clean svg copied; heavy svg (> 60 KB) listed in
OUT_DIR/needs_raster.txt for the Chromium step (render_svgs.js)."""
import os, sys, shutil
from PIL import Image

H = 96
*srcs, out = sys.argv[1:]
os.makedirs(out, exist_ok=True)
heavy = []
for src in srcs:
    for fn in sorted(os.listdir(src)):
        base, ext = os.path.splitext(fn)
        ext = ext.lower()
        p = os.path.join(src, fn)
        if ext == '.svg':
            if os.path.getsize(p) > 60000:
                heavy.append(fn)
            else:
                shutil.copy(p, os.path.join(out, fn))
            continue
        if ext not in ('.png', '.jpg', '.jpeg', '.webp', '.ico', '.gif'):
            continue
        im = Image.open(p)
        im.load()
        has_alpha = im.mode in ('RGBA', 'LA', 'P') and 'transparency' in im.info or im.mode in ('RGBA', 'LA')
        if ext in ('.jpg', '.jpeg') and not has_alpha:
            im = im.convert('RGB')
            if im.height > H:
                im = im.resize((max(1, round(im.width * H / im.height)), H), Image.LANCZOS)
            im.save(os.path.join(out, base + '.jpg'), quality=85, optimize=True)
        else:
            im = im.convert('RGBA')
            if im.height > H:
                im = im.resize((max(1, round(im.width * H / im.height)), H), Image.LANCZOS)
            q = im.quantize(colors=128, method=Image.FASTOCTREE)  # logos are flat colour: palette PNG is 3-4x smaller
            q.save(os.path.join(out, base + '.png'), optimize=True)
if heavy:
    with open(os.path.join(out, 'needs_raster.txt'), 'w') as f:
        f.write('\n'.join(heavy) + '\n')
    print('heavy svg, rasterise with Chromium:', heavy)
print('wrote', len(os.listdir(out)), 'files to', out)

# second pass: shrink PNGs written by the Chromium step too
