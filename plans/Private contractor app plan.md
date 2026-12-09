# Private contractor app plan

**Written:** 2026-12-08. **Replaces:** the four-item advisor review of the same date, wherever the two disagree.
**Scope:** Roof Studio Lab as a private app for one roofing contractor who is moving from Sioux Falls, SD to the Missoula office in Montana.

Facts in this plan were checked today against live services unless they are marked "(inferred)" or "(from memory)". Nothing here needs a phone call or an email to a person.

---

## 1. One-screen summary

### What changes from the previous plan

1. **Logos, names and addresses are shown.** My earlier advice to hide logos and round the office coordinates is withdrawn, because the app is private. One caution remains: the git repository is public, so these files need a private home (risk 1).
2. **All 20 suppliers stay, and the list grows to 100 miles.** The supplier screen gets a city dropdown, a 30/50/100-mile radius, a choice of centre point, and a delivery-cost estimate that needs no call.
3. **The lidar email is dropped.** I checked every other route to the 2019 Missoula point cloud. None exists. The no-contact path is the public 3-ft surface raster for pitch, the city's 2026 aerial for the outline, and a pitch gauge on site.
4. **New finding: most towns around Missoula do have public lidar point clouds.** Florence, Stevensville, Hamilton, Seeley Lake, Polson, Ronan, Superior, Philipsburg, Butte, Helena and Kalispell are all in USGS 3DEP. Only the Missoula valley floor (Missoula, Lolo, Frenchtown, Bonner) is limited to the raster.
5. **New finding: the artifact can keep data.** The claude.ai artifact runtime offers a shared database, file storage for photos, and file downloads. A job folder therefore needs no separate backend. This has not been tested in this lab yet (risk 5).
6. **Get the free irradiance key.** NASA POWER's grid cell over Missoula has a mean elevation of 1,501 m, and the valley floor is about 978 m. The cell is mostly mountain.

### First 3 actions

1. **Owner (10 minutes):** answer two questions. Do you accept a 5-minute web sign-up for the free irradiance key (section 3)? Should private files live in a git-ignored folder, or should the repository become private (risk 1)?
2. **Coordinator (half a day):** run Phase 0. Test the database, photo storage and download features on a throwaway artifact, and freeze the supplier data format.
3. **Coordinator:** start two workers in parallel, one on supplier data out to 100 miles and one on the studio's region switch. Resume the sun worker with the revised steps in section 3.

### Total hours

| Phase | Claude hours | Owner hours |
|---|---|---|
| 0. Foundations | 4 | 0.2 |
| 1. Suppliers | 43 | 2 |
| 2. Sun and solar | 25 | 1 |
| 3. Missoula measurement | 44 | 2 to 3, plus about 15 minutes per real job |
| 4. Job tools (top 10) | 44 | 2 |
| **Total** | **about 160** | **about 8** |

These are my estimates (inferred). Calendar time is about three weeks if two or three workers run side by side.

---

## 2. Supplier feature design

### 2.1 Data

One file per region: `catalog/suppliers/missoula.json` beside the existing `sioux-falls.json`, plus a new `catalog/suppliers/index.json` that lists the regions. Each supplier record carries the fields below.

| Group | Fields | Notes |
|---|---|---|
| Identity | `slug`, `name`, `brand`, `type`, `tier`, `logo` | `type` is one of: roofing distributor, metal roofing, lumber and building centre, big box, hardware, farm and ranch, reuse store, construction supply. `tier` is primary, secondary or convenience. |
| Place | `address`, `city`, `state`, `zip`, `lat`, `lon`, `timezone` | `city` is the postal city. |
| City limits | `place`, `inCityLimits` | `place` is the incorporated town whose boundary contains the point, or null. A supplier with a Missoula mailing address outside the limits gets `inCityLimits: false` and appears under "Missoula area (outside city limits)". Boundaries come from Census TIGER places (public domain). |
| Distance | `straightMi`, `roadMi`, `driveMin`, `distanceSource`, `distanceDate` | Stored from the office and from each town centre in the dropdown. Every figure is labelled "straight line" or "by road". |
| Trust | `openConfidence`, `sellsRoofingConfidence`, `checkedOn`, `checkedHow` | Two separate questions, as in the earlier review. No calls are made, so the best grade available now is "listed, not confirmed". |
| Trade | `phone`, `website`, `hours`, `contractorAccount`, `stocks` | `stocks` is a short list such as shingles, metal panels, underlayment, ice barrier. Unknown is null, never false. |
| Delivery | `delivery` | See 2.3. |

