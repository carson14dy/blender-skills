#!/usr/bin/env python3
"""Step 1 for Western Building Center: fetch every roofing / roof-exterior product page listed in the site's own
sitemap (sitemap-0.xml, named in robots.txt) and keep a small extract per page (no raw HTML kept)."""
import json, os, re, sys, html, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch import fetch
BASE = "https://www.westernbuildingcenter.com"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "wbc_pages.json")
KW = re.compile(r"gutter|downspout|flashing|ridge-vent|soffit|fascia|vent|underlay|drip-edge|roof-cement|roof-coat|roofing-nail|roof-jack|snow-country|sealant-.*roof|elastomeric-roof|flex-trim|deckdefense|oakridge|butyl|ice-and-water", re.I)
DENY = re.compile(r"dryer|faucet|culligan|moen|liquid-nails|carlon|feit|southwire|usg-|exacor|lynden|master-lock|stag-|louisiana|trex|citypost|century-fascia|iron-woods|rain-?bird|raindrip|ncp-|stretch-back|hardieplank|woodgrain-soffit-enhancers|andersen|^$|ge-|sika|titebond|flex-seal|j-b-weld|kampel|cabot|velux|area-wells-boman|vanair|nail-on|ducting|tools/", re.I)

def urls():
    s, c = fetch(BASE + "/sitemap-0.xml")
    locs = re.findall(r"<loc>([^<]+)</loc>", c)
    out = []
    for l in locs:
        if "/browse/roofing/" in l and not l.rstrip("/").endswith("/browse/roofing") and "/page/" not in l:
            out.append(l)
        elif "/browse/" in l and "/browse/roofing/" not in l:
            tail = l.split("/browse/")[1]
            if KW.search(tail) and not DENY.search(tail):
                out.append(l)
    return sorted(set(out))

def clean(t): return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()

def extract(b):
    d = {}
    m = re.search(r"<title>(.*?)</title>", b, re.S); d["title"] = clean(m.group(1)) if m else None
    m = re.search(r"<h1[^>]*>(.*?)</h1>", b, re.S); d["h1"] = clean(m.group(1)) if m else None
    m = re.search(r'<meta name="description" content="([^"]*)"', b); d["description"] = html.unescape(m.group(1)) if m else None
    m = re.search(r'Request a Quote\s*</a>.*?(Guide|Product|Product Line)\s*<', b, re.S)
    crumbs = re.findall(r'<nav[^>]*aria-label="[Bb]readcrumb"[^>]*>(.*?)</nav>', b, re.S)
    d["crumbs"] = [clean(x) for x in re.findall(r"<(?:a|span)[^>]*>([^<]+)</(?:a|span)>", crumbs[0])] if crumbs else []
    d["has_price"] = bool(re.search(r"\$\s?\d{1,4}(?:\.\d\d)?", re.sub(r"(?is)<script.*?</script>", "", b).split("</header>")[-1][:60000])) 
    return d

if __name__ == "__main__":
    us = urls(); print(len(us), "urls")
    res = {}
    if os.path.exists(OUT): res = {r["url"]: r for r in json.load(open(OUT))["pages"]}
    for i, u in enumerate(us):
        if u in res: continue
        st, b = fetch(u, cache=False)
        r = {"url": u, "status": st, "fetched_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")}
        if st == 200: r.update(extract(b))
        res[u] = r
        if i % 20 == 0:
            json.dump({"pages": list(res.values())}, open(OUT, "w"), indent=1); print(i, u, st, flush=True)
    json.dump({"pages": list(res.values())}, open(OUT, "w"), indent=1)
    print("done", len(res))
