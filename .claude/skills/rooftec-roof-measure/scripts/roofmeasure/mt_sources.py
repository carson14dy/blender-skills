"""Public Missoula-area data for the desk estimate: endpoints, polite cached fetchers, a privacy filter.

Everything here is a free, login-free ArcGIS REST service, checked live on 2026-12-09 (see
references/missoula.md for the table). Every answer is cached under <house>/raw/ so a second run makes no
request. Uses `cityapi.Http`: 1 second between calls per host, 3 retries, no personal data in the User-Agent.

Frames: the state rasters and footprints are EPSG 6514 (Montana State Plane, metres, grid north). The city
aerial is Web Mercator (north-up). The pipeline works in a local frame (x true east, y true north, metres,
z up) so that azimuths come out true-north; `LocalFrame` converts.
"""
import io
import json
import math
import os
import re
import urllib.parse

import numpy as np

from . import mt_proj
from .cityapi import Http, LookupError_

MSL = "https://mslgis.mt.gov/arcgishosting/rest/services/GEOINFO"
RASTERS = {
    "dsm": MSL + "/LidarDigitalSurfaceModel/ImageServer",
    "dtm": MSL + "/LidarBareEarthDigitalElevationModel/ImageServer",
    "chm": MSL + "/LidarCanopyHeightModel/ImageServer",
}
FOOTPRINT_LAYER = MSL + "/LidarInventory/MapServer/3"        # state lidar building footprints (2019 flight)
GEOCODER = "https://gisservice.mt.gov/ArcGIS/rest/services/msdi_address_locator_geocode_v1/GeocodeServer/findAddressCandidates"
AERIAL_2026 = "https://tiles.arcgis.com/tiles/HfwHS0BxZBQ1E5DY/arcgis/rest/services/CityOfMissoulaAerial2026/MapServer/tile"
AERIAL_ITEM = "https://www.arcgis.com/sharing/rest/content/items/15547ba3496140538227bea74a8dc4f7"
PARCELS = "https://gis.missoulacounty.us/arcgis/rest/services/StateCadastral/State_Cadastral_Parcels/MapServer/0"
PROPERTY_API = "https://gis.missoulacounty.us/dev/propertyinfoapi/api/propertyinfo/GetByGeocode/"

NATIVE_PS = 0.9144               # 3 ft; the rasters' native cell, edges at multiples of 0.9144 m in EPSG 6514
LIDAR_YEAR = 2019
AERIAL_LEVEL = 20                # Web Mercator level 20 = 0.149 m per pixel = 0.102 m on the ground at 46.8 N
MERC_ORIGIN = 20037508.342787
MERC_RES0 = 156543.033928
FT_US = 1200.0 / 3937.0

ATTRIBUTION = ("Aerial: City of Missoula 2026. Surface model: Montana State Library lidar 2019 (3-ft). "
               "Footprint: Montana DNRC / State Library lidar building footprints. Not a survey.")

# fields the property record is allowed to keep; anything that could name a person is never read
PROPERTY_KEEP = {"Residentials": ("ResType", "YearBuilt", "StoryHeight", "RoofType", "SFLA"),
                 "Permits": ("Type", "Status", "IssueDate", "Description")}
_NAME_LIKE = re.compile(r"\b(mr|mrs|ms|owner|llc|inc|trust)\b", re.I)


class LocalFrame:
    """Local metres: x true east, y true north, origin at a lon/lat. z is left to the caller."""

    def __init__(self, lon0, lat0):
        self.lon0, self.lat0 = lon0, lat0
        self.gx0, self.gy0 = (float(v) for v in mt_proj.lonlat_to_mt(lon0, lat0))
        self.conv = mt_proj.convergence_deg(lon0)       # grid north minus true north (degrees)
        c, s = math.cos(math.radians(self.conv)), math.sin(math.radians(self.conv))
        # grid vector -> true vector: rotate by +conv (true azimuth = grid azimuth + conv, clockwise)
        self._r = np.array([[c, s], [-s, c]])
        self.mx0, self.my0 = (float(v) for v in mt_proj.lonlat_to_webmerc(lon0, lat0))
        self.merc_k = 1.0 / math.cos(math.radians(lat0))   # Web Mercator metres per ground metre
        self.merc_shift = (0.0, 0.0)   # Mercator metres to add to NAD83(2011)-as-WGS84 positions to line up with the aerial

    def from_grid(self, gx, gy):
        d = np.stack([np.asarray(gx, float) - self.gx0, np.asarray(gy, float) - self.gy0], -1)
        e = d @ self._r.T
        return e[..., 0], e[..., 1]

    def to_grid(self, x, y):
        d = np.stack([np.asarray(x, float), np.asarray(y, float)], -1)
        g = d @ self._r
        return g[..., 0] + self.gx0, g[..., 1] + self.gy0

    def from_merc(self, mx, my):
        return ((np.asarray(mx, float) - self.mx0 - self.merc_shift[0]) / self.merc_k,
                (np.asarray(my, float) - self.my0 - self.merc_shift[1]) / self.merc_k)

    def to_merc(self, x, y):
        return (np.asarray(x, float) * self.merc_k + self.mx0 + self.merc_shift[0],
                np.asarray(y, float) * self.merc_k + self.my0 + self.merc_shift[1])


