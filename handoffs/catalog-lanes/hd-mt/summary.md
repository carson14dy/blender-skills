# Home Depot Montana roofing and roof-exterior catalog (L1: hd-mt)

Generated 2026-12-10T02:55:29Z. Source: homedepot.com category listings with each store chosen through the site's own "Shop This Store" button (same method as handoffs/suppliers-mt/prices), public pages only, 4-9 s between listing pages, 1.5-2.5 s between product pages. Nothing downloaded except listing/product data; image URLs are links only.

- **3020 distinct products** (one record per Home Depot item number); Missoula #3102 3020, Helena #3106 3020, Kalispell #3105 3020 listed per store; priced (public price shown): Missoula #3102 2717, Helena #3106 2718, Kalispell #3105 2717.
- 102 items from the listings were left out as not roofing material (see excluded.json); 0 captured items are unmapped.

## Counts per type per store (listed / with a public price)

| Project | Type | Kinds | Existing type? | Missoula | Helena | Kalispell |
|---|---|---|---|---|---|---|
| accessories | dripEdge | dripEdge, rakeTrim | yes | 43 / 29 | 43 / 30 | 43 / 29 |
| accessories | flashing | stepFlashing*, pipeBoot*, wallFlashing*, rollFlashing*, metalTrim*, flashingMisc* | yes | 251 / 227 | 251 / 227 | 251 / 227 |
| accessories | hipRidge | shingleCap | yes | 21 / 7 | 21 / 7 | 21 / 7 |
| accessories | metalCap | metalCap | yes | 6 / 6 | 6 / 6 | 6 / 6 |
| accessories | nails | coilNails*, handNails*, capNails*, roofScrews* | yes | 96 / 96 | 96 / 96 | 96 / 96 |
| accessories | ridgeVent | ridgeVent, closure | yes | 39 / 36 | 39 / 36 | 39 / 36 |
| accessories | roofVents | boxVent*, turbineVent*, poweredVent*, gableVent*, soffitVent* | yes | 334 / 331 | 334 / 331 | 334 / 331 |
| accessories | sealants | roofCement*, roofSealant*, roofCoating*, roofAdhesive*, roofFabric* | yes | 169 / 147 | 169 / 147 | 169 / 147 |
| accessories | starter | starter | yes | 23 / 4 | 23 / 4 | 23 / 4 |
| accessories | valley | valley | yes | 23 / 19 | 23 / 19 | 23 / 19 |
| exterior | fascia (new type) | fasciaBoard* | proposed | 21 / 19 | 21 / 19 | 21 / 19 |
| exterior | roofTools (new type) | roofTool*, roofSafety* | proposed | 225 / 222 | 225 / 222 | 225 / 222 |
| exterior | skylights (new type) | skylight*, solarTube*, skylightFlashing*, skylightAccessory* | proposed | 236 / 236 | 236 / 236 | 236 / 236 |
| exterior | soffit (new type) | soffitPanel*, soffitTrim* | proposed | 51 / 20 | 51 / 20 | 51 / 20 |
| gutters | gutterGuards | gutterGuard* | yes | 225 / 219 | 225 / 219 | 225 / 219 |
| gutters | gutterSystems | gutter*, downspout*, gutterFitting*, gutterHardware*, splashBlock*, gutterSealant*, gutterTool* | yes | 852 / 769 | 852 / 769 | 852 / 769 |
| roof | architectural | architectural | yes | 79 / 25 | 79 / 25 | 79 / 25 |
| roof | corrugated | corrugated, plasticPanel* | yes | 148 / 148 | 148 / 148 | 148 / 148 |
| roof | ribbed | panel | yes | 50 / 43 | 50 / 43 | 50 / 43 |
| roof | rollRoofing | rollRoofing*, modBitRoll*, singlePly* | yes | 17 / 15 | 17 / 15 | 17 / 15 |
| roof | standingSeam | standingSeam | yes | 2 / 2 | 2 / 2 | 2 / 2 |
| roof | threeTab | threeTab | yes | 2 / 2 | 2 / 2 | 2 / 2 |
| underlayment | felt | felt | yes | 3 / 3 | 3 / 3 | 3 / 3 |
| underlayment | flashingTape | flashingTape | yes | 65 / 57 | 65 / 57 | 65 / 57 |
| underlayment | iceWater | iceWater | yes | 18 / 15 | 18 / 15 | 18 / 15 |
| underlayment | synthetic | synthetic | yes | 21 / 20 | 21 / 20 | 21 / 20 |
| | **Total** | | | **3020 / 2717** | **3020 / 2718** | **3020 / 2717** |

`*` = kind proposed in mapping.json (not in materials-taxonomy.js). The taxonomy file was not edited.

