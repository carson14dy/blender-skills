#!/usr/bin/env python3
"""Merge the imagery lists into one dated catalogue (JSON + a Markdown table).

    python3 imagery_catalogue.py --office office --out-md imagery-catalogue.md

Inputs in `office/`: naip_catalogue.json (naip_stac.py), wayback_catalogue.json (wayback_catalog.py), inputs/imagery_static.json (hand-checked
City, USGS and Montana State Library entries). Output: office/imagery_catalogue.json and the Markdown table, newest last within each section.
Dates are as reported by the source; `leaf` is observed only for images someone looked at, otherwise a guess from the month and labelled so.
"""
import argparse
import json
import os
import sys

WAYBACK_TILES = "https://wayback.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/WMTS/1.0.0/default028mm/MapServer/tile/{releaseId}/{level}/{row}/{col}"


def wayback_rows(wb):
    rows = []
    for e in wb["captures"]:
        c = e["capture"]
        if not c:
            continue
        rows.append({"date": c["captureDate"], "groundResM": c["srcResM"], "leaf": c["leafSeasonFromMonth"], "source": "Esri World Imagery Wayback (%s)" % (c["product"] or "n/a"),
                     "endpoint": WAYBACK_TILES.replace("{releaseId}", str(e["firstReleaseId"])), "access": "works",
                     "licence": "Esri terms: attribute, no bulk use", "credit": "Esri, and its data providers", "dateBasis": "Wayback release metadata layer SRC_DATE2",
                     "note": "in %d releases, %s to %s (first release id %s, last %s); accuracy %s m" % (e["nReleases"], e["firstReleaseDate"], e["lastReleaseDate"], e["firstReleaseId"], e["lastReleaseId"], c.get("srcAccM"))})
    return rows


def naip_rows(nc):
    return [{"date": r["date"], "groundResM": r["gsdM"], "leaf": r["leafSeasonFromMonth"], "source": "NAIP via Microsoft Planetary Computer STAC (%s)" % r["id"],
             "endpoint": r["itemUrl"], "access": "works (search and bbox export need no key)", "licence": "public domain (USDA FSA)", "credit": "USDA Farm Service Agency NAIP, via Microsoft Planetary Computer",
             "dateBasis": "STAC item datetime", "note": "export: .../api/data/v1/item/bbox/{minx},{miny},{maxx},{maxy}/{w}x{h}.png?collection=naip&item=%s&assets=image&asset_bidx=image|1,2,3" % r["id"]} for r in nc["items"]]


def md_table(rows):
    out = ["| Date | Ground res (m) | Leaf | Source | Endpoint | Access | Licence / credit | Date basis / note |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append("| %s | %s | %s | %s | `%s` | %s | %s; %s | %s. %s |" % (r["date"], r["groundResM"], r["leaf"], r["source"], r["endpoint"], r["access"], r["licence"], r["credit"], r["dateBasis"], r.get("note", "")))
    return "\n".join(out)


def build(office):
    nc = json.load(open(os.path.join(office, "naip_catalogue.json")))
    wb = json.load(open(os.path.join(office, "wayback_catalogue.json")))
    st = json.load(open(os.path.join(office, "inputs", "imagery_static.json")))["entries"]
    key = lambda r: str(r["date"])
    usable = lambda r: r["date"][:2] == "20" and not r["access"].startswith("unreachable")
    sections = {"Orthoimages with a real capture date (sorted by date)": sorted([r for r in st if usable(r)] + naip_rows(nc) + wayback_rows(wb), key=key),
                "Montana State Library holdings, historical and other (not reachable or not useful)": [r for r in st if not usable(r)]}
    return sections


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--office", required=True)
    ap.add_argument("--out-md", required=True)
    a = ap.parse_args(argv)
    sec = build(a.office)
    json.dump(sec, open(os.path.join(a.office, "imagery_catalogue.json"), "w"), indent=1)
    with open(a.out_md, "w") as f:
        f.write("# Dated public imagery over the Rooftec office (2238 42nd St, Missoula), checked 2026-12-09\n\nNo login, no key, no bot-wall workaround. Built by `scripts/imagery_catalogue.py` from "
                "`office/naip_catalogue.json`, `office/wayback_catalogue.json` and `office/inputs/imagery_static.json`. Images are never committed.\n\n")
        for title, rows in sec.items():
            f.write("## %s\n\n%s\n\n" % (title, md_table(rows)))
    print("rows:", {k: len(v) for k, v in sec.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
