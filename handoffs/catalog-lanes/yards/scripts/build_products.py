#!/usr/bin/env python3
"""Merge data/rows_*.json into products.json, mapping.json and summary.md (deterministic; no network)."""
import collections, glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); Y = os.path.join(HERE, ".."); D = os.path.join(Y, "data")
SUP = os.path.join(Y, "..", "..", "suppliers-mt", "suppliers.json")
LANE = ["western-building-center-missoula", "wbc-kalispell", "wbc-evergreen-kalispell", "wbc-polson", "wbc-ronan", "western-building-center-stevensville",
        "boyce-lumber", "badger-building-center-kalispell", "mead-lumber-butte", "protech-steel-helena", "epic-steel", "glacier-steel-kalispell",
        "darby-distribution", "dons-home-center-hamilton"] + [f"murdochs-{c}" for c in ("anaconda", "butte", "hamilton", "helena", "kalispell", "missoula", "polson")]
# kind -> (studio type id, project, status). Existing kinds are in materials-taxonomy.js; "proposed" kinds are new.
E_ = "existing"; P_ = "proposed"
KINDS = {
 "architectural": ("architectural", "roof", E_), "threeTab": ("threeTab", "roof", E_), "panel": ("ribbed", "roof", E_), "proRib": ("ribbed", "roof", E_),
 "corrugated": ("corrugated", "roof", E_), "standingSeam": ("standingSeam", "roof", E_), "proSnap": ("standingSeam", "roof", E_), "stoneCoated": ("stoneCoated", "roof", E_),
 "cedar": ("cedar", "roof", E_), "shingleCap": ("hipRidge", "accessories", E_), "metalCap": ("metalCap", "accessories", E_), "starter": ("starter", "accessories", E_),
 "dripEdge": ("dripEdge", "accessories", E_), "rakeTrim": ("dripEdge", "accessories", E_), "valley": ("valley", "accessories", E_), "ridgeVent": ("ridgeVent", "accessories", E_),
 "closure": ("ridgeVent", "accessories", E_), "synthetic": ("synthetic", "underlayment", E_), "felt": ("felt", "underlayment", E_), "baseSheet": ("felt", "underlayment", E_),
 "iceWater": ("iceWater", "underlayment", E_), "flashingTape": ("flashingTape", "underlayment", E_), "gutterApron": ("gutterApron", "gutters", E_),
 "rollRoofing": ("rollRoofing", "roof", P_), "tile": ("tileSlate", "roof", P_), "slate": ("tileSlate", "roof", P_), "compositeShake": ("tileSlate", "roof", P_), "compositeSlate": ("tileSlate", "roof", P_),
 "stepFlashing": ("flashing", "accessories", P_), "pipeBoot": ("flashing", "accessories", P_), "wallFlashing": ("flashing", "accessories", P_), "flashingRoll": ("flashing", "accessories", P_), "metalTrim": ("flashing", "accessories", P_),
 "boxVent": ("roofVents", "accessories", P_), "turbineVent": ("roofVents", "accessories", P_), "powerVent": ("roofVents", "accessories", P_), "soffitVent": ("roofVents", "accessories", P_), "gableVent": ("roofVents", "accessories", P_), "ventCap": ("roofVents", "accessories", P_),
 "coilNail": ("nails", "accessories", P_), "roofNail": ("nails", "accessories", P_), "roofScrew": ("nails", "accessories", P_),
 "roofCement": ("sealants", "accessories", P_), "roofSealant": ("sealants", "accessories", P_), "roofCoating": ("sealants", "accessories", P_),
 "gutter": ("gutterSystems", "gutters", P_), "downspout": ("gutterSystems", "gutters", P_), "gutterAccessory": ("gutterSystems", "gutters", P_), "gutterGuard": ("gutterGuards", "gutters", P_),
 "soffit": ("soffitFascia", "accessories", P_), "fascia": ("soffitFascia", "accessories", P_), "snowGuard": ("snowGuards", "accessories", P_), "roofDeIce": ("roofDeIce", "accessories", P_),
 "shingleUnspecified": ("unspecified", "roof", P_), "metalUnspecified": ("unspecified", "roof", P_), "underlaymentUnspecified": ("unspecifiedUnderlayment", "underlayment", P_),
 "flashingUnspecified": ("flashing", "accessories", P_), "fastenerUnspecified": ("nails", "accessories", P_),
}
NEW_TYPES = {"soffitFascia": ("Soffit & fascia", "accessories", "Roof-edge soffit panels and fascia/trim boards."),
 "snowGuards": ("Snow guards", "accessories", "Snow retention for metal roofs (S-5 and CorGard style)."),
 "roofDeIce": ("Roof de-icing cable", "accessories", "Heat cable for ice dams and gutters."),
 "unspecified": ("Roof coverings, line not published", "roof", "Category-only listings (a brand or 'metal' / 'composite' with no line or profile). typeOf() already sends unknown kinds to Roof accessories > Other; this type would group them properly."),
 "unspecifiedUnderlayment": ("Underlayment, kind not published", "underlayment", "Underlayment named without saying felt, synthetic or ice & water.")}
KIND_NOTES = {"metalTrim": "Metal-roof trim not covered by an existing kind (eave, gable, sidewall, endwall, J, transition).", "ventCap": "Roof caps for bath fans, hoods and dryers.", "compositeShake": "Polymer shake (DaVinci).", "compositeSlate": "Polymer slate (DaVinci)."}

