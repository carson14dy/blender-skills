# GPU job v4.2: office model rj-89af1d, one self-contained run on a FRESH box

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
| runner | `handoffs/gpu-render/bundles/render_chain_office_v4.sh` | `6ebfc22b055e4903971fb4b79ed7924ea443c482fbe25e5dd794503d66b554a1` |
| bundle | `handoffs/gpu-render/bundles/rj-89af1d.zip` | `b7b9153dec17bee3d3e9906143509b0cf76a6a60f17dd82d0d70b4bdb7c55533` |

Raw URL base (commit `639dbdef105b8d793c111e2a0b0ce18b044e3355`): `https://raw.githubusercontent.com/carson14dy/blender-skills/639dbdef105b8d793c111e2a0b0ce18b044e3355/handoffs/gpu-render/bundles/`

## What runs, in order, and box minutes

The estimate uses the office's own measured times from the rented v4.1 run (rj-ab9b88, the same scene and kit apart from the trim fixes): **7.78 s per 4K still, 8.02 s per turntable frame**, 41.2 min and 67.24 credits in total.

| Stage | What | Minutes |
|---|---|---|
| bundle | download, sha256, SHA256SUMS, Blender-Suite pins | 0.5 |
| `gpu_smoke` | Blender 5.3.0 CLI + `test_rtx6000/run_tests.py --gpu`. Any FAIL writes FAIL.marker and nothing else runs. | 3-5 |
| `env` | uv venv + bpy==5.3.0, numpy, pillow, shapely, scipy | 1-2 |
| `trim_gate` | CPU, before any beauty render: caps, fascia and gutters on their roof edges; no floating ends; water table <= 3 steps per wall. A FAIL stops the job (FAIL.marker), so no render is paid for. | < 0.5 |
| `j1_o1` | 3 stills, 3840x2160, 1024 spp, labelled; settings check | 1-1.5 |
| `crops_o1` | eave + valley close-ups, same profile, labelled; settings check | 1 |
| `j2_o1` | J2 flat-ID passes + the displacement silhouette check (columns > 1 px listed) | 1-2 |
| `tt_o1` | 240 frames, 3840x2160, 1024 spp (`TT_FORCE=1`); settings check on every frame | 32 (240 x 8.02 s, measured) |
| `encode` | `turntable_2160p.mp4` (crf 18) + `turntable_1080p.mp4` (lanczos, crf 18); frame counts checked | 3-4 |
| `results` | `office_checks.zip` (~250 MB) + `office_media.zip` (~100-200 MB), PUT | 3-5 |

**Total: about 42 min, about 69 credits** (v4.1 measured 41.2 min / 67.24 credits; v4.2 adds the trim gate, under 0.5 min). Range 40-48 min, 65-78 credits.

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
curl -fsSL -o render_chain_office_v4.sh 'https://raw.githubusercontent.com/carson14dy/blender-skills/639dbdef105b8d793c111e2a0b0ce18b044e3355/handoffs/gpu-render/bundles/render_chain_office_v4.sh' && echo '6ebfc22b055e4903971fb4b79ed7924ea443c482fbe25e5dd794503d66b554a1  render_chain_office_v4.sh' | sha256sum -c - &&
TT_FORCE=1 PUT_JSON=/workspace/rl/put.json \
BUNDLE_URL='https://raw.githubusercontent.com/carson14dy/blender-skills/639dbdef105b8d793c111e2a0b0ce18b044e3355/handoffs/gpu-render/bundles/rj-89af1d.zip' BUNDLE_SHA256=b7b9153dec17bee3d3e9906143509b0cf76a6a60f17dd82d0d70b4bdb7c55533 \
  nohup bash render_chain_office_v4.sh rj-89af1d > logs/rj-89af1d.log 2>&1 < /dev/null &
sleep 8; tail -5 /workspace/rl/logs/rj-89af1d.status
```
- Never set `RTX6000_ALLOW_CPU`, `SMOKE_CPU`, `SKIP_SMOKE`, `SKIP_ENV`, `RENDER_ARGS` or `TT_FRAMES_LIMIT` on the box; they are rehearsal switches.
- Optional: `RTX6000_HEAVY=1` (2048 spp; it roughly doubles the turntable and would likely be cut by the cap).

## 3. Poll every <= 50 s (each exec blocks at most ~42 s)
```bash
cd /workspace/rl; f=logs/rj-89af1d.status; s=$(stat -c %s $f 2>/dev/null || echo 0);
timeout 40 bash -c "while [ \"\$(stat -c %s $f 2>/dev/null || echo 0)\" = $s ]; do sleep 2; done";
date -u +now=%FT%TZ; tail -3 $f; ls out/rj-89af1d/*.marker 2>/dev/null; head -8 out/rj-89af1d/FAIL.marker 2>/dev/null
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