## Per kind per store (listed / priced)

| Kind | Type | Missoula | Helena | Kalispell |
|---|---|---|---|---|
| architectural | architectural | 79 / 25 | 79 / 25 | 79 / 25 |
| corrugated | corrugated | 93 / 93 | 93 / 93 | 93 / 93 |
| plasticPanel* | corrugated | 55 / 55 | 55 / 55 | 55 / 55 |
| dripEdge | dripEdge | 41 / 27 | 41 / 28 | 41 / 27 |
| rakeTrim | dripEdge | 2 / 2 | 2 / 2 | 2 / 2 |
| fasciaBoard* | fascia | 21 / 19 | 21 / 19 | 21 / 19 |
| felt | felt | 3 / 3 | 3 / 3 | 3 / 3 |
| flashingMisc* | flashing | 1 / 1 | 1 / 1 | 1 / 1 |
| metalTrim* | flashing | 13 / 3 | 13 / 3 | 13 / 3 |
| pipeBoot* | flashing | 120 / 119 | 120 / 119 | 120 / 119 |
| rollFlashing* | flashing | 77 / 70 | 77 / 70 | 77 / 70 |
| stepFlashing* | flashing | 14 / 10 | 14 / 10 | 14 / 10 |
| wallFlashing* | flashing | 26 / 24 | 26 / 24 | 26 / 24 |
| flashingTape | flashingTape | 65 / 57 | 65 / 57 | 65 / 57 |
| gutterGuard* | gutterGuards | 225 / 219 | 225 / 219 | 225 / 219 |
| downspout* | gutterSystems | 210 / 197 | 210 / 197 | 210 / 197 |
| gutter* | gutterSystems | 60 / 47 | 60 / 47 | 60 / 47 |
| gutterFitting* | gutterSystems | 286 / 246 | 286 / 246 | 286 / 246 |
| gutterHardware* | gutterSystems | 169 / 157 | 169 / 157 | 169 / 157 |
| gutterSealant* | gutterSystems | 16 / 14 | 16 / 14 | 16 / 14 |
| gutterTool* | gutterSystems | 73 / 70 | 73 / 70 | 73 / 70 |
| splashBlock* | gutterSystems | 38 / 38 | 38 / 38 | 38 / 38 |
| shingleCap | hipRidge | 21 / 7 | 21 / 7 | 21 / 7 |
| iceWater | iceWater | 18 / 15 | 18 / 15 | 18 / 15 |
| metalCap | metalCap | 6 / 6 | 6 / 6 | 6 / 6 |
| capNails* | nails | 23 / 23 | 23 / 23 | 23 / 23 |
| coilNails* | nails | 22 / 22 | 22 / 22 | 22 / 22 |
| handNails* | nails | 19 / 19 | 19 / 19 | 19 / 19 |
| roofScrews* | nails | 32 / 32 | 32 / 32 | 32 / 32 |
| panel | ribbed | 50 / 43 | 50 / 43 | 50 / 43 |
| closure | ridgeVent | 17 / 16 | 17 / 16 | 17 / 16 |
| ridgeVent | ridgeVent | 22 / 20 | 22 / 20 | 22 / 20 |
| modBitRoll* | rollRoofing | 12 / 12 | 12 / 12 | 12 / 12 |
| rollRoofing* | rollRoofing | 3 / 3 | 3 / 3 | 3 / 3 |
| singlePly* | rollRoofing | 2 / 0 | 2 / 0 | 2 / 0 |
| roofSafety* | roofTools | 47 / 47 | 47 / 47 | 47 / 47 |
| roofTool* | roofTools | 178 / 175 | 178 / 175 | 178 / 175 |
| boxVent* | roofVents | 102 / 101 | 102 / 101 | 102 / 101 |
| gableVent* | roofVents | 6 / 6 | 6 / 6 | 6 / 6 |
| poweredVent* | roofVents | 72 / 72 | 72 / 72 | 72 / 72 |
| soffitVent* | roofVents | 91 / 89 | 91 / 89 | 91 / 89 |
| turbineVent* | roofVents | 63 / 63 | 63 / 63 | 63 / 63 |
| roofAdhesive* | sealants | 13 / 11 | 13 / 11 | 13 / 11 |
| roofCement* | sealants | 44 / 40 | 44 / 40 | 44 / 40 |
| roofCoating* | sealants | 80 / 67 | 80 / 67 | 80 / 67 |
| roofFabric* | sealants | 7 / 7 | 7 / 7 | 7 / 7 |
| roofSealant* | sealants | 25 / 22 | 25 / 22 | 25 / 22 |
| skylight* | skylights | 65 / 65 | 65 / 65 | 65 / 65 |
| skylightAccessory* | skylights | 46 / 46 | 46 / 46 | 46 / 46 |
| skylightFlashing* | skylights | 96 / 96 | 96 / 96 | 96 / 96 |
| solarTube* | skylights | 29 / 29 | 29 / 29 | 29 / 29 |
| soffitPanel* | soffit | 43 / 12 | 43 / 12 | 43 / 12 |
| soffitTrim* | soffit | 8 / 8 | 8 / 8 | 8 / 8 |
| standingSeam | standingSeam | 2 / 2 | 2 / 2 | 2 / 2 |
| starter | starter | 23 / 4 | 23 / 4 | 23 / 4 |
| synthetic | synthetic | 21 / 20 | 21 / 20 | 21 / 20 |
| threeTab | threeTab | 2 / 2 | 2 / 2 | 2 / 2 |
| valley | valley | 23 / 19 | 23 / 19 | 23 / 19 |

