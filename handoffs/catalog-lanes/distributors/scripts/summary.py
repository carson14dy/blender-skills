#!/usr/bin/env python3 -I
"""Write summary.md from products.json + mapping.json (numbers) and the fixed per-supplier notes below."""
import json, os, re, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); os.chdir(ROOT)
P = json.load(open('products.json'))['products']; M = json.load(open('mapping.json'))
tax = open('../../studio-lab/site/js/materials-taxonomy.js').read()
k2t = {}
for tid, kinds in re.findall(r"\{ id: '(\w+)', label: '[^']*', kinds: \[([^\]]*)\]", tax):
    for k in re.findall(r"'(\w+)'", kinds): k2t[k] = tid
for k, v in M['proposedKinds'].items(): k2t[k] = v['proposedType'] + ('*' if v['typeIsNew'] else '')
SUP = {s['slug']: s for s in json.load(open('../../suppliers-mt/suppliers.json'))['suppliers']}
NOTES = {
 'abc-supply-missoula': ('ABC Supply: company product pages list manufacturer "partners" per category (asphalt, metal, composite, cedar, tile, slate, underlayment, ice and water, vents, fasteners, cements, metal accessories, gutters, skylights, insulation). Pages say partners are "not available at all locations" and point to a Location Finder that is script-rendered (nothing to capture without running its app). No lines, colours, profiles or spec sheets are published.',),
 'abc-supply-kalispell': ('Same company catalogue as Missoula; Kalispell branch page (#1285) has no product list.',),
 'srs-building-products-missoula': ('SRS: the Missoula branch page lists categories carried (asphalt shingles, cedar shakes, metal roofing, skylights, gutter materials, ventilation, coatings and waterproofing, commercial roofing, insulation). Brand list = SRS "Key Suppliers" page tagged by category, company-wide ("each branch\'s inventory varies"); exclusive brand TopShield (underlayment, ice and water, vents, nails, coatings). No lines or colours; pricing and orders sit behind the Roof Hub login. Accessory brands that are not clearly one product type are left out of products (listed in srs.json).',),
 'macarthur-co-missoula': ('MacArthur Co.: public online catalogue with item-level names (shingles by line and colour, hip and ridge, starter, underlayment, vents, flashing, drip edge, nails). Company-wide, no branch stock; items are not buyable online and show no prices. Metal roofing panels and gutters are not in the residential list. Hand tools, fall protection and pallets were skipped; commercial roofing is summarised per sub-category.',),
 'builders-firstsource-missoula': ('Builders FirstSource: the company roofing page names only categories (asphalt, metal, ventilation, felt/ice-and-water/synthetic underlayment, drip edge/flashing) and says products vary by location. No brands, lines or colours. The Butte, East Helena and Kalispell branch pages do NOT list roofing among their products; Missoula has no branch page on bldr.com. Treat as low-confidence carry.',),
 'bfs-butte': ('As Missoula; Butte branch page lists lumber, trusses, wall panels, doors, millwork, windows, not roofing.',),
 'bfs-east-helena': ('As Missoula; East Helena branch page lists lumber, doors, millwork, windows, not roofing.',),
 'bfs-kalispell': ('As Missoula; Kalispell branch page lists lumber, doors, millwork, windows, mill shop, not roofing.',),
 'convoy-supply-helena': ('Convoy Supply: brand logos by category (asphalt, metal, cedar, composite, flashing, skylights, underlayment, drains, fasteners, caulk, ventilation, low-slope). Shared with Convoy Canada (several .ca links). "Some manufacturers may not be available at all locations". The branch location-detail pages are disallowed by robots.txt, so branch stock was not read. No lines or colours.',),
 'nw-drywall-roofing-helena': ('Northwest Drywall and Roofing Supply: one roofing page for all four stores with named lines where it links them (TAMKO MetalWorks, CertainTeed Presidio and Symphony, Owens Corning Duration, Atlas Gorilla Guard EverFelt 30, Lion Guard ice and water), brands for asphalt (CertainTeed limited availability, GAF, TAMKO, Malarkey, OC), DECRA, DaVinci, Boral, cedar, vents. No colours or prices.',),
 'nw-drywall-roofing-kalispell': ('Same page as Helena.',),
 'macon-supply-missoula': ('MaCon Supply: concrete and construction supplier; the company Products page has a "Commercial Roofing" group (metal roofing, shingles, single-ply, skylights, coatings, sheet metal...) and a Manufacturers page (Atlas Roofing, DECRA, DaVinci, Fabral, GAF, Malarkey, Mule-Hide, Duro-Last, Genflex...). Branch pages show concrete items only. Product type per brand is editorial. Low confidence for residential roofing.',),
 'macon-supply-helena': ('As Missoula.',), 'macon-supply-kalispell': ('As Missoula.',)}
