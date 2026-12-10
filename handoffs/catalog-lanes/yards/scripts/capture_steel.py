#!/usr/bin/env python3
"""Lane L4 capture: metal-roofing makers Epic Steel (Missoula), Glacier Steel (Kalispell), Protech Steel (Helena).
Re-runnable: uses scripts/fetch.py (robots.txt, per-host delay, gzip cache under raw/). Writes data/rows_steel.json.
No prices are published by any of the three sites -> price null, priceNote 'Quote: price from the store'."""
import sys, os, re, json, gzip, hashlib, datetime, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fetch as F
from view import text

OUT = os.path.join(HERE, "..", "data", "rows_steel.json")
QUOTE = "Quote: price from the store"
PAGES, ROWS, FETCHED = [], [], {}
KEYS = set()


def get(url, cache=True):
    """Fetch (cached) and remember the real fetch time (cache file mtime)."""
    s, b = F.fetch(url, cache=cache)
    u = urllib.parse.urlparse(url)
    p = os.path.join(F.RAW, f"{u.netloc}_{hashlib.sha1(url.encode()).hexdigest()[:16]}.html.gz")
    ts = os.path.getmtime(p) if os.path.exists(p) else datetime.datetime.now().timestamp()
    FETCHED[url] = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if s != 200:
        raise SystemExit(f"STOP: {url} -> HTTP {s} (no bot-wall workaround)")
    if url not in PAGES:
        PAGES.append(url)
    return b


def slug(s):
    s = s.lower().replace("′", "").replace("″", "in").replace("&", "and").replace("½", "half")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def add(sup, kind, name, url, page_for_time=None, brand=None, line=None, colors=None, profile=None, gauge=None,
        finish=None, unit=None, specUrl=None, size=None, notes=None, availability=None, keypart=None):
    k = f"{sup.split('-')[0]}-{slug(keypart or name)}"
    base, n = k, 2
    while k in KEYS:
        k = f"{base}-{n}"; n += 1
    KEYS.add(k)
    r = {"key": k, "carriedBy": [sup], "kind": kind, "name": name, "brand": brand, "line": line,
         "colors": colors or [], "profile": profile, "gauge": gauge, "finish": finish, "unit": unit,
         "price": None, "priceNote": QUOTE, "availability": availability, "url": url, "specUrl": specUrl,
         "source": "supplier-page+manufacturer-spec" if specUrl else "supplier-page",
         "fetched_at": FETCHED.get(page_for_time or url)}
    if size: r["size"] = size
    if notes: r["notes"] = notes
    r["colors"] = list(dict.fromkeys(r["colors"]))
    ROWS.append(r)


# ------------------------------------------------------------------ EPIC STEEL
EP = "epic-steel"
EPB = "https://epicsteelcorp.com"

# chart profile label -> canonical profile name
CHART_PROFILE = {
    "3′ Tuf Rib": "3′ Tuf Rib", "7/8″ Corrugated": "7/8″ Corrugated", "7.2″ Box Rib": "7.2″ Box Rib",
    "PBR (Special Order Panel)": "PBR", "3′ Delta Rib (Special Order)": "3′ Delta Rib",
    "2′ Delta Rib (Special Order)": "2′ Delta Rib", "2.5″ Corrugated (Special Order)": "2.5″ Corrugated",
    "1″ Nail Strip": "1″ Nail Strip", "1.5″ Nail Strip": "1.5″ Nail Strip", "1.5″ Snap Lock": "1.5″ Snap Lock",
    "1 3/4″ Snap Lock": "1.75″ Snap Lock", "1″ Mechanical Lock": "1″ Mechanical Lock",
    "1.5″ Mechanical Lock": "1.5″ Mechanical Lock", "2″ Mechanical Lock": "2″ Mechanical Lock",
    "Board & Batten": "Board & Batten", "Snap Batten": "Snap Batten", "Flush Wall": "Flush Wall", "Soffit": "Soffit"}