## Why some products have no price

A null price always carries a `priceNote`. Home Depot shows no online price for Store Only / Browse Only items (shop in store or special order); no price was guessed or computed.

| Store | Availability shown | Unpriced rows |
|---|---|---|
| Missoula #3102 | Browse Only | 275 |
| Missoula #3102 | Online | 27 |
| Missoula #3102 | Store Only | 1 |
| Kalispell #3105 | Browse Only | 275 |
| Kalispell #3105 | Online | 27 |
| Kalispell #3105 | Store Only | 1 |
| Helena #3106 | Browse Only | 275 |
| Helena #3106 | Online | 27 |

## Capture completeness and what is missing

- **Missoula #3102**: Roof Shingles 127 of 126 listed; Roof Flashing 265 of 262 listed; Roof Panels & Metal Roofing 271 of 270 listed; Roll Roofing 17 of 16 listed; Roofing Tools 328 of 326 listed; Roof Vents 478 of 477 listed; Gutter Systems 1088 of 740 listed; Skylights 239 of 236 listed; Gutter Systems: Hardware 185 of 184 listed; Gutter Systems: Fittings 300 of 297 listed
- **Helena #3106**: Gutter Systems 1085 of 744 listed
- **Kalispell #3105**: Roof Shingles 115 of 114 listed; Roof Flashing 263 of 262 listed; Roof Panels & Metal Roofing 271 of 270 listed; Roll Roofing 17 of 16 listed; Roofing Tools 328 of 326 listed; Roof Vents 479 of 475 listed; Gutter Systems 1088 of 740 listed; Skylights 236 of 234 listed; Soffit 41 of 39 listed; Fascia 20 of 19 listed; Gutter Systems: Hardware 185 of 184 listed; Gutter Systems: Fittings 300 of 297 listed
- A listing's own total is usually 1-4 higher than the products its pages return (duplicate or hidden cards); those are not recoverable from public listing pages.
- Home Depot's parent "Gutter Systems" listing stops returning data after item ~744 (site paging limit, empty page, no error wall); the same ~1,088 gutter items were captured completely through the 8 gutter sub-category listings (gutters, downspouts, guards & strainers, hardware, fittings, splash blocks, tools, sealants).
- Gaps between stores: 41 store/product pairs were on one store's listing but not another's. Their product pages were read in a store-scoped session: 41 added (marked `source` in prices), 0 showed no product data on the page and stay absent for that store.
- Tile and slate: NOT captured. None of the 21 listings captured (shingles, underlayments, flashing, panels, roll roofing, tools, commercial roofing, vents, gutters, skylights, soffit, fascia, roofing nails) held clay/concrete tile or natural slate, and a dedicated tile/slate listing was not looked for (work paused before that probe), so type `tileSlate` has 0 products and its kinds clayTile/slate are not yet in mapping.json. Open item.
- Not captured: Pro/volume pricing, in-store-only prices, installed prices, product reviews text. Colour hex values are not sampled here (colours are listed as name, item number and swatch link).
- Roofing Tools holds many non-roof items; 102 clearly unrelated ones (mops, car tarps, satellite dishes, duct fans) were excluded, the rest are kept as roofTool/roofSafety.

## Mapping to the studio

Kinds that already exist in the taxonomy are reused (architectural, threeTab, panel, corrugated, standingSeam, shingleCap, metalCap, starter, dripEdge, rakeTrim, valley, ridgeVent, closure, synthetic, felt, iceWater, flashingTape). Proposed new kinds fill the empty types: rollRoofing: rollRoofing, modBitRoll, singlePly; flashing: stepFlashing, pipeBoot, wallFlashing, rollFlashing, metalTrim, flashingMisc; roofVents: boxVent, turbineVent, poweredVent, gableVent, soffitVent; nails: coilNails, handNails, capNails, roofScrews; sealants: roofCement, roofSealant, roofCoating, roofAdhesive, roofFabric; gutterSystems: gutter, downspout, gutterFitting, gutterHardware, splashBlock, gutterSealant, gutterTool; gutterGuards: gutterGuard. New types (no home in the taxonomy today): roofTools, skylights, soffit, fascia, in a new project `exterior`. Full table in mapping.json.

