#!/usr/bin/env python3
"""Step 2 for Western Building Center: turn data/wbc_pages.json (page titles from the site's own browse pages)
into rows in data/rows_wbc.json. No prices exist on these pages (checked: none of the 183 pages shows a $ amount)."""
import json, os, re
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
WBC = ["western-building-center-missoula", "wbc-kalispell", "wbc-evergreen-kalispell", "wbc-polson", "wbc-ronan", "western-building-center-stevensville"]
Q = "Quote: price from the store"
SKIP = re.compile(r"chimney-vent-pipe|galv-black-vent-pipe|wall-louvered|coil-roofing-nailer|solatube|flex-trim-(?!original-flex-trim-exterior-roof|zzzz-flex-roof)|fabral-gr$|fabral-weather-xl|zzzz-flex-(archway|baseboard|chair|crown|door|window)|zzzz-flex$")
# (regex on path tail, kind, brand, line, extras)
R = [
 (r"commodity-asphalt-shingles", "shingleUnspecified", None, "Asphalt shingles (guide)", {}),
 (r"commodity-cedar", "cedar", None, "Cedar shakes and shingles", {}),
 (r"commodity-metal-flashings", "flashingRoll", None, "Metal flashing", {}),
 (r"closures-mastic", "closure", None, "Metal roof closures and mastic", {}),
 (r"metal-roof-screws", "roofScrew", None, "Metal roofing screws", {}),
 (r"raingutter-metal-brown", "gutter", None, "Metal rain gutters", {"colors": ["Brown"]}),
 (r"raingutter-metal-white", "gutter", None, "Metal rain gutters", {"colors": ["White"]}),
 (r"commodity-raingutter-lumber", "gutter", None, "Rain gutters", {}),
 (r"rolled-valley", "valley", None, "Rolled valley", {}),
 (r"commodity-roofing-felt", "underlaymentUnspecified", None, "Roofing felt and underlayment", {}),
 (r"davinci-hip-and-ridge", "shingleCap", "DaVinci", "Hip & Ridge Tiles", {}),
 (r"davinci-.*slate", "compositeSlate", "DaVinci", None, {}),
 (r"davinci-.*shake", "compositeShake", "DaVinci", None, {}),
 (r"epic-steel-2-corrugated-standard-ridge", "metalCap", "Epic Steel", "2.5in Corrugated ridge cap", {}),
 (r"epic-steel-2-corrugated", "corrugated", "Epic Steel", "Corrugated 2.5in", {"profile": "2.5in Corrugated"}),
 (r"epic-steel-3-tuf-rib", "panel", "Epic Steel", "Tuf-Rib 3ft", {"profile": "3ft Tuf-Rib"}),
 (r"epic-steel-7-2-box-rib", "panel", "Epic Steel", "Box Rib 7.2in", {"profile": "7.2in Box Rib"}),
 (r"epic-steel-7-8-corrugated", "corrugated", "Epic Steel", "Corrugated 7/8in", {"profile": "7/8in Corrugated"}),
 (r"epic-steel-eave-trim", "dripEdge", "Epic Steel", "Eave trim", {}),
 (r"epic-steel-ridge-cap", "metalCap", "Epic Steel", "Ridge cap, bent to pitch", {}),
 (r"fabral-.*ssr", "standingSeam", "Fabral", "SSR 150", {"profile": "1.5in SSR 150", "gauge": "24"}),
 (r"fabral-.*corrugated", "corrugated", "Fabral", "Corrugated 2.5in", {"profile": "2.5in Corrugated"}),
 (r"fabral-grandrib-liner", "panel", "Fabral", "GrandRib Liner", {"profile": "GrandRib liner (interior)"}),
 (r"fabral-grandrib-3-plus", "proRib", "Fabral", "GrandRib 3 Plus", {"profile": "GrandRib 3 Plus", "gauge": "29"}),
 (r"fabral-grandrib-3", "proRib", "Fabral", "GrandRib 3", {"profile": "GrandRib 3", "gauge": "29"}),
 (r"fabral-grg", "panel", "Fabral", "GRG", {"profile": "GRG", "gauge": "29"}),
 (r"fabral-horizon", "standingSeam", "Fabral", "Horizon S100", {"profile": "Horizon S100", "gauge": "26"}),
 (r"fabral-(mighti-rib|pbr)", "proRib", "Fabral", "PBR / Mighti-Rib", {"profile": "PBR", "gauge": "26"}),
 (r"fabral-ultra-?loc", "standingSeam", "Fabral", "UltraLoc 16", {"profile": "UltraLoc 16", "gauge": "26"}),
 (r"flex-trim", "fascia", "Flex Trim", "Exterior roof trim (flexible)", {}),
 (r"gaf-.*prostart", "starter", "GAF", "ProStart", {}),
 (r"gaf-deckarmor", "synthetic", "GAF", "DeckArmor", {}),
 (r"gaf-feltbuster", "synthetic", "GAF", "FeltBuster", {}),
 (r"gaf-gafglas", "baseSheet", "GAF", "GafGlas base sheet", {}),
 (r"gaf-(general|ruberoid)", "rollRoofing", "GAF", "Ruberoid modified bitumen", {}),
 (r"gaf-hdz", "architectural", "GAF", "Timberline HDZ", {}),
 (r"gaf-tiger-paw", "synthetic", "GAF", "Tiger Paw", {}),
 (r"gaf-timberline-hd", "shingleCap", "GAF", "Timberline HD / TimberTex hip & ridge", {}),
 (r"gaf-weather(-?watch|guard)", "iceWater", "GAF", "WeatherWatch / StormGuard", {}),
 (r"gap-waterguard", "iceWater", "G.A.P.", "WaterGuard Rain & Ice", {}),
 (r"grip-rite-high-temp", "iceWater", "Grip-Rite", "High-Temp Ice & Water Shield", {}),
 (r"huber-.*peel-and-stick", "iceWater", "Huber ZIP System", "ZIP System Peel and Stick roof underlayment", {}),
 (r"landmark-life", "architectural", "CertainTeed", "Landmark IR", {}),
 (r"landmark-30", "architectural", "CertainTeed", "Landmark 30 Year", {}),
 (r"pabco-.*(ridge)", "shingleCap", "Pabco", "Shadow Cap ridge", {}),
 (r"pabco-starter", "starter", "Pabco", "Universal Starter", {}),
 (r"pabco-(general|antique|driftwood|oakwood|pewter|weathered).*", "architectural", "Pabco", "Premier 30-year laminated", {}),
 (r"truguard", "gutterGuard", "Quality Edge", "TruGuard", {}),
 (r"taylor-metal-products-zincalume", "metalUnspecified", "Taylor Metal Products", "Zincalume Plus AZ-55 (unpainted)", {"gauge": "26", "finish": "Zincalume Plus AZ-55"}),
 (r"taylor-metal-products", "metalUnspecified", "Taylor Metal Products", "ArmorTech painted steel", {"gauge": "26", "finish": "ArmorTech"}),
 (r"amerimax-(1-5|white-vinyl-gutter-hook|white-vinyl-gutter-drop|vinyl-gutter-end)", "gutterAccessory", "Amerimax", None, {}),
 (r"amerimax-.*downspout", "downspout", "Amerimax", "Vinyl downspout", {"colors": ["White"]}),
 (r"amerimax-", "gutter", "Amerimax", "Vinyl gutter", {"colors": ["White"]}),
 (r"black-jack-.*roof-cement", "roofCement", "Black Jack", "All-Weather Roof Cement", {}),
 (r"cobra", "ridgeVent", "Cobra", "Snow Country ridge vent", {}),
 (r"commodity-attic-soffit-venting|soffit-vent|under-eave-vent", "soffitVent", None, None, {}),
 (r"gable-vents", "gableVent", None, "Gable vents", {}),
 (r"roof-attic-vent", "boxVent", None, "Roof and attic vents", {}),
 (r"commodity-roof-vents", "ventCap", None, "Roof vent caps (fans, hoods, dryers)", {}),
 (r"roof-jacks", "pipeBoot", None, "Roof jacks", {}),
 (r"oatey", "pipeBoot", "Oatey", "No-Calk roof flashing", {}),
 (r"grip-rite-1-1-4-coil", "coilNail", "Grip-Rite", "Coil roofing nail 1-1/4in", {}),
 (r"grip-rite-flashing", "flashingTape", "Grip-Rite", "Flashing tape 6in x 75ft", {}),
 (r"henry-.*(wet-patch)", "roofCement", "Henry", "Wet Patch Roof Cement", {}),
 (r"henry-", "roofCoating", "Henry", "Roof coatings (asphalt, SolarFlex 287, elastomeric)", {}),
 (r"owens-corning-oc-deckdefense", "synthetic", "Owens Corning", "DeckDefense", {}),
 (r"typar-", "flashingTape", "Typar", "Flashing (butyl / flex / tape)", {}),
 (r"huber-.*flashing-tape", "flashingTape", "Huber ZIP System", "ZIP System flashing tape", {}),
 (r"rollex-.*fascia", "fascia", "Rollex", "Steel fascia", {}),
 (r"rollex-.*soffit", "soffit", "Rollex", "System 3 soffit", {}),
 (r"woodtone-realtrim", "fascia", "Woodtone", "RealTrim Plus fascia and trim", {}),
 (r"soffit", "soffit", None, None, {}),
]
COLS = ["Antique Black","Driftwood","Pewter Gray","Weathered Wood","Oakwood","Barkwood","Charcoal","Birchwood","Resawn Shake","Moire Black","Matte Black","Charcoal Gray","Ash Grey","Cocoa Brown","Forest Green","Kodiak Brown","Polar White","Weathered Copper","Brown","White","Black","Dark Bronze"]
def cols_from(text):
    out = []
    for c in COLS:
        if re.search(re.escape(c).replace(r"\ ", "[ -]"), text, re.I) and c not in out: out.append(c)
    return out

