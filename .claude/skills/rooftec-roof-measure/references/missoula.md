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
| 8 | Parcel id | `gisservice.mt.gov/ArcGIS/rest/services/msdi_cadastral_map_v1/MapServer/1/query` with `outFields=PARCELID,PropertyID,TaxYear,PropType` only | EPSG 4326 in | State MSDI parcels at the footprint centroid. `PARCELID` is 17 digits; the cadastral API wants it as 2-4-2-1-2-2-4 with dashes. The layer carries owner and mailing fields: they are never requested, and `mt_sources.check_out_fields` raises `ValueError` for a missing or `*` field list (tested). |
| 9 | **Building record** | Montana Cadastral API `svc.mt.gov/msl/cadastralapi`: `api/v1/TaxYear`, `api/Dwelling` (and `api/v1/Buildings`, `api/MarketLand` are allowed, not used yet) | n/a | `details`: `yearBuilt`, `yearRemodel`, `storyHeight`, roof type and material, `fireplaceStacks`, `sfla`; `additions`: description, area, year. No owner, deed or address fields. `mt_sources._cadastral` refuses every other endpoint (`Properties/Summary`, `Owner` and `Search` return names) and `keep_property_fields` keeps only the fields named in `DWELLING_KEEP` and `ADDITION_KEEP`. A year of 0 or an empty value is **unknown, never a date**. This replaced the county `propertyinfoapi` call, which returned owner names with the data. |

On the office the record says: built 1965, remodelled 2021, one story, gable roof of asphalt shingle, one fireplace stack, living area 1,288 sq ft, and additions of a 528 sq ft unfinished frame garage, two porches and a deck (years unknown). Remodel 2021 is after the 2019 flight, so the office carries `survey-predates-building` at severity `review`; a build year or an addition dated after 2019 is `site-check`. Permit history is not read (the cadastral API has none and the county permit layer returns contractor fields), so a reroof permit is not seen.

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

Privacy: the run folder's name has only the state footprint id, but `raw/geocode-*.json` holds the address and `raw/property.json` the filtered building record (year built, remodel, stories, roof, additions). Keep run folders in a git-ignored place for customer houses. The cadastral answers carry no owner fields, and the filter still keeps only named fields (`mt_sources.keep_property_fields`, tested with a fake payload that has owner-like extras). Run `python3 -m propmodel.privacy scan <folder>` from the property-model-pipeline skill over any folder before it is committed or packaged.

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
| `survey-predates-building` | site-check or review | cadastral record: year built or an addition after 2019 is `site-check`; a remodel year after 2019 is `review` (a reroof is a remodel) |
| `no-property-record` | info | the cadastral answer could not be read; the year built is unknown (not zero) and a post-2019 change cannot be ruled out |
| `desk-estimate` | info | the tier label |
| `weak-pitch-fit` | review | a plane over 5% of the roof was fitted on too few cells |
| `low-slope-underlayment` | review | a plane from 2 to under 4 in 12: two layers of underlayment (IRC R905.1.1) or ice and water over the whole deck; the studio counts two layers once the roof is field-confirmed and any face is still under 4 in 12 |
| `below-minimum-pitch` | review | a plane under 2 in 12: shingles are not allowed (IRC R905.2.2) |
| `steep-charge-unknown` / `steep-charge` | review | a face's pitch range includes 7 in 12 (unknown until gauged) / is over it |
| `plane-fit-rms` | review | a plane fits its cells to more than 0.10 m rms |
| `outline-regularised` / `outline-regularised-area-shift` | info / review | the outline was turned and squared; review when that moved the area over 3% |
| `step-artifacts-ignored` | info | wall-flashing pieces under 1.5 m, from a 0.35 to 0.5 m height mismatch at a junction, were not counted |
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

## Owner rules built in (value labels, ranges, provenance, unknown, warnings)

Source: the owner's Rooftec product rules, passed on by the coordinator on 2026-12-09, and the accuracy budget and Montana notes of the property-model-pipeline skill (branch `origin/claude/upbeat-franklin-at23bw`; the later Blender-Suite copy was not cloned: this session's GitHub access is limited to this repository). Credit for the ideas reused: that skill's rules (model, do not trace; every source is an observation with a sigma; owner facts override lidar and photo readings; conflict past 3 sigma; named fields only; the Montana parcel and cadastral endpoints; the region profile schema).

