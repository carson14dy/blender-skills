#!/usr/bin/env python3
"""Real weather history for the Lab's sun feature (step 4).

    python3 weather.py --house-id 1601-s-discovery-ave --site handoffs/studio-lab/site [--station USW00014944]

Writes <site>/lab/data/weather-<house-id>.json (compact: monthly numbers, a few KB). The page reads it; it
cannot call any of these services itself (artifact security policy).

Sources (all free; polite: a few requests, 1-2 s apart, every answer cached in $LAB_CACHE/sun):
  nsrdb  NREL/NLR NSRDB GOES Aggregated v4.0.0 (developer.nlr.gov, 4 km, 30/60 min, 1998-2025): hourly
         GHI/DNI/DHI, clear-sky GHI/DNI/DHI and air temperature for the last N years (default 25), plus its
         typical year ("tmy"). The years that exist are confirmed with the service's own data query first.
         Needs a free key (the network proxy adds it; this script sends the placeholder) AND an `email`
         parameter, which the script reads ONLY from the environment variable NSRDB_EMAIL. It never writes the
         address, or any URL that contains it, to a file or to the screen. Without NSRDB_EMAIL the NSRDB part
         is skipped and the page falls back to NASA POWER.
  power  NASA POWER (power.larc.nasa.gov, public domain, no key): the 2001-2025 climatology, and DAILY values
         for the last 5 full years plus the year to date: all-sky and clear-sky GHI/DNI/diffuse, cloud
         amount, all-sky UV index (24 h mean, W m-2 x 40), snow depth (SNODP, MERRA-2 model) and 2 m temperature.
  ghcn   NOAA NCEI GHCN-Daily (ncei.noaa.gov access services, public domain, no token): snow depth (SNWD) at
         the nearest airport (USW) station, 2001 to now: days per month with at least THRESHOLD_MM of snow on
         the ground. Sioux Falls: USW00014944 (Foss Field). Missoula: USW00024153 (International Airport).

Units in the output: irradiance kWh/m2/day (mean of each month), temperature deg C, UV index, snow depth mm.
"""
import argparse
import calendar
import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import locate  # noqa: E402  (UA, CACHE, cached_get)

THRESHOLD_MM = 25.4  # "snow on the ground": at least 1 inch (25.4 mm) at the station. Context only, not a loss figure.
NSRDB_DATASET = "nsrdb-GOES-aggregated-v4-0-0"
NSRDB_TMY = "nsrdb-GOES-tmy-v4-0-0"
NSRDB_BASE = "https://developer.nlr.gov/api/nsrdb/v2/solar/"
NSRDB_ATTRS = "ghi,dni,dhi,clearsky_ghi,clearsky_dni,clearsky_dhi,air_temperature"
NSRDB_KEYS = {"GHI": "ghi", "DNI": "dni", "DHI": "dhi", "Clearsky GHI": "csGhi", "Clearsky DNI": "csDni", "Clearsky DHI": "csDhi", "Temperature": "temp"}
POWER_DAILY = {"ghi": "ALLSKY_SFC_SW_DWN", "csGhi": "CLRSKY_SFC_SW_DWN", "dni": "ALLSKY_SFC_SW_DNI", "csDni": "CLRSKY_SFC_SW_DNI",
               "dhi": "ALLSKY_SFC_SW_DIFF", "csDhi": "CLRSKY_SFC_SW_DIFF", "cloud": "CLOUD_AMT", "uv": "ALLSKY_SFC_UV_INDEX", "snow": "SNODP", "temp": "T2M"}
POWER_CLIM = dict(POWER_DAILY)
MON = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def log(*a):
    print("[weather]", *a, file=sys.stderr)


def r(x, n=3):
    return None if x is None else round(x, n)


# --------------------------------------------------------------------------- polite cached text download

