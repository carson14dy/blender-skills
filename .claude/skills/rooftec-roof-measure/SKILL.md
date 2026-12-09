---
name: rooftec-roof-measure
description: Measure a Sioux Falls roof (city 3D solid + USGS lidar) or a Missoula valley roof (desk estimate from the 2026 city aerial, the 2019 state 3-ft surface raster and the state footprint, then field-confirmed with a pitch gauge and two tapes) for $0 from an address, a lat/lon or a footprint id, and hand it to the Rooftec roof studio. Gives roof area in squares, pitch per plane, ridge, hip, valley, eave, rake and wall-flashing lengths, a roof.json with source and confidence on each value, a studio-ready roof.glb and a takeoff report. Use this whenever someone asks to measure a roof, get roof pitch or roof area from an address, make a Sioux Falls or Missoula roof takeoff or squares estimate, load a real house into the roof studio (roof-visualizer or roof-blender), decode the city 3D building wireframe or multipatch, check a roof against USGS 3DEP lidar, or confirm a desk estimate in the field, even if they do not name this skill.
---

# Rooftec roof measure

Two profiles. **Sioux Falls** (below, `roof.py measure`) and **Missoula** (the section "Missoula: desk estimate, then field-confirm", `roof.py desk`). The Sioux Falls text comes first because the output format is shared.

Turn a Sioux Falls address into a measured roof in about 10 seconds, for $0, from two free public sources: the City of Sioux Falls 3D building solid (June 2023) and USGS 3DEP lidar (December 2020). The city solid gives the outline, the planes and the roof lines; lidar gives the pitch wherever its fit is precise.

## Quick start

Run this from the skill folder. It needs Python 3.9 or newer and numpy; `--lidar` also needs `pip install laspy lazrs` (about 20 seconds, once).

```bash
python3 scripts/roof.py measure --address "224 W 9th St" --out out/roofs --lidar
```

You can replace `--address` with `--oid 235245` (a city Building Footprints OBJECTID) or `--latlon 43.4809,-96.7424`. The command prints the squares with their likely range, the predominant pitch, the line totals and every flag, and it writes four things into `out/roofs/<footprintId>/`:

1. `roof.json` is the measured roof, with a source and a confidence class on every plane and edge.
2. `roof.glb` is the 3D model for the studio: metres, Y up, the roof mesh named `Roof`, the walls named `Walls`. It carries the same geometry the numbers were measured on, lidar pitches included.
3. `takeoff.md` is the one-page report for a person.
4. `raw/` holds the cached city answers and lidar points, so a second run makes no network request.

Keep `--out` in a git-ignored folder, because the folder names and files can identify a customer's house.

## Workflow

1. **Measure.** Run `measure` with `--lidar`. A first run takes 8 to 25 seconds and makes about 10 to 20 small requests; a repeat run takes under 1 second.
2. **Read the flags before the numbers.** Each flag has a severity: `site-check` means do not use the numbers, `review` means look at that item, `info` is context. The flag list is in `references/accuracy.md`. In `roof.json`, `summary.siteCheckRequired` is `true` when any `site-check` flag is set, and the report then opens with "Status: SITE CHECK REQUIRED".
3. **Report it as an estimate, with its range.** Quote the status line and the "likely range" line from `takeoff.md` with the numbers. The range is 2 to 5% of the area on most houses and comes mainly from the outline. If the report has a "Not counted" line, quote it too: roof hidden under an upper roof's overhang is in no number (1.3% of the area on the median house, over 2% on one house in three). Every value is `estimate` until the accuracy study passes (see the decision rules below).
4. **Hand it to the studio.** Copy `roof.glb` into `roof-visualizer/viewer/` on branch `rooftec-lab` and open `?glb=roof.glb`, or load the file in the Project tab. For Blender, import the GLB; `roof-blender` picks up the object named `Roof`.
5. **Check the hand-off (1 minute).** Run `node scripts/studio_check.mjs --studio <path to roof-visualizer> --glb <roof.glb> --roof <roof.json>`. It runs the studio's own import code and passes when the studio finds the same plane count and the same area within 1%. It needs `npm install` in the studio folder once. On about 1 house in 6 it fails on the plane count alone, because the studio groups triangles into planes by its own rule. The area still agrees then; take the planes and lines from `roof.json`.