**Coverage to 100 miles.** The current list stops near 30 miles. A 100-mile straight-line circle around Missoula reaches Hamilton, Polson, Ronan, Seeley Lake, Superior, Thompson Falls, Deer Lodge, Anaconda, and just reaches Kalispell (about 93 miles), Butte (about 92) and Helena (about 95). These three figures are my arithmetic from city coordinates (inferred). By road all three are well over 100 miles (from memory), which is why the screen must show both measures. I expect 60 to 100 more records (inferred).

**Road distance.** A free source exists. The public OSRM demo server answered today with no key: the county courthouse to Stevensville is 29.9 miles by road and 40 minutes, against about 25.5 miles in a straight line. The FOSSGIS Valhalla server also answered and has a truck profile (29.3 miles, 37 minutes). Both are shared community servers with no service promise, so the build script asks once per pair, waits a second between calls and caches every answer. About 100 suppliers and 15 town centres is a few minutes of polite use.

**A job address as the centre.** The page cannot call a router. Two cases cover it:
- A job built by the Python pipeline gets exact road miles to every supplier, written into its job file.
- A point typed into the page gets straight-line miles times the median road-to-straight ratio from the stored table, labelled "about N miles by road (estimated)".

**Time zone.** The 100-mile circle reaches the Idaho panhandle, which is on Pacific time. Store each supplier's zone so opening hours display correctly.

### 2.2 The screen

A new **Suppliers** directory, opened from the Materials tab's store picker and from each job.

- **Region switch:** Missoula (default) or Sioux Falls.
- **City dropdown:** lists towns that have suppliers. Choosing a town shows the suppliers inside its limits. An "area, outside city limits" group follows.
- **Radius:** off, 30, 50 or 100 miles. It is a true radius (straight line), and each card also shows road miles and drive minutes. A "sort by drive time" option is offered.
- **Centre point:** the Missoula office, the open job, or a town centre.
- **Tiers:** primary shown first; secondary and convenience are collapsed with a count, and one tap opens them.
- **Type filter chips:** one per `type`.
- **Card:** logo, name, tier, type, address, phone as a tap-to-call link, hours, both distances, the two trust grades with the date checked, and the delivery estimate.
- **Map:** a simple offline dot map (suppliers, towns, radius ring) drawn in SVG from stored coordinates. Map tiles are not possible under the page's security policy.
- **Logos:** the 15 files found cover 18 of 20 suppliers. They are resized to about 96 px high and packed as base64 JSON, like the lab's other binary files. The Ace file is a tiny favicon and Tractor Supply has none, so those cards show a lettered tile until a better file is found.

### 2.3 Delivery cost without calling anyone

No supplier in this market publishes a delivery price list that I could find. Home Depot says charges vary by order. Lowe's publishes no fee, and states that its drivers will not place material on a roof. A third-party 2026 guide puts Lowe's truck delivery at $59 to $199. The roofing distributors publish manufacturer freight surcharges only, such as CertainTeed's $400 per truckload from 15 April 2026. That is freight into the branch and is not a fee to the job.

So the app holds a **placeholder plus an estimate**, never a quote.

```
delivery: {
  status: "not quoted",          // becomes "quoted" on the first real job
  quoted: null,                  // { amount, date, job, note }
  model: "distributor" | "bigBox" | "lumberYard" | "none",
  estimate: { low, high },       // computed, dollars
  assumptions: [ ... ]           // the numbers below, each editable
}
```