def cached_text(url, tag, pause=2.0):
    """GET text with a disk cache. The URL may hold a private value (the NSRDB email), so it is never printed or stored:
    the cache file is named by a hash of the URL and holds only the response."""
    os.makedirs(locate.CACHE, exist_ok=True)
    path = os.path.join(locate.CACHE, "%s-%s.txt" % (tag, hashlib.sha1(url.encode()).hexdigest()[:20]))
    if os.path.exists(path):
        return open(path, encoding="utf-8").read(), True
    time.sleep(pause)
    req = urllib.request.Request(url, headers={"User-Agent": locate.UA})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                txt = resp.read().decode("utf-8", "replace")
            open(path, "w", encoding="utf-8").write(txt)
            return txt, False
        except urllib.error.HTTPError as e:  # keep the body: the service says what is wrong (never the URL)
            body = e.read().decode("utf-8", "replace")[:300]
            if e.code in (400, 401, 403, 404, 422):
                raise SystemExit("%s request refused (HTTP %s): %s" % (tag, e.code, body))
            last = "HTTP %s" % e.code
        except Exception as e:  # noqa: BLE001
            last = type(e).__name__
        time.sleep(3 * (attempt + 1))
    raise SystemExit("%s request failed after 3 tries (%s)" % (tag, last))


# --------------------------------------------------------------------------- NSRDB

def parse_nsrdb_csv(text):
    """NSRDB PSM v4 CSV -> (meta dict, monthly means per variable kWh/m2/day [12], days per month [12]).
    Rows are W/m2 at a fixed interval, so energy = sum(W) x interval_h / 1000, divided by the days present."""
    lines = text.splitlines()
    meta_keys, meta_vals = next(csv.reader([lines[0]])), next(csv.reader([lines[1]]))
    meta = dict(zip(meta_keys, meta_vals))
    rows = list(csv.DictReader(io.StringIO("\n".join(lines[2:]))))
    if not rows:
        raise SystemExit("NSRDB file has no data rows")
    # interval from consecutive timestamps
    def tkey(rw):
        return (int(rw["Month"]), int(rw["Day"]), int(rw["Hour"]), int(rw["Minute"]))
    per_day = {}
    for rw in rows:
        per_day.setdefault((int(rw["Month"]), int(rw["Day"])), []).append(rw)
    n_per_day = max(len(v) for v in per_day.values())
    dt_h = 24.0 / n_per_day
    sums = {k: [0.0] * 12 for k in NSRDB_KEYS.values()}
    cnt = {k: [0] * 12 for k in NSRDB_KEYS.values()}
    days = [set() for _ in range(12)]
    for rw in rows:
        m = int(rw["Month"]) - 1
        days[m].add(int(rw["Day"]))
        for col, key in NSRDB_KEYS.items():
            if col not in rw or rw[col] in ("", None):
                continue
            v = float(rw[col])
            if key != "temp" and v < 0:
                continue  # fill value
            sums[key][m] += v
            cnt[key][m] += 1
    nd = [len(d) for d in days]
    out = {}
    for key in NSRDB_KEYS.values():
        if not any(cnt[key]):
            continue
        if key == "temp":
            out[key] = [sums[key][m] / cnt[key][m] if cnt[key][m] else None for m in range(12)]
        else:
            out[key] = [sums[key][m] * dt_h / 1000.0 / nd[m] if nd[m] else None for m in range(12)]
    return meta, out, nd


def nsrdb_params(lat, lon, email):
    return {"api_key": os.environ.get("NREL_API_KEY", "proxy-injected"), "wkt": "POINT(%.5f %.5f)" % (lon, lat), "interval": 60,
            "leap_day": "false", "attributes": NSRDB_ATTRS, "email": email, "mailing_list": "false"}


