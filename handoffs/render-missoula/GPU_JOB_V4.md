# GPU job v4.1: office model rj-ab9b88, one self-contained run on a FRESH box

The rules that do not bend are in Blender-Suite `CLAUDE.md` ("Rented GPUs and paid services"):
- 98 credits/h approved: `max_credits_per_hour: 98`, `auto_pause_minutes: 10`.
- Poll every <= 50 s.
- Stop the box first on DONE, FAIL, a stall or going over time.

What the box fetches:
- the public Blender-Suite, checked out at the pinned commit ac02c0b;
- one runner and one bundle, by commit-sha raw URL (neutral path, neutral id);
- the Blender 5.3.0 CLI (its sha256 is checked);
- bpy==5.3.0.

No photo and no address goes to the box.

| What | File | sha256 |
|---|---|---|
| runner | `handoffs/gpu-render/bundles/render_chain_office_v4.sh` | `979fe0b41b8e630006702aac19afa466fa837a4e3434a7ee91bd28e24c65f480` |
| bundle | `handoffs/gpu-render/bundles/rj-ab9b88.zip` | `12f0817d47515f301d1406ed3a63088e887ece9c53b5b594c94f35b5186179bb` |

Raw URL base (commit `27765c41e2f950676650a515ec6eb79e30298ac7`): `https://raw.githubusercontent.com/carson14dy/blender-skills/27765c41e2f950676650a515ec6eb79e30298ac7/handoffs/gpu-render/bundles/`

## What runs, in order, and box minutes

The estimate starts from the 5.72 s per 4K/1024 still measured on rj-e72a46. The office scene is a little heavier (house body, skirt), so it is taken as 5.7-8 s.

| Stage | What | Minutes |
|---|---|---|
| bundle | download, sha256, SHA256SUMS, Blender-Suite pins | 0.5 |
| `gpu_smoke` | Blender 5.3.0 CLI + `test_rtx6000/run_tests.py --gpu`. Any FAIL writes FAIL.marker and nothing else runs. | 3-5 |
| `env` | uv venv + bpy==5.3.0, numpy, pillow, shapely, scipy | 1-2 |
| `j1_o1` | 3 stills, 3840x2160, 1024 spp, labelled; settings check | 1-1.5 |
| `crops_o1` | eave + valley close-ups, same profile, labelled; settings check | 1 |
| `j2_o1` | J2 flat-ID passes + the displacement silhouette check (columns > 1 px listed) | 1-2 |
| `tt_o1` | 240 frames, 3840x2160, 1024 spp (`TT_FORCE=1`); settings check on every frame | 25-35 |
| `encode` | `turntable_2160p.mp4` (crf 18) + `turntable_1080p.mp4` (lanczos, crf 18); frame counts checked | 3-4 |
| `results` | `office_checks.zip` (~250 MB) + `office_media.zip` (~100-200 MB), PUT | 3-5 |

**Total: about 40-55 min. At 98 credits/h that is about 65-90 credits.** At exactly 5.72 s per frame it is about 41 min and 67 credits.

- **Hard cap:** `TOTAL_CAP_S=4500` (75 min, 122 credits). The turntable starts only if 240 x still_s x 1.1 fits in what is left after a 10 min reserve for encode and results. It is also stopped at that deadline.
- **Turntable disk:** the 16-bit 4K frames need about 19 GB free. This is checked, and if it fails the turntable is skipped with `tt_skipped` and the reason.

## 1. Before renting (no credits)
`media_upload {files: [office_checks.zip, office_media.zip]}`. The URLs last 24 h, and the box does the PUTs.

