#!/usr/bin/env python3
"""Exact location for the Lab's sun and solar feature (step 1).

Geocodes one address, reads the ground elevation and the IANA time zone, and writes
`<site>/lab/data/sun-<house-id>.json`, which the page reads (the page itself cannot call any of these
services: the artifact's content security policy blocks them).

    python3 locate.py --house-id 1601-s-discovery-ave --keep-address \\
        --address "1601 S Discovery Ave, Sioux Falls, SD 57106" \\
        --site handoffs/studio-lab/site --check-site-json handoffs/studio-lab/site/lab/data/site.json

Sources, all free and without a key:
  * US Census Geocoder (public domain)   geocoding.geo.census.gov  - lat/lon. The Census answer is an
    interpolated point along a TIGER street address range, so it is typically 10-50 m from the building.
    The service returns no numeric accuracy; the script records the match type, the benchmark and, when
    a surveyed site.json is given, the real offset.
  * USGS EPQS (public domain)            epqs.nationalmap.gov     - ground elevation, NAVD88 metres,
    from the 3DEP bare-earth DEM (resolution and acquisition date are recorded).
  * IANA time zone: `timezonefinder` (MIT, offline) when it is installed, otherwise the US National
    Weather Service points API (public domain). There is no longitude table: the Dakotas' Central/Mountain
    line follows county borders, so a longitude rule is wrong (Minot, Bismarck, Williston are Central).
    `--tz` overrides both. `test_timezone.py` checks six cities.

Politeness: four requests per house, one second apart, every answer cached in
$LAB_CACHE (default ~/.cache/roof-studio-lab/sun). The User-Agent names the tool only.
Privacy: the street address is written to the output only with --keep-address (use it for the
demo house; leave it off for any real customer, whose address must not reach git).
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
import zoneinfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gridconv  # noqa: E402

UA = "roof-studio-lab/1.0 (solar feature; static data build)"
CACHE = os.environ.get("LAB_CACHE", os.path.expanduser("~/.cache/roof-studio-lab")) + "/sun"
_last = [0.0]


def log(*a):
    print("[locate]", *a, file=sys.stderr)


def cached_get(url, ttl_days=365):
    """GET with a disk cache and a 1 s pause between live requests. Returns parsed JSON."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, hashlib.sha1(url.encode()).hexdigest() + ".json")
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < ttl_days * 864e2:
        with open(path) as f:
            return json.load(f)
    wait = 1.0 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    last_err = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                data = json.loads(r.read().decode("utf-8"))
            _last[0] = time.time()
            with open(path, "w") as f:
                json.dump(data, f)
            return data
        except Exception as e:  # network errors and 5xx: back off and retry, then give up
            last_err = e
            time.sleep(2 * (attempt + 1))
    raise SystemExit("request failed after 3 tries: %s (%s)" % (url.split("?")[0], last_err))


# --------------------------------------------------------------------------- geocoder

def census_geocode(address):
    """US Census one-line address geocoder -> dict. Raises SystemExit when there is no match."""
    q = urllib.parse.urlencode({"address": address, "benchmark": "Public_AR_Current", "format": "json"})
    d = cached_get("https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?" + q)
    res = d.get("result", {})
    ms = res.get("addressMatches", [])
    if not ms:
        raise SystemExit("Census geocoder found no match for that address")
    m = ms[0]
    side = (m.get("tigerLine") or {}).get("side")
    return {
        "lat": round(m["coordinates"]["y"], 6),
        "lon": round(m["coordinates"]["x"], 6),
        "matchedAddress": m.get("matchedAddress"),
        "benchmark": res.get("input", {}).get("benchmark", {}).get("benchmarkName"),
        "matchCount": len(ms),
        "tigerLineId": (m.get("tigerLine") or {}).get("tigerLineId"),
        "streetSide": side,
        "method": "TIGER address-range interpolation along the street centreline (no numeric accuracy is published; typically 10-50 m from the building)",
    }


# --------------------------------------------------------------------------- elevation

