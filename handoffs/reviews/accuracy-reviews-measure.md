# Accuracy lane's review of the measure lane (claude/missoula-measure)

Reviewed at `f5db932` (2026-12-09), by the accuracy-study lane. Scope asked: the owner rules 1 to 5, the desk ±, the outline regularisation. I read `mt_export.py` (`area_range_desk`, `quantity_records`, `take_off_rules`), `mt_desk.py` (`regularize_outline`), `mt_field.py` (the σ constants), the studio's `measure.md`, `references/missoula.md` and `handoffs/missoula-measure/step6-office-pipeline.md`. I ran nothing of theirs except through `roofmeasure.study` (offline, the committed fixtures). No file of theirs was edited. Evidence numbers are from `references/study/results.json` and the "Studio jobs study (2 roofs)" section of `references/validation.md` on `claude/accuracy-study`. Two roofs only: Sioux Falls against a hand-fitted model, and the office against an outline traced on its aerial (no tape yet). Nothing below is a measurement of the office.

## What holds up

1. **Pitch ±.** The pitch half-width (1 degree or twice the fit's standard error) and the 0.30 in 12 DSM σ floor in `mt_field.py` fit what I saw: on Sioux Falls the desk pitch was 5.89 against 5.95 (median) and 5.64 to 5.99 over 16 grid placements.
2. **Aerial and raster line up.** `datum_shift` and the local frame: the north roof edge fitted on the aerial (v = 39.5 px) and the first roof-height raster cells (v about 39) agree to about 0.5 m, so the aerial and the DSM are in one frame. The three clearest aerial edges ran within 0.6 degrees of the DSM plane axes.
3. **Owner facts.** All four checkable facts hold in the raster with numbers (garage ridge 0.33 m lower; ridges 89.4 degrees apart; 27 ft valley, 0 ft wall, largest cell step 0.23 m at the tie-in). Their step 6 numbers agree (0.19 m).
4. **Unknown is not zero**, conflicts never block, entries kept apart from the fit: sound, and my own tests follow the same rule.
5. **Step 6's honesty** about shared inputs (pipeline and desk use the same cells, so agreement tests the fit, not the survey) is right.

## Findings

### F1 (high): the line ± are far too tight

`LINE_PM_PER_PIECE_M = 0.42` added in quadrature over pieces gives the office ridge (2 pieces) ±1.9 ft, valley (2 pieces) ±1.9 ft, eave (5 pieces) ±3.1 ft, rake (9 pieces) ±4.1 ft. The line error is not edge position, it is how the 3-ft raster is cut into planes and lines. Evidence:

| Line | Printed ± (their rule) | Spread over 16 grid placements, Sioux Falls (3-ft DSM from the 2020 lidar, city footprint) | Footprint vs traced outline on the office |
|---|---|---|---|
| Ridge | ±1.9 ft (2 pieces) | 38 to 72 ft | 92.0 vs 86.4 |
| Valley | ±1.9 ft | 0 to 54 ft | 27.3 vs 18.6 |
| Eave | ±3.1 ft (5 pieces) | 91 to 113 ft | 125.6 vs 142.7 |
| Rake | ±4.1 ft (9 pieces) | 119 to 188 ft | 130.3 vs 116.7 |

A third, flat plane appears at the ridge row on some placements (3-ft cells straddling a ridge fit neither slope within the 0.12 m RANSAC tolerance); 5 faces were found on 6 of 16 placements, 3 to 12 on the rest. The line ± should be at least a quarter of the line for ridge, hip, valley and eave, and the studio's "Inferred ± x%" under List lines gives a false sense of precision until it is. Ridge plus hip together stayed within 6% of the model in all three versions, so that sum can carry a tighter ±.

### F2 (high, corrected 2026-12-09 after the owner's walkout facts): the footprint errs both ways, so the symmetric ± is not contradicted

**Final update (same day): the straight east wall is rejected.** The leaf-off 2023 aerial (alt-sources lane, 5 cm/px), the Microsoft and OSM polygons and the owner all say the garage sticks out 4.6 ± 0.3 m east of the house block. The office on set-back outlines is 26.3 to 27.0 squares (shipped 29.1), so the footprint-overshoot reading of F2 stands: the footprint includes the deck, and the recommendation is to flag and subtract non-roof cells and keep a symmetric range. See `references/validation.md`.

**Second update (same day).** The alt-sources lane's independent 2023 trace (5 cm/px) agrees with my first trace (two east edges) to 0.9% in plan area and contradicts the straight east wall, so the footprint-overshoot reading is back in play (desk 26.3 to 26.6 squares on the aerial traces, 30.2 only with the straight wall). Both outlines are carried in `validation.md`; the tilt of the range waits for the north-eave tape.

**Correction.** The first version of this finding said the footprint only overshoots and recommended a lopsided range. That came from a trace with two separate east edges. With the owner's facts (a walkout; a large uncovered deck on the back; the east wall straight from the deck to the garage) the 0.4 to 1.6 m strip is the deck and its rail (not a fence), and the redone trace puts the east wall straight at the garage's east eave: 30.2 squares against the shipped 29.1 (+3.9%), inside both printed ranges. The footprint includes the deck (over by about 2 m along the north) and probably misses the east end of the house block under a tree (under). The recommendation is now: keep the range symmetric, and add two flags (non-roof cells in the outline; tree-height cells at an outline edge). The original text follows, kept for the record.

### (original F2) the area ± is symmetric but the evidence is one-sided

`area_range_desk` puts 0.30 m on every open edge, both ways. Two roofs, two answers: on Sioux Falls the real error was -2.5% against a printed ±11.8% (five times too wide); on the office the traced outline gives 26.3 squares against the shipped 29.1 (-9.5%), at the low edge of ±8.9%. The cause on the office is that the state footprint takes in non-roof: 17 cells at 0.4 to 1.6 m (a fence strip along the north edge, 1 to 2 m outside the visible roof) and 10 at tree height, in the part of the footprint the trace leaves out (27 of the footprint's 302 cells). A footprint made from lidar can only overshoot on those, so the range should extend further down than up. Recommendation: a lopsided range (for example +6% / -12% on the office) and an `outline-includes-non-roof` flag counting footprint cells far below the eave or far above the ridge. The trace has its own ±6%, so this is a strong hint, not a measurement; the tape decides.

### F3 (medium): the outline regularisation fixes rotation, not the real outline error

`regularize_outline` turned the office outline 7.3 degrees, snapped 24 edges and dropped 49 jogs: sloped area moved -0.13% (2,915 to 2,911), the rake 131.8 to 130.3 ft. So the guess that the jagged outline inflated the rake is not borne out; the traced outline gives 116.7 ft. On the Sioux Falls footprint (already square, turned 0.0 degrees) squaring changed the area by +0.1% and narrowed the ridge spread (19 to 72 ft raw, 38 to 72 ft squared), a small stability gain. Risks: the guard `abs(R.area - F.area) / F.area > 0.15` is loose (the review flag at 3% is the real guard); an edge within 15 degrees of an axis is snapped even when the wall is really angled (a bay, a 10-degree kink), which is not tested; and it is validated on one roof. The `outline-regularised` flag text says what changed, which is good. It does nothing about the north strip or the tree cells (F2), which are the larger errors.

### F4 (medium): the low-slope rule treats a point pitch as exact, the steep rule does not

`take_off_rules` applies `low-slope-underlayment` when `pitchIn12 < 4.0` (the office reads 3.82), but `steep-charge-unknown` uses the pitch range. On the office the range is about 3.6 to 4.0 and the owner calls it 3 to 4 in 12; roofs are framed at whole-number pitches and the nearest step is 4. The rule as built can add a second layer of underlayment on a 4/12 roof. Apply the same test as for 7 in 12: when the range includes 4 in 12, say "unknown until gauged" (a name such as `low-slope-underlayment-unknown`), and list the extra layer as a possible line, not a quantity. I could not check the code section numbers quoted in the rule text (IRC R905.1.1 and R905.2.2) against the code from here; someone should.

### F5 (medium): two-tape rescale and fragment edges

`recompute` scales the outline uniformly along and across the first tape, and the form's T1 and T2 are pieces of the jagged footprint: edge 4 is 32.4 ft of a north eave of about 54 ft in the trace, and edge 6 is 27.3 ft against about 21 ft. A tape on a piece that ends at no corner cannot be read off the roof, and one uniform scale cannot repair a footprint that is wrong by different amounts on different sides (north depth about 39 ft in the outline against about 36 ft in the trace, the wing's length by 6 ft). The 3σ conflict test assumes an edge σ of 0.15 m; the office's north edge sits 1 to 2 m from where the aerial and the raster put the roof, so on this house a correct tape will often raise a conflict (applied as typed, which is the right behaviour). Recommendation: choose the two tapes from corner-to-corner runs of the squared or traced outline, and take the house block's depth as a third reading. `references/office-field-sheet.md` asks for whole runs and the depth; the form does not yet.

### F6 (medium, partly superseded): step 6's conclusion on the valley

*Update 2026-12-09:* with the final set-back trace the desk area is 2,698 sq ft (27.0 squares) against step 6's wing fit of 3,012 ± 89 on the shipped footprint (the wing fit shares the footprint's outline, so it is 10% above the aerial-based figures); the desk valley is 18.7 ft against the wing fit's 18.1 ± 2.3, the desk eave 142.5 ft against 160.5 and the rake 123.1 against 104.9. So the lines still depend on the outline and the method; the classification point below stands.


