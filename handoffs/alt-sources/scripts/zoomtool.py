"""Make an annotated zoom (grid labelled in the 760-px crop frame used by the analysis) of a cached aerial."""
import sys
from PIL import Image, ImageDraw
CX, CY, HALF = 751, 759, 380     # office pixel in the z21 mosaics and the half-size of the analysis crop

def zoom(year, centre, half, scale, out, step=10, cache="."):
    im = Image.open(f"{cache}/aerial_{year}_z21.png")
    x0, y0 = CX - HALF + centre[0] - half, CY - HALF + centre[1] - half
    c = im.crop((x0, y0, x0 + 2 * half, y0 + 2 * half)).resize((2 * half * scale, 2 * half * scale), Image.LANCZOS)
    d = ImageDraw.Draw(c)
    gx0 = centre[0] - half
    for g in range(gx0 - gx0 % step + step, centre[0] + half, step):
        X = (g - gx0) * scale; d.line([(X, 0), (X, c.height)], fill=(255, 255, 0), width=1); d.text((X + 2, 2), str(g), fill=(255, 255, 0))
    gy0 = centre[1] - half
    for g in range(gy0 - gy0 % step + step, centre[1] + half, step):
        Y = (g - gy0) * scale; d.line([(0, Y), (c.width, Y)], fill=(0, 255, 255), width=1); d.text((2, Y + 2), str(g), fill=(0, 255, 255))
    c.save(out)

if __name__ == "__main__":
    y, cx, cy, half, scale, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
    zoom(y, (cx, cy), half, scale, out)
