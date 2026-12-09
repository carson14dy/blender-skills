import json, os, sys, math
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import numpy as np
import geo
import outline as ol

ROOT = os.path.join(os.path.dirname(__file__), "..")


def test_geo_roundtrips():
    x, y = 3.2, -7.7
    px, py = geo.local_to_mosaic(x, y)
    assert np.allclose(geo.mosaic_to_local(px, py), (x, y), atol=1e-9)
    gx, gy = geo.local_to_grid(x, y)
    assert np.allclose(geo.grid_to_local(gx, gy), (x, y), atol=1e-9)
    # one pixel is 5.107 cm on the ground
    a = geo.mosaic_to_local(100, 100)
    b = geo.mosaic_to_local(101, 100)
    assert abs(math.hypot(b[0] - a[0], b[1] - a[1]) - 0.05107) < 1e-4
    # grid north is 3.317 deg west of true north: a point 100 m true north is east of... grid easting changes by +100*sin(+3.317)? check sign convention
    gx, gy = geo.local_to_grid(0, 100)
    assert gx - geo.GRID_ORIGIN_6514[0] > 0 and abs(math.hypot(gx - geo.GRID_ORIGIN_6514[0], gy - geo.GRID_ORIGIN_6514[1]) - 100) < 1e-6


def _rect_lines(h=3.0, se=0.0):
    def L(p, u):
        u = np.array(u, float)
        u /= np.hypot(*u)
        return {"p": np.array(p, float), "u": u, "n": np.array([-u[1], u[0]]), "se_off_m": se, "se_ang": 0.0, "h": h}
    return {"S": L((0, 0), (1, 0)), "E": L((10, 0), (0, 1)), "N": L((10, 6), (-1, 0)), "W": L((0, 6), (0, -1))}


def test_rectangle_area_and_lengths():
    lines = _rect_lines()
    pairs = [("W", "S"), ("S", "E"), ("E", "N"), ("N", "W")]
    r = ol.propagate(lines, pairs, sigma_a=(0, 0), n=50, sys_off_m=0.0, h_sigma=0.0)
    assert abs(r["area"] - 60.0) < 1e-9
    assert np.allclose(sorted(r["lengths"]), [6, 6, 10, 10])


def test_lean_translates_equal_heights_and_changes_area_with_height_gradient():
    lines = _rect_lines(h=3.0)
    pairs = [("W", "S"), ("S", "E"), ("E", "N"), ("N", "W")]
    a = ol.propagate(lines, pairs, a_hat=(0.2, -0.1), sigma_a=(0, 0), n=10, sys_off_m=0.0, h_sigma=0.0)
    assert abs(a["area"] - 60.0) < 1e-9            # equal heights: pure shift, same area
    V = a["vertices"]
    assert np.allclose(V[0], np.array([0, 0]) - 3.0 * np.array([0.2, -0.1]))
    lines["N"]["h"] = 5.0                          # the north edge sits higher: its image moves more, so the corrected depth changes
    b = ol.propagate(lines, pairs, a_hat=(0.0, 0.1), sigma_a=(0, 0), n=10, sys_off_m=0.0, h_sigma=0.0)
    assert abs(b["area"] - 60.0) > 1.0


def test_monte_carlo_sd_matches_theory():
    lines = _rect_lines(h=0.0, se=0.0)
    pairs = [("W", "S"), ("S", "E"), ("E", "N"), ("N", "W")]
    r = ol.propagate(lines, pairs, sigma_a=(0, 0), n=3000, sys_off_m=0.1, h_sigma=0.0, seed=5)
    # each of 4 independent offsets ~0.1 m: length sd = sqrt(2)*0.1 for a side bounded by two perpendicular lines... side S has ends set by W and E offsets
    assert 0.12 < r["lengthsSd"][0] < 0.16, r["lengthsSd"]


def test_committed_2023_trace_is_epsg6514_and_consistent():
    p = os.path.join(ROOT, "office", "traces", "city-2023-04-15.geojson")
    gj = json.load(open(p))
    assert gj["crs"]["properties"]["name"].endswith("EPSG::6514")
    poly = [f for f in gj["features"] if f["properties"]["kind"] == "roofOutline"][0]
    ring = np.array(poly["geometry"]["coordinates"][0])
    x, y = ring[:-1, 0], ring[:-1, 1]
    area = 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    assert abs(area - poly["properties"]["planAreaM2"]) < 0.05
    assert 200 < poly["properties"]["planAreaM2"] < 300
