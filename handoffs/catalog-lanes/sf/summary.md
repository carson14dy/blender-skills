# Sioux Falls catalog lane (L2): summary

Generated 2026-12-10. Stores: The Home Depot #4301 (`homedepot-4301`) and Menards Sioux Falls West #3064 (`menards-3064`). Files: `products.json`, `mapping.json`, `check.py`, `scripts/`.

## Headline

- **Home Depot #4301: 2763 products converted and mapped** (all 2763 from the Nov 15-16 capture). Every one has a studio kind, type and project in `mapping.json`.
- **Menards: PARTIAL.** 89 products for #3064 (existing Nov 15 capture, not refreshed) + 60 reference-only rows from the default-store snapshot (Council Bluffs, IA; not Sioux Falls). Menards refused to give a usable page, so nothing was re-captured (details below).

## Counts per type per store

| Project | Type | Status | homedepot-4301 products (priced) | menards-3064 products (priced) | menards-ref-councilbluffs products (priced) |
|---|---|---|---|---|---|
| accessories | `dripEdge` | existing | 39 (22) | 11 (11) | 0 |
| accessories | `flashing` | existing, kinds proposed | 184 (171) | 0 | 33 (28) |
| accessories | `hipRidge` | existing | 23 (10) | 6 (6) | 0 |
| accessories | `metalCap` | existing | 7 (7) | 4 (4) | 0 |
| accessories | `nails` | existing, kinds proposed | 28 (28) | 0 | 0 |
| accessories | `other` | existing | 45 (45) | 0 | 5 (5) |
| accessories | `ridgeVent` | existing | 35 (33) | 6 (6) | 0 |
| accessories | `roofVents` | existing, kinds proposed | 371 (369) | 0 | 0 |
| accessories | `sealants` | existing, kinds proposed | 168 (146) | 0 | 0 |
| accessories | `starter` | existing | 22 (4) | 4 (4) | 0 |
| accessories | `valley` | existing | 28 (25) | 9 (9) | 5 (5) |
| gutters | `gutterApron` | existing | 2 (2) | 3 (3) | 0 |
| gutters | `gutterGuards` | existing, kinds proposed | 173 (167) | 0 | 0 |
| gutters | `gutterSystems` | existing, kinds proposed | 755 (682) | 0 | 0 |
| roof | `architectural` | existing | 75 (20) | 10 (10) | 10 (9) |
| roof | `cedar` | existing | 0 | 5 (5) | 0 |
| roof | `corrugated` | existing | 68 (68) | 0 | 0 |
| roof | `plasticPanels` | proposed type | 54 (54) | 0 | 1 (0) |
| roof | `ribbed` | existing | 45 (38) | 8 (8) | 2 (2) |
| roof | `rollRoofing` | existing, kinds proposed | 13 (11) | 0 | 0 |
| roof | `standingSeam` | existing | 2 (2) | 3 (3) | 0 |
| roof | `stoneCoated` | existing | 0 | 1 (1) | 0 |
| roof | `threeTab` | existing | 5 (5) | 1 (1) | 1 (1) |
| skylights | `skylightParts` | proposed type | 144 (144) | 0 | 0 |
| skylights | `skylightUnits` | proposed type | 71 (71) | 0 | 0 |
| skylights | `solarTubes` | proposed type | 29 (29) | 0 | 0 |
| tools | `roofTools` | proposed type | 194 (192) | 0 | 0 |
| trim | `fascia` | proposed type | 8 (7) | 0 | 0 |
| trim | `soffit` | proposed type | 53 (22) | 0 | 0 |
| underlayment | `felt` | existing | 5 (5) | 5 (5) | 0 |
| underlayment | `flashingTape` | existing | 74 (72) | 0 | 0 |
| underlayment | `iceWater` | existing | 16 (14) | 6 (6) | 1 (1) |
| underlayment | `synthetic` | existing | 27 (24) | 7 (6) | 2 (2) |
| | **Total** | | **2763 (2489)** | **89 (88)** | **60 (53)** |

"Priced" = has a numeric shelf price. Type ids and projects follow `materials-taxonomy.js`; types marked proposed do not exist there yet.

## Counts per kind (Home Depot #4301 / Menards #3064 / Menards reference)

