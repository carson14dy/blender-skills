"""Montana State Plane (NAD83(2011) / Montana, EPSG 6514) in plain numpy, plus the grid-to-true-north angle.

Montana's state plane is a Lambert conformal conic with two standard parallels (45 and 49 N), origin
44.25 N and 109.5 W, false easting 600 000 m. EPSG 6514 and Esri 103093 are this system in metres (the
state's raster services and the lidar building footprints use it; the footprint layer's description says
"international feet", but the layer returns metres). Same ellipsoid as `proj.py` (GRS80); NAD83(2011) and
WGS84 are treated as the same datum, a shift of about 1 m that the pipeline measures per house.

`convergence_deg` is the angle between grid north and true north. At Missoula it is about -3.3 degrees:
    true azimuth = grid azimuth + convergence_deg
so a plane that faces grid azimuth 180 faces true azimuth 176.7.
"""
import numpy as np

_A = 6378137.0
_F = 1 / 298.257222101
_E = np.sqrt(_F * (2 - _F))
_PHI1, _PHI2, _PHI0 = np.radians(45.0), np.radians(49.0), np.radians(44.25)
_LON0 = np.radians(-109.5)
_FE, _FN = 600000.0, 0.0


def _m(phi):
    s = np.sin(phi)
    return np.cos(phi) / np.sqrt(1 - _E**2 * s * s)


def _t(phi):
    s = np.sin(phi)
    return np.tan(np.pi / 4 - phi / 2) / ((1 - _E * s) / (1 + _E * s)) ** (_E / 2)


_N = (np.log(_m(_PHI1)) - np.log(_m(_PHI2))) / (np.log(_t(_PHI1)) - np.log(_t(_PHI2)))
_FF = _m(_PHI1) / (_N * _t(_PHI1) ** _N)
_RHO0 = _A * _FF * _t(_PHI0) ** _N
CONE_CONSTANT = float(_N)


def lonlat_to_mt(lon, lat):
    """Degrees -> EPSG 6514 easting, northing in metres."""
    lon = np.radians(np.asarray(lon, float))
    lat = np.radians(np.asarray(lat, float))
    rho = _A * _FF * _t(lat) ** _N
    th = _N * (lon - _LON0)
    return _FE + rho * np.sin(th), _FN + _RHO0 - rho * np.cos(th)


def mt_to_lonlat(x, y):
    """EPSG 6514 metres -> longitude, latitude in degrees."""
    xp = np.asarray(x, float) - _FE
    yp = _RHO0 - (np.asarray(y, float) - _FN)
    rho = np.sign(_N) * np.hypot(xp, yp)
    th = np.arctan2(np.sign(_N) * xp, np.sign(_N) * yp)
    t = (rho / (_A * _FF)) ** (1 / _N)
    phi = np.pi / 2 - 2 * np.arctan(t)
    for _ in range(8):
        es = _E * np.sin(phi)
        phi = np.pi / 2 - 2 * np.arctan(t * ((1 - es) / (1 + es)) ** (_E / 2))
    return np.degrees(th / _N + _LON0), np.degrees(phi)


def convergence_deg(lon):
    """Grid north minus true north, degrees (negative west of 109.5 W). true azimuth = grid azimuth + this."""
    return float(np.degrees(_N * (np.radians(lon) - _LON0)))


def webmerc_to_lonlat(x, y):
    from .proj import webmerc_to_lonlat as f
    return f(x, y)


def lonlat_to_webmerc(lon, lat):
    from .proj import lonlat_to_webmerc as f
    return f(lon, lat)


def grid_scale(lat_deg):
    """Point scale factor k of the state plane at a latitude: grid distance over distance on the ellipsoid (about 0.99940 at Missoula). Grid
    metres are not ground metres: ground distance = grid distance / (k * elevation factor)."""
    lat = np.radians(np.asarray(lat_deg, float))
    rho = _A * _FF * _t(lat) ** _N
    return float(_N * rho / (_A * _m(lat)))


def ellipsoid_radii(lat_deg):
    """(N, M): prime-vertical and meridian radii of curvature at a latitude, metres."""
    s2 = np.sin(np.radians(lat_deg)) ** 2
    e2 = _E ** 2
    return float(_A / np.sqrt(1 - e2 * s2)), float(_A * (1 - e2) / (1 - e2 * s2) ** 1.5)


MEAN_RADIUS_M = 6371000.0


def elevation_factor(h_m):
    """Sea-level to ground factor: ground distances are longer than sea-level ones by (R + h) / R; this is R / (R + h), about 0.99985 at 970 m."""
    return MEAN_RADIUS_M / (MEAN_RADIUS_M + float(h_m))
