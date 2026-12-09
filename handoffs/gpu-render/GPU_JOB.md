# GPU job: render + check the measured models (one chained job, one box)

Everything here is ready and rehearsed (full-chain `DRY_RUN=1`, and a real CPU smoke of J1 + J2 + J3 that ended in
`DONE.marker`). The box bills from the moment it is ready, so the first `gpu_rental_exec` below starts the job at once.
Rules that do not bend are in Blender-Suite `CLAUDE.md` ("Rented GPUs and paid services"): 98 credits/h approved,
`max_credits_per_hour: 98`, `auto_pause_minutes: 10`, poll every <= 50 s, stop the box first on DONE / FAIL / stall / over time.

Chain id (neutral): `rj-d05df0`. Bundle: `https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/rj-d05df0.zip` (sha256 `6910433c35ea3b812d7c88a40fa02da4733c60d6e3ec6ddd0d91fb175e9c94f7`).
Runner: `https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/render_chain.sh` (sha256 `345807c0831a928290acb1bc7f4f183129d05fed2472e5ad81fe91dbf4d47a89`), a wrapper around Blender-Suite `scripts/gpu/gpu_job.sh`.

## What runs

| Stage | What | Box minutes (expected) |
|---|---|---|
| env | gpu_job.sh's own environment stage: apt libs, uv, `bpy==5.3.0` venv, `nvidia-smi` (a missing GPU fails here) | 1-1.5 (first stage of the first J1) |
| J1 beauty, 2 models | `gpu_job.sh` per model, `SKIP_SPLAT=1`: hero_street (eye 1.7 m), aerial_34, top_down ortho north-up at 3840x2160 (denoised, "rendered from the measured model"), 240-frame 1080p turntable, constant neutral sun, flat grade plane, no vegetation or props added | about 3.3 each (stills 15 s, turntable 150 s, encode 10 s): 7 |
| J2 check passes, 3 models | `check_passes.py` (Cycles OptiX/CUDA, 1 sample, filter 0.01, **no denoiser**, flat emission colours, 8-bit sRGB PNG): per-face ID top-down at the aerial's GSD and extent, 1-px edge pass by kind (all + visible), ortho elevations N/E/S/W and along every roof contour direction, the studio default camera (canvas size and 1280x800), Z EXR for the top-down and elevations | about 1 each: 3 |
| J1 + J2 total | budget 25 min (`J12_BUDGET_S=1500`; a model not started in time is skipped and listed) | 10-12 |
| J3 virtual homes | Blender-Suite `virtual-homes/scripts/make_house.py --seed N --long-side 1440 --samples 64 --device gpu` (all rigs: ground 40, roof 60, drone 60 images) + `export_colmap.py`, seeds 1-12, two seeds side by side, **no new seed starts when the next would not fit 45 min** (`J3_BUDGET_S=2700`) | 45 at most; ~5-11 min per seed on the measured box speed, so 8-12 seeds |
| results | zip + PUT | 3-5 |
| whole job | cap 75 min | about 60-65 |

Models (neutral names): `m1`, `m2`, `m3`. J1 runs for m1, m2 only (m3 failed gate G6, so no beauty renders of it); J2 runs for all three.
The id-to-house mapping is in this repo's untracked scratch notes only.

The GPU is used by Cycles with the device set explicitly (OptiX, else CUDA); the log says so: `check_passes: device GPU OPTIX: ...`
in each `j2_*` line of the status file, `render_demo` writes `device` in `render_timings.json`, `make_house.py` prints
`render device: ...` (and stops with an error rather than render on CPU).

## Result slots (one `media_upload {files: [...]}` call; zips are signed for `application/octet-stream`)

| key in put.json | file | content | size |
|---|---|---|---|
| `checks.zip` | `checks.zip` | everything the local compare scripts need: J2 PNG/EXR/JSON, stills JPEG, g6/facets/spec json, status, logs | 20-60 MB |
| `media.zip` | `media.zip` | the two 1080p turntable MP4s | 20-40 MB |
| `vh_a.zip` | `vh_a.zip` | virtual homes seeds 1-3: answer keys, cameras, house.json, scene.blend, COLMAP text, images as JPEG q93 | 200-400 MB |
| `vh_b.zip`, `vh_c.zip`, `vh_d.zip` | same | seeds 4-6, 7-9, 10-12 | same |

Seeds are capped at 3 per `vh_*` slot present in put.json, so no seed is rendered that has nowhere to go. Missing slot = that zip
is not uploaded (it stays in `/workspace/rl/out/<id>/results/`). If an upload fails, DONE.marker says `uploads_failed=...`; make new
slots and run the exec in "Re-send" below (about 1-2 min) before stopping the box if the results matter more than the minutes.

## 1. Before renting (no credits)