Step 6 trusts the desk's valley and calls the pipeline's valley and flashing split "wrong for this house". The classification part stands (the owner says valleys only and the raster shows no wall: 0.23 m largest step). The length part is not supported: with the outline traced on the aerial, the desk valley falls from 27.3 to 18.6 ft, which is the pipeline's 18.1 ± 2.3 ft, and the desk eave and rake move toward the pipeline's too (143 against 160 ft; 117 against 105 ft). So the length differences between the two methods are mostly the outline they share, not the plane fitting. Also: both methods use the squared footprint, so the +3.5% area difference and "the desk's ±8.9% is more honest" are both conditional on that outline; if the trace is right, both overshoot by about 10 to 14%.

### F7 (low): labels

Their definitions: Draft = outline only, Inferred = the desk fit. The study used "Draft" for desk fits; I am changing that to match theirs (a fitted desk estimate is Inferred, the footprint's plan area is Draft). The four-label scheme is easy to misread for a number that is both an outline value and fitted; keep the label per quantity as they do.

### F8 (low): two model planes can share one fit

`_fits_for` maps each model plane to the nearest fitted plane's statistics, so two model planes (a split face) can show the same cell count and rating (seen on Sioux Falls: 84 cells twice, and a 10 sq ft plane next to a 404 sq ft one on the office trace). The pitch rating then counts the same cells twice. Cosmetic for area, but the rating feeds the ± and the `weak-pitch-fit` flag.

## Suggested checks for the measure lane (none needs new data)

1. Add `tests/fixtures/study/sf-200151` (city footprint and lidar points) as a regression for the desk method on a second roof; `roofmeasure.study.desk_from_points` runs it in 1 s.
2. After F1 and F2 change, rerun `python3 scripts/roof.py study`; the study reports coverage (truth inside the printed range on all 16 placements today) and the spread of each line.
3. When the owner's tape and gauge numbers arrive, `roof.py study --office-field` settles F2, F3 and F6 for the office; until then they are hints.