- **Estimate rule:** `fee = max(minimum, base + per-mile rate × road miles beyond the free zone) + rooftop or boom charge + fuel surcharge`. Low and high come from a low and a high set of settings.
- **Starting settings, all marked "assumed":**
  - Big box: a flat $59 to $199, ground drop only.
  - Lumber yard: free inside about 20 road miles on a full order, then a per-mile charge. One yard elsewhere publishes this pattern; I found none for Montana.
  - Distributor: $0 to $150 inside the local zone for a full roof on account, plus a rooftop charge (inferred from common trade practice; confirm on the first job).
- **Self-haul comparison:** round-trip road miles times a per-mile vehicle cost, plus drive time times the owner's hourly value. The default vehicle cost is the IRS business rate (70 cents a mile for 2025, from memory; check the current figure). This number needs no supplier input, so it is the most reliable figure on the card.
- **Learning:** when a real job produces a delivery charge, the owner types it in once. The card then shows "quoted $X on date" and the estimate for that supplier is retired.
- **Label:** every estimate reads "Assumed, not quoted", and it is left out of customer prices until a real quote replaces it.

### 2.4 Replacing Menards and Home Depot Sioux Falls

Today the studio is tied to Sioux Falls in three places: `app.js` loads `catalog/suppliers/sioux-falls.json` by name, `supplier-ui.js` hard-codes the two store ids (`menards-3064`, `homedepot-4301`) and their styles, and the filters test for Home Depot directly.

1. Add `catalog/suppliers/index.json` with two regions and a default of Missoula.
2. Load the chosen region's file. Remember the choice per viewer.
3. Replace the two hard-coded store ids with the region's own store list. Colours and tags come from the data.
4. A region may have suppliers and no priced products. Missoula starts that way. The Materials tab then shows the studio's sample products and the line "Prices not yet set for Missoula". Sioux Falls prices never appear under a Missoula name.
5. Sioux Falls stays as the second region with its 453 products and its tests unchanged.
6. Missoula prices arrive later in two ways: a dated snapshot of the Missoula Home Depot and Lowe's public pages by the same polite method as before, and account quotes typed in by hand once real jobs exist. Menards has no Montana stores (from memory).

### 2.5 Steps

After every step the worker sends the owner a five-line report: what was built, the link, three things to try, known gaps, and one question.

| # | Step | Hours | Done when |
|---|---|---|---|
| S1 | Convert the 20 records to the new format, with tiers, two trust grades and the city-limits flag | 4 | The file passes a schema check, and all 20 show a tier and an inside or outside flag. |
| S2 | Extend the list to 100 miles using public pages and OpenStreetMap only. No bot walls are bypassed. | 10 | Every town in 2.1 has been searched, and each new record has a source link and a date. |
| S3 | Distances: straight line for all, road miles and minutes from the office and each town centre | 4 | Each record has both figures with a source, and a spot check of five routes matches a second router within 5%. |
| S4 | Pack the logos | 2 | Each supplier shows a logo or a lettered tile, and the packed file is under 400 KB. |
| S5 | Region switch in the studio (2.4) | 8 | Both regions load, the Sioux Falls tests still pass, and Missoula shows no Sioux Falls price. |
| S6 | Directory screen (2.2) | 8 | City, radius, centre, tier and type filters all change the list correctly at phone and desktop width. |
| S7 | Delivery estimator (2.3) | 4 | Each card shows a labelled range, the settings are editable, and a typed quote replaces the estimate. |
| S8 | Full test under the artifact security policy, then publish | 3 | The test run reports no errors and no refused requests, and the owner opens the live page. |

---

## 3. Sun and solar plan, steps 2 to 5 revised

Step 1 (exact location) is built. The steps below are numbered as I understand the worker's plan.

### Fixes that come first (3 hours)

