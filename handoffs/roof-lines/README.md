# Roof lines from wings (lane G): hand-off

Owner request: "fix the line lengths so ridge and valley are accurate", by the Blender-Suite method "Model, don't trace".
Branch `claude/roof-lines`. Method, rules, limits: `.claude/skills/rooftec-roof-measure/references/wings.md`.

## What is in the branch

| File | What |
|---|---|
| `scripts/roofmeasure/wings.py` | the wing model: proposals from planes, BIC choice, `fusion` fit, lines with 1 sigma, gates G3 / G5, owner facts, spec / model export, Sioux Falls (`fit_city`) and Missoula (`fit_desk`) entry calls |
| `scripts/roofmeasure/_propmodel/` | Blender-Suite `roofgeom.py`, `fusion.py`, `edges.py`, `units.py` copied unchanged (`SOURCE.md`) |
| `scripts/roofmeasure/pipeline.py`, `export.py`, `scripts/roof.py` | `roof.py measure --lidar --wings` (off by default); `summary.edgeTotals` from the wings when the fit passes G3, the solid's totals kept in `summary.edgeTotalsCitySolid` |
| `handoffs/roof-lines/mt_desk.patch` | the Missoula desk call for the measure lane to apply (`git apply`): `mt_pipeline.run(..., wings=False)` and `roof.py desk --wings` |
| `tests/test_wings.py` | 15 tests, about 60 s: exact answer keys from `roofgeom` (gable, hip, cross gable valleys, hip + gable, 3-ft DSM), spec round trip, owner facts, the roof.json switch |
| `scripts/wings_dsm_study.py`, `wings_benchmark.py`, `wings_vhomes.py` | the 16-offset 3-ft DSM study, the 13-house benchmark, the Blender-Suite virtual-home answer keys |
| `handoffs/roof-lines/results/` | the results below as JSON and the Blender-Suite specs of the two named houses |

## How the measure lane applies the Missoula call

```bash
git apply --check handoffs/roof-lines/mt_desk.patch && git apply handoffs/roof-lines/mt_desk.patch
python3 scripts/roof.py desk --address "2238 42nd St, Missoula, MT" --out out/roofs --owner-facts references/office-example/owner-facts.json --wings
```

The patch adds one `wings` argument to `mt_pipeline.run` and, after `mt_export.build_roof_json`, three lines:
`wres = WG.fit_desk(F, P, res, facts=owner, outline_sigma=...)` (F the regularised outline, P the cells inside it, res the
`mt_desk.estimate` result) and `WG.apply_to_roof_json(doc, wres, ...)`, which also updates the `line-*` records of `doc["quantities"]`
(value, plusMinus = 2 sigma, label Inferred). For the field-confirmed tier pass the gauge readings as fusion observations,
`extra_obs=[{"target": "pitch@", "xy": [x, y], "value": "5/12", "sigma": "0.25/12", "kind": "gauge", ...}]` (and tapes as
`edge.eave` totals or `footprint.perimeter`): the lines are then labelled Measured.

## Scoring rules used

The accuracy lane's `roofmeasure/study.py` on `origin/claude/accuracy-study` was not pushed when this was run, so the plan's own
rule is used: each line within 3% or 2 ft of the truth (the larger), area within 0.5% of the skill's own, pitch unchanged.
Truth for the Sioux Falls test house (footprint 200151, 1601 S Discovery Ave): the hand-fitted Blender-Suite model in
`handoffs/studio-lab/site/houses/1601-s-discovery-ave/detail.json`: 2,388 sq ft, 5.95/12, ridge 66.1, valley 28.4, hip 0, eave 100.0,
rake 150.5 ft (step flashing 15.6, headwall 4.1).

## Results (final code, all runs offline from the cached public data)

Plan rule used: a line passes when it is within 3% or 2 ft of the truth (the larger). Truth for the test house is the hand-fitted
Blender-Suite model. Per-offset rows are in `results/dsm_study_*.json`; the Blender-Suite specs of the two named houses are in
`results/sioux-falls-200151/` and `results/missoula-office/` (`spec.json`, `model.json`).

