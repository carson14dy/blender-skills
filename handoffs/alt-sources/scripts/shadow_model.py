"""Forward ground-shadow of the measured roof, to compare with the shadow seen in an aerial.

The shadow of a solid prism under a roof is, in plan, the union of every roof face swept along the sun ray down to the
ground: the face itself, the face moved to the ground by its height z / tan(el) away from the sun, and the
parallelogram each edge sweeps. The roof faces are the measure lane's roof.json planes (local x east, y north, z above
ground, metres). `k` scales every height (1.0 = the 2019 lidar heights), so fitting k to the shadow edge in the image
gives an independent height ratio.
"""
import math
from shapely.geometry import Polygon
from shapely.ops import unary_union


def shift(az_deg, el_deg, z):
    """Plan offset (dx, dy) of a point at height z: away from the sun."""
    d = z / math.tan(math.radians(el_deg))
    return -d * math.sin(math.radians(az_deg)), -d * math.cos(math.radians(az_deg))


def swept(poly3, az, el, k=1.0):
    """Plan region swept by one planar polygon [(x, y, z), ...] moving along the sun ray to the ground."""
    pts = [(x, y, z * k) for x, y, z in poly3]
    top = [(x, y) for x, y, _ in pts]
    low = [(x + shift(az, el, z)[0], y + shift(az, el, z)[1]) for x, y, z in pts]
    parts = [Polygon(top).buffer(0), Polygon(low).buffer(0)]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        q = Polygon([top[i], top[j], low[j], low[i]])
        parts.append(q.buffer(0))
    return unary_union(parts)


def ground_shadow(planes3, az, el, k=1.0):
    """Union of the swept regions of all faces (plan footprint included)."""
    return unary_union([swept(p, az, el, k) for p in planes3])


def shadow_only(planes3, az, el, k=1.0):
    foot = unary_union([Polygon([(x, y) for x, y, _ in p]).buffer(0) for p in planes3])
    return ground_shadow(planes3, az, el, k).difference(foot)