def epqs_elevation(lat, lon):
    """USGS Elevation Point Query Service -> dict with NAVD88 metres of the 3DEP DEM."""
    q = urllib.parse.urlencode({"x": "%.6f" % lon, "y": "%.6f" % lat, "units": "Meters", "wkid": 4326, "includeDate": "true"})
    d = cached_get("https://epqs.nationalmap.gov/v1/json?" + q)
    try:
        v = float(d["value"])
    except (KeyError, TypeError, ValueError):
        raise SystemExit("EPQS returned no elevation: %s" % json.dumps(d)[:200])
    if v < -1000:
        raise SystemExit("EPQS has no data at this point (value %s)" % v)
    return {
        "elevationM": round(v, 2),
        "datum": "NAVD88",
        "resolutionM": d.get("resolution"),
        "acquired": (d.get("attributes") or {}).get("AcquisitionDate"),
        "rasterId": d.get("rasterId"),
    }


# --------------------------------------------------------------------------- time zone

def nws_timezone(lat, lon):
    """IANA zone from the US National Weather Service points API (public domain, no key).

    It resolves the point against official county-based time-zone boundaries, so it is right where a
    longitude rule is not (western North Dakota, the Idaho panhandle, Oregon's Malheur County ...).
    Build-time only: the page never calls it. Returns None outside the US (HTTP 404)."""
    url = "https://api.weather.gov/points/%.4f,%.4f" % (lat, lon)
    try:
        d = cached_get(url)
    except SystemExit:
        return None
    return (d.get("properties") or {}).get("timeZone")


def timezone_for(lat, lon, override=None):
    """Time zone, in this order: --tz, timezonefinder (MIT, offline, if installed), NWS points API."""
    if override:
        zoneinfo.ZoneInfo(override)  # raises if unknown
        return override, "given with --tz"
    try:
        from timezonefinder import TimezoneFinder  # MIT, offline
        z = TimezoneFinder().timezone_at(lng=lon, lat=lat)
        if z:
            return z, "timezonefinder (offline boundary polygons)"
    except ImportError:
        pass
    z = nws_timezone(lat, lon)
    if not z:
        raise SystemExit("no time zone found for %.4f,%.4f (outside the US?); pass --tz" % (lat, lon))
    zoneinfo.ZoneInfo(z)
    return z, "US National Weather Service points API (official time-zone boundaries)"


def tz_facts(zone):
    """UTC offsets in January and July, so a reader can see that DST applies."""
    z = zoneinfo.ZoneInfo(zone)
    off = lambda d: dt.datetime(2026, d, 15, 12, tzinfo=z).utcoffset().total_seconds() / 3600
    jan, jul = off(1), off(7)
    return {"utcOffsetJanH": jan, "utcOffsetJulH": jul, "observesDst": jan != jul}


# --------------------------------------------------------------------------- cross-check

def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def cross_check(site_json, geo, elev_at_geocode, epqs_fn):
    """Compare with the surveyed model origin in site.json (city footprint + 3DEP lidar)."""
    with open(site_json) as f:
        s = json.load(f)
    lon0, lat0 = s["originLonLat"]
    d = haversine_m(geo["lat"], geo["lon"], lat0, lon0)
    elev_origin = epqs_fn(lat0, lon0)
    sun_err_deg = math.degrees(d / 6371008.8)  # an angular shift of the sun position is at most this
    return {
        "against": "site.json (surveyed model origin: City of Sioux Falls footprint, 3DEP lidar)",
        "siteLat": round(lat0, 6), "siteLon": round(lon0, 6), "siteElevationM": s.get("originElevM"),
        "geocoderToSiteM": round(d, 1),
        "epqsAtSiteOriginM": elev_origin["elevationM"],
        "elevationEpqsMinusSiteM": round(elev_origin["elevationM"] - s["originElevM"], 2) if s.get("originElevM") is not None else None,
        "elevationGeocodePointMinusSiteM": round(elev_at_geocode - s["originElevM"], 2) if s.get("originElevM") is not None else None,
        "modelHeadingDeg": s.get("modelHeadingDeg"),
        "modelTrueNorth": s.get("modelTrueNorth"),
        "sunDirectionShiftDegMax": round(sun_err_deg, 5),
        "verdict": "ok: geocoder point is %.0f m from the surveyed origin, which moves the sun by at most %.4f deg"
                   % (d, sun_err_deg) if d < 100 else "CHECK: geocoder point is %.0f m from the surveyed origin" % d,
    }