def nsrdb_fetch(lat, lon, n_years):
    email = os.environ.get("NSRDB_EMAIL", "").strip()
    if not email:
        log("NSRDB_EMAIL is not set: skipping NSRDB (NASA POWER only). The person sets it in the environment; it is never written to files.")
        return None
    q = locate.cached_get("https://developer.nlr.gov/api/solar/nsrdb_data_query.json?" + urllib.parse.urlencode({"api_key": os.environ.get("NREL_API_KEY", "proxy-injected"), "lat": "%.4f" % lat, "lon": "%.4f" % lon}))
    ds = next((o for o in q.get("outputs", []) if o.get("name") == NSRDB_DATASET), None)
    if not ds:
        raise SystemExit("NSRDB data query does not list %s here (outside coverage?)" % NSRDB_DATASET)
    avail = [y for y in ds["availableYears"] if isinstance(y, int)]
    last_full = dt.date.today().year - 1
    years = [y for y in avail if y <= last_full][-n_years:]
    log("NSRDB: %d years available (%d-%d); using %d-%d" % (len(avail), avail[0], avail[-1], years[0], years[-1]))
    per_year, meta, nd = {}, None, None
    for y in years:
        p = nsrdb_params(lat, lon, email)
        p.update({"names": str(y), "utc": "true"})
        text, cached = cached_text(NSRDB_BASE + NSRDB_DATASET + "-download.csv?" + urllib.parse.urlencode(p), "nsrdb-%d" % y)
        m, vals, nd = parse_nsrdb_csv(text)
        meta = meta or m
        per_year[y] = vals
        log("NSRDB %d ok%s" % (y, " (cached)" if cached else ""))
    p = nsrdb_params(lat, lon, email)
    p.update({"names": "tmy", "utc": "false"})
    text, _ = cached_text(NSRDB_BASE + NSRDB_TMY + "-download.csv?" + urllib.parse.urlencode(p), "nsrdb-tmy")
    _, tmy, _ = parse_nsrdb_csv(text)
    return aggregate_nsrdb(per_year, tmy, meta, ds)


def aggregate_nsrdb(per_year, tmy, meta, ds=None):
    years = sorted(per_year)
    keys = list(next(iter(per_year.values())).keys())
    def stat(fn):
        return {k: [r(fn([per_year[y][k][m] for y in years if per_year[y][k][m] is not None]), 3) for m in range(12)] for k in keys}
    mean = lambda a: sum(a) / len(a)
    dim = [calendar.monthrange(2026, m + 1)[1] for m in range(12)]
    annual = {k: [r(sum(per_year[y][k][m] * dim[m] for m in range(12)), 1) for y in years] for k in ("ghi", "csGhi", "dni", "dhi") if k in keys}
    return {
        "dataset": NSRDB_DATASET, "version": "NSRDB GOES Aggregated V4.0.0 (4 km, hourly used here)", "url": "https://nsrdb.nlr.gov/",
        "license": "public domain (US government data)", "years": years, "units": "kWh/m2/day, mean of each month; temperature deg C",
        "cell": {"lat": float(meta.get("Latitude", "nan")), "lon": float(meta.get("Longitude", "nan")), "elevationM": float(meta.get("Elevation", "nan")), "locationId": meta.get("Location ID")},
        "mean": stat(mean), "min": stat(min), "max": stat(max),
        "annualByYear": {"years": years, **annual},  # kWh/m2 per year
        "tmy": {k: [r(v, 3) for v in vals] for k, vals in tmy.items()},
    }


# --------------------------------------------------------------------------- NASA POWER

def power_fetch(lat, lon, first_year):
    base = "https://power.larc.nasa.gov/api/temporal/%s/point?"
    q = lambda extra: urllib.parse.urlencode({"parameters": ",".join(POWER_CLIM.values()), "community": "RE", "longitude": "%.4f" % lon, "latitude": "%.4f" % lat, "format": "JSON", **extra})
    clim = locate.cached_get(base % "climatology" + q({}))
    period = (clim.get("messages") or [""])[0]
    end = dt.date.today() - dt.timedelta(days=4)  # POWER lags a few days
    daily = locate.cached_get(base % "daily" + q({"start": "%d0101" % first_year, "end": end.strftime("%Y%m%d")}))
    return parse_power(clim, daily, period, first_year, end)


