# GPU job v2: render + check the measured models, owner settings, one chained job, one box

Rules that do not bend are in Blender-Suite `CLAUDE.md` ("Rented GPUs and paid services"): 98 credits/h approved,
`max_credits_per_hour: 98`, `auto_pause_minutes: 10`, poll every <= 50 s, stop the box first on DONE / FAIL / stall / over time.
The box clones only the public Blender-Suite repo (anonymous https, no token, as in the two earlier jobs); every script of ours
rides in the bundle. The runner checks the sha256 of the Blender-Suite scripts it runs unmodified (commit `ac02c0b`) and fails
at once if they differ.

| What | Id / file | sha256 |
|---|---|---|
| runner | `bundles/render_chain.sh` | `cda554d0a53daf02db30fe122fe319fc284d92d204b3df712123fc5f863368da` |
| main bundle (kit, Sioux Falls, 2 studio-model check variants, J4 scripts) | `bundles/rj-ca1da6.zip` | `75ae0a334e9ef6e3b73ac20e2b22524dfc9b017615b2df672a21fae96fd822cf` |
| office bundle (**INTERIM**: measure lane `rj-3d1c6f` @ 8721c33, wrapped with the J2 inputs) | `bundles/rj-59f2ad.zip` | `ada7d19a01af783391ef6665282c0c109d494b16ea63344c31886842ec582863` |

Raw URLs: `https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/<file>`. The office bundle is its own zip so it can be swapped at launch (or run afterwards, see "Office later");
for the final office model send me its bundle id and I rebuild the office zip in about 10 minutes (`prep_office_bundle.py`).

## What runs, in this order

| Stage | What | Box minutes (estimate, not measured on GPU) |
|---|---|---|
| bundle + pins | download, sha256, SHA256SUMS, Blender-Suite script pins | 0.5 |
| J1 Sioux Falls beauty | `gpu_job.sh` (SKIP_SPLAT=1) with `RENDER_DEMO=render_demo_owner.py`: stills 3840x2160 + 240-frame 1080p turntable, **owner settings**, **true-displacement shingle roof**; env stage (apt, uv, bpy 5.3) runs here first | env 1-1.5; stills 3 x 10-20 s; turntable 4-8; encode 0.2 = 6-10 |
| close-ups | eave and valley crops 1600x900 (`detail_crops.py`, same settings) | 0.5 |
| J2 check passes: Sioux Falls, 2 studio-model variants | `check_passes.py`, undisplaced, flat colours, no denoiser; displacement silhouette check for the beauty model | 3 x ~1 + 1 = 4 |
| J3 virtual homes | `make_house_owner.py` (128 samples, threshold 0.1, GPU only, 1440 px, all rigs) + `export_colmap.py`; budget = what is left of the 75 min after the reserved J4, office and results time (about 30-38 min), 2 seeds side by side; no new seed when the next would not fit | ~30-38 (about 6-10 seeds; see below) |
| J4 synthetic sensors | Worker P's `j4_synthetic_sensor.py` (unmodified, sha256 recorded): 24 houses, 2048 px Cycles 128 samples, DSM mean/max/TIN, in chunks of 4, 2 at a time, budget 10 min | 5-8 |
| office bundle, last | J1 beauty (same settings, displaced roof) + crops + J2 + displacement check | 9-14 |
| results | zips + PUT | 3-5 |
| whole job | cap 75 min: `TOTAL_CAP_S=4500` | ~65-75 |

J3 seeds: the 45-min budget at 64 samples would be 8-12 seeds; at the owner's 128 samples with threshold 0.1 and the time that J1, J4
and the office stage need, expect **6-10 seeds**. If you want 12 or more, add `J3_MAX_S=2700 TOTAL_CAP_S=5400` (90 min total) or split
the work across two execs in the same rental (first exec `SKIP_J3=1 SKIP_J4=1`, second `OFFICE_ONLY=0 SKIP_J1=1 SKIP_J2=1` with its own id).
J3 samples: `J3_SAMPLES` default 128 (owner list); say if you prefer 64 to get more seeds.

### Owner's mandatory render settings (J1, the turntable, the crops, J3)
Cycles; render samples 128; adaptive sampling on, noise threshold 0.1; viewport preview 128 samples with preview denoising; **GPU only**
(OptiX, CUDA fallback; CPU devices `use=False`; the device list is printed; the stage FAILS with no GPU device, never falls back).
Every value is read back from the scene at render time and written per image to `owner_manifest_*.json` (with the GPU memory peak per image,
the dicing, the time); `owner_check.py` asserts them and its result is in the status line (`settings check PASS`). Final-render denoising is not on the
owner's list and stays as `render_demo.py` sets it (on, the manifest names the denoiser). **J2 check passes are measurement checks**
(flat emission, 1 sample, no denoiser, exact colours): the owner list does not apply to them, and they always run on the UNDISPLACED mesh.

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
`media_upload {files: [checks.zip, media.zip, office_checks.zip, office_media.zip, j4.zip, vh_a.zip, vh_b.zip, vh_c.zip, vh_d.zip]}` (URLs last 24 h); the box does the PUTs.
`media_confirm` after the box has stopped.

