# Review of origin/claude/accuracy-study by the Missoula measure lane

Read-only. I read `roofmeasure/study.py`, `references/validation.md` (the new "Pass rule" section), `references/study/*`, and
`tests/test_study.py` at commit 828f625. I ran its 35 tests and `roof.py study` in a scratch worktree (no edit to their
branch): 35 pass, the study ran in 68 s and reproduced the table in `study.md`. I also laid my current mt_export.py,
office roof.json and test_missoula_desk.py (c72ca02) over their tree: the 35 tests still pass, so their branch (built on 5f3faad)
will merge cleanly with my code as far as I can test.

## 1. Does it call my mt_* code correctly? Yes.

- `mt_pipeline.run(http, out, address=, owner=, with_property=False, trace=, regularize=)`, `mt_desk.estimate`, `canopy_fill`,
  `roof_axis_deg`, `regularize_outline`, `mt_pipeline._fits_for` and `_drop_step_artifacts`, `mt_export.area_range_desk` are called
  with the right arguments and in the order `mt_pipeline.run` uses them, including the second estimate after the notch fill and the
  re-fit after squaring. `desk_from_points` is a faithful copy of the start of `run`.
- `mt_field.recompute(doc, gauges, tapes)` is called with the right shapes; the keys it reads (`totals.areaM2/areaFt2/ridgeM/hipM/
  valleyM/eaveM/rakeM`, `uncertainty.areaPct`, `conflicts[].text`, `warnings`, `planes[].pitchIn12/pitchDeg/areaM2`) all exist.
- Edge ids 4 and 6 and plane ids 0 to 3 in the field sheet match the shipped office roof.json (both versions). The aerial scale
  0.10214 m per pixel matches the roof.json `aerial` block; I re-added the trace polygon area (22,355 px2 -> 2,510 ft2) and it
  agrees with their 2,511.
- Private data: the Sioux Falls truth numbers equal the lab site's `detail.json` for that house (2,388 ft2 +- 38, ridge 66.1,
  valley 28.4, eave 100.0, rake 150.5, with the same sigmas). The office address is the one allowed in the repo.

## 2. Does the 3-ft DSM resampling match how Montana's DSM is made? Mostly, with three gaps.

What the source says. The Missoula 2019 project report (Quantum Spatial, "Clark Fork Bitterroot", acquisition 2019-05-23 to
2019-06-16) lists a "Highest Hit Digital Surface Model (DSM), 3.0 foot pixel resolution, GeoTIFF", made in TerraScan/TerraModeler
as "highest hit models as a surface expression of all points". Design density 8 first returns per m2; delivered average first-return
density 12.98 per m2 (1.21 per ft2), ground 3.52 per m2. Non-vegetated vertical accuracy against the bare-earth DEM: RMSE 0.033 m,
95% 0.064 m. (https://ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/Reports/MISSOULA_2019_ClrkFrkBttrtRvr.pdf, tables
12, product list, and the processing steps.)

Matches: highest point per 3-ft cell (`stat="max"`, the default and the headline row), a grid fixed at multiples of 0.9144 m
(they sweep 4 x 4 phases because the real grid is one fixed draw), all point classes, voids filled from neighbours.

Gaps:
1. **"Surface expression of all points" may be a TIN sampled at the pixel centre, not the maximum inside the cell.** The report does
   not say which. The two differ on a sloped roof: a cell maximum sits about `g * c/2 * (|cos t| + |sin t|)` above the centre
   value, up to 0.2 m on a 4/12 face (g = 0.32, c = 0.91 m). That offset is the same over a whole plane, so pitch and plan area
   barely move, but eave and ridge heights and the ridge position shift. The study's the office-facts check function text says "a ridge reads about
   0.1 to 0.2 m low", which is true of a centre sample and the opposite of what its own max-binned cells do. Whoever reads the
   garage-lower-than-house number should know which convention it came from. I could not settle this from public documents; a
   one-line test would be to bin the same points both ways and compare the plane fits (the sweep code already has the pieces).