- **Time zone.** Make `timezonefinder` a required install and delete the longitude table. The table is wrong for western North Dakota, and the new 100-mile area includes Pacific-time Idaho.
- **Grid north.** Confirm that the alignment script handles Montana State Plane. At Missoula, grid north is about 3.3 degrees from true north (inferred), which would turn every roof face.
- **Reference table.** Commit sun positions for both cities made offline with a trusted library. Test the page's own code against them at the solstices, the equinoxes, low sun and both clock changes.

### Step 2. Sun path and clock (8 hours)

- Keep the worker's own NOAA sun code.
- Step the slider in UTC and display the time at the house with the zone name beside it.
- **Add a terrain horizon.** Build 360 values, one per degree, from the USGS 10 m elevation model out to 40 km, and store them in the sun file. The noon sun on 21 December is about 19.7 degrees high at Missoula (inferred), and the valley walls block several degrees of that.
- Add a near horizon from the 3-ft surface raster within 100 m, so that the neighbour's roof and trees count. Label it "2019 survey".
- **Done when:** sunrise and sunset on the page match the reference table on open ground, and they are visibly later and earlier for a test point under Mount Sentinel.

### Step 3. Cloudless-day irradiance (3 hours)

- Print the label "Cloudless day, not a forecast" on the chart itself.
- Never add cloudless days into a yearly total.
- **Done when:** no chart or number from this step appears without that label.

### Step 4. Irradiance history (6 hours)

**Decision: both sources, with NSRDB first.**

| Source | Key | Grid | Role |
|---|---|---|---|
| NSRDB, from the National Laboratory of the Rockies (formerly NREL) | Free key | about 4 km | Main source for irradiance, cloud and the typical year. PVWatts uses the same data, so charts and kWh agree. |
| NASA POWER | None | about 0.5 degree | Fallback while the key is pending, a cross-check, and the source for UV if NSRDB lacks it. |

- **Years:** a typical-year file for the headline figure, plus monthly averages over at least 20 years. The history is believed to run from 1998 (from memory); the build script confirms the available years through the service's own query before it downloads.
- **Done when:** the sun file holds both sources with their years and grid size, and the page shows the gap between them.

### Step 5. kWh, UV and snow (5 hours)

- kWh comes from PVWatts v8 at `developer.nlr.gov` and is shown as a range: plus or minus 10% for the year and 30% for one month, which is PVWatts' own guidance.
- No dollars and no payback are shown.
- UV is shown per roof face. No shingle-life figure is given.
- Snow is shown as "days with snow on the ground at the airport". It is context, not a load and not a loss.
- **Done when:** every figure from this step shows a range or the word "estimate", and names its source and years.

### Labels used everywhere

Three fixed labels, each printed on the chart or beside the number: **Calculated** (sun angles), **Cloudless day** (step 3), **Estimate from N years of satellite data** (steps 4 and 5).

### The key question: yes

Recommend **yes**.

- It costs nothing and takes about five minutes on a web form (name and email). No person is called or emailed.
- It gives a 4 km grid in a valley where the alternative averages in the mountains.
- The same key runs PVWatts, so one source feeds both the charts and the kWh.
- The key stays out of the app. The owner enters it in the secure form for the host `developer.nlr.gov`, the build scripts use it, and only the resulting numbers ship in the page. It is never written to git or to the artifact.
- **Flag:** NSRDB downloads also ask for an email address with each request (from memory). If the owner does not want that, POWER alone still works, with the wider "55 km grid" label.

---

## 4. Missoula measurement without contacting anyone

### 4.1 What is downloadable today

