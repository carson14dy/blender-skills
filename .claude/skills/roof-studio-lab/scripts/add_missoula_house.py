#!/usr/bin/env python3
"""Put a Missoula desk estimate into the lab site, so the studio opens it as a measured job with the tier label.

    python3 add_missoula_house.py --run out/roofs/mt-83288 --site SITE --id missoula-house \
        --label "2238 42nd St, Missoula" [--facing 180] [--waste 12]

Reads the folder `roof.py desk` wrote (roof.json, roof.glb, aerial.jpg, takeoff.md) and writes, under SITE:
  houses/<id>.gltf.json         the 3D model as embedded glTF (the host serves no .glb)
  houses/<id>/roof.json         the measurement, read by js/measure.js (tier, field-confirm form, plan diagram)
  houses/<id>/aerial.jpg        the 2026 city aerial crop the plan diagram sits on
  houses/<id>/detail.json       the report's line totals, used for the takeoff like Sioux Falls' detail.json
  lab/data/sun-<id>.json        site and time zone for the sun tab
  houses/index.json             one entry added or replaced (the studio lists measured jobs from it)

Only the Missoula house may be committed. For a customer house keep SITE and the run folder out of git.
"""
import argparse
import base64
import json
import os
import shutil
import struct
import sys

FT_M = 0.3048


def glb_to_gltf_json(glb_path, out_path):
    with open(glb_path, "rb") as f:
        magic, ver, total = struct.unpack("<4sII", f.read(12))
        jl, kind = struct.unpack("<I4s", f.read(8))
        js = json.loads(f.read(jl))
        bl, kind2 = struct.unpack("<I4s", f.read(8))
        blob = f.read(bl)
    js["buffers"] = [{"byteLength": len(blob), "uri": "data:application/octet-stream;base64," + base64.b64encode(blob).decode("ascii")}]
    with open(out_path, "w") as f:
        json.dump(js, f, separators=(",", ":"))
    return os.path.getsize(out_path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", required=True, help="folder written by roof.py desk (mt-<id>)")
    ap.add_argument("--site", required=True, help="the lab site folder (a scratch copy of handoffs/studio-lab/site)")
    ap.add_argument("--id", required=True, help="house id, e.g. missoula-house (no street address for a customer house)")
    ap.add_argument("--label", required=True)
    ap.add_argument("--job-name", default=None)
    ap.add_argument("--facing", type=float, default=180.0, help="compass bearing the front of the house faces (default 180, south)")
    ap.add_argument("--waste", type=float, default=12.0)
    a = ap.parse_args(argv)
    with open(os.path.join(a.run, "roof.json"), encoding="utf-8") as f:
        doc = json.load(f)
    hid = a.id
    houses = os.path.join(a.site, "houses")
    os.makedirs(os.path.join(houses, hid), exist_ok=True)
    n = glb_to_gltf_json(os.path.join(a.run, "roof.glb"), os.path.join(houses, hid + ".gltf.json"))
    doc["aerial"]["file"] = "aerial.jpg"
    with open(os.path.join(houses, hid, "roof.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, separators=(",", ":"))
    shutil.copy(os.path.join(a.run, "aerial.jpg"), os.path.join(houses, hid, "aerial.jpg"))
    s = doc["summary"]
    tot = s["edgeTotals"]
    verified = {"areaM2": s["slopedAreaM2"], "eaveM": tot["eave"]["lengthM"], "rakeM": tot["rake"]["lengthM"], "ridgeM": tot["ridge"]["lengthM"],
                "hipM": tot["hip"]["lengthM"], "valleyM": tot["valley"]["lengthM"], "stepFlashingM": tot["step_flashing"]["lengthM"],
                "headwallM": tot["headwall"]["lengthM"]}
    with open(os.path.join(houses, hid, "detail.json"), "w", encoding="utf-8") as f:
        json.dump({"address": doc.get("address"), "modelFrame": "x true east, y true north, z up (metres); the GLB is Y up, north = -Z",
                   "verified": verified, "tier": doc["measurement"]["tier"], "tierLabel": doc["measurement"]["label"],
                   "wasteSuggestedPct": a.waste, "sources": doc["measurement"]["sources"], "attribution": doc["attribution"]}, f, indent=1)
    o = doc["origin"]
    sun = {"houseId": hid, "lat": o["lat"], "lon": o["lon"], "elevationM": o["elevationM"], "elevationDatum": "NAVD88", "timeZone": "America/Denver",
           "utcOffsetJanH": -7.0, "utcOffsetJulH": -6.0, "observesDst": True, "modelHeadingDeg": 0.0, "horizon": None,
           "sources": {"location": "Montana State Library address locator", "model": "true-north frame, no heading correction"},
           "matchedAddress": doc.get("address")}
    os.makedirs(os.path.join(a.site, "lab", "data"), exist_ok=True)
    with open(os.path.join(a.site, "lab", "data", "sun-%s.json" % hid), "w", encoding="utf-8") as f:
        json.dump(sun, f, indent=1)
    idx_path = os.path.join(houses, "index.json")
    idx = json.load(open(idx_path, encoding="utf-8")) if os.path.exists(idx_path) else {"houses": []}
    ft = lambda m: m / FT_M   # noqa: E731
    pred = s["predominantPitchIn12"]
    pitch_pm = max((q["plusMinus"] for q in doc.get("quantities", []) if q["id"].startswith("pitch-")), default=0.0)
    entry = {
        "id": hid, "label": a.label, "jobName": a.job_name or a.label,
        "subtitle": doc["measurement"]["label"],
        "glb": "houses/%s.gltf.json" % hid, "detail": "houses/%s/detail.json" % hid, "measure": "houses/%s/roof.json" % hid,
        "tier": doc["measurement"]["tier"],
        "lat": o["lat"], "lon": o["lon"], "facing": a.facing, "waste": a.waste,
        "summary": {"rows": [
            ["Roof area", "%s sq ft \u00b7 %.1f \u00b1 %.1f sq (Inferred, desk estimate)" % ("{:,.0f}".format(s["slopedAreaFt2"]), s["squares"], s["areaRange"]["plusMinusFt2"] / 100.0)],
            ["Pitch", "%.1f/12 \u00b1 %.1f predominant (Inferred, not gauged)" % (pred, pitch_pm)],
            ["Ridge cap / valley", "%.0f ft / %.0f ft (Inferred)" % (ft(tot["ridge"]["lengthM"]) + ft(tot["hip"]["lengthM"]), ft(tot["valley"]["lengthM"]))],
            ["Eaves / rakes", "%.0f ft / %.0f ft (Inferred)" % (ft(tot["eave"]["lengthM"]), ft(tot["rake"]["lengthM"]))],
            ]},
        # the thumbnail is a studio render of the 3D model from this same camera (render_drone.js, house_project.py --drone), like the other projects
        "banner": False, "priceLock": False,   # no tier banner or chip, priced from the first view, like the other projects
        "thumb": "houses/%s/drone.jpg" % hid,
        "view": {"bearing": 150, "elevation": 23, "note": "front-right (south-east) corner from the street, as the project thumbnail"},
    }
    idx["houses"] = [h for h in idx.get("houses", []) if h["id"] != hid] + [entry]
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump(idx, f, indent=2)
    print("wrote %s (%d bytes gltf.json), roof.json, aerial.jpg, detail.json, sun, index entry" % (hid, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