### Sioux Falls test house (footprint 200151), city solid + 3DEP lidar, `roof.py measure --lidar --wings`

| Line (ft) | Truth | Skill before | Wings +- 1 sigma | Limit | Result |
|---|---|---|---|---|---|
| ridge | 66.1 | 45.1 | 67.4 +- 1.8 | 2.0 | pass |
| hip | 0 | 3.9 | 0 (absent, not unknown) | 2.0 | pass |
| valley | 28.4 | 0 | 26.5 +- 1.4 | 2.0 | pass (1.9 ft, marginal) |
| eave | 100.0 | 97.0 | 97.2 +- 1.2 | 3.0 | pass (2.8 ft, marginal) |
| rake | 150.5 | 162.2 | 147.4 +- 2.1 | 4.5 | pass |
| area | 2,388 | 2,348 | 2,348 (unchanged, the solid's) | | pass |

Wing model: three gables, roof_z rms 0.073 m, gate G3 passed. Step flashing 18.5 +- 1.6 ft and headwall 5.3 +- 1.7 ft are reported
(hand-fitted 15.6 and 4.1). The `wings-disagree` flag lists the solid's 45.1 ft ridge and 0 ft valley next to the wings.

### 3-ft DSM, 16 grid offsets, without owner facts

| Line | Truth (ft) | Limit | Desk range | Desk spread | Desk within | Wings range | Wings spread | Wings within |
|---|---|---|---|---|---|---|---|---|
| ridge | 66.1 | 2.0 | 38.3 to 59.5 | 21.2 | 0/16 | 60.0 to 68.0 | 8.0 | 4/16 |
| hip | 0.0 | 2.0 | 9.8 to 27.3 | 17.5 | 0/16 | 0.0 to 0.0 | 0.0 | 16/16 |
| valley | 28.4 | 2.0 | 20.1 to 28.6 | 8.5 | 2/16 | 7.5 to 34.8 | 27.3 | 0/16 |
| eave | 100.0 | 3.0 | 99.2 to 111.8 | 12.6 | 9/16 | 96.8 to 104.1 | 7.3 | 12/16 |
| rake | 150.5 | 4.5 | 119.2 to 190.3 | 71.1 | 1/16 | 135.1 to 165.1 | 30.0 | 7/16 |


### 3-ft DSM, 16 grid offsets, with owner facts (garage gable faces the street, lower, ties in with valleys)

| Line | Truth (ft) | Limit | Desk range | Desk spread | Desk within | Wings range | Wings spread | Wings within |
|---|---|---|---|---|---|---|---|---|
| ridge | 66.1 | 2.0 | 38.3 to 59.5 | 21.2 | 0/16 | 60.0 to 68.0 | 8.0 | 4/16 |
| hip | 0.0 | 2.0 | 9.8 to 27.3 | 17.5 | 0/16 | 0.0 to 0.0 | 0.0 | 16/16 |
| valley | 28.4 | 2.0 | 20.1 to 28.6 | 8.5 | 2/16 | 7.5 to 34.8 | 27.3 | 0/16 |
| eave | 100.0 | 3.0 | 99.2 to 111.8 | 12.6 | 9/16 | 96.8 to 104.1 | 7.3 | 12/16 |
| rake | 150.5 | 4.5 | 119.2 to 190.3 | 71.1 | 1/16 | 135.1 to 165.1 | 30.0 | 7/16 |


Reading: the hip is gone in 16 of 16 offsets (desk: 9.8 to 27.3 ft, never within the limit), the ridge spread drops from 21 to 8 ft,
the rake spread from 71 to 30 ft and the eave spread from 13 to 7 ft. **The valley is not fixed on the 3-ft path**: the cross gable
is two raster cells wide, so the fit is bimodal (7 to 18 ft with two wings, 35 ft with three) and 0 of 16 offsets are within 2 ft of
28.4. The two-wing offsets also report a small valley sigma that is too confident, because the three-wing topology is removed by the
8 m2 own-roof rule before it can widen the sigma. Owner facts for this house (`--facts`) give the same numbers. Use the lidar path
(or a tape on the valley) when the valley matters.

### Benchmark (footprint ids), city solid against wings (ft)

| Footprint | Sloped sq ft | Source | Wings | G3 rms (m) | ridge solid / wings | hip | valley | eave | rake | Disagree |
|---|---|---|---|---|---|---|---|---|---|---|
| 177261 | 1220 | wings | g | 0.04 | 38.3 / 38.4 ±0.9 | 0.0 / 0.0 ±0.0 | 0.0 / 0.0 ±0.0 | 76.6 / 76.8 ±1.2 | 63.8 / 63.7 ±1.6 | - |
| 218452 | 1540 | wings | g,g | 0.044 | 33.4 / 35.6 ±1.1 | 0.0 / 0.0 ±0.0 | 0.0 / 0.0 ±0.0 | 70.9 / 86.1 ±8.7 | 110.1 / 107.2 ±24.8 | eave, step_flashing, headwall |
| 175156 | 1102 | solid kept (gate G3 failed: roof_z rms 0.101 m (tolerance 0.10 m), 18% of points off the model) | h | 0.101 | 2.5 / - | 85.5 / - | 0.0 / - | 120.5 / - | 16.1 / - | - |
| 235245 | 3284 | wings | g,g,g,g | 0.057 | 79.2 / 101.6 ±1.9 | 1.9 / 0.0 ±0.0 | 28.6 / 60.5 ±4.5 | 112.8 / 123.6 ±2.3 | 192.2 / 192.9 ±19.5 | ridge, valley, step_flashing, headwall |
| 235246 | 4797 | wings | h,g,g,h,g,g | 0.098 | 60.6 / 125.1 ±7.6 | 242.6 / 163.9 ±4.9 | 100.2 / 166.2 ±4.7 | 316.5 / 249.0 ±3.2 | 7.0 / 137.9 ±0.7 | ridge, hip, valley, eave, rake, step_flashing, headwall |
| 235247 | 3190 | wings | g,g,g,g | 0.077 | 67.0 / 75.3 ±2.1 | 8.7 / 0.0 ±0.0 | 0.0 / 36.9 ±2.1 | 112.8 / 141.0 ±4.2 | 247.2 / 225.4 ±2.5 | ridge, hip, valley, eave, headwall |
| 235248 | 3596 | solid kept (gate G3 failed: roof_z rms 0.126 m (tolerance 0.10 m), 26% of points off the model) | g,h,g,g,g | 0.126 | 37.7 / - | 165.9 / - | 14.2 / - | 222.0 / - | 138.8 / - | - |
| 176864 | 3713 | wings | g,g | 0.056 | 116.3 / 118.2 ±1.4 | 33.0 / 0.0 ±0.0 | 15.6 / 0.0 ±0.0 | 221.6 / 232.7 ±1.6 | 85.9 / 126.0 ±1.7 | hip, valley, rake, step_flashing |
| 204065 | 1767 | solid kept (gate G3 failed: roof_z rms 0.109 m (tolerance 0.10 m), 15% of points off the model) | g,g,s,f | 0.109 | 40.4 / - | 3.6 / - | 31.4 / - | 59.7 / - | 135.4 / - | - |
| 250390 | 14986 | solid kept (gate G3 failed: roof_z rms 0.110 m (tolerance 0.10 m), 19% of points off the model) | f,f,f,f,f | 0.11 | 0.0 / - | 0.0 / - | 8.3 / - | 983.2 / - | 106.3 / - | - |
| 363469 | 4587 | solid kept () |  | - | 62.6 / - | 89.6 / - | 0.5 / - | 186.5 / - | 279.4 / - | - |
| 363456 | 3686 | solid kept () |  | - | 56.6 / - | 30.6 / - | 15.6 / - | 200.7 / - | 237.7 / - | - |
| 199138 | 2308 | wings | g,g,f,s | 0.089 | 50.1 / 51.2 ±1.1 | 0.0 / 0.0 ±0.0 | 0.0 / 0.0 ±0.0 | 138.0 / 278.7 ±1.5 | 142.7 / 89.1 ±1.2 | eave, rake, headwall |


Reading: where the footprint has a plain roof (177261, 218452 ridge, 199138 ridge) the wings agree with the city solid. Where they do
not (235245, 235246, 235247, 176864, 199138 eave and rake) the wings show more ridges and valleys than the solid; there is no
independent truth for these houses, so each is flagged `wings-disagree` with the sigmas, and the solid's totals stay in
`summary.edgeTotalsCitySolid`. Six houses keep the solid. Four fail gate G3 (rms over 0.10 m): 175156 misses by 0.001 m (0.101 m; a plain hip, 85.5 ft by the
solid, 80.3 +- 2.3 ft by the wings in the debug fit), 235248 (0.126 m), 204065 (0.109 m) and 250390 (0.110 m, a large flat roof). Two
(363469, 363456) have no lidar in the cache, so there was nothing to fit. 199138 is a known weak case: the wings eave of 278.7 ft
against the solid's 138.0 ft and the rake of 89.1 against 142.7 ft show that the lower wings are not tied to the main roof the way the
solid has them; look at its plan before trusting those two lines (G3 passes, so the roof_z fit alone does not catch it).

### Virtual homes (Blender-Suite answer keys, no rendering)

| Seed | Mode | Pitch | ridge | eave | rake | area | G3 |
|---|---|---|---|---|---|---|---|
| 1 | lidar | 6.0/12 | 71.5 / 71.4 | 143.0 / 142.8 | 83.8 / 83.5 | 0.54% | ok |
| 1 | dsm | 6.0/12 | 71.5 / 71.4 | 143.0 / 142.8 | 83.7 / 83.5 | 0.4% | ok |
| 2 | lidar | 7.0/12 | 48.6 / 48.4 | 97.1 / 96.9 | 86.3 / 86.1 | 0.58% | ok |
| 2 | dsm | 7.0/12 | 48.6 / 48.4 | 97.1 / 96.9 | 86.4 / 86.1 | 0.68% | ok |
| 3 | lidar | 4.0/12 | 53.3 / 53.1 | 106.6 / 106.3 | 68.3 / 68.0 | 0.68% | ok |
| 3 | dsm | 4.0/12 | 53.3 / 53.1 | 106.6 / 106.3 | 68.1 / 68.0 | 0.44% | ok |
| 4 | lidar | 7.0/12 | 45.1 / 44.9 | 90.2 / 89.9 | 77.1 / 76.9 | 0.63% | ok |
| 4 | dsm | 7.0/12 | 45.1 / 44.9 | 90.2 / 89.9 | 76.9 / 76.9 | 0.37% | ok |
| 5 | lidar | 4.0/12 | 49.8 / 49.7 | 99.7 / 99.4 | 72.1 / 71.8 | 0.67% | ok |
| 5 | dsm | 4.0/12 | 49.8 / 49.7 | 99.7 / 99.4 | 72.1 / 71.8 | 0.69% | ok |
| 6 | lidar | 12.0/12 | 53.5 / 53.4 | 107.1 / 106.8 | 100.2 / 99.8 | 0.6% | ok |
| 6 | dsm | 12.0/12 | 53.5 / 53.4 | 107.1 / 106.8 | 99.6 / 99.8 | 0.02% | ok |
| 7 | lidar | 5.0/12 | 49.3 / 49.2 | 98.7 / 98.4 | 78.5 / 78.2 | 0.63% | ok |
| 7 | dsm | 5.0/12 | 49.3 / 49.2 | 98.7 / 98.4 | 78.4 / 78.2 | 0.58% | ok |
| 8 | lidar | 10.0/12 | 69.4 / 69.3 | 138.8 / 138.6 | 100.9 / 100.6 | 0.51% | ok |
| 8 | dsm | 10.0/12 | 69.4 / 69.3 | 138.8 / 138.6 | 101.2 / 100.6 | 0.73% | ok |
| 9 | lidar | 8.0/12 | 49.0 / 48.8 | 97.9 / 97.6 | 68.1 / 67.8 | 0.73% | ok |
| 9 | dsm | 8.0/12 | 49.0 / 48.8 | 97.9 / 97.6 | 68.0 / 67.8 | 0.47% | ok |
| 10 | lidar | 7.0/12 | 41.9 / 41.7 | 83.7 / 83.5 | 68.7 / 68.4 | 0.71% | ok |
| 10 | dsm | 7.0/12 | 41.9 / 41.7 | 83.7 / 83.5 | 69.0 / 68.4 | 1.1% | ok |
| 11 | lidar | 4.0/12 | 50.9 / 50.8 | 101.8 / 101.6 | 86.1 / 85.8 | 0.6% | ok |
| 11 | dsm | 4.0/12 | 50.9 / 50.8 | 101.8 / 101.6 | 86.1 / 85.8 | 0.64% | ok |
| 12 | lidar | 6.0/12 | 61.1 / 61.0 | 122.2 / 122.0 | 96.3 / 96.0 | 0.53% | ok |
| 12 | dsm | 6.0/12 | 61.1 / 61.0 | 122.2 / 122.0 | 96.2 / 96.0 | 0.43% | ok |

dsm: 60 of 60 lines within 3% or 2 ft

lidar: 60 of 60 lines within 3% or 2 ft


### Missoula office (footprint 83288, 2238 42nd St), 3-ft DSM + state footprint, `roof.py desk --wings` with the patch

| Line (ft) | Desk (plane intersection) | Wings +- 1 sigma, owner facts | Wings +- 1 sigma, no facts |
|---|---|---|---|
| ridge | 90 | 92.5 +- 3.8 | 92.9 +- 3.8 |
| valley | 27 | 29.2 +- 4.6 | 29.4 +- 3.6 |
| hip | 0 | 0 (absent) | 0 (absent) |
| eave | 125.6 | 137.5 +- 8.7 | 135.7 +- 6.2 |
| rake | 130.3 | 131.8 +- 7.8 | 157.5 +- 10.1 |
| step flashing | | 0 (+- 4.1) | 27.8 +- 7.3 (run before the step-artifact rule) |

Two wings (a gable and the garage cross gable), roof_z rms 0.065 m on the 3-ft path (tolerance 0.20 m), G3 passed, area and pitch
unchanged. The valley sigma exceeds 4 ft, so the `wings-uncertain` flag is raised: two topologies fit about equally and an owner fact,
a tape or the aerial decides. Owner-fact check: garage is a cross gable (matches), lower than the house (matches, ridge 0.20 m lower),
gable faces the street (matches), main ridge parallel to the street (matches); all six checks match after two changes made for this check: flashing pieces under 1.5 m with a step under 0.5 m are dropped as
step artifacts (the 0.76 m headwall at the garage ridge end is a 0.05 to 0.2 m height mismatch, not a wall), and a valley of 0.5 m or
more counts (the east valley is 2.2 ft; the advisor expects 4.5 ft, the west one 26.1 ft against the advisor's 20.6 ft; the 29.2 ft
total is within one sigma of the advisor's 25.1 ft and the desk's 27.3 ft). With the facts the wings agree with the desk totals within the sigmas except the eave (+9%).

### Not done, or not settled

- The 3-ft valley (above) and the complex benchmark houses have no independent truth; only the test house and the virtual homes do.
- Gate G3 for the 3-ft DSM is 0.20 m (the lidar's 0.10 m would reject every offset because of 3-ft cell averaging); documented in `wings.md`.
- G5 never blocks; it only flags.
- Accuracy lane's `study.py` was not on any pushed branch, so its scorer was not used.

### Office cross-check and error distribution (after the coordinator's follow-ups)

- Office, owner facts on, end to end with the patch: ridge 92.5 +- 3.8, valley 29.2 +- 4.6, eave 137.5 +- 8.7, rake 131.8 +- 7.8, hip 0,
  wall flashing 0; owner-fact table 6 of 6 match. The garage eave tie (`facts["garageEavesLevel"]`, explicit only) made the fit worse
  on the 3-ft cells (garage shrinks to 8 m, ridge 80.5 ft, 15 ft of headwall), so it is not on by default; the untied garage eaves differ by
  0.8 m (2.59 / 3.38) where the photo shows them level, which is a sign the cells or the outline there are wrong, not the roof.
- Not done: owner facts "one straight north eave", "drop the deck cells", "exclude cells within one cell of a candidate ridge",
  and the L-junction from the fused outline (the measure lane owns the office roof).
- Test house, 16 DSM offsets, absolute error against the hand-fitted truth over the five lines (80 values): desk median 13.4 ft,
  p95 28.0 ft, 2% within 6 in; wings median 3.1 ft, p95 18.2 ft, 30% within 6 in (all of those are the hip, where the answer is 0 and
  the model has none; ridge 3 of 16, eave 5 of 16, valley and rake 0 of 16). Lidar path, one run: errors 1.3, 0, 1.9, 2.8 and 3.1 ft
  (ridge, hip, valley, eave, rake). There is no 6-inch result here, and no answer key to claim one.

### Office on the roof-history consensus ring (supersedes the state-footprint office rows above)

The advisor's checkpoint 2 found that the first office model was fitted on the state footprint: the north facet took in the deck (29.4
squares), the garage east edge sat on the wrong line and the model file held 5.7 ft of small flashing edges. Rerun on the consensus ring
(2,608 sq ft, perimeter 245.7 ft; the desk's regularised ring, 238 cells inside it), with cells more than 0.5 m off every desk plane (tree
crowns at the east edge, the deck; 28 cells) left out of the fit. Files: `results/missoula-office-ring/` (spec.json, model.json, edges.json),
`scripts/wings_office_ring.py`, tests `OfficeRing` (3: no canopy wing, deck not roof and garage east edge on the ring, two valleys no wall).

| Line (ft) | Wings, ring +- 1 sigma | Measure lane 5234770 | Advisor |
|---|---|---|---|
| sloped area | 27.4 squares | 27.31 | 27.48 |
| ridge | 90.1 +- 3.0 | 88.7 | 89.1 |
| valley | 22.9 +- 4.1 (20.2 +- 3.3 west, 2.7 +- 1.0 east) | 22.8 (18.9 + 3.9) | 24.9 (20.8 + 4.1) |
| hip | 0 | 0 | 0 |
| eave | 147.9 +- 5.2 | 145.9 | 142.4 |
| rake | 107.0 +- 4.9 | 110.8 | 108.9 |
| wall flashing | 0 (model file: pieces under 1 m, 0.5 m step at most) | 0 | 0 |

Two wings, roof_z rms 0.061 m (tolerance 0.20 m), six owner-fact checks match, G5 flags only the valley (sigma 4.1 ft, 2 pieces). The west valley
is now 1.3 ft longer than the measure lane's and 0.6 ft shorter than the advisor's, so the earlier 7 ft gap was the outline, as found. Open:
the garage pitch is tied to the main pitch (3.62/12) by the same-pitch rule; the advisor's clean cells give 4.06, so the garage pitch is Draft here
too; the east valley is absent from 43% of the Monte-Carlo models. The plan area of the wings (2,626 sq ft) is 0.7% over the ring's because the
roof outline is the ring buffered by the mitre tolerance.
