#!/usr/bin/env python3
"""Boyce, Badger, Mead (Butte), Bloedorns (Darby), Don's: rows read from each site's public roofing pages
(text quoted in notes). Fetches the pages (cache) so fetched_at and the page text are real; rows are curated
because these sites name brands and lines in prose only."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch import fetch, fetched_at
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
Q = "Quote: price from the store"
def row(key, slug, kind, name, brand, line, url, ev, **kw):
    s, b = fetch(url)
    assert s == 200, url
    assert re.search(ev, b, re.I), (url, ev)          # the evidence phrase must be on the page
    r = dict(key=key, carriedBy=[slug], kind=kind, name=name, brand=brand, line=line, colors=[], profile=None, gauge=None, finish=None,
             unit=None, price=None, priceNote=Q, availability=None, url=url, specUrl=None, source="supplier-page",
             fetched_at=fetched_at(url), size=None, notes="")
    r.update(kw); return r
rows = []
BO = "boyce-lumber"; u = "https://boycelumber.com/building-materials/roofing/"
rows += [row("boyce-metal", BO, "metalUnspecified", "Metal roofing (brands and profiles not named)", None, None, u, r"metal or composite roof", notes="Roofing page says 'top brands in roofing' for 'a metal or composite roof' and names none."),
         row("boyce-composite", BO, "shingleUnspecified", "Composite roofing (brands and lines not named)", None, None, u, r"metal or composite roof", notes="Category only.")]
BA = "badger-building-center-kalispell"
rows += [row("badger-pabco", BA, "shingleUnspecified", "Pabco composition roofing shingles", "Pabco", "Premier products", "https://badgerbuilding.com/composition-roofing", r"Pabco premier", notes="Page: 'full line of Pabco premier products', over 13 colour options, limited lifetime warranty; also accessories. Colour names not listed."),
         row("badger-fabral", BA, "metalUnspecified", "Fabral metal roofing and wall panels", "Fabral", None, "https://badgerbuilding.com/metal-roofing", r"Fabral metal", notes="Page: 40-year warranty, 13 colour options, various dimensions and profiles; profiles and colour names not listed.", ),
         row("badger-metalsales", BA, "metalUnspecified", "Metal Sales (listed as preferred vendor)", "Metal Sales", None, "https://badgerbuilding.com/vendors", r"metalsales\.us\.com", notes="Listed only as a vendor link on the preferred-vendors page; no product detail.")]
ME = "mead-lumber-butte"; u = "https://meadlumber.com/building-materials/roofing/"; ub = "https://meadlumber.com/locations/mead-lumber-of-butte/"
rows += [row("mead-tamko", ME, "shingleUnspecified", "Tamko asphalt shingles", "Tamko", None, ub, r"Tamko, Malarkey, and Owens Corning", notes="Butte page: 'For asphalt roofing we offer Tamko, Malarkey, and Owens Corning.' No lines named."),
         row("mead-malarkey", ME, "shingleUnspecified", "Malarkey asphalt shingles", "Malarkey", None, ub, r"Tamko, Malarkey, and Owens Corning", notes="Same sentence; no lines named."),
         row("mead-oc", ME, "shingleUnspecified", "Owens Corning asphalt shingles", "Owens Corning", None, ub, r"Tamko, Malarkey, and Owens Corning", notes="Same sentence; no lines named."),
         row("mead-metalsales", ME, "metalUnspecified", "Metal Sales metal roofing", "Metal Sales", None, ub, r"We use Metal Sales", notes="Butte page: 'We use Metal Sales for your metal roofing needs.' Profiles not named."),
         row("mead-architectural", ME, "architectural", "Architectural / dimensional asphalt shingles", None, None, u, r"architectural shingles, dimensional shingles", generic=True, notes="Chain roofing page (all Mead stores): architectural, dimensional and 3-tab in a variety of colours."),
         row("mead-3tab", ME, "threeTab", "3-tab asphalt shingles", None, None, u, r"traditional 3-tab", generic=True, notes="Chain roofing page."),
         row("mead-wood", ME, "cedar", "Wood shakes and shingles", None, None, u, r"Wood Shakes", generic=True, notes="Species not stated; mapped to the cedar kind as the closest wood covering."),
         row("mead-underlayment", ME, "underlaymentUnspecified", "Underlayment and ice & water barriers", None, None, u, r"Underlayment and ice", notes="Chain roofing page lists the category only."),
         row("mead-flashvent", ME, "flashingUnspecified", "Flashing and ventilation products", None, None, u, r"Flashing and ventilation", notes="Category only."),
         row("mead-fasteners", ME, "fastenerUnspecified", "Fasteners and trim components", None, None, u, r"Fasteners and trim", notes="Category only.")]
DA = "darby-distribution"; ub = "https://www.bloedorns.com/shop/building-materials/roofing/"
o = ub + "owens-corning"; c = ub + "certainteed-shingles"; m = ub + "malarkey"
rows += [row("bloed-malarkey", DA, "shingleUnspecified", "Malarkey Roofing Products shingles", "Malarkey", None, m, r"Malarkey Roofing Products", notes="Page: shingles with extra adhesive bonds and larger nailing area, lifetime warranty. No lines named. 'Contact for Pricing'; stock varies by location."),
         row("bloed-oc-duration", DA, "architectural", "TruDefinition Duration shingles", "Owens Corning", "TruDefinition Duration", o, r"TruDefinition", notes="Contact for Pricing."),
         row("bloed-oc-oakridge", DA, "architectural", "Oakridge shingles", "Owens Corning", "Oakridge", o, r"Oakridge", notes="Contact for Pricing."),
         row("bloed-oc-wghp", DA, "architectural", "WeatherGuard HP impact-resistant shingles", "Owens Corning", "WeatherGuard HP", o, r"WeatherGuard", notes="Impact-resistant line per the page. Contact for Pricing."),
         row("bloed-oc-system", DA, "underlaymentUnspecified", "Total Protection Roofing System (layers)", "Owens Corning", "Total Protection Roofing System", o, r"Total Protection", notes="Integrated system of layers; components not itemised."),
         row("bloed-ct-landmark", DA, "architectural", "Landmark shingles", "CertainTeed", "Landmark", c, r"Landmark", notes="Contact for Pricing."),
         row("bloed-ct-xt25", DA, "threeTab", "XT 25 three-tab shingles", "CertainTeed", "XT 25", c, r"XT.{0,12}25", notes="Contact for Pricing."),
         row("bloed-ct-northgate", DA, "architectural", "NorthGate SBS-modified shingles", "CertainTeed", "NorthGate", c, r"NorthGate", notes="SBS-modified cold-climate shingle; type not stated, mapped to architectural."),
         row("bloed-metal", DA, "metalUnspecified", "Metal roofing and siding (pole barn / metal building supply)", None, None, "https://www.bloedorns.com/shop/building-materials/pole-barns/pole-barns-and-metal-roofing-and-siding", r"Metal roofing and siding", notes="Page: 'a variety of profiles, colors, and finishes'; none named.")]
DO = "dons-home-center-hamilton"; u = "https://www.donshomecentermt.com/copy-of-paint-stains-2"
rows += [row("dons-pabco", DO, "shingleUnspecified", "Pabco shingles", "Pabco", None, u, r"Pabco", notes="Listed as carried (asterisked brands are stocked)."),
         row("dons-epic", DO, "metalUnspecified", "Epic Steel metal roofing", "Epic Steel", None, u, r"Epic Steel"),
         row("dons-asc", DO, "metalUnspecified", "ASC metal roofing", "ASC", None, u, r"\bASC\b"),
         row("dons-metalsales", DO, "metalUnspecified", "Metal Sales metal roofing", "Metal Sales", None, u, r"Metal Sales"),
         row("dons-triad", DO, "metalUnspecified", "Triad (listed under Metal Roofing)", "Triad", None, u, r"Triad", notes="Product type not stated."),
         row("dons-oc", DO, "shingleUnspecified", "Owens Corning shingles (special order)", "Owens Corning", None, u, r"Owens Corning", availability="Special order", notes="Under 'Special order for'."),
         row("dons-malarkey", DO, "shingleUnspecified", "Malarkey shingles (special order)", "Malarkey", None, u, r"Malarkey", availability="Special order"),
         row("dons-gaf", DO, "shingleUnspecified", "GAF shingles (special order)", "GAF", None, u, r"GAF", availability="Special order"),
         row("dons-edco", DO, "soffit", "Edco soffit, fascia and trim", "Edco", None, u, r"EDCO", notes="Siding section; soffit/fascia are roof-exterior."),
         row("dons-norwesco", DO, "flashingUnspecified", "Norwesco flashing", "Norwesco", None, u, r"Norwesco", notes="Listed as flashing under siding; type not stated.")]
notes = {BO: "Roofing page names two categories (metal, composite) and no brands, lines, colours or prices; BUILDER LOGIN only. Siding & Soffit page names siding brands only.",
 BA: "Roofing pages name Pabco (composition) and Fabral (metal) with colour counts; Get A Quote only; no prices, SKUs or profile names.",
 ME: "Butte page names Tamko, Malarkey, Owens Corning and Metal Sales; chain roofing page lists categories; brand logos on /roofing/ are unlabelled images (not read). Customer login only; robots Crawl-delay 10 s honoured.",
 DA: "Roofing page is three brand tiles, each 'Contact for Pricing'; stock varies by location. Brand pages name lines. Metal is under pole barns/metal buildings, profiles not named.",
 DO: "One building-materials page lists brands carried and special-order brands; no product pages, prices or lines. The site is Wix; no catalogue."}
json.dump({"group": "yards", "rows": rows, "notes": notes, "pages": sorted({r["url"] for r in rows})}, open(os.path.join(D, "rows_yards.json"), "w"), indent=1)
print(len(rows))
