# Advisor review, checkpoint 2: junction model, outline consensus, lines-lane spec, precision verdicts

Independent check, 2026-12-09. Recomputed from the lanes' committed artifacts with the advisor's own code
(`advisor-checkpoint-1/indep3.py` planes and roof model, run on the new outlines; `advisor-checkpoint-2/blend4.py` for the bundle).

Reviewed: `claude/missoula-measure` 5234770 (includes 7b4be4e and f5e3b85), `claude/roof-history` 174675f,
`claude/roof-lines` fc0ac3c, bundle `rj-904432`. The precision lane has not posted a sha; its refit and J4 are **not scored** here.

## Verdict

**The junction model is right in shape and its area agrees with mine. Under the precision rule no value is Measured:
area, eave, rake, ridge and main pitch are Inferred; valleys and the garage pitch are Draft. ±6 in on every line is not reachable
from this data without a tape.**

## (a) Measure lane junction model against the lidar

Same consensus outline (plan 2,608 ft² by my shoelace; the lane has 2,606.9), my planes against the lane's:

| Quantity | Lane, 5234770 | Advisor | Difference |
|---|---|---|---|
| Sloped area, squares | 27.31 | 27.48 | 0.6% |
| Ridge, ft | 88.7 (52.7 + 36.1) | 89.1 (52.7 + 36.4) | 0.4 |
| Valley, ft | 22.8 (18.9 + 3.9) | 24.9 (20.8 + 4.1) | 2.1 |
| Wall flashing, ft | 0 | 0 | 0 |
| Eave, ft | 145.9 | 142.4 | 3.5 |
| Rake, ft | 110.8 | 108.9 | 1.9 |
| Pitch main N / S | 3.80 / 3.80 | 3.93 / 3.95 | 0.13 to 0.15 |
| Pitch garage E / W | 3.62 / 3.62 (tied) | 4.06 / 4.07 | **0.44** |

- Reproduces: `roof.py desk --offline --wings --trace trace-consensus.json` returns 27.31 squares and the committed planes to the last digit.
  `pytest tests/test_missoula*.py`: 66 passed. `node --test measure.test.mjs` from a full checkout: 16 of 16.
- **Shape: confirmed.** Two valleys, no wall, no step. The east valley meets the main east edge and the west valley runs to the inner corner, as in my model.
- **Garage pitch 3.62 is an average, not a fit.** Without `--wings` the same tool gives E 4.06 (19 cells) and W 3.39 (36 cells); the tie blends them.
  Against the clean interior cells the lane's garage planes tilt away by 0.036 to 0.038 m per m, i.e. 0.43 to 0.45 in 12 too low, on both faces.
  Other sources: lines lane 3.92 (tied), photo lane 4.57 ± 0.60. Face 4 still prints ±0.23, which does not reach 4.06.
- **West valley is 1.9 ft shorter than mine** because the lane's garage west eave sits 0.19 m above the main south eave, so the valley stops at 3.04 m,
  0.6 m inside the corner. That also leaves a sliver: eave 7 runs 2 ft past the corner and edge 16 is a 2.0 ft rake back to it.
  About 4 ft of the lane's 256.7 ft of eave + rake is that sliver (my eave + rake is 251.3; the outline's plan perimeter is 245.7).
- The lane's ± values (area 9.5%, eave and rake 25%, ridge 40%, valley 60%) all cover these differences.

## (a) Roof-history outline consensus

- Ring recomputed: 2,608.4 ft², perimeter 245.7 ft. Matches its 2,605 ± 35 (own frame) and 245.6.
- Against the 2023 clicked trace (alt-sources), same eight corners:

  | | NW–NE | NE–E3 | E3–GNE | GNE–GSE | GSE–GSW | GSW–J7 | J7–SW | SW–NW |
  |---|---|---|---|---|---|---|---|---|
  | Consensus, ft | 52.0 | 28.5 | 14.2 | 26.8 | 30.8 | 21.2 | 36.8 | 35.4 |
  | 2023 click, ft | 52.8 | 28.4 | 15.3 | 26.2 | 30.2 | 20.7 | 34.5 | 33.8 |
  | Difference, ft | -0.8 | 0.1 | -1.1 | 0.6 | 0.6 | 0.5 | 2.3 | 1.6 |

  Corners moved 3 to 30 in (SW 30, GSW 22). The consensus states ±0.5 to 0.7 ft per edge at one sigma.