def parse_power(clim, daily, period, first_year, end):
    cp = clim["properties"]["parameter"]
    climatology = {k: [r(cp[v][m], 3) for m in MON] for k, v in POWER_CLIM.items()}
    dp = daily["properties"]["parameter"]
    by_year = {}
    for key, name in POWER_DAILY.items():
        for ymd, val in dp[name].items():
            if val is None or val <= -900:  # POWER fill value -999
                continue
            y, m = int(ymd[:4]), int(ymd[4:6]) - 1
            e = by_year.setdefault(y, {k: [[] for _ in range(12)] for k in POWER_DAILY})
            e[key][m].append(val)
    out = {}
    for key in POWER_DAILY:
        out[key] = {}
        for y, e in sorted(by_year.items()):
            out[key][str(y)] = [r(sum(v) / len(v), 3) if v else None for v in e[key]]
    days = {str(y): [len(e["ghi"][m]) for m in range(12)] for y, e in sorted(by_year.items())}
    # daily UV is a 24 h mean of the hourly index, so the day's erythemal dose is UVI x 2.16 kJ/m2 (UVI = erythemal W/m2 x 40)
    return {
        "source": "NASA POWER", "url": "https://power.larc.nasa.gov/", "license": "public domain",
        "grid": "MERRA-2 / CERES SYN1deg based, about 0.5 x 0.625 degrees (not the house)",
        "climatology": {"period": period.split("(")[-1].rstrip(").") if "(" in period else period, "units": "kWh/m2/day; cloud %; UV index; snow depth cm; temp C", **climatology},
        "daily": {"from": "%d-01-01" % first_year, "to": end.isoformat(), "daysPerMonthByYear": days, "monthlyMeanByYear": out,
                  "units": "kWh/m2/day; cloud %; UV index (24 h mean, W m-2 x 40); snow depth cm; temp C"},
    }


# --------------------------------------------------------------------------- GHCN-Daily snow depth

def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 12742.0 * math.asin(math.sqrt(a))


def find_station(lat, lon, radius_deg=0.6):
    """Nearest airport (USW = first-order / ASOS) station with snow depth that reports now. Returns (id, name, lat, lon, km)."""
    box = "%.2f,%.2f,%.2f,%.2f" % (lat + radius_deg, lon - radius_deg, lat - radius_deg, lon + radius_deg)
    url = ("https://www.ncei.noaa.gov/access/services/search/v1/data?" + urllib.parse.urlencode(
        {"dataset": "daily-summaries", "dataTypes": "SNWD", "bbox": box, "startDate": "2020-01-01", "endDate": dt.date.today().isoformat(), "limit": 60, "offset": 0}))
    res = locate.cached_get(url).get("results", [])
    cands = []
    for x in res:
        sid = x["name"].replace(".csv", "")
        st = (x.get("stations") or [{}])[0]
        loc = (x.get("location") or {}).get("coordinates")
        if not sid.startswith("USW") or not loc or x.get("endDate", "") < dt.date.today().replace(month=1, day=1).isoformat():
            continue
        cands.append((haversine_km(lat, lon, loc[1], loc[0]), sid, st.get("name", sid), loc[1], loc[0]))
    if not cands:
        raise SystemExit("no airport (USW) station with snow depth within %.1f deg; pass --station" % radius_deg)
    cands.sort()
    d, sid, name, slat, slon = cands[0]
    return sid, name, slat, slon, d


def ghcn_fetch(station, first_year, lat, lon):
    end = dt.date.today()
    url = ("https://www.ncei.noaa.gov/access/services/data/v1?" + urllib.parse.urlencode(
        {"dataset": "daily-summaries", "stations": station, "startDate": "%d-01-01" % first_year, "endDate": end.isoformat(), "dataTypes": "SNWD", "units": "metric",
         "includeStationName": "true", "includeStationLocation": "true", "format": "json"}))
    rows = locate.cached_get(url)
    return parse_ghcn(rows, station, first_year, end, lat, lon)


