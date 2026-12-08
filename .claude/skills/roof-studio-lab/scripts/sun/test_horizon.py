#!/usr/bin/env python3
"""Checks horizon.py's geometry on synthetic terrain with hand-computable answers (no network)."""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import horizon as H

LAT, LON = 46.9, -114.0
COS0 = math.cos(math.radians(LAT))


def synthetic(terrain):
    """terrain(east_m, north_m) -> elevation. Replaces fetch_dem: same extent rules, no server."""
    def fake(lat0, lon0, half_m, px):
        w = px
        h = max(2, round(px * ((half_m / H.M_LAT) / (half_m / (H.M_LON0 * COS0)))))
        dlon_h, dlat_h = half_m / (H.M_LON0 * COS0), half_m / H.M_LAT
        dlon, dlat = 2 * dlon_h / w, 2 * dlat_h / h
        cols = lon0 - dlon_h + (np.arange(w) + 0.5) * dlon
        rows = lat0 + dlat_h - (np.arange(h) + 0.5) * dlat
        e = (cols[None, :] - lon0) * H.M_LON0 * COS0
        n = (rows[:, None] - lat0) * H.M_LAT
        e, n = np.broadcast_arrays(e, n)
        return terrain(e, n).astype(float), lon0 - dlon_h, lat0 + dlat_h, dlon, dlat, {}
    return fake


def run(terrain, height=0.0):
    H.fetch_dem = synthetic(terrain)
    prof, dist, ground, z_obs, _ = H.horizon_profile(LAT, LON, height)
    return prof, dist, ground


bad = 0
def check(name, got, want, tol):
    global bad
    ok = abs(got - want) <= tol
    bad += not ok
    print("%-58s got %7.3f want %7.3f  %s" % (name, got, want, "ok" if ok else "FAIL"))

# 1. flat ground: 0 everywhere
p, d, g = run(lambda e, n: np.full(e.shape, 500.0))
check("flat ground, max horizon (deg)", p.max(), 0.0, 0.01)

# 2. a wall 100 m high, 1000 m to the east (x > 1000): atan(100/1000) = 5.711 deg at azimuth 90
p, d, g = run(lambda e, n: 500.0 + 100.0 * (e > 1000))
check("100 m wall 1 km east: elevation at az 90", p[90], math.degrees(math.atan(100 / 1000)), 0.4)
check("   ... and at az 180 (nothing there)", p[180], 0.0, 0.01)
check("   ... and at az 270", p[270], 0.0, 0.01)
check("   distance to the wall at az 90 (m)", d[90], 1000, 15)

# 3. a 500 m ridge 20 km to the north (y > 20000): curvature drops it by (1-k) d^2 / 2R = 27.3 m
p, d, g = run(lambda e, n: 500.0 + 500.0 * (n > 20000))
want = math.degrees(math.atan2(500 - (1 - H.K_REFRACTION) * 20000 ** 2 / (2 * H.R_EARTH), 20000))
check("500 m ridge 20 km north: elevation at az 0 (curvature in)", p[0], want, 0.1)

# 4. observer 6 m up sees a bit less of the same 100 m wall
p, d, g = run(lambda e, n: 500.0 + 100.0 * (e > 1000), height=6.0)
check("same wall, observer 6 m above ground: az 90", p[90], math.degrees(math.atan(94 / 1000)), 0.4)

# 5. a narrow tower (60 m wide, 1 deg is ~17 m at 1 km, so it must not be skipped): +80 m tall at 1500 m south
p, d, g = run(lambda e, n: 500.0 + 80.0 * ((abs(e) < 30) & (n < -1500) & (n > -1560)))
check("narrow 80 m tower 1.5 km south: max over az 175..185", p[175:186].max(), math.degrees(math.atan(80 / 1530)), 0.6)

print("\n" + ("FAILED" if bad else "all horizon geometry checks passed"))
sys.exit(1 if bad else 0)