| Option | Status today | Roof accuracy | Effort |
|---|---|---|---|
| **A. State 3-ft surface, ground and canopy rasters** (2019 flight) | Public, no login. Live image services, quad zips of about 2.2 GB, and whole-project mosaics (the surface model is 9.5 GB). | Pitch about ±0.3 in 12 at one standard deviation, or about one step in twelve at 95%. Faces under about 2.7 m wide cannot be measured. Area ±5 to 10% with the state footprint. (All inferred, my arithmetic.) | 18 hours: a raster reader and a second set of thresholds. |
| **B. City of Missoula 2026 aerial** (about 0.1 m) | Public tiles, no login. | Used to trace the outline, ridges, hips and valleys. With A for pitch: area about ±3 to 5% (inferred). Roof edges lean slightly in the photo because it is not corrected for building height. | 10 hours: stitch tiles, and a trace tool in the app. |
| **C. The 2019 point cloud** | **Not available without a request.** The state's download folder holds rasters, footprints and breaklines and no point files. A State Library slide deck says "LAZ/LAS by request only". The USGS download service returns only the 2021 Phase 3 tiles at the city's edge. OpenTopography lists four datasets near Missoula and none is this flight. The USGS index returned nothing at five city points. | Would be the best (8 pulses per m²). | Blocked by the no-contact rule. |
| **D. USGS 3DEP point clouds for nearby towns** | Public. Florence, Stevensville, Hamilton and Philipsburg (2019 to 2020 flight; tiles on the USGS server, about 14 MB each, but no streaming copy). Seeley Lake, Polson and Kalispell (2021 to 2022). Superior, Butte and Helena (2022). Ronan and St Ignatius (2018). | The same class as Sioux Falls: pitch within about 0.3 degrees. | 5 hours: a tile reader for the Bitterroot towns. The rest work with the existing reader. |
| **E. USGS Montana Phase 6** | Three work units were published between April and July 2026. None covers Missoula. The state inventory still reads "In Progress, expected Sep 2026". | Would match D. | A monthly automatic check; no contact. |
| **F. State lidar building footprints** | Public. Each has a lowest ground height and an average building height. They are flat prisms. | Outline about ±0.5 m. No pitch. | Already in the draft profile. |
| **G. NAIP imagery** (2023, and 2025 provisional) | Public, about 0.6 m. No stereo pairs and no surface model are published (inferred). | No pitch. A fallback picture outside the city aerial. | None. |
| **H. Free global surface models** (30 m) | Public. | Useless for a roof. Suitable for the terrain horizon in section 3. | None. |
| **I. Owner capture on real jobs** | Always available. | A phone pitch gauge on the roof or a rafter: about ±0.1 in 12. Two tape checks tie down the outline: area about ±2%. A drone with free photogrammetry software: about 1 to 3 cm detail, which is order-grade. (All inferred.) | 15 minutes per job for the gauge and tape. A drone needs an FAA Part 107 certificate for paid work (from memory), and Missoula has an airport. |
| **J. Google Solar API** | Not checked for Missoula. Needs a Google Cloud account with a payment card, and has a free monthly allowance (from memory). Its terms limit how long results may be stored. | Roof segments with pitch and area, where coverage is good. | 4 hours to test. Optional. |

Not found: any city or county building-height or roof product beyond F, and any public 1-ft contours for this flight.

### 4.2 Recommended path

Two tiers, named in the app and in every report.

1. **Desk estimate.**
   - In the Missoula valley: trace the roof on the 2026 aerial (B), fit pitch from the surface raster (A), and use the state footprint (F) as a check.
   - In towns covered by 3DEP (D): run the existing point-cloud pipeline.
   - The label reads "Desk estimate from a 2019 survey: area within about 5 to 10%, pitch within about one step in twelve".
   - No order sheet is produced from this tier.
2. **Field-confirmed.** On the site visit the owner enters one gauge reading per main roof face and two tape lengths in a short form. The app replaces the raster pitches, rescales the outline, and recomputes area and lines. Only this tier unlocks the order list.

Supporting steps:
- Flag any house whose public record shows a build or remodel year after 2019 as "survey predates this building".
- Check the USGS index for Phase 6 once a month with a scheduled task, and switch Missoula to the point-cloud path when it appears.
- Keep a running table of desk estimate against field-confirmed numbers. After 8 to 10 jobs it gives real error bars that replace my arithmetic.