1. **Four value labels** on every quantity: **Draft** (outline only: the footprint area), **Inferred** (the desk estimate), **Measured** (owner-entered gauge or tape, or recomputed from them), **Illustrative** (the 3D view). `roof.json` `quantities[]` and `valueLabels`; the studio shows them in the banner, the form, the desk-against-measured table and under every List line. Only Measured prices, by one rule (`TOLERANCE` in `js/measure.js`, `tolerance_for` in `mt_field.py`): a quantity is Measured when its plus-minus meets a tolerance from any source (a tape, or a precision method checked against answer keys that sets `roof.json` `precision[quantityId] = { pct, validated: true, source }`): area within 3%, a line within 6 in or 2% of its total (the larger), a pitch from a gauge or a checked method within 0.25 in 12. Until then the quantity stays Inferred and unpriced, with the shortfall shown on its line ("area ±3.3%, needs ±3.0%: add the tapes or use the precision outline"), and is left out of the total one line at a time. Two tapes on the traced office outline leave the area at about ±3.3%, so on the office nothing prices until a precision outline or more taped edges bring it inside 3%.
2. **Unknown is never zero.** A missing value is `null` in the file and "unknown" on screen (year 0 from the county is unknown; an empty Measured cell reads "Measured unknown"); the form never fills a Measured field from the desk value.
3. **A range on every number**: `plusMinus` (half-width, about 2 sigma) and `sigma` on each quantity; "26.7 ± 2.6 squares", "pitch 3.8/12 ± 0.2" (the pitch range is the larger of 1 degree and twice the fit's standard error). Lines: the larger of 0.42 m per piece (quadrature over pieces) and a share of the total (`mt_export.LINE_PM_FRAC`: eave 25%, rake 25%, ridge 40%, hip 40%, valley 60%; the accuracy lane asked for at least a quarter, and the 90th-percentile error of this method on a Sioux Falls roof with a known answer over 16 raster placements was eave 9%, rake 19%, ridge 42%, valley 95%). Ridge, hip and valley are labelled Draft: ridge and hip trade places in a desk fit, so `line-ridgehip` prints their sum as one number (15%: median error 12%, 90th percentile 30%) and the List's ridge cap uses it. The studio applies the same floors after a field confirm. See `handoffs/reviews/measure-reviews-accuracy.md`.
4. **Warnings never block.** Every flag is inline on its face or line and in one collapsible summary (`#mfWarn`) with no dismiss control. A gauge that disagrees with the survey, or a tape far off the model, is applied as entered and raised as a CONFLICT; only a scale outside 0.5 to 2.0 is not used for the rescale (with a warning).
5. **Provenance per quantity**: source, method, units, capture date, version (`rooftec-roof-measure x.y`), computed date, `override`. Owner entries are versioned (`entries[]` with `v`, date, readings and the facing of each face) and kept apart from the fitted roof: re-running the pipeline replaces `roof.json`, never the entries; on load they are matched to faces by facing.
6. **Draft-against-measured log.** Each field confirmation appends `validationLog[]` to the project file: desk and measured for the area (with ranges), each face's pitch and each tape (with percent difference), plus the conflicts. After 8 to 10 jobs this gives the real error bars.
7. **7 in 12.** If a face's pitch range includes 7 in 12 the steep-charge tier is "unknown" until gauged (`steep-charge-unknown`); over it, `steep-charge`.
8. **Outline basis.** `outline.basis` says the lidar footprint is the roof drip edge, not the wall line, so overhang is already inside every area and length: nobody should add it again.
9. **Credits** on the 3D view, in snapshots and in the report: "Aerial: City of Missoula 2026. Lidar surface: Montana State Library 2019 (3-ft). Footprints: Montana State Library. Parcel and building record: Montana State Library cadastral. Not a survey." The Sioux Falls house keeps its own credit line.
10. **Public data requests name their fields**; owner and contact fields are never requested (see endpoints 8 and 9).

### Field confirm as fusion (`mt_field.py`, `measure.js`)

The gauge (1 sigma 0.25 in 12, the accuracy budget) and the 2019 plane fit (sigma the larger of 0.3 in 12 and twice its standard error) are two observations of one pitch. The **working value is the owner's reading** (owner facts override the fit); the pair gives a cross-check (`fused[].fusedIn12` and its sigma) and the conflict test: more than 3 sigma apart (`sqrt(0.25^2 + sigma_dsm^2)`) raises a CONFLICT. A tape (1 cm) sets the plan scale along its own edge; the desk outline there is good to about 0.15 m, so a scale more than 3 sigma from 1 is a conflict too. After the two tapes the outline's remaining uncertainty is 0.10 m on every untaped edge; the area range is that plus each face's gauge range (twice 0.25 in 12), in quadrature: about 3% on the office, against 9% for the desk estimate.

### Owner facts and the photo check

`--owner-facts facts.json` (the office's is `references/office-example/owner-facts.json`) carries what the owner knows: the street side, an attached garage whose gable faces the street, a garage roof slightly lower than the house, valleys where it ties in, chimney, flue and vent counts. They are inputs, not measurements: they tag the garage planes (`givenTag`, source "owner"), add the counted penetrations (labelled Inferred, "owner photo count, confirm on site": chimney flashing kits, flue boot or storm collar, pipe boots), and drive `photoCheck`, the table of "owner photo: matches / differs / cannot check" for ridge direction, garage gable, garage ridge height (office: house ridge 15.1 ft above ground, garage 14.4 ft, 0.7 ft lower), valleys, pitch range, stories, penetrations (the 3-ft raster cannot see them; the county shows one fireplace stack, the owner two chimneys), trees and the reroof year (county remodel 2021, owner 2022: differs). The footprint includes the attached garage; the county's living area does not (never the roof footprint).

### Region profile

`references/regions/missoula-mt.json` is the Missoula profile in the property-model-pipeline schema (endpoints and explicit field lists, `never` lists, lidar and ortho entries, the cadastral API's allowed and forbidden paths). Check it with `python3 -m propmodel.regions --check references/regions/missoula-mt.json` from that skill (it passes: 2 layers). `propmodel.privacy scan` flags the `never` lists themselves, because they name the forbidden fields; that is by design.

### Outline from the aerial traces, the area range, dimensions and tapes (office, 2026-12-09)

- **The office outline is the two aerial traces fused corner by corner** (`references/office-example/trace-fused.json`, run with `roof.py desk --trace`, coordinates `local`): the City of Missoula 2023-04-15 5 cm aerial traced by the other-sources lane (corner sigma 0.25 m) and the 2026 aerial traced by the accuracy lane (0.3 m on clear edges, 0.8 m on the two tree-hidden east edges). Fused plan 2,544 sq ft (the traces: 2,533 and 2,511; the squared state footprint: 2,776, which took in the roofless deck and a fence strip on the north and sat the garage wing about 2 m west). The desk estimate on this outline is 26.7 squares (2,669 sq ft, range 2,410 to 2,927), against 29.1 on the footprint. Both outlines stay runnable: `tests/test_missoula_desk.py` has a class for each.
- **Area range stays symmetric; `outline-includes-non-roof` and `tree-height-cells-at-outline-edge` are flags.** (A lopsided range was tried and withdrawn: a footprint errs both ways, a deck in and a tree-hidden end out.) Cells inside the outline (shrunk 0.6 m) that stand more than 0.5 m under the lowest eave are ground, a deck or a fence strip: counted in `areaRange.nonRoofPct` and flagged, not used to move the range. Tree crowns over the roof are not non-roof (the roof is under them; `tree-over-roof` covers them); crowns within 0.9 m of the outline raise `tree-height-cells-at-outline-edge`.
- **Low slope.** `low-slope-underlayment` now needs the whole pitch range under 4 in 12. When the range includes 4 in 12 the rule is `low-slope-underlayment-unknown` ("unknown until gauged"): one layer at 4 in 12 or more, two layers (IRC R905.1.1, to be checked against the adopted code) or ice and water over the deck below it, both quantities listed, neither counted. On the office three faces are unknown and the east garage face (3.5 in 12) is under 4.
- **Lidar dimensions** (`mt_dims.py`, `roof.json` `lidarDimensions`, the takeoff report): house block and garage wing length and depth at the drip edge, from the fitted outline (+-2.3 ft) and, separately, from the 3-ft cells that sit on the block's own roof planes (+-3 ft; the surface convention, cell maximum or value at the cell centre, is not documented, so half a cell is added and carried in the range); eave height above grade per side (eave plane minus the 2019 bare earth 1 to 3 m outside the wall, +-1 ft; the office reads about 16 ft north, 10 ft south); front-to-back ground drop; garage ridge below the house ridge (0.7 ft); chimney height above the roof from the shadow method (1.4 +- 0.5 m, Draft: the raster cannot see a chimney). Tapes are a check on these, not an input.
- **Field tapes** are full wall runs, corner to corner on the outline (the tool picks the longest eave and the longest eave or rake at least 45 degrees away from it); `fieldConfirm.tapesAre` is `check`. Tapes are an optional check; what unlocks a price is the tolerance rule in owner rule 1, not the tapes.
- **Owner facts F5 to F11** are in `owner-facts.json` as `facts[]` (source "owner, 2026-12-09") and as photo-check rows: one flat north wall with one north face and one eave line (matches; eaves 16 ft north, 10 ft south), the deck is not roof (matches: 19 low cells where the footprint and the traces differ), the east wall straight (**differs**: both traces and the raster put the garage's east eave 4.5 m, 15 ft, past the house block's east edge; kept as measured and flagged, not forced), steps, door and condenser (job-site notes), no solar panels (cannot check; the 2026-08 electrical permit is not panels).
- **Outline squaring** snaps an edge only within 8 degrees of an axis (was 15) and is refused when it would change the area by more than 8% (was 15%); a 10-degree bay keeps its angle (`RegularizeAngledWalls`).
- **Shared fits.** When the outline splits a face, the model planes that came from one fitted plane share its cells (`shared`), so the pitch rating and plus-minus do not count the same cells twice.
- **Planar GLB** (`measure.js` `buildGlb`): a corner shared by faces is the exact intersection of their planes (eave line fixed, each face tilted to its working pitch); `scenes[0].extras.approxCorners` counts any that had to be least-squares. The test re-measures the built GLB: four distinct face normals, typed pitch within 0.01/12, area equals plan over cos(pitch) within 0.1%.

