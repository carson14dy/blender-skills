# GPU job v3: render + check the measured models with the owner's RTX PRO 6000 profile, one chained job, one box

Rules that do not bend are in Blender-Suite `CLAUDE.md` ("Rented GPUs and paid services"): 98 credits/h approved,
`max_credits_per_hour: 98`, `auto_pause_minutes: 10`, poll every <= 50 s, stop the box first on DONE / FAIL / stall / over time.
The box clones only the public Blender-Suite repo (anonymous https, no token); every script of ours rides in the bundle. The runner checks the
sha256 of the Blender-Suite scripts it runs unmodified (commit `ac02c0b`) and fails at once if they differ.
**New in v3:** the owner's profile `rtx6000/1` (`render_rtx6000.py`, shipped unedited in the kit) replaces the 128-sample list, and the first paid
stage is `gpu_smoke` (Blender 5.3.0 CLI + `test_rtx6000/run_tests.py --gpu`): any FAIL = FAIL.marker, nothing else runs.

| What | Id / file | sha256 |
|---|---|---|
| runner | `bundles/render_chain.sh` | `c13ddd6733f1575f8f29aa252171f1cbcd50374e689721402d02c3b1cf6be453` |
| main bundle (kit incl. profile + smoke tests, Sioux Falls, 2 studio-model check variants, J4 scripts) | `bundles/rj-e72a46.zip` | `5d566d340fb2082332fbfb00eccbeb2476e3d4f60a54e5eedc64f7fa541a4ef6` |
| office (later, own run) | `bundles/rj-8f1258.zip` + runner `bundles/render_chain_v31.sh` (see "Office later") | zip `faf817ce63bb059e472e461a7c2c8e472e689e962e2977fb3699757be1489317`, runner `9f8869edb7f2c3d8be7b4a0d5e3e8127b83110cfe218e13242f0d4724c2e869b` |

Raw URLs: `https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/<file>`. The office is not in this chain: when the final office roof (and body) exist I rebuild a wrapped office zip with a new id (`prep_office_bundle.py`, about 10 minutes) and it runs later on the same box ("Office later").

## What runs, in this order

