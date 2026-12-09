# Step 6: the Rooftec Missoula office through property-model-pipeline

The job folders (two) live in scratch and are not in git. This file records what ran, what did not, and how the pipeline's
numbers compare with the desk estimate. The office address is the one address allowed in the repo; nothing here is a customer.

## Which point cloud

None. 3DEP EPT has no dense Missoula collection: the `MT_*` entries have loose-rectangle bounds, and the Missoula nodes
exist only at depth 5 (coarse). The state's 2019 flight (spring 2019, QL1, 8 pulses/m2) is published only as the 3-ft
surface and bare-earth rasters. So the pipeline's `fetch` and `lidar` stages cannot run for Missoula.

What I fed the pipeline instead (all from the 3-ft rasters, `step6/*.py`):

| Pipeline input | Made from | Honest label |
|---|---|---|
| `observations.json` `roof_z` | 207 raster cell centres on the accepted RANSAC planes (>= 8 cells within 0.12 m), sigma 0.12 m | surface cells, one value per 3 ft, not returns |
| `observations.json` `outline` | the state footprint after my squaring, sigma 0.30 m | drip edge |
| `data/lidar_roof.npy`, `data/lidar.json` | the same cells with plane labels; flight date 2019-05-23, leaf-on | a plane table from a raster |
| `data/lidar_points.npy` | DTM cells as class 2, surface cells above 0.5 m as class 1, one return each | only to let `build_site.py` make a terrain |
| `spec.json` | wings written by hand from the desk planes (below) | judgement step S3 |

Cells above 5 m (tree canopy over the north eave; the ridge is 4.6 m) were left out of the fit and labelled unassigned.

## Wing spec (S3)

- `M`: gable, ridge azimuth 103.4 deg true, 15.6 x 11.0 m walls, ridge about 0.8 m off centre (equal pitches, so the plates
  differ: `eave_height` 2.42 m north, `eave_height_b` 3.29 m south).
- `G`: attached garage, a cross gable facing the street (south), azimuth 14 deg, pitch 3.8/12 west and 3.5/12 east, plates
  2.72 m / 3.43 m. The north end is held at 12.56 m long (not free): it lies under the main roof where no cell sees it.
  A free `G.length` wandered to 9.3 m, turned two valleys into wall flashing and gave a 2% smaller area with the same sigma.
- Ridge height difference main to garage, fitted: 4.56 m and 4.37 m, 0.19 m = 0.64 ft. The owner said about 0.7 ft.

## Stages

| Stage | Result |
|---|---|
| `new`, `init` | job from the office coordinates, region profile `missoula-mt` (passes `propmodel.regions --check`) |
| `records`, `hazards`, `fetch`, `lidar`, `city3d` | skipped (job.json `skip`): the records come from my cadastral lane; no point cloud; no city LOD2 |
| `fit` | G3 pass: roof_z RMS 0.041 m, 0.5% of returns outside the model, no CONFLICT, every plane of 8 m2 or more explained |
| `edges` (S4, drip edges measured from the outermost on-plane returns) | NOT RUN. It needs point returns. The overhang is the prior (0.45 m, sigma 0.15 m) plus the footprint outline, so there is no measured-overhang area step |
| `checks` | G5 pass (closure +0.1%, pitch within 0.04/12 of the plane table), but see "What the gates do not say" |
| `blender`, `details`, `site`, `thumb` | built; G6 pass after the mesh-area fix below |
| `diagrams` | G7 pass, 9 totals equal the report |
| `export` | `studio.glb`, 56 objects, 4 roof facets |
| `package` | G8.repo pass (3 identifiers), PDF 11 pages |
| `test` (strict-CSP smoke, desktop and phone) | pass; squares 30.12 and 4 facets equal the report. Two console warnings: one 404 per viewport |
| `package_house.py --verify-site` | FAILS on my scratch site: 3 files MISSING (`catalog/solar.json`, `catalog/suppliers/sioux-falls.json`, `catalog/suppliers/solar.json`) and 12 CHANGED against `site_manifest.json`. The manifest on the pipeline branch is older than the lab site; it is not a fault in the house. The 404 is consistent with the missing catalog files (not checked request by request) |
| `render` (S10) | bundle only, below. No GPU box was rented |

## Comparison with the desk estimate (`references/office-example/roof.json`)