def geocode(http, address, cache_dir):
    """Montana state address locator. Returns dict(lon, lat, matched, score, addrType)."""
    key = re.sub(r"[^a-z0-9]+", "-", address.lower()).strip("-")
    q = urllib.parse.urlencode({"SingleLine": address, "f": "json", "outFields": "Addr_type,City,Postal", "maxLocations": 3})
    raw = http.get_bytes(GEOCODER + "?" + q, os.path.join(cache_dir, "geocode-%s.json" % key))
    d = json.loads(raw.decode("utf-8"))
    cands = [c for c in d.get("candidates", []) if c.get("score", 0) >= 90]
    if not cands:
        raise LookupError_("address not found by the Montana address locator: %r (try --latlon)" % address)
    c = cands[0]
    return dict(lon=c["location"]["x"], lat=c["location"]["y"], matched=c["address"], score=c["score"],
                addrType=c["attributes"].get("Addr_type"))


def footprints_near(http, lon, lat, radius_m, cache_dir):
    """State lidar building footprints within a square of +-radius_m, rings in EPSG 6514 metres.
    Returns a list of dict(id, avgHeightFt, minLagFt, areaFt2, ring)."""
    gx, gy = (float(v) for v in mt_proj.lonlat_to_mt(lon, lat))
    q = urllib.parse.urlencode({"geometry": "%.2f,%.2f,%.2f,%.2f" % (gx - radius_m, gy - radius_m, gx + radius_m, gy + radius_m),
                                "geometryType": "esriGeometryEnvelope", "inSR": 6514, "spatialRel": "esriSpatialRelIntersects",
                                "outFields": "OBJECTID,AVG_HEIGHT,MIN_LAG,area_sq_ft", "returnGeometry": "true", "outSR": 6514, "f": "json"})
    raw = http.get_bytes(FOOTPRINT_LAYER + "/query?" + q, os.path.join(cache_dir, "footprints-%d-%d-%d.json" % (radius_m, round(gx), round(gy))))
    d = json.loads(raw.decode("utf-8"))
    if d.get("error"):
        raise LookupError_("footprint service error: %s" % d["error"].get("message"))
    out = []
    for f in d.get("features", []):
        rings = f["geometry"]["rings"]
        a = f["attributes"]
        out.append(dict(id=a["OBJECTID"], avgHeightFt=a["AVG_HEIGHT"], minLagFt=a["MIN_LAG"], areaFt2=a["area_sq_ft"],
                        rings=[np.array(r, float) for r in rings]))
    return out


