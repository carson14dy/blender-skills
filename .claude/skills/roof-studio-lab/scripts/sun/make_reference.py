#!/usr/bin/env python3
"""Builds reference/sun-reference.json, the table the page's sun code is tested against.

Sources (data only; no downloaded code is run). All public domain, no keys, cached, 1 s apart:
  noaa  NOAA GML solar calculator's server-side tables (gml.noaa.gov/grad/solcalc/table.php): sunrise and
        sunset to the minute and solar noon to the second, every day of 2026, local clock time with DST,
        for Sioux Falls and Missoula (public city-centre coordinates).
  usno  US Naval Observatory API (aa.usno.navy.mil/api): Sun altitude (geometric) and azimuth at chosen
        instants (celnav), plus sunrise/sunset (rstt). A different algorithm from NOAA's.
  spa   the published NREL SPA test case (Reda & Andreas 2004, NREL/TP-560-34302, Table A5.1):
        2003-10-17 12:30:30 UTC-7, 39.742476 N, 105.1786 W, 1830.14 m, 820 mbar, 11 C.
        zenith 50.11162 deg, azimuth 194.34024 deg (topocentric, refraction included).
Local clock times are turned into UTC with Python's zoneinfo, so the page's Intl clock is tested too.
Position rows: solstices, equinoxes, both 2026 clock changes (8 Mar, 1 Nov), low sun and below horizon.
Run from anywhere:  python3 make_reference.py
"""
import datetime as dt
import json
import os
import re
import sys
import zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import locate  # noqa: E402  (cached_get; this file needs only its HTTP cache)

CITIES = [
    ("Sioux Falls SD", 43.5446, -96.7311, "America/Chicago"),
    ("Missoula MT", 46.8721, -113.9940, "America/Denver"),
]
YEAR = 2026
DATES = [(3, 8), (3, 20), (6, 21), (9, 23), (11, 1), (12, 21)]  # DST starts, equinox, solstice, equinox, DST ends, solstice
TIMES = [(7, 30), (12, 0), (15, 30)]                          # low morning sun, noon, low afternoon sun
EXTRA = {(3, 8): [(3, 30)], (11, 1): [(0, 30), (1, 30), (2, 30)]}  # just after / around a clock change


def _get_text(url):
    import hashlib
    import urllib.request
    path = os.path.join(locate.CACHE, hashlib.sha1(url.encode()).hexdigest() + ".html")
    if os.path.exists(path):
        return open(path, encoding="utf-8").read()
    os.makedirs(locate.CACHE, exist_ok=True)
    import time
    time.sleep(1.0)
    req = urllib.request.Request(url, headers={"User-Agent": locate.UA})
    txt = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
    open(path, "w", encoding="utf-8").write(txt)
    return txt


def noaa_tables(lat, lon, year):
    """-> {'sunrise': {(m,d): minutes}, 'sunset': ..., 'noon': ...} in local clock minutes; also the zone NOAA used."""
    html = _get_text("https://gml.noaa.gov/grad/solcalc/table.php?lat=%.4f&lon=%.4f&year=%d" % (lat, lon, year))
    zone = re.search(r"Time Zone Offset:\s*([A-Za-z_/]+)", html).group(1)
    out = {}
    for key, title in (("sunrise", "Sunrise Table"), ("sunset", "Sunset Table"), ("noon", "Solar Noon Table")):
        i = html.index(title)
        j = html.index("</table>", i)
        tab = {}
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html[i:j], re.S):
            cells = [re.sub(r"<[^>]*>", "", c).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)]
            if len(cells) != 13 or not cells[0].isdigit():
                continue
            day = int(cells[0])
            for m in range(12):
                v = cells[m + 1]
                if re.fullmatch(r"\d\d:\d\d(:\d\d)?", v):
                    h, mi, s = (int(x) for x in (v.split(":") + ["0"])[:3])
                    tab["%d-%d" % (m + 1, day)] = round(h * 60 + mi + s / 60, 3)
        out[key] = tab
    return zone, out


