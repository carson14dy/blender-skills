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

## Step 4 - real weather history: `scripts/sun/weather.py`

```bash
python3 .claude/skills/roof-studio-lab/scripts/sun/weather.py --house-id 1601-s-discovery-ave --site handoffs/studio-lab/site
```

Writes `lab/data/weather-<house-id>.json` (about 10 KB without NSRDB, a little more with it): monthly numbers only, each
block with its source, licence and date stamp. Sources, NSRDB first:

| Source | What | Needs |
|---|---|---|
| NREL/NLR **NSRDB** GOES Aggregated v4 (4 km) | hourly GHI/DNI/DHI, clear-sky GHI/DNI/DHI, temperature, last N full years (default 25; the service's own data query confirms 1998-2025 exist) + its typical year | the free key (the proxy adds it; send the placeholder `proxy-injected`) **and an `email` parameter** |
| **NASA POWER** (about 0.5 degree) | 2001-2025 climatology, and daily values for the last 5 full years + year to date: all-sky/clear-sky GHI/DNI/diffuse, cloud amount, UV index, snow depth (model), temperature | nothing |
| **NOAA GHCN-Daily** | snow depth (SNWD) at the nearest airport station, 2001-now: Sioux Falls USW00014944, Missoula USW00024153 (found by the script's station search) | nothing |

- **The NSRDB email.** The script reads it ONLY from the environment variable `NSRDB_EMAIL`. It never writes the address, or
  a URL containing it, to a file, the screen or a cache file name (`test_weather.py` checks this with a stand-in
  address). Without the variable the NSRDB part is skipped and the page uses NASA POWER and says so. The person
  sets the variable themselves (environment settings); an assistant must not type the address into commands.
- **Snow:** "days with snow on the ground" = at least 25.4 mm (1 inch) at the airport (`thresholdMm`, documented in the
  file). It is context for the owner, not a load and not a loss: a pitched roof sheds snow sooner than open ground.
- **UV:** POWER's UV index is "W m-2 x 40" and its daily value is the 24-hour mean of the hourly index (checked
  against an hourly day), so a day's erythemal dose is UVI x 2.16 kJ/m2. A face's UV is scaled by its share of the
  year's sunlight (broadband), which overstates tilted south faces a little, so it is for comparing faces and years
  only and never a shingle-life figure. The screen says so.
- **Typical year on a face** (`irradiance.js` `weatherAdjusted`): the cloudless model is rescaled month by month so
  level ground gets the data's real GHI and diffuse exactly (beam by (GHI - diffuse)/clear beam, diffuse by
  diffuse/clear diffuse, anisotropy falling with the beam, ground reflection with GHI); a face inherits those factors.
  A first version that scaled by POWER's clear-sky ratios was 15-22 % low because Ineichen-Perez and POWER split beam
  and diffuse differently; this one is within 0.9-3.9 % of NREL PVWatts on all five test faces (face ratios within 2 %).
- **Page:** "Real weather history" under "Sunlight by roof face" (`js/weather-ui.js`): clear-sky vs actual by month,
  cloud loss, year-to-year spread, the NSRDB/POWER gap when both are loaded, typical-year kWh/m2 per face, snow days,
  UV index and yearly UV dose per face. Labels: "Estimate from N years of satellite data", "Estimate only, confirmed
  on site", "Not a forecast".
- **Tests:** `test_weather.py` (parsers on synthetic data, privacy, station maths), the weather block of
  `test_irradiance.mjs`, browser `test_weather_ui.js` (also the explode-view rule: the roof overlay hides while the
  Layers view is on and returns after).

### NSRDB, first real run (demo house, 2001-2025)

Run in a separate session that had `NSRDB_EMAIL` (commit c29a49b); the parser was checked on the real files afterwards.
NSRDB GOES Aggregated v4, cell 43.530, -96.820 (457 m, 4 km), 25 full years + its typical year. Annual horizontal sunlight
1,512 kWh/m2 (NSRDB) vs 1,502 (NASA POWER): +0.7 %; NSRDB is 13 % lower in Jan-Feb and 3-4 % higher in summer. Cloud loss
24.4 % (NSRDB) vs 23.8 % (POWER); year to year 1,432-1,616. NSRDB's typical year on the five test faces is within
0.1 % (level) and 0.7-3.0 % (faces) of NREL PVWatts, which uses the same data. The page now uses NSRDB as the main source,
POWER as the cross-check (the gap is printed), and POWER for UV, cloud and the snow model (NSRDB has none of those).

## Step 5 - solar estimate (PVWatts v8 per face)

```bash
node .claude/skills/roof-studio-lab/scripts/sun/export_faces.js 1601-s-discovery-ave faces.json   # needs serve.py running (the page's own roof planes)
python3 .claude/skills/roof-studio-lab/scripts/sun/pvwatts.py --house-id 1601-s-discovery-ave --faces faces.json --site handoffs/studio-lab/site
```

`pvwatts.py` asks NREL PVWatts v8 (developer.nlr.gov/api/pvwatts/v8; the proxy adds the key, the script sends the placeholder
`proxy-injected`, and no email or other personal data) for 1 kW of panels in each distinct face orientation (4 requests for
the demo house's 5 faces) and writes `lab/data/pvwatts-<id>.json`: monthly AC and DC kWh per kW, plane-of-array irradiance,
capacity factor, the weather file PVWatts used (NSRDB PSM V3 GOES tmy-2020, cell 274 m from the demo house) and every input.

- **Inputs:** standard module, fixed roof mounted, losses 14.08 % (PVWatts' default categories combine multiplicatively to
  exactly that), DC/AC 1.2, inverter 96 %, nearest NSRDB cell. PVWatts' own models do the transposition, module temperature,
  inverter curve and losses: the page does not re-implement them.
- **Page** (`js/pv.js` arithmetic, `js/pv-ui.js`): "Solar estimate" section. A card per face with linked kW and panel-area
  inputs (default: panels cover 60 % of the face at 190 W per m2 of panel: assumptions, editable), tick the faces to total,
  annual kWh with a range, a monthly chart with whiskers, an assumptions list, and a cross-check of PVWatts' sunlight on each
  face against the page's own typical-year number (1-3.4 % apart). Numbers are rounded to 10 kWh.
- **Ranges:** +-10 % for a year and +-30 % for one month, "PVWatts' typical accuracy" as the project plan states it. The
  PVWatts v8 API page itself does not state these figures; the screen calls them a planning range, not a guarantee.
- **Terrain and shading:** the terrain horizon (and a future near-field shading file) multiply PVWatts' open-ground result
  month by month, using the ratio of this page's typical-year sunlight with and without the horizon. PVWatts' 3 % shading loss
  is a generic allowance and stays in.
- **Snow** is context (days at the airport with at least 1 inch), PVWatts' snow loss is set to 0, nothing is subtracted.
  **UV** for shingle ageing stays in "Real weather history" as a relative comparison between faces, not a shingle-life figure.
  **No prices, savings or payback** anywhere.
- **Tests:** `test_pv.mjs` (sizing, ranges, totals, matching, the real file), `test_pvwatts.py` (stubbed requests, no personal
  data, one request per orientation), browser `test_pv_ui.js`.