def main():
    pages = json.load(open(os.path.join(D, "wbc_pages.json")))["pages"]
    merged = {}
    for p in pages:
        if p["status"] != 200: continue
        tail = p["url"].split("westernbuildingcenter.com/browse/")[1].rstrip("/")
        slug = tail.split("/", 1)[1]
        if SKIP.search(tail): continue
        for rx, kind, brand, line, ex in R:
            if re.search(rx, slug if "/" in tail else tail):
                break
        else:
            print("UNMATCHED", tail); continue
        h1 = p.get("h1") or ""
        title = p.get("title") or ""
        line = line or re.sub(r"\s+", " ", h1)
        colors = list(ex.get("colors", [])) + [c for c in cols_from(slug) if c not in ex.get("colors", [])]
        if brand == "Pabco" and kind == "architectural": colors = [c for c in colors if c not in ("Brown", "White", "Black")]
        gauge = ex.get("gauge")
        m = re.search(r"(\d\d)[ -]?(?:gauge|ga\b)", title + " " + slug, re.I)
        if brand == "Epic Steel" and m: gauge = m.group(1)
        if brand == "Fabral" and m: gauge = m.group(1)
        if brand == "Fabral" and re.search(r"010-galvanized", slug): gauge = "0.010 in"
        if re.search(r"-24-ga", slug) and brand == "Fabral": gauge = "24"
        key = (kind, brand, line, ex.get("profile"), gauge if brand == "Epic Steel" else None)
        r = merged.get(key)
        if not r:
            r = merged[key] = {"kind": kind, "name": f"{brand+' ' if brand and not line.startswith(brand) else ''}{line}", "brand": brand, "line": line,
                "colors": [], "profile": ex.get("profile"), "gauge": gauge, "finish": ex.get("finish"), "unit": None, "price": None, "priceNote": Q,
                "availability": None, "url": p["url"], "specUrl": None, "source": "supplier-page", "fetched_at": p["fetched_at"],
                "carriedBy": WBC, "size": None, "notes": "Product/guide page on westernbuildingcenter.com; no price shown. WBC says ask your local store for availability.", "pages": []}
        for c in colors:
            if c not in r["colors"]: r["colors"].append(c)
        if gauge and r["gauge"] is None: r["gauge"] = gauge
        r["pages"].append(p["url"])
        if re.search(r"soffit|fascia", kind) is None and False: pass
        mm = re.search(r"(\d+)[- ]gal", slug)
        if mm and kind in ("roofCement", "roofCoating"): r["size"] = (r["size"] + "; " if r["size"] else "") + mm.group(1) + " gal"
    rows = []
    for i, r in enumerate(merged.values()):
        r["key"] = f"wbc-{i:03d}-" + re.sub(r"[^a-z0-9]+", "-", (r["name"] + (r["gauge"] or "")).lower()).strip("-")[:50]
        rows.append(r)
    notes = {s: "Western Building Center publishes roofing product/guide pages (brand, line, profile, gauge, colour in the title) but no prices, SKUs or stock; prices are via quote or a B2B account (My Account / Request a Quote). Store-by-store availability is not published, so every WBC store is listed as a carrier of the chain's pages." for s in WBC}
    json.dump({"group": "wbc", "rows": rows, "notes": notes, "pages": [p["url"] for p in pages]}, open(os.path.join(D, "rows_wbc.json"), "w"), indent=1)
    import collections
    print(len(rows), collections.Counter(r["kind"] for r in rows))
if __name__ == "__main__": main()
