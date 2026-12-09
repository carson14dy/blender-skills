# Advisor review, checkpoint 1: Missoula office roof (2238 42nd St)

Independent check, run cold on 2026-12-09. Nothing here is a lane's claim: every number below was recomputed
or re-measured by the advisor. Scripts are in `advisor-checkpoint-1/` (paths point at a scratch folder; `SCRATCH`
marks where).

Reviewed: `claude/missoula-measure` 8721c33, `claude/accuracy-study` ae1c09f (the branch head has since moved to
b0e5187, not reviewed), `claude/alt-sources` 0fcb5c1, `claude/photo-measure` 58493e5.

## Verdict

**The area holds (26.5 to 26.7 squares). The lines at the garage junction, the garage pitch and the quoted ± do not.
Nothing is Measured, so nothing may be priced. The GPU bundle rj-3d1c6f breaks an owner fact and should not be rendered
as the office.**

## How the advisor recomputed it

- Own Lambert projection for EPSG 6514, own reader for the cached 3-ft DSM (`dsm-278200_324379_40x43.tif`).
- Outline: the two committed traces. The "fused" outline is not in git (finding 1).
- Planes: plain least squares on cells picked by position (north, south, garage west, garage east), 12 cm trim.
- Roof surface: main gable and garage gable, the higher one wins, garage gable ends at the main ridge.
  Area = sum of plan area / cos(pitch) per face on a 2 cm grid. Lines from where faces meet and from the outline in 3D.
- Lane tool rerun offline with each trace (`roof.py desk --offline --trace ...`).
- The bundle's `model_site.blend` opened with Blender 5.3 (bpy) and measured face by face.

## Numbers side by side

| Quantity | Advisor, 2023 trace | Advisor, 2026 v1 trace | Lane tool rerun, 2023 trace | Cited refit (desk) | Bundle blend (pipeline) |
|---|---|---|---|---|---|
| Plan area, ft² | 2,533.0 | 2,511.4 | 2,532.9 | n/a | 2,561 |
| Sloped area, squares | **26.69** | 26.46 | 26.59 | 26.69 | **26.80** |
| Pitch main N / S | 3.93 / 3.95 | same cells | 3.82 / 3.82 (tied) | 3.82 / 3.82 | 3.81 / 3.82 |
| Pitch garage W / E | 4.07 / 4.06 | same cells | 3.52 / 4.10 | 3.52 / 3.99 | 3.95 / **2.98** |
| Ridge, ft | 87.2 | 88.5 | 86.9 | 86.9 | **78.5** |
| Valley, ft | **25.1** (20.6 + 4.5) | 25.9 | 20.5 (one piece) | 20.3 | **5.6** |
| Wall flashing, ft | 0 | 0 | 0 (a 3.7 ft step is labelled rake) | 0 | **12.6 headwall + 2.0 sidewall** |
| Eave, ft | 139.4 | 141.7 | 144.7 | 145.6 | 135.2 |
| Rake, ft | 108.0 | 106.1 | 109.4 | 108.9 | 127.7 |
| Eave + rake, ft | 247.4 | 247.8 | 254.1 | 254.5 | 262.9 |
| Garage ridge below main ridge | 0.79 ft | | 0.7 ft | | 0.82 ft (4.56 vs 4.31 m) |
| Garage ridge position in the gable span, from the west | 0.42 | | | | 0.42 |

Plan perimeter of the 2023 trace is 241.9 ft, so eave + rake cannot be far above about 247 ft in 3D.

## Findings, ranked by effect on the order or the price

### 1. The refit is not in git; the committed office files are still the old 29.1-square model (2.4 squares too many)

- `references/office-example/roof.json`, `takeoff.md` and the studio's `site/houses/missoula-office/roof.json` at 8721c33
  all say 29.11 squares, outline source `state-footprint`, ridge 92.0, valley 27.3, eave 125.6, rake 130.3.