def epic_colors():
    """Parse the online colour chart: {(profile, gauge): {color: mill}} plus per-block flags."""
    L = [l.strip() for l in text(get(f"{EPB}/color-options/")).split("\n") if l.strip()]
    sec, i, cmap = None, 0, {}
    while i < len(L):
        m = re.match(r"(\d\d) GAUGE COLORS – (\w+)", L[i])
        if m: sec = m.groups()
        if L[i] == "MORE INFO":
            name = L[i + 1]
            j, blk = i + 4, []
            while L[j] != "Close":
                blk.append(L[j]); j += 1
            blob = " ".join([L[i + 3]] + blk)
            gm = re.search(r"(\d\d) Gauge", blob)
            gauge = gm.group(1) if gm else sec[0]
            mm = re.search(r"\((United Steel|CMG|Sheffield|Cascadia)\)", blob)
            mill = mm.group(1) if mm else None
            if not mill and "Cascadia" in blob: mill = "Cascadia"
            clean = re.sub(r"\s*\((Weathered Color|Textured|Weathering Steel)\)|\s*22 Ga\. Only|®", "", name).strip()
            clean = re.sub(r"\s+", " ", clean)
            profs = [p for p in blk if p in CHART_PROFILE]
            has22 = any(re.search(r"Available in 22 [Gg]a", p) for p in blk)
            for p in profs:
                cmap.setdefault((CHART_PROFILE[p], gauge), {})[clean] = (mill, sec[1])
                if has22 and gauge == "24":
                    cmap.setdefault((CHART_PROFILE[p], "22"), {})[clean] = (mill, sec[1])
            i = j
        i += 1
    return cmap


def epic_tiles(t):
    """Product tiles on /products/: list of dicts(title, url, fields-text)."""
    a = t.find("Exposed Fasteners"); b = t.find("Choose Your Panel Profile")
    seg = t[a:b]
    out = []
    for chunk in seg.split("Learn More")[:-1]:
        m = re.findall(r"\[\[([^\]]+)\]\]", chunk)
        if not m: continue
        body = re.sub(r"\[\[[^\]]+\]\]", "", chunk)
        lines = [l.strip() for l in body.split("\n") if l.strip()]
        out.append({"url": m[0], "lines": lines})
    return out


def pairs(lines):
    d, cur = {}, None
    for l in lines:
        m = re.match(r"(Rib Height|Coverage|Rib Spacing|Available Gauges|Minimum Slope|Height|Available in|Head Style|Point|Washer):\s*(.*)", l)
        if m:
            cur = m.group(1); d[cur] = m.group(2).strip()
        elif cur and cur in ("Available Gauges", "Minimum Slope", "Available in"):
            d[cur] = (d[cur] + " " + l).strip()
    return d


def epic_finish(url):
    t = text(get(url))
    i = t.find("Paint System")
    if i < 0: return None, None
    seg = t[i + len("Paint System"):i + 400]
    cut = re.search(r"\n(Minimum Length|Weight|Warranty|Maximum Length|Available Materials)", seg)
    seg = seg[:cut.start()] if cut else seg
    fin = "; ".join(x.strip() for x in seg.split("\n") if x.strip())
    fin = fin.replace("™", "").replace("®", "").replace("‑", "-")
    w = re.search(r"(?:Paint )?Warranty\n([^\n]+)", t)
    return fin, (w.group(1).strip() if w else None)


