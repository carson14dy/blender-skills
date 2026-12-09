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
| `houses/<id>/aerial.jpg` | the 2026 city aerial crop under the plan diagram (about 25 KB) |
| `houses/<id>/detail.json` | `verified` line totals for the takeoff, like Sioux Falls' detail.json |
| `lab/data/sun-<id>.json` | lat, lon, America/Denver; the sun tab needs it or it falls back to the Sioux Falls longitude |

A house without `measure` (Sioux Falls, presets) has no tier: no banner, no chip, no form, prices as before.

## Behaviour

- **Desk estimate** (`S.measure.tier = 'desk-estimate'`): amber banner at the top of the panel and a chip on the 3D view, both with the label
  "Desk estimate from a 2019 survey: area within about 5 to 10%, pitch within about one step in twelve". `ctx.priceLocked()` is true, so the List
  tab renders the crew layout (quantities, no prices) with a "Prices are locked" note, hides Open full list and Download CSV, copies a text list
  without prices, and the supplier cards' Basket estimate says "Locked".
- **Field confirm form** (top of the List tab, `#measurePane`): the four value-label pills, the plan diagram (aerial, faces F1..Fn, taped edges T1 and T2),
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
- The office desk estimate is on the outline fused from the two aerial traces: 26.7 squares (the state footprint gave 29.1). List lines now show line ranges of at least a quarter of the total (ridge and hip as one number at 15%); the desk range is lopsided when the outline holds non-roof cells; underlayment is "unknown until gauged" when the pitch range includes 4 in 12 (both quantities listed). `measure.js` `buildGlb` makes every face planar (corners are exact plane intersections) and `measure.test.mjs` re-measures the built GLB. The roof.json carries `lidarDimensions` (house depth and width, eave heights per side, garage drop, ground drop, chimney) and the takeoff report prints it. See rooftec-roof-measure `references/missoula.md`, "Outline from the aerial traces".
- Pricing is one rule now: a quantity prices only when its plus-minus meets a tolerance (area 3%, a line 6 in or 2%, a pitch from a gauge or a checked method within 0.25/12) from any source. `roofStudio.measure.status(id)`, `.priceLocked()` and `.setPrecision({id: {pct, validated: true, source}})` expose it; `buildQuote` takes `job.unmeasured = { slot: reason }` and leaves those lines out of the total with the shortfall. After a field confirm the office area is about ±3.3% (two tapes, traced outline), so prices stay locked until a validated precision outline brings it under 3%.
- Counted items and flashing (pipe boots, chimney flashing kits, flue collars, step and headwall flashing, box vents, ridge vent) are listed in the List under "Counted items and flashing", never priced; ridge vent and box vents are "unknown" (the 2022 roof).

