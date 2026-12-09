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
- **Field confirm form** (top of the List tab, `#measurePane`): the plan diagram (aerial, faces F1..Fn, taped edges T1 and T2), a gauge input per
  main face (`roof.json fieldConfirm.faces`), two tape inputs in ft and in (`fieldConfirm.tapes`). Apply refuses a missing reading (names each one),
  a gauge outside 0.5 to 24, and a tape that puts the scale outside 0.7 to 1.3 (the wrong edge).
- **Field-confirmed** (`'field-confirmed'`): `recompute` (the same maths as `roofmeasure/mt_field.py`) gives pitches, plan scale, areas and lines;
  `buildGlb` rebuilds the 3D roof and `loadHouseModel` loads it from a `blob:` URL; `S.glb.verified` carries the recomputed eave, rake, ridge, hip
  and valley lengths so the takeoff and the list use them. The banner turns green, the chip changes and the priced list and basket unlock.
  "Back to the desk estimate" reloads the original model. The project file keeps `measure: { id, tier, gauges, tapes }`; opening a project for
  the same house re-applies the readings.
- Area is plan area / cos(pitch) and a line is its plan length times sqrt(1 + s^2): exact for the numbers. The rebuilt mesh averages corner
  heights where two faces now disagree at a ridge (a few centimetres), so the studio's own 3D area reads up to about 0.3% under the formula.

## Tests

`node --test scripts/test/measure.test.mjs` checks the JS maths against `rooftec-roof-measure/tests/fixtures/mt/field-cases.json` (written by
`tests/test_missoula_field.py`; regenerate with `UPDATE_FIELD_CASES=1` after changing `mt_field.py`, then fix `measure.js` to match), the GLB
area and the plan diagram. `run_all.js measure` drives the page (see `testing.md`). Change the maths in both languages in the same commit.
