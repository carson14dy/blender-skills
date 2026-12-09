#!/usr/bin/env python3
"""Montana Cadastral API: the dimension-bearing fields of one dwelling, whitelist only.

    python3 cadastral_dims.py --geocode 04-2093-06-1-15-14-0000 [--out FILE] [--fixture dwelling_raw.json]

Allowed endpoints: api/v1/TaxYear, api/Dwelling, api/v1/Buildings. Never Properties/Summary, Owner or Search (they
return names). Everything an answer carries that is not in KEEP_* is dropped on read, so owner, comment and cost
fields cannot reach a file. The geocode is the parcel id the owner's building already has in this repo.
`--fixture` reads a saved raw answer instead of the network (tests).
"""
import argparse
import json
import sys
import urllib.parse
import urllib.request

API = "https://svc.mt.gov/msl/cadastralapi"
ALLOWED = ("api/v1/TaxYear", "api/Dwelling", "api/v1/Buildings")
KEEP_DETAILS = ("storyHeight", "roofTypeDescription", "roofMaterialDescription", "yearBuilt", "effectiveYear", "yearRemodel",
                "degreeRemodeled", "sfla", "heatedArea", "firstCostArea", "secondCostArea", "halfStoryCostArea", "atticCostArea",
                "basementCostArea", "basementFinishedArea", "unfinishedArea", "garageCapacity", "fireplaceStacks",
                "fireplaceOpenings", "fireplaceStories", "foundationDescription")
KEEP_ADD = ("firstDescription", "lowerDescription", "secondDescription", "area", "year")
KEEP_OTHER = ("typeDescription", "quantity")
KEEP_BUILDING = ("improvementDescription", "yearBlt", "qty", "width", "length", "area", "height")


def pick(row, keys):
    return {k: (row.get(k) if row.get(k) not in ("", None) else None) for k in keys}


def reduce_dwelling(raw):
    """raw = list of {details:[...], additions:[...], otherFeatures:[...]} -> whitelisted dict. 0 years stay unknown."""
    out = {"details": [], "additions": [], "otherFeatures": []}
    for d in raw or []:
        for det in d.get("details") or []:
            r = pick(det, KEEP_DETAILS)
            for y in ("yearRemodel", "yearBuilt", "effectiveYear"):
                if r.get(y) == 0:
                    r[y] = None
            out["details"].append(r)
        for a in d.get("additions") or []:
            r = pick(a, KEEP_ADD)
            if r.get("year") == 0:
                r["year"] = None
            out["additions"].append(r)
        for o in d.get("otherFeatures") or []:
            out["otherFeatures"].append(pick(o, KEEP_OTHER))
    return out


def reduce_buildings(raw):
    return [pick(b, KEEP_BUILDING) for b in raw or []]


def get(endpoint, params):
    if endpoint not in ALLOWED:
        raise ValueError("endpoint %r not allowed; allowed: %s" % (endpoint, ALLOWED))
    url = "%s/%s?%s" % (API, endpoint, urllib.parse.urlencode(params))
    req = urllib.request.Request(url, headers={"User-Agent": "alt-sources/0.1 (public-data check)"})
    return json.load(urllib.request.urlopen(req, timeout=40))


def run(geocode, fixture=None):
    if fixture:
        raw = json.load(open(fixture))
        return {"geocode": geocode, "taxYear": raw.get("taxYear"), "dwelling": reduce_dwelling(raw["dwelling"]),
                "buildings": reduce_buildings(raw.get("buildings"))}
    years = get("api/v1/TaxYear", {"geocode": geocode})
    ty = max(int(y) for y in years)
    return {"geocode": geocode, "taxYear": ty, "dwelling": reduce_dwelling(get("api/Dwelling", {"geocode": geocode, "taxYear": ty})),
            "buildings": reduce_buildings(get("api/v1/Buildings", {"geocode": geocode, "taxYear": ty}))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--geocode", required=True)
    ap.add_argument("--fixture")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    res = run(a.geocode, a.fixture)
    txt = json.dumps(res, indent=1)
    if a.out:
        open(a.out, "w").write(txt)
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