- `git grep -e '26\.69' -e '26\.80' origin/claude/missoula-measure` finds only the bundle zip and an unrelated price file.
- The fused outline file is not committed on any of the four branches.
- The lane tool cannot rerun the refit offline: `Could not measure: offline and not cached: .../dsm-278200_324379_41x43.tif`.
  The advisor rebuilt that window from the accuracy lane's fixtures (the overlap is bit-identical) to get 26.59.
- Size: the old model keeps the roofless deck (about 231 ft², 2.4 squares) and has the garage nearly flush on the east
  (0.24 m, against 4.65 m in the trace). Anyone ordering from the committed files over-orders about 8%.

### 2. Garage junction: no output obeys "valleys, no wall flashing"

- Advisor model: two valleys, 20.6 ft (west) and 4.5 ft (east), no step. Total 25.1 ft.
- Desk rerun: one valley, 20.5 ft. Its east side is edge 14, `rake` 3.74 ft from (6.22, -1.53, 4.28) to (7.25, -1.08, 4.50),
  where the garage east face sits at 3.96 m and the main south face at 4.50 m: a 0.54 m step, not a line where two planes
  meet. The owner photo check still prints "1 valley piece(s), 0 wall-flashing piece(s): matches". Valley short by about 4.5 ft.
- Bundle blend: `valley (5.6 ft)`, `headwall (12.6 ft)`, `sidewall (2.0 ft)`. The garage ridge stops at (5.51, -4.00), the main
  roof's south eave line, 26.1 ft long. The raster shows it going on: cells along the garage ridge line read 4.2 to 4.3 m for
  another 3.5 m north, where the main south face would be 2.9 to 4.0 m. So the blend's ridge is about 8.7 ft short (78.5 vs
  87.2), its valleys about 19.5 ft short, and it adds 14.6 ft of wall flashing the owner says is not there.
- Order effect: valley metal and valley ice-and-water 25 ft vs 20 vs 5.6; ridge cap 87 vs 78.5 ft; 14.6 ft of flashing
  that should not be ordered.

### 3. The ± on area is too tight (0.84 squares quoted, about 2 is honest)

- alt-sources gives its own outline 1σ as 3.9% of area: ±1.04 squares at 1σ, ±2.1 at the 2σ the take-off prints.
- The lane tool itself prints ±2.58 squares (9.7%) for the same roof. The pipeline's ±0.84 (3.1%) is three times tighter
  for the same outline and the same cells.
- The two traces agree on area to 0.9% (2,533 vs 2,511 ft²), but corner by corner they do not:

  | Corner | NW | NE | E3 | GNE | GSE | GSW | J7 | SW |
  |---|---|---|---|---|---|---|---|---|
  | 2026 v1 minus 2023, inches | 21 | 21 | 73 | 70 | 36 | 16 | 11 | 17 |

  Edge lengths differ by 1 to 87 in. The three worst corners are under a tree in the 2026 aerial. The five clear ones
  still differ by 11 to 21 in.
- Order effect: ±2 squares is about ±6 bundles. The 6-inch target is not met by any line yet.

### 4. Garage pitch: spread is 3.0 to 4.6 in 12, quoted ±0.23

| Source | Garage W | Garage E |
|---|---|---|
| Desk, state footprint (committed) | 3.82 | 3.54 |
| Desk rerun, 2023 trace | 3.52 | 4.10 |
| Cited refit | 3.52 | 3.99 |
| Advisor least squares | 4.07 (3.85 to 4.08 by cell choice) | 4.06 (3.49 to 4.19 by half-cell shift) |
| Bundle blend facets | 3.95 | 2.98 |
| Photo lane, joint solve | 4.57 ± 0.60 (one value for the garage) | |

- The desk's own two runs moved W by 0.30 and E by 0.56 when only the outline changed. That is the lane's own measured
  spread and it is larger than the printed ±0.23.
