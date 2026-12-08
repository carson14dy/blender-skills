# Roof Studio Lab

A copy of Roof Layer Studio, merged with the latest studio build, with a Lab tab that tests four free tools on the studio's measured house: model-viewer (AR), the three.js WebGPU renderer, 3d-tiles-renderer (neighbourhood from City of Sioux Falls 3D solids) and Spark (Gaussian splats from USGS 3DEP lidar coloured with NAIP 2025).

- Live page (private to the owner): https://claude.ai/artifact/588SfLYHjaPoa6Wd2eGKak
- `site/`: a full backup of the published page (51 files), ready to republish.
- How to use, test, rebuild, merge and publish it: the `roof-studio-lab` skill in `.claude/skills/roof-studio-lab/`, whose `scripts/` hold the data-build tools and the CSP test harness.
- Findings, verdicts and ranked project improvements: `reports/Studio lab tool tests.md`.

Credit: Contains data from the City of Sioux Falls, CC BY 4.0. Lidar: USGS 3DEP. Imagery: USDA NAIP 2025.

## Supplier directory (Missoula region, 2026-12-08)

The Materials tab opens on a region switch: **Missoula, MT** (default) or **Sioux Falls, SD** (the existing priced Menards and Home Depot catalog, unchanged). Missoula shows the supplier directory from `site/catalog/suppliers/missoula.json` (47 suppliers, built by `handoffs/suppliers-mt/scripts/export_lab.py`): city dropdown (unincorporated places marked), 30/50/100 mile radius, centre choice (Office default, Missoula city centre, job point), total and semi badges with missing items, logos, a delivery placeholder and a self-haul figure. Code: `site/js/supplier-directory.js`, `site/css/directory.css`; hooks in `site/js/supplier-ui.js` and `site/js/app.js`. Prices are not set for Missoula yet. The test harness part is `run_all.js suppliers`.

### Satellite map (step 3)

The directory map is MapLibre GL JS 5.24.1 (BSD-3, pinned, jsDelivr) over imagery shipped in the site: `site/map/` (4.4 MB: USGS The National Map `USGSImageryOnly` tiles z5 to z10 for the 100-mile area, z11 around Missoula, Kalispell and Helena, z12 around Missoula, as base64 JPEG packs read through a custom `usgs://` protocol; Census TIGER state, county and highway lines; Census place names). Add-on: opengeos `maplibre-gl-layer-control` 0.18.3 (MIT) for layer toggles; its stylesheet and MapLibre's are local copies in `site/css/`. The dot map stays as a fallback. For live tiles when running locally, change `MAP_CONFIG.tiles` in `site/js/supplier-map.js`. Rebuild the data with `handoffs/suppliers-mt/scripts/build_map.py`. "Open in GeoLibre": `site/geolibre/missoula-suppliers.geolibre.json` (button in the directory) and `handoffs/suppliers-mt/geolibre/`.
