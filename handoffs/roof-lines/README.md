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
