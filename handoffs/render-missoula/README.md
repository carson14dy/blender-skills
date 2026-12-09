# Office (Missoula) v4 GPU package: render lane

**Status:** READY for the coordinator's review. Nothing has been rented; nothing has run on a GPU yet.

## What is in it

| Item | Where | sha256 |
|---|---|---|
| Bundle (neutral id) | `handoffs/gpu-render/bundles/rj-185c18.zip` | `53c6663727f3841a443ae341071f661c405f7acb580f8ff5c3d100650afd72ce` |
| Runner | `handoffs/gpu-render/bundles/render_chain_v4.sh` | `84e711d3030d97a70e36de3d3b48546ce51be2c6fc92e53ca65a772cabfe2c8a` |
| Job, start command, poll, estimate | `GPU_JOB_V4.md` | |
| Before/after crops (CPU, low samples) | `crops/` | |

**Bundle rj-185c18 contents:**
- The measure lane's rj-8c232c (cc78a3d; roof.json after checkpoint 2), with the planes unchanged.
- The house body, rebuilt on that roof.json by the body lane's own scripts, unmodified (house-body @1ed1daa: `prep_inputs.py --roof` + `build_body.py --check`, 9/9 checks PASS). body.glb sha256 `a044aaba…0059`. It is appended with the lane's `append_body.py`, also unmodified.
- The full kit (`kit/`) and the Blender-Suite pins (render_demo.py, rigs_demo.py at ac02c0b).
- The label `rendered from the measured model; openings and trim illustrative`, burnt into the stills and crops.
- No address, place or owner name: the scan passes, and the url uses the commit sha path under `gpu-render/`.

## Gates, run here

| Gate | Result |
|---|---|
| **G6** (exact Newell area vs roof.json) | **PASS**:<br>- total 254.234 vs 254.23 m² (+0.00 %)<br>- faces 91.27 / 77.72 / 44.41 / 40.84 m², each within 0.01 %<br>- pitch 3.797 / 3.797 / 3.900 / 3.900 vs 3.8 / 3.8 / 3.9 / 3.9 in 12<br>- measure_mesh.py cross-check 254.234 |
| **Body under the overhang** | Every wall is 0.24-0.31 m inside the roof edge (nothing flush).<br>Wall tops are 0.20 m under the roof.<br>Nothing pokes above the shingles except the chimney.<br>With the 1ed1daa body, fascia stood up to 7.9 cm above the garage gable peak, because the garage roof moved in checkpoint 2. |
| **J2 flat-ID** (9 views, CPU) | Every view has exactly the class colours (no blended pixel), and all 4 facets are present.<br>Facet plan area in the 0.102 m/px top view is 92-100 % of the model; ridge caps and the chimney occlude the rest. |
| **Displacement silhouette** (8 elevations, 80 px/m) | **PASS**: max 1 px, **0 columns over 1 px** in every view. |
| **Regression test** `test_v4_fixes.py` | 10/10 PASS. It FAILS on the v3 code (F1). |

## The four faults (from rj-e72a46) and the fixes

1. **aerial_34 dashed seam.** This was a real crack along a long internal diagonal of a sliver-triangle fan on the main facet, reproduced on the v3 model. Fix (`owner_look.apply_roof_displacement`), per roof plane:
   1. Coplanar facets are joined into one plane.
   2. T-junctions are split and welded.
   3. The faces are dissolved to one outline.
   4. The 1 cm guard rings are inset on that outline only.
   5. The interior is beauty-triangulated.

   Result: no guard band and no crack inside a plane.