Other subcommands: `find` shows which building a selector resolves to, `fetch` only downloads, `decode` prints the solid's faces as JSON, `lidar` adds the lidar check to a house measured earlier, and `compare` scores a roof against ground truth for the accuracy study. `python3 scripts/roof.py <command> --help` lists the options.

## Roof lines from wings (`--wings`)

The ridge, hip, valley, eave, rake and wall-flashing totals can come from a fitted **wing model** instead of the city solid's edge
classifier or the desk's plane borders: a roof is a few rectangular wings (gable, hip, shed, flat) whose 8 numbers each are fitted to
the lidar heights (or the 3-ft cells) and the outline, and every line is read off the exact geometry with a 1 sigma and the label
Inferred (desk). It is the Blender-Suite method ("Model, don't trace"; `scripts/roofmeasure/_propmodel/`, `wings.py`).

```bash
python3 scripts/roof.py measure --oid 200151 --out out/roofs --lidar --wings    # needs shapely 2.0+
```

The wing lines replace `summary.edgeTotals` only when the fit passes gate G3 (roof_z rms <= 0.10 m for lidar, 0.20 m for the 3-ft
DSM); the city solid's totals stay in `summary.edgeTotalsCitySolid`, the area, pitches and planes stay the skill's own, and the flag
`wings-disagree` names every line that differs by more than 3 ft and 10%. `wings/spec.json` and `wings/model.json` are written for
Blender-Suite (`pm.py blender`). Off by default until the accuracy study signs it off. Method, rules, results and limits:
`references/wings.md`. The Missoula desk path takes the same call through `handoffs/roof-lines/mt_desk.patch`.

## Missoula: desk estimate, then field-confirm

Two tiers, named in the studio and in every report. Read `references/missoula.md` before changing anything: it has the endpoints, the method, the flags and what each number is worth.

```bash
pip install numpy pillow "shapely>=2.1"        # once; no laspy needed
python3 scripts/roof.py desk --address "2238 42nd St, Missoula, MT" --out out/roofs
```

It writes `out/roofs/mt-<footprint id>/roof.json`, `roof.glb`, `takeoff.md`, `aerial.jpg` (the crop the studio draws on) and `overlay.jpg` (the fit on the 2026 aerial; **look at it**). About 25 small requests the first time, none after (`--offline`). Add `--trace trace.json` to use an outline you drew on the aerial instead of the state footprint, `--force-desk` outside the valley floor, `--owner-facts facts.json` for what the owner knows (garage, chimneys, street side), `--no-regularize` to keep the raw footprint outline.

1. **Desk estimate** (valley floor: Missoula, Lolo, Frenchtown, Bonner). The outline is the state lidar building footprint (a tree-covered notch is filled), pitch is fitted per plane to the 2019 3-ft surface raster, lines are where fitted planes meet. Label, quoted everywhere: "Desk estimate from a 2019 survey: area within about 5 to 10%, pitch within about one step in twelve". Nothing is `verified`; the studio shows quantities without prices. A building whose cadastral record (Montana Cadastral API, no owner fields) shows a year built or an addition after 2019 gets the `survey-predates-building` site-check flag; a remodel year after 2019 is a review flag. Every number carries one of four labels (Draft, Inferred, Measured, Illustrative) and a range; only Measured values price; unknown is never zero; warnings never block (see `references/missoula.md`, owner rules).
2. **Field-confirmed.** In the studio, List tab: one pitch-gauge reading on every main face and two tape lengths (the two edges are chosen for you and drawn on the plan). The studio replaces the raster pitches (the gauge is the working value; fused with the survey it gives a cross-check, a sigma and a CONFLICT past 3 sigma), rescales the outline, recomputes area and lines with ranges, writes a desk-against-measured entry to the project's validation log, and only then shows the priced list. A pitch under 4 in 12 adds the low-slope underlayment rule (two layers). `scripts/roofmeasure/mt_field.py` is the reference for that maths and `roof-studio-lab/scripts/test/measure.test.mjs` keeps the browser copy equal to it.
3. **3DEP point-cloud towns** (Florence, Stevensville, Hamilton, Philipsburg, Seeley Lake, Polson, Kalispell, Superior, Butte, Helena, Ronan, St Ignatius): `desk` stops and says so (exit 4). The point-cloud fit for Montana towns is not built yet; `--force-desk` gives the raster estimate meanwhile.

