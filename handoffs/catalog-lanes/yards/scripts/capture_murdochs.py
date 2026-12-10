#!/usr/bin/env python3
"""Capture roof / roof-exterior products with public prices from murdochs.com (polite fetcher, one request at a time).
Discovery: catalog-sitemap.xml (product URLs by category path) -> candidate filter -> product page (JSON-LD offer).
Writes ../data/rows_murdochs.json (SPEC.md format, group "murdochs"). Re-runnable; set MURD_CACHE_PAGES=1 to
reuse nothing (bulk pages are never cached; only category pages are)."""
import html, json, os, re, sys, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch import fetch

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "rows_murdochs.json")
BASE = "https://www.murdochs.com"
STORES = ["murdochs-anaconda", "murdochs-butte", "murdochs-hamilton", "murdochs-helena",
          "murdochs-kalispell", "murdochs-missoula", "murdochs-polson"]
# category paths (under /products/) whose products are scanned: slug filter, or title/description filter for the small ones
SCAN_ALL = ["tools-hardware/painting/caulk-sealants", "tools-hardware/painting/adhesives-glue", "tools-hardware/painting/tape",
            "tools-hardware/hardware/metal-stock/sheet-metal", "tools-hardware/painting/paint-coatings"]
SLUG_RE = re.compile(r"(?<![a-z])roof|gutter|downspout|shingle|flashing|underlayment|drip-edge|ice-and-water|ridge-vent|tar-paper|soffit|de-icing|cap-nail|plastic-cap", re.I)
SLUG_BAD = re.compile(r"nailer|blower|pressure-washer|rv-|camco|rake|shovel|brush|lute|asphalt-tar|abrasive|sweater|boot|glove", re.I)
TEXT_RE = re.compile(r"\b(roof|roofing|flashing|gutter|downspout|shingle|metal roof)\b", re.I)
# manual rejects after reading title/description (page mentions roof only in passing / not a roof material)
EXCLUDE = set()
CHECK_CATS = ["tools-hardware/", "tools-hardware/hardware/", "tools-hardware/hardware/fasteners/", "tools-hardware/hardware/metal-stock/",
              "tools-hardware/hardware/metal-stock/sheet-metal/", "tools-hardware/painting/", "tools-hardware/painting/caulk-sealants/",
              "tools-hardware/painting/adhesives-glue/", "tools-hardware/painting/tape/", "tools-hardware/painting/paint-coatings/"]

def now(): return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def ld(b):
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', b, re.S):
        raw = re.sub(r'\}\]\s*("aggregateRating")', r'}],\n\1', m.group(1))  # site omits a comma here
        try:
            d = json.loads(raw)
        except Exception:
            continue
        if isinstance(d, dict) and d.get("@type") == "Product": return d
    return None

def kind_for(name, url):
    n = (name + " " + url).lower()
    if "de-icing" in n: return "roofDeIce"
    if "coil" in n and "nail" in n: return "coilNail"
    if "screw" in n: return "roofScrew"
    if "nail" in n or "staple" in n: return "roofNail"
    if "flashing" in n and "tape" in n: return "flashingTape"
    if "step flash" in n: return "stepFlashing"
    if "flashing" in n: return "flashingRoll"
    if "drip" in n and "edge" in n: return "dripEdge"
    if "downspout" in n: return "downspout"
    if "gutter" in n and "guard" in n: return "gutterGuard"
    if "gutter" in n: return "gutterAccessory"
    if "cement" in n: return "roofCement"
    if re.search(r"sheet metal$|sheet-metal/[a-z0-9-]*sheet|aluminum sheet|steel sheet|plain sheet metal|sheet metal -", n) and "screw" not in n: return "flashingRoll"
    if re.search(r"roof-leak|calking|caulk", n): return "roofSealant"
    if "coating" in n or "paint" in n: return "roofCoating"
    return "roofSealant"