2. **crop_valley "diagonal bands".** The courses were already parallel to each plane's eave (0.00° on every plane, now logged per plane as `course_vs_eave_deg`). The v3 valley camera sat beside the valley and looked along one plane's eave at a grazing angle. The valley crop now looks up the valley from beyond its eave end, so both planes show their courses meeting the valley. The UV frame now comes from the plane normal itself.
3. **Black crack at the terrain/apron seam**, and on the office a black band under the hero. The 60 m LiDAR tile ends 0-3 m above render_demo's flat apron. Fixes:
   - **Skirt (render only):** a welded skirt continues the tile to the horizon in its own material. The edge height eases to the median, with a widening moving average so the edge ripple is not extruded.
   - **Ground conform (in the bundle):** the body's re-estimated bare earth is merged into the terrain mesh by `ground_conform.py`. This replaces the v3 cut-hole-plus-loose-patch-cells ground, whose sawtooth edge showed black cracks.
   - **Lawn smoothing (render only):** the 2019 LiDAR 0.9 m ripple ("plough furrows") is z-smoothed on the lawn. Heights under and within 0.6 m of everything standing on the ground are exact, with a 1.5 m falloff.
4. **Hero framing.** The hero is now fitted to the real house points (roof plus body vertices), not to the bbox corners. Same bearing, 58° hfov and 1.7 m eye height. The house fills 80 % of the width, with the camera 27.8 m out (was 37.9 m) and inside the LiDAR tile. The turntable is refitted the same way: 78 %, radius 56.8 m, centred.

**Also fixed:**
- The pipeline's ridge caps in rj-8c232c were stale: about 0.2 m west of the new garage ridge, and overrunning the south gable by about 0.25 m. For the beauty renders they are hidden and rebuilt from the measured ridge edges (12 in caps).
- The office label is burnt into the stills and crops.

**Not modelled** (as in v3): hip/valley flashing detail, drip edge, pipe boots.

## Verified vs assumed

| Verified here (CPU) | Assumed until the box runs |
|---|---|
| - G6, J2 flat-ID and the displacement check<br>- body fit<br>- regression tests<br>- the full runner rehearsal end to end on CPU: real Blender 5.3.0 download and sha256, the profile tests T1-T8, uv/bpy env, stills, crops, J2, the 240-frame turntable at low resolution, both encodes, both PUTs to a local server<br>- a turntable frame rendered in sequence is pixel-identical to the same frame rendered alone, so adaptive dicing follows the camera | - the 4K/1024 time per still for this scene: estimate 5.72-8 s from rj-e72a46's measured 5.72 s<br>- the OptiX path: the same profile code passed 12/12 on the box in rj-e72a46<br>- x264 time at 4K on the box CPU<br>- upload speed |

## Crops (`crops/`, CPU rehearsal renders at 16-32 spp, not the 1024-spp beauty quality)

**Shingle relief:** the shingle relief is real displacement; at 16-32 spp on CPU it reads flatter than it will at 1024 spp with OIDN.

**Before images:**
- The before images are the v3 kit (origin/claude/gpu-render) on the v3-style scene: the 1ed1daa body and the cut-hole ground.
- The before valley crop is a scratch copy of v3 detail_crops.py with only the sample count lowered.

| File | Shows |
|---|---|
| `1_aerial34_seam_m1_4k_window_before_after.png` | Fault 1, on the model where it was seen (rj-e72a46 m1, same 4K aerial_34 window). The dashed crack is gone. The office roof has single-polygon planes and never showed it; the regression test covers both. |
| `2_valley_office_before_after.png`, `2_valley_office_after.png` | Fault 2. Before: the v3 camera looks along one plane's eave, so the courses read as diagonal bands. After: looking up the valley, both planes' courses run along their own eaves. |
| `2_eave_office_after.png` | Eave close-up: starter course, gutter, fascia |
| `3_ground_aerial34_office_4k_window_before_after.png` | Fault 3. Before: the jagged black cracks between the terrain hole and the loose patch cells. After: one welded ground surface. |
| `3-4_hero_street_office_before_after.png`, `3-4_hero_street_office_after.png` | Faults 3 and 4. Before: the black band (the tile cliff) and a small house. After: the skirt, and the house at 80 % of the width. The label is shown. |
| `aerial_34_office_before_after.png`, `top_down_office_after.png` | The whole stills. After: no grey apron, no furrows, the new ridge caps. |
| `nit_body_barge_past_junction_4k.png` | **Open, small:** the body's east-gable barge board runs about 0.5 m past the house/garage junction onto the garage roof (body-lane trim, Illustrative). Left as built; the body lane can trim it. |
