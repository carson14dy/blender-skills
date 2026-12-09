# Validation results

Read the verdict first: nothing is `verified`. One roof, the Sioux Falls test house, has been compared with a hand-fitted model (section "Studio jobs study (2 roofs)" below): area, range and pitch agree, but 4 of its 5 line totals miss the Stage 1 limit, so the Stage 1 rule fails on it. The Missoula office is awaiting field numbers. Before that, three cross-checks all pass: the decoder and projection against other software, the pitch against lidar, and the outline against lidar.

Review round 1 (2026-11-16) re-derived the numbers below without this skill's code and re-ran everything on the 12 fixed buildings in `references/benchmark.md`. Review round 2 (same day) challenged round 1: it checked the lidar pitch rule on 30 more houses, checked the weather on the flight days, and added one benchmark building. The findings of both are in `references/review-log.md`.

To repeat any row, run `python3 scripts/roof.py measure --oid <footprint id> --out out/roofs --lidar`. Houses are listed by city footprint id only; addresses are kept out of this file on purpose.

## Pass rule for the accuracy study (written 2026-12-09, before the studio-jobs run)

This is the plan's Stage 1 rule (`plans/Next steps after advisor review.md`, step 5), adapted for the two studio jobs. It was written before any number below was produced, and a result may not change it afterwards.

**The Stage 1 rule (5 roofs).** 1) On every roof the true area is inside the range the tool printed. 2) No roof is more than 3% off on area, and the average error is within 1.5% either way. 3) The main pitch is within 1/4 in 12 on every roof. 4) Each line total (ridge, hip, valley, eave, rake) is within 3% or 2 ft on at least 4 of 5 roofs. 5) A pass earns "checked on 5 roofs", never "verified". The "verified" label needs the Stage 2 rule (20 roofs).

**What changes with 2 roofs.**

| | Sioux Falls test house, 1601 S Discovery Ave | Rooftec office, 2238 42nd St, Missoula |
|---|---|---|
| What counts as truth | The hand-fitted measured model (2020 USGS lidar, city 3D solid and footprint, 36 inspection photos): 23.9 +- 0.4 squares. It is a careful model, not a tape. Its own error is part of every comparison below. | Nothing yet. The truth row stays "awaiting field confirm" until a pitch gauge on 4 faces and a tape on 2 edges come in. |
| What can be scored | Area, pitch, ridge, valley, eave, rake. Hip is 0 in the model. | Nothing is scored against truth. The desk estimate is only checked against the 2026 aerial (outline) and the owner's facts (consistent, inconsistent, or can't tell). |
| Scored roofs | 1 | 0 |

So on 2 roofs only one roof has a truth, and the study can say "compared on 1 roof against a model, and checked for consistency on a second". The plan's counts do not scale down:

1. **Area inside the printed range** is tested with the model's own error as well. Two results are reported: the model value is inside the tool's printed range (the rule), and the two ranges overlap (a weaker, honest tie when the difference is smaller than the two errors together).
2. **3% on area** applies to the one scored roof. "Average within 1.5%" is the same number on one roof, so it is not an extra test.
3. **Pitch** passes at 0.25 in 12 or less from the model's main pitch.
4. **Line totals.** "4 of 5 roofs" becomes "this line passes on the scored roof": 80% of one roof rounds up to the one roof. Every line is shown, a miss is a miss, and a line whose model value is 0 (hip) passes at 2 ft or less.
5. **The label.** A pass on this study is evidence, not the Stage 1 pass. The most it may be called is "compared on 2 roofs" (and only once the office has its field numbers; until then, "compared on 1 roof, 1 awaiting field numbers"). The Stage 1 pass needs 5 roofs, at least 2 with a taped width. Nothing here may be called "verified".

**The desk method (Missoula) is judged by its own label.** The Missoula desk estimate does not claim the Stage 1 numbers. Its label says "area within about 5 to 10%, pitch within about one step in twelve" and prints a +-% range. When the desk method is run on Sioux Falls data, three questions are asked, each with a plain yes or no: is the model's area inside the printed range; is the area error 10% or less; is the main pitch within 1/12 of the model. The Stage 1 line and area limits are shown beside them for reference but are not the desk method's pass rule. A line total is a "pass" when it is within 3% or 2 ft, and the desk method has no printed range on lines, so a miss is only a finding.