out = ['# Distributors lane (L3): what each supplier carries', '',
       f'Captured 2026-12-10 from public pages only. {len(P)} product rows, all with `price: null` and priceNote "Quote: price from the branch". Pricing status for every supplier stays "private". Types with `*` are proposed new types; proposed kinds are listed in `mapping.json`.', '',
       '| Supplier | Products | Studio types covered (rows) |', '|---|---|---|']
rows = {}
for s in SUP:
    ps = [p for p in P if s in p['carriedBy']]
    if not ps: continue
    c = collections.Counter(k2t.get(p['kind'], 'other') for p in ps); rows[s] = (ps, c)
    out.append(f"| {SUP[s]['name']} | {len(ps)} | " + ', '.join(f'{t} {n}' for t, n in c.most_common()) + ' |')
out += ['', '## Per supplier', '']
for s, (ps, c) in rows.items():
    out.append(f"### {SUP[s]['name']} (`{s}`)")
    out.append(NOTES[s][0])
    br = collections.Counter(p['brand'] for p in ps if p['brand']); lines = sorted({p['line'] for p in ps if p['line']})
    out.append(f"- Brands: {len(br)}" + (f"; named lines: {', '.join(lines[:12])}" if lines else '; named lines: none') + f". Rows by kind: " + ', '.join(f'{k} {n}' for k, n in collections.Counter(p['kind'] for p in ps).most_common(14)) + '.')
    out.append('- Not published: prices (all), stock counts, ' + ('colour lists for most lines' if s not in ('macarthur-co-missoula',) else 'colour lists beyond what the item name shows (colour parsed from the name, best effort)') + ', spec sheets, branch carry list.')
    out.append('')
out += ['## Proposed new kinds', '', '| kind | proposed type | rows |', '|---|---|---|'] + [f"| {k} | {v['proposedType']}{'*' if v['typeIsNew'] else ''} | {v['products']} |" for k, v in M['proposedKinds'].items()]
out += ['', '## Method and limits', '',
        '- Public pages only, robots.txt read per host, plain GET, no login, no forms, no quote requests, no bot-wall workaround, nothing from a manufacturer site (distributor pages name no lines or colours that a manufacturer page could be cited for without implying branch stock).',
        '- MacArthur Co. catalogue pages were paged through (about 190 list pages, 1.2 s apart); only the item names and URLs are kept.',
        '- **Crawl-delay incident (ABC Supply):** abcsupply.com robots.txt has `Crawl-delay: 10` above its `User-agent: *` group. The first version of `scripts/fetch.py` ignored that orphan line, so 21 ABC pages were fetched 1-2 s apart instead of 10 s. Fixed in `fetch.py` (it now honours a Crawl-delay anywhere in the file); no more ABC requests were made. No block or error resulted. `check.py` prints a WARN for it.',
        '- Brand-to-kind for SRS and MaCon is editorial (what the manufacturer mainly makes), marked `kindBasis` on those rows. MacArthur brand and colour are parsed from item names and are best effort (brand null when not recognised).',
        '- Not covered: ABC Location Finder branch brands (script-rendered), SRS Roof Hub and ABC myABCsupply (logins), Convoy branch detail pages (robots disallow), manufacturer colour lists (not cited).']
open('summary.md', 'w').write('\n'.join(out) + '\n'); print('summary.md', len(out), 'lines')
