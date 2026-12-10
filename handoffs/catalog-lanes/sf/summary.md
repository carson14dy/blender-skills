# Sioux Falls catalog lane (L2): summary

Generated 2026-12-10. Stores: The Home Depot #4301 (`homedepot-4301`) and Menards Sioux Falls West #3064 (`menards-3064`). Files: `products.json`, `mapping.json`, `check.py`, `scripts/`.

## Headline

- **Home Depot #4301: 3195 products converted and mapped** (all 2763 from the Nov 15-16 capture plus 432 new since Nov 16). Every one has a studio kind, type and project in `mapping.json`.
- **Prices refreshed 2026-12-10** with the same public method as the original capture (store #4301 chosen with the site's own "Shop This Store" button, public category listing pages at shopper pace). 2624 of 2763 baseline products were found again; 139 were not in the listing refresh; they keep their Nov 16 price dated Nov 16 (or the product-page price where the sample checked it), with a note.
- **Second-path re-check: 254 of 264 comparable sampled products match (96.2%)** (sample 287 = 10.4% of 2,763, seeded, stratified; second path = each product's own page).
- **Menards: PARTIAL.** 89 products for #3064 (existing Nov 15 capture, not refreshed) + 60 reference-only rows from the default-store snapshot (Council Bluffs, IA; not Sioux Falls). Menards refused to give a usable page, so nothing was re-captured (details below).

## Counts per type per store

| Project | Type | Status | homedepot-4301 products (priced) | menards-3064 products (priced) | menards-ref-councilbluffs products (priced) |
|---|---|---|---|---|---|
| accessories | `dripEdge` | existing | 39 (22) | 11 (11) | 0 |
| accessories | `flashing` | existing, kinds proposed | 224 (206) | 0 | 33 (28) |
| accessories | `hipRidge` | existing | 24 (11) | 6 (6) | 0 |
| accessories | `metalCap` | existing | 10 (10) | 4 (4) | 0 |
| accessories | `nails` | existing, kinds proposed | 35 (35) | 0 | 0 |
| accessories | `other` | existing | 47 (47) | 0 | 5 (5) |
| accessories | `ridgeVent` | existing | 42 (39) | 6 (6) | 0 |
| accessories | `roofVents` | existing, kinds proposed | 409 (406) | 0 | 0 |
| accessories | `sealants` | existing, kinds proposed | 173 (151) | 0 | 0 |
| accessories | `starter` | existing | 22 (4) | 4 (4) | 0 |
| accessories | `valley` | existing | 29 (26) | 9 (9) | 5 (5) |
| gutters | `gutterApron` | existing | 2 (2) | 3 (3) | 0 |
| gutters | `gutterGuards` | existing, kinds proposed | 173 (167) | 0 | 0 |
| gutters | `gutterSystems` | existing, kinds proposed | 924 (840) | 0 | 0 |
| roof | `architectural` | existing | 77 (22) | 10 (10) | 10 (9) |
| roof | `cedar` | existing | 0 | 5 (5) | 0 |
| roof | `corrugated` | existing | 101 (101) | 0 | 0 |
| roof | `plasticPanels` | proposed type | 54 (54) | 0 | 1 (0) |
| roof | `ribbed` | existing | 56 (49) | 8 (8) | 2 (2) |
| roof | `rollRoofing` | existing, kinds proposed | 13 (11) | 0 | 0 |
| roof | `standingSeam` | existing | 2 (2) | 3 (3) | 0 |
| roof | `stoneCoated` | existing | 0 | 1 (1) | 0 |
| roof | `threeTab` | existing | 5 (5) | 1 (1) | 1 (1) |
| skylights | `skylightParts` | proposed type | 144 (144) | 0 | 0 |
| skylights | `skylightUnits` | proposed type | 80 (80) | 0 | 0 |
| skylights | `solarTubes` | proposed type | 29 (29) | 0 | 0 |
| tools | `roofTools` | proposed type | 263 (261) | 0 | 0 |
| trim | `fascia` | proposed type | 8 (7) | 0 | 0 |
| trim | `soffit` | proposed type | 58 (27) | 0 | 0 |
| underlayment | `felt` | existing | 5 (5) | 5 (5) | 0 |
| underlayment | `flashingTape` | existing | 100 (91) | 0 | 0 |
| underlayment | `iceWater` | existing | 18 (16) | 6 (6) | 1 (1) |
| underlayment | `synthetic` | existing | 29 (26) | 7 (6) | 2 (2) |
| | **Total** | | **3195 (2896)** | **89 (88)** | **60 (53)** |

"Priced" = has a numeric shelf price. Type ids and projects follow `materials-taxonomy.js`; types marked proposed do not exist there yet.

## Counts per kind (Home Depot #4301 / Menards #3064 / Menards reference)

| Kind | Type | Kind status | HD #4301 | Menards #3064 | Menards ref |
|---|---|---|---|---|---|
| `dripEdge` | `dripEdge` | existing | 33 | 5 | 0 |
| `rakeTrim` | `dripEdge` | existing | 6 | 6 | 0 |
| `chimneyFlashing` | `flashing` | proposed | 2 | 0 | 2 |
| `kickoutFlashing` | `flashing` | proposed | 10 | 0 | 1 |
| `pipeFlashing` | `flashing` | proposed | 103 | 0 | 12 |
| `rollFlashing` | `flashing` | proposed | 80 | 0 | 12 |
| `stepFlashing` | `flashing` | proposed | 10 | 0 | 6 |
| `wallFlashing` | `flashing` | proposed | 19 | 0 | 0 |
| `shingleCap` | `hipRidge` | existing | 24 | 6 | 0 |
| `metalCap` | `metalCap` | existing | 10 | 4 | 0 |
| `roofScrew` | `nails` | proposed | 34 | 0 | 0 |
| `roofingNail` | `nails` | proposed | 1 | 0 | 0 |
| `nonRoofItem` | `other` | proposed | 47 | 0 | 0 |
| `unidentified` | `other` | proposed | 0 | 0 | 5 |
| `closure` | `ridgeVent` | existing | 21 | 1 | 0 |
| `ridgeVent` | `ridgeVent` | existing | 21 | 5 | 0 |
| `powerVent` | `roofVents` | proposed | 116 | 0 | 0 |
| `soffitVent` | `roofVents` | proposed | 82 | 0 | 0 |
| `staticVent` | `roofVents` | proposed | 156 | 0 | 0 |
| `turbineVent` | `roofVents` | proposed | 55 | 0 | 0 |
| `gutterSealant` | `sealants` | proposed | 6 | 0 | 0 |
| `roofAdhesive` | `sealants` | proposed | 16 | 0 | 0 |
| `roofCement` | `sealants` | proposed | 33 | 0 | 0 |
| `roofCoating` | `sealants` | proposed | 88 | 0 | 0 |
| `roofFabric` | `sealants` | proposed | 10 | 0 | 0 |
| `roofSealant` | `sealants` | proposed | 20 | 0 | 0 |
| `starter` | `starter` | existing | 22 | 4 | 0 |
| `valley` | `valley` | existing | 29 | 9 | 5 |
| `gutterApron` | `gutterApron` | existing | 2 | 3 | 0 |
| `gutterGuard` | `gutterGuards` | proposed | 173 | 0 | 0 |
| `downspout` | `gutterSystems` | proposed | 206 | 0 | 0 |
| `gutter` | `gutterSystems` | proposed | 239 | 0 | 0 |
| `gutterFitting` | `gutterSystems` | proposed | 294 | 0 | 0 |
| `gutterHardware` | `gutterSystems` | proposed | 147 | 0 | 0 |
| `splashBlock` | `gutterSystems` | proposed | 38 | 0 | 0 |
| `architectural` | `architectural` | existing | 77 | 10 | 10 |
| `cedar` | `cedar` | existing | 0 | 4 | 0 |
| `undercourse` | `cedar` | existing | 0 | 1 | 0 |
| `corrugated` | `corrugated` | existing | 101 | 0 | 0 |
| `plasticPanel` | `plasticPanels` | proposed | 54 | 0 | 1 |
| `panel` | `ribbed` | existing | 56 | 0 | 0 |
| `proRib` | `ribbed` | existing | 0 | 8 | 2 |
| `rollMembrane` | `rollRoofing` | proposed | 2 | 0 | 0 |
| `rollMineral` | `rollRoofing` | proposed | 10 | 0 | 0 |
| `rollSmooth` | `rollRoofing` | proposed | 1 | 0 | 0 |
| `proSnap` | `standingSeam` | existing | 0 | 3 | 0 |
| `standingSeam` | `standingSeam` | existing | 2 | 0 | 0 |
| `stoneCoated` | `stoneCoated` | existing | 0 | 1 | 0 |
| `threeTab` | `threeTab` | existing | 5 | 1 | 1 |
| `slate` | `tileSlate` | proposed | 0 | 0 | 0 |
| `tile` | `tileSlate` | proposed | 0 | 0 | 0 |
| `skylightAccessory` | `skylightParts` | proposed | 47 | 0 | 0 |
| `skylightFlashing` | `skylightParts` | proposed | 97 | 0 | 0 |
| `fixedSkylight` | `skylightUnits` | proposed | 55 | 0 | 0 |
| `ventedSkylight` | `skylightUnits` | proposed | 25 | 0 | 0 |
| `solarTube` | `solarTubes` | proposed | 29 | 0 | 0 |
| `gutterTool` | `roofTools` | proposed | 49 | 0 | 0 |
| `roofTool` | `roofTools` | proposed | 214 | 0 | 0 |
| `fascia` | `fascia` | proposed | 8 | 0 | 0 |
| `soffit` | `soffit` | proposed | 58 | 0 | 0 |
| `baseSheet` | `felt` | existing | 2 | 1 | 0 |
| `felt` | `felt` | existing | 3 | 4 | 0 |
| `flashingTape` | `flashingTape` | existing | 100 | 0 | 0 |
| `iceWater` | `iceWater` | existing | 18 | 6 | 1 |
| `synthetic` | `synthetic` | existing | 29 | 7 | 2 |

## Studio types that had `kinds: []` and what now fills them

- `rollRoofing`: `rollMembrane`, `rollMineral`, `rollSmooth` (13 HD products)
- `tileSlate`: no product on either supplier list (0 HD products) (the taxonomy kinds `tile`, `slate` are proposed in mapping.json, but Home Depot #4301 lists no clay/concrete tile or slate roofing)
- `flashing`: `chimneyFlashing`, `kickoutFlashing`, `pipeFlashing`, `rollFlashing`, `stepFlashing`, `wallFlashing` (224 HD products)
- `roofVents`: `powerVent`, `soffitVent`, `staticVent`, `turbineVent` (409 HD products)
- `nails`: `roofScrew`, `roofingNail` (35 HD products)
- `sealants`: `gutterSealant`, `roofAdhesive`, `roofCement`, `roofCoating`, `roofFabric`, `roofSealant` (173 HD products)
- `gutterSystems`: `downspout`, `gutter`, `gutterFitting`, `gutterHardware`, `splashBlock` (924 HD products)
- `gutterGuards`: `gutterGuard` (173 HD products)

**Proposed new kinds:** `rollMineral`, `rollSmooth`, `rollMembrane`, `plasticPanel`, `stepFlashing`, `pipeFlashing`, `chimneyFlashing`, `rollFlashing`, `wallFlashing`, `kickoutFlashing`, `staticVent`, `turbineVent`, `powerVent`, `soffitVent`, `roofingNail`, `roofScrew`, `roofCement`, `roofCoating`, `roofSealant`, `roofAdhesive`, `roofFabric`, `gutterSealant`, `gutter`, `downspout`, `gutterFitting`, `gutterHardware`, `splashBlock`, `gutterGuard`, `fixedSkylight`, `ventedSkylight`, `solarTube`, `skylightFlashing`, `skylightAccessory`, `soffit`, `fascia`, `roofTool`, `gutterTool`, `unidentified`, `nonRoofItem`.

**Proposed new types (no studio type fits):** `plasticPanels` (Plastic & polycarbonate panels), `skylightUnits` (Skylights), `solarTubes` (Solar tubes), `skylightParts` (Skylight flashing & parts), `soffit` (Soffit), `fascia` (Fascia), `roofTools` (Roofing & gutter tools). Proposed projects: `skylights`, `trim`, `tools`. Until accepted, the studio sorts unknown kinds into Roof accessories > Other.

## Price changes since Nov 16 (Home Depot #4301)

Baseline Nov 15-16 vs refresh 2026-12-10, products found in both (2624):

| Result | Products |
|---|---|
| Same price | 2390 |
| Price went up | 163 |
| Price went down | 70 |
| Newly priced (was Browse Only/none) | 1 |
| Lost its online price | 0 |
| Price-unit text changed | 1 |

Among products whose price moved: median +2.9%, mean +5.4%.

Not found again in the refresh: 139 baseline products. New since Nov 16 (listed now, not in the baseline): 432 (kept in `products.json`, `status: new-since-nov16`).

| Category | Same | Up | Down | Newly priced | Lost price |
|---|---|---|---|---|---|
| Commercial Roofing | 151 | 5 | 5 | 0 | 0 |
| Fascia | 27 | 0 | 0 | 0 | 0 |
| Gutter Systems | 888 | 46 | 13 | 1 | 0 |
| Roll Roofing | 14 | 1 | 0 | 0 | 0 |
| Roof Flashing | 164 | 38 | 1 | 0 | 0 |
| Roof Panels & Metal Roofing | 187 | 15 | 5 | 0 | 0 |
| Roof Shingles | 117 | 5 | 0 | 0 | 0 |
| Roof Underlayments | 51 | 6 | 6 | 0 | 0 |
| Roof Vents | 371 | 8 | 6 | 0 | 0 |
| Roofing Tools | 177 | 27 | 21 | 0 | 0 |
| Skylights | 201 | 11 | 13 | 0 | 0 |
| Soffit | 42 | 1 | 0 | 0 | 0 |

Largest increases: 72 in. L x 21 in. W Corrugated Polycarbonate  $12.64→$25.27 (+100%); Aurora No-Calk 9-1/2 in. x 12-1/2 in. Solar V $6.71→$11.95 (+78%); Standard 5 in. - 105 ft. Pack Leaf Filter Bru $230.06→$349.00 (+52%); 15.7 in. x 3.54 in. Gutter Valley Splash Guar $42.11→$61.77 (+47%); 300-Pack Black #10 x 1-1/2 in. Metal Roofing  $41.99→$59.98 (+43%)

Largest decreases: 3 x 4 in. X-Style Gutter Punch and Die Upgrad $101.99→$69.99 (-31%); 1.5 ft. x 5 ft. Corrugated 28-Gauge Galvanize $233.06→$173.92 (-25%); Heavy-Duty Roofing Shark Knife Set 6 Fixed Bl $93.83→$70.37 (-25%); 15-Piece 1.5 ft. x 5 ft. Standing Seam 31-Gau $269.34→$203.52 (-24%); 3.5 ft. x 1.5 ft. Grey Metal Roof Panel, 20 P $256.47→$193.96 (-24%)

## Sample re-check by a second path

Seeded (seed 4301), stratified sample: at least 10% of every category, 287 products in all (10.4% of 2,763; requirement was at least 8%). Path 1 = category listing pages; path 2 = each product's own page with the same store selected. Compared price to the cent; both-null counts as a match.

- Reached: 287 of 287. Match: 254. Mismatch: 10. Not in listing refresh: 16. Product page gave no data: 7. Not reached: 0.
- **Match rate: 96.2% (254 of 264 comparable).**
- Of the 10 mismatches, **0 are two different numeric prices** and 10 are product pages that carried no pricing block at all (blank availability) while the listing showed a price. Separately, the 16 products missing from the listing all answered on their product pages; 15 of them equal their Nov 16 price.

First mismatches (listing vs product page vs Nov 16):

| Item | Category | Listing | Product page | Nov 16 |
|---|---|---|---|---|
| 317155905 | Roof Flashing | NOT LISTED | 39.88 | 39.88 |
| 302374653 | Gutter Systems | NOT LISTED | 9.98 | 9.98 |
| 700336995 | Gutter Systems | NOT LISTED | 214.99 | 214.99 |
| 205673223 | Gutter Systems | 15.16 | None | 15.16 |
| 205630194 | Gutter Systems | 31.74 | None | 31.74 |
| 336084669 | Roofing Tools | NOT LISTED | 22.5 | 22.5 |
| 202800772 | Roof Underlayments | NOT LISTED | 618 | 618 |
| 305352874 | Roof Vents | NOT LISTED | 73.26 | 73.26 |
| 329993893 | Roof Panels & Metal Roofing | NOT LISTED | 113.74 | 56.87 |
| 100088226 | Roll Roofing | NOT LISTED | 119 | 119 |
| 205668296 | Gutter Systems | NOT LISTED | 16.98 | 16.98 |
| 317928350 | Roof Vents | NOT LISTED | 2689 | 2689 |
| 205672108 | Gutter Systems | 3.88 | None | 3.88 |
| 342806428 | Roof Shingles | 417.91 | None | 412.91 |
| 337961753 | Roof Vents | NOT LISTED | 799 | 799 |

## What is missing and why

- **Menards: not refreshed, PARTIAL.** robots.txt (fetched 2026-12-10) allows `/main/building-materials/roofing/...`. I made one public page load of the roofing category page as a normal visitor: HTTP 200 but an empty title and empty body, no products. That matches the bot gate the Nov README describes, so I stopped: no retry, no workaround, no other Menards pages. Kept and converted instead: (a) the 89 products for #3064 from the studio catalog (Nov 15; 250 of 416 product pages had been read, so many lack specs and full colour lists), and (b) 60 more rows from the 79-row Nov snapshot, which was taken at Menards' default store (Council Bluffs, IA), as the separate store `menards-ref-councilbluffs` (reference only; 19 rows overlap with (a) by SKU and were left out). 5 of those rows have no product name (`unidentified`). Menards is far from the full roofing catalog: whole subcategories (ventilation, coatings, low-slope, tools, gutters, skylights) are absent.
- **Home Depot listing gaps.** The category listings returned 3,056 distinct items. 123 baseline products were not listed in the refresh and keep their Nov 16 price dated Nov 16; 16 of them were in the re-check sample and were read from their product pages. The top-level "Gutter Systems" listing stopped after 744 of 1,117 items ("no product data" on one page; not retried), but the seven gutter subcategory listings cover the rest. 432 products are new since Nov 16 (the listing grew, e.g. Roofing Tools 239→327, Roof Vents 407→471) and are kept with `status: new-since-nov16`. They have no subcategory, image or colour-variant data, since the baseline does not hold them; their kind comes from the category and name only.
- **No tile or slate.** Home Depot #4301 lists no clay/concrete tile or slate roofing in these categories (the word appears only as shingle colours or flashing for tile roofs), so `tileSlate` stays empty. `tile` and `slate` kinds are proposed but have 0 products.
- **No roofing nails.** None of the 12 categories lists loose roofing nails (the 10 "nail" hits are nailers, pullers and removers). `nails` is filled only by `roofScrew` (metal-roof screws and fasteners); a `roofingNail` kind is proposed with 0 products. Nails sit in a hardware department that was not part of the original capture.
- **Off-topic marketplace listings.** 45 products under roofing categories are not roofing material (mops, car trim, wind-turbine kits). They map to the studio's own fallback `other`, kind `nonRoofItem`, and are listed in `mapping.json` under `needsReview`.
- **Kinds changed from the studio catalog v2.** The rules, not v2, decide every Home Depot kind. They disagree with v2 on a few dozen products (e.g. IKO Cambridge architectural shingles were `shingleCap` in v2). Each is listed in `mapping.json` > `changedFromStudioV2`. Menards #3064 keeps its v2 kinds.
- **Not done on purpose:** ABC Supply (account-only prices), pro/volume pricing, any contact with a supplier. Color `hex`/`palette`/`pbr` exist only for the 364 products the studio catalog had already sampled.

## Method and rules followed

- Home Depot: Playwright opens `https://www.homedepot.com/l/4301`, presses the site's own "Shop This Store" button (the store cookie is checked to name 4301), then browses the public `/b/...` category listing pages at 3.5-5.5 s between pages (about 5 s between categories) and keeps the product JSON each page loads. Second path: each sampled product's own `/p/...` page (4-6.5 s apart), reading the price that page loads. robots.txt (2026-12-10) disallows none of these paths. No login, account, form, quote request, or contact. The scripts abort the whole run on any HTTP error or challenge text; nothing was blocked.
- Raw listing JSON (large) was kept out of the repo; only the converted catalog is committed. No images are stored; image and swatch fields are links.
- Store business addresses come only from the existing repo files. No personal addresses.