def load_rows():
    rows = []
    for f in sorted(glob.glob(os.path.join(D, "rows_*.json"))):
        d = json.load(open(f))
        for r in d["rows"]: r["_group"] = d["group"]
        rows += d["rows"]
    return rows, {s: n for f in sorted(glob.glob(os.path.join(D, "rows_*.json"))) for s, n in json.load(open(f)).get("notes", {}).items()}

def main(out_dir=None):
    O = out_dir or Y
    sup = {s["slug"]: s for s in json.load(open(SUP))["suppliers"]}
    rows, notes = load_rows()
    products = []
    for r in rows:
        k = r["kind"]
        if k not in KINDS: raise SystemExit(f"kind {k} has no mapping ({r['key']})")
        pid = f"yards-{r['_group']}-{r['key']}"
        prices = {}
        for s in r["carriedBy"]:
            prices[s] = {"price": r["price"], "priceNote": r["priceNote"], "unit": r.get("unit"), "availability": r.get("availability"), "url": r["url"], "fetched_at": r["fetched_at"]}
        p = {"id": pid, "kind": k, "type": KINDS[k][0], "name": r["name"], "brand": r.get("brand"), "line": r.get("line"),
             "colors": [{"name": c} for c in r.get("colors") or []], "profile": r.get("profile"), "gauge": r.get("gauge"), "finish": r.get("finish"),
             "size": r.get("size"), "url": r["url"], "specUrl": r.get("specUrl"), "source": r["source"], "fetched_at": r["fetched_at"],
             "carriedBy": sorted(r["carriedBy"], key=lambda s: LANE.index(s)), "prices": {s: prices[s] for s in sorted(prices, key=LANE.index)}}
        if r.get("generic"): p["generic"] = True
        if r.get("notes"): p["notes"] = r["notes"]
        products.append(p)
    products.sort(key=lambda p: (LANE.index(p["carriedBy"][0]), p["type"], p["kind"], p["id"]))
    out = {"version": 1, "lane": "L4 yards", "region": "missoula", "generated": max(p["fetched_at"] for p in products),
           "rules": ["Public pages only; robots.txt obeyed; no login, forms or quote requests.", "price is null unless the supplier's own public page shows it; priceNote then reads 'Quote: price from the store'.",
                     "Manufacturer/colour-chart links are specUrl only, never a price source.", "carriedBy lists store slugs from suppliers-mt/suppliers.json; prices is keyed by the same slugs."],
           "suppliers": {s: {"name": sup[s]["name"], "website": sup[s]["website"]} for s in LANE}, "products": products}
    json.dump(out, open(os.path.join(O, "products.json"), "w"), indent=1, ensure_ascii=False)
    mp = {"note": "Maps every kind used in products.json to a studio material type. materials-taxonomy.js is NOT edited by this lane; 'proposed' kinds and types are for the coordinator.",
          "kinds": {k: {"type": t, "project": pr, "status": st, "count": sum(1 for p in products if p["kind"] == k), **({"note": KIND_NOTES[k]} if k in KIND_NOTES else {})} for k, (t, pr, st) in sorted(KINDS.items()) if any(p["kind"] == k for p in products)},
          "proposedKinds": sorted(k for k, v in KINDS.items() if v[2] == P_ and any(p["kind"] == k for p in products)),
          "proposedTypes": {t: {"label": a, "project": b, "blurb": c} for t, (a, b, c) in NEW_TYPES.items()},
          "typesWithKindsTodayThatGainProducts": sorted({v[0] for k, v in KINDS.items() if v[2] == E_}),
          "typesWithEmptyKindsToday": ["rollRoofing", "tileSlate", "flashing", "roofVents", "nails", "sealants", "gutterSystems", "gutterGuards"]}
    json.dump(mp, open(os.path.join(O, "mapping.json"), "w"), indent=1)
    # summary
    L = ["# Yards lane (L4) summary", "", f"Generated from `data/rows_*.json` by `scripts/build_products.py`. {len(products)} product rows, "
         f"{sum(1 for p in products if any(v['price'] is not None for v in p['prices'].values()))} with a public price, rest 'Quote: price from the store'.", "",
         "Price rule: a price appears only where the supplier's own public page shows one (only murdochs.com does). Manufacturer sites are cited for specs and colours only.", ""]
    for s in LANE:
        ps = [p for p in products if s in p["carriedBy"]]
        priced = sum(1 for p in ps if p["prices"][s]["price"] is not None)
        tc = collections.Counter(p["type"] for p in ps)
        L += [f"## {sup[s]['name']} (`{s}`)", f"- Site: {sup[s]['website']}", f"- Products: {len(ps)} ({priced} priced, {len(ps)-priced} quote)",
              "- Types covered: " + (", ".join(f"{t} {n}" for t, n in sorted(tc.items())) or "none"), f"- Not published / why: {notes.get(s) or (notes.get('murdochs-all') if s.startswith('murdochs-') else None) or '-'}", ""]
    open(os.path.join(O, "summary.md"), "w").write("\n".join(L))
    print(len(products), "products")
if __name__ == "__main__": main(sys.argv[1] if len(sys.argv) > 1 else None)
