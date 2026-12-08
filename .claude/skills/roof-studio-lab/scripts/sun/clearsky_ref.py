#!/usr/bin/env python3
"""Clear-sky reference for step 3: NASA POWER's monthly clear-sky climatology at the house.

    python3 clearsky_ref.py --house-id 1601-s-discovery-ave --site handoffs/studio-lab/site

Fetches ONE request from NASA POWER (power.larc.nasa.gov, public domain, no key): the pre-computed
climatology (2001-2025 at the time of writing) of CLRSKY_SFC_SW_DWN (clear-sky global horizontal),
CLRSKY_SFC_SW_DNI (direct normal) and CLRSKY_SFC_SW_DIFF (diffuse), in kWh/m2/day per month, and merges a
"clearSkyRef" block into <site>/lab/data/sun-<house-id>.json. The page fits the Linke turbidity of its
Ineichen-Perez clear-sky model to the GHI and shows how DNI and diffuse compare. POWER's grid cell is about
0.5 x 0.625 degrees, so it knows nothing of the house's terrain or its few metres of elevation.
Step 4 extends this script with the daily and hourly history.
"""
import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import locate  # noqa: E402  (cached_get, UA)

MON = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
PARAMS = {"ghi": "CLRSKY_SFC_SW_DWN", "dni": "CLRSKY_SFC_SW_DNI", "dhi": "CLRSKY_SFC_SW_DIFF"}


def power_climatology(lat, lon):
    q = "parameters=%s&community=RE&longitude=%.4f&latitude=%.4f&format=JSON" % (",".join(PARAMS.values()), lon, lat)
    d = locate.cached_get("https://power.larc.nasa.gov/api/temporal/climatology/point?" + q)
    msg = " ".join(d.get("messages") or [])
    par = d["properties"]["parameter"]
    cell = d.get("geometry", {}).get("coordinates")  # [lon, lat, elevation of the POWER cell]
    return {k: [round(par[v][m], 3) for m in MON] for k, v in PARAMS.items()}, msg, cell


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--house-id", required=True)
    ap.add_argument("--site", default="handoffs/studio-lab/site")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    a = ap.parse_args()
    path = os.path.join(a.site, "lab", "data", "sun-%s.json" % a.house_id)
    doc = json.load(open(path)) if os.path.exists(path) else {"houseId": a.house_id}
    lat = a.lat if a.lat is not None else doc.get("lat")
    lon = a.lon if a.lon is not None else doc.get("lon")
    if lat is None or lon is None:
        raise SystemExit("no location: run locate.py first, or give --lat and --lon")
    vals, msg, cell = power_climatology(lat, lon)
    period = msg.split("(")[-1].rstrip(").") if "(" in msg else ""
    doc.setdefault("lat", round(lat, 6)); doc.setdefault("lon", round(lon, 6))
    doc["clearSkyRef"] = {
        "source": "NASA POWER climatology, CLRSKY_SFC_SW_DWN / _DNI / _DIFF", "url": "https://power.larc.nasa.gov/",
        "license": "public domain", "period": period, "units": "kWh/m2/day, mean of each month",
        "gridCell": {"lonLatElevationM": cell, "sizeDeg": "0.5 x 0.625 (MERRA-2 / CERES SYN1deg based)"},
        **vals, "fetched": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }
    with open(path, "w") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")
    print("[clearsky_ref] wrote clearSkyRef into", path, "| GHI Jan %.2f Jun %.2f kWh/m2/day, period %s" % (vals["ghi"][0], vals["ghi"][5], period))


if __name__ == "__main__":
    main()