def datum_shift(http, lon, lat, radius_m, cache_dir):
    """Web Mercator shift (dx, dy metres) between where we put a state-plane point (NAD83(2011) read as WGS84) and where
    the state's own server puts it when it reprojects to Web Mercator. The aerial lines up with the server's answer
    (a datum shift of about 1 to 2 m in Montana), so the aerial overlay and any trace on it use this shift. Taken as the
    median over all footprint corners in the query, so it also catches a bad footprint."""
    gx, gy = (float(v) for v in mt_proj.lonlat_to_mt(lon, lat))
    q = urllib.parse.urlencode({"geometry": "%.2f,%.2f,%.2f,%.2f" % (gx - radius_m, gy - radius_m, gx + radius_m, gy + radius_m),
                                "geometryType": "esriGeometryEnvelope", "inSR": 6514, "spatialRel": "esriSpatialRelIntersects",
                                "outFields": "OBJECTID", "returnGeometry": "true", "outSR": 3857, "f": "json"})
    raw = http.get_bytes(FOOTPRINT_LAYER + "/query?" + q, os.path.join(cache_dir, "footprints-3857-%d-%d-%d.json" % (radius_m, round(gx), round(gy))))
    d3 = json.loads(raw.decode("utf-8"))
    g6 = {f["id"]: f for f in footprints_near(http, lon, lat, radius_m, cache_dir)}
    dx, dy = [], []
    for f in d3.get("features", []):
        mine = g6.get(f["attributes"]["OBJECTID"])
        if not mine:
            continue
        ring3 = np.array(f["geometry"]["rings"][0], float)
        r6 = mine["rings"][0]
        if len(ring3) != len(r6):
            continue
        mx, my = mt_proj.lonlat_to_webmerc(*mt_proj.mt_to_lonlat(r6[:, 0], r6[:, 1]))
        dx.extend(ring3[:, 0] - mx)
        dy.extend(ring3[:, 1] - my)
    if not dx:
        return 0.0, 0.0, 0
    return float(np.median(dx)), float(np.median(dy)), len(dx)


def point_in_ring(px, py, ring):
    x, y = ring[:, 0], ring[:, 1]
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    cond = ((y > py) != (y2 > py)) & (px < (x2 - x) * (py - y) / (y2 - y + 1e-30) + x)
    return bool(np.count_nonzero(cond) % 2)


def pick_footprint(fps, lon, lat):
    """The footprint containing the point, else the nearest one within 15 m, else None."""
    gx, gy = (float(v) for v in mt_proj.lonlat_to_mt(lon, lat))
    for f in fps:
        if point_in_ring(gx, gy, f["rings"][0]):
            return f, 0.0
    best, bd = None, 1e9
    for f in fps:
        r = f["rings"][0]
        d = float(np.min(np.hypot(r[:, 0] - gx, r[:, 1] - gy)))
        if d < bd:
            best, bd = f, d
    return (best, bd) if best is not None and bd <= 15 else (None, bd)


def raster(http, kind, gx0, gy0, nx, ny, cache_dir):
    """Cells of the state 3-ft raster `kind` ('dsm', 'dtm', 'chm') in a block aligned to the native grid.
    (gx0, gy0) is the lower-left corner snapped down to a multiple of 0.9144 m. Returns (array[ny, nx] with
    row 0 = north, metres; x_left, y_top of the block in EPSG 6514)."""
    from PIL import Image
    ps = NATIVE_PS
    x0 = math.floor(gx0 / ps + 1e-9) * ps
    y0 = math.floor(gy0 / ps + 1e-9) * ps
    q = urllib.parse.urlencode({"bbox": "%.4f,%.4f,%.4f,%.4f" % (x0, y0, x0 + nx * ps, y0 + ny * ps), "bboxSR": 6514, "imageSR": 6514,
                                "size": "%d,%d" % (nx, ny), "format": "tiff", "pixelType": "F32",
                                "interpolation": "RSP_NearestNeighbor", "f": "image"})
    raw = http.get_bytes(RASTERS[kind] + "/exportImage?" + q,
                         os.path.join(cache_dir, "%s-%d_%d_%dx%d.tif" % (kind, round(x0 / ps), round(y0 / ps), nx, ny)))
    a = np.array(Image.open(io.BytesIO(raw)), dtype=np.float32)
    if a.shape != (ny, nx):
        raise LookupError_("raster %s came back %s, expected %s" % (kind, a.shape, (ny, nx)))
    a = np.where(np.abs(a) > 1e6, np.nan, a)    # the service writes a huge nodata value outside coverage
    return a, x0, y0 + ny * ps