| Kind | Type | Kind status | HD #4301 | Menards #3064 | Menards ref |
|---|---|---|---|---|---|
| `dripEdge` | `dripEdge` | existing | 33 | 5 | 0 |
| `rakeTrim` | `dripEdge` | existing | 6 | 6 | 0 |
| `chimneyFlashing` | `flashing` | proposed | 2 | 0 | 2 |
| `kickoutFlashing` | `flashing` | proposed | 10 | 0 | 1 |
| `pipeFlashing` | `flashing` | proposed | 96 | 0 | 12 |
| `rollFlashing` | `flashing` | proposed | 48 | 0 | 12 |
| `stepFlashing` | `flashing` | proposed | 10 | 0 | 6 |
| `wallFlashing` | `flashing` | proposed | 18 | 0 | 0 |
| `shingleCap` | `hipRidge` | existing | 23 | 6 | 0 |
| `metalCap` | `metalCap` | existing | 7 | 4 | 0 |
| `roofScrew` | `nails` | proposed | 28 | 0 | 0 |
| `roofingNail` | `nails` | proposed | 0 | 0 | 0 |
| `nonRoofItem` | `other` | proposed | 45 | 0 | 0 |
| `unidentified` | `other` | proposed | 0 | 0 | 5 |
| `closure` | `ridgeVent` | existing | 14 | 1 | 0 |
| `ridgeVent` | `ridgeVent` | existing | 21 | 5 | 0 |
| `powerVent` | `roofVents` | proposed | 113 | 0 | 0 |
| `soffitVent` | `roofVents` | proposed | 82 | 0 | 0 |
| `staticVent` | `roofVents` | proposed | 121 | 0 | 0 |
| `turbineVent` | `roofVents` | proposed | 55 | 0 | 0 |
| `gutterSealant` | `sealants` | proposed | 6 | 0 | 0 |
| `roofAdhesive` | `sealants` | proposed | 16 | 0 | 0 |
| `roofCement` | `sealants` | proposed | 33 | 0 | 0 |
| `roofCoating` | `sealants` | proposed | 88 | 0 | 0 |
| `roofFabric` | `sealants` | proposed | 9 | 0 | 0 |
| `roofSealant` | `sealants` | proposed | 16 | 0 | 0 |
| `starter` | `starter` | existing | 22 | 4 | 0 |
| `valley` | `valley` | existing | 28 | 9 | 5 |
| `gutterApron` | `gutterApron` | existing | 2 | 3 | 0 |
| `gutterGuard` | `gutterGuards` | proposed | 173 | 0 | 0 |
| `downspout` | `gutterSystems` | proposed | 206 | 0 | 0 |
| `gutter` | `gutterSystems` | proposed | 70 | 0 | 0 |
| `gutterFitting` | `gutterSystems` | proposed | 294 | 0 | 0 |
| `gutterHardware` | `gutterSystems` | proposed | 147 | 0 | 0 |
| `splashBlock` | `gutterSystems` | proposed | 38 | 0 | 0 |
| `architectural` | `architectural` | existing | 75 | 10 | 10 |
| `cedar` | `cedar` | existing | 0 | 4 | 0 |
| `undercourse` | `cedar` | existing | 0 | 1 | 0 |
| `corrugated` | `corrugated` | existing | 68 | 0 | 0 |
| `plasticPanel` | `plasticPanels` | proposed | 54 | 0 | 1 |
| `panel` | `ribbed` | existing | 45 | 0 | 0 |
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
| `fixedSkylight` | `skylightUnits` | proposed | 46 | 0 | 0 |
| `ventedSkylight` | `skylightUnits` | proposed | 25 | 0 | 0 |
| `solarTube` | `solarTubes` | proposed | 29 | 0 | 0 |
| `gutterTool` | `roofTools` | proposed | 49 | 0 | 0 |
| `roofTool` | `roofTools` | proposed | 145 | 0 | 0 |
| `fascia` | `fascia` | proposed | 8 | 0 | 0 |
| `soffit` | `soffit` | proposed | 53 | 0 | 0 |
| `baseSheet` | `felt` | existing | 2 | 1 | 0 |
| `felt` | `felt` | existing | 3 | 4 | 0 |
| `flashingTape` | `flashingTape` | existing | 74 | 0 | 0 |
| `iceWater` | `iceWater` | existing | 16 | 6 | 1 |
| `synthetic` | `synthetic` | existing | 27 | 7 | 2 |

## Studio types that had `kinds: []` and what now fills them

- `rollRoofing`: `rollMembrane`, `rollMineral`, `rollSmooth` (13 HD products)
- `tileSlate`: no product on either supplier list (0 HD products) (the taxonomy kinds `tile`, `slate` are proposed in mapping.json, but Home Depot #4301 lists no clay/concrete tile or slate roofing)
- `flashing`: `chimneyFlashing`, `kickoutFlashing`, `pipeFlashing`, `rollFlashing`, `stepFlashing`, `wallFlashing` (184 HD products)
- `roofVents`: `powerVent`, `soffitVent`, `staticVent`, `turbineVent` (371 HD products)
- `nails`: `roofScrew` (28 HD products)
- `sealants`: `gutterSealant`, `roofAdhesive`, `roofCement`, `roofCoating`, `roofFabric`, `roofSealant` (168 HD products)
- `gutterSystems`: `downspout`, `gutter`, `gutterFitting`, `gutterHardware`, `splashBlock` (755 HD products)
- `gutterGuards`: `gutterGuard` (173 HD products)

**Proposed new kinds:** `rollMineral`, `rollSmooth`, `rollMembrane`, `plasticPanel`, `stepFlashing`, `pipeFlashing`, `chimneyFlashing`, `rollFlashing`, `wallFlashing`, `kickoutFlashing`, `staticVent`, `turbineVent`, `powerVent`, `soffitVent`, `roofScrew`, `roofCement`, `roofCoating`, `roofSealant`, `roofAdhesive`, `roofFabric`, `gutterSealant`, `gutter`, `downspout`, `gutterFitting`, `gutterHardware`, `splashBlock`, `gutterGuard`, `fixedSkylight`, `ventedSkylight`, `solarTube`, `skylightFlashing`, `skylightAccessory`, `soffit`, `fascia`, `roofTool`, `gutterTool`, `unidentified`, `nonRoofItem`.

**Proposed new types (no studio type fits):** `plasticPanels` (Plastic & polycarbonate panels), `skylightUnits` (Skylights), `solarTubes` (Solar tubes), `skylightParts` (Skylight flashing & parts), `soffit` (Soffit), `fascia` (Fascia), `roofTools` (Roofing & gutter tools). Proposed projects: `skylights`, `trim`, `tools`. Until accepted, the studio sorts unknown kinds into Roof accessories > Other.