def epic():
    pt = text(get(f"{EPB}/products/"))
    PROD = f"{EPB}/products/"
    cmap = epic_colors()
    tiles = {x["url"]: x for x in epic_tiles(pt)}
    # profile tiles: (tile url, [(profile name, kind, gauges)], wall/soffit-only flag)
    spec = [
        ("http://epicsteelcorp.com/3-foot-tuf-rib/", [("3′ Tuf Rib", "panel", ["28", "26"])], "roof+wall"),
        ("http://epicsteelcorp.com/7-8%e2%80%b3-corrugated/", [("7/8″ Corrugated", "corrugated", ["26", "24", "22"])], "roof+wall"),
        ("http://epicsteelcorp.com/7-2%e2%80%b3-box-rib/", [("7.2″ Box Rib", "panel", ["26", "24", "22"])], "roof+wall"),
        ("http://epicsteelcorp.com/pbr-panel-special-order-panel/", [("PBR", "proRib", ["26"])], "roof+wall, special order"),
        ("http://epicsteelcorp.com/3-delta-rib-special-order/", [("3′ Delta Rib", "panel", ["28", "26"])], "roof+wall, special order"),
        ("http://epicsteelcorp.com/2-5-corrugated-special-order-panel/", [("2.5″ Corrugated", "corrugated", ["28"])], "roof+wall, special order"),
        ("http://epicsteelcorp.com/nail-strip/", [("1″ Nail Strip", "standingSeam", ["24", "26"]), ("1.5″ Nail Strip", "standingSeam", ["24", "26"])], "roof+wall"),
        ("http://epicsteelcorp.com/snap-lock/", [("1.5″ Snap Lock", "proSnap", ["24", "26"]), ("1.75″ Snap Lock", "proSnap", ["24", "26"])], "roof+wall"),
        ("http://epicsteelcorp.com/mechanical-lock/", [("1″ Mechanical Lock", "standingSeam", ["22", "24", "26"]), ("1.5″ Mechanical Lock", "standingSeam", ["22", "24", "26"]), ("2″ Mechanical Lock", "standingSeam", ["22", "24", "26"])], "roof+wall"),
        ("http://epicsteelcorp.com/board-and-batten/", [("Board & Batten", "panel", ["24", "26"])], "wall only"),
        ("http://epicsteelcorp.com/flush-wall/", [("Flush Wall", "panel", ["22", "24", "26"])], "wall/soffit only"),
        ("http://epicsteelcorp.com/snap-batten-2/", [("Snap Batten", "panel", ["22", "24", "26"])], "wall only"),
        ("http://epicsteelcorp.com/soffit/", [("Soffit", "soffit", ["24", "26", "28"])], "soffit"),
    ]
    for url, profs, use in spec:
        fin, war = epic_finish(url)
        tile = tiles.get(url)
        d = pairs(tile["lines"]) if tile else {}
        for pname, kind, gauges in profs:
            # per-seam-height specifics from tile (nail strip / snap lock / mech lock list several rib heights)
            bits = []
            if pname == "2′ Delta Rib": pass
            rib = d.get("Rib Height") or d.get("Height")
            if pname == "Soffit": bits.append(f"height {rib}")
            elif rib and len(profs) == 1: bits.append(f"rib height {rib}")
            elif rib: bits.append(f"rib heights offered on this page: {rib}")
            if d.get("Coverage"): bits.append(f"coverage {d['Coverage']}")
            if d.get("Rib Spacing"): bits.append(f"rib spacing {d['Rib Spacing']}")
            if d.get("Minimum Slope"): bits.append(f"min slope {d['Minimum Slope']}")
            if war: bits.append(f"warranty {war}")
            bits.append(use)
            if "Snap Lock" in pname: bits.append("detail page states min slope 3:12 while the tile says 2:12")
            for g in gauges:
                cols = cmap.get((pname, g), {})
                mills = sorted({m for m, _ in cols.values() if m})
                stock = sorted({s for _, s in cols.values()})
                nt = list(bits)
                if cols:
                    nt.append(f"colours from the online colour chart for {pname} at {g} ga ({len(cols)}); mills: {', '.join(mills)}; lead-time class: {'/'.join(x.lower() for x in stock)}")
                else:
                    nt.append(f"no colours listed on the online chart for {pname} at {g} ga")
                if g not in (d.get("Available Gauges", "").replace(" ", "").split(",") if d else []) and d.get("Available Gauges"):
                    nt.append("gauge not in the products-page tile list (taken from the colour chart/detail page)")
                add(EP, kind, f"{pname} {g} ga", url.replace("http://", "https://"), PROD, brand="Epic Steel",
                    line=pname, colors=list(cols), profile=pname, gauge=g, finish=fin, unit="panel",
                    specUrl=f"{EPB}/color-options/", size=None, notes="; ".join(nt),
                    availability="Special order" if "special order" in use else None, keypart=f"{pname}-{g}ga")
    # 2' Delta Rib: on the colour chart and trim list only (no tile / detail page)
    for g in ["28"]:
        cols = cmap.get(("2′ Delta Rib", g), {})
        add(EP, "panel", f"2′ Delta Rib {g} ga", PROD, PROD, brand="Epic Steel", line="2′ Delta Rib", colors=list(cols),
            profile="2′ Delta Rib", gauge=g, unit="panel", specUrl=f"{EPB}/color-options/",
            notes="special order; appears only on the colour chart and the trim list (no product tile); gauge/colours from the chart; paint system not stated",
            availability="Special order", keypart=f"2in-Delta-Rib-{g}ga")
    # standard trim per profile (PDF links; trim pieces are not named on the page)
    for m in re.finditer(r"\[\[(http://epicsteelcorp\.com/wp-content/uploads/[^\]]*Trim[^\]]*\.pdf)\]\]\s*\n([^\n]+) – Standard Trim", pt):
        add(EP, "metalTrim", f"{m.group(2).strip()} – Standard Trim", PROD, PROD, brand="Epic Steel", line="Standard Trim",
            profile=m.group(2).strip(), specUrl=m.group(1),
            notes="trim set sold per panel profile; individual pieces (ridge, eave, rake, valley, J-channel, etc.) are only in the PDF, which was not downloaded; new kind metalTrim covers the set")
    # fasteners, accessories etc. from the products page
    ft = {
        "#10 Woodtite": ("roofScrew", "wood-frame exposed-fastener screw"), "#14 Woodtite Wafer": ("roofScrew", "plywood/OSB screw"),
        "#12 Metal to Metal TEK": ("roofScrew", "self-drilling to steel"), "#12 Woodfast Stitch": ("roofScrew", "stitch screw"),
        "#12 Low-Pro Wood": ("roofScrew", "low-profile wood screw"), "#10 Pancake Head": ("roofScrew", "pancake-head screw"),
        "Rivets": ("roofScrew", "pop rivets, listed with fasteners (no screw)")}
    a = pt.find("Concealed Fasteners"); b = pt.find("Choose Your Panel Profile")
    seg = pt[a:b]
    started = False
    for chunk in seg.split("Learn More")[:-1]:
        if "#10 Woodtite" not in chunk and not started: continue
        started = True
        m = re.findall(r"\[\[([^\]]+)\]\]", chunk)
        body = re.sub(r"\[\[[^\]]+\]\]", "", chunk)
        lines = [l.strip() for l in body.split("\n") if l.strip()]
        if not lines: continue
        title = lines[0]; rest = " | ".join(lines[1:])
        link = m[0] if m else None
        sp = link if (link and link.lower().endswith(".pdf")) else None
        name = title
        if title in ft:
            kind, d = ft[title]
            add(EP, kind, name, PROD, PROD, brand=None, line="Fasteners", specUrl=sp, unit="each",
                notes=f"{rest}; {d}; sold as screws (box/bag size not published)")
        else:
            T = {
                "Titanium UDL30": ("synthetic", "underlayment"), "Titanium PSU30": ("iceWater", "ice and water shield"),
                "Geocel 2300": ("roofSealant", None), "Durasil": ("roofSealant", "construction sealant"),
                "S-5 Snow Guard": ("snowGuard", "new kind: snow guards; for standing seam"), "CorGard": ("snowGuard", "new kind: snow guards; for 7/8 corrugated"),
                "Roof Boot": ("pipeBoot", None), "Specialty Roof Boots": ("pipeBoot", None),
                "Emseal": ("closure", "expandable foam seal"), "Snap-Z": ("ridgeVent", "hidden-fastener ridge vent"),
                "Mastix": ("roofSealant", "trimmable joint and end-lap sealing tape"), "Foam Closure Strip": ("closure", "panel-specific foam closure"),
                "LP2": ("closure", "profile-specific vented closure"), "Flex-o-Vent": ("closure", "vented closure"),
                "Versa Vent": ("closure", "non-profile-specific vented closure"),
            }
            if title in T:
                kind, d = T[title]
                add(EP, kind, name, PROD, PROD, line="Accessories", specUrl=sp, unit="each",
                    notes="; ".join(x for x in (rest, d) if x))


