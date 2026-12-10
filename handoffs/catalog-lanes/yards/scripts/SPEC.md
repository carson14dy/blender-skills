# Row format shared by all capture scripts (yards lane)

Each capture script writes `data/rows_<group>.json`: `{"group": "...", "rows": [ROW...], "notes": {slug: "what is not published and why"}, "pages": [urls fetched]}`.

ROW (one per product / product line / profile x gauge x colour):

| field | meaning |
|---|---|
| `key` | stable slug, unique inside the group, e.g. `epic-pbr-29ga-charcoal` |
| `carriedBy` | list of supplier slugs (handoffs/suppliers-mt/suppliers.json) that this site says carry it |
| `kind` | studio kind (existing, see mapping.json `kinds`) or a proposed new kind id |
| `name` | product name as shown on the page |
| `brand`, `line` | brand (maker) and product line / series; null if not given |
| `colors` | list of colour names (strings) the page lists for this row; [] if none |
| `profile`, `gauge`, `finish` | for metal: panel profile, gauge (e.g. "29"), paint system; else null |
| `unit` | selling unit as shown ("each", "bundle", "roll", "panel", "lf", "tube") or null |
| `price` | number only when the page shows a public price, else null (never guess) |
| `priceNote` | "Quote: price from the store" when price is null; "" when priced; add a short qualifier ("online price", "sale") only if the page says so |
| `availability` | text shown on the page ("Ship or pick up", "In-Store Only") or null |
| `url` | the supplier's own public page the row came from |
| `specUrl` | manufacturer/spec-sheet link for specs and colours (never a price source), or null |
| `source` | `supplier-page` or `supplier-page+manufacturer-spec` |
| `fetched_at` | ISO UTC time of the fetch |
| `size`, `notes` | optional free text (size/count/coverage; anything odd) |

Studio kinds that exist (materials-taxonomy.js): architectural, threeTab, panel, proRib, corrugated, standingSeam, proSnap, stoneCoated, cedar, undercourse, shingleCap, metalCap, starter, dripEdge, rakeTrim, valley, ridgeVent, closure, synthetic, felt, baseSheet, iceWater, flashingTape, gutterApron.
Types with no kinds yet and the NEW kind ids this lane proposes for them (use exactly these ids):
- rollRoofing: `rollRoofing` (also modified-bitumen torch/base rolls)
- tileSlate: `tile`, `slate`
- flashing: `stepFlashing`, `pipeBoot`, `wallFlashing`, `flashingRoll` (coil/roll/sheet flashing), `metalTrim` (metal-roof trim not covered by an existing kind: eave/gable/sidewall/endwall/J-channel/transition/peak-box)
- roofVents: `boxVent`, `turbineVent`, `powerVent`, `soffitVent`, `gableVent`
- nails: `coilNail`, `roofNail` (hand-drive, cap, staples), `roofScrew` (metal-roof screws/fasteners)
- sealants: `roofCement`, `roofSealant`, `roofCoating`
- gutterSystems: `gutter`, `downspout`, `gutterAccessory` (elbows, hangers, end caps, miters)
- gutterGuards: `gutterGuard`
If a product fits none of these, use a new kebab-free camelCase kind and say why in `notes`.

Rules: public pages only; robots.txt obeyed (scripts/fetch.py does it); >= 1 s between requests (fetch.py enforces, and the site's Crawl-delay); no login, forms, quote requests, search pages, bot-wall workarounds; never guess a price; manufacturer sites for specs/colours only; links only, no downloaded images; raw HTML is cached gzip under raw/ (pass cache=False for bulk product pages and keep only extracted data); keep the whole raw/ folder under 2 MB.
