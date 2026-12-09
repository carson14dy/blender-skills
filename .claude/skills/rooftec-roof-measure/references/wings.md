# Roof lines from wings ("Model, don't trace")

`scripts/roofmeasure/wings.py` reads ridge, hip, valley, eave, rake and wall-flashing lengths off a fitted wing model instead
of tracing them from planes and rasters. It is the Blender-Suite method (`property-model-pipeline/propmodel`: `roofgeom.py`,
`fusion.py`, `edges.py`), vendored unchanged in `scripts/roofmeasure/_propmodel/` (see `SOURCE.md` there). The owner's rule is
that all measuring and rendering methods come from Blender-Suite; this is the line-length part of it.

## Why

Tracing the lines moves with the sampling grid. On the Sioux Falls test house (footprint 200151, hand-fitted truth: ridge 66.1 ft,
valley 28.4 ft, hip 0, eave 100.0 ft, rake 150.5 ft) the Missoula desk method gave ridge 38 to 60 ft and hip 10 to 27 ft
(truth: none) over 16 offsets of a 3-ft grid, and the city-solid classifier gave ridge 45.1, hip 3.9, valley 0, rake 162.2.
Every plane border and every hidden plane end is a guess in a trace. A wing has about 8 numbers that the data pin down,
valleys and junctions fall out of the geometry, and the choice between topologies is made by the fit.

## The model

A roof is a few **wings**: rectangular sections (centre, azimuth, length, width, plate height, pitch, overhangs) with a gable,
hip, shed or flat roof. A wing roof is the lower envelope of planes through its wall lines; wings combine like solids (the higher
surface wins). `roofgeom.build` gives the exact facets and classifies every edge (ridge, hip, valley, eave, rake, headwall,
sidewall = step flashing), so a valley nobody drew is simply where a cross gable meets the main roof. Frame: local metres, x east,
y north, z up above the ground (the frame of `roof.json`).

## Pipeline (`wings.fit_roof`)

1. **Inputs.** Surface points (3DEP lidar returns on the roof, or 3-ft DSM cell centres), the building outline, and fitted planes
   (normal, pitch, aspect, inliers, region). Sioux Falls: city solid planes, city footprint, lidar (`wings.fit_city`). Missoula:
   `mt_desk` RANSAC planes, state footprint (regularised), 3-ft cells (`wings.fit_desk`). With no planes the points are
   segmented by RANSAC (`planes_from_points`).