# ------------------------------------------------------------------ GLACIER STEEL
GL = "glacier-steel-kalispell"
GB = "https://www.glaciersteel.com"


def glacier():
    for p in ["/", "/products.html", "/products/products.html", "/products/trim-accessories.html",
              "/products/color.html", "/products/cool-roofs.html", "/products/green-roofing.html"]:
        get(GB + p)
    PR = GB + "/products/products.html"
    P2 = GB + "/products.html"
    pt = text(get(PR))
    assert "29 & 28 gauge 3' Tuf-Rib" in pt, "Glacier product list changed"
    cool = "'cool roof' heat-reflective coatings; 17 colours (names only in an image, not published as text); paint system not named"
    for g in ["29", "28"]:
        add(GL, "panel", f"3' Tuf-Rib Panel {g} ga", PR, PR, brand="Glacier Steel", line="Tuf-Rib", profile="3' Tuf-Rib",
            gauge=g, unit="panel", notes=f"coverage/rib height/slope not published; {cool}", keypart=f"tuf-rib-{g}ga")
    for g in ["26", "24"]:
        add(GL, "proSnap", f"Standing Seam Snap-Loc {g} ga", PR, PR, brand="Glacier Steel", line="Standing Seam",
            profile="Snap-Loc standing seam", gauge=g, unit="panel",
            notes=f"12 or 16 inch panel widths; coverage/rib height/slope not published; {cool}", keypart=f"snap-loc-{g}ga")
        add(GL, "standingSeam", f"Standing Seam Mechanical Loc {g} ga", PR, PR, brand="Glacier Steel", line="Standing Seam",
            profile="Mechanical Loc standing seam", gauge=g, unit="panel",
            notes=f"12 or 16 inch panel widths; coverage/rib height/slope not published; {cool}", keypart=f"mech-loc-{g}ga")
    for fin in ["Color finishes", "Cor-Ten rusted steel", "Cold-rolled", "Bonderized"]:
        add(GL, "corrugated", f"2 1/2\" Corrugated Panel – {fin}", PR, PR, brand="Glacier Steel", line="Corrugated",
            profile="2 1/2\" Corrugated", finish=fin, unit="panel",
            notes="gauge not stated; one row per finish listed on the page" + ("; " + cool if fin == "Color finishes" else ""),
            keypart=f"corrugated-{fin}")
    add(GL, "panel", "16 ounce Copper panels", PR, PR, brand="Glacier Steel", line="Copper", finish="16 oz copper", unit="panel",
        notes="profile/gauge not stated (listed as 'primary steel and copper products')", keypart="copper-16oz")
    for v in ["Vented", "Non-Vented"]:
        add(GL, "soffit", f"{v} Soffit", PR, PR, brand="Glacier Steel", line="Soffit", unit="panel",
            notes="new kind soffit (no existing studio kind); gauge/profile not published", keypart=f"soffit-{v}")
    add(GL, "metalTrim", "Wood Grain Fascia", PR, PR, brand="Glacier Steel", line="Fascia",
        notes="listed in product list only; no sizes or colours published", keypart="wood-grain-fascia")
    tr = GB + "/products/trim-accessories.html"
    npdf = len(set(re.findall(r"/trim/pdf/(\d{3})\.pdf", get(tr))))
    add(GL, "metalTrim", "Trim & Accessories (full line)", tr, tr, brand="Glacier Steel", line="Trim",
        specUrl=GB + "/trim/pdf/trim_master_2016.pdf",
        notes=f"{npdf} trim drawings linked as PDFs (/trim/pdf/001.pdf ...), pieces are unnamed images, so ridge/eave/rake/valley rows cannot be split out; trim_master_2016.pdf holds the full line; PDFs not downloaded; new kind metalTrim",
        keypart="trim-accessories")
    for n in ["Metro Tile", "Metro Shake", "Metro Shingle", "Metro Roman Tile"]:
        add(GL, "stoneCoated", n, P2, P2 if P2 in FETCHED else PR, brand="Metro", line="Metro stone-coated steel", profile=n,
            unit="panel", notes="stone-coated steel roofing; only the four profiles are named (text referenced from smartroofs.com); gauge/colours not published", keypart=n)