## 2. Rent, then start at once (`gpu_rental_exec`, `timeout_s: 60`)
```bash
mkdir -p /workspace/rl/logs /workspace/rl/in && cd /workspace/rl &&
cat > put.json <<'EOF'
{"office_checks.zip": "<url>", "office_media.zip": "<url>"}
EOF
if [ ! -d code/.git ]; then git clone -q https://github.com/carson14dy/Blender-Suite code; fi &&
git -C code fetch -q origin ac02c0b0daa8698e44712b9004dada4b8224325b && git -C code checkout -q ac02c0b0daa8698e44712b9004dada4b8224325b && git -C code log --oneline -1 &&
curl -fsSL -o render_chain_office_v4.sh 'https://raw.githubusercontent.com/carson14dy/blender-skills/27765c41e2f950676650a515ec6eb79e30298ac7/handoffs/gpu-render/bundles/render_chain_office_v4.sh' && echo '979fe0b41b8e630006702aac19afa466fa837a4e3434a7ee91bd28e24c65f480  render_chain_office_v4.sh' | sha256sum -c - &&
TT_FORCE=1 PUT_JSON=/workspace/rl/put.json \
BUNDLE_URL='https://raw.githubusercontent.com/carson14dy/blender-skills/27765c41e2f950676650a515ec6eb79e30298ac7/handoffs/gpu-render/bundles/rj-ab9b88.zip' BUNDLE_SHA256=12f0817d47515f301d1406ed3a63088e887ece9c53b5b594c94f35b5186179bb \
  nohup bash render_chain_office_v4.sh rj-ab9b88 > logs/rj-ab9b88.log 2>&1 < /dev/null &
sleep 8; tail -5 /workspace/rl/logs/rj-ab9b88.status
```
- Never set `RTX6000_ALLOW_CPU`, `SMOKE_CPU`, `SKIP_SMOKE`, `SKIP_ENV`, `RENDER_ARGS` or `TT_FRAMES_LIMIT` on the box; they are rehearsal switches.
- Optional: `RTX6000_HEAVY=1` (2048 spp; it roughly doubles the turntable and would likely be cut by the cap).

## 3. Poll every <= 50 s (each exec blocks at most ~42 s)
```bash
cd /workspace/rl; f=logs/rj-ab9b88.status; s=$(stat -c %s $f 2>/dev/null || echo 0);
timeout 40 bash -c "while [ \"\$(stat -c %s $f 2>/dev/null || echo 0)\" = $s ]; do sleep 2; done";
date -u +now=%FT%TZ; tail -3 $f; ls out/rj-ab9b88/*.marker 2>/dev/null; head -8 out/rj-ab9b88/FAIL.marker 2>/dev/null
```
**Stop at once on any of these:**
- `DONE.marker`;
- `FAIL.marker` (a best-effort `office_checks.zip` was still PUT);
- the newest status line older than 6 min (a `progress` line appears at least every 30 s while output grows);
- 75 min since the start exec.

**Shown in the status but NOT a stop:**
- `SETTINGS CHECK FAILED`: those images are not profile renders; tell the render lane.
- `DISPLACEMENT SILHOUETTE CHECK FAILED`
- `tt_skipped ...`
- a failed crop or J2, which is recorded and the job goes on.

**Only these are FAIL:**
- the smoke test;
- no OptiX GPU;
- a bad bundle or pin;
- the stills failing.

If an upload fails, make new slots and run with `UPLOAD_ONLY=1` (same command) to re-send the zips already built.

## 4. Stop first, then everything else
`gpu_rental_stop` → `gpu_rental` shows `ended` → `gpu_my {scope: "live"}` lists none → `media_confirm` → download both zips.

`office_checks.zip` holds:

| Path | What |
|---|---|
| `j1/o1/media/` | `{hero_street,aerial_34,top_down}.jpg` and `*_16bit.png` |
| `j1/o1/crops/` | `crop_{eave,valley}.{png,jpg}` |
| `j1/o1/` | `owner_manifest_*.json` (every image's settings read back, seconds, GPU memory) and `settings_check_*.json` |
| `j2/o1/` | the ID, edge and depth passes, and `displacement/displacement_check.json` (`columns_over_1px` per view) |
| top level | `status.txt`, `logs/` |

`office_media.zip` holds `j1/o1/media/turntable_2160p.mp4` and `turntable_1080p.mp4` (the studio copy).