**First test house:** the owner's own home or the Missoula office building, so that a tape check costs nothing.

---

## 5. "Make jobs easier" tool list

### 5.1 What the artifact can and cannot do

- **Can do, inside the page:** all calculation, 3D, forms, and files shipped as JSON.
- **Can do, with artifact features** (read from the runtime documentation today; not yet tested in this lab):
  - a shared database for job records;
  - file storage for photos, up to 20 MiB each;
  - file downloads for order lists;
  - calls to the owner's own claude.ai connectors, such as QuickBooks and Google Calendar.
- **Cannot do:** call outside websites. Anything live, such as a weather forecast, must be written into the database by a scheduled Claude task. That task is the "small backend", and it costs nothing extra to host.

### 5.2 Ranked list

Value is for a solo contractor in the first season. Effort is in Claude hours.

| Rank | Tool | Value | Effort | Fits the artifact? |
|---|---|---|---|---|
| 1 | **Job folder:** address, status, photos, measurements, notes | Very high | 10 | Yes, with the database and file storage |
| 2 | **Takeoff to order list:** per supplier, with waste, downloadable | Very high | 6 | Yes. The quote and waste code already exist. |
| 3 | **Field-confirm form** (section 4.2) | Very high | 4 | Yes |
| 4 | **Supplier directory with drive time and delivery estimate** (section 2) | High | 43 | Yes |
| 5 | **Property record card:** roof type and material, year built, remodel year, permits since 2012, survey-age flag | High | 4 | Yes, fetched once per job by the pipeline |
| 6 | **Code sheet by address:** ice barrier, design wind speed, snow load, city or county permit office | High | 6 | Yes, as stored facts per area. See the note below. |
| 7 | **Roofing-weather window:** temperature for shingle sealing, wind, rain or snow chance, working daylight | High | 8 | Needs the scheduled task to write the forecast daily |
| 8 | **Fall protection and crew-days by pitch and size** | Medium to high | 4 | Yes. The crew rates are the owner's own. |
| 9 | **Customer presentation mode:** before and after materials in 3D, with prices and notes hidden | Medium to high | 5 | Yes. The studio already draws the materials. |
| 10 | **Storm, hail and wind history by address** | Medium | 5 | Yes, fetched per county from NOAA's Storm Events files |
| 11 | Daylight planner (falls out of the sun feature) | Medium | 2 | Yes |
| 12 | Send the estimate to QuickBooks; put the job on the calendar | Medium | 6 | Likely, through the owner's connectors. Untested. |
| 13 | Insurance-claim helper: photo checklist, storm date, measurements | Medium | 6 | Yes, after tools 1 and 10 |
| 14 | Small calculators: attic ventilation, tear-off weight and dumpster size, pitch factor | Medium | 4 | Yes |
| 15 | Mileage log to suppliers and jobs | Low to medium | 3 | Yes |
| 16 | Missoula neighbourhood in 3D from footprints and the raster | Low | 10 | Yes, but it sells nothing yet |
| 17 | AR view and splat surroundings | Low | 8+ | AR is likely blocked inside the artifact frame, per the lab tests |

Notes on particular tools:

- **Code sheet (6).** Montana has adopted the 2021 International Residential Code and points builders to the ASCE 7 Hazard Tool for site loads. The state sets a minimum design roof snow load of 30 psf. Bozeman and West Yellowstone list the ice barrier as required; I found no official Missoula page, and the city's site is unreachable from this sandbox. Third-party guides say a re-roof needs a permit in Missoula, and that an address outside the city limits falls under the county. The code sheet therefore ships with each fact marked "confirmed", or "to confirm with the building office on the first permit". The ASCE tool is free to read on screen; the owner pastes the wind and snow values once per area.
- **Weather window (7).** The National Weather Service forecast service is free and needs no key. The sealing-temperature rule should come from the shingle maker's instructions for the product on the job.
- **Fall protection (8).** The federal rule requires protection at 6 feet on residential work and treats a slope over 4 in 12 as steep (from memory; the tool will cite the rule text).
- **Storm history (10).** Hail is less frequent in western Montana than in Sioux Falls (inferred), so wind and snow matter more here. That is why the insurance-claim helper ranks below the top ten.
- **Contractor registration.** One search result says Montana's construction contractor registration became a licence on 1 January 2026. The state page still describes registration. The owner should read the Department of Labor and Industry page before the first job; it is a web page, not a call.