# ------------------------------------------------------------------ PROTECH STEEL
PT = "protech-steel-helena"
PB = "https://protechsteel.com"


def lst(t, start_after="Panel Data"):
    """First colour list after 'TREDNING COLORS' on a panel page: (heading, [names])."""
    i = t.find("TREDNING COLORS")
    if i < 0: return None, []
    seg = t[i + len("TREDNING COLORS"):].lstrip("\n").split("\n")
    head, out = None, []
    for l in seg:
        l = l.strip()
        if not l: continue
        if re.search(r"Color Options$", l, re.I) and not out and head is None:
            head = l; continue
        if l.startswith("[[") or l in ("See More", "↓") or "sEE" in l or "TREDNING" in l or l.lower().startswith("view more"):
            break
        out.append(l)
    return head, out


def jac(a, b):
    a, b = set(a), set(b)
    return len(a & b) / max(1, len(a | b))


def protech():
    get("https://www.protechsteel.com/")
    pg = text(get(PB + "/panels/"))
    co = text(get(PB + "/color-options/"))
    # central chart lists
    central = {}
    for g, pat in (("29", r"29GA COLORS \n"), ("26", r"26ga color options \n"), ("24", r"24ga color options \n")):
        m = re.search(pat, co)
        seg = co[m.end():].split("\n")
        out = []
        for l in seg:
            l = l.strip()
            if l.startswith("[[") or l in ("See More", "↓") or "sEE" in l: break
            if l: out.append(l)
        central[g] = out
    prem = []
    m = re.search(r"Prints & Premium Finishes\n", co)
    for l in co[m.end():].split("\n"):
        l = l.strip()
        if l.startswith("[[") or "sEE" in l: break
        if l: prem.append(l)
    crinkle = []
    m = re.search(r"29GA CRINKLE FINISHES \n", co)
    for l in co[m.end():].split("\n"):
        l = l.strip()
        if l.startswith("[[") or "sEE" in l: break
        if l: crinkle.append(l)
    get(PB + "/trim_options"); get(PB + "/tru-steel-hd-prints/")
    cor = PB + "/color-options/"
    # (path, name, kind, profile, gauges, listgauge override, use, specs)
    spec = [
        ("TUFF_RIB", "3′ Tuff Rib", "panel", "3′ Tuff Rib", ["29", "26"], "roof+wall", "3 ft panel; 3/4 in ribs at 9 in o.c.; 2 ft span; UL 580 Class 90; UL 2218 Class 4; exposed fastener"),
        ("rugged_rib", "3′ Rugged Rib", "panel", "3′ Rugged Rib", ["29"], "roof+wall", "3 ft panel; 3/4 in ribs at 12 in o.c. with striations; exposed fastener; page says 'multiple gauges' but names only 29 ga"),
        ("pbr", "3′ PBR Panel", "proRib", "3′ PBR", ["26", "24"], "roof+wall", "3 ft panel; UL 580 Class 90; UL 2218 Class 4"),
        ("nail_strip", "1″ Nail Strip", "standingSeam", "1″ Nail Strip", ["26", "24"], "roof+wall", "16 in width; 1 in rib; integrated nail flange (hidden fastener); optional striations; UL 580 Class 90; UL 2218 Class 4"),
        ("1-75_snap_lock", "1.75″ Snap Lock", "proSnap", "1.75″ Snap Lock", ["26", "24"], "roof+wall", "striated or smooth; clip-mounted; UL 580 Class 90; site-rolled long runs possible"),
        ("1-5_mech_lock", "1.5″ Mechanical Lock", "standingSeam", "1.5″ Mechanical Lock", ["24", "26"], "roof+wall", "16 in width; mechanically seamed; UL 580 Class 90"),
        ("2-mechanical-lock", "2″ Mechanical Lock", "standingSeam", "2″ Mechanical Lock", ["24", "26"], "roof+wall", "16 in width; mechanically seamed; UL 580 Class 90; 210A structural 24 ga system"),
        ("875_corrugated", "7/8″ Corrugated", "corrugated", "7/8″ Corrugated", ["26", "24"], "roof+wall", "corrugation 2.675 in by 7/8 in"),
        ("25_corrugated", "1/4″ Corrugated (siding)", "corrugated", "1/4″ Corrugated", ["28", "24"], "siding", "2 ft wide; 1/4 in ribs at 1-1/4 in o.c.; exposed fastener; siding panel"),
        ("1-2-corrugated", "1/2″ Corrugated (wall only)", "corrugated", "1/2″ Corrugated", ["28", "24"], "wall only", "2 ft wide; ribs at 1-1/2 in o.c.; exposed fastener; wall-only panel"),
        ("lo-pro", "1/4″ Lo-Pro Panel (siding)", "panel", "1/4″ Lo-Pro", ["29"], "wall/liner", "3 ft wide; 1/4 in ribs at 4 in o.c.; exposed fastener; wall and liner"),
        ("board-batten", "10″ Board & Batten", "panel", "10″ Board & Batten", ["26"], "siding", "10 in coverage; 3/4 in x 2 in batten; integrated nail flange; with or without striations; siding"),
        ("dutch-lap", "5″ Dutch Lap Siding", "panel", "5″ Dutch Lap", ["26"], "siding", "10 in coverage; 1/2 in depth; integrated nail flange; siding"),
        ("5in-double", "Double 5″ Lap Siding", "panel", "Double 5″ Lap", ["26"], "siding", "10 in coverage; 1/2 in depth; integrated nail flange; siding"),
    ]
    for path, name, kind, prof, gauges, use, specs in spec:
        url = f"{PB}/{path}/"
        t = text(get(url))
        head, plist = lst(t)
        pdfs = []
        for m in re.finditer(r"\[\[(https://protechsteel\.com/wp-content/uploads/[^\]]*\.pdf)\]\]", t):
            if m.group(1) not in pdfs: pdfs.append(m.group(1))
        ds = next((p for p in pdfs if re.search(r"data-sheet|Data-Sheet|Gnereal|Page|Panel-Page|Dutch-Panel", p, re.I) and "Install" not in p), pdfs[0] if pdfs else None)
        # which gauge the page's own list belongs to
        hg = re.match(r"(\d\d)", head or "")
        if hg: lg = hg.group(1)
        else:
            best = max(gauges, key=lambda g: jac(plist, central.get(g, [])))
            lg = best if jac(plist, central.get(best, [])) > 0.5 else gauges[0]
        for g in gauges:
            if g == lg and plist:
                cols, src = plist, "colour list printed on the profile page"
            else:
                cols, src = central.get(g, []), f"site-wide {g} ga colour chart (profile-level availability for this gauge not stated on the profile page)"
            nt = [specs, use, src,
                  "paint system not named (page says finish warranty options 40-year to Lifetime Limited)"]
            if prof == "3′ Rugged Rib" and False: pass
            add(PT, kind, f"{name} {g} ga", url, url, brand="Protech Steel", line=name, colors=cols, profile=prof,
                gauge=g, unit="panel", specUrl=ds, notes="; ".join(nt), keypart=f"{prof}-{g}ga")
    # profiles listed on the panel list without their own page
    for nm, kind, nt in [("7.2″ Panel", "panel", "listed in the panel list; no profile page, gauge and colours not stated"),
                         ("Trap T Panel", "panel", "listed in the navigation only; no profile page, gauge and colours not stated"),
                         ("1″ Flush Soffit Panel", "soffit", "listed in the panel list; no profile page; new kind soffit"),
                         ("V-Soffit", "soffit", "listed in the panel list; no profile page; new kind soffit")]:
        add(PT, kind, nm, PB + "/panels/", PB + "/panels/", brand="Protech Steel", line=nm, profile=nm, unit="panel",
            specUrl=PB + "/wp-content/uploads/2026/04/Protech-Steel-Panel-Guide.pdf", notes=nt,
            keypart=nm)
    # prints / premium finishes
    tt = text(get(PB + "/tru-steel-hd-prints/"))
    tru = []
    for l in tt[tt.find("TREDNING COLORS") + 15:].split("\n")[1:]:
        l = l.strip()
        if not l: continue
        if l.startswith("See More") or l.startswith("[["): break
        tru.append(l.title() if l.isupper() else l)
    add(PT, "panel", "Tru-Steel HD digitally printed steel (woodgrain, stone)", PB + "/tru-steel-hd-prints/", PB + "/tru-steel-hd-prints/",
        brand="Steel Dynamics (Tru-Steel HD)", line="Tru-Steel HD", finish="Tru-Steel HD digital print", unit="coil/panel",
        colors=tru,
        specUrl=PB + "/wp-content/uploads/2026/08/TRU-STEEL_HD_PROTECH_STEEL.pdf",
        notes="printed finish; 20-year finish warranty for vertical siding; profile/gauge not tied on the page; colour list is the page's trending subset", keypart="tru-steel-hd")
    add(PT, "metalTrim", "Trim (Trim Visualizer)", PB + "/trim_options", PB + "/trim_options", brand="Protech Steel", line="Trim",
        notes="trim page is a script-driven visualizer with no text content; trim piece names/sizes not published in HTML; new kind metalTrim", keypart="trim")
    return {"premium": prem, "crinkle29": crinkle, "central": central}


