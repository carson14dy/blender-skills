#!/usr/bin/env python3
"""Every Esri World Imagery Wayback release, reduced to the real capture dates over one point.

    python3 wayback_catalog.py --out office/wayback_catalogue.json [--config waybackconfig.json] [--workers 6]

Config: https://s3-us-west-2.amazonaws.com/config.maptiles.arcgis.com/waybackconfig.json (one entry per release: itemTitle
"World Imagery (Wayback YYYY-MM-DD)", itemURL tile template, metadataLayerUrl). For each release the metadata layer is queried at the
point (layers 0-5 = 1.9 cm ... 60 cm, finest first; fields SRC_DATE2, SRC_RES, SAMP_RES, NICE_NAME, SRC_ACC; no other fields) and the first
layer that answers gives the capture. Releases that report the same (capture date, resolution, product) are one image: the catalogue keeps the
first and last release id and date that carry it. Esri terms: imagery (c) Esri and its data providers; attribute, no bulk use. Leaf state is
not in the metadata; `leafSeasonFromMonth` is only a guess from the capture month for Missoula (Nov-Mar bare, Apr and Oct transitional, May-Sep leaf-on).
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import json
import os
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo  # noqa: E402

CONFIG = "https://s3-us-west-2.amazonaws.com/config.maptiles.arcgis.com/waybackconfig.json"
FIELDS = "SRC_DATE2,SRC_RES,SAMP_RES,NICE_NAME,SRC_ACC"


def release_date(title):
    m = re.search(r"(\d{4}-\d{2}-\d{2})", title or "")
    return m.group(1) if m else None


def leaf_season_from_month(date_iso):
    if not date_iso:
        return None
    m = int(date_iso[5:7])
    return "bare (guess)" if m in (11, 12, 1, 2, 3) else ("transitional (guess)" if m in (4, 10) else "leaf-on (guess)")


def reduce_capture(attrs):
    """One metadata attribute dict -> capture row. SRC_DATE2 is epoch ms."""
    d = attrs.get("SRC_DATE2")
    date = dt.datetime.fromtimestamp(d / 1000, dt.timezone.utc).date().isoformat() if isinstance(d, (int, float)) and d > 0 else None
    return {"captureDate": date, "srcResM": attrs.get("SRC_RES"), "sampResM": attrs.get("SAMP_RES"), "product": (attrs.get("NICE_NAME") or "").strip() or None,
            "srcAccM": attrs.get("SRC_ACC")}


def dedupe(rows):
    """rows: [{releaseId, releaseDate, capture:{...}|None}] -> one entry per (captureDate, srcResM, product)."""
    out = {}
    for r in sorted(rows, key=lambda r: r["releaseDate"] or ""):
        c = r.get("capture")
        key = (c["captureDate"], c["srcResM"], c["product"]) if c else ("no-metadata",)
        e = out.setdefault(key, {"capture": c, "releases": [], "firstReleaseId": r["releaseId"], "firstReleaseDate": r["releaseDate"]})
        e["releases"].append(r["releaseId"])
        e["lastReleaseId"], e["lastReleaseDate"] = r["releaseId"], r["releaseDate"]
    res = []
    for e in out.values():
        e["nReleases"] = len(e.pop("releases"))
        if e["capture"]:
            e["capture"]["leafSeasonFromMonth"] = leaf_season_from_month(e["capture"]["captureDate"])
        res.append(e)
    return sorted(res, key=lambda e: (e["capture"] or {}).get("captureDate") or "")


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": geo.UA})
    return json.load(urllib.request.urlopen(req, timeout=40))


def query_release(rid, cfg, lon, lat):
    base = cfg["metadataLayerUrl"]
    for layer in range(0, 6):
        q = urllib.parse.urlencode({"geometry": "%f,%f" % (lon, lat), "geometryType": "esriGeometryPoint", "inSR": 4326,
                                    "spatialRel": "esriSpatialRelIntersects", "outFields": FIELDS, "returnGeometry": "false", "f": "json"})
        try:
            r = _get("%s/%d/query?%s" % (base, layer, q))
        except Exception:
            continue
        if r.get("features"):
            c = reduce_capture(r["features"][0]["attributes"])
            c["metadataLayer"] = layer
            return {"releaseId": rid, "releaseDate": release_date(cfg["itemTitle"]), "capture": c, "tileTemplate": cfg["itemURL"]}
    return {"releaseId": rid, "releaseDate": release_date(cfg["itemTitle"]), "capture": None, "tileTemplate": cfg["itemURL"]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--config")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--lon", type=float, default=geo.OFFICE_LON)
    ap.add_argument("--lat", type=float, default=geo.OFFICE_LAT)
    a = ap.parse_args(argv)
    cfg = json.load(open(a.config)) if a.config else _get(CONFIG)
    with cf.ThreadPoolExecutor(a.workers) as ex:
        rows = list(ex.map(lambda kv: query_release(kv[0], kv[1], a.lon, a.lat), cfg.items()))
    cat = dedupe(rows)
    json.dump({"point": [a.lon, a.lat], "nReleases": len(rows), "captures": cat}, open(a.out, "w"), indent=1)
    for e in cat:
        c = e["capture"] or {}
        print(c.get("captureDate"), c.get("srcResM"), c.get("product"), "releases", e["firstReleaseDate"], "to", e["lastReleaseDate"], "(%d)" % e["nReleases"], "first id", e["firstReleaseId"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
