#!/usr/bin/env python3
"""Offline tests for weather.py: the NSRDB, POWER and GHCN parsers on synthetic data, the privacy rule for the NSRDB
email (a stand-in address must never reach the output file, the screen or a cache file name), and station choice."""
import contextlib
import datetime as dt
import io
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import weather  # noqa: E402

bad = 0
def check(name, ok, detail=""):
    global bad
    bad += not ok
    print("%-4s %s %s" % ("ok" if ok else "FAIL", name, detail))

# --- NSRDB CSV: constant 1000 W/m2 GHI all day, hourly, 365 days -> 24 kWh/m2/day every month
def synth_csv(ghi=1000, dni=500, dhi=200, temp=10.0, interval_h=1, year=2020):
    lines = ["Source,Location ID,Latitude,Longitude,Elevation", "NSRDB,555,43.53,-96.82,442",
             "Year,Month,Day,Hour,Minute,GHI,DNI,DHI,Clearsky GHI,Clearsky DNI,Clearsky DHI,Temperature"]
    n = int(24 / interval_h)
    for m, nd in enumerate([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31], 1):
        for d in range(1, nd + 1):
            for k in range(n):
                lines.append("%d,%d,%d,%d,%d,%s,%s,%s,%s,%s,%s,%s" % (year, m, d, int(k * interval_h), 0, ghi, dni, dhi, ghi * 2, dni * 2, dhi * 2, temp))
    return "\n".join(lines)

meta, vals, nd = weather.parse_nsrdb_csv(synth_csv())
check("NSRDB: 1000 W/m2 for 24 h is 24 kWh/m2/day", all(abs(v - 24.0) < 1e-9 for v in vals["ghi"]), str(vals["ghi"][:2]))
check("NSRDB: clear-sky columns map to csGhi", all(abs(v - 48.0) < 1e-9 for v in vals["csGhi"]))
check("NSRDB: temperature is a mean, not a sum", all(abs(v - 10.0) < 1e-9 for v in vals["temp"]))
check("NSRDB: days per month counted from the data", nd == [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
meta2, vals2, _ = weather.parse_nsrdb_csv(synth_csv(interval_h=0.5))
check("NSRDB: 30-minute data gives the same energy", abs(vals2["ghi"][5] - 24.0) < 1e-9)
check("NSRDB: location metadata read", meta["Latitude"] == "43.53" and meta["Elevation"] == "442")
agg = weather.aggregate_nsrdb({2019: vals, 2020: weather.parse_nsrdb_csv(synth_csv(ghi=500))[1]}, vals, meta)
check("NSRDB: mean, min and max over years", agg["mean"]["ghi"][0] == 18.0 and agg["min"]["ghi"][0] == 12.0 and agg["max"]["ghi"][0] == 24.0)
check("NSRDB: annual by year in kWh/m2", agg["annualByYear"]["ghi"] == [8760.0, 4380.0] and agg["annualByYear"]["years"] == [2019, 2020])

# --- POWER: fill values (-999) are skipped
def synth_power():
    clim = {"messages": ["The requested parameters are retrieved from a pre-computed climatological period (January 2001 - December 2025)"],
            "properties": {"parameter": {v: {m: 2.0 for m in weather.MON + ["ANN"]} for v in weather.POWER_CLIM.values()}}}
    days = {}
    for d in range(1, 32):
        days["202601%02d" % d] = 1.0 if d != 5 else -999
    daily = {"properties": {"parameter": {v: dict(days) for v in weather.POWER_DAILY.values()}}}
    return clim, daily
c, d = synth_power()
p = weather.parse_power(c, d, c["messages"][0], 2021, dt.date(2026, 1, 31))
check("POWER: climatology period parsed", p["climatology"]["period"] == "January 2001 - December 2025", p["climatology"]["period"])
check("POWER: -999 fill values are skipped", p["daily"]["monthlyMeanByYear"]["ghi"]["2026"][0] == 1.0 and p["daily"]["daysPerMonthByYear"]["2026"][0] == 30)

# --- GHCN
rows = []
for y in (2023, 2024, 2025):
    for dd in range(1, 32):  # January: first 10 days with 30 mm, the rest 0
        rows.append({"DATE": "%d-01-%02d" % (y, dd), "STATION": "USW00000000", "SNWD": "30.0" if dd <= 10 else "0.0", "NAME": "TEST AIRPORT, SD US", "LATITUDE": "43.5", "LONGITUDE": "-96.7", "ELEVATION": "430"})
    for dd in range(1, 29):  # February: 24.9 mm: just under the 25.4 mm threshold
        rows.append({"DATE": "%d-02-%02d" % (y, dd), "STATION": "USW00000000", "SNWD": "24.9", "NAME": "TEST AIRPORT, SD US", "LATITUDE": "43.5", "LONGITUDE": "-96.7", "ELEVATION": "430"})
g = weather.parse_ghcn(rows, "USW00000000", 2023, dt.date(2026, 6, 1), 43.55, -96.75)
check("GHCN: days at or above 25.4 mm", g["meanDaysPerMonth"][0] == 10.0 and g["meanDaysPerMonth"][1] == 0.0, str(g["meanDaysPerMonth"][:2]))
check("GHCN: threshold documented in the file", g["thresholdMm"] == 25.4 and "25.4 mm" in g["thresholdNote"])
check("GHCN: station and distance", g["station"]["id"] == "USW00000000" and 0 < g["station"]["distanceKm"] < 10)
check("GHCN: months with fewer than 25 days of data are left out", g["meanDaysPerMonth"][5] is None)
check("weather.haversine: 1 degree of latitude is 111 km", abs(weather.haversine_km(43, -96, 44, -96) - 111.2) < 0.5)

# --- privacy: a stand-in address must not leak anywhere
SENT = "sentinel-person@example.invalid"
os.environ["NSRDB_EMAIL"] = SENT
urls = []
def fake_text(url, tag, pause=2.0):
    urls.append(url)
    return synth_csv(year=int(tag[-4:]) if tag[-4:].isdigit() else 2020), True
weather.cached_text = fake_text
weather.locate.cached_get = lambda url, ttl_days=365: {"outputs": [{"name": weather.NSRDB_DATASET, "availableYears": list(range(1998, 2026))}]}
buf = io.StringIO()
with contextlib.redirect_stderr(buf), contextlib.redirect_stdout(buf):
    out = weather.nsrdb_fetch(43.53, -96.82, 3)
check("privacy: NSRDB fetch used the email in its requests but not in its answer", any(SENT.replace("@", "%40") in u for u in urls) and SENT not in json.dumps(out) and SENT.replace("@", "%40") not in json.dumps(out))
check("privacy: nothing printed contains the address", SENT not in buf.getvalue() and "%40" not in buf.getvalue())
check("NSRDB: only full years, and the years asked for (3 + tmy)", out["years"] == [2023, 2024, 2025] and len(urls) == 4, str(out["years"]))
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "weather.py")).read()
import re
check("privacy: no literal address in weather.py", not re.search(r"[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]{2,}", src))
del os.environ["NSRDB_EMAIL"]
buf = io.StringIO()
with contextlib.redirect_stderr(buf):
    none = weather.nsrdb_fetch(43.53, -96.82, 3)
check("without NSRDB_EMAIL the NSRDB part is skipped cleanly", none is None and "NSRDB_EMAIL is not set" in buf.getvalue())

print("\n" + ("FAILED" if bad else "all weather tests passed"))
sys.exit(1 if bad else 0)