- Blend F4 at 2.98 against the desk's 3.99 ± 0.23 (2σ) is past 3σ and is not flagged CONFLICT.
- Main faces: advisor 3.93 / 3.95 against 3.82 ± 0.23. Inside.
- Order effect: area moves only ±0.75% per 0.3 in 12. The real effect is the low-slope rule: every estimate straddles
  4 in 12, so one or two layers of underlayment over 26.7 squares cannot be decided from the desk. A gauge decides it.

### 5. Eave and rake totals carry 6 to 15 ft that is not roof edge

- Desk rerun: 254.1 ft against the advisor's 247.4. The extra is the 3.7 ft step (finding 2), two slivers (1.6 and 0.6 ft)
  and 10.3 ft of garage eave on the main east gable where the advisor has 5.2 ft.
- Blend: 262.9 ft. It has an 8.7 ft rake on the garage's north end and a 12.7 ft main rake down to the south-east corner,
  both of which only exist if the garage stops at a wall.
- Order effect: drip edge and starter, 25 ten-foot pieces vs 26 to 27.

### 6. Pricing gate and the order list

- Desk tier is locked: no prices. Lane tests pass (`node --test measure.test.mjs`: 15 of 15; `pytest tests/test_missoula*.py`: 53 passed).
- After field confirm (a gauge per face and two tapes), `measure.js` line 545 labels every line `Measured`, ridge and
  valley included, though no one taped them. Their desk labels are Draft with ±40% and ±60%. Those lines then price.
- `measure.js` line 564 shows CONFLICT as a warning on the covering line; the advisor did not find it blocking the price.
  Needs a check.
- Missing from `quote.js` `lineRules`: pipe boots (3), chimney flashing (2), flue collar (1). They are in `roof.json`
  `penetrations` but reach no order line. There is no step or headwall flashing line and no box-vent line at all.
- Ridge vent defaults to on. Whether the 2022 roof has one is unknown, so it should read unknown, not a length.
- Nothing is double-counted in the list. Nothing is priced at desk tier.

### 7. Owner facts, one by one

| Owner fact | Committed roof.json (29.1 sq) | Refit desk (2023 trace) | Bundle blend |
|---|---|---|---|
| Garage sticks out east past the house | **No**: 0.24 m, should be about 4.65 m | Yes, 4.65 m | Yes, walls 4.16 m, eaves 4.5 m |
| Concrete steps behind it are not roof | Partly inside the outline (23 ft²) | Yes | Yes, but no steps drawn |
| Garage roof about 0.7 ft lower | 0.7 ft | 0.7 ft (advisor 0.79) | 0.82 ft |
| Garage gable faces the street | Yes | Yes | Yes |
| Valleys, no wall flashing | One valley, step hidden | **One valley, 0.54 m step labelled rake** | **No: 12.6 ft headwall, 2.0 ft sidewall, 5.6 ft valley** |
| North side one flat 2-story walkout wall | Not modelled | Not modelled | Yes: north wall base at -2.33 m, terrain -2.36 m |
| Deck is not roof | **No: about 231 ft² of deck counted as roof** | Yes | Yes, but no deck drawn |
| 2 chimneys on the north slope near the ridge, 1 flue, 3 boots | Counts only, no positions | Counts only | **None in the blend** |
| No solar panels | None | None | None |
| Re-roofed 2022 | Photo check prints "differs" (county says 2021) | Same | n/a |

- The owner's fact should win over the county's remodel year. alt-sources found a permit finished 2022-03-10 that supports it.
- alt-sources reads the chimney as "one brick stack with two caps". The owner says 2 chimneys. The owner's count stands.

### 8. Units, datum and projection: no error that moves the order

- EPSG 6514 in metres: the advisor's own projection gives the origin at (254403.987, 296634.364) against the lane's
  (254403.986, 296634.368). Convergence -3.317°. Both match.
- 0.10214 and 0.05107 m per pixel are the Web Mercator pixel times cos(latitude). That is the sphere. On the ellipsoid the
  pixel is 0.10232 m east-west and 0.10200 m north-south: -0.18% and +0.14%. On the 52.8 ft north eave that is 1.1 in.
  Area changes by 0.04%. It matters only for the 6-inch target.
