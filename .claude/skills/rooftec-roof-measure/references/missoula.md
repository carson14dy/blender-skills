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