| Quantity | Desk (mt_desk, raster plane fit) | Pipeline (wing fit) | Difference |
|---|---|---|---|
| Sloped roof area | 2,911 ft2 (range 2,651 to 3,170) | 3,012 +- 89 ft2 | +101 ft2, +3.5% |
| Squares | 29.11 | 30.12 | +1.01 |
| Plan area | 2,776 ft2 | 2,872 ft2 | +3.5% |
| Facet pitches | 3.82, 3.82, 3.82, 3.54 /12 | 3.8, 3.8, 3.8, 3.6 /12 | within 0.1/12 |
| Facet azimuths (true) | 13.5, 193.3, 284.1, 103.7 | main axis 103.3, garage axis 13.4 | same axes |
| North main face | 1,223 ft2 | 1,251 ft2 | +2% |
| South main face | 736 ft2 | 711 ft2 | -3% |
| Garage west face | 582 ft2 | 631 ft2 | +9% |
| Garage east face | 370 ft2 | 419 ft2 | +13% |
| Ridge | 92.0 ft | 92.6 +- 1.7 ft | +0.7% |
| Valley | 27.3 ft | 18.1 +- 2.3 ft | -34% |
| Eave | 125.6 ft | 160.5 +- 4.4 ft | +28% |
| Rake | 130.3 ft | 104.9 +- 3.2 ft | -20% |
| Wall flashing (step and head) | 0 ft | 12.4 + 5.7 ft | owner says none |
| Ridge height, main / garage | 4.61 / 4.39 m | 4.56 / 4.37 m | within 0.05 m |

What to take from it:

- Area agrees within the desk's own range, and the planes agree on pitch and axis. The two methods are not independent: both
  use the same raster cells, so agreement tests the geometry fit, not the survey.
- The garage faces differ by 9 to 13%. The desk clips each plane where it meets its neighbour; the wing model carries the garage
  planes to the (assumed) north end and counts the part up to the junction. The pipeline's area is the larger and rests on
  the held length.
- Edge totals differ more than area, and the cause is classification, not measurement: eave plus rake is 255.9 ft (desk) against
  265.4 ft (pipeline), so the total drip edge agrees within 4%. What moves between the lines is the garage junction. The
  pipeline calls 18 ft of it wall flashing where the owner says there is none (valleys only). I trust the desk
  classification there and treat the pipeline's valley and flashing split as wrong for this house.
- The pipeline's quoted sigma (+- 3.0% on area) is conditional on the spec. One unobservable choice (the garage's north end)
  moved area by 2.4% and valley length by 12 ft. The desk's +- 8.9% is the more honest range for a raster-only run.

## What the gates do not say

- G5 `go: publishable` passed with the drip-edge stage never run. For a lidar house that is a hard step (the 1.5 h to
  +9.4% lesson in the runbook). Here the overhang is assumed and the outline is the state footprint, so the numbers are
  Draft/Inferred, not Measured, whatever G5 says.
- The `roof_z` sigma of 0.12 m is conservative: the fit's variance factor is 0.12 to 0.18, so reported sigmas are probably
  about 2 to 3 times too wide on the vertical and the rest is spec-dependent.
- G4 is absent from the gate table (no `edges` stage), not passed.

## Pipeline defect found (not fixed on the branch)

`demo_run.py` `MESH_AREA` overcounts concave facets. The roof mesh area sums `|cross|/2` over a fan from vertex 0, which is
exact only for convex polygons. This house's south face has a notch where the garage crosses it: the gate read 278.58 m2
against a report and a Newell area of 273.20 m2 (+1.97%), and G6.mesh is a hard STOP (it is not in `OVERRIDABLE`, so `--yes`
does not help). Any cross-gable house can trip it. The one-line fix is in `step6/pipeline-patches.md`; I used it in my
scratch copy only.

## Bundle

`handoffs/gpu-render/bundles/rj-f39746.zip` (2.5 MB): `model_site.blend` (packed, scrubbed), `render_job.json`,
`seed_points.npy`, `bundle.json`. Neutral id, front azimuth 180 (the street side). I unzipped it and searched every member,
the blend's raw bytes included, for the city, street, number, coordinates, the company name and the scratch path: nothing.
Because the terrain in the blend comes from the 3-ft bare-earth raster, it is smoother than a point-cloud terrain.

## Files

- `handoffs/missoula-measure/step6/extract.py`, `mkjob.py`, `mklidar.py`: build the job's observations and plane table from
  the offline office cache. They use the scratchpad paths of this session; edit the top of each to rerun.
- `handoffs/missoula-measure/step6/pipeline-patches.md`: the three local changes to the pipeline copy.