def parse_ghcn(rows, station, first_year, end, lat, lon):
    if not rows:
        raise SystemExit("GHCN-Daily returned no rows for %s" % station)
    snow_days, covered, depth_sum = {}, {}, {}
    for rw in rows:
        if "SNWD" not in rw or rw["SNWD"] in ("", None):
            continue
        y, m = int(rw["DATE"][:4]), int(rw["DATE"][5:7]) - 1
        d = float(rw["SNWD"])
        snow_days.setdefault(y, [0] * 12)[m] += 1 if d >= THRESHOLD_MM else 0
        covered.setdefault(y, [0] * 12)[m] += 1
        depth_sum.setdefault(y, [0.0] * 12)[m] += d
    full_years = [y for y in sorted(covered) if y < end.year]
    def month_stat(fn):  # per calendar month over full years, using only months with >= 25 days of data
        out = []
        for m in range(12):
            vals = [snow_days[y][m] * calendar.monthrange(y, m + 1)[1] / covered[y][m] for y in full_years if covered[y][m] >= 25]
            out.append(r(fn(vals), 1) if vals else None)
        return out
    mean = lambda a: sum(a) / len(a)
    depth = [r(mean([depth_sum[y][m] / covered[y][m] for y in full_years if covered[y][m] >= 25]), 1) if any(covered[y][m] >= 25 for y in full_years) else None for m in range(12)]
    first = rows[0]
    st_lat, st_lon = float(first.get("LATITUDE", lat)), float(first.get("LONGITUDE", lon))
    return {
        "source": "NOAA NCEI GHCN-Daily, snow depth (SNWD)", "url": "https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily", "license": "public domain",
        "station": {"id": station, "name": first.get("NAME"), "lat": st_lat, "lon": st_lon, "elevationM": float(first["ELEVATION"]) if first.get("ELEVATION") else None, "distanceKm": r(haversine_km(lat, lon, st_lat, st_lon), 1)},
        "thresholdMm": THRESHOLD_MM, "thresholdNote": "A day counts as snow-covered when the airport station reports at least 25.4 mm (1 inch) on the ground. Context only: a pitched roof sheds snow sooner than open ground, and this is not a loss figure.",
        "years": full_years, "meanDaysPerMonth": month_stat(mean), "minDaysPerMonth": month_stat(min), "maxDaysPerMonth": month_stat(max), "meanDepthMm": depth,
        "daysByYear": {str(y): snow_days[y] for y in sorted(snow_days)}, "daysReportedByYear": {str(y): covered[y] for y in sorted(covered)},
        "to": end.isoformat(),
    }


# --------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--house-id", required=True)
    ap.add_argument("--site", default="handoffs/studio-lab/site")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--station", help="GHCN-Daily station id (default: nearest airport with snow depth)")
    ap.add_argument("--nsrdb-years", type=int, default=25, help="how many full years of NSRDB to read (default 25)")
    ap.add_argument("--no-nsrdb", action="store_true")
    a = ap.parse_args()
    sunf = os.path.join(a.site, "lab", "data", "sun-%s.json" % a.house_id)
    doc = json.load(open(sunf)) if os.path.exists(sunf) else {}
    lat = a.lat if a.lat is not None else doc.get("lat")
    lon = a.lon if a.lon is not None else doc.get("lon")
    if lat is None or lon is None:
        raise SystemExit("no location: run locate.py first, or give --lat and --lon")
    today = dt.date.today()
    first_full = today.year - 5
    out = {"houseId": a.house_id, "generated": today.isoformat(), "lat": round(lat, 6), "lon": round(lon, 6)}
    out["nsrdb"] = None if a.no_nsrdb else nsrdb_fetch(lat, lon, a.nsrdb_years)
    out["power"] = power_fetch(lat, lon, first_full)
    sid, sname, slat, slon, km = (a.station, None, None, None, None) if a.station else find_station(lat, lon)
    if not a.station:
        log("nearest airport station with snow depth: %s %s, %.1f km" % (sid, sname, km))
    out["snow"] = ghcn_fetch(sid, 2001, lat, lon)
    out["notes"] = ["Estimate from satellite and station data; not a forecast.", "NSRDB first (4 km, %s), NASA POWER as fallback and cross-check." % ("fetched" if out["nsrdb"] else "NOT fetched: NSRDB_EMAIL not set")]
    path = os.path.join(a.site, "lab", "data", "weather-%s.json" % a.house_id)
    with open(path, "w") as f:
        json.dump(out, f, separators=(",", ":"))
        f.write("\n")
    log("wrote %s (%d bytes)" % (path, os.path.getsize(path)))


if __name__ == "__main__":
    main()
