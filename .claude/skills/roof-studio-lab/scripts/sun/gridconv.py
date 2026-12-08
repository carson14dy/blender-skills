#!/usr/bin/env python3
"""Grid convergence (grid north minus true north) for any location, general and not tied to one city.

Sign convention (same as rooftec-roof-measure proj.grid_convergence_deg): positive east of the
projection's central meridian; true north is grid north rotated clockwise by the convergence.

    python3 gridconv.py EPSG:32100 46.87 -113.99     # Montana State Plane (NAD83, Lambert), ~ -3.3 deg
    python3 gridconv.py UTM:14 43.5313 -96.8229      # UTM zone 14 (BLM 14N) -> 1.50 deg at the demo house
    python3 gridconv.py lcc:-109.5,45,49 46.87 -113.99
    python3 gridconv.py tm:-99 43.5313 -96.8229

A model that was fitted in a grid frame has `modelHeadingDeg = fitRotationFromGridDeg - convergence`
(align_house.py does this for Sioux Falls only: it needs the city's 3D solids). Use this module for any
other state plane or UTM zone. Convergence is exact for Lambert conformal conic (n * dLon) and a
third-order series for Transverse Mercator (error < 0.0001 deg within 3 deg of the central meridian).
"""
import math
import sys

A = 6378137.0
F = 1 / 298.257222101  # GRS80 / NAD83
E2 = F * (2 - F)
E = math.sqrt(E2)

# Named state-plane Lambert zones (NAD83): central meridian, standard parallels
LCC_ZONES = {
    "EPSG:32100": dict(name="NAD83 / Montana", lon0=-109.5, lat1=45.0, lat2=49.0),   # lat0 44.25
    "EPSG:32114": dict(name="NAD83 / South Dakota North", lon0=-100.0, lat1=44.4166667, lat2=45.6833333),
    "EPSG:32115": dict(name="NAD83 / South Dakota South", lon0=-100.3333333, lat1=42.8333333, lat2=44.4),
}


def lcc_convergence_deg(lat, lon, lon0, lat1, lat2):
    """Lambert conformal conic (two standard parallels) on GRS80: gamma = n (lon - lon0)."""
    def m(p):
        return math.cos(p) / math.sqrt(1 - E2 * math.sin(p) ** 2)

    def t(p):
        return math.tan(math.pi / 4 - p / 2) / ((1 - E * math.sin(p)) / (1 + E * math.sin(p))) ** (E / 2)
    p1, p2 = math.radians(lat1), math.radians(lat2)
    n = (math.log(m(p1)) - math.log(m(p2))) / (math.log(t(p1)) - math.log(t(p2)))
    return n * (lon - lon0)


def tm_convergence_deg(lat, lon, lon0):
    """Transverse Mercator: dLon sin(lat) (1 + dLon^2 cos^2(lat) (1 + 3 eta^2) / 3), dLon in radians."""
    p = math.radians(lat)
    dl = math.radians(lon - lon0)
    eta2 = E2 / (1 - E2) * math.cos(p) ** 2
    g = dl * math.sin(p) + dl ** 3 * math.sin(p) * math.cos(p) ** 2 * (1 + 3 * eta2) / 3
    return math.degrees(g)


def convergence_deg(crs, lat, lon):
    """crs: 'EPSG:32100' | 'EPSG:32164' | 'UTM:<zone>' | 'tm:<lon0>' | 'lcc:<lon0>,<lat1>,<lat2>'."""
    c = crs.strip()
    if c in LCC_ZONES:
        z = LCC_ZONES[c]
        return lcc_convergence_deg(lat, lon, z["lon0"], z["lat1"], z["lat2"])
    if c.upper() == "EPSG:32164":  # BLM 14N = UTM 14
        return tm_convergence_deg(lat, lon, -99.0)
    k, _, v = c.partition(":")
    k = k.lower()
    if k == "utm":
        return tm_convergence_deg(lat, lon, -183.0 + 6.0 * int(v))
    if k == "tm":
        return tm_convergence_deg(lat, lon, float(v))
    if k == "lcc":
        l0, l1, l2 = (float(x) for x in v.split(","))
        return lcc_convergence_deg(lat, lon, l0, l1, l2)
    raise ValueError("unknown grid CRS %r" % crs)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    print("%.4f" % convergence_deg(sys.argv[1], float(sys.argv[2]), float(sys.argv[3])))