Put the result in the lab with `roof-studio-lab/scripts/add_missoula_house.py` (the office only may be committed; a customer house gets a hashed id and stays out of git).

Tests: `python3 -m unittest discover -s tests` (122 tests, about 5 s; the Missoula ones need shapely and run offline from `tests/fixtures/mt/cache`).

## Decision rules

**Which tier to use.** This skill implements tier A (city solid) and tier B (lidar pitch check). Use them for any building inside city limits that existed in June 2023.

- If the command says the city has no 3D solid, the house is newer than June 2023 or outside the model. Say so, and fall back to a typed pitch on the footprint outline (tier C, an assumption) or a site capture (tier D). Neither is built into this skill yet.
- If the address is not found, ask for a lat/lon or check the spelling. Addresses outside city limits are not in the city layer.

**Which confidence class a value gets.**

| Class | Meaning | Where it may go |
|---|---|---|
| `verified` | The accuracy study passed and this roof's own checks agree, or a site measurement confirmed it | Customer documents |
| `estimate` | Public data only, or checks disagree, or the study has not passed | Office use, labelled "estimate: verify on site" |
| `assumed` | A typed or default value, such as the 12 in overhang | Office use only, never as a measurement |

Today everything this skill measures is `estimate`, because the accuracy study (plan experiment 027) has not been run. The switch is `STUDY_PASSED` in `scripts/roofmeasure/export.py`; change it only when `references/validation.md` records a pass. After that, a plane becomes `verified` only when lidar agrees with it and the roof has no `site-check` flag.

**When to send someone to verify on site.**

1. Always before a signed contract: confirm one eave length and one pitch, until the study has passed and 10 jobs are logged.
2. Whenever a flag has severity `site-check`: lidar disagrees with a main plane and cannot settle it, the roof plan area does not match the footprint, the building is newer than the data, or a building permit since January 2023 says the roof may have changed. About 1 house in 7 picked at random is a site check.
3. Whenever the roof was extended or re-framed after June 2023 without a permit, which the data cannot see.
4. For flashing details the data never shows: chimneys, pipe boots, skylights and small dormers.

**How lidar sets the pitch of each plane** (planes with 40 or more lidar points):

1. A precise lidar fit supplies the pitch. Precise means 80% or more of the points lie on one plane and the pitch standard error is 0.25 degree or less. If the city pitch was within 1.5 degrees, nothing more happens; if it was 1.5 to 4 degrees off, the plane is flagged for review.
2. An imprecise fit does not supply the pitch, with one exception: a sharp fit (standard error 0.25 degree or less) that misses the 80% rule and has the same pitch, within 0.5 degree, as a precise main plane of the same house. Otherwise the city pitch is kept if lidar agrees with it, and the plane needs a site check if it does not.
3. Beyond 4 degrees, or with no single lidar plane, the plane needs a site check.
4. One exception keeps a small plane from blocking a whole house. When the only planes lidar cannot settle are under 215 sq ft each, 4 degrees or less from the city pitch and 10% of the roof or less together, the house stays an estimate with a `review` flag that names the plane and both pitches. The exception applies only when the two pitches move the total area by under 0.5% and lie on the same side of 2 in 12, so it never decides between a shingle slope and a low slope.