### 5.3 Top 10 for the next phases

Tools 1 to 10 in the table. Tool 4 is Phase 1, tools 3 and 5 are Phase 3, and the rest are Phase 4. Tool 11 arrives with Phase 2.

---

## 6. Phased roadmap

Each phase is a few working days. The coordinator is the main session. Workers are separate Sonnet 5.5 sessions.

| Phase | Work | Who |
|---|---|---|
| **0. Foundations** (half a day) | Test the database, photo storage and downloads on a throwaway artifact. Freeze the supplier and job data formats. Settle where private files live. | Coordinator |
| **1. Suppliers** (3 days) | S1 to S4: data, 100-mile research, distances, logos. | Worker A (data only; writes JSON and logo files) |
| | S5 to S7: region switch, directory screen, delivery estimator. | Worker B (studio JavaScript) |
| | S8: merge, full test, publish. | Coordinator |
| **2. Sun and solar** (2 days, alongside Phase 1) | The fixes and steps 2 to 5 from section 3. | Worker C (the sun session that is on hold, on its own branch) |
| **3. Missoula measurement** (4 days) | Raster reader, tile reader for the Bitterroot towns, aerial stitching, property record card. | Worker D (Python, on the property-model branch) |
| | Trace tool and field-confirm form in the app. | Worker B |
| | First test house, compared with a tape. | Owner and coordinator |
| **4. Job tools** (4 days) | Job folder, order list, fall protection and crew-days, presentation mode. | Worker B |
| | Code sheet, storm history, and the weather task with its scheduled refresh. | Worker A |
| | Merge, test, publish, weekly backup export. | Coordinator |
| **5. Local desktop and iPhone app** (later, about 4–6 days) | Make the lab an app that runs on the owner's own computer and iPhone, in three stages, stopping at the first one that is enough. (a) **Installable web app (PWA):** add a web app manifest and an offline cache, host the site for free (for example GitHub Pages from this public repo), and install it from the browser on the computer and with "Add to Home Screen" on the iPhone. $0, no App Store. (b) **Desktop app with Tauri** (MIT/Apache-2.0, free): the same code as a Mac or Windows app that saves job folders and photos to the disk and calls public services directly. (c) **Native iPhone app with Capacitor** (MIT, free), only if the PWA falls short, for example for camera, GPS or offline needs. A free Apple ID installs it on the owner's own phone, but it must be reinstalled every 7 days; a paid Apple Developer account ($99 a year) removes that. Building for iPhone needs a Mac with Xcode. | Worker B (app shell), coordinator (hosting, signing, tests) |