- The raster supports the consensus on the south side: the cell row 4.8 m south of the ridge still reads 2.83 to 2.90 m (roof), so the south eave is
  nearer the consensus line (5.4 m run) than the 2023 click (4.9 to 5.1 m).
- **Its ±35 ft² (1.3%) is too tight to call the area Measured.** Its own epochs give 2,602, 2,628 and 2,667 ft²; the clicked trace of the 2023 image
  gives 2,533; Microsoft 2,555; FEMA 2,591. That is 2,533 to 2,667, about ±2.6% around 2,600, before the gutter question.
- Edge meaning is mixed. `edge_reading_2023.json`: the north, main south and garage east lines are the **outer gutter lip**; the garage west line is the
  roof-to-gutter boundary with the lip 26 cm further out; the rakes are plain roof edge. So the ring is not one definition. The measure lane's flag
  (−1.6% if every edge is a lip) is right to carry it and right not to apply it.
- Garage ridge position along the gable, from the west: roof-history 0.51 ± 0.05 (aerial) and 0.49 (lidar), photo lane 0.395 ± 0.05, mine 0.44 on this ring.
  Spread 0.40 to 0.51. This is what decides whether one tied garage pitch is fair.

## (b) Lines-lane spec fc0ac3c: "owner facts 6 of 6"

**Not against the owner's full list.** Its office model is fitted on the state footprint, and its README says the deck cells, the straight north eave
and the fused outline are "not done".

- `results/missoula-office/model.json`: facets sum to 2,938 ft² = **29.38 squares**; north facet 1,221 ft² with a north eave height of 2.28 m (the deck).
- Garage wing east edge at x = 9.07 m, house block at 8.83 m: **0.24 m** past the house, not about 4.3 m.
- The model file still holds 3.3 ft of headwall and 2.4 ft of sidewall edges; the report sets wall flashing to 0 by a step-artifact rule.
- Its six facts (cross gable, lower ridge, valleys, and so on) do match. The two it does not test, deck-not-roof and garage-east, fail.
- Its valley, 29.2 ± 4.6 ft, is on the wrong outline. Its tied pitch, 3.92, agrees with my cells.
- Use it as a method check. Do not take office numbers from it.

## Verdict per value under the precision rule (area ±3%, lines max(6 in, 2%), pitch ±0.25 in 12)

| Value | Lane figure | Independent spread | Verdict |
|---|---|---|---|
| Sloped area | 27.31 sq | 26.7 to 27.5 by outline; lip −1.6%; pitch ±0.8% → about ±5% | **Inferred** |
| Outline plan area | 2,607 ft² | 2,533 to 2,667 | **Inferred** (the lane labels it Draft; either is safe) |
| Pitch, main N and S | 3.80 | 3.80 to 3.95 (photo 3.49 ± 0.40) | **Inferred**; closest to passing, one gauge reading closes it |
| Pitch, garage E and W | 3.62 | 3.39 to 4.57 | **Draft** until gauged; print ±0.5 on both faces |
| Eave total | 145.9 ft | 142.4 to 145.9; edges ±0.5 to 2.3 ft each | **Inferred** |
| Rake total | 110.8 ft | 108.9 to 110.8 | **Inferred** |
| Ridge total | 88.7 ft | 88.7 to 89.1 on this outline; 87.2 on the 2023 click | **Inferred** (rule needs ±1.8 ft; the garage ridge end moves 0.6 ft per 0.2 ft of ridge drop) |
| Valleys | 22.8 ft | 22.8, 24.9, 25.2, 29.2 | **Draft** |
| Wall flashing | 0 | owner fact | given by the owner, not measured |
| Chimneys 2, flue 1, boots 3 | counts | owner fact; positions ±0.6 m | counts given by the owner; positions **Inferred** |

