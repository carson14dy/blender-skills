#!/usr/bin/env python3
"""City of Missoula permits at one address, from the city's public AddressesWithPermits layer.

    python3 permits.py --address-prefix "2238 42ND" [--fixture permits_raw.json] [--out FILE]

The layer (services.arcgis.com/HfwHS0BxZBQ1E5DY ... AddressesWithPermits_mso/FeatureServer/0, Query only) has no
applicant, owner or contractor field. It does have free text (DescriptionOfWork, RecordName), which can hold names, so:
those two fields are requested ONLY to be mined in memory for roofing words and numbers (squares, sq ft, valuation is
not a field) and are never written to disk or printed. What is kept per permit: group, type, subtype, category,
application date, status, status date, and the mined tokens below.
"""
import argparse
import datetime as dt
import json
import re
import sys
import urllib.parse
import urllib.request

URL = "https://services.arcgis.com/HfwHS0BxZBQ1E5DY/arcgis/rest/services/AddressesWithPermits_mso/FeatureServer/0/query"
KEEP = ("B1_PER_GROUP", "B1_PER_TYPE", "B1_PER_SUB_TYPE", "B1_PER_CATEGORY", "ApplicationDate", "RecordStatus", "RecordStatusDate")
TEXT = ("DescriptionOfWork", "RecordName")          # mined in memory only
ROOF_WORDS = ("re-roof", "reroof", "re roof", "roofing", "shingle", "tear off", "tear-off", "roof", "addition", "remodel",
              "garage", "deck", "porch", "solar", "siding", "window", "basement", "demolition", "new construction")
SQ_RE = re.compile(r"(\d[\d,]*\.?\d*)\s*(squares|square|sq\.?\s*ft\.?|sqft|sf|ft2|sq\b)", re.I)


def mine(text):
    """Roofing words and area numbers from free text, nothing else (no names survive)."""
    t = (text or "").lower()
    words = sorted({w for w in ROOF_WORDS if w in t})
    areas = []
    for num, unit in SQ_RE.findall(t):
        v = float(num.replace(",", ""))
        u = unit.lower()
        areas.append({"value": v, "unit": "squares" if u.startswith("square") or u == "sq" else "sqft"})
    return words, areas


def iso(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).date().isoformat() if ms else None


def reduce_rows(features):
    out = []
    for f in features:
        a = f["attributes"]
        row = {k: a.get(k) for k in KEEP}
        row["ApplicationDate"] = iso(a.get("ApplicationDate")) if isinstance(a.get("ApplicationDate"), (int, float)) else a.get("ApplicationDate")
        row["RecordStatusDate"] = iso(a.get("RecordStatusDate")) if isinstance(a.get("RecordStatusDate"), (int, float)) else a.get("RecordStatusDate")
        words, areas = mine(" ".join(str(a.get(k) or "") for k in TEXT))
        row["words"], row["areas"] = words, areas
        out.append(row)
    out.sort(key=lambda r: r["ApplicationDate"] or "", reverse=True)
    return out


def query(prefix):
    # prefix goes into a LIKE; only digits, letters and spaces
    if not re.fullmatch(r"[A-Za-z0-9 ]{3,40}", prefix):
        raise ValueError("address prefix must be letters, digits and spaces")
    q = urllib.parse.urlencode({"where": "UPPER(FullAddress) LIKE '%s%%'" % prefix.upper(), "outFields": ",".join(KEEP + TEXT),
                                "returnGeometry": "false", "f": "json"})
    req = urllib.request.Request(URL + "?" + q, headers={"User-Agent": "alt-sources/0.1 (public-data check)"})
    return json.load(urllib.request.urlopen(req, timeout=40)).get("features", [])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--address-prefix", required=True)
    ap.add_argument("--fixture")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    feats = json.load(open(a.fixture))["features"] if a.fixture else query(a.address_prefix)
    rows = reduce_rows(feats)
    txt = json.dumps(rows, indent=1)
    if a.out:
        open(a.out, "w").write(txt)
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
