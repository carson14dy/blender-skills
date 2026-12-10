# Office (Missoula) v4.2 GPU package: render lane

**Status:** READY v4.2. Nothing has been rented from here.

**Why v4.2.** The rented v4.1 run (rj-ab9b88: 41.2 min, 67.24 credits, every gate PASS) showed three trim defects in review (handoffs/gpu-results/rj-ab9b88/README.md on `claude/gpu-results`). v4.2 fixes them and adds a CPU gate that catches them. Everything else is unchanged.

| Item | Where | sha256 |
|---|---|---|
| Bundle **rj-89af1d** | `handoffs/gpu-render/bundles/rj-89af1d.zip` | `b7b9153dec17bee3d3e9906143509b0cf76a6a60f17dd82d0d70b4bdb7c55533` |
| Runner (adds the `trim_gate` stage) | `handoffs/gpu-render/bundles/render_chain_office_v4.sh` | see `GPU_JOB_V4.md` |
| Review crops, v4.1 vs v4.2, same cameras | `crops/v42/` | |
| House body v4.2 | `body/` (`BODY.md`) | `body.glb` `2d7d15bb...9b32` |

## The three defects

| | Defect | Cause | Fix |
|---|---|---|---|
| **A** | Garage ridge cap overruns and stops in mid-air with a vertical end face | The garage ridge's north end lies ON the main roof's south plane; the cap was built with square ends at both ridge ends, so its 2 cm crown stood proud there | `owner_look.build_ridge_caps`: a ridge end that lies on another roof plane is a junction. The cap is built 0.6 m past it and clipped by that plane (4 mm above it, inside the shingle relief), so it dies into the main roof. Gable ends stay square. |
| **B** | A "rake trim stub" floats past the garage/main junction | The garage plane has a 1.9 m level edge, 1.3 m above its eave, exactly in line (13° bearing) with the house's east rake: the measure lane's `raised-eave-edge`, a roof-to-wall junction. The body lane hung an eave gutter on it: the pure-white stub with a free end. | `trim_fix.py` (bundle time): gutters (and their downspouts) on a raised eave are removed. The fascia and soffit on that edge stay as its closure. Removing them too was tried: it opened a 0.2 x 0.3 m dark slot under the edge (rejected). |
| **C** | Sawtooth water table on the sloped side walls | The body lane's `stem_line` rounds the foundation top to 0.15 m steps of the grade | `body_build_v42.py` runs the lane's build unmodified with `stem_line` replaced: at most 3 level runs per wall, chosen to expose the least concrete; same bounds. Result: west, north and east walls 2 steps; north garage 1; the rest level. |

**Trim gate** (`trim_gate.py`): run at bundle time (`--require-trim-gate`) and in the runner before any beauty render. A FAIL stops the job.

| Check | Rule |
|---|---|
| T1 | Every ridge cap, fascia and gutter lies within 2 cm of its parent roof-edge line (touching or straddling it), and stands no further out than a fascia (10 cm) or gutter (25 cm). A board no edge claims fails. A gutter on a raised eave fails. |
| T2 | Nothing runs past its edge's end points by more than overhang + 2 cm. |
| T3 | No element end stands more than 1 cm above a roof plane that is not its own. |
| T4 | Water table at most 3 steps per wall. |

Gate results:
- On **v4.1 it FAILS on exactly A, B and C**: cap end 1.5 cm proud; gutter on the raised eave; water table 12 / 6 / 8 steps on the W / N / E walls.
- On **v4.2 it PASSES** (`crops/v42/trim_gate_*.json`).

## Unchanged, verified on the final scene (rj-89af1d)

| Check | Result |
|---|---|
| G6 | 254.234 vs 254.23 m² (+0.00 %); pitch 3.797 / 3.797 / 3.900 / 3.900 |
| Course vs eave per plane | 0.010 / 0.000 / 0.068 / 0.000° (limit 0.1°) |
| Hero framing | 80 % of the frame width, the same camera (27.8 m) |
| Displacement | 0 columns over 1 px |
| J2 | clean |
| Body fit | 0 pokes, walls under the overhang |
| Body checks | 9/9 PASS |
| `test_v4_fixes.py` | 15/15 |

**Rehearsal.** A fresh full CPU rehearsal of this exact zip and runner passed:
- smoke 12/12, env, then trim_gate PASS before any render;
- stills, crops, J2, the displacement check;
- 240 frames, both encodes;
- both PUTs.

## Crops (`crops/v42/`, CPU 24 spp, v4.1 = rj-ab9b88 as rented, v4.2 = rj-89af1d, identical cameras)

| File | Shows |
|---|---|
| `1_junction_aerial34_before_after.png` | The garage/main junction in aerial_34 |
| `2_junction_close_before_after.png`, `2_junction_close_v42.png` | A close camera on the junction: the gutter stub gone, the fascia closing the raised edge |
| `2b_garage_ridge_cap_end_zoom_before_after.png` | The cap end, 3x |
| `3_east_wall_at_grade_before_after.png`, `3_east_wall_at_grade_v42.png` | East wall at grade |
| `4_west_wall_at_grade_before_after.png`, `4_west_wall_at_grade_v42.png` | West wall at grade |

---

# (previous) Office (Missoula) v4.1 GPU package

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