def usno_pos(lat, lon, utc):
    q = "date=%s&time=%s&coords=%.4f,%.4f" % (utc.strftime("%Y-%m-%d"), utc.strftime("%H:%M:%S"), lat, lon)
    d = locate.cached_get("https://aa.usno.navy.mil/api/celnav?" + q)
    sun = next(x for x in d["properties"]["data"] if x["object"] == "Sun")["almanac_data"]
    return {"altitudeGeometric": round(sun["hc"], 4), "azimuth": round(sun["zn"], 4)}


def usno_day(lat, lon, tzh, y, m, d):
    q = "date=%04d-%02d-%02d&coords=%.4f,%.4f&tz=%s&dst=false" % (y, m, d, lat, lon, tzh)
    p = locate.cached_get("https://aa.usno.navy.mil/api/rstt/oneday?" + q)["properties"]["data"]
    ev = {x["phen"]: x["time"] for x in p["sundata"]}
    hm = lambda s: None if s is None else int(s[:2]) * 60 + int(s[3:5])
    return {"sunrise": hm(ev.get("Rise")), "sunset": hm(ev.get("Set")), "transit": hm(ev.get("Upper Transit"))}


def main():
    cities, positions, usno_days = [], [], []
    for name, lat, lon, tz in CITIES:
        z = zoneinfo.ZoneInfo(tz)
        noaa_zone, tabs = noaa_tables(lat, lon, YEAR)
        assert noaa_zone == tz, (noaa_zone, tz)
        cities.append({"name": name, "lat": lat, "lon": lon, "tz": tz, "noaa": tabs})
        for (m, d) in DATES:
            noon = dt.datetime(YEAR, m, d, 12, tzinfo=z)
            tzh = noon.utcoffset().total_seconds() / 3600  # USNO wants a fixed offset for the day, no DST flag
            usno_days.append({"city": name, "m": m, "d": d, **usno_day(lat, lon, tzh, YEAR, m, d)})
            for (h, mi) in TIMES + EXTRA.get((m, d), []):
                loc = dt.datetime(YEAR, m, d, h, mi, tzinfo=z)
                utc = loc.astimezone(dt.timezone.utc)
                row = {"city": name, "lat": lat, "lon": lon, "tz": tz, "y": YEAR, "m": m, "d": d, "local": "%02d:%02d" % (h, mi),
                       "utc": utc.strftime("%Y-%m-%dT%H:%M:%SZ"), "utcMs": int(utc.timestamp() * 1000),
                       "offsetMin": int(loc.utcoffset().total_seconds() / 60), "abbr": loc.tzname()}
                if (h, mi) in TIMES:  # USNO positions only at the standard times: a few requests, not hundreds
                    row["usno"] = usno_pos(lat, lon, utc)
                positions.append(row)
    doc = {
        "about": "Reference values for js/solar.js. Longitudes are degrees EAST-positive here (negative = west). noaa tables: local clock minutes after midnight, key 'month-day'. usno altitude is geometric (no refraction).",
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "sources": ["https://gml.noaa.gov/grad/solcalc/table.php", "https://aa.usno.navy.mil/data/api",
                    "Reda, I. and Andreas, A. (2004) Solar position algorithm for solar radiation applications, NREL/TP-560-34302, Table A5.1"],
        "cities": cities, "positions": positions, "usnoDays": usno_days,
        "spa": {"lat": 39.742476, "lon": -105.1786, "elevationM": 1830.14, "pressureMbar": 820, "tempC": 11, "tzH": -7,
                "local": "2003-10-17T12:30:30", "utc": "2003-10-17T19:30:30Z", "zenith": 50.11162, "azimuth": 194.34024},
    }
    os.makedirs(os.path.join(HERE, "reference"), exist_ok=True)
    path = os.path.join(HERE, "reference", "sun-reference.json")
    with open(path, "w") as f:
        json.dump(doc, f, separators=(",", ":"))
        f.write("\n")
    print("wrote", path, "%d bytes," % os.path.getsize(path), len(positions), "positions,", len(usno_days), "USNO days")


if __name__ == "__main__":
    main()
