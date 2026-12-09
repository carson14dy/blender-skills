"""Which measurement path a Montana address gets: the valley-floor desk estimate, or a 3DEP point-cloud town.

The plan (section 4.1) lists the towns whose public USGS 3DEP point clouds make a better measurement than the 2019
state raster. For an address inside one of them the desk estimate is not the right tool; `route` says so, and
`roof.py desk` stops with that message unless `--force-desk` is given.

`access` says how the point cloud is reached: "ept" = public streaming copy on the USGS bucket (the existing EPT reader
works), "tiles" = LAZ tiles on the USGS download service only (about 14 MB each, no streaming copy). The point-cloud
fit for Montana towns is NOT wired into this skill yet (the existing lidar path is built on the Sioux Falls city solid);
references/missoula.md lists what is missing.
"""
import math

# name, lon, lat, radius km, flights, access
TOWNS_3DEP = (
    ("Florence", -114.0750, 46.6350, 4, "2019-2020", "tiles"),
    ("Stevensville", -114.0900, 46.5100, 4, "2019-2020", "tiles"),
    ("Hamilton", -114.1600, 46.2470, 6, "2019-2020", "tiles"),
    ("Philipsburg", -113.2970, 46.3330, 4, "2019-2020", "tiles"),
    ("Seeley Lake", -113.4800, 47.1800, 5, "2021-2022", "ept"),
    ("Polson", -114.1600, 47.6930, 5, "2021-2022", "ept"),
    ("Kalispell", -114.3130, 48.1920, 8, "2021-2022", "ept"),
    ("Superior", -114.8890, 47.1930, 4, "2022", "ept"),
    ("Butte", -112.5350, 46.0040, 9, "2022", "ept"),
    ("Helena", -112.0390, 46.5930, 9, "2022", "ept"),
    ("Ronan", -114.1020, 47.5270, 4, "2018", "ept"),
    ("St Ignatius", -114.0980, 47.3150, 3, "2018", "ept"),
)
# the Missoula valley floor: the 2019 state raster and the 2026 city aerial both cover it
VALLEY = (
    ("Missoula", -114.0000, 46.8700, 11), ("Lolo", -114.0835, 46.7527, 4),
    ("Frenchtown", -114.2280, 47.0150, 4), ("Bonner", -113.8680, 46.8960, 3),
)


def _km(lon1, lat1, lon2, lat2):
    dx = (lon2 - lon1) * 111.32 * math.cos(math.radians((lat1 + lat2) / 2))
    dy = (lat2 - lat1) * 110.57
    return math.hypot(dx, dy)


def route(lon, lat):
    """-> dict(path, town, distanceKm, ...). path is 'point-cloud' inside a 3DEP town, 'desk' in the valley floor, else 'outside'."""
    for name, tlon, tlat, r, years, access in TOWNS_3DEP:
        d = _km(lon, lat, tlon, tlat)
        if d <= r:
            return {"path": "point-cloud", "town": name, "distanceKm": round(d, 1), "flights": years, "access": access}
    best = None
    for name, tlon, tlat, r in VALLEY:
        d = _km(lon, lat, tlon, tlat)
        if d <= r and (best is None or d < best[1]):
            best = (name, d)
    if best:
        return {"path": "desk", "town": best[0], "distanceKm": round(best[1], 1)}
    return {"path": "outside", "town": None, "distanceKm": None}


def message(r):
    if r["path"] == "point-cloud":
        how = ("a streaming copy on the USGS bucket (the EPT reader works)" if r["access"] == "ept"
               else "LAZ tiles on the USGS download service (about 14 MB each, no streaming copy)")
        return ("%s is covered by USGS 3DEP point clouds (flown %s: %s). Use the point-cloud path there: it is better than the "
                "2019 surface raster. That path is not wired for Montana towns in this skill yet (references/missoula.md, section Towns). "
                "Run with --force-desk to get the raster desk estimate anyway." % (r["town"], r["flights"], how))
    if r["path"] == "outside":
        return ("This point is outside the Missoula valley floor (Missoula, Lolo, Frenchtown, Bonner) and the 3DEP towns. The 2019 state raster may "
                "cover it at 1 m instead of 3 ft; the desk estimate would be coarser than the label says. Use --force-desk to try, and check the cell size in the report.")
    return None