**How the numbers are labelled.** Every value in the study table carries one of four labels: Measured (a model, a gauge or a tape), Inferred (fitted from public data: the skill and the desk method), Draft (an outline only, nothing fitted, such as a footprint's plan area), Illustrative (a worked example, never a quote). These are the measure lane's definitions. The office's truth row has no label until it has a value. Unknown is never 0: a value the data cannot give is written "unknown", not 0.

## Studio jobs study (2 roofs)

Run on 2026-12-09 against the rule above. Reproduce it with `python3 scripts/roof.py study --out out/study` (offline, about 80 s; it reads the committed fixtures in `tests/fixtures/study` and `tests/fixtures/mt/cache`). The raw numbers are in `references/study/results.json`, the tables as text in `references/study/results.md`. Labels: Measured = the hand-fitted model; Inferred = the skill with city 3D and lidar, and the desk method on lidar or on the raster; Draft = an outline only (a footprint's plan area). Nothing here is called verified.

**Verdict in one paragraph.** One roof (Sioux Falls) was scored against a hand-fitted model, and one (the office) was checked for consistency only, so this is "compared on 1 roof, 1 awaiting field numbers", not the Stage 1 pass. On Sioux Falls the skill's area, range and pitch pass; its line totals fail (4 of 5 lines), so the Stage 1 rule fails on this roof. The Missoula desk method, run on the same house, got the area to -2.5% and the pitch to -0.06 in 12 (it passes its own label on all 16 grid placements) but its line totals move by tens of feet with where the 3-ft raster happens to fall. For the office, the answer depends on one open fact, whether the east wall is straight. An independent 2023 trace at 5 cm per pixel (the alt-sources lane) and my own 2026 trace both show the house block's roof ending 3 to 5 m short of the garage's east edge; they agree to 1% on plan area (2,533 and 2,511 sq ft) and give 26.3 to 26.6 squares against the shipped 29.1 (-9%, at the low edge of the printed ±8.9%). The owner's "straight east wall" gives 30.2 squares (+3.9%) and is contradicted by both aerials. The footprint errs on the north (it takes in the deck) and on the garage (placed 1 to 2 m off).

### Sioux Falls test house, 1601 S Discovery Ave (city footprint 200151)

Truth is the hand-fitted model: 2,388 ± 38 sq ft (one standard deviation), 5.95/12, lines ridge 66.1, hip 0, valley 28.4, eave 100.0, rake 150.5 ft. The model was fitted to the same lidar and the same city footprint the tools read, so it is not independent of them; it also counts 23 sq ft of roof hidden under rake overhangs that no tool counts (visible from above: 2,366 sq ft). Footprint plan area is 2,100 sq ft, which at 5.95/12 alone gives 2,344 sq ft (-1.8%): that accounts for the skill's whole area error and most of the desk method's.

| Run (label) | Area sq ft | Error vs model | Printed range | Model inside | Pitch /12 | Ridge | Hip | Valley | Eave | Rake | Rule result |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Model (Measured) | 2,388 ± 38 | | | | 5.95 ± 0.05 | 66.1 ± 1.1 | 0 | 28.4 ± 1.5 | 100.0 ± 1.1 | 150.5 ± 3 | |
| (a) skill, city solid + lidar (Inferred) | 2,348 | -1.7% | 2,252 to 2,444 (±4.1%) | yes | 6.00 (+0.05) | 45.1 | 3.9 | 0.0 | 97.0 | 162.2 | Stage 1 **FAIL**: area, range, pitch pass; lines pass 1 of 5 |
| (b) desk method, 3-ft DSM from the 2020 lidar, city footprint (Inferred), median of 16 grid placements | 2,328 | -2.5% (-2.9 to -0.9) | 2,055 to 2,602 (±11.8%) | 16 of 16 | 5.89 (-0.06; 5.64 to 5.99) | 47.8 (38 to 72) | 21.9 (4 to 33) | 23.5 (0 to 54) | 101.5 (91 to 113) | 148.3 (119 to 188) | desk label **PASS** (16 of 16); Stage 1 lines fail |
| (b) with the cell value = mean of its points | 2,335 | -2.2% | ±10.9% | 16 of 16 | 5.93 | 45.3 | 21.1 | 21.1 | 103.0 | 135.9 | desk label PASS |
| (b) with the outline left as drawn | 2,330 | -2.4% | ±11.4% | 16 of 16 | 5.91 | 45.7 | 20.6 | 21.6 | 101.8 | 145.1 | desk label PASS |
| (c) as (b) on half the points, 2.6 per m², 48 draws | 2,325 | -2.7% (-29.5 to +6.4) | ±11.9% | 46 of 48 | 5.82 (5.43 to 6.19) | 43.4 (5 to 71) | 11.8 (0 to 56) | 20.7 (0 to 70) | 95.8 (61 to 133) | 153.1 (102 to 323) | desk label PASS on the median; 46 of 48 within 10% |

Line totals against the Stage 1 limit (3% or 2 ft): run (a) passes only the eave (-3.0 ft); ridge is 21 ft short, valley 28 ft short (the city solid has none: it drew the garage tie-in as a wall and the tool says so in its `eave-under-wall` flag), rake 12 ft long (+7.8%). In run (b), ridge passes on 0 of 16 placements, hip 0, valley 2, eave 8, rake 3. Ridge plus hip together (the cap run a roofer buys) is steadier: 49.0 ft in (a), 69.7 / 66.4 / 66.3 ft in the three versions of (b) against the model's 66.1.

What the numbers say:

1. **Area and pitch of the desk method hold.** It lands 1 to 3% under the model on every one of 16 raster placements (-0.9 to -2.9%) and within 0.06 in 12 on the median, so the label "area within about 5 to 10%, pitch within about one step in twelve" is met with room to spare on a clean outline. Most of the shortfall is the outline (the city footprint is 1.8% small); the plane fit adds about 0.7%.
2. **The printed ±11.8% is about five times the real error here**, because it assumes 0.30 m on every open edge and this footprint is far better than that. It is too loose on this roof, and this roof cannot tell whether it is too tight for the state footprint on the office: the outline sources differ.
3. **Line totals are not stable.** The 3-ft raster cannot resolve a ridge: the cells that straddle it fit neither slope within the 0.12 m plane tolerance, so a third, flat plane or a split ridge appears on some placements. The model has 5 faces; the desk fit found 5 on 6 of 16 placements and 3 to 12 on the others (the same artefact shows on a synthetic gable in `tests/test_study.py`). The area does not move because it comes from the outline and the pitch; the ridge, hip, valley and rake do.
4. **Half the points breaks it sometimes.** The Sioux Falls lidar is 5.3 points per m² on this roof, coarser than Montana's 2019 flight (8 pulses per m², QL1), so (b) is already the harder case and a coarser 2019 density was not available to test. Thinning to 2.6 per m² keeps the median but 2 of 48 draws lose a plane and the area falls 29%; only 31 of 48 stay within 3%. Voids were filled from neighbouring cells in every run, so this is not a gap artefact.
5. **Stage 1 line failure is in the line classes, not the outline or the pitch.** The plan says to look at which part failed. For the skill (a) it is the line classes: the city solid turns the garage tie-in into a wall (valley 0 and 39.5 ft of step flashing where the model has 28.4 ft of valley and 15.6 ft of step flashing) and splits the ridge (45.1 ft of ridge plus 17.8 ft of "top" edges, against 66.1). One roof is not enough to say it is general; the next four roofs will.

### Rooftec office, 2238 42nd St, Missoula (truth row: awaiting field confirm)

No tape or gauge reading exists, so nothing is scored. Two tests were made: the outline against the 2026 aerial, and the owner's facts against the 2019 surface raster. The owner's facts were extended on 2026-12-09 (the north wall is one flat two-story wall, a walkout; a large uncovered deck on the back; the east wall straight from the deck to the garage; concrete steps and the air conditioner on the east side, none of them roof), and the trace was redone with them (version 2). Then the alt-sources lane's independent 2023 trace arrived (`references/study/office-trace-alt-2023.json`, copied with its source from `origin/claude/alt-sources`) and **contradicts the straight east wall**, so three outlines are carried side by side and none is called the answer: version 1 (two east edges, the house block at the visible roof edge) and the 2023 trace agree; version 2 (straight wall) is the owner's fact taken literally.

**Outline from the aerial, version 2.** Five roof edges (north, west, south, the garage's west and south) were fitted on the brightness gradient of `references/office-example/aerial.jpg`, along the roof's own axes (13.46°, from the DSM plane fits; the free fit of the three clearest edges came out within 0.6° of it). The north edge is one straight line (115 of 115 samples within 1.5 px), as a flat north wall needs. The east wall is one straight edge from the deck to the garage; a tree hides it in the aerial, so it was placed from three sources that agree: the garage's east slope extended in the raster to its eave height (308 px along the roof axis, 11 roof-height cells, rms 0.03 m, slope 4.1/12), the aerial's weak fit of the garage's east edge (310 px), and the footprint's garage east edge (305 to 314 px). The mean is 309 px; the main block's own east end is not seen anywhere and is taken on the same line because the wall is straight. In version 1 the main block ended at the visible tree edge (277 px), 3.3 m short of the garage, a jog the owner says is not there and the garage's east slope in the raster does not allow. The trace's own error is about ±5% of its plan area (±0.3 m on clear edges, ±0.8 m on weak ones, ±0.5 m on the east wall), and the aerial is not a true orthophoto (position up to about 1 m, area and lengths little).

| Desk run on the office (all Inferred) | Area sq ft | Squares | Printed range | Pitch /12 | Ridge | Valley | Eave | Rake |
|---|---|---|---|---|---|---|---|---|
| State footprint, outline as drawn | 2,915 | 29.1 | 2,657 to 3,172 (±8.8%) | 3.83 | 90.0 | 26.8 | 122.2 | 131.8 |
| State footprint, outline squared (as shipped) | 2,911 | 29.1 | 2,651 to 3,170 (±8.9%) | 3.82 | 92.0 | 27.3 | 125.6 | 130.3 |
| Outline traced on the aerial, version 2 (straight east wall) | 3,024 | 30.2 | 2,756 to 3,292 (±8.9%) | 3.83 | 96.3 | 20.7 | 162.7 | 98.0 |
| Trace version 1, two east edges (jog) | 2,634 | 26.3 | 2,367 to 2,901 (±10.1%) | 3.81 | 86.4 | 18.6 | 142.7 | 116.7 |
| Independent 2023 trace, 5 cm per pixel (alt-sources lane; jog; no deck) | 2,659 | 26.6 | 2,401 to 2,916 (±9.7%) | 3.83 | 86.9 | 20.5 | 144.7 | 109.4 |

- **Plan area:** footprint 2,718 sq ft (the state's own figure is 2,721) against 2,883 ± 145 sq ft traced, 6.1% more. The sloped desk area on the trace is 3.9% above the shipped one, and each result lies inside the other's printed range. Step 6's wing fit (3,012 ± 89 sq ft on the squared footprint, same raster cells) lands within 0.4% of the trace result, which tests only that the two fits agree, not the outline.
- **Where the outlines differ,** from the raster (heights above the median ground; the eave is 3.0 m, the ridge 4.5 m): the footprint covers 38 cells (342 sq ft) the trace leaves out, 17 of them low (under 2.2 m; 16 are a strip along the north edge at 0.4 to 1.6 m); the trace covers 57 cells (513 sq ft) the footprint leaves out, 46 of them at tree height, which is the east end of the house block under the tree, a roof nobody sees and the trace infers from the straight-wall fact.
- **The north strip is the deck.** North of the roof's north edge the ground falls 2.4 m (the walkout), and the strip holds cells at 0.4 to 0.5 m (a level floor, about house-floor height) and at 1.4 to 1.6 m (a rail about 1 m above it): the deck and its rail, not a low roof and not a fence. The state footprint takes the deck as building, so its north edge sits about 2 m past the roof.
- **Lines still swing.** Ridge 92 to 96 ft, valley 27 to 21, eave 126 to 163, rake 130 to 98 between the shipped footprint and the version 2 trace; the eave and rake move by 30 ft or more. Do not quote desk ridge, hip, valley, eave or rake lengths to a customer. (Squaring the outline had cut the rake by only 1.5 ft: the jagged outline is not what moves it.)
- **Pitch** is 3.82 to 3.83 in 12 on every outline (faces 3.5 to 4.0; one step below 4/12). A pitch gauge decides.

**The independent 2023 trace against my outlines** (`outlineVsAlt2023` in `results.json`; all in the same local frame, plan areas):

| Outline | Plan sq ft | Overlap with the 2023 trace (IoU) | Only in it | Only in the 2023 trace |
|---|---|---|---|---|
| 2023 trace (5 cm/px, corners ±0.2 m, deck left out) | 2,533 ± 99 | 1.00 | | |
| My trace v1 (jog in the east wall) | 2,511 ± 150 | 0.88 | 147 | 169 |
| My trace v2 (straight east wall, owner fact) | 2,883 ± 145 | 0.80 | 467 | 117 |
| State footprint | 2,718 | 0.79 | 399 | 214 |

v1 and the 2023 trace are two images, two dates and two tracers, and agree to 0.9% in area and on the north eave (52.8 ft in the 2023 trace; mine 53.9 ft before the east wall was straightened). The 2023 trace also says the garage wing lies 1 to 2 m east of where the state footprint puts it (the footprint's garage west eave is 2 m too far west) and that the deck is 230 sq ft of the footprint (the county says 320 sq ft). My garage west edge (aerial 2026) lands within 0.3 m of the 2023 trace's. Version 2's east wall is 3.6 m east of the 2023 trace's house-block corner: that trace puts the roof end at the jog. So the straight east wall as I placed it is **not supported by the best imagery**; the raster only tells where the garage's east eave is (within about 1 m of the 2023 trace), not where the house block ends. Either the owner means a different wall (for example the wall at deck level, or the foundation) or the aerials mislead; the north-eave tape (about 53 ft with the jog, about 65 ft if straight) and T4 on the field sheet settle it.

**The owner's facts against the raster** (heights good to about 0.2 m; the raster cell is 0.91 m). The shipped office roof also carries the other worker's own check (`ownerCheck` in `roof.json`); these were computed from the raster and the aerial separately.

| Fact | Result | Numbers |
|---|---|---|
| The footprint includes the attached garage | consistent | the wing's 30 raster cells are at roof height and meet the house block at the same eave height (3.1 and 3.5 m). That it is a garage cannot be seen from above. |
| The garage roof is slightly lower than the house roof | consistent | ridge (highest 15% of cells) 4.59 m on the house, 4.25 m on the wing: 0.34 m (1.1 ft) lower. Eaves are level. |
| The garage gable faces the street; its ridge runs across the house ridge | consistent for the ridges, can't tell for the street | house ridge 103.5° true, wing ridge 14.1°, 89.4° apart. The wing has an east and a west face only, so its south end is a gable end. The street's direction is outside the raster. |
| The garage ties in with valleys, not a wall | consistent | 27.3 ft of valley and 0 ft of wall flashing in the fit; across the 6 neighbouring cell pairs where the house block meets the wing, the height step is 0.12 m on average and 0.23 m at most (a wall would show 0.5 m or more). A crease is visible on the aerial. |
| The north wall is one flat two-story wall (walkout) | consistent | the ground north of the house is 2.4 m below the ground south of it (82 and 47 cells); the north eave is one straight line in the aerial. |
| A large uncovered deck on the back | consistent | cells at 0.4 to 0.5 m and 1.4 to 1.6 m between the roof's north edge and the footprint's north edge, about 2 m wide: floor and rail. |
| The east wall is straight from the deck to the garage | can't tell; the footprint disagrees with it | the raster cannot see the main block's east end (cells past about 283 px are 5 to 14 m high, a tree). The footprint steps its east edge by 3.3 m, which a straight wall cannot do. The garage's east eave from the raster is at 308 px. |
| Concrete steps and the air conditioner are on the east side and are not roof | can't tell | no low cell group (0.3 to 1.5 m) lies in the footprint's east part; the cells there are tree height. The outline includes no low object there. |

**Is the printed ±8.9% honest?** At the edge, if the aerials are right; fine, if the owner's east wall is. (1) On Sioux Falls the desk method's real area error was 2.5% against a printed ±11.8%, so on a clean outline the range is far too wide. (2) On the office the shipped footprint gives 29.1 squares; the 2023 trace and my v1 give 26.6 and 26.3 (-8.7% and -9.5%), each just inside or just outside the shipped low end (2,651 sq ft against 2,659 and 2,634 of sloped area) and on the low side of it; the straight-wall version gives 30.2 (+3.9%). (3) The footprint errs in more than one way: it includes the deck (about 230 to 340 sq ft), places the garage 1 to 2 m off, and may miss part of the house block's east end if the wall is straight. (4) Whichever outline is right, the printed width is about the size of the disagreement between outlines, so it is a reasonable width; the centre depends on the east wall. A tilted range (more room below than above) is supported by the two agreeing aerial traces and withdrawn only if the owner's straight wall is confirmed by a tape.


### Sigma cross-check against the property-model-pipeline (Sioux Falls)

The question: does the pipeline's per-value σ (area, pitch, lines) match the spread measured here? Source: `property-model-pipeline/references/accuracy-budget.md` and its report format (branch `origin/claude/upbeat-franklin-at23bw`, the copy of Blender-Suite). What I could and could not do: I read the σ table and the report format. I did **not** run `pm.py` on Sioux Falls: its fit needs a hand-written wing spec (a judgement step), and the Sioux Falls "truth" came out of that pipeline's accuracy tier, so a rerun would not be independent. So this compares the σ the pipeline attaches to the Sioux Falls truth (area ±38 sq ft, pitch ±0.05 in 12, ridge ±1.1, valley ±1.5, eave ±1.1, rake ±3.0 ft, all 1σ) with what the public-data paths of this skill actually delivered on the same house. `study.sigma_check` computes it; numbers are in `references/study/results.json` (`sigmaCheck`).

| Quantity | Truth σ | (a) skill: error in σ | (b) desk, 16 offsets: rms error in σ (spread SD in σ) | (c) half density, 48 draws: rms in σ |
|---|---|---|---|---|
| Area | 38 sq ft (1.6%) | -40 sq ft = 1.1σ | 1.4σ (0.4σ) | 4.2σ |
| Pitch | 0.05 in 12 | +0.05 = 1.0σ | 2.5σ (1.8σ) | 4.0σ |
| Ridge | 1.1 ft | -21.0 ft = 19σ | 17.6σ (8.1σ) | 23.7σ |
| Valley | 1.5 ft | -28.4 ft = 19σ | 8.7σ (8.6σ) | 13.3σ |
| Eave | 1.1 ft | -3.0 ft = 2.7σ | 5.1σ (5.3σ) | 13.2σ |
| Rake | 3.0 ft | +11.7 ft = 3.9σ | 6.4σ (6.6σ) | 14.8σ |
| Hip | 0 (no hips) | +3.9 ft | +21 ft | +14 ft |

Reading it:

1. **Area and pitch: the σ class is not contradicted.** The skill is 1.1σ and 1.0σ off; the desk method is 1.4σ and 2.5σ off with a spread of a fraction of σ in area. That is what a σ of about 1.6% and 0.05 in 12 would predict for one house, and the pipeline's σ is about the size of what public data can deliver here. It is one house, and the truth is the pipeline's own model.
2. **Lines: no public-data path gets near the pipeline's printed line σ.** The pipeline prints ridge ±1.2 on 80 ft, valley ±1.7 on 31 ft, rake ±2.6 on 142 ft and eave ±1.8 on 125 ft for its Ames demo, i.e. 1.4 to 5.5% of the line. On Sioux Falls the city-solid path misses ridge and valley by 19σ and the 3-ft desk path by 9σ to 18σ, with grid-offset spread alone of 5σ to 8σ. Those σ come from point-level fits with a wing spec and photos; they are model-conditional, as step 6 of the measure lane also says ("conditional on the spec"). They must not be attached to a desk or city-solid line.
3. **The σ table's own default inputs against what I saw** (one house each, indicative): the table's "LiDAR roof outline" σ of spacing/2 + 0.15 m is about 0.37 m at Sioux Falls' 5 points per m², while the city footprint here sits about 0.03 m from the model's roof edge (its plan area is 1% under the model's over 79 m of open edge): the table is conservative for a clean outline, and on the office the footprint's real error was a class error (a 2 m deck, a tree-hidden end), which no edge σ describes. The ortho-trace σ of 0.5 to 1.0 m fits what I saw on the office (the aerial's north edge within about 0.5 m of the raster, the garage's west edge 0.4 to 0.8 m). The QL1 pitch σ of ±0.05 in 12 per facet is 2 to 10 times tighter than the 3-ft raster gives (spread SD 0.09 in 12 over grid offsets, small planes up to 0.9 off), and the 0.30 in 12 floor in `mt_field.py` is the right size. The σ table's 0.10 to 0.15 m height σ for QL2 is about three times the model's 4 cm robust spread, as step 6's variance factor of 0.12 to 0.18 also suggests.
4. **What would settle it:** run `pm.py` on Sioux Falls with a wing spec written *without* the photos and compare its area, pitch and line σ with this table, then score it with `study.score` over the same truth. Not done.

### The 6-inch check (owner target: every roof line within ±6 in = 0.152 m)

`study.six_inch_check` (and `python3 scripts/roof.py sixinch --records <json>`) scores any method per line type, independently: the share of lines within 0.152 m, the bias, the RMS, the empirical 95% half-width (the ± that would have been honest on those lines) and the coverage of the method's own printed 95% ±. A record is one line (or one line total: say which). Applied to Sioux Falls line totals against the model's totals, with no printed ± on any of them:

| Run | Ridge | Hip | Valley | Eave | Rake |
|---|---|---|---|---|---|
| (a) skill, within 6 in | 0 of 1 | 0 of 1 | 0 of 1 | 0 of 1 | 0 of 1 |
| (b) desk, 16 offsets: within 6 in; honest 95% ± | 0 of 16; ±8.5 m | 0 of 16; ±9.2 m | 0 of 16; ±8.7 m | 2 of 16; ±3.0 m | 0 of 16; ±10.0 m |
| (c) half density, 48 draws | 1 of 48; ±12.6 m | 12 of 48; ±12.1 m | 0 of 48; ±8.7 m | 1 of 48; ±10.8 m | 0 of 48; ±29.9 m |

(Totals, not pieces; the honest ± here is of a whole line total in metres.) No existing path comes near 6 in on any line, so the target is a different method's job (Worker P's, scored independently when it reports); this check was written and run before reading its claims.

### Recommended changes (recommendations only; no code in `mt_*.py` or `missoula.md` was touched)

1. **Hold the range's width; its centre is open.** The two agreeing aerial traces put the office 9% below the footprint-based figure (a lopsided range, more room below), the owner's straight east wall puts it 4% above. Keep ±8.8% to ±8.9% and decide the tilt after the north-eave tape (about 53 ft against about 65 ft).
2. **Flag non-roof cells in the outline, and roof hidden at its edge.** Raster cells inside the footprint far below the eave (here the deck and its rail, 17 cells at 0.4 to 1.6 m) or far above the ridge (trees) are not roof: flag them (`outline-includes-non-roof`, review). At the other end, tree-height cells touching the outline's edge, over a wall the plan says continues, mean the footprint may stop short (here the east end of the house block, 46 cells): flag it too (`roof-under-tree-at-outline`). Either flag should widen the range, not tilt it.
3. **Do not print desk line totals as numbers.** Ridge, hip, valley, eave and rake from the 3-ft raster moved by 20 to 70 ft across the 16 raster placements on Sioux Falls and by 4 to 37 ft on the office between the footprint and the traced outline. Print the cap run (ridge plus hip), which stayed within 6% of the model in all three versions, and show valley, eave and rake as ranges of at least ±25% until field-confirmed.
4. **Fix the ridge artefact in the plane fit.** Drop raster cells within one cell of a candidate ridge from the RANSAC fit (or raise the tolerance to 0.25 m for the cells next to a plane border) so a ridge row does not become a flat third plane. Check on the 4 placements of Sioux Falls that gave 7 to 12 planes.
5. **Keep the label "area within about 5 to 10%".** Sioux Falls supports "within 5%" on a clean outline and the office suggests up to 9 to 10%; one roof of each is not enough to narrow it.
6. **Field-form edges.** The form's T1 and T2 are pieces of the jagged footprint (edge 4 is 32.4 ft of a north eave of about 65 ft in the straight-east-wall trace; edge 6 is 27.3 ft against about 21 ft in the trace). A tape on a piece that has no corner at its end cannot be read off the roof. Choose the two edges from the traced or squared outline's full runs, so that each tape runs from corner to corner. `references/office-field-sheet.md` asks for the whole runs, the house block's depth and the east wall beside the form's two tapes.
7. **Stage 1 is unchanged.** `STUDY_PASSED` stays `False`. The rule's line clause (4 of 5 roofs) will be tested properly only from 5 roofs.

### Reproducing and extending

- `python3 scripts/roof.py study --out out/study` reruns everything offline. `--sioux-run <folder>` takes a fresh `measure --lidar` run of the house, `--phases N` changes the number of raster offsets (default 4 by 4).
- When the owner's gauge and tape numbers arrive, `python3 scripts/roof.py study --office-field references/study/office-field-input.json` makes the field-confirmed roof the office's truth and scores the footprint and trace estimates against it (`references/office-field-sheet.md` says what to take). It is not a Stage 1 roof: after it the study reads "compared on 2 roofs".
- Code: `scripts/roofmeasure/study.py` (`score`, `desk_from_points`, `trace_office`, `owner_checks`, `rerun_office_field`); tests: `tests/test_study.py`.

## Acceptance: house 235245 (city solid 79199)

| Check | Research note | This skill |
|---|---|---|
| Roof faces and wall faces | 7 and 24 | 7 and 24 |
| Pitch of all 7 faces as delivered | 5.6 to 6.1 in 12 | 5.63 to 6.10 in 12 |
| Sloped area as delivered | 3,269 sq ft | 3,269.2 sq ft |
| Sloped area after cleaning | not done | 3,265 sq ft (0.1% lower); 3,284 sq ft with the lidar pitch on the five checked planes |
| Plan area against footprint | 2,941 and 2,941 sq ft | 2,940.9 as delivered; 2,937.6 after cleaning (0.11% lower) |
| Main ridge | about 53.5 ft, level | 53.5 ft, level within 0.1 m |
| Highest point against footprint top | 0.27 ft lower | 0.28 ft lower |

The line totals differ from the research note on purpose. The note's rough classifier gave ridge 84.9, hip and valley 25.0, eave 116.2 and rake 245.9 ft, and warned that wall steps inflated the rake figure. This skill gives ridge 79.2, hip 1.9, valley 28.6, eave 112.8, rake 192.2, step flashing 25.7, headwall 25.0 and high edges 8.5 ft. The sets add up to 472 and 474 ft, so every edge is counted once; the wall joints are now their own classes.

## Live runs on the benchmark

The table of all 12 buildings, with areas, pitches, line totals and results, is in `references/benchmark.md`. In short:

- Eight houses and twin homes measure cleanly: 2 to 12 planes, 11 to 48 squares, pitches from 3.5 to 8 in 12.
- Four hard cases end as `site-check`, as they should: a 1911 house with extra faces in its solid (plan area 10% under the footprint), City Hall (flat roofs and equipment), and two houses occupied after the June 2023 capture.
- A point outside the city data fails with a clear message and writes nothing.
- Address lookup was tested in v1 on houses 235247 and 177261, and lat/lon lookup on 218452 from 55 ft away; all picked the right footprint.

## Independent re-derivation (review round 1)

A separate script with its own multipatch decoder, pyproj for the map conversion and a trimmed least-squares plane fit was run on all 12 buildings.

- Delivered sloped and plan areas match this skill to 0.1 sq ft on the 10 buildings that have no faces under the roof. (The independent script does not remove such faces.)
- Delivered plan area equals the city footprint area to 0.1 sq ft on 10 of 12 buildings. The solid is built on the footprint, so this checks the decoder and nothing more.
- Lidar pitches from the independent fit agree with this skill's fit within 0.05 in 12 on most clean main planes and within 0.12 on all of them.
- `proj.py` agrees with pyproj to 0.0033 ft.
- Edge classes on the simple gable 177261 check by hand: two eaves of 38.3 ft equal the ridge length, and four rakes of 15.1 ft plan length times the slope factor 1.049 give 63.5 ft.

## What the lidar comparison shows

Across 44 lidar-checked planes of 150 sq ft or more on eight houses, comparing lidar with the city pitch:

- Lidar reads steeper than the city by 0.16 in 12 (about 0.6 degree) on average. 92% of planes are within 1.5 degrees.
- Lidar pitches of main planes land on whole-number pitches, which is how roofs are framed: 7.85 to 7.99 on house 235247, 5.82 to 6.07 on 235248, 5.91 to 6.04 on 235245, 3.95 and 4.03 on 177261, and 4.85 to 4.99 on 176864. The city pitches of the same planes are 0.1 to 0.4 lower and scatter about twice as much.
- Lidar plane fits are clean: on the 38 planes the tool calls precise, the fit error is 0.01 to 0.05 m and the pitch standard error is 0.03 to 0.23 degree.
- This is why a precise lidar fit now supplies the pitch. It is indirect evidence until a roof is measured by hand.
- The lidar roof sits 0.09 to 0.24 m from the city solid horizontally, inside the 0.5 m target, and 0.07 to 0.14 m above it.

## The lidar pitch rule on 30 fresh houses (review round 2)

Round 1 decided that lidar supplies the pitch from 8 benchmark houses. Round 2 measured 30 single-family houses picked at random from the city footprint layer (occupied before 2020, seed and ids in the round 2 scratch folder) and looked at the 94 main planes with a precise lidar fit.

| Question | Lidar | City |
|---|---|---|
| Within 0.15 in 12 of a whole-number pitch (chance is 30%) | 85% | 50% |
| Mean offset from the nearest whole-number pitch | 0.04 below | 0.14 below |
| Spread between the large planes of one house (38 houses with the benchmark) | 0.09 in 12 | 0.15 in 12 |

- The lidar pitches of one house are closer together than its city pitches on 29 of the 33 houses that have two or more large planes.
- Lidar is steeper than the city on 90% of the planes, by 0.12 in 12 on average.
- Two flight lines over house 218452, at scan angles of -13 and +9 degrees, give 4.09 and 4.06, 6.76 and 6.80, and 4.10 and 4.09 in 12 on its three planes.
- Fitting each half of a plane on its own gives pitches that differ by about what the tool's standard error predicts (median 0.8 times, 18 planes). The standard error is honest on clean planes.
- There was no snow. Station `USW00014944` (Sioux Falls airport) recorded no snowfall and zero snow depth from 15 November to 22 December 2020, and the last snow before that (14 cm on 10 November) was gone by 15 November.
- Lidar roof planes sit about 0.1 m above the city roof planes while the ground heights agree. Snow would raise both, so this is not snow. It does not affect pitch.

The same sample showed what the plane fit cannot see: a tree 4 m above the north plane of 177261, something solid 0.7 to 1.5 m above two planes of 235247 (most likely dormers or an upper roof the city model lacks), and 28% of the largest plane of twin home 176864 lying 0.4 m lower than the model (both end thirds of that plane are lower; the city drew three roof sections as one face).

Review round 3 checked every flagged plane on 40 houses. The number of returns per laser pulse tells a tree from a solid surface with a wide gap: points above the roof are 83 to 100% multi-return and 2.4 to 6 m up over trees (6 planes), and 0 to 15% multi-return and 0.5 to 1.3 m up over solid surfaces (6 planes); one plane is mixed. The July 2025 NAIP photo shows the tree over 177261 and no tree at two of the "solid" houses. Trees now raise the `tree-over-roof` info flag, and `lidar-surface` is kept for surfaces the model lacks.

## What the lidar says about the outline

The verdict: the city outline is the roof edge to about 0.10 m (4 in), and nothing free can narrow that. Every area therefore carries a range of 2.3 to 4.4% on the clean benchmark houses.

Review round 3 measured the roof-edge position on 38 houses (the 8 clean benchmark houses and 30 random ones), on 145 straight eaves and rakes with a total length of 817 m. It counted lidar points that lie on the extension of a roof plane, by distance from the city outline, and it also used the strength of each return. "Offset" is lidar roof edge minus city outline; positive is outside the city line.

- Points whose pulse hit only the roof stop about 0.32 m inside the outline. Points whose pulse also hit the ground reach about 0.25 to 0.4 m outside it. The edge is taken to be midway, which assumes the laser spot is symmetric.
- That midpoint is +0.04 m at eaves and -0.05 m at rakes. With the tighter height band of rounds 1 and 2 the eaves read -0.04 m. The choice of band alone moves the answer by 0.08 m, and that is the limit of the method.
- The return strength gives -0.07 m at rakes. At eaves it is not usable: gutters reflect far more than shingles, and lidar sees them as roof.
- House averages scatter by 0.09 m, of which 0.08 m is lidar noise. The real spread between houses is about 0.05 m.
- A single edge scatters by 0.15 m. Edge lengths are therefore good to about 1 ft, even where the area is fine.
- So the city outline is the roof edge and not the wall line, which would sit 0.3 to 0.6 m further in. Lidar cannot say whether the line follows the shingle edge or the gutter lip, which are 4 to 5 in apart.
- On City Hall, where a parapet stands on the outline, the count stops 0.33 m inside. The method does not push edges outward by itself.
- NAIP 2025 photos (0.3 m) were tried as a second source. Roofs are shifted 0.3 to 1.5 m in them because the photo is not a true orthophoto, and one clean eave-to-eave length agreed with the city within 0.15 m. They cannot narrow the outline.

The details are in the research note `review-round-3.md`. The range the tool prints is explained in `references/accuracy.md`.

## Studio import check

`scripts/studio_check.mjs` loads `roof.glb` with the studio's own `GLTFLoader` path, `extractRoofPlanes()`, `analyzeRoof()` and `measureRoof()` from branch `rooftec-lab` (three 0.186.1), headless in Node.

- On 11 of the 12 benchmark buildings the unmodified studio used the mesh named `Roof`, found the same number of planes as `roof.json`, and measured the same area within 0.15% (0.6% on City Hall). This now includes planes whose pitch came from lidar, because the GLB is re-tilted with the numbers.
- Review round 4 ran it again on 2026-11-16 against `rooftec-lab` at commit `39fe9e1`, whose `roof-geometry.js` has changed since round 1. Result: 12 of 13 benchmark buildings pass (building 14 included), with the same plane count and the area within 0.14% (0.58% on City Hall). Three houses measured from a cold cache and three held-out houses pass too.
- It fails on 204065, where the studio finds 8 of 9 planes. That building is `site-check`.
- Review round 5 ran it on 51 random houses. 43 pass. The other 8 fail on the plane count alone (the studio groups triangles within 4 degrees and 6 cm into one plane), and their area agrees within 0.3%. Before round 5, four more failed on area: a city face with a twisted corner was triangulated wrongly and the GLB held up to 2.9% more roof than `roof.json`. City Hall's 0.6% was the same bug and is now 0.00%.
- The studio's own ridge, hip and valley totals match `roof.json` on four buildings only (the three simplest roofs and City Hall). It treats any edge that slopes more than 0.6 degrees as not level, and it has no wall-flashing class. The one-line patch in `patches/` closes most of the gap; it was tested in v1 and not re-tested in review round 1.

The check was not run in a real browser. That takes about 5 minutes with `?glb=roof.glb` on the studio's local server.

## Unit tests

`python3 -m unittest discover -s tests` runs 79 tests in under 3 seconds with no network. They cover the decoder, synthetic gable, hip, lean-to and butterfly roofs with hand-computed answers, the 235245 acceptance numbers, both map conversions against PROJ reference values, the lidar plane fit, its standard error and the reconcile rule (on synthetic points and on 5,308 real lidar points), the re-tilt, the three output files, the offline cache and the command line. Eight of them are regression tests for the bugs found in review round 1, nine cover the fixes and new checks of review round 2 (points off the roof surface, permits, the site-check status, and a download that is cut off), nine cover review round 3 (tree or dormer, a pitch confirmed by another plane, the area range, slanted edges, a plane that faces another way in lidar, the permit cache, repair permits, and two report fixes), six cover review round 4 (rakes of a nearly flat plane, a confirmed pitch far from the city pitch, a small plane lidar cannot settle, flag severities, the strip under an overhang, and a solid with no roof faces), and four cover review round 5 (a low wall that must stay a wall after the re-tilt, a city face with a twisted corner in the GLB, and the two limits on the small-plane rule).

## Timing and load

A first run with lidar took 8 seconds for house 235245 and made 21 requests: 2 to the city and 19 to the public lidar bucket, 2.7 MB in total. A repeat run took 0.3 seconds and made no request.

## Not yet validated

1. Almost no comparison with ground truth: one roof, against a hand-fitted model that is not independent of the lidar and footprint (see the studio jobs study above), and the office once its tape and gauge numbers arrive. The rule "lidar supplies the pitch" depends on the 5-roof study most.
2. Only 13 benchmark buildings, and 4 of them are in one neighbourhood. The 30 extra houses of review round 2 and the 20 of review round 4 were used for the pitch rules and the flag counts; nobody compared their line totals with a photo or a tape.
3. The strip of lower roof under an upper roof's overhang (review round 4). It follows from the geometry, and its size depends on an overhang nobody has measured.
4. The plan area. Lidar confirms the outline only to 4 in, which is 2.3 to 5.4% of the area depending on the house (see above). Whether the city line follows the shingle edge or the gutter lip is not known.
5. The `lidar-surface` thresholds (10% of points 0.3 m off the surface, 25% at ground level) were set on 43 houses. Round 3 checked the tree calls against photos; a 0.3 m photo cannot show a dormer, so the "solid surface" calls rest on lidar alone.
6. The reconcile thresholds were set on this benchmark and are not tuned against truth.
