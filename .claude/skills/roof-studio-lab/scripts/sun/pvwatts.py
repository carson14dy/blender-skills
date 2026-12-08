#!/usr/bin/env python3
"""Solar estimate data for every roof face (step 5): NREL PVWatts v8 per face orientation.

    node export_faces.js <house-id> faces.json        # the faces the page sees (tilt, true bearing, area)
    python3 pvwatts.py --house-id <house-id> --faces faces.json --site handoffs/studio-lab/site

Asks PVWatts v8 (developer.nlr.gov/api/pvwatts/v8, public, free key added by the network proxy: this script sends the
placeholder "proxy-injected" and no email or other personal data) for ONE kW of panels in each distinct face orientation
and writes <site>/lab/data/pvwatts-<house-id>.json: monthly AC kWh per kW, DC, plane-of-array irradiance, and the weather
file PVWatts used (NSRDB typical year, found by PVWatts from the location). The page scales it to the panel size the
user picks, adds ranges, and applies a terrain horizon. A few requests (one per distinct orientation), 1 s apart, cached.

Documented PVWatts v8 inputs used (all recorded in the output):
  system_capacity 1 kW; module_type 0 (standard); array_type 1 (fixed, roof mounted); losses 14.08 % (the PVWatts
  default: soiling 2, shading 3, snow 0, mismatch 2, wiring 2, connections 0.5, light-induced degradation 1.5, nameplate
  1, age 0, availability 3); dc_ac_ratio 1.2; inv_eff 96 %; dataset nsrdb; radius 0 (nearest cell).
PVWatts' own models: plane-of-array transposition, module temperature and temperature derate, inverter efficiency curve,
losses. The page does not re-implement them.
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import locate  # noqa: E402  (cached_get, polite 1 s spacing)

API = "https://developer.nlr.gov/api/pvwatts/v8.json"
LOSSES = {"soiling": 2.0, "shading": 3.0, "snow": 0.0, "mismatch": 2.0, "wiring": 2.0, "connections": 0.5,
          "lightInducedDegradation": 1.5, "nameplateRating": 1.0, "age": 0.0, "availability": 3.0}
# PVWatts combines category losses multiplicatively: 100 x (1 - prod(1 - l/100))
TOTAL_LOSS = round(100 * (1 - __import__("math").prod(1 - v / 100 for v in LOSSES.values())), 2)
INPUTS = {"system_capacity": 1, "module_type": 0, "array_type": 1, "losses": TOTAL_LOSS, "dc_ac_ratio": 1.2, "inv_eff": 96.0,
          "gcr": 0.4, "dataset": "nsrdb", "radius": 0, "timeframe": "monthly"}


def log(*a):
    print("[pvwatts]", *a, file=sys.stderr)


def request(lat, lon, tilt, az):
    q = {"api_key": os.environ.get("NREL_API_KEY", "proxy-injected"), "lat": "%.4f" % lat, "lon": "%.4f" % lon,
         "tilt": "%.1f" % tilt, "azimuth": "%.1f" % (az % 360), **{k: v for k, v in INPUTS.items()}}
    d = locate.cached_get(API + "?" + urllib.parse.urlencode(q))
    if d.get("errors"):
        raise SystemExit("PVWatts refused the request: %s" % d["errors"])
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--house-id", required=True)
    ap.add_argument("--faces", required=True, help="JSON from export_faces.js")
    ap.add_argument("--site", default="handoffs/studio-lab/site")
    a = ap.parse_args()
    sunf = os.path.join(a.site, "lab", "data", "sun-%s.json" % a.house_id)
    sun = json.load(open(sunf))
    fj = json.load(open(a.faces))
    cache, faces, station, ssc = {}, [], None, None
    for f in fj["faces"]:
        key = (round(f["tiltDeg"], 1), round(f["azDeg"], 1))
        if key not in cache:
            d = request(sun["lat"], sun["lon"], *key)
            cache[key] = d
            log("tilt %.1f azimuth %.1f: %.0f kWh/kW/yr, POA %.0f kWh/m2" % (key + (d["outputs"]["ac_annual"], sum(d["outputs"]["poa_monthly"]))))
        o = cache[key]["outputs"]
        station = station or cache[key]["station_info"]
        ssc = ssc or cache[key].get("ssc_info", {})
        r1 = lambda xs: [round(x, 2) for x in xs]
        faces.append({
            "index": f["index"], "label": f["label"], "tiltDeg": f["tiltDeg"], "azDeg": f["azDeg"], "areaFt2": f["areaFt2"],
            "askedTiltDeg": key[0], "askedAzimuthDeg": key[1],
            "acMonthlyKwhPerKw": r1(o["ac_monthly"]), "acAnnualKwhPerKw": round(o["ac_annual"], 1),
            "dcMonthlyKwhPerKw": r1(o["dc_monthly"]), "poaMonthlyKwhM2": r1(o["poa_monthly"]), "poaAnnualKwhM2": round(sum(o["poa_monthly"]), 1),
            "capacityFactorPct": round(o["capacity_factor"], 2),
        })
    out = {
        "houseId": a.house_id, "generated": dt.date.today().isoformat(),
        "source": {"name": "NREL PVWatts v8", "url": "https://developer.nlr.gov/docs/solar/pvwatts/v8/", "license": "public domain (US government)",
                   "model": ssc.get("module"), "sscVersion": ssc.get("version")},
        "weather": {"source": station.get("weather_data_source"), "cellLat": station.get("lat"), "cellLon": station.get("lon"), "elevM": station.get("elev"),
                    "distanceM": station.get("distance"), "file": station.get("solar_resource_file"), "note": "a typical meteorological year from the NSRDB, chosen by PVWatts for this location"},
        "inputs": {**INPUTS, "units": "kWh AC per kW of nameplate DC, per month", "lossesTotalPct": TOTAL_LOSS, "lossesByCategoryPct": LOSSES,
                   "assumed": ["standard module (PVWatts v8 module_type 0)", "fixed, roof mounted (array_type 1)", "year-one output: no degradation, no battery", "snow loss set to 0 (snow days are shown as context)"]},
        "faces": faces,
    }
    path = os.path.join(a.site, "lab", "data", "pvwatts-%s.json" % a.house_id)
    with open(path, "w") as f:
        json.dump(out, f, separators=(",", ":"))
        f.write("\n")
    log("wrote %s (%d bytes, %d requests for %d faces); total losses %.2f %%" % (path, os.path.getsize(path), len(cache), len(faces), TOTAL_LOSS))


if __name__ == "__main__":
    main()