## Sample re-check (second path)

Seeded random sample (seed 20261210), 813 store/product rows = 9.0% of 9060 rows, stratified so every (store, type) has at least one. First path: category-listing data; second path: the product page's own data in a fresh store-scoped session (site's own button), hours later.

- Pages that loaded product data: 751 of 813; no product data (page 404/blocked/empty): 62 (not counted as mismatches).
- **Price match: 726 of 751 (96.7%)**, 25 mismatches.
- Availability label match: 588 of 751 (78.3%).
- Stock quantity match (rows with a figure on both paths): 80 of 80.

Mismatches (first -> second):

- Missoula #3102 205646988 6 in. Royal Brown Aluminum Outside Strip Miter: 16.98 -> None
- Missoula #3102 205672478 3 in. x 4 in. x 10 ft. Copper Downspout: 365.43 -> None
- Missoula #3102 339018301 Solar-Flex Roof Coating, Sealant, Repair Fabric Combo: 151.91 -> None
- Missoula #3102 345069470 5 in. White Aluminum K-Style Left and Right End Cap, Gutter : 28.64 -> None
- Missoula #3102 341967198 212 Crystal Clear Sealant Caulk 10.1 oz and 812 RoofSaver Cl: 49.94 -> None
- Missoula #3102 305494033 Hardie Soffit HZ5 24 in. x 96 in. Statement Collection Arcti: None -> 1
- Missoula #3102 205673361 Copper #6 Drive: 7.6 -> None
- Helena #3106 345069470 5 in. White Aluminum K-Style Left and Right End Cap, Gutter : 28.64 -> None
- Helena #3106 205672207 Copper #30 Shank for Adjustable Pitch Rafters and Fascia: 12.26 -> None
- Helena #3106 205673361 Copper #6 Drive: 7.6 -> None
- Helena #3106 339018329 FlashMaster Cement, Roof Repair Fabric, Resin Glass Fabric: 45.79 -> None
- Helena #3106 344936614 Timberline HDZ Barkwood Algae Resistant Laminated High Defin: None -> 2.99
- Helena #3106 700400796 Soffit PVC Solid Panel 6ft  - Dark Oak: 24.99 -> 2.99
- Helena #3106 345069452 Black Aluminum Downspout and Extension Set with 10 ft. Downs: 51.26 -> None
- Helena #3106 205672474 3 in. x 10 ft. Copper Corrugated Round Downspout: 235.41 -> None
- Kalispell #3105 202078063 No-Calk 8-3/4 in. x 12-2/5 in. Galvanized Steel Vent Pipe Ro: 8.98 -> None
- Kalispell #3105 205672207 Copper #30 Shank for Adjustable Pitch Rafters and Fascia: 12.26 -> None
- Kalispell #3105 341967198 212 Crystal Clear Sealant Caulk 10.1 oz and 812 RoofSaver Cl: 49.94 -> None
- Kalispell #3105 205672474 3 in. x 10 ft. Copper Corrugated Round Downspout: 235.41 -> None
- Kalispell #3105 205673223 2 in. x 3 in. Copper Downspout B Elbow: 15.16 -> None
- Kalispell #3105 205673361 Copper #6 Drive: 7.6 -> None
- Kalispell #3105 339018302 Enviro-White Roof Coating, Sealant, ElastoTape Combo: 200.94 -> None
- Kalispell #3105 300078724 3 in. x 10.5 ft. Light Gray Steel Trim Eave Flashing for She: 21.39 -> None
- Kalispell #3105 339018308 587 Dura-Brite White Roof Coating 4.75 gal., 289 Roofing Sea: 165.94 -> None
- Kalispell #3105 206046680 6 in. Half Round Copper Slip Joint Connector: 14.56 -> None

Reading the mismatches: 22 of 25 are rows where the listing showed a price but the product page's data shows none for that store (mostly copper gutter parts, combo kits and special-order items; the listing price is kept, the product page disagrees about whether a public price exists). 2 are rows with no listing price where the product page shows a price (2.99 looks like a sample-card price and was NOT adopted). 1 are real value differences (Soffit PVC Solid Panel 24.99 vs 2.99). So where both paths show a price they agree on 726 of 727 rows. The 62 sampled product pages that returned 404 (mostly gutter system items) are listing-only: the listing shows them but their own page is gone. Availability label differences are mostly Online vs Shared wording between the listing and the page, not a stock change.
