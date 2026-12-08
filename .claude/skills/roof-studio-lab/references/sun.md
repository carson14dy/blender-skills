# Sun and solar feature

Data is built ahead of time by Python (the artifact's content security policy stops the page from calling
any other website); the page computes everything else in the browser. UI home: the **Sun** section of the
Project tab (the studio's own sun controls already live there and the sun lights the main 3D view).

## Step 1 - exact location: `scripts/sun/locate.py`

```bash
python3 .claude/skills/roof-studio-lab/scripts/sun/locate.py --house-id 1601-s-discovery-ave --keep-address \
  --address "1601 S Discovery Ave, Sioux Falls, SD 57106" --site handoffs/studio-lab/site \
  --check-site-json handoffs/studio-lab/site/lab/data/site.json
```

Writes `lab/data/sun-<house-id>.json`: lat, lon, ground elevation (NAVD88 m), IANA time zone, UTC offsets in
January and July, the sources with licences, and a cross-check against `site.json`.

- Geocoder: US Census (public domain). It interpolates along the street's address range, so the point is
  10-50 m off the building and no accuracy figure is published; the demo house is 28 m from the surveyed
  origin, which moves the sun by under 0.001 degrees. Use `--lat/--lon` when a better point is known.
- Elevation: USGS EPQS (public domain), 1 m 3DEP DEM. At a street-side geocode point it can differ by
  about 0.5 m from the building origin; irrelevant for sun angles.
- Time zone: `timezonefinder` (MIT, offline) when installed, else the US National Weather Service points
  API (public domain; official county-based boundaries). There is no longitude table: the Dakotas' Central
  and Mountain line follows counties (Minot, Bismarck and Williston are Central). `--tz` overrides both.
  `scripts/sun/test_timezone.py` checks Sioux Falls, Pierre, Rapid City, Minot, Bismarck, Williston,
  Missoula, Coeur d'Alene and Boise.
- `--grid-crs EPSG:32100` (or `UTM:14` ...) records the grid convergence for the model's fitting projection;
  `--check-site-json` also copies `modelHeadingDeg` into the file, which the page uses for true north.
- Privacy: the address is written to the JSON only with `--keep-address` (demo house only). The Census
  service does receive the address, so run it for a customer only with their consent, and never commit
  that customer's output.
- Polite: 3 requests per house, 1 s apart, cached in `$LAB_CACHE/sun`. No keys.

## Step 2 - moving sun (page code)

- `js/solar.js`: NOAA's solar position and sunrise/sunset equations, house-local clock time through `Intl`
  (DST for any date), the terrain horizon test and the model-frame helper. No dependencies, so node runs it too.
- `js/sun-ui.js`: the Sun section of the Project tab: latitude, longitude, time zone, date, a time slider,
  **Now**, **Play the day**, the readout and a day chart (sun path against the terrain horizon). The slider
  steps in UTC minutes after local midnight, so a clock-change day is 23 or 25 hours long.
- `js/app.js` lights the scene from it (`updateSun`); `js/render.js` only maps azimuth and elevation to the
  model frame. The old "solar time" formula is gone; saved projects with `sun.clock` absent are read as solar
  time and converted.
- **True north.** `Solar.modelFacing(facing, headingDeg)`: the model's bearing = true bearing + `modelHeadingDeg`
  (site.json; sign checked against the tile transform in lab.js). `modelHeadingDeg` already has the grid
  convergence removed, so nothing is tied to Sioux Falls. `scripts/sun/gridconv.py` gives the convergence for any
  UTM zone or Lambert state plane (Montana EPSG:32100 at Missoula: -3.28 deg; Sioux Falls UTM 14: 1.4999,
  the value in site.json). Note `align_house.py` itself is Sioux Falls only (it needs the city's 3D solids and
  EPSG:32164): a Missoula model needs its own fit, then `modelHeadingDeg = fitRotationFromGrid - convergence`.
- **Tests** (`scripts/sun/run_tests.sh`, no browser): `test_solar.mjs` compares the page's code with
  `reference/sun-reference.json`: NOAA's published sunrise, sunset and solar-noon tables for every day of 2026
  in Sioux Falls and Missoula, US Naval Observatory altitude/azimuth at 36 instants and sunrise/sunset on 12
  days, the NREL SPA test case, and both 2026 clock changes against Python's zoneinfo. Rebuild the reference
  with `make_reference.py` (about 50 polite requests, cached). The browser test `test_sun_ui.js` needs the
  harness server (`serve.py`) and `NODE_PATH=$(npm root -g)`.
- Every number on screen is labelled "Calculated" and "Estimate only, confirmed on site".

## Step 2b - terrain horizon: `scripts/sun/horizon.py`

```bash
python3 .claude/skills/roof-studio-lab/scripts/sun/horizon.py --house-id 1601-s-discovery-ave --site handoffs/studio-lab/site
```

Merges a `horizon` block (360 elevations, one per degree from true north, plus the distance of the limiting
ground) into `sun-<house-id>.json`. Data: USGS 3DEP bare-earth elevation through the National Map
ImageServer in three requests (0-3 km at 10 m, 3-12 km at 30 m, 12-40 km at 100 m). Curvature and average
refraction (k = 0.13) are included, four sub-rays per degree keep narrow ridges, and the floor is 0 deg.
Bare earth only: trees, buildings and neighbours are not in it (the demo house, flat Sioux Falls, comes out at
0.23 deg at most). `test_horizon.py` checks the geometry on synthetic terrain. The page blocks the direct sun
when the sun's upper limb is below the profile (a flat horizon keeps NOAA's 0.833 deg convention exactly).
Re-running `locate.py` keeps the horizon block. The ImageServer answers 502 now and then; the script retries.

