# Missoula measurement tiers in the studio

Code: `handoffs/studio-lab/site/js/measure.js` (maths, GLB builder, plan diagram, UI), `css/measure.css`, hooks in `js/app.js`
(`measureUI`), `js/supplier-ui.js` (the price lock) and `js/supplier-prices.js` (the basket estimate lock). The measurement itself comes
from the rooftec-roof-measure skill; read its `references/missoula.md` for the method and its `references/roof-json.md` for the file.

## What a house needs

A record in `houses/index.json` with `measure: "houses/<id>/roof.json"` (and the usual `glb`, `detail`, `lat`, `lon`, `facing`, `waste`).
`add_missoula_house.py` writes all of it:

| File | What |
|---|---|
| `houses/<id>.gltf.json` | the desk-estimate 3D model, embedded glTF, loaded exactly like the Sioux Falls house |
| `houses/<id>/roof.json` | the measurement; `measure.js` reads `measurement`, `fieldConfirm`, `aerial`, `planes`, `edges` |
| `houses/<id>/aerial.jpg` | the 2026 city aerial crop under the plan diagram of the field-confirm form (about 25 KB). It is not the project thumbnail |
| `houses/<id>/drone.jpg` | the project thumbnail, 800x600, like the other projects: a studio render of the model from the saved `view` (bearing 150, elevation 23: the front-right corner from the street) on a light neutral ground. `scripts/render_drone.js` makes it from the served studio, `house_project.py --drone` writes it (default `scripts/house_drone.jpg`) |
| `houses/<id>/detail.json` | `verified` line totals for the takeoff, like Sioux Falls' detail.json |
| `lab/data/sun-<id>.json` | lat, lon, America/Denver; the sun tab needs it or it falls back to the Sioux Falls longitude |

A house without `measure` (Sioux Falls, presets) has no tier: no banner, no chip, no form, prices as before.

## Behaviour

