"""Frames and pixel <-> ground conversions for the Rooftec office (2238 42nd St, Missoula).

Pure python + numpy (no pyproj), so the tests run offline.

Frames
  mosaic px : City tile mosaic at XYZ level 21 whose top-left tile is (COL0, ROW0); x right, y down. A fitted coordinate is
              in pixel-centre units (an integer is the centre of that pixel); continuous tile coordinates are fit + 0.5.
  local     : metres, x true east, y true north, origin = the state address point (ORIGIN_LONLAT). The aerial is placed in it
              with MERC_SHIFT, the Web Mercator offset between "NAD83(2011) read as WGS84" and where the state server draws
              the same point (measured on 64 footprint corners of the 2019 lidar footprints, SD 1e-5 m; the aerial agrees
              with the server's answer). This is the measure lane's convention (mt_sources.LocalFrame).
  EPSG:6514 : NAD83(2011) / Montana (m), grid north = true north + GRID_CONV_DEG (negative: grid north is west of true north).
"""
import math
import numpy as np

ORIGIN_LONLAT = (-114.0348359, 46.8294329)
GRID_ORIGIN_6514 = (254403.98655757227, 296634.36360395234)   # EPSG:6514 position of the origin
GRID_CONV_DEG = -3.317251524235384
MERC_ORIGIN_XY = (-12694299.865082514, 5914277.484650014)      # Web Mercator position of the origin (NAD83(2011) read as WGS84)
MERC_SHIFT = (-1.4703707629814744, 1.046978150960058)          # metres, applied to Mercator positions of the aerial
R_EARTH = 6378137.0
LAT0 = ORIGIN_LONLAT[1]
MERC_K = 1.0 / math.cos(math.radians(LAT0))                    # Mercator metres per ground metre at the office
Z21_MERC_PX = 2 * math.pi * R_EARTH / (256 * 2 ** 21)         # Mercator metres per pixel at level 21
GROUND_PX_M = Z21_MERC_PX / MERC_K                              # ground metres per pixel (0.05107)
COL0, ROW0 = 384272, 739075                                     # top-left tile of the 1536-px window
CROP_ORIGIN = (371, 379)                                        # 760-px analysis crop inside the window


def tile_origin_merc(col, row, level=21):
    half = math.pi * R_EARTH
    size = 2 * half / 2 ** level
    return -half + col * size, half - row * size


def mosaic_to_local(px, py, fit_centres=True):
    """Mosaic pixel(s) -> local metres (x east, y north). px, py in fit (pixel-centre) units unless fit_centres=False."""
    px = np.asarray(px, float)
    py = np.asarray(py, float)
    if fit_centres:
        px, py = px + 0.5, py + 0.5
    ox, oy = tile_origin_merc(COL0, ROW0)
    mx = ox + px * Z21_MERC_PX
    my = oy - py * Z21_MERC_PX
    return (mx - MERC_ORIGIN_XY[0] - MERC_SHIFT[0]) / MERC_K, (my - MERC_ORIGIN_XY[1] - MERC_SHIFT[1]) / MERC_K


def local_to_mosaic(x, y, fit_centres=True):
    ox, oy = tile_origin_merc(COL0, ROW0)
    mx = np.asarray(x, float) * MERC_K + MERC_ORIGIN_XY[0] + MERC_SHIFT[0]
    my = np.asarray(y, float) * MERC_K + MERC_ORIGIN_XY[1] + MERC_SHIFT[1]
    px = (mx - ox) / Z21_MERC_PX
    py = (oy - my) / Z21_MERC_PX
    return (px - 0.5, py - 0.5) if fit_centres else (px, py)


def local_to_grid(x, y):
    """Local (true east/north) -> EPSG:6514 easting/northing."""
    c, s = math.cos(math.radians(GRID_CONV_DEG)), math.sin(math.radians(GRID_CONV_DEG))
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    return GRID_ORIGIN_6514[0] + x * c - y * s, GRID_ORIGIN_6514[1] + x * s + y * c


def grid_to_local(gx, gy):
    c, s = math.cos(math.radians(GRID_CONV_DEG)), math.sin(math.radians(GRID_CONV_DEG))
    dx = np.asarray(gx, float) - GRID_ORIGIN_6514[0]
    dy = np.asarray(gy, float) - GRID_ORIGIN_6514[1]
    return dx * c + dy * s, -dx * s + dy * c


def load_raster(path, x_left_cells=278200, y_bottom_cells=324379, ps=0.9144):
    """The state 3-ft raster tile (row 0 = north) -> (array, cell-centre local x[col], local y[row])."""
    from PIL import Image
    a = np.array(Image.open(path), dtype=np.float32)
    a = np.where(np.abs(a) > 1e6, np.nan, a)
    ny, nx = a.shape
    gx = (x_left_cells + np.arange(nx) + 0.5) * ps
    gy = (y_bottom_cells + ny - np.arange(ny) - 0.5) * ps
    GX, GY = np.meshgrid(gx, gy)
    X, Y = grid_to_local(GX, GY)
    return a, X, Y
