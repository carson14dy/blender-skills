# Other sources for the Rooftec office roof (2238 42nd St, Missoula MT)

See also `lidar-search.md` (is there any point cloud, and the request text for the 2019 tiles) and `imagery-catalogue.md` (every dated public image found).

Worker H (alt-sources lane), checked live on 2026-12-09 from the cloud session. $0, no login, no key, no bot-wall workaround, no
contact with anyone. Every ArcGIS query names its fields; no owner, taxpayer or contractor field was requested. No image or lidar
tile is committed (they sit in the git-ignored `handoffs/alt-sources/cache/`). Observations are in `office/obs.csv`
(`pm.py obs import` format, checked by the real `pm.py` and by `scripts/obs_check.py`), and each source against the desk estimate
is in `office/RESULTS.md`.

Status words: **works** = reached and gave something usable; **works, low value** = reached, adds little; **blocked** = refuses or
is walled; **needs a key** = a free key or token would unlock it; **empty** = reached, nothing for this building.

| # | Source | Status | What it gave | σ / how it is used | Licence and credit line |
|---|---|---|---|---|---|
| 1a | Montana State Library lidar inventory, 2019 Missoula flight (`MISSOULA_2019_ClrkFrkBttrtRvr`, QL1, 8 pts/m², Apr–Jun 2019) | **empty (no points); nothing finer than 3 ft** | DSM mosaic `.tfw` = 0.9144 m, intensity 1.0 m, REM at the office 0.9144 m; zips are single deflate streams (no window read). Download folder has `BuildingFootprints.zip`, `Metadata.zip`, `LocationData/` (breaklines, boundary, tile index) and `Mosaics/` (DSM 9.4 GB, Intensity 2.6 GB, Hillshade, HFDEM, CHM). **No LAS/LAZ.** The two 2021 Missoula projects have only mosaics, and their tile layer does not cover the valley | none: the 3-ft DSM the desk uses stays the best surface | State of Montana, free |
| 1b | USGS 3DEP EPT (`usgs-lidar-public`) and LPC index (`prd-tnm` S3; rockyweb returns 429) | **empty (no points)** | `ept_probe.py` walks the hierarchy over the office: `MT_Statewide_P3_1_B21` and `P3_4_B21` hold only coarse nodes (depth 5 and under, cells over 4 km), `MT_RavalliGraniteCusterPowder_*_2019` depth 1. WESM (workunit polygons) does not contain the office. Newer flights: Phase 5 (2023) spans east of −111.8°; Phase 6 (2024–25, on S3 since 2026) covers east Montana and the north-west corner (−112.9 to −110.8°), not Missoula | none | public domain (USGS) |
| 2a | City of Missoula aerials on `tiles.arcgis.com` (2020, 2023, 2026) | **works** | 2023 tiles are native at z21 (5.1 cm/px ground), leaf-off, sharp: used for the independent outline trace and shadows. 2020 is "March 2020, 3-inch" on its item but the grass is green and trees leafy (date doubtful; a weak cross-correlation puts it about 1 m east of 2023/2026). 2026 has no capture date on the item or service (published 2026-08-11; shadows put it between 24 Feb and 26 Mar 2026) | outline corners ±4 px = ±0.2 m; lengths ±0.29 m; area ±3.9 %. Roof lean in these frames looks like about 0.4 m per metre of height (the side face of the chimney), so ground shadows of eaves/ridge are not usable | "Aerial: City of Missoula 2020 / 2023 / 2026" (City of Missoula GIS Services; "not a survey product") |
| 2b | NAIP 2021-08-29 via USGS `USGSNAIPPlus` ImageServer (0.6 m) | **works, low value** | One real tile (`m_4611416_ne_11_060_20210829`); exportImage returned a 400×400 window | outline trace σ 0.8–1.5 m: worse than the city aerials, not used | public domain (USDA FSA APFO) |
| 2c | NAIP 2023 (Montana State Library tile index, `SrcImgDate` 2023-10-19, 0.6 m) | **works via 2e** | Date confirmed by the state tile index; the state ImageServer on `gisservice.mt.gov` answered 503 on 2026-12-09, but the same flight is on Planetary Computer | – | public domain |
| 2d | Esri World Imagery Wayback, all 199 releases swept (`wayback_catalog.py`) | **works, low value** | The 199 releases carry only **7 real captures** over the office: 2011-07-10 (0.30 m; in 97 releases), 2018-08-13 (0.31 m, 40), 2021-06-18 (0.5 m, 30), 2023-06-22 (0.46 m, 12), 2024-09-19 (0.31 m, 4), 2025-05-27 (0.34 m, 9), 2025-10-06 (0.31 m, 7). Release-to-release tile changes I counted earlier as 12 images were reprocessing of those 7 | σ ≥ 0.5 m: checks and colour only, never traced (building lean) | Esri terms: imagery © Esri and its data providers; attribute, no bulk use |
| 2e | NAIP on the Microsoft Planetary Computer STAC (`naip_stac.py`) | **works** | 8 flights over the office: 2011-09-10 (1 m), 2013-07-09 (1 m), 2016-08-16 (1 m), 2017-10-15 (0.6 m), 2019-09-15 (0.6), 2021-08-29 (0.6), 2023-10-19 (0.6), **2025-09-20 (0.3 m)**. Search and a bbox export (`/api/data/v1/item/bbox/...png`) need no key or token | 0.3 m NAIP 2025: outline σ about 0.5 m, leaf-on; no better than the City 5 cm images | public domain (USDA FSA); "USDA NAIP, via Microsoft Planetary Computer" |
| 2f | Other City / County / state imagery services | **works (City), none (County), unreachable (state)** | The City org publishes only the 2020, 2023 and 2026 tile services. The County has no imagery service. The state's 12 NAIP ImageServers (2005 to 2025 provisional) and the 1990s DOQQ all answered 503; 2005 and 2009 exist only there | – | see `imagery-catalogue.md` |
| 3 | Shadow method on the dated aerial | **works for small features only** | 2023-04-15: sun az 213° ± 5°, el 48.8° ± 1.3° ⇒ about 15:02 MDT. Chimney 1.27 m (4.2 ft) and vent 1.22 m (4.0 ft) above the roof, each ± 0.35 m. 2026 aerial: az 142°, el 33° ± 7°, i.e. 24 Feb – 26 Mar 2026, about 10:36–11:50 local | h = L (tan el + g·u) on the roof plane; Monte Carlo σ. Ridge and eave heights from ground shadows: **not usable** (lean ≈ shadow offset ≈ 1 m) | public data, own analysis |
| 4a | Montana Cadastral API `api/Dwelling` | **works** | First floor 1,288 ft², full basement 1,288 (finished 1,200), garage 528, deck 320, porches 25 + 48, 1 stack with 2 openings, 1.0 story, built 1965, remodel 2021, gable, asphalt shingle, foundation concrete. **No sketch vectors, no roof pitch code.** | assessor areas σ 15–20 % (definitions vary, record likely stale after 2021 remodel) | Montana State Library cadastral; fields named in `cadastral_dims.py` only |
| 4b | Montana Cadastral API `api/v1/Buildings` | **works, low value** | Only a 840 ft² concrete paving item (width/length 0) | – | as above |
| 4c | Missoula County CAMA / ORION viewer | **not queried** | Not searched for an endpoint: the state API above serves the same Department of Revenue CAMA data, and the county viewers return owner names | – | – |
| 5 | City of Missoula permits: `AddressesWithPermits_mso` FeatureServer (Accela export, public, Query only) | **works** | 6 permits at the address. Residential Construction applied 2021-12-17, inspections complete 2022-03-10, text has re-roof / shingle words (no squares in the text): supports the owner's 2022 re-roof. Electrical applied 2026-08-13, status Issued, text has roof and solar words (the owner says no panels are on the roof yet: a planned install or not a roof array). Residential Construction 2015 (deck, expired). Valuation is not in this layer | dates exact; no area. Free text mined in memory for words and numbers only, never stored | City of Missoula |
| 6a | OSM building way (through Overture Maps 2026-11-18.0) | **works** | 2,796 ft², 9 corners, way edited 2020-08-22 | σ 10 % of area | ODbL; "© OpenStreetMap contributors" |
| 6b | Microsoft Global ML Building Footprints, release 2026-02-03 | **works** | 2,555 ft², height 4.78 m (the same height Overture carries) | area σ 10 %, height σ 1.5 m | ODbL; "Microsoft ML Building Footprints" |
| 6c | FEMA / ORNL USA Structures | **works** | 2,591 ft², Single Family Dwelling, no height | area σ 10 % (likely correlated with 6b) | public domain; "FEMA, ORNL USA Structures" |
| 6d | City of Missoula building footprints layer | **not found** | No public city footprint layer turned up in an ArcGIS Online search; the state lidar footprint (2019) is the one the lane uses | – | – |
| 7a | Panoramax (open street-level imagery) | **empty** | Nothing within 5.5 km of the office; the only hits in a 0.15° box (about 11 × 17 km) are 2 pictures (CC-BY-SA, 2023-10-21) | – | CC-BY-SA per picture |
| 7b | Wikimedia Commons geosearch | **empty** | 0 files within 1 km | – | per file |
| 7c | Mapillary | **needs a key** | `graph.mapillary.com/images` needs a client token. If the owner adds one: register a free app at mapillary.com/dashboard/developers, send it as `Authorization: OAuth <token>` (or `access_token=`) with `bbox` ≤ 0.01° and `fields=id,captured_at,compass_angle,thumb_2048_url`; record URLs only | – | CC-BY-SA per image; credit the contributor |
| 7d | KartaView | **blocked** (known) | broken TLS certificate, not retried | – | – |
| 8a | USACE National Structure Inventory API | **empty** | returns 0 structures for a 1.5 km box around the office | – | public domain |
| 8b | USGS EarthExplorer historic aerials | **not tried** | browse-only, needs an account to download; no measurement value over 5 cm city imagery | – | – |
| 9 | Owner phone walk-around, pitch gauge, one tape | **plan written** | `office-capture-kit.md` and `photogrammetry-plan.md` | σ tape 1 cm, gauge 0.25/12 | owner's own data; CPU only, never the GPU box or Higgsfield |