def aerial(http, lon, lat, half_m, cache_dir, level=AERIAL_LEVEL):
    """Mosaic of City of Missoula 2026 aerial tiles covering +-half_m ground metres around lon/lat.
    Returns (PIL RGB image, georef dict(ox, oy, res)): Web Mercator coordinates of the image's top-left
    corner and metres per pixel (Mercator metres; ground metres = res * cos(lat))."""
    from PIL import Image
    res = MERC_RES0 / 2 ** level
    mx, my = (float(v) for v in mt_proj.lonlat_to_webmerc(lon, lat))
    k = 1.0 / math.cos(math.radians(lat))
    h = half_m * k
    c0, c1 = int((mx - h + MERC_ORIGIN) // (res * 256)), int((mx + h + MERC_ORIGIN) // (res * 256))
    r0, r1 = int((MERC_ORIGIN - (my + h)) // (res * 256)), int((MERC_ORIGIN - (my - h)) // (res * 256))
    img = Image.new("RGB", (256 * (c1 - c0 + 1), 256 * (r1 - r0 + 1)))
    for r in range(r0, r1 + 1):
        for c in range(c0, c1 + 1):
            raw = http.get_bytes("%s/%d/%d/%d" % (AERIAL_2026, level, r, c), os.path.join(cache_dir, "aerial-%d-%d-%d.jpg" % (level, r, c)))
            img.paste(Image.open(io.BytesIO(raw)).convert("RGB"), ((c - c0) * 256, (r - r0) * 256))
    return img, dict(ox=c0 * 256 * res - MERC_ORIGIN, oy=MERC_ORIGIN - r0 * 256 * res, res=res, level=level, tiles=[r0, r1, c0, c1])


def parcel_geocode(http, lon, lat, cache_dir):
    """Montana parcel geocode (17 digits) at a point from the county's copy of the state cadastral layer.
    Only the geocode and tax id are asked for: the layer has no owner fields, and we name them explicitly."""
    q = urllib.parse.urlencode({"geometry": "%.6f,%.6f" % (lon, lat), "geometryType": "esriGeometryPoint", "inSR": 4326,
                                "spatialRel": "esriSpatialRelIntersects", "outFields": "name,taxid", "returnGeometry": "false", "f": "json"})
    raw = http.get_bytes(PARCELS + "/query?" + q, os.path.join(cache_dir, "parcel.json"))
    feats = json.loads(raw.decode("utf-8")).get("features", [])
    return feats[0]["attributes"]["name"] if feats else None


def keep_property_fields(rec):
    """Reduce a county property answer to the allowed fields (no owners, parties, deeds, addresses, values)."""
    out = {"Residentials": [], "Permits": []}
    for part, fields in PROPERTY_KEEP.items():
        for row in rec.get(part) or []:
            kept = {k: row.get(k) for k in fields}
            if part == "Permits" and kept.get("Description"):
                d = str(kept["Description"])[:80]
                kept["Description"] = "" if _NAME_LIKE.search(d) else d
            out[part].append(kept)
    p = rec.get("Property") or {}
    out["TaxYear"] = p.get("TaxYear")
    out["LivUnits"] = p.get("LivUnits")
    return out


def property_record(http, geocode, cache_dir):
    """County property record reduced to year built, stories, roof type, floor area and permits.
    The raw answer (which has owner names) is never written to disk: only the filtered record is cached."""
    path = os.path.join(cache_dir, "property.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    q = urllib.parse.urlencode({"geocode": geocode, "getAll": "false", "getAddressAndPermit": "false"})
    if http.offline:
        raise LookupError_("offline and not cached: property record")
    raw = http.get_bytes(PROPERTY_API + "?" + q, None)
    d = json.loads(raw.decode("utf-8"))
    rec = d[0] if isinstance(d, list) and d else (d if isinstance(d, dict) else {})
    kept = keep_property_fields(rec)
    kept["geocode"] = geocode
    os.makedirs(cache_dir, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(kept, f, indent=1)
    return kept


def survey_predates(record, lidar_year=LIDAR_YEAR):
    """(flag, reasons): 'survey predates this building' when the record shows a build year after the 2019 flight
    or a permit for new construction, addition or remodel issued after it. Reroof permits do not count."""
    reasons = []
    for r in (record or {}).get("Residentials", []):
        y = r.get("YearBuilt")
        if y and y > lidar_year:
            reasons.append("year built %d" % y)
    for p in (record or {}).get("Permits", []):
        iy = int(str(p.get("IssueDate") or "0")[:4] or 0)
        t = (p.get("Type") or "").upper()
        desc = (p.get("Description") or "").upper()
        if iy > lidar_year and (any(w in t for w in ("NEW", "ADD", "REMODEL", "ALTER")) or "ADDITION" in desc or "REMODEL" in desc):
            reasons.append("%s permit %d" % (p.get("Type"), iy))
    return bool(reasons), reasons