- State-plane grid to ground: scale 0.999398 and height factor 0.999848 are not applied. Ground lengths are 0.075% longer
  (0.5 in on 52.8 ft), area 0.15% larger (0.04 squares).
- `units.py` converts Montana metres with the US survey foot (1200/3937); `mt_pipeline.py` also uses 0.3048 and 0.3048006.
  The difference is 2 parts per million. Harmless, but three foot definitions in one module.
- The 3-ft cell is taken as exactly 0.9144 m with edges at multiples of it. If the state grid were in US survey feet the
  cell index would be off by 0.5 m at this easting. No service extent or origin is committed to show which. Unverified.
- Datum shift: the measure lane uses (-1.47, 1.047) Mercator m; the alt-sources trace implies (-1.546, 1.128). 5 cm apart on the ground.

### 9. Smaller points

- Photo lane: its ridge position, 0.395 ± 0.051 from the west, agrees with the advisor's 0.42. The desk's 0.605 came from
  the old outline with the garage 2 m too far west. The report's top still says "No photo has been measured yet" above the
  joint-solve table.
- accuracy-study: the rejected v2 trace (30.2 squares, straight east wall) is still the default `office-trace.json` and
  still a row in `results.md`.
- Privacy: bundle blend is clean (uncompressed file, no city, street, number, coordinates or path in bytes or datablocks).
  No street photo is committed. Four other street addresses appear in docs and tests on these branches (a public building
  used as the Sioux Falls example, two in `test_roofmeasure.py`, one placeholder in `test_report.py`). The rule allows two.
- Blend facets are planar to 0.0000 m. The buildGlb planarity test passes.

## Safe to render

- A new bundle built from the 2023-trace outline with the garage gable run into the main south face (two valleys, no wall),
  labelled Illustrative.
- Walls, walkout and terrain of rj-3d1c6f are fine as they are.

## Safe to quote

- Nothing. Every value is Draft or Inferred.
- As an internal desk figure only: 26.6 ± 2 squares, main pitch 3.8 to 4.0 in 12.

## Must fix before either

1. Commit the refit: fused outline, `roof.json`, `takeoff.md`, site house, and the raster windows the trace run needs.
2. Rebuild the garage junction in both the desk fit and the wing spec so it has two valleys and no wall; then rebuild the bundle.
3. Widen the area ± to the outline's own sigma (about ±2 squares at 2σ) and the garage pitch ± to about 0.5 in 12.
4. Keep ridge, valley and untaped lines out of `Measured` after field confirm, or tape them.
5. Add order lines for the 3 boots, 2 chimney flashings and 1 flue; put the chimneys in the model on the north slope.
6. Retire the 29.1-square files and the v2 trace so no one orders from them.

## Addendum: north slope rise and run, and gutter bias (asked by the coordinator; precision lane c0d95fb)

**North slope, from the DSM (`advisor-checkpoint-1/north.py`).** Median height of the clear cells in 3-ft rows across the main block:

| Distance north of the ridge, m | 0 (ridge) | 0.7 | 1.6 | 2.5 | 3.4 | 4.4 | 5.3 (last full roof row) | 6.2 | 7.1 |
|---|---|---|---|---|---|---|---|---|---|
| Height, m | 4.62 (fit) | 4.37 | 4.10 | 3.80 | 3.48 | 3.18 | 2.92, mixed with 0.44 | 1.42 | 1.61 |

- Slope of the medians: 1.19 m over 3.66 m = 3.9 in 12. The 2D fit gives 3.93.
- Ridge sits 0.9 m north of the frame origin line, at 4.62 to 4.65 m.
- North eave on the 2023 trace: run 5.37 m, eave height about 2.86 m, **rise about 1.76 m**. On the 2026 v1 trace the run is 5.83 m.
- The precision lane's image reading (run 5.1 m, rise 1.6 m) is 3.76 in 12. Same slope, eave 0.3 m nearer the ridge. The raster cannot settle
  0.3 m: the roof ends somewhere between 4.9 and 5.7 m from the ridge (one mixed cell row).