2. **Proposals.** Opposite plane pairs -> gable (several plane-extent variants); end planes at both ends -> hip; a lone plane of
   8 m2 or more -> shed; flat -> flat. Different pitches or ridge heights make separate wings (a lower garage is its own wing). A
   cross gable's length runs into its host roof: an end that touches a wall is lengthened 1.2 m under it, and an end inside a
   perpendicular wing runs to that wing's ridge. Points the model does not explain are searched for a missed small plane
   (free RANSAC and a 1-parameter search over the roof's own pitch and the house axes) and every plane gets the missing partner
   slope anchored on a straight outline edge that faces up its slope (this is how a small cross gable that the raster sees in two
   or three cells is proposed). Every wing must show at least 8 m2 of roof of its own (more than 12 cm above every other wing); a wing that does not is dropped and the rest refitted (a near-copy of a neighbour, a tree top, a vent stack).
3. **Choice.** Candidates are ranked by the residual at their start values and the best few are fitted; the winner is the lowest
   `chi2 + k ln n` (BIC) plus a penalty of 30 for each owner fact that it contradicts.
4. **Fit.** `fusion` (robust Levenberg-Marquardt, Huber) fits the wing numbers to every observation with its sigma:
   lidar heights 0.10 m, 3-ft cells 0.15 m (the model predicts the cell mean), the outline 0.12 m (city footprint) or 0.35 m
   (state footprint), optional gauge / tape readings (`extra_obs`, in fusion's format; they make the lines **Measured**). Pitches
   within 0.04 rise/run (0.5 in 12) share one number.
5. **Lines.** Read off the exact geometry, never zero by default: a line that cannot be computed is `None`. Each has 1 sigma =
   fit covariance (Monte Carlo over the parameter covariance, truncated where the data see nothing) + outline position (the outline
   grown and shrunk by its sigma) + spread between topologies within 12 BIC units + 0.15 m per line end for interior lines (one
   lidar height error over a 6/12 slope), and the label **Inferred (desk)**.
6. **Gate G3.** Roof_z rms of the roof points (those within 0.35 m of the model) of at most 0.10 m for lidar; for the 3-ft DSM 0.20 m
   (a 3-ft cell of a 6/12 roof spans 0.46 m of height and the raster is not a mean of many returns), and at most 20% of the points
   off the model. A fit that fails G3 is not used: the caller keeps the solid's / the plane intersections' own lines.

### Structural rules (what makes the lines stable)

* Wing roofs are **cut at the building outline** (the city footprint and the Missoula state footprint are the drip edge), so a wing
  rectangle can run under a host roof or past a notch without growing the roof.
* **Planes that two wings share are one plane.** Wings are fitted one by one, so a main slope continued by a second wing comes out
  as two planes a few centimetres apart: a fake step with 10 to 40 ft of headwall and sidewall. Planes of touching wings with the
  same facing, slope within 0.012 and height within 0.12 m where they meet are made one plane (the smaller wing adopts the larger
  wing's plane).
* A **cross gable runs to the ridge of the roof it ties into** (its roof ends exactly at the host ridge when it ends within 1.2 m of it),
  so its valleys start at that ridge.
* Overhangs are the Blender-Suite defaults 0.45 m (eave) and 0.30 m (rake), tagged assumed; the outline sets the drip edge.

## Using it

```bash
python3 scripts/roof.py measure --oid 200151 --out out/roofs --lidar --wings     # Sioux Falls: lines from the wing model
python3 scripts/roof.py desk --address "..." --out out/roofs --wings             # Missoula: after applying handoffs/roof-lines/mt_desk.patch
```

`--wings` replaces `summary.edgeTotals` (with `sigmaM`, `sigmaFt`, `label`, `source`, the solid's own value in `citySolidFt`) when
the fit passes G3, keeps the solid's totals in `summary.edgeTotalsCitySolid`, keeps the roof area, pitches, planes and individual
edges, writes `wings/spec.json` + `wings/model.json` next to `roof.json`, adds the `wings` block (wings, gates, owner-fact checks,
candidate table) and the flags `wings-lines` (info) and `wings-disagree` (review: a line differs by more than 3 ft and 10% from the
solid). Off by default until the accuracy study signs it off.

```python
from roofmeasure import wings
res = wings.fit_roof(points_xyz, outline_polygon, planes=planes, mode="lidar" | "dsm", facts=owner_facts)
if res.usable:                      # fit done and gate G3 passed
    res.lines["valley"]             # {"lengthM", "lengthFt", "sigmaM", "sigmaFt", "count", "label", "sigmaParts"}
res.write_spec("out/house/wings")   # Blender-Suite spec.json + model.json, built by `pm.py blender`
```

`spec.json` is self-contained: every wing carries its clipped roof outline (`outline`), so `roofgeom.build` of the spec gives the same
lines (tested). Owner facts use the keys of the Missoula `owner-facts.json` (`garageAttached`, `garageGableFacesStreet`,
`garageRoofLowerThanHouse`, `garageTiesInWithValleys`, `frontFacesDeg`, `mainRidgeParallelToStreet`); the result's `checks` lists
each as `matches` / `differs` and never blocks.

## Limits

* A small roof part seen in two or three 3-ft cells cannot be told from a neighbour's extension by the raster. The wing count then
  depends on the grid offset (the Sioux Falls cross gable at the notch: 2 or 3 wings over 16 offsets); the sigma and the topology
  spread say so, and owner facts or the aerial settle it.
* Chimneys, dormers under 8 m2, skylights, curved and flat parapet roofs are not modelled; a roof the wings do not explain fails G3.
* The wing model needs shapely 2.0+ (the rest of the skill does not).
* Interior line ends (valley and ridge ends) are good to about 0.15 m each; a 0.1 m height mismatch at a cross-gable junction can
  leave a 0.45 m sill and shorten a valley by up to 1 m. This is inside the quoted sigma.

Tests: `python3 -m unittest tests.test_wings` (about 70 s; synthetic roofs with exact keys). Benchmark: `scripts/wings_benchmark.py`.
Virtual homes: `scripts/wings_vhomes.py`.

## Per-piece lines with sigma (`WingsResult.edge_table`)

`res.edge_table("valley")` (also `ridge`, `headwall`, `step_flashing`) lists each piece with start and end (x, y, z in the roof.json frame, metres),
length, 1 sigma and `presence`. Sigma is the spread of the same piece (same pair of wings, nearest mid point) over the Monte-Carlo models
of the fit covariance, plus the placement of its two ends and its share of the outline and topology sigma. `presence` below 1 means the
piece is missing in some models; treat a short piece with presence under 0.7 as uncertain. The pieces come from the 3-ft cell fit, not from
lidar break-lines: there is no break-line extraction in this module.