Nothing meets the rule, so nothing prices. The lane's own labels agree except the garage pitch, which it calls Inferred ±0.23 on face 4.

## Is ±6 in on every line reachable without a tape or better lidar?

**No.**

- Eaves and rakes from the 5 cm aerials: each fitted line is good to about 4 in in shape, so a length between two lines is ±6 to 8 in at one sigma by the
  roof-history lane's own table, ±12 to 16 in at 95%. The gutter-lip question adds 4 to 5 in per eave and differs edge to edge.
  Two independent reads of the same 2023 image differ by 0.1 to 2.3 ft.
- Ridges and valleys cannot be seen in the imagery. They come from 3-ft lidar cells: ridge ends ±1 to 2 ft, valleys ±2 to 6 ft.
- A tape on two or three edges fixes scale and edge meaning, and brings eaves and rakes to about ±2 in. Ridge and valley still need a tape or a gauge on
  each garage face.
- Denser public lidar would fix ridge height, eave height and valleys to a few inches vertically, but its point spacing (about 14 in at 8 points per m²)
  still cannot place an eave edge to 6 in on its own.

## Findings held from checkpoint 1: status at 5234770

| Checkpoint 1 finding | Status |
|---|---|
| 1. Refit not committed, 29.1-sq files | Closed. Office example and site house read 27.31 sq |
| 2. Junction: one valley, hidden step, headwall in the bundle | **Closed** in the desk model and in bundle rj-904432 (two valleys 18.9 + 3.9 ft, no wall curve, facets planar to 0.4 mm) |
| 3. Area ± too tight | Closed for the desk (±9.5%). The roof-history ±1.3% should not be used as the area ± |
| 4. Garage pitch ± | **Open.** Face 3 now ±0.5, face 4 still ±0.23; the tied 3.62 sits 0.44 below the clean cells |
| 5. Extra eave and rake footage | Mostly closed. About 4 ft of corner sliver remains (edges 7 and 16) |
| 6. Pricing gate | Closed. Untaped lines stay Inferred after field confirm, a CONFLICT value is never Measured, counted items reach the List (16 of 16 tests) |
| 7. Owner facts | Desk: all rows match or "cannot check". "Garage ties in with valleys" still prints "cannot tell" although the model now has two valleys |
| 8. Units | Ground scale and the international foot are applied (my plan area on the ring is 2,608.2 against the lane's 2,606.9). The 3-ft grid origin is still unverified |
| Gutter lip | Flagged by the lane, −1.6%, not applied. Correct handling |

**Bundle rj-904432** (measured in Blender): roof 2,730.5 ft² = 27.30 sq, plan 2,607 ft², pitches 3.80 / 3.80 / 3.62 / 3.62, curves eave 145.9, rake 110.8, ridge 88.7,
valley 22.8, no headwall or sidewall. North wall base at −2.39 m (walkout). No identifying text in the file. Still wrong or missing for a render:

- Walls stand exactly on the roof edge (wall and roof bounding boxes are equal), so there is no overhang and the body is 0.3 to 0.45 m too big per side.
- No fascia, soffit or gutters; no chimneys, flue or boots (positions are in `roof.json` but not in the blend); no deck, no steps.
- The 4 ft corner sliver and the garage pitch carry over from the desk model.

## Safe to render

- rj-904432 as an Illustrative massing view of the roof planes only. Wait for the next bundle for anything shown to the owner.

## Safe to quote

- Nothing. Internal desk figure: 27.3 squares, range 26 to 28.5; main pitch 3.8 to 4.0.

## Must fix before either

1. Garage pitch: untie or widen. Print 3.9 ± 0.5 on both faces and label it Draft until gauged.
2. Remove the corner sliver (run the west valley to the inner corner or level the two eaves).
3. Next bundle: overhang, fascia and gutters, the two chimneys on the north slope, flue, three boots.
4. Do not pass the roof-history ±35 ft² into the area ±; keep the source spread.
5. Lines lane: rerun the office on the consensus outline before quoting "6 of 6".
6. Precision lane: post a sha; its refit and J4 are unscored.