def main():
    epic()
    glacier()
    extra = protech()
    notes = {
        EP: "No prices anywhere (quote only, call 406-542-1711). Colours/gauges come from the online colour chart /color-options/ (profile x gauge availability, mills United Steel/CMG/Sheffield/Cascadia, stock vs special-order lead times); one row per profile x gauge with the colour list (the chart ties colours to profile+gauge, so no per-colour rows). Paint system and warranty from each profile detail page (Tuf Rib / PBR / Delta Rib / 2.5 corrugated: Ceranamel Xt-40S SMP; corrugated/box rib: Kynar 500/Hylar 5000, Durapon70 PVDF, Ultra Clad; standing seam: Durapon70 PVDF, Kynar500, PPG SMP). Tools (saw blade, snips, hemming/hand seaming tools) are listed but are not roofing materials and were not captured. Standard trim is only a PDF per profile (not downloaded); individual trim pieces and fastener pack sizes are not published. 2' Delta Rib and 3' Delta Rib gauge lists differ between tile and detail page. Colour chart PDFs (light/heavy gauge) are links only. robots.txt Crawl-delay 10 honoured.",
        GL: "No prices (Request Info form only, not used). Product list is one short text list (/products/products.html) with gauges and widths; no coverage, rib height, min slope or paint-system names. Colours: 17 'cool roof' colours shown only as an image (/images/color-chips.png, robots-disallowed path, not fetched), so colour names are not published as text. Corrugated gauge not stated. Trim is 44 PDF drawings plus trim_master_2016.pdf, unnamed on the page (PDFs not downloaded). No fasteners, sealants, closures, underlayment or snow guards listed. /images/ /media/ /components/ not fetched.",
        PT: "REQUEST A QUOTE only; no prices. Profile pages give gauges in FAQ/lead text and a colour list (some pages tie it to a gauge, e.g. '29g Color Options', '24g Color Options'); /color-options/ has the 29/26/24 ga standard lists, 29 ga crinkle finishes, and prints and premium finishes. Rule used: one row per profile x gauge; colours = the profile page's own list for the gauge it names (or best match), other gauges get the site-wide chart list for that gauge (profile-level restriction not stated). Paint system not named (finish warranty 40-year to Lifetime Limited). Panel Guide PDF, general data sheets and colour guide PDFs hold coverage/dimensions but were not downloaded; linked as specUrl. 7.2 Panel, Trap T, Flush Soffit and V-Soffit have no profile page. Trim Visualizer page is empty text (script-driven). No fasteners, sealants, underlayment or snow guards listed. Prints & premium finishes (site-wide, not tied to profile/gauge): " + ", ".join(extra["premium"]) + ". 29 ga crinkle finishes: " + ", ".join(extra["crinkle29"]) + ".",
        "new-kinds": "snowGuard (Epic S-5, CorGard) and soffit (Epic, Glacier, Protech) are new kinds proposed here; metalTrim and roofScrew/pipeBoot/ridgeVent/closure/roofSealant per SPEC. Kind mapping: PBR -> proRib; Tuf/Delta/Box Rib/R-type -> panel; snap lock -> proSnap; nail strip & mechanical lock -> standingSeam; wall-only siding panels (board & batten, lap, Lo-Pro, flush wall, snap batten) -> panel with a wall-only note.",
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"group": "steel", "rows": ROWS, "notes": notes, "pages": PAGES}, open(OUT, "w"), indent=1, ensure_ascii=False)
    from collections import Counter
    print(len(ROWS), "rows")
    print(Counter(r["carriedBy"][0] for r in ROWS))
    print(Counter((r["carriedBy"][0], r["kind"]) for r in ROWS))


if __name__ == "__main__":
    main()
