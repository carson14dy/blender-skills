# GPU render lane: handover (Worker E -> next session)

Branch `claude/gpu-render` only; no PR; repo is public (no secrets, no addresses except the two allowed). Blender-Suite stays pinned at `ac02c0b`
(+ the vendored `render_rtx6000.py`, unedited). Read `GPU_JOB.md` (rules, slots, polling) and `GPU_JOB_v4.md` (current run).

## State
- Run rj-e72a46 (v3) is done (results on `claude/gpu-results`). v4 is built, NOT run: runner `bundles/render_chain_v4.sh`, main bundle `bundles/rj-1a0153.zip`
  (Sioux Falls m1 + check variants; owner says Missoula now, so run it without models), office `bundles/rj-5a5768.zip` (measure lane rj-8c232c @ ac5b9d9 +
  house body 1ed1daa). Shas in `GPU_JOB_v4.md`.
- **Missoula-only v4 start**: the command in `GPU_JOB_v4.md` with `ONLY_MODELS=none` instead of `ONLY_MODELS=m1` (dry-run tested: no m1 stage, office J1 (3 stills, turntable
  forced by `TT_FORCE=1` under `TOTAL_CAP_S`), crops, J2, displacement check). Slots: `office_checks.zip`, `office_media.zip` (add `checks.zip` if you want the smoke/pins files).
  Still needed before renting: the measure lane's FINAL roof (garage pitch/sliver/overhang may have moved again) and B's body rebuilt on it, then rebuild the office
  zip (below) -> new id/sha, update the start command.

## The four fixes (all in `.claude/skills/roof-studio-lab/scripts/gpu/`, proofs in `v4_proofs/`)
1. Displacement seam (verified on Sioux Falls m1, CPU 8 spp before/after; NOT yet on Missoula): not the edge guard (ablation without insets keeps it); it is a shared long
   internal diagonal of sliver triangles in one plane. `owner_look._quadrangulate` merges coplanar triangle pairs into convex quads (`OWNER_QUADS=0` = old behaviour).
   Facets with 3+ quads still have internal edges: look for seams in every beauty view you render. A dissolve-to-n-gon variant lost the relief (do not use); a regrid
   into 0.5 m cells and a 2 mm underlay were tried and did not help (kept in `rehearsal/owner_look_experiments_NOT_USED.py`).
2. Valley crop (verified): the pattern was right; the crop camera was grazing. `detail_crops.py` now looks at the valley from above along the two planes' mean normal.
   `owner_look.uv_frame_check` (UV space, per plane: eave angle <= 0.1 deg, 1 UV = 1 m, no shear) runs on every displaced render; `owner_check.py` fails on it.
3. Black crack (verified on m1 with the old camera; office terrain seam verified in `v4_proofs/5_*`): `render_demo_owner.fix_site_edges` lowers the rim of ground-cover tiles
   (> 20 m) under the grade plane; for the office `body_apply.py` cuts the terrain only where whole faces are inside the body's ground patch, lowers the patch 1.5 cm and
   adds a skirt down to it. The skirt reads as a shadowed bank of earth (fine, not black).
4. Hero framing (verified on m1 and office): `render_demo_owner.plan_cameras` moves the hero along its line of sight until the house vertices span 65 % of the width
   (`OWNER_HERO_WIDTH`); `scene_bboxes` ignores ground cover for the clear box and uses the body's wall_* objects when the pipeline Walls are hidden; `make_ground_fn`
   clamps to the terrain tile. Manifest keys: `hero_framing`, `site_edge_fix`, `clear_bbox`.
Other: `TT_FORCE=1`, `ONLY_MODELS`, J2 recognises roofs by collection (the pipeline office roof is named "F1 3.8-12"), `OWNER_DEBUG_CAM` / `OWNER_BORDER` render one camera / a region.

## Half-done / not done
- Missoula before/after crops (aerial_34, valley, hero_street) with the final bundle: only a CPU preview of the office exists (hero/aerial in `/tmp` scratch, not kept).
- Check that B's body walls sit under the roof overhang (the walls get an overhang in the measure lane's next bundle): not checked; B's body is built on the older roof (garage 3.62).
- G6 on rj-8c232c passes (254.234 vs 254.23 m2). The old "south eave above terrain" finding came from the pipeline's `Walls` eave top vs the flat `Ground (grade)`/terrain
  sampling; I did not re-check it on the new bundle.
- Displacement check on the office roof (old bundle): 2-3 px on 2 of 2260 columns of the roof-contour views; `columns_over_1px` is now in `displacement_check.json` (kit overlay only; not in rj-1a0153's
  displacement_check? it is: rj-1a0153 was built after the change). `make_check_report.py` is not updated for v3/v4 manifests, tt_skipped or smoke sections.
- Result analysis (CHECK_REPORT.md for rj-e72a46) was never written.

## Rebuild the office zip (needs bpy: the scratch venv with bpy 5.3.0, numpy, pillow, shapely, scipy)
```
python3 .claude/skills/roof-studio-lab/scripts/gpu/prep_office_bundle.py MEASURE_BUNDLE.zip OUT_DIR --roof-json roof.json --source-commit SHA \
  --blender-suite ../blender-suite --scratch SCRATCH_DIR --body-dir <house-body out/ dir: body.blend + body.json> --body-script <house-body append_body.py, unmodified>
```
`append_body.py`/`out/body.*` come from branch `claude/house-body` (not copied here). Prints g6_ok (must be true) and the new id/sha. Id-to-house maps are in `scratch/` (untracked).
Main bundle: `build_bundles.py MODELS_DIR OUT --blender-suite ../blender-suite --scratch DIR --j4-dir <j4 kit> --j4-houses 24 --j4-spec "..."`.

## CPU rehearsal (no GPU here; rehearsal only, never set on the box: `RTX6000_ALLOW_CPU=1`)
- `rehearsal/run_crop.sh NAME CAM x0,y0,x1,y1 [ENV...]` (paths inside point at my old scratch; edit `S`, `M`, `G`): one still camera/region at 8 samples via `render_demo_owner.py`
  with `OWNER_DEBUG_CAM`/`OWNER_BORDER`. `RENDER_DEMO_ORIG` = Blender-Suite's `property-model-pipeline/scripts/blender/render_demo.py`.
- `rehearsal/vcam.py`, `facecam.py`: a detail-crop camera / a straight-on view of one facet. `detail_crops.py` accepts `RTX6000_ALLOW_CPU=1 CROP_SAMPLES=24`.
- Whole chain on CPU: `DRY_RUN=1` plans only; a real CPU pass needs `RTX6000_ALLOW_CPU=1 SKIP_SMOKE=1 SKIP_ENV=1 DEVICE=cpu RENDER_ARGS="--samples 4 --max-size 960 --limit 2"` and a symlinked venv at `$RL_ROOT/venv`.
- Pitfall: never name a scratch script `dis.py` (shadows the stdlib `dis`; bpy then crashes with "InitGoogleLogging twice").

## Start command for the box
See `GPU_JOB_v4.md` ("Start"). Rules: rent at 98 credits/h, `max_credits_per_hour: 98`, `auto_pause_minutes: 10`, poll <= 50 s, stop on DONE/FAIL/6 min silence/over time, never leave it running.