def main():
    pages, notes, rows, seen = [], {}, [], set()
    s, sm = fetch(BASE + "/catalog-sitemap.xml", cache=False, maxbytes=40_000_000)
    if s != 200: sys.exit(f"sitemap status {s}")
    urls = re.findall(r"<loc>([^<]+)", sm)
    prod = [u for u in urls if u.count("/") >= 8 and "/products/" in u]
    def under(u, cat): return u.startswith(f"{BASE}/products/{cat}/") and u.count("/") == (f"/products/{cat}/".count("/") + 2)
    cand = []
    for u in prod:
        path = u.split("/products/")[1]
        if path.startswith(("clothing", "pets", "toys", "miscellaneous", "home-goods", "sporting", "auto-towing", "farm-ranch")): continue
        if SLUG_RE.search(path) and not SLUG_BAD.search(re.sub(r"water-?proof|weather-?proof", "", path)): cand.append((u, "slug"))
        elif any(path.startswith(c + "/") for c in SCAN_ALL): cand.append((u, "scan"))
        elif re.match(r"tools-hardware/hardware/fasteners/(screws|nails|staples|collated-fasteners)/", path) and re.search(r"metal|self-(drill|pierc)|galvaniz|coil|cap", path): cand.append((u, "scan"))
    # category pages: visit once (cached) and record the sitemap product count
    cats = {}
    for c in CHECK_CATS:
        n = sum(1 for u in prod if u.startswith(f"{BASE}/products/{c}"))
        st, _ = fetch(f"{BASE}/products/{c}", cache=False)
        pages.append({"url": f"{BASE}/products/{c}", "status": st, "products_in_sitemap": n})
    print(len(cand), "candidates", file=sys.stderr)
    for i, (u, why) in enumerate(cand):
        if u in seen: continue
        seen.add(u)
        st, b = fetch(u, cache=False)
        if st in (403, 429):
            sys.exit(f"STOP: {st} from murdochs.com at {u}")
        if st != 200: notes.setdefault("murdochs-all", ""); continue
        ts = now(); d = ld(b)
        if not d: continue
        name = html.unescape(d.get("name", "")); desc = html.unescape(d.get("description", "") or "")
        if why == "scan" and not TEXT_RE.search(name + " " + desc + " " + u): continue
        if u in EXCLUDE: continue
        # generic mentions only (page says "roofing" in a list of materials, or not a roof material): drop
        if re.search(r"hex-washer-sheet-metal|pan-sheet-metal|preservative|knee-pads", u): continue
        offers = d.get("offers") or []
        if isinstance(offers, dict): offers = [offers]
        brand = d.get("brand"); brand = brand.get("name") if isinstance(brand, dict) else brand
        for o in offers:
            try: price = round(float(o.get("price")), 2)
            except Exception: price = None
            sz = html.unescape(o.get("description") or "")
            sz = re.sub(r"^Size:\s*", "", sz).strip() or None
            av = (o.get("availability") or "").rsplit("/", 1)[-1] or None
            sku = o.get("sku") or o.get("name")
            k = kind_for(name, u)
            rows.append({
                "key": f"murd-{sku}", "carriedBy": STORES, "kind": k, "name": name, "brand": brand, "line": None, "colors": [],
                "profile": None, "gauge": None, "finish": None, "unit": "each", "price": price,
                "priceNote": "online price; same price for all 7 stores (store picker changes pickup stock only)" if price is not None else "Quote: price from the store",
                "availability": {"InStock": "In stock online (JSON-LD)", "OutOfStock": "Out of stock online (JSON-LD)"}.get(av, av),
                "url": u, "specUrl": None, "source": "supplier-page", "fetched_at": ts, "size": sz,
                "notes": ((("flat sheet stock; page says it suits flashing/gutter repair (not a roof-specific profile). " if k == "flashingRoll" else "") + (("mpn " + str(d.get("mpn"))) if d.get("mpn") else "")) or None), "sku": sku,
            })
        print(i, name, file=sys.stderr)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    notes.update({
        "murdochs-all": "Was-price, 'Ship or pick up' / 'In-Store Only' text and per-store stock are rendered by JavaScript (not in the page HTML or JSON-LD), so they are not captured; availability is the JSON-LD InStock flag. Murdoch's is a farm/hardware store: no shingles, underlayment, felt, ice & water, roll roofing, ridge/valley/drip edge, step flashing, pipe boots, roof vents, gutters or downspouts are listed in its catalog sitemap.",
    })
    json.dump({"group": "murdochs", "rows": rows, "notes": notes, "pages": pages}, open(OUT, "w"), indent=1)
    print(len(rows), "rows", file=sys.stderr)

if __name__ == "__main__": main()