**Why Phase 5 matters.** Outside the claude.ai artifact the strict security policy no longer applies. The app can then call NREL, the weather and storm services, the city and state GIS layers and the routing server directly, so per-house data no longer has to be pre-fetched by scripts and shipped as files. Keep the pre-fetch scripts anyway: they work offline and in the artifact. The NREL key must not be built into a public site; keep it on the device (entered once in the app's settings) or behind a small private proxy.

**Working rules**

- One worker owns one set of files at a time. Worker A never edits JavaScript, and Worker B never edits the data builders.
- Only the coordinator merges and publishes, and only after the security-policy test run is clean.
- Workers do not call or email anyone and do not get around bot walls.

**How the owner critiques**

- Each step ends with the five-line report and a live link.
- The owner replies with one of three words per item: keep, change (with a sentence) or cut.
- No worker starts the next step until the reply arrives, except where the next step touches different files.
- At the end of each phase the coordinator sends a one-screen summary: what shipped, what was cut, the hours used against the estimate, and the next phase's first step.

---

## 7. Risks and open questions

1. **The app is private, but the repository is public.** Logos, the office address and customer jobs would be published if committed.
   **Default:** keep them in a git-ignored `private/` folder and load them into the artifact at publish time. Making the repository private is the simpler alternative if the owner prefers it.
2. **Supplier facts cannot be confirmed without calls.** ABC's address is still disputed between two listings, and several "open" grades rest on directory pages.
   **Default:** show "listed, not confirmed" with the date, and confirm each supplier the first time a real job uses it.
3. **Delivery figures are assumptions.**
   **Default:** show a labelled range, keep it out of customer prices, and replace it with the first real quote.
4. **Missoula pitch from the raster is only good to about one step in twelve, and the survey is from 2019.**
   **Default:** no order list without the field-confirm form, and a visible flag on any building newer than the survey.
5. **The job folder depends on artifact features this lab has not used, and the data lives only in claude.ai.**
   **Default:** prove them in Phase 0, and add a weekly "download all jobs" backup before any real job is entered.

**Open question for the owner:** does a web sign-up form count as "contacting someone"? My default is that it does not, so the plan assumes the free irradiance key. If it does, section 3 falls back to NASA POWER alone, with the wider label.

---

## Sources checked today

- Montana State Library lidar folder and inventory: https://ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/ and https://mslgis.mt.gov/arcgishosting/rest/services/GEOINFO/LidarInventory/MapServer
- State Library overview ("LAZ/LAS by request only"): https://mtnhp.mt.gov/about/announce/docs/2025_PartnersMeeting/MSL_Digital_Library_Overview_20251211.pdf
- USGS download service: https://tnmaccess.nationalmap.gov/api/v1/products
- USGS 3DEP index: https://index.nationalmap.gov/arcgis/rest/services/3DEPElevationIndex/MapServer/24
- USGS public point-cloud bucket: https://s3-us-west-2.amazonaws.com/usgs-lidar-public/
- OpenTopography catalogue: https://portal.opentopography.org/API/otCatalog
- OSRM demo router: https://router.project-osrm.org/ and FOSSGIS Valhalla: https://valhalla1.openstreetmap.de/
- NASA POWER climatology: https://power.larc.nasa.gov/api/temporal/climatology/point
- NSRDB and PVWatts documentation: https://developer.nlr.gov/docs/solar/pvwatts/v8/ and https://developer.nrel.gov/docs/solar/nsrdb
- Home Depot scheduled delivery: https://www.homedepot.com/c/scheduled-delivery
- Lowe's truck delivery: https://www.lowes.com/l/truck-delivery and a third-party fee guide: https://latestcost.com/lowe-s-truck-delivery-cost/
- CertainTeed freight surcharge notice hosted by ABC Supply: https://www.abcsupply.com/wp-content/uploads/price-increase-announcements/CT%20Freight%20Surcharge%204.15.26.pdf
- A lumber yard's per-mile delivery policy (pattern only): https://doitbest.com/meyer-lumber/local-delivery
- Montana building code adoption and snow load: https://bsd.dli.mt.gov/_docs/building-codes-permits/2024-BUILDING-CODE-ADOPTION-AMENDMENTS.pdf and https://bsd.dli.mt.gov/Building-Codes-Permits/snow-load-information
- Bozeman design criteria (ice barrier): https://www.bozemanmt.gov/departments/community-development/building/bozeman-design-criteria
- Missoula re-roof permit, third-party guides: https://permitmint.com/permits/montana/missoula/roof/ and https://www.jaspector.com/permits/montana/missoula/missoula-city
- Montana contractor registration: https://erd.dli.mt.gov/work-comp-regulations/montana-contractor/construction-contractor-registration

Not reachable from this sandbox: the OpenStreetMap Overpass service (connection reset) and the City of Missoula website.