## 2. Rent, then start at once (`gpu_rental_exec`, `timeout_s: 60`)
```bash
mkdir -p /workspace/rl/logs /workspace/rl/in && cd /workspace/rl &&
cat > put.json <<'EOF'
{"checks.zip": "<url>", "media.zip": "<url>", "office_checks.zip": "<url>", "office_media.zip": "<url>", "j4.zip": "<url>", "vh_a.zip": "<url>", "vh_b.zip": "<url>", "vh_c.zip": "<url>", "vh_d.zip": "<url>"}
EOF
if [ -d code/.git ]; then git -C code fetch -q --depth 1 origin main && git -C code reset -q --hard FETCH_HEAD;
else git clone -q --depth 1 https://github.com/carson14dy/Blender-Suite code; fi && git -C code log --oneline -1 &&
curl -fsSL -o render_chain.sh 'https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/render_chain.sh' && echo 'cda554d0a53daf02db30fe122fe319fc284d92d204b3df712123fc5f863368da  render_chain.sh' | sha256sum -c - &&
BUNDLE_URL='https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/rj-ca1da6.zip' BUNDLE_SHA256=75ae0a334e9ef6e3b73ac20e2b22524dfc9b017615b2df672a21fae96fd822cf \
OFFICE_BUNDLE_URL='https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/rj-59f2ad.zip' OFFICE_BUNDLE_SHA256=ada7d19a01af783391ef6665282c0c109d494b16ea63344c31886842ec582863 PUT_JSON=/workspace/rl/put.json \
  nohup bash render_chain.sh rj-ca1da6 > logs/rj-ca1da6.log 2>&1 < /dev/null &
sleep 8; tail -5 /workspace/rl/logs/rj-ca1da6.status
```
For the final office bundle replace the two `OFFICE_BUNDLE_*` values. Optional env before `nohup`: `SKIP_J3=1`, `SKIP_J4=1`, `J3_SAMPLES=64`,
`J3_MAX_S`, `TOTAL_CAP_S`, `J4_BUDGET_S`, `OWNER_DISPLACEMENT=0` (off), `TT_SIZE=1280x720`. The job refuses a second copy of itself for the same id.

### Office later (the final office bundle arrives after the rental started)
Leave `OFFICE_BUNDLE_URL` out of the start exec (the chain then ends `office: pending`, DONE, results uploaded). While the box is still up: new
slots for `office_checks.zip` and `office_media.zip` only, and the same start exec with `OFFICE_ONLY=1` plus the two office variables: it skips everything
else, reuses the cached venv and code (about 10-14 min) and writes its own DONE.marker. If an upload fails, DONE.marker says `uploads_failed=...`; make
new slots and add `UPLOAD_ONLY=1` (re-sends the zips already built, no rendering).

## 3. Poll every <= 50 s (each exec blocks at most ~42 s)
```bash
cd /workspace/rl; f=logs/rj-ca1da6.status; s=$(stat -c %s $f 2>/dev/null || echo 0);
timeout 40 bash -c "while [ \"\$(stat -c %s $f 2>/dev/null || echo 0)\" = $s ]; do sleep 2; done";
date -u +now=%FT%TZ; tail -3 $f; ls out/rj-ca1da6/*.marker 2>/dev/null; head -8 out/rj-ca1da6/FAIL.marker 2>/dev/null
```
`gpu_rental_exec {session_id, timeout_s: 55, command: <above>}`. A `progress N files K KB` line appears at least every 30 s while the output grows
(silence = stall). Stop at once on: `DONE.marker`; `FAIL.marker` (`stage=`, `reason=`; a best-effort `checks.zip` was still PUT); the newest status line older than 6 min;
75 min since the start exec. Stage names: `bundle`, `j1_m1`, `crops_m1`, `j2_m1`/`m2`/`m3`, `j12`, `j3`, `seed_<n>`, `j4`, `j4_<first>`, `office`, `j1_o1`, `crops_o1`, `j2_o1`, `results`.
Shown in the status but NOT a stop: `SETTINGS CHECK FAILED` (a render ran without the owner's settings: tell me, those images are not beauty renders),
`DISPLACEMENT SILHOUETTE CHECK FAILED`, a failed seed, J4 chunk or J2 model (recorded, the chain goes on). Only a missing GPU, a bad bundle or script pin, or every
check pass failing is FAIL.

## 4. Stop first, then everything else
`gpu_rental_stop {session_id}` first; verify `gpu_rental` shows `ended` and `gpu_my {scope: "live"}` lists none. Then `media_confirm` the slots,
download `checks.zip` / `office_checks.zip` (small: put them unzipped on `claude/gpu-results`), keep the large `vh_*.zip` and `j4.zip` where the accuracy and precision lanes can read them.