- **As shipped, the house acts like the other projects** (owner's decision, 2026-12-10): its `houses/index.json` entry has `banner: false` and `priceLock: false`. There is no tier banner at the top of the panel and no TIER chip, and the List tab is priced at once from the Missoula stores (Home Depot #3102 and the Helena and Kalispell stores), with the full list, the CSV and the supplier cards' basket estimate, exactly like 1601 S Discovery Ave. The numbers are still the desk estimate (`S.measure.tier = 'desk-estimate'`): the report keeps every range and label and says to read a price as a ballpark until the roof is measured. The card rows are the other projects' (Roof area with ±, Pitch, Ridge cap / valley, Eaves / rakes, Squares), there is a Report button and no Renders button (the entry has no `media`; the renders are in the report).
- **The lock, the banner and the labels are still in `measure.js` for a project that asks for them** (`priceLock` and `banner` default to true when the entry does not say false): amber banner and chip with the label "Desk estimate from a 2019 survey: area within about 5 to 10%, pitch within about one step in twelve"; `ctx.priceLocked()` is true, so the List tab renders the crew layout (quantities, no prices) with a "Prices are locked" note, hides Open full list and Download CSV, copies a text list without prices, the supplier cards' Basket estimate says "Locked", each List line carries its Inferred/Measured label and range, and lines that miss their tolerance are left out of the total. `run_all.js measure` tests this mode by serving the index entry with both flags on (`lockedIndex`), and tests the shipped mode in its step 8b. To bring the lock back for the house, set both flags to true in `add_missoula_house.py`/`house_project.py` and rebuild.
- **Opening the project** behaves like the other projects: the camera flies to the saved view, nothing else opens. There is no data-credit strip over the 3D view and no credit line burnt into snapshots, and the field-confirm form stays closed until the user asks: the **Field confirm** button at the top of the List tab (`#mfOpen`; the banner's button too when a banner is shown) opens it (`measureUI.openForm()`). The credits ("Aerial: City of Missoula 2026 ...") live inside the form and in the report. The form is optional: entering readings refines the numbers (area, pitch, lines) and rebuilds the 3D roof; nothing is locked before or after.
- **Field confirm form** (top of the List tab, `#measurePane`, once opened): the four value-label pills, the plan diagram (aerial, faces F1..Fn, taped edges T1 and T2),
  a desk-against-measured table (Inferred value with its range beside Measured, which reads "unknown" until entered), a gauge input per main face
  and two tape inputs in ft and in. The tapes are full wall runs, corner to corner on the outline, and are a check on the outline the desk estimate measured from the aerial traces and the 2019 lidar (`fieldConfirm.tapesAre: check`). Apply names every missing reading and does nothing else (nothing is filled in), refuses a gauge outside
  0.5 to 24, and otherwise **never blocks**: a gauge or tape that disagrees with the survey by more than 3 sigma is applied as typed and shown as
  a CONFLICT inline and in the warning summary. Only a tape scale outside 0.5 to 2.0 is not used (with a warning).
- **Rules and warnings** (below the form): the low-slope underlayment rule (any face from 2 to under 4 in 12: two layers, the List counts them once
  the roof is field-confirmed), steep-charge unknown (a pitch range that includes 7 in 12), the owner's penetration counts (not priced), the owner
  photo check table, and the warning summary (`#mfWarn`, open, no dismiss control: collapsing is not acknowledging). Inline notes sit on the faces
  and on the List's Underlayment and Shingles lines.
- **List lines** (`#sfListBody`): under each quantity `.sf-vlline` says "Inferred ± x%, measure on site, not in any total" on a desk estimate and
  "Measured ± x%" once confirmed. Credits (`#measureCredit`, and drawn into snapshots) read "Aerial: City of Missoula 2026. Lidar surface: ...".
- **Field-confirmed** (`'field-confirmed'`): `recompute` (the same maths as `roofmeasure/mt_field.py`) gives pitches, plan scale, areas and lines;
  `buildGlb` rebuilds the 3D roof and `loadHouseModel` loads it from a `blob:` URL; `S.glb.verified` carries the recomputed eave, rake, ridge, hip
  and valley lengths so the takeoff and the list use them. The banner turns green, the chip changes and the priced list and basket unlock.
  "Back to the desk estimate" reloads the original model. The project file keeps `measure: { id, tier, version, gauges, tapes, entries, validationLog }`: `entries` are the versioned owner readings (with the
  facing of each face, so a re-run of the pipeline cannot overwrite or mis-assign them), `validationLog` has one desk-against-measured entry per
  confirmation (area with ranges, each face, each tape, conflicts). Opening a project for the same house re-applies the readings.
- Area is plan area / cos(pitch) and a line is its plan length times sqrt(1 + s^2): exact for the numbers. The rebuilt mesh averages corner
  heights where two faces now disagree at a ridge (a few centimetres), so the studio's own 3D area reads up to about 0.3% under the formula.

## Tests

`node --test scripts/test/measure.test.mjs` checks the JS maths against `rooftec-roof-measure/tests/fixtures/mt/field-cases.json` (written by
`tests/test_missoula_field.py`; regenerate with `UPDATE_FIELD_CASES=1` after changing `mt_field.py`, then fix `measure.js` to match), the GLB
area and the plan diagram. `run_all.js measure` drives the page (see `testing.md`). Change the maths in both languages in the same commit.

## Changes of 2026-12-09
- The house desk estimate is on the outline fused from the two aerial traces: 26.7 squares (the state footprint gave 29.1). List lines now show line ranges of at least a quarter of the total (ridge and hip as one number at 15%); the desk range is lopsided when the outline holds non-roof cells; underlayment is "unknown until gauged" when the pitch range includes 4 in 12 (both quantities listed). `measure.js` `buildGlb` makes every face planar (corners are exact plane intersections) and `measure.test.mjs` re-measures the built GLB. The roof.json carries `lidarDimensions` (house depth and width, eave heights per side, garage drop, ground drop, chimney) and the takeoff report prints it. See rooftec-roof-measure `references/missoula.md`, "Outline from the aerial traces".
- Pricing is one rule now: a quantity prices only when its plus-minus meets a tolerance (area 3%, a line 6 in or 2%, a pitch from a gauge or a checked method within 0.25/12) from any source. `roofStudio.measure.status(id)`, `.priceLocked()` and `.setPrecision({id: {pct, validated: true, source}})` expose it; `buildQuote` takes `job.unmeasured = { slot: reason }` and leaves those lines out of the total with the shortfall. After a field confirm the house area is about ±3.3% (two tapes, traced outline), so prices stay locked until a validated precision outline brings it under 3%.
- Counted items and flashing (pipe boots, chimney flashing kits, flue collars, step and headwall flashing, box vents, ridge vent) are listed in the List under "Counted items and flashing", never priced; ridge vent and box vents are "unknown" (the 2022 roof).


## The house as a project (2026-12-09)
`scripts/house_project.py --site SITE [--renders DIR] [--body body.glb] [--drone RENDER]` builds the whole Missoula house project and is safe to rerun. It calls `add_missoula_house.py`, then writes:
- the `houses/index.json` entry with its **summary rows read from roof.json** (never typed: the first entry said 29.1 sq after the roof was 27.37), `report`, `media` and, when a body is given, `body`;
- `houses/missoula-house/report.html`, the takeoff report (status banner, area and lines, planes, every number with its label and range, rules and flags, lidar dimensions, counted items, **Renders**, **House body**, credits), and `media.json`, the render slots;
- with `--renders DIR`: `media/*.jpg` and `media/turntable_1080p.mp4`. Stills are scaled to 1600 px and compressed to at most 295 KB, crops (a name holding `eave` or `valley`) to 1600 px and 250 KB, the video is copied when it fits the site's room (at most 3 MB) and re-encoded H.264 (1080p first) when it does not. The 16-bit 4K PNGs never enter the site or git. Every render is labelled Illustrative;
- with `--body body.glb`: `body.gltf.json`, the house body as gzip-packed embedded glTF (same frame as roof.glb), its sha256 in `media.json`.
Without renders or a body the project ships with placeholders: dashed "Render pending" boxes in the report and "pending" on the card. `js/app.js` loads the body next to the roof (`loadHouseModel` opts.body), places the roof and body together so the walls stand on the ground, finds the roof planes on the roof alone, and re-attaches the body when a field confirm rebuilds the roof. The card gets a Renders link when the entry has `media`.
Tests: `node --test scripts/test/house-project.test.mjs` (card numbers equal roof.json, labels, slots inside the image budget, report links, no owner name, no address other than 2238 42nd St) and `run_all.js house` (card, report page, banner and price lock, body and its survival of a field confirm, Sioux Falls unchanged, desktop and phone).
Roof Layer Studio (the original artifact) has no `measure.js` or price lock: do not add the house to it as data only. See `handoffs/studio-lab/README.md`.

### The project thumbnail (drone.jpg)

`houses/missoula-house/drone.jpg` is rendered by the studio itself, so it matches what "Open project" shows: serve the built site (`test/serve.py SITE 8801`), then

    node scripts/render_drone.js http://127.0.0.1:8801 missoula-house out.png 150 0.74

(bearing overrides the saved view's to try angles; the last number is the framing, 0.74 fills the 4:3 frame). The script sets a clear summer afternoon, a light neutral ground and no haze, frames the saved view at 800x600 and writes the PNG; copy the keeper to `scripts/house_drone.jpg` (what `house_project.py` uses by default) or pass it with `--drone`. Look at it before committing. The saved view lives in `add_missoula_house.py` (`bearing`, `elevation` 23). A regenerate keeps the thumbnail because `house_project.py` always writes `drone.jpg` and sets `thumb` to it.