- Uploads: `media_upload {files: [{filename: "checks.zip"}, {filename: "media.zip"}, {filename: "vh_a.zip"}, {filename: "vh_b.zip"}, {filename: "vh_c.zip"}, {filename: "vh_d.zip"}]}`, run the returned curl PUT commands only after the box
  is up (the URLs last 24 h), `media_confirm` after the box has stopped. Keep each `upload_url`.
- Nothing else is uploaded: the bundle comes from the raw GitHub URL above (checked by the scan: no address, place name, coordinates or records).

## 2. Rent, then start at once (`gpu_rental_exec`, `timeout_s: 60`)

```bash
mkdir -p /workspace/rl/logs /workspace/rl/in && cd /workspace/rl &&
cat > put.json <<'EOF'
{"checks.zip": "<url>", "media.zip": "<url>", "vh_a.zip": "<url>", "vh_b.zip": "<url>", "vh_c.zip": "<url>", "vh_d.zip": "<url>"}
EOF
if [ -d code/.git ]; then git -C code fetch -q --depth 1 origin main && git -C code reset -q --hard FETCH_HEAD;
else git clone -q --depth 1 https://github.com/carson14dy/Blender-Suite code; fi && git -C code log --oneline -1 &&
curl -fsSL -o render_chain.sh 'https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/render_chain.sh' && echo '345807c0831a928290acb1bc7f4f183129d05fed2472e5ad81fe91dbf4d47a89  render_chain.sh' | sha256sum -c - &&
BUNDLE_URL='https://raw.githubusercontent.com/carson14dy/blender-skills/claude/gpu-render/handoffs/gpu-render/bundles/rj-d05df0.zip' BUNDLE_SHA256=6910433c35ea3b812d7c88a40fa02da4733c60d6e3ec6ddd0d91fb175e9c94f7 PUT_JSON=/workspace/rl/put.json \
  nohup bash render_chain.sh rj-d05df0 > logs/rj-d05df0.log 2>&1 < /dev/null &
sleep 8; tail -5 /workspace/rl/logs/rj-d05df0.status
```

Optional env before `nohup` (defaults are the approved plan): `SKIP_J3=1` (no virtual homes: the whole job is then about 15-20 min),
`J3_BUDGET_S=2700`, `J3_PAR=2`, `J12_BUDGET_S=1500`, `SEEDS="1 2 ... 12"`, `TT_SIZE=1280x720`. The job refuses a second copy of
itself for the same id, so repeating this exec after an MCP timeout is safe.

## 3. Poll every <= 50 s (each exec blocks at most ~42 s)

```bash
cd /workspace/rl; f=logs/rj-d05df0.status; s=$(stat -c %s $f 2>/dev/null || echo 0);
timeout 40 bash -c "while [ \"\$(stat -c %s $f 2>/dev/null || echo 0)\" = $s ]; do sleep 2; done";
date -u +now=%FT%TZ; tail -3 $f; ls out/rj-d05df0/*.marker 2>/dev/null; head -8 out/rj-d05df0/FAIL.marker 2>/dev/null
```

`gpu_rental_exec {session_id, timeout_s: 55, command: <above>}`. Status lines look like
`2026-12-09T19:05:17Z +42s seed_2 ok 8s (...)`; while a stage runs a `progress N files K KB` line appears at least every 30 s,
and only while the output grows, so silence means a stall.

Stop conditions (go to "Stop" at once):

| Seen | Meaning |
|---|---|
| `DONE.marker` | finished; DONE.marker lists `j1_failed`, `j2_failed`, `seeds_ok`, `seeds_failed`, `uploads` |
| `FAIL.marker` | `stage=` and `reason=` (log tail inside); a best-effort `checks.zip` was still built and PUT |
| the newest status line older than 6 min (`now=` minus its timestamp) | stalled |
| 75 min since the start exec | over time |

Stage names in the status file: `bundle`, `j1_m1`, `j2_m1`, `j1_m2`, `j2_m2`, `j2_m3`, `j12` (summary), `j3`, `seed_<n>`, `results`.
A stage that fails inside J1/J2/J3 for one model or seed is recorded and the chain goes on (so one bad seed does not waste the
box); only a missing GPU, a bad bundle, or every check pass failing is FAIL.

## 4. Stop first, then everything else

`gpu_rental_stop {session_id}` is the first call after DONE, FAIL or a stop condition; verify `gpu_rental` shows `ended` and
`gpu_my {scope: "live"}` lists none. Then `media_confirm` the slot ids, download `checks.zip` (and the vh zips if wanted) into
the container, and hand them over: put `checks.zip` unzipped on a branch `claude/gpu-results` (it is small), and keep the large
`vh_*.zip` files wherever the accuracy lane can read them (they are not meant for git).

### Re-send (only if DONE says `uploads_failed`, box still up)

New slots, then the launcher exec with `UPLOAD_ONLY=1` added before `nohup` (no rendering; re-sends `/workspace/rl/out/<id>/results/*.zip`).
