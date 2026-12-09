# Missoula profile: data sources and rules

Checked live on 2026-12-09 for the Rooftec office, 2238 42nd St, Missoula (committable: it is the owner's office). All sources are free, need no login and no key, and were reached from the cloud session without any contact with a person or agency. `scripts/mt_probe.py --address "<address>"` re-runs the check (23 small requests, under 10 seconds).

## Endpoints

| # | Source | Endpoint (host) | CRS | Resolution / content |
|---|---|---|---|---|
| 1 | Address to point | `gisservice.mt.gov/ArcGIS/rest/services/msdi_address_locator_geocode_v1/GeocodeServer/findAddressCandidates` | EPSG 4326 | State point addresses. The Census geocoder puts the office about 100 m away (street interpolation); do not use it. |
| 2 | **City aerial 2026** | `tiles.arcgis.com/tiles/HfwHS0BxZBQ1E5DY/arcgis/rest/services/CityOfMissoulaAerial2026/MapServer/tile/{level}/{row}/{col}` (item `15547ba3496140538227bea74a8dc4f7` on `www.arcgis.com`) | Web Mercator (3857), 256 px JPEG tiles | Levels 0 to 21 exist; level 20 is the native one: 0.149 m per Mercator pixel = **0.102 m on the ground** at 46.8 N. Level 21 is the same image upsampled. Web Mercator stretches ground distance by 1/cos(lat) = 1.46 here. Winter / early-spring leaf-off image, not corrected for building lean. |
| 3 | **Surface DSM** | `mslgis.mt.gov/arcgishosting/rest/services/GEOINFO/LidarDigitalSurfaceModel/ImageServer/exportImage` | EPSG 6514 (Montana State Plane, **metres**, NAD83(2011)), heights NAVD88 metres | **0.9144 m (3 ft) native cell**, cell edges at multiples of 0.9144 m. Ask `format=tiff&pixelType=F32&interpolation=RSP_NearestNeighbor` with a bbox on that grid and `size` = cells; the answer is a float32 TIFF PIL reads. |
| 4 | Ground DTM | `.../LidarBareEarthDigitalElevationModel/ImageServer` | same | same grid, hydro-flattened bare earth |
| 5 | Canopy height CHM | `.../LidarCanopyHeightModel/ImageServer` | same | DSM minus DTM on the same grid |
| 6 | **State lidar building footprint** | `mslgis.mt.gov/arcgishosting/rest/services/GEOINFO/LidarInventory/MapServer/3/query` | EPSG 6514 (`outSR=6514`) | Polygon per building (13 corners on the office): `AVG_HEIGHT` and `MIN_LAG` in US ft, `area_sq_ft`. Derived from the 2019 flight, horizontal accuracy 0.49 m. Flat prism, no pitch. |
| 7 | Flight facts | `.../LidarInventory/MapServer/0` and `/2` | | `MISSOULA_2019_ClrkFrkBttrtRvr`, collected April to June 2019 (tile acquisition 2019-05-23), QL1, 8 pulses per m2, vertical RMSE 0.029 m, vendor Quantum Spatial for MT DNRC. Point files are not on the state site (the project folder holds footprints, metadata and mosaics only). |
| 8 | Parcel geocode | `gis.missoulacounty.us/arcgis/rest/services/StateCadastral/State_Cadastral_Parcels/MapServer/0/query` (fields `name,taxid` only) | EPSG 4326 in | 17-digit Montana geocode |
| 9 | **County property record** | `gis.missoulacounty.us/dev/propertyinfoapi/api/propertyinfo/GetByGeocode/?geocode=...&getAll=false&getAddressAndPermit=false` | n/a | The API behind the county's public Property Information page: `Residentials[].YearBuilt`, `StoryHeight`, `RoofType` (code), `SFLA`, and `Permits[]` (type, status, issue date, description). The path says `dev`, which is what the county's own page calls; it may move. The answer also carries owner names, deeds and values: `mt_sources.keep_property_fields` drops them before anything is saved. |

Not used: `gis.ci.missoula.mt.us` (the city's own server; the proxy cannot resolve it, and the aerial is on `tiles.arcgis.com` anyway), `ftpgeoinfo.msl.mt.gov` (reachable; footprints zip and mosaics only), the Missoula County NearMap 2026 basemap (a viewer basemap with no public service), `nominatim` and the Census geocoder (reachable; less exact than #1).

## Frames

The rasters and footprints are in grid coordinates (EPSG 6514); the aerial is north-up Web Mercator. Grid north is **3.32 degrees west of true north at the office** (true north is 3.32 degrees clockwise from the grid's y axis) (`mt_proj.convergence_deg`; true azimuth = grid azimuth - 3.32). The pipeline therefore works in a local frame, x true east, y true north, metres, and `mt_sources.LocalFrame` converts all three sources into it. `mt_proj.py` is a numpy Lambert conformal conic that agrees with pyproj to 1e-10 m (the test file checks the office against pyproj's value).

## Labels

- Tier 1 label, quoted everywhere: "Desk estimate from a 2019 survey: area within about 5 to 10%, pitch within about one step in twelve".
- A building whose record shows a year built after 2019, or a new / addition / remodel permit issued after 2019, gets "survey predates this building" (flag `survey-predates-building`, severity `site-check`). A reroof permit does not (the shape is unchanged).
- Attribution: "Aerial: City of Missoula 2026. Surface model: Montana State Library lidar 2019 (3-ft). Footprint: Montana DNRC / State Library lidar building footprints. Not a survey."

## Run a Missoula address end to end (checklist)

1. `pip install numpy pillow "shapely>=2.1"` (once). `python3 scripts/mt_probe.py --address "<address>"` if you only want to know whether every source answers.
2. `python3 scripts/roof.py desk --address "<address>" --out <scratch>/roofs`. Exit 2 = no state footprint near the point (building newer than the 2019 flight, or outside the lidar area): trace an outline instead (below). Exit 4 = a 3DEP point-cloud town (see Towns).
3. Open `overlay.jpg`. Check that the coloured faces sit on the roof, the white ridge lines run along visible ridges, and the cyan outline hugs the roof edge. A tree-covered corner, a porch roof or a dormer the fit missed are the usual faults; draw a trace if the outline is wrong.
4. Read the flags in `takeoff.md` before the numbers. `survey-predates-building` = do not use the numbers.
5. Quote the label and the "likely range" with the squares. Never quote a desk number as measured.
6. For the studio: `roof-studio-lab/scripts/add_missoula_house.py --run <run folder> --site <site copy> --id <hashed id> --label "<job label>"`. Only the office (`missoula-office`) may be committed.
7. On site: pitch gauge on each face the form lists, tape the two edges drawn on the plan, fill in the form. Log the desk and field numbers side by side; after 8 to 10 jobs they replace this file's arithmetic with real error bars (plan section 4.2).

Privacy: the run folder's name has only the state footprint id, but `raw/geocode-*.json` holds the address and `raw/property.json` the year built and permits. Keep run folders in a git-ignored place for customer houses. The county answer's owner, deed, party and value fields are dropped before anything is saved (`mt_sources.keep_property_fields`, tested).

## Method (what `mt_desk.py` does)

All in a local frame (x true east, y true north, metres, z above the ground; ground = median DTM in a 0.5 to 3.5 m band around the building).

1. **Cells.** Raster cells whose centres are inside the outline shrunk by 0.6 m (edge cells mix roof and ground).
2. **Planes.** RANSAC with a 0.12 m tolerance, cells that touch (within 1.6 cells) kept together, least-squares refit. Planes with the same normal (2 degrees) and offset (0.12 m) that touch are merged. A plane with fewer than 8 cells (about 7 m2) is dropped and its area goes to the neighbours (`small-planes-merged`).
3. **Pitch.** `pitchDeg` from the fitted gradient; `pitchSeDeg` from the fit covariance. Rating: `good` = 20+ cells and standard error at most 0.8 deg, `fair` = 10+ cells and at most 2.0 deg, else `poor` (`weak-pitch-fit` review flag when a poor plane is over 5% of the roof). Opposite faces (180 +- 12 degrees apart) within 1 degree of each other get the cell-weighted mean pitch (`tied`).
4. **Faces.** A 0.2 m grid inside the outline is labelled with the plane of the nearest fitted cell. For each pair of neighbouring planes the border is moved onto the line where the two planes cross: convex pairs (a ridge or hip: the other plane rises above this one on this one's side) keep the lower plane, concave pairs (valleys) the higher. If the crossing line is more than 1.2 m from the border (a roof step) nothing moves and the step is flagged. Regions under 0.8 m2 merge into their neighbour.
5. **Polygons.** Regions become polygons that tile the outline exactly (`shapely.coverage_simplify`, 0.5 m), T-junctions are added, every corner is solved onto all the planes that meet there and onto the outline edge it sits on, corners that lie straight between two neighbours are dropped. Faces whose corners differ by more than 0.35 m in height get a step wall between them.
6. **Walls and edges.** Walls go under every outer edge. `planes.build_model` (the Sioux Falls code) then classifies ridge, hip, valley, eave, rake and step flashing and measures every plane and line.
7. **Outline.** The state footprint, plus `canopy_fill`: a notch in its convex hull is filled when most cells in it stand more than 1.2 m above the nearest fitted plane (a tree, not ground), up to 40 m2 (`outline-filled-under-trees`).

Constants worth knowing are at the top of `mt_desk.py` (`ERODE_M`, `RANSAC_TOL_M`, `MIN_PLANE_CELLS`, `FINE_M`, `SIMPLIFY_M`, `STEP_Z_M`) and `mt_export.py` (`OUTLINE_TOLERANCE_M` = 0.30 m, `PITCH_TOLERANCE_MIN_DEG` = 1.0).

## What the numbers are worth

- **Area range.** Outline error (0.30 m on every eave, rake and free edge) plus each plane's pitch error (twice its standard error, at least 1 degree), added in quadrature. The office: plus or minus 8.8%, all of it outline. It sits inside the 5 to 10% label but is not conservative: the state footprint is rougher than its 0.49 m RMSE suggests.
- **Footprint findings on the office (a sample of one).** The footprint is turned about 6 degrees from the roof's own axes (the DSM planes and the aerial agree with each other: faces at 13.7 and 193.3 degrees true; the footprint edges sit near 7.6), and a 6 m2 notch at the NW corner is missing under a tree. Rotation barely changes area but moves eaves by 3 to 5 ft at the ends. Aligning the footprint to the aerial by edge strength peaked at about 3 degrees and +0.5 m east and north (a 50% stronger edge response), which supports the finding but is too weak to apply automatically; it is not built.
- **Pitch.** Faces fitted on 40+ cells land within 0.2 degrees (about 0.07 in 12). The nearest-step column shows the whole-number pitch a roofer would call it. The office reads 3.5 to 3.8 in 12 against 4/12 nearest: gauge it.
- **Not measured at all:** anything built after the 2019 flight, chimneys, skylights, small dormers, a roof under dense trees that is also missing from the footprint (flagged only when the notch rule fires), and the strip of lower roof hidden under an upper roof's overhang (reported beside the range, as in Sioux Falls).

## Flags (roof.json `flags[]`)

| Code | Severity | Meaning |
|---|---|---|
| `survey-predates-building` | site-check | county record: year built after 2019, or a new / addition / remodel permit after 2019 |
| `no-property-record` | info | the county answer could not be read; a post-2019 change cannot be ruled out |
| `desk-estimate` | info | the tier label |
| `weak-pitch-fit` | review | a plane over 5% of the roof was fitted on too few cells |
| `low-slope` | review | a plane under 2 in 12 |
| `small-planes-merged` | info | roof parts under 8 cells were counted with their neighbours |
| `step-boundary` | info | two roof levels meet inside the outline; the border is only known to about 3 ft |
| `unfitted-cells` | review | over 25% of the cells sit more than 1 ft off every plane |
| `tree-over-roof` | review | over 6% of the cells stand more than 3 ft above the fitted roof |
| `footprint-height-mismatch` | review | the state's mean building height and the fitted roof disagree by over 1.2 m |
| `plan-area-mismatch` | review | the planes' plan area differs from the outline by over 3% |
| `outline-filled-under-trees` | review | a notch in the footprint was filled |
| `outline-traced` | info | a trace was used |
| `datum-shift-large` | review | aerial and state data more than 3 m apart |
| `address-not-point` | review | the geocoder did not return a point address |
| `wrong-path-for-area` | review | `--force-desk` outside the valley floor or in a 3DEP town |

## The trace file

`--trace trace.json` replaces the state footprint as the outline (the footprint is still used for the height check):

```json
{"coords": "local", "outline": [[-9.7, -2.7], [-8.5, 9.1], [7.9, 7.0], [9.6, -13.0]], "note": "who traced it and from what"}
```

`coords` is `local` (metres in this run's frame: x true east, y true north, origin at the footprint centroid; roof.json `aerial` gives x0, y0 and mPerPx so a pixel (col, row) of `aerial.jpg` is x = x0 + col * mPerPx, y = y0 - row * mPerPx), `aerial-px` (the same pixels, converted for you), `lonlat` or `merc` (EPSG 3857 metres). Trace the roof edge you can see on `aerial.jpg`. The aerial is not corrected for building height, so an edge 10 ft up can sit up to about 3 ft off; the studio draws faces on the same aerial, so they will look right even then. Use it for a notch the footprint misses, a building newer than 2019 that has no footprint, or Bonner (no footprints near the sample point).

## Frames and the aerial shift

State rasters and footprints are EPSG 6514 (metres, grid north); the aerial is north-up Web Mercator. `mt_sources.LocalFrame` converts all three, rotating by the grid convergence so azimuths come out true north. The state server reprojects NAD83(2011) to Web Mercator with a datum transformation that moves points about 1.0 m north and 1.5 m west of "NAD83 = WGS84"; the aerial agrees with the server's answer. `datum_shift` measures this per house from the footprint corners (median over every corner in 40 m) and `LocalFrame.merc_shift` applies it only to aerial coordinates. A shift over 3 m raises `datum-shift-large`.

## Towns (3DEP point clouds)

`mt_towns.route(lon, lat)` returns `desk` (valley floor), `point-cloud` (12 towns, table in the file) or `outside`. For the plan's 3DEP towns `roof.py desk` stops with exit 4. **Not built:** the point-cloud fit for Montana towns. The existing `lidar.py` is tied to the Sioux Falls city solid and the SD collection. What is needed (estimated 4 to 6 hours): an EPT reader for the Montana collections on `s3-us-west-2.amazonaws.com/usgs-lidar-public` (`MT_Statewide_P3_*_B21` for Seeley Lake, Polson, Kalispell; `MT_StatewideP4_*_B22` for Superior, Butte, Helena; `MT_Statewide_P2_*_2020` and `MT_NRCS_*_2018` for Ronan and St Ignatius), a coverage probe per town (the `bounds` in each `ept.json` are loose rectangles, not coverage), LAZ tiles for the four Bitterroot and Philipsburg towns (no streaming copy), a building outline (the state footprints do not cover every town: Butte, Helena, Ronan and St Ignatius had none near the sample points), and the building-class points binned to 0.3 m cells fed to `mt_desk.estimate` with `CELL_M` and `MIN_PLANE_CELLS` scaled. Meanwhile `--force-desk` works wherever the 3-ft raster exists: it does in the valley, Polson, Kalispell and Superior, and is 1 m elsewhere (Bitterroot towns, Butte, Helena, Ronan, St Ignatius, Seeley Lake, Philipsburg), where the 3-ft cells are really 1 m and the area label is too optimistic.

Missoula itself has no point cloud on the EPT bucket (only coarse nodes at depth 5 over the office) and the state site holds footprints, metadata and mosaics only, as plan 4.1 says. Statewide Phase 6 showed "In Progress, expected Sep 2026" on 2026-12-09, which is past: re-check `GEOINFO/LidarInventory/MapServer/2` (field `CollectionStatus`, project `MT_Statewide_Phase6_D24 QL2`) once a month and move Missoula to the point-cloud path when it is Completed and appears on the EPT bucket.

## Test fixture

`tests/fixtures/mt/cache/` holds the cached public answers for the office (footprints, DSM and DTM tiles, 25 aerial tiles, the filtered county record and the geocode): 450 KB, no owner data. `tests/test_missoula_desk.py` copies it to a temp folder and runs the whole pipeline `offline`. To refresh it: run `roof.py desk` for the office with an empty `--out`, copy `_probe/` and `mt-83288/raw/` over it, and re-run the tests (the numbers in `references/office-example/` change if the services do).
