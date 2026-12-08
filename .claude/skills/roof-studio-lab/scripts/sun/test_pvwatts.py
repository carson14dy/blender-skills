#!/usr/bin/env python3
"""Offline test of pvwatts.py: request assembly (placeholder key, documented inputs, nothing personal), one request per
distinct orientation, output layout. PVWatts is replaced by a stub."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pvwatts

bad = 0
def check(name, ok, detail=""):
    global bad; bad += not ok; print("%-4s %s %s" % ("ok" if ok else "FAIL", name, detail))

check("default PVWatts losses combine to 14.08 %", pvwatts.TOTAL_LOSS == 14.08, str(pvwatts.TOTAL_LOSS))
urls = []
def stub(url, ttl_days=365):
    urls.append(url)
    return {"errors": [], "station_info": {"lat": 43.53, "lon": -96.82, "elev": 454.3, "distance": 274, "weather_data_source": "NSRDB PSM V3 GOES tmy-2020 3.2.0", "solar_resource_file": "1.csv"},
            "ssc_info": {"module": "pvwattsv8", "version": 280},
            "outputs": {"ac_monthly": [10.0] * 12, "dc_monthly": [11.0] * 12, "poa_monthly": [100.0] * 12, "ac_annual": 120.0, "capacity_factor": 13.0}}
pvwatts.locate.cached_get = stub
with tempfile.TemporaryDirectory() as td:
    os.makedirs(os.path.join(td, "lab", "data"))
    json.dump({"lat": 43.53, "lon": -96.82}, open(os.path.join(td, "lab", "data", "sun-t.json"), "w"))
    faces = {"faces": [{"index": 0, "label": "Plane 1", "tiltDeg": 26.37, "azDeg": 269.68, "areaFt2": 600.0},
                       {"index": 1, "label": "Plane 2", "tiltDeg": 26.37, "azDeg": 269.68, "areaFt2": 100.0},   # same orientation as 1
                       {"index": 2, "label": "Plane 3", "tiltDeg": 26.15, "azDeg": 179.68, "areaFt2": 200.0}]}
    fp = os.path.join(td, "faces.json"); json.dump(faces, open(fp, "w"))
    sys.argv = ["pvwatts.py", "--house-id", "t", "--faces", fp, "--site", td]
    pvwatts.main()
    out = json.load(open(os.path.join(td, "lab", "data", "pvwatts-t.json")))
check("one request per distinct orientation (3 faces, 2 orientations)", len(urls) == 2, str(len(urls)))
q = urls[0]
check("request uses the placeholder key and the documented inputs", "api_key=proxy-injected" in q and "array_type=1" in q and "module_type=0" in q and "losses=14.08" in q and "dataset=nsrdb" in q and "system_capacity=1" in q and "dc_ac_ratio=1.2" in q, q.split("?")[1][:200])
check("request carries no email or personal field", "@" not in q and "%40" not in q and "email" not in q and "name" not in q.split("?")[1].replace("full_name", ""))
check("output: faces keep their own area and share a result when the orientation is the same", out["faces"][0]["acMonthlyKwhPerKw"] == out["faces"][1]["acMonthlyKwhPerKw"] and out["faces"][1]["areaFt2"] == 100.0 and len(out["faces"]) == 3)
check("output: assumptions recorded", out["inputs"]["lossesTotalPct"] == 14.08 and out["weather"]["source"].startswith("NSRDB") and out["source"]["model"] == "pvwattsv8" and "snow loss set to 0" in " ".join(out["inputs"]["assumed"]))
print("\n" + ("FAILED" if bad else "all pvwatts builder tests passed"))
sys.exit(1 if bad else 0)