## Step 3 - sunlight per roof face (cloudless day)

Page code: `js/irradiance.js` (maths, no dependencies, node-testable) and `js/solar-ui.js` (the "Sunlight by roof
face" section under Sun: ranking, monthly chart, optional roof colour overlay). Data: `scripts/sun/clearsky_ref.py`
adds `clearSkyRef` (NASA POWER's monthly clear-sky GHI, DNI and diffuse climatology, 2001-2025, 1 request) to the sun
file.

- **Clear sky:** Ineichen-Perez (2002) with Perez's enhancement, Kasten-Young airmass, pressure from the site's
  elevation. The monthly Linke turbidity is **fitted in the browser** so the modelled daily clear-sky GHI equals POWER's
  (at POWER's own grid-cell elevation, then used at the house's elevation: Missoula's valley floor comes out 2-5 %
  below the mountain-average cell). POWER's DNI and diffuse are then compared, not fitted: Sioux Falls direct beam
  +3 % on average (-3 to +11 % by month); diffuse is 7-38 % lower than POWER's, so the sun/sky split is uncertain.
  Without `clearSkyRef` a typical turbidity table is used and the screen says "not calibrated".
- **On a face:** Hay-Davies transposition, ground albedo 0.2, no incidence-angle loss. A face's tilt and true bearing
  come from its RoofPlane normal, the model's front bearing and `modelHeadingDeg` (true north). Direct sun and its
  circumsolar part are cut while the sun is behind the terrain horizon; sky diffuse is scaled by the horizon's
  sky-view factor.
- **Time:** 12 Klein representative days x 10-minute steps, monthly kWh/m2 = daily x days in month (within 0.4 % of
  summing all 365 days). Every figure is "Cloudless day, not a forecast"; the yearly sum is an upper limit and is
  labelled so. Weather comes in step 4.
- **Near-field shading hook (later step):** each face carries a per-month `shade` multiplier (1 = none) and keeps the
  unshaded `base`. When the sun file gets `shading: { source, year, faces: { "<plane index>": [12 factors] } }`, the
  factors multiply in and the label becomes "Includes tree shading (lidar, <year>)". Until then the screen says trees and
  neighbours are NOT counted. The 3D view stays clean: the overlay is an optional toggle, off by default, and is not an
  `RT_layer_*` mesh (never exported or counted).
- **Tests:** `test_irradiance.mjs` (in `run_tests.sh`): airmass and extraterrestrial values, GHI = DNI cos z + DHI,
  calibration fit, Haurwitz cross-check (1.5 %), symmetry, best tilt 30-40 deg, Klein vs all days, terrain, shading hook,
  plane orientation, and the ratios to NREL PVWatts v8 (`reference/pvwatts-sioux-falls.json`, all-sky: the monthly
  tilted/horizontal ratio matches within 6 % April-September and is higher in winter, as a cloudless sky should be).
  Browser: `test_solar_ui.js`.