2. **Density.** The Sioux Falls points give 5.3 per m2 over the roof (about 4.4 per cell); Missoula's average is 13 first returns
   per m2 (about 11 per cell). The "half the points" row (2.6 per m2) goes the wrong way for a Missoula stand-in: nothing in the
   study is denser than Montana. The Montana flight is also leaf-on (late May to mid June) and the South Dakota one leaf-off.
   Neither makes the study wrong, but "the desk method was run on Sioux Falls data" should not be read as "at Montana's
   density and canopy".
3. The Sioux Falls raster is binned in a South Dakota state-plane grid. That is harmless (phases are swept), but the study never uses
   Montana's actual cell edges, so it cannot show a bias tied to them.

## 3. Are the error numbers right? The arithmetic is; two readings need care.

Checked by hand: (b) 2,328.4 against 2,388 = -2.5%; (a) -1.7%; (b-mean) -2.2%; (c) -2.7%; the printed ranges; the office plan areas
(footprint 2,718, trace 2,511, -7.6%); the model's ridge+hip diagnostic. All reproduce.

Readings that need care:
- **The Sioux Falls area test cannot see the outline error, which is the dominant term.** The desk method takes the city footprint as
  its outline and the "truth" model was fitted to that same footprint. So -2.5% measures pitch, the overhang strip (the model counts
  23 ft2 under rake overhangs) and the squaring, nothing else. My printed Missoula range of +-8.9% is 8.9 points of outline and 0.6
  of pitch. "16 of 16 inside the printed range" is therefore close to automatic (the range is +-12%, the error is 2.5%). It is not
  evidence about Missoula's state footprint.
- **The one outline check, trace against footprint (-7.6%), is weak.** The trace sigma is +-150 ft2 (6%), so the difference is
  1.4 sigma. Two of the seven edges (both east edges) sit under a tree and their offsets are "largely the first guess", one more is
  weak. Their own table shows 17 raster cells at roof height (about 150 ft2, 6% of the plan) inside the footprint and outside the
  trace; the trace desk run (2,634 ft2, range +-10.1%) is just below the range of the footprint run's sloped area (2,911 is 10 ft2
  above its upper end). I would not call the trace the better outline; it is a second, noisier opinion.
- **The line totals fail badly and the spread is the finding.** Over the 16 grid placements of the headline run: ridge 38 to 72 ft
  (truth 66), hip 4 to 33 ft (truth 0), valley 0 to 54 ft (truth 28), eave 91 to 113 (truth 100), rake 119 to 188 (truth 150). Median
  absolute error as a share of truth: ridge 28%, valley 24%, rake 10%, eave 3%; 90th percentile 42%, 95%, 19%, 9%. Ridge and hip trade
  places (the model has no hips; the desk method calls 22 ft of ridge a hip). Ridge plus hip together is better (median error 8 ft,
  90th percentile 20 ft on 66 ft). With half the points one run found a ridge of 4.6 ft.
  The study reports medians in its table, which hides this; `study.json` has it. **This contradicts the +- I print on desk lines
  (ridge +-2.4 ft, valley +-1.4, eave +-3.1, rake +-4.1 on the office), which are only end-point tolerance. I am changing that on my
  side (below).**
- The office fact checks are labelled consistent, correctly, but two are thin. "Garage ties in with valleys" reads my own desk
  output (27.3 ft valley, 0 wall) against the owner's statement, so the classification half is circular; the independent half
  is a largest cell-to-cell step of 0.23 m over only 6 pairs, which a short wall under 0.5 m would also pass. "Garage lower": their
  highest-15% band gives 0.33 m (1.1 ft); the plane fits give 0.22 m and my pipeline wing fit 0.19 m; the owner said about 0.7 ft
  (0.21 m). The plane-based number is the one that agrees with the owner.

## 4. Things I would keep as they are

- The pass rule written before the run, the refusal to call anything "verified", unknown is never 0, the "ridge + hip" diagnostic,
  the `[None -> skipped]` handling and `awaiting field confirm` for the office (nothing scored until gauges and tapes exist).
- `fit_edge` reports how many edges were first guesses (`kept`) and the `seen` rating.

## 5. What I changed on my side because of this review

The desk line totals now print a +- from this study instead of from end-point tolerance alone, and ridge, hip and valley are
labelled Draft (a ridge/hip swap is a classification error, not a length error). See `mt_export.quantity_records` and
`references/missoula.md`.