The city pitch reads about 0.13 in 12 lower than lidar on average, and lidar lands on whole-number pitches, which is why lidar wins. Review round 2 confirmed this on 30 more houses and ruled out snow on the flight days. Review round 4 confirmed the "same pitch as another plane" exception on 20 houses no earlier round had used. It is still indirect evidence until a roof is taped. `references/accuracy.md` has the thresholds, the evidence and the error budget.

The outline matters more than the pitch. Lidar confirms the city roof outline only to about 4 in, and review round 3 found nothing free that does better. That is 2 to 5% of the area, and the tool prints it for each house as `summary.areaRange`. The one site measurement that helps most is a taped eave-to-eave width at the shingle edge. The second is the overhang at one roof-to-wall joint, which sizes the "Not counted" strip.

## License and attribution rules

- Put this line wherever the roof or its numbers are shown: "Contains data from the City of Sioux Falls, CC BY 4.0. Lidar: USGS 3DEP." The tool already writes it into `roof.json`, the GLB and the report.
- Use the results in-house. Each city layer's metadata says "This data is not intended for use in mapping products for resale", so do not sell the measurements or the model as a product. `references/licenses.md` quotes the text and says where to read it.
- Be polite to the city service: one house per request, never a bulk pull, and let the cache answer repeat runs. The client already waits 1 second between city requests and retries 3 times.
- Keep GPL and AGPL tools (`roofer`, Blender add-ons, OpenDroneMap) as separate programs that exchange files with this skill. Nothing copyleft is bundled here; `references/licenses.md` has the matrix.

## What it does not do yet

- It does not make any value `verified`. That needs the accuracy study on 3 to 5 roofs with known measurements, which is the next step in `references/implementation-plan.md`.
- It does not build tier C (outline plus typed pitch) or tier D (drone or phone capture), and it does not run `roofer`.
- It checks building permits only for work that changes the roof shape, and asks the city again when its cached answer is older than 30 days. Repair and remodel permits are shown as information. An addition built after June 2023 without a permit is invisible.
- It does not measure a dormer or raised roof part the city model lacks. Lidar return counts tell such a surface (`lidar-surface`, review) from a tree over the roof (`tree-over-roof`, info), but a person must still look at a photo to size it.
- It does not decide whether a slanted open edge is an eave or a rake. Those edges are counted as rake and raise `skewed-edge` (review from 30 ft, info from 10 ft).
- It does not count the lower roof that runs under the overhang of an upper roof. It reports how much that would be at an assumed 12 in overhang and adds it to no number.
- It does not clip faces that lie partly under another face. Such buildings get a `plan-area-mismatch` site check instead of a number.
- The studio has no wall-flashing class yet, so the studio's own eave and rake totals differ from `roof.json` on houses with roof-to-wall joints. Treat `roof.json` as the reference; `patches/README.md` explains the one-line studio patch that closes most of the gap.

## Reference files

- `references/missoula.md`: read for anything Missoula: endpoints, frames, the desk method, tiers, flags, the trace file, towns, limits and findings.
- `references/wings.md`: read for the wing-model lines (`--wings`): method, structural rules, gates, sigma, limits and the Blender-Suite spec export.
- `references/data-sources.md`: read when a Sioux Falls request fails or you need an endpoint, field name, unit, datum or service limit.
- `references/accuracy.md`: read when judging whether a number is good enough, or when a flag needs explaining.
- `references/roof-json.md`: read when another program must read or write `roof.json`.
- `references/validation.md`: read for the measured results on real houses and how to re-run them.
- `references/benchmark.md`: read before changing the code; it lists the 13 fixed test buildings and the results each review round must compare against.
- `references/review-log.md`: read for what each review round found, fixed and left open.
- `references/implementation-plan.md`: read to choose the next piece of work; it re-sequences plan experiments 024 to 034.
- `references/licenses.md`: read before adding a dependency or a data source.

To test the skill offline, run `python3 -m unittest discover -s tests` from the skill folder (122 tests, under 6 seconds; 79 Sioux Falls, the rest Missoula).