# --------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--house-id", required=True, help="id used in houses/index.json and the output file name")
    ap.add_argument("--address", help="one-line street address to geocode")
    ap.add_argument("--lat", type=float, help="skip the geocoder: use this latitude (with --lon)")
    ap.add_argument("--lon", type=float)
    ap.add_argument("--tz", help="IANA zone override, e.g. America/Denver")
    ap.add_argument("--site", default="handoffs/studio-lab/site", help="site folder (writes <site>/lab/data/)")
    ap.add_argument("--check-site-json", help="surveyed site.json to cross-check against")
    ap.add_argument("--grid-crs", help="grid CRS of the roof model's fit, e.g. EPSG:32100 (Montana), UTM:14; records the convergence there")
    ap.add_argument("--keep-address", action="store_true", help="write the address into the output (demo house only)")
    a = ap.parse_args()

    if a.lat is not None and a.lon is not None:
        geo = {"lat": round(a.lat, 6), "lon": round(a.lon, 6), "method": "given on the command line (no geocoder call)"}
    elif a.address:
        geo = census_geocode(a.address)
        log("census:", geo["matchedAddress"], geo["lat"], geo["lon"])
    else:
        raise SystemExit("give --address, or --lat and --lon")

    elev = epqs_elevation(geo["lat"], geo["lon"])
    log("epqs:", elev["elevationM"], "m NAVD88")
    zone, zone_how = timezone_for(geo["lat"], geo["lon"], a.tz)
    log("time zone:", zone, "-", zone_how)

    out = {
        "houseId": a.house_id,
        "lat": geo["lat"], "lon": geo["lon"],
        "elevationM": elev["elevationM"], "elevationDatum": elev["datum"],
        "timeZone": zone, **tz_facts(zone),
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "sources": {
            "location": {"name": "US Census Geocoder", "url": "https://geocoding.geo.census.gov/", "license": "public domain", **{k: v for k, v in geo.items() if k not in ("lat", "lon", "matchedAddress")}},
            "elevation": {"name": "USGS Elevation Point Query Service (3DEP)", "url": "https://epqs.nationalmap.gov/", "license": "public domain", "resolutionM": elev["resolutionM"], "acquired": elev["acquired"], "datum": elev["datum"]},
            "timeZone": {"name": "IANA tz database", "how": zone_how},
        },
    }
    if a.grid_crs:
        out["grid"] = {"crs": a.grid_crs, "convergenceDeg": round(gridconv.convergence_deg(a.grid_crs, geo["lat"], geo["lon"]), 4),
                       "note": "positive east of the central meridian; modelHeadingDeg = fitRotationFromGrid - convergence"}
    if a.keep_address and geo.get("matchedAddress"):
        out["matchedAddress"] = geo["matchedAddress"]
    if a.check_site_json:
        out["crossCheck"] = cross_check(a.check_site_json, geo, elev["elevationM"], epqs_elevation)
        log("cross-check:", out["crossCheck"]["verdict"])
        # How far the roof model's north is turned from true north, taken from the surveyed fit. The page
        # rotates the sun by it (bearing in the model frame = true bearing + modelHeadingDeg).
        out["modelHeadingDeg"] = out["crossCheck"]["modelHeadingDeg"]

    path = os.path.join(a.site, "lab", "data", "sun-%s.json" % a.house_id)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):  # keep blocks that other scripts add (horizon.py ...): this script owns only its own keys
        with open(path) as f:
            for k, v in json.load(f).items():
                out.setdefault(k, v)
    with open(path, "w") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    log("wrote", path)


if __name__ == "__main__":
    main()