- **The 2.3 m rise is the old committed model only.** Its north plane runs to the deck line at 2.28 m (ridge 4.61 m), a run of about 7.3 m.
  The deck and its rail read 0.4 to 1.6 m in the raster, so that plane is about 2 m too wide. The pitch was fitted on interior cells and is not
  affected; the area is (the 231 ft² in finding 1). The refit and the blend have the north eave at 2.78 to 2.83 m, rise 1.73 to 1.78 m.

**Precision lane eave lengths against the two traces (ft):**

| Edge | Precision | 2023 trace | 2026 v1 trace |
|---|---|---|---|
| Main north | 51.9 | 52.8 | 54.0 |
| Main south to garage corner | 36.2 | 34.5 | 36.5 |
| Garage east | 26.0 | 26.2 | 20.6 |
| Garage west | 22.6 | 20.7 | 20.6 |
| Garage south | 30.6 | 30.2 | 28.4 |

Its stated 95% range is ±0.47 to 0.68 ft, but it differs from the 2023 trace of the same image by 0.2 to 1.9 ft (garage west 1.9, main south 1.7).
Three of five edges are outside its own range. Either the range is too tight or the two lanes pick different corners at the garage junction.

**Gutter bias.** No lane measures or corrects it.

- The precision lane keeps to the edge nearest its first guess so that "a shadow or a gutter" does not win (`precision/edgefit.py` line 159) and
  names the edge meaning as a systematic its scatter cannot show (`precision/outline.py` line 8). It does not measure the offset.
  alt-sources calls its trace "roof edge (drip line)"
  without saying how the gutter was told apart from the shingle edge. The skill's own `accuracy.md` line 139 lists "whether the outline follows
  the shingles or the gutter" as not known.
- The blend draws gutters on four eaves (main north and south, garage east and west), 0.12 to 0.14 m proud of the fascia.
- If the bright edge in the aerial is the gutter lip, each eave line sits about 4 to 5 in outside the drip edge. Effect: every rake and every
  eave-to-eave width reads up to 9 in long, and plan area gains about 139 ft × 0.37 ft = 51 ft², roughly 0.5 square (2%).
- That is inside the ±2 squares for ordering but is larger than the 6-inch target on its own. One tape from drip edge to drip edge across a
  gable end settles it.

## Recheck of finding 1 at the new head (missoula-measure 31d8492)

**Finding 1 is closed.** Checked from a clean export of 31d8492:

- `references/office-example/roof.json` and `site/houses/missoula-office/roof.json`: 26.69 squares, plan 2,543.5 ft², outline source `trace`,
  pitches 3.82 / 3.82 / 3.99 / 3.52, ridge 86.9, valley 20.3, eave 145.6, rake 108.9. `takeoff.md` reads 26.7 squares, range 2,410 to 2,927 ft².
- `references/office-example/trace-fused.json` is there: 8 corners, local and EPSG:6514. Advisor shoelace: 2,543.8 ft².
  With the advisor's own planes on that ring: about 26.8 squares (0.4% above the lane).
- The `41x43` DSM and DTM windows are in the fixtures. `roof.py desk --offline --trace trace-fused.json` now runs with 0 requests and
  returns 26.69 squares and the same four line totals. `pytest tests/test_missoula*.py`: 62 passed.
- The printed area range is now ±9.7% (about ±2.6 squares), which also answers finding 3 for the desk figure. The pipeline's ±0.84 is a separate number.

Still open at 31d8492: finding 2 (one valley, 20.33 ft; the east valley and the step are unchanged), finding 4 (garage pitch 3.52 / 3.99
still ±0.23), finding 5, finding 6, and the bundle rj-3d1c6f. Those go to checkpoint 2.