| Stage | What | Box minutes (estimate; the 4K/1024 per-still time is the unknown, see below) |
|---|---|---|
| bundle + pins | download, sha256, SHA256SUMS, Blender-Suite script pins | 0.5 |
| `gpu_smoke` | apt libs, Blender 5.3.0 tarball (sha256 from download.blender.org's `blender-5.3.0.sha256`), `blender --version`, `run_tests.py --gpu` (T1-T8 style on the real card: OptiX, no CPU device, 4K 16-bit RGBA still, GPU memory peak) | 3-5 |
| `env` | uv venv + `bpy==5.3.0` (cached in /workspace) | 1-1.5 |
| J1 Sioux Falls beauty, **beauty tier** | stills 3840x2160, 1024 samples, threshold 0.01 (2048 with `RTX6000_HEAVY=1`), OIDN accurate on the GPU, AgX MHC, 16-bit RGBA PNG, displaced shingle roof; then the **turntable policy** | stills 3 x still_s; crops 2 x still_s |
| turntable policy | after the stills: estimate = 240 x still_s x 1.1; rendered at the full profile only if it fits what is left of `J12_BUDGET_S` (25 min), else `tt_skipped estimate_min=.. est_credits=..` in the status, DONE.marker and `j1/m1/tt_skipped.json`. Frames and quality are never lowered | 0 (skipped) unless still_s < ~5 s |
| J2 check passes: Sioux Falls + 2 studio-model variants | `check_passes.py`, undisplaced, flat colours, 1 sample, no denoiser (**exempt from the profile**); displacement silhouette check | 4 |
| J4 synthetic sensors | Worker P's script, unmodified (**exempt**): 24 houses, 2048 px, 128 samples, DSM mean/max/TIN | 5-8 |
| J3 virtual homes, **dataset tier** | `make_house_owner.py`: their 1440 px and `--samples` (64) kept, everything else of the profile (threshold 0.01, OptiX only, GPU OIDN accurate, GPU compositor, AgX MHC, 16-bit RGBA); budget what is left of the 75 min (about 45 min, capped `J3_MAX_S=2700`) | up to 45 (cap) |
| results | zips + PUT | 3-5 |

**Estimate for the main bundle:** fixed part about 3-5 (smoke) + 1.5 (env) + J1 6-12 (3 stills + 2 crops at 4K/1024, if one frame takes 30-90 s; turntable skipped) + 4 (J2) +
5-8 (J4) = **20-31 min**, J3 gets the rest up to 45 min, results 3-5: **whole job 70-80 min, hard cap 75** (`TOTAL_CAP_S=4500` shrinks the J3 budget so the cap holds).
At 98 credits/h that is **about 115-125 credits** (about 20-30 credits without J3). A 240-frame 4K/1024 turntable at 60 s per frame would be 4.4 h = about 430 credits: that is
why it is skipped by policy. If the real still time is under ~5 s the turntable runs and is paid for within the budget.

### The owner's profile (render_rtx6000.py "rtx6000/1", unedited)
Beauty tier (J1 stills, detail crops, turntable): Cycles on OptiX only (every OptiX device use=True, every CPU device use=False), persistent data on, auto tile off, 3840x2160 at 100 %,
adaptive sampling on with threshold 0.01, 1024 samples (2048 when heavy), OIDN RGB_ALBEDO_NORMAL on the GPU with ACCURATE prefilter, GPU compositor, AgX with look
'AgX - Medium High Contrast', PNG 16-bit RGBA, viewport preview 128 + denoise. `render_demo_owner.py` applies it in `setup_device`, i.e. after `render_demo.py`'s `setup_look`
(which sets 8-bit RGB PNG), and sets the job's stills/turntable to 3840x2160 / 1024. The 16-bit RGBA PNGs go through `render_demo`'s JPEG, luminance and
the ffmpeg encode without trouble (rehearsed here). Dataset tier (J3): see the table. Every image's settings are read back at render time into `owner_manifest_*.json`
(with seconds and GPU memory peak) and `owner_check.py` asserts `render_rtx6000.verify()` on each; its FAIL text names the profile (`rtx6000/1 profile violated`).
Exit 4 = no OptiX GPU (`RTX6000_ALLOW_CPU=1` is rehearsal only and is never set on the box). **Exempt on purpose:** J2 check passes (flat emission ids, 1 sample, no denoiser,
exact colours, undisplaced mesh) and the J4 synthetic sensor (measurement checks and test inputs, not beauty renders); the manifests say so.

### Roof displacement (J1 only)
`displacement_method = DISPLACEMENT` (true, not bump, not both), driven by a Displacement node from a procedural shingle height map at real scale:
architectural laminated asphalt, strips 39 3/8 x 13 1/4 in, 5 5/8 in exposure, tab slots at a third of the strip, random stagger per course, starter
course at the eave, relief <= 6 mm, midlevel 0 (outward only), no displacement within 1 cm of a plane edge (a 1 cm ramp is built into the mesh),
Subdivision Surface modifier `SIMPLE` with adaptive subdivision (Blender 5.3 has no experimental feature set: it is a modifier option; dicing 1 px,
logged). The measured roof meshes stay in the .blend untouched; the displaced copy exists in memory for the render and the originals are hidden
from rendering only. `displacement_check.py` renders the N/E/S/W and contour elevations at the check resolution (80 px/m) with and without
displacement: top silhouette difference <= 1 px (rehearsed here: 1 px on every view). **Not modelled** (no positions / out of scope of this pass):
ridge and hip cap shingles, drip-edge geometry, closed-cut valley detail, pipe boots. The crops show the roof surface near an eave and a valley.

### Result slots (one `media_upload {files: [...]}`; zips are signed `application/octet-stream`)

| key in put.json | content | size |
|---|---|---|
| `checks.zip` | J2 PNG/EXR/JSON of the main models, stills (JPEG), crops, manifests, settings checks, g6/facets/spec, status, logs | 30-80 MB |
| `media.zip` | Sioux Falls turntable MP4 | 10-25 MB |
| `office_checks.zip`, `office_media.zip` | same for the office bundle | 30-80 MB, 10-25 MB |
| `j4.zip` | 24 houses: `ortho.png`, `dsm_{mean,max,tin}.npz`, `truth.json`, `meta.json` | ~25 MB |
| `vh_a.zip` .. `vh_d.zip` | virtual homes, 3 seeds per slot, JPEG q93 + answer keys + cameras + scene.blend + COLMAP text + owner manifests | 200-400 MB each |

Seeds are capped at 3 per `vh_*` slot present in put.json. A missing slot = that zip is not uploaded (it stays under `/workspace/rl/out/<id>/results/`).

## 1. Before renting (no credits)
`media_upload {files: [checks.zip, media.zip, j4.zip, vh_a.zip, vh_b.zip, vh_c.zip, vh_d.zip]}` (plus `office_checks.zip`, `office_media.zip` only if the office is run later) (URLs last 24 h); the box does the PUTs.
`media_confirm` after the box has stopped.

## 2. Rent, then start at once (`gpu_rental_exec`, `timeout_s: 60`)
```bash
mkdir -p /workspace/rl/logs /workspace/rl/in && cd /workspace/rl &&
cat > put.json <<'EOF'
{"checks.zip": "<url>", "media.zip": "<url>", "j4.zip": "<url>", "vh_a.zip": "<url>", "vh_b.zip": "<url>", "vh_c.zip": "<url>", "vh_d.zip": "<url>"}
EOF
if [ -d code/.git ]; then git -C code fetch -q --depth 1 origin main && git -C code reset -q --hard FETCH_HEAD;
else git clone -q --depth 1 https://github.com/carson14dy/Blender-Suite code; fi && git -C code log --oneline -1 &&
curl -fsSL -o render_chain.sh 'https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/render_chain.sh' && echo 'c13ddd6733f1575f8f29aa252171f1cbcd50374e689721402d02c3b1cf6be453  render_chain.sh' | sha256sum -c - &&
BUNDLE_URL='https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/rj-e72a46.zip' BUNDLE_SHA256=5d566d340fb2082332fbfb00eccbeb2476e3d4f60a54e5eedc64f7fa541a4ef6 PUT_JSON=/workspace/rl/put.json \
  nohup bash render_chain.sh rj-e72a46 > logs/rj-e72a46.log 2>&1 < /dev/null &
sleep 8; tail -5 /workspace/rl/logs/rj-e72a46.status
```
Optional env before `nohup`: `SKIP_J3=1`, `SKIP_J4=1`, `J3_SAMPLES`,
`J3_MAX_S`, `TOTAL_CAP_S`, `J4_BUDGET_S`, `RTX6000_HEAVY=1` (2048 samples), `OWNER_DISPLACEMENT=0` (off). Never set `RTX6000_ALLOW_CPU`, `SKIP_SMOKE` or `SKIP_ENV` on the box. The job refuses a second copy of itself for the same id.

### Office later (own short run, same box, after the main DONE and its results are uploaded)
The main chain ends `office: pending`. The office model is its own zip, **rj-8f1258** (measure lane's roof rj-9555a9 @ 7b4be4e + the house-body lane's final body 1ed1daa, walls
replaced, plus a `kit/` overlay of four fixed scripts that the runner copies over the cached kit). It needs the runner **render_chain_v31.sh** (a new file; the v3
runner above is untouched, so its pinned sha still verifies). Not for a fresh box: needs the main run's cached venv, code and bundle. Slots: new presigned PUTs
for `office_checks.zip` and `office_media.zip` only.
```bash
cd /workspace/rl && cat > put_office.json <<'EOF2'
{"office_checks.zip": "<url>", "office_media.zip": "<url>"}
EOF2
curl -fsSL -o render_chain_v31.sh 'https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/render_chain_v31.sh' && echo '9f8869edb7f2c3d8be7b4a0d5e3e8127b83110cfe218e13242f0d4724c2e869b  render_chain_v31.sh' | sha256sum -c - &&
OFFICE_ONLY=1 PUT_JSON=/workspace/rl/put_office.json \
BUNDLE_URL='https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/rj-e72a46.zip' BUNDLE_SHA256=5d566d340fb2082332fbfb00eccbeb2476e3d4f60a54e5eedc64f7fa541a4ef6 \
OFFICE_BUNDLE_URL='https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/rj-8f1258.zip' OFFICE_BUNDLE_SHA256=faf817ce63bb059e472e461a7c2c8e472e689e962e2977fb3699757be1489317 \
  nohup bash render_chain_v31.sh rj-8f1258 > logs/rj-8f1258.log 2>&1 < /dev/null &
sleep 8; tail -5 /workspace/rl/logs/rj-8f1258.status
```
Poll the same way with id `rj-8f1258` (status file `logs/rj-8f1258.status`, markers in `out/rj-8f1258/`). Expect 3 stills at 4K/1024 (about 5 min if a still is
60-90 s), the deterministic J2 passes (4 min) and the displacement check; the turntable is skipped by the same policy (`tt_skipped`, with the estimate). No GPU
smoke and no environment build on this run (about 12-15 min, about 25 credits). Stop the box when DONE.marker or FAIL.marker appears. If an upload fails: new slots plus
`UPLOAD_ONLY=1` re-sends the zips already built.

## 3. Poll every <= 50 s (each exec blocks at most ~42 s)
```bash
cd /workspace/rl; f=logs/rj-e72a46.status; s=$(stat -c %s $f 2>/dev/null || echo 0);
timeout 40 bash -c "while [ \"\$(stat -c %s $f 2>/dev/null || echo 0)\" = $s ]; do sleep 2; done";
date -u +now=%FT%TZ; tail -3 $f; ls out/rj-e72a46/*.marker 2>/dev/null; head -8 out/rj-e72a46/FAIL.marker 2>/dev/null
```
`gpu_rental_exec {session_id, timeout_s: 55, command: <above>}`. A `progress N files K KB` line appears at least every 30 s while the output grows
(silence = stall). Stop at once on: `DONE.marker`; `FAIL.marker` (`stage=`, `reason=`; a best-effort `checks.zip` was still PUT); the newest status line older than 6 min;
75 min since the start exec. Stage names: `bundle`, `gpu_smoke`, `env`, `j1_m1`, `crops_m1`, `j2_m1`/`m2`/`m3`, `j12`, `j3`, `seed_<n>`, `j4`, `j4_<first>`, `office`, `j1_o1`, `crops_o1`, `j2_o1`, `results`.
Shown in the status but NOT a stop: `tt_skipped ...` (turntable policy, expected), `SETTINGS CHECK FAILED` (a render did not read back as the rtx6000/1 profile: tell me, those images are not beauty renders),
`DISPLACEMENT SILHOUETTE CHECK FAILED`, a failed seed, J4 chunk or J2 model (recorded, the chain goes on). Only a failed `gpu_smoke`, no OptiX GPU, a bad bundle or script pin, or every
check pass failing is FAIL.

## 4. Stop first, then everything else
`gpu_rental_stop {session_id}` first; verify `gpu_rental` shows `ended` and `gpu_my {scope: "live"}` lists none. Then `media_confirm` the slots,
download `checks.zip` / `office_checks.zip` (small: put them unzipped on `claude/gpu-results`), keep the large `vh_*.zip` and `j4.zip` where the accuracy and precision lanes can read them.
