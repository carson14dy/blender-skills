# Missoula lidar search (Rooftec office, 2238 42nd St), checked 2026-12-09

**Short answer: no lidar point file for the office is public anywhere I can reach, and nothing newer than 2019 covers it yet.** The 2019 points exist (Montana DNRC
project, 8 pts/m²) but the state hands them out by request. Nobody was contacted; the request is written out below for the owner.

## (a) Is any flight newer than 2019 over the office? No.

Test: every project polygon from the state lidar inventory (`mslgis.mt.gov/.../GEOINFO/LidarInventory/MapServer/2`, 228 projects, polygons in EPSG:4326) and every Montana work unit of
the USGS WESM index (`index.nationalmap.gov/.../3DEPElevationIndex/MapServer/24`, 55 units), point-in-polygon at the state address point (46.8294329, -114.0348359), with the
distance in km to the nearest edge when outside. Reproduce: `python3 scripts/lidar_coverage.py --out office/lidar_coverage.json` (both indexes; result committed) and `scripts/ept_probe.py` (EPT); fields named, no owner data.

| Project | Year / QL | Status | Contains the office? | Distance if outside |
|---|---|---|---|---|
| `MISSOULA_2019_ClrkFrkBttrtRvr` | 2019 (Apr–Jun) / QL1, 8 pts/m² | Completed | **yes** | – |
| `MT_Statewide_Phase6_D24 QL2` | 2024–25 / QL2 | **In Progress, expected Sep 2026** (still "In Progress" on 2026-12-09) | **yes, the state polygon covers it** (19,692 sq mi; −114.48 to −104.04, 44.99 to 48.02) | – |
| `MISSOULA_2021_Phase3_1` (USGS `MT_Statewide_P3_1_B21`, QL2, 2021-09 to 2022-10) | 2021–22 | Completed | no, a hole over the valley | 2.8 km |
| `MISSOULA_2021_Phase3_4_QL1` (`MT_Statewide_P3_4_B21`, QL1) | 2021–22 | Completed | no | 7.8 km |
| `MISSOULA_2017_LoloCrk` | 2017 / QL1 | Completed | no | 3.9 km |
| `MISSOULA_2012_SwanClrwaterBttrt` | 2012 | Completed | no | 6.9 km |
| `MT_RavalliGraniteCusterPowder_3_2019` (QL2) | 2019–20 | Completed | no | 12.1 km |
| `MT_StatewideP4_1_B22` (Phase 4, 2022) | 2022 | Completed | no | 32.8 km (all other Phase 4 units farther) |
| Phase 5 (`MT_Statewide_P5_*_D23`, 2023) | 2023 | Completed | no | more than 79 km (its western edge is −111.8°) |
| Phase 6 published units `MT_StatewideP6_1/2/3_D24` (2024–25) | 2024–25 | "Expected to meet" | no (east and north-west Montana only) | – |

No 2022 "Statewide_2022_Phase4" or 2025 "Phase5" unit contains the office; the only newer flight that will is **Phase 6**, which the state lists as in progress with no
download. Check once a month: `GEOINFO/LidarInventory/MapServer/2`, field `CollectionStatus` for `MT_Statewide_Phase6_D24 QL2`, and the USGS S3 index
`prd-tnm.s3.amazonaws.com/?prefix=StagedProducts/Elevation/LPC/Projects/MT_Statewide_Phase6_D24/` for a fourth work unit (only P6_1 to P6_3 exist today).

## (b) Do the 2019 points exist publicly? No.

| Place | Result |
|---|---|
| State FTP project folder `ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/Projects/MISSOULA_2019_ClrkFrkBttrtRvr/` | `BuildingFootprints.zip`, `Metadata.zip`, `LocationData/` (Breaklines, ProjectBoundary, TileIndex zips), `Mosaics/` (DSM 8.2 GB, Intensity 2.2 GB, Hillshade, HFDEM, CHM). No LAS or LAZ. Inventory fields: DSM, Intensity, BuildingFootprints "Available for Download", Contours "Request Only" |
| USGS 3DEP EPT `usgs-lidar-public` | no Missoula 2019 project; `MT_Statewide_P3_1/4_B21` have only coarse nodes over the office |
| USGS LPC staging (`prd-tnm` S3; the rockyweb site answers 429) | listing of `StagedProducts/Elevation/LPC/Projects/MT_*` has 15 Montana projects, none is Missoula 2019 |
| OpenTopography catalog API (`otCatalog`, point-cloud products, a box around the office) | 0 datasets |
| NOAA Digital Coast | coastal and Great Lakes holdings; no Montana inland project expected; not searched further (the htdata directory answered 403) |

The mosaics are all 3 ft (DSM) or 1 m (intensity); see `office/RESULTS.md`, "Finer than 3 ft?".

## The request (for the owner to send; we do not contact anyone)

Ask the Montana State Library (the data steward of the MSDI lidar inventory; use the contact route on the project's metadata page,
`mslservices.mt.gov/Geographic_Information/Data/DataList/datalist_Details.aspx?did={354b7afe-64b2-4d63-aa79-e6f8e01787d0}`, not any person's address) for the point cloud:

```
Project:      MISSOULA_2019_ClrkFrkBttrtRvr  (Montana DNRC floodplain lidar, Quantum Spatial, Inc; collected April to June 2019;
              QL1, 8 pts/m2, vertical RMSE 0.029 m, horizontal 0.49 m; tile acquisition date 2019-05-23)
Tiles:        CFB_03638   (EPSG:6514 metres: E 253746 to 254432, N 296266 to 296951; contains the building: E 254404, N 296634)
              CFB_03639   (E 254432 to 255118, same N; the building's east edge is about 28 m from this tile's edge)
              The state "Project Tiles" layer (GEOINFO/LidarInventory/MapServer/0) and LocationData/TileIndex.zip carry these ids; tiles are 686 m squares.
Format:       LAZ as delivered (all returns, with classification, intensity, GPS time, scan angle), horizontal EPSG:6514 / NAD83(2011), vertical NAVD88
              (ftUS or m, as delivered; state which)
Also:         the delivery report (the inventory's ReportLink) if not public.
Use:          measuring a roof on the requester's own commercial building; clip to the building is enough if a full tile is a burden
              (a 100 m x 100 m window around E 254404, N 296634).
```
Size estimate (not measured): a 686 m tile at 8 pts/m² is about 3.8 million points, roughly 15 to 60 MB as LAZ.

## What it would be worth

With 8 pts/m² real points the roof planes could be fitted to a few millimetres of height and the eaves and ridge to about 0.15 to 0.25 m (point spacing 0.35 m),
against the 3-ft raster's 0.9 m cells: pitch to about 0.1 per 12, edges to the order of 6 to 10 in. That is the one source that could reach the owner's "within 6 in".
