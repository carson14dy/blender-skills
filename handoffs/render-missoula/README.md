# Office (Missoula) v4.1 GPU package: render lane

**Status:** READY for the coordinator's review. Nothing has been rented; nothing has run on a GPU yet.

## What is in it

| Item | Where | sha256 |
|---|---|---|
| Bundle (neutral id) **rj-ab9b88** | `handoffs/gpu-render/bundles/rj-ab9b88.zip` | `12f0817d47515f301d1406ed3a63088e887ece9c53b5b594c94f35b5186179bb` |
| Runner | `handoffs/gpu-render/bundles/render_chain_office_v4.sh` | `979fe0b41b8e630006702aac19afa466fa837a4e3434a7ee91bd28e24c65f480` |
| Job, start command, poll, estimate | `GPU_JOB_V4.md` | |
| Before/after crops (CPU, low samples) | `crops/` | |
| Rebuilt house body + provenance | `body/` (`BODY.md`) | `body.glb` `a044aaba...0059` |

v4.1 supersedes v4 (rj-185c18), which went out before lane E's parallel fixes were reconciled.

**Bundle rj-ab9b88 contents:**
- The measure lane's FINAL rj-8c232c (cc78a3d, sha256 31e4c8c1...), with the roof planes unchanged.
- The house body `a044aaba`: the body lane's scripts at 1ed1daa, unmodified, rebuilt on that roof.json. It is the **single source for walls and trim**; the bundle's Walls and Details are hidden. Provenance (scripts commit, input roof.json sha, body.glb sha) is in `chain.json` and `g6.json`.
- The full kit and the Blender-Suite pins (render_demo.py, rigs_demo.py at ac02c0b).
- The label `rendered from the measured model; openings and trim illustrative`, burnt into the stills and crops.
- Neutral: the scan passes, and the URLs use the commit sha.

## Gates on the FINAL scene (rj-ab9b88, CPU)

| Gate | Result |
|---|---|
| **G6** (exact Newell area vs roof.json) | **PASS**:<br>- total 254.234 vs 254.23 m² (+0.00 %)<br>- faces 91.27 / 77.72 / 44.41 / 40.84 m², each within 0.01 %<br>- pitch 3.797 / 3.797 / 3.900 / 3.900 in 12<br>- measure_mesh.py 254.234 |
| **Body fit** | **PASS**:<br>- 0 trim/barge/gutter/downspout vertices above the shingle top<br>- walls 0.24-0.31 m inside the drip edge<br>- wall tops 0.20 m under the roof |
| **J2 flat-ID** (9 views) | Every view has exactly the class colours (6-7, no blended pixel); all 4 facets present; 0 unlabelled roof faces. |
| **Displacement silhouette** (8 elevations, 80 px/m) | **PASS**: max 1 px, **0 columns over 1 px**. |
| **Shingle UV frame**, per plane (lane E's check; `owner_check.py` fails on it) | **PASS**. Course vs eave: F1 0.010°, F2 0.000°, F3 0.068°, F4 0.000° (limit 0.1°); scale error ≤ 1e-7; shear ≤ 1e-7.<br>Course vs each eave edge: F1 [0.0], F2 [0.0], F3 [0.022, 0.069] (two eave pieces), F4 [0.0]. |
| **Hero framing** | The house spans **80 %** of the frame width. Camera 27.8 m out (v3: 37.9 m), eye 1.7 m, inside the LiDAR tile. |
| `test_v4_fixes.py` | **15/15 PASS**. It fails on the v3 code at F1. |

## Reconciliation with lane E (9efbba7): one code path

| Fault | Taken | Why |
|---|---|---|
| 1. seam | **Both, combined.** Mine: per plane, coplanar join + T-junction weld + dissolve + guard rings on the outline only + beauty triangulation. Then lane E's `join_triangles` makes convex quads. | E found the dicing mismatch across a long internal diagonal; mine removes guard bands and cracks along internal and split edges, which E's quads alone leave where a plane is split or has a T-junction. A/B: `crops/1_*`. |
| 2. valley | **Lane E's camera** (from above along the planes' mean normal; the coordinator accepted it) **and its UV frame check**. Courses now follow each plane's **measured eave**. | The office garage eave drops 0.9° (2.9° in-plane). Level courses failed E's check there (2.94°) and would taper 0.4 m against the gutter. |
| 3. crack / ground | **Mine.** `ground_conform.py` merges the body's bare earth into the terrain mesh (one welded surface, 1.2 m feather). Render-only: skirt to the horizon, lawn ripple smoothing. Lane E's `fix_site_edges` is kept (a no-op on the office: no grade plane). | E's cut + lowered patch + skirt left the visible step the coordinator rejected. Same-camera A/B: `crops/3_lawn_step_same_camera_laneE_vs_v41.png`. |
| 4. hero | **Mine** (80 % of the width, the turntable refit the same way) plus lane E's clear-bbox rule. | The coordinator asked for 80 %. |

**Also:**
- The ridge caps are rebuilt from the measured ridges; rj-8c232c's caps sit about 0.2 m off the new garage ridge and overrun the gable.
- Lane E's v4 runner (`render_chain_v4.sh`) stays untouched. The office runner is `render_chain_office_v4.sh`, a fresh-box, Missoula-only chain, rehearsed end to end.

## Crops (`crops/`, CPU at 16-32 spp, not 1024-spp quality)

**Before images:**
- **v3:** the v3 kit (origin/claude/gpu-render c5098cf) on the v3-style scene (1ed1daa body, cut ground).
- **lane E:** E's office bundle rj-5a5768 rendered with the final kit and the same camera, so only the ground differs.

| File | Shows |
|---|---|
| `1_seam_aerial34_m1_4k_window_before_after.png` | The dashed crack on the model where it was seen (rj-e72a46 m1), gone with v4.1. The office planes never had it; the test covers both. |
| `2_valley_office_before_after.png`, `2_valley_office_after.png` | v3 grazing camera (bands) vs v4.1 (face-on, chevron at the valley, courses along each eave) |
| `2_eave_office_after.png` | Eave close-up |
| `3_ground_aerial34_office_4k_window_before_after.png` | v3's jagged black cracks around the house vs one welded ground |
| `3_lawn_step_same_camera_laneE_vs_v41.png` | **The coordinator's spot** (porch steps, walkway, garage-apron corner), same 4K hero camera: lane E's raised lip vs a continuous lawn |
| `4_hero_street_office_before_after.png`, `4_hero_street_office_after.png` | Black band and a small house vs skirt to the horizon and the house at 80 % width; label shown |
| `aerial_34_office_before_after.png`, `top_down_office_after.png` | Whole stills |

## Verified vs assumed

| Verified here (CPU) | Assumed until the box runs |
|---|---|
| - Every gate above on the final scene<br>- regression tests<br>- body fit<br>- the full runner rehearsal end to end on a fresh environment: real Blender 5.3.0 download and sha256, profile tests 12/12, uv/bpy env, stills, crops, J2, displacement check, all 240 turntable frames, both encodes (240 frames each), both PUTs, UPLOAD_ONLY<br>- a turntable frame rendered in sequence equals the same frame rendered alone (adaptive dicing follows the camera) | - The 4K/1024 time per still for this scene: estimate 5.7-8 s, from rj-e72a46's measured 5.72 s.<br>- The OptiX path: the same profile code passed 12/12 on the box in rj-e72a46.<br>- x264 time at 4K on the box CPU.<br>- Upload speed. |