Left alone, by instruction: Zillow, Trulia, Homes.com, Realtor.com, Redfin (bot walls), Google Street View (not scraped; the owner's one screenshot is
the coordinator's), Missoula County property viewer (no public owner-free API), anything needing a login.

## What each one is worth to the roof

* **Changes a number the lane reports:** the 2023 aerial trace (outline area and eave + rake length) and the cadastral deck.
* **Confirms:** the three open outlines (within the desk ±), the Microsoft height, the permit dates (re-roof 2022).
* **Adds what lidar cannot see:** chimney and vent heights from shadows; rooftop solar permit after the survey; basement and deck in the record.
* **Does not help:** raw lidar (none), street-level photos (none), NAIP, Wayback (resolution), ground shadows for ridge or eave height.
* **The only route to pitch and exact lengths is the owner:** a pitch gauge on two faces, one tape-measured edge and a phone walk-around.

## Scripts (`scripts/`, offline tests in `tests/`: `python3 -m unittest discover -s handoffs/alt-sources/tests`)

| Script | Does |
|---|---|
| `ept_probe.py` | walks a 3DEP EPT hierarchy over a point: deepest node with points (source 1b) |
| `fetch_aerials.py`, `geo.py` | tile math, City 2020/2023/2026 window fetch into the git-ignored `cache/` (source 2a) |
| `register_local.py` | pixel ↔ the measure lane's local frame by matching its `aerial.jpg` (peak 0.99) |
| `sun.py`, `shadow_height.py`, `shadow_model.py` | NOAA sun position, time of day from azimuth and a known date, date window for an undated aerial, penetration heights from shadows, forward ground shadow (source 3) |
| `outline_trace.py` | traced outline: area, perimeter, edge lengths, difference from the lane's planes; `--emit-lane-trace` writes the lane's `--trace` file |
| `cadastral_dims.py`, `permits.py` | whitelist-only readers for the cadastral dwelling and the city permit layer (sources 4, 5) |
| `footprints.py`, `footprint_features.py` | OSM / Microsoft / FEMA outlines against the lane's roof; deck, east extra and straightness per source (source 6) |
| `emit_trace_vertices.py` | the 2023 trace as 3857, 4326, local metres and pixels with σ and credit |
| `build_obs.py`, `obs_check.py` | writes `office/obs.csv`, `office/comparison.*`; offline check that `pm.py obs import` accepts the file (the real `pm.py` imported all 24 rows) |
| `lidar_coverage.py`, `naip_stac.py`, `wayback_catalog.py`, `imagery_catalogue.py` | project polygons vs the office (state + WESM); NAIP STAC search and crop; every Wayback release deduped by capture date; merged `imagery-catalogue.md` |
| `zoomtool.py` | developer helper: gridded zoom of a cached aerial for reading pixels |

Outputs: `office/obs.csv`, `office/RESULTS.md`, `office/comparison.{md,json}`, `office/trace_for_lane.json`, `office/inputs/*` (small public-data inputs, no
owner, contractor or free-text fields; scanned with `propmodel.privacy`), `office-capture-kit.md`, `photogrammetry-plan.md`.
