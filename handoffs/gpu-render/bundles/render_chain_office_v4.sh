#!/usr/bin/env bash
# Office model v4: ONE self-contained job on a FRESH rented GPU box (RTX PRO 6000, OptiX), the owner's rtx6000/1 profile.
# The bundle carries every script (kit/) and the model (models/o1); the box clones only the public Blender-Suite (main ac02c0b) and runs
# its render_demo.py + rigs_demo.py UNMODIFIED (sha256 pins in the bundle's chain.json). Nothing else is downloaded except the Blender
# 5.3.0 CLI (sha256 from download.blender.org) and bpy==5.3.0.
#
#   render_chain_office_v4.sh CHAIN_ID [--dry-run]
#
# Stages (status file logs/<ID>.status, one line per event + a progress line at least every 30 s while output grows):
#   bundle     download, sha256, SHA256SUMS, Blender-Suite pins
#   gpu_smoke  Blender 5.3.0 CLI + kit/test_rtx6000/run_tests.py --gpu (OptiX, no CPU device, 4K 16-bit RGBA): any FAIL = FAIL.marker
#   env        uv venv + bpy==5.3.0 numpy pillow shapely scipy
#   trim_gate  CPU: ridge caps, fascia, gutters on their roof edges, no floating ends, water table <= 3 steps per wall: FAIL stops the job
#   j1_o1      3 stills 3840x2160 / 1024 spp (hero_street, aerial_34, top_down), labelled; owner_check (render_rtx6000.verify per image)
#   crops_o1   eave + valley detail crops, same profile, labelled; owner_check
#   j2_o1      J2 flat-ID check passes (exempt from the profile: 1 sample, flat colours, undisplaced) + displacement silhouette check
#   tt_o1      240-frame turntable 3840x2160 / 1024 spp (TT_FORCE=1: rendered whenever it fits TOTAL_CAP_S); owner_check on every frame
#   encode     turntable_2160p.mp4 (x264 crf 18) + turntable_1080p.mp4 (lanczos downscale, crf 18) for the studio; frame counts checked
#   results    office_checks.zip (stills, crops, J2, manifests, logs) + office_media.zip (both MP4s), PUT to PUT_JSON slots
# out/<ID>/DONE.marker or FAIL.marker ends the job: stop the box.
#
# Env: BUNDLE_URL BUNDLE_SHA256 (required)  PUT_JSON {"office_checks.zip": url, "office_media.zip": url}  RL_ROOT (/workspace/rl)
#      CODE (RL_ROOT/code = Blender-Suite)  DEVICE (gpu)  TT_FORCE (0: old policy, J12_BUDGET_S; 1: render if it fits TOTAL_CAP_S)
#      TOTAL_CAP_S (4500 = 75 min, whole job)  RESERVE_S (600: encode + results)  RTX6000_HEAVY=1 (2048 spp)  UPLOAD_ONLY=1
#      Rehearsal only (never on the box): RTX6000_ALLOW_CPU=1 DEVICE=cpu SMOKE_CPU=1 SKIP_SMOKE=1 SKIP_ENV=1 VENV RENDER_ARGS
#      CROPS_REHEARSAL_SAMPLES CROPS_REHEARSAL_PCT TT_FRAMES_LIMIT
set -uo pipefail
ID=""; DRY="${DRY_RUN:-0}"
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    -h|--help) awk 'NR==1{next} /^#/{sub(/^# ?/,""); print; next} {exit}' "${BASH_SOURCE[0]}"; exit 0 ;;
    -*) echo "render_chain_office_v4: unknown option $1" >&2; exit 2 ;;
    *) [ -z "$ID" ] || { echo "one id only" >&2; exit 2; }; ID="$1" ;;
  esac
  shift
done
[[ "$ID" =~ ^rj-[0-9a-f]{6}$ ]] || { echo "render_chain_office_v4: id must look like rj-<6 hex>" >&2; exit 2; }

RL_ROOT="${RL_ROOT:-/workspace/rl}"; CODE="${CODE:-$RL_ROOT/code}"; DEVICE="${DEVICE:-gpu}"
IN="$RL_ROOT/in/$ID"; OUT="$RL_ROOT/out/$ID"; LOGS="$RL_ROOT/logs"; SLOG="$LOGS/$ID"; STATUS="$LOGS/$ID.status"
VENV="${VENV:-$RL_ROOT/venv}"; PY="$VENV/bin/python"; KIT="$IN/bundle/kit"; MD="$IN/bundle/models/o1"
RD_ORIG="$CODE/property-model-pipeline/scripts/blender/render_demo.py"
TOTAL_CAP_S="${TOTAL_CAP_S:-4500}"; RESERVE_S="${RESERVE_S:-600}"; TT_FORCE="${TT_FORCE:-0}"; J12_BUDGET_S="${J12_BUDGET_S:-1500}"
T0=$(date +%s); CURRENT=init; LOCKED=0; HB_PID=""; TT_STATE="not run"; NOTES=""
mkdir -p "$OUT" "$SLOG" "$IN" "$LOGS"
export PATH="$HOME/.local/bin:$PATH" RENDER_DEMO_ORIG="$RD_ORIG"
export UV_PYTHON_INSTALL_DIR="${UV_PYTHON_INSTALL_DIR:-$RL_ROOT/uv/python}" UV_CACHE_DIR="${UV_CACHE_DIR:-$RL_ROOT/uv/cache}"

status() { local line; line="$(date -u +%Y-%m-%dT%H:%M:%SZ) +$(( $(date +%s) - T0 ))s $1 $2"; echo "$line" >> "$STATUS"; echo "$line"; case "$1" in progress|job) ;; *) echo "$1" > "$OUT/.stage" 2>/dev/null ;; esac; }
kv() { printf '%s=%s\n' "$1" "$2"; }
redact() { local u="$1"; [[ "$u" == *\?* ]] && echo "${u%%\?*}?<signature>" || echo "$u"; }
plan() { echo "PLAN $1: $2" | tee -a "$OUT/plan.txt"; }
sig() { find "$OUT" "$RL_ROOT/work/$ID" -maxdepth 6 -type f -printf '%s\n' 2>/dev/null | awk '{n++; s+=$1} END {printf "%d files %d KB", n, s/1024}'; }
heartbeat() { local last=""; while sleep 30; do local s; s="$(sig)"; if [ "$s" != "$last" ]; then status "$(cat "$OUT/.stage" 2>/dev/null || echo "$CURRENT")" "progress $s"; last="$s"; fi; done; }
stop_hb() { [ -n "$HB_PID" ] && kill "$HB_PID" 2>/dev/null; HB_PID=""; }
elapsed() { echo $(( $(date +%s) - T0 )); }

fail() {
  local st="$1" why="$2"
  stop_hb
  { kv stage "$st"; kv reason "$why"; kv time "$(date -u +%FT%TZ)"; kv elapsed_s "$(elapsed)"; kv dry_run "$DRY"
    echo "--- last lines of logs/$ID/$st.log"; tail -n 20 "$SLOG/$st.log" 2>/dev/null | cut -c1-300; } > "$OUT/FAIL.marker.part"
  status "$st" "FAIL: $why"
  pkill -P $$ 2>/dev/null
  [ "$DRY" = 1 ] || { build_results >/dev/null 2>&1; upload_all >/dev/null 2>&1; }
  mv -f "$OUT/FAIL.marker.part" "$OUT/FAIL.marker"
  status job "FAIL.marker written; stop the box"
  exit 1
}
on_exit() {
  local rc=$?
  stop_hb
  if [ "$LOCKED" = 1 ]; then
    [ -f "$OUT/DONE.marker" ] || [ -f "$OUT/FAIL.marker" ] || { { kv stage "$CURRENT"; kv reason "exited unexpectedly (rc $rc)"; kv time "$(date -u +%FT%TZ)"; } > "$OUT/FAIL.marker"; status "$CURRENT" "FAIL: exited unexpectedly (rc $rc)"; }
    rm -rf "$OUT/.lock"
  fi
}
trap on_exit EXIT
trap 'pkill -P $$ 2>/dev/null; fail "$CURRENT" "stopped by signal TERM"' TERM
trap 'pkill -P $$ 2>/dev/null; fail "$CURRENT" "stopped by signal INT"' INT

if ! mkdir "$OUT/.lock" 2>/dev/null; then
  owner="$(cat "$OUT/.lock/owner" 2>/dev/null)"
  if [ "${owner%% *}" = "$(cat /proc/sys/kernel/random/boot_id 2>/dev/null || hostname)" ] && kill -0 "${owner##* }" 2>/dev/null; then
    echo "render_chain_office_v4: $ID already running (pid ${owner##* }); not starting a second copy"; exit 0
  fi
  rm -rf "$OUT/.lock"; mkdir "$OUT/.lock" || exit 1
fi
LOCKED=1
echo "$(cat /proc/sys/kernel/random/boot_id 2>/dev/null || hostname) $$" > "$OUT/.lock/owner"
HIST="$OUT/history/$(date -u +%Y%m%dT%H%M%SZ)"
for m in DONE.marker FAIL.marker plan.txt; do [ -e "$OUT/$m" ] && { mkdir -p "$HIST"; mv -f "$OUT/$m" "$HIST/"; }; done
[ "${UPLOAD_ONLY:-0}" = 1 ] || { [ -e "$OUT/results" ] && { mkdir -p "$HIST"; mv -f "$OUT/results" "$HIST/"; }; }
status job "start id=$ID v4 dry_run=$DRY device=$DEVICE tt_force=$TT_FORCE cap=${TOTAL_CAP_S}s pid=$$"

# ------------------------------------------------------------------------------ helpers
put_url() { python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1])).get(sys.argv[2],""))' "${PUT_JSON:-/dev/null}" "$1" 2>/dev/null; }
put_file() {   # never fails the job
  local name="$1" file="$2" url code; url="$(put_url "$name")"
  if [ -z "$url" ]; then printf '%s\tskipped\tno-slot\n' "$name" >> "$OUT/uploads.tsv"; return 0; fi
  if [ "$DRY" = 1 ]; then plan upload "curl -X PUT -T $file $(redact "$url")"; printf '%s\tdry\t-\n' "$name" >> "$OUT/uploads.tsv"; return 0; fi
  [ -s "$file" ] || { printf '%s\tfailed\tno-file\n' "$name" >> "$OUT/uploads.tsv"; return 0; }
  local hdr=(-H "Content-Type: application/octet-stream") h
  if [ -n "${PUT_HEADERS:-}" ]; then IFS='|' read -r -a extra <<< "$PUT_HEADERS"; for h in "${extra[@]}"; do [ -n "$h" ] && hdr+=(-H "$h"); done; fi
  code="$(curl -sS -o "$SLOG/put_$name.out" -w '%{http_code}' --retry 3 --retry-delay 5 --retry-all-errors --connect-timeout 20 --max-time 1800 -X PUT -T "$file" "${hdr[@]}" "$url" 2>"$SLOG/put_$name.err")"
  if [[ "$code" =~ ^2[0-9][0-9]$ ]]; then printf '%s\tok\t%s\n' "$name" "$code" >> "$OUT/uploads.tsv"; else printf '%s\tfailed\t%s\n' "$name" "${code:-none}" >> "$OUT/uploads.tsv"; fi
}
build_results() {
  mkdir -p "$OUT/results"
  python3 -I - "$OUT" "$LOGS" "$ID" <<'PY'
import glob, os, sys, zipfile
out, logs, cid = sys.argv[1:4]
res = os.path.join(out, "results")
def zopen(n): return zipfile.ZipFile(os.path.join(res, n + ".part"), "w", zipfile.ZIP_DEFLATED, compresslevel=6)
def fin(n): os.replace(os.path.join(res, n + ".part"), os.path.join(res, n))
z = zopen("office_checks.zip")
for sub in ("j1", "j2", "models", "smoke"):
    for root, _, files in os.walk(os.path.join(out, sub)):
        for f in files:
            if f.endswith(".mp4"): continue
            p = os.path.join(root, f)
            z.write(p, os.path.relpath(p, out), compress_type=zipfile.ZIP_STORED if f.endswith((".png", ".jpg", ".exr")) else zipfile.ZIP_DEFLATED)
for name in ("timings.json", "uploads.tsv", "plan.txt", "chain_summary.json", "box.txt", "pins.json"):
    p = os.path.join(out, name)
    if os.path.isfile(p): z.write(p, name)
st = os.path.join(logs, cid + ".status")
if os.path.isfile(st): z.write(st, "status.txt")
for p in sorted(glob.glob(os.path.join(logs, cid, "*.log"))):
    lines = open(p, errors="replace").read().splitlines()[-300:]
    z.writestr("logs/" + os.path.basename(p), "\n".join(lines) + "\n")
z.close(); fin("office_checks.zip")
z = zopen("office_media.zip")
for p in sorted(glob.glob(os.path.join(out, "j1", "o1", "media", "*.mp4"))):
    z.write(p, os.path.relpath(p, out), compress_type=zipfile.ZIP_STORED)
z.close(); fin("office_media.zip")
PY
}
upload_all() { : > "$OUT/uploads.tsv"; local f; for f in "$OUT"/results/*.zip; do [ -e "$f" ] && put_file "$(basename "$f")" "$f"; done; }
check_manifest() {   # check_manifest MANIFEST OUTJSON LOG : render_rtx6000.verify on every image (owner_check.py)
  "$PY" "$KIT/owner_check.py" "$1" --out "$2" > "$3" 2>&1
}

if [ "${UPLOAD_ONLY:-0}" = 1 ]; then
  CURRENT=results; status results "UPLOAD_ONLY: re-sending $OUT/results/*.zip"
  ls "$OUT"/results/*.zip > /dev/null 2>&1 || fail results "UPLOAD_ONLY=1 but $OUT/results has no zips"
  upload_all
  failed_up="$(awk -F'\t' '$2=="failed"{print $1}' "$OUT/uploads.tsv" | paste -sd, -)"
  { kv status done; kv id "$ID"; kv upload_only 1; kv uploads_failed "${failed_up:-none}"; kv time "$(date -u +%FT%TZ)"; } > "$OUT/DONE.marker"
  status job "DONE.marker written (UPLOAD_ONLY, failed: ${failed_up:-none}); stop the box"; exit 0
fi

# ------------------------------------------------------------------------------ bundle + pins
CURRENT=bundle; status bundle start
[ "$DRY" = 1 ] || [ -n "${BUNDLE_URL:-}" ] || fail bundle "BUNDLE_URL is not set"
if [ "$DRY" = 1 ]; then
  plan bundle "curl -o $IN/bundle.zip $(redact "${BUNDLE_URL:-<url>}") && sha256 ${BUNDLE_SHA256:-<none>} && unzip && SHA256SUMS && pins"
else
  rm -rf "$IN/bundle" "$IN/bundle.zip" "$IN/_x"
  case "$BUNDLE_URL" in
    file://*) cp "${BUNDLE_URL#file://}" "$IN/bundle.zip" ;;
    /*) cp "$BUNDLE_URL" "$IN/bundle.zip" ;;
    *) curl -fsSL --retry 3 --retry-delay 5 --connect-timeout 20 --max-time 900 -o "$IN/bundle.zip" "$BUNDLE_URL" > "$SLOG/bundle.log" 2>&1 ;;
  esac || fail bundle "bundle download failed ($(redact "$BUNDLE_URL"))"
  if [ -n "${BUNDLE_SHA256:-}" ] && [ "$(sha256sum "$IN/bundle.zip" | cut -d' ' -f1)" != "$BUNDLE_SHA256" ]; then fail bundle "bundle sha256 differs from the expected one (a stale cached copy? wait a few minutes and start again)"; fi
  python3 -I -m zipfile -e "$IN/bundle.zip" "$IN/_x/" >> "$SLOG/bundle.log" 2>&1 || fail bundle "bundle unzip failed"
  mv "$IN/_x/$(ls "$IN/_x" | head -1)" "$IN/bundle" || fail bundle "bundle has no folder"; rm -rf "$IN/_x"
  [ -f "$IN/bundle/chain.json" ] && [ -d "$KIT" ] && [ -f "$MD/model_site.blend" ] || fail bundle "not a v4 bundle (chain.json, kit/, models/o1/model_site.blend)"
  ( cd "$IN/bundle" && sha256sum -c SHA256SUMS > "$SLOG/bundle_sha.log" 2>&1 ) || fail bundle "bundle SHA256SUMS mismatch (see bundle_sha.log)"
  [ -d "$CODE/property-model-pipeline/scripts/blender" ] || fail bundle "Blender-Suite checkout missing at $CODE"
  python3 -I - "$IN/bundle/chain.json" "$CODE" "$OUT/pins.json" > "$SLOG/pins.log" 2>&1 <<'PY' || fail bundle "Blender-Suite scripts differ from the pinned ones ($(tail -1 "$SLOG/pins.log"))"
import hashlib, json, os, sys
d = json.load(open(sys.argv[1])); code = sys.argv[2]; pins = d.get("pins") or {}
rows, bad = {}, []
for rel, want in pins.get("files", {}).items():
    p = os.path.join(code, rel); got = hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.exists(p) else None
    rows[rel] = {"want": want, "got": got, "ok": got == want}
    if got != want: bad.append(rel)
if not pins.get("files"): bad.append("(no pins in chain.json)")
json.dump({"blender_suite_commit_expected": pins.get("blender_suite_commit"), "files": rows, "ok": not bad}, open(sys.argv[3], "w"), indent=1)
print("pinned Blender-Suite scripts:", "all match" if not bad else "DIFFER: " + ", ".join(bad)); sys.exit(1 if bad else 0)
PY
  status bundle "ok $(redact "$BUNDLE_URL"); $(tail -1 "$SLOG/pins.log")"
fi
LABEL="$(python3 -I -c 'import json,sys; print((json.load(open(sys.argv[1]))["models"]["o1"].get("label") or ""))' "$IN/bundle/chain.json" 2>/dev/null)"
mkdir -p "$OUT/j1/o1/media" "$OUT/j1/o1/crops" "$OUT/j2/o1" "$OUT/models/o1"
cp "$MD"/*.json "$OUT/models/o1/" 2>/dev/null
[ "$DRY" = 1 ] || { heartbeat & HB_PID=$!; }

# ------------------------------------------------------------------------------ gpu_smoke (first paid stage) + env
APT_PKGS=(libxrender1 libxxf86vm1 libxfixes3 libxi6 libxkbcommon0 libsm6 libgl1 libegl1 libglib2.0-0 libx11-6 libxext6 ffmpeg curl ca-certificates xz-utils)
BL_VER=5.3.0; BL_BASE="https://download.blender.org/release/Blender5.3"; BL_TAR="blender-$BL_VER-linux-x64.tar.xz"
BL_DIR="$RL_ROOT/blender"; BL="$BL_DIR/blender-$BL_VER-linux-x64/blender"
SMOKE_FLAG="--gpu"; [ "${SMOKE_CPU:-0}" = 1 ] && [ "${RTX6000_ALLOW_CPU:-0}" = 1 ] && SMOKE_FLAG=""
CURRENT=gpu_smoke; status gpu_smoke "start (Blender $BL_VER CLI + test_rtx6000 ${SMOKE_FLAG:-CPU rehearsal})"
if [ "$DRY" = 1 ]; then plan gpu_smoke "apt libs; $BL_BASE/$BL_TAR (+sha256) -> $BL_DIR; BLENDER=$BL python3 $KIT/test_rtx6000/run_tests.py $RL_ROOT/smoke $SMOKE_FLAG"
elif [ "${SKIP_SMOKE:-0}" = 1 ]; then status gpu_smoke "skipped (SKIP_SMOKE=1: rehearsal only)"
else
  (
    need_apt=0
    for lib in libXrender.so.1 libxkbcommon.so.0 libSM.so.6 libEGL.so.1 libXi.so.6; do ldconfig -p 2>/dev/null | grep -q "$lib" || need_apt=1; done
    command -v xz >/dev/null && command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null || need_apt=1
    if [ "$need_apt" = 1 ]; then
      mkdir -p "$RL_ROOT/apt/partial"
      apt-get -o DPkg::Lock::Timeout=600 -o "Dir::Cache::archives=$RL_ROOT/apt" update -qq && DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=600 -o "Dir::Cache::archives=$RL_ROOT/apt" install -y -qq "${APT_PKGS[@]}" || { echo "apt-get failed"; exit 11; }
    fi
    if [ -n "$SMOKE_FLAG" ]; then nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader || { echo "no GPU visible"; exit 12; }; fi
    mkdir -p "$BL_DIR"
    if [ ! -x "$BL" ]; then
      curl -fsSL --retry 3 --connect-timeout 20 --max-time 900 -o "$BL_DIR/$BL_TAR" "$BL_BASE/$BL_TAR" || { echo "Blender download failed"; exit 13; }
      curl -fsSL --retry 3 --connect-timeout 20 -o "$BL_DIR/$BL_TAR.sha256" "$BL_BASE/blender-$BL_VER.sha256" 2>/dev/null || curl -fsSL --retry 3 --connect-timeout 20 -o "$BL_DIR/$BL_TAR.sha256" "$BL_BASE/$BL_TAR.sha256" || { echo "sha256 file download failed"; exit 14; }
      want="$(grep "$BL_TAR" "$BL_DIR/$BL_TAR.sha256" | awk '{print $1}' | head -1)"; got="$(sha256sum "$BL_DIR/$BL_TAR" | cut -d' ' -f1)"
      [ -n "$want" ] && [ "$want" = "$got" ] || { echo "Blender sha256 mismatch: want '$want' got '$got'"; exit 15; }
      tar -xf "$BL_DIR/$BL_TAR" -C "$BL_DIR" || { echo "tar failed"; exit 16; }
    fi
    "$BL" --version | head -3
    rm -rf "$RL_ROOT/smoke"; mkdir -p "$RL_ROOT/smoke"
    BLENDER="$BL" env -u RTX6000_ALLOW_CPU python3 "$KIT/test_rtx6000/run_tests.py" "$RL_ROOT/smoke" $SMOKE_FLAG   # the test sets its own switch (T1 needs it unset)
  ) > "$SLOG/gpu_smoke.log" 2>&1
  rc=$?
  mkdir -p "$OUT/smoke"; cp "$SLOG/gpu_smoke.log" "$OUT/smoke/"; find "$RL_ROOT/smoke" -name "*.json" -size -2M -exec cp --parents {} "$OUT/smoke/" \; 2>/dev/null
  if [ "$rc" -ne 0 ] || grep -q "^FAIL" "$SLOG/gpu_smoke.log"; then fail gpu_smoke "the OptiX smoke test failed (rc $rc): $(grep -E '^FAIL|failed|mismatch|no GPU' "$SLOG/gpu_smoke.log" | head -3 | tr '\n' ' ' | cut -c1-240)"; fi
  status gpu_smoke "ok: $(grep -c '^PASS' "$SLOG/gpu_smoke.log") checks PASS; $(grep -h 'Blender 5' "$SLOG/gpu_smoke.log" | head -1 | cut -c1-40); $(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -1)"
fi
CURRENT=env; status env start
if [ "$DRY" = 1 ]; then plan env "pip install uv; uv venv -p 3.13 $VENV; uv pip install bpy==5.3.0 numpy pillow shapely scipy"
elif [ "${SKIP_ENV:-0}" = 1 ]; then status env "skipped (SKIP_ENV=1: rehearsal only; VENV=$VENV)"
else
  (
    command -v uv >/dev/null || pip install -q uv || python3 -m pip install -q uv || { echo "no uv"; exit 21; }
    if ! "$PY" -c 'import bpy, numpy, PIL, shapely, scipy' 2>/dev/null; then
      [ -x "$PY" ] || uv venv -q -p 3.13 "$VENV" || { echo "uv venv failed"; exit 22; }
      uv pip install -q -p "$PY" "bpy==5.3.0" numpy pillow shapely scipy || { echo "pip install bpy failed"; exit 23; }
    fi
    "$PY" -c 'import bpy; print("bpy", bpy.app.version_string)'
  ) > "$SLOG/env.log" 2>&1 || fail env "environment setup failed ($(tail -1 "$SLOG/env.log" | cut -c1-120))"
  status env "ok ($(tail -1 "$SLOG/env.log" | cut -c1-60))"
fi
{ printf 'gpu=%s\n' "$(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null | head -1)"; printf 'cores=%s\n' "$(nproc)"; printf 'disk_free_gb=%s\n' "$(df -BG --output=avail "$RL_ROOT" | tail -1 | tr -dc 0-9)"; } > "$OUT/box.txt"
[ "$DRY" = 1 ] && { status job "dry run: stages planned in $OUT/plan.txt"; plan j1 "render_demo_owner.py stills -> crops -> J2 -> displacement -> turntable -> encode -> results"; build_results; : > "$OUT/uploads.tsv"; for n in office_checks.zip office_media.zip; do put_file "$n" "$OUT/results/$n"; done; { kv status done; kv dry_run 1; } > "$OUT/DONE.marker"; exit 0; }

# ------------------------------------------------------------------------------ trim gate (CPU, before any beauty render: a failure stops the job)
CURRENT=trim_gate; status trim_gate "start (caps, fascia, gutters on their roof edges; no floating ends; water table <= 3 steps per wall)"
if [ -f "$KIT/trim_gate.py" ]; then
  "$PY" "$KIT/trim_gate.py" "$MD/model_site.blend" "$MD/facets.json" "$OUT/models/o1/trim_gate.json" > "$SLOG/trim_gate.log" 2>&1
  rc=$?
  [ "$rc" -eq 0 ] || fail trim_gate "the trim gate failed (rc $rc): $(grep -E 'trim_gate:|FAIL' "$SLOG/trim_gate.log" | head -3 | tr '\n' ' ' | cut -c1-240)"
  status trim_gate "PASS ($(grep -h 'trim_gate:' "$SLOG/trim_gate.log" | cut -c1-160))"
else status trim_gate "skipped (no kit/trim_gate.py: a v4.1 bundle)"; fi

# ------------------------------------------------------------------------------ J1 stills (labelled)
RD_OUT="$RL_ROOT/work/$ID/render"; mkdir -p "$RD_OUT"
CURRENT=j1_o1; status j1_o1 "start (rtx6000/1 beauty tier, OptiX only, displaced roof, label: ${LABEL:-none})"
OWNER_LABEL="$LABEL" "$PY" "$KIT/render_demo_owner.py" "$MD/model_site.blend" "$RD_OUT" --job "$MD/render_job.json" --device "$DEVICE" --only stills ${RENDER_ARGS:-} > "$SLOG/j1_o1.log" 2>&1
rc=$?
if [ "$rc" = 4 ] || grep -q "NO OPTIX GPU" "$SLOG/j1_o1.log"; then fail j1_o1 "no OptiX GPU: the owner's profile is OptiX only"; fi
[ "$rc" -eq 0 ] || fail j1_o1 "stills failed rc=$rc: $(tail -2 "$SLOG/j1_o1.log" | tr '\n' ' ' | cut -c1-200)"
for f in hero_street aerial_34 top_down; do
  [ -f "$RD_OUT/stills/$f.png" ] || fail j1_o1 "still $f missing"
  cp "$RD_OUT/stills/$f.jpg" "$OUT/j1/o1/media/$f.jpg"; cp "$RD_OUT/stills/$f.png" "$OUT/j1/o1/media/${f}_16bit.png"
done
cp "$RD_OUT/owner_manifest_stills.json" "$RD_OUT/plan.json" "$RD_OUT/cameras.json" "$OUT/j1/o1/" 2>/dev/null; cp "$RD_OUT/timings.json" "$OUT/j1/o1/render_timings_stills.json" 2>/dev/null
if check_manifest "$OUT/j1/o1/owner_manifest_stills.json" "$OUT/j1/o1/settings_check_stills.json" "$SLOG/owner_check_stills.log"; then
  status j1_o1 "ok; settings check PASS ($(head -1 "$SLOG/owner_check_stills.log" | cut -c1-120))"
else NOTES="$NOTES stills_settings"; status j1_o1 "SETTINGS CHECK FAILED: $(head -4 "$SLOG/owner_check_stills.log" | tr '\n' ' ' | cut -c1-240)"; fi
STILL_S="$("$PY" -c 'import json,sys; s=[i["seconds"] for i in json.load(open(sys.argv[1]))["images"] if i.get("seconds")]; print(round(sum(s)/len(s),2) if s else 0)' "$OUT/j1/o1/owner_manifest_stills.json")"
status j1_o1 "stills: ${STILL_S} s per 4K still"

# ------------------------------------------------------------------------------ crops (labelled)
CURRENT=crops_o1; status crops_o1 start
if OWNER_LABEL="$LABEL" "$PY" "$KIT/detail_crops.py" "$MD/model_site.blend" "$MD/facets.json" "$OUT/j1/o1/crops" > "$SLOG/crops_o1.log" 2>&1; then
  "$PY" -c 'import glob,sys
from PIL import Image
for p in glob.glob(sys.argv[1] + "/crop_*.png"): Image.open(p).convert("RGB").save(p[:-4] + ".jpg", quality=92)' "$OUT/j1/o1/crops" >> "$SLOG/crops_o1.log" 2>&1
  if check_manifest "$OUT/j1/o1/crops/owner_manifest_crops.json" "$OUT/j1/o1/crops/settings_check.json" "$SLOG/owner_check_crops.log"; then
    status crops_o1 "ok (eave + valley, settings check PASS)"
  else NOTES="$NOTES crops_settings"; status crops_o1 "rendered; SETTINGS CHECK FAILED: $(head -3 "$SLOG/owner_check_crops.log" | tr '\n' ' ' | cut -c1-200)"; fi
else NOTES="$NOTES crops"; status crops_o1 "FAIL render (continuing): $(tail -2 "$SLOG/crops_o1.log" | tr '\n' ' ' | cut -c1-200)"; fi

# ------------------------------------------------------------------------------ J2 flat-ID checks + displacement silhouette check
CURRENT=j2_o1; status j2_o1 "start (UNDISPLACED mesh, flat emission, 1 sample, no denoiser: exempt from the profile)"
"$PY" "$KIT/check_passes.py" "$MD/model_site.blend" "$MD/check_spec.json" "$OUT/j2/o1" --device "$DEVICE" > "$SLOG/j2_o1.log" 2>&1
rc=$?
if [ "$rc" -ne 0 ] && [ "$DEVICE" = gpu ]; then
  status j2_o1 "GPU attempt failed rc=$rc; retrying on CPU (1-sample flat colour)"; cp "$SLOG/j2_o1.log" "$SLOG/j2_o1_gpu_attempt.log"
  "$PY" "$KIT/check_passes.py" "$MD/model_site.blend" "$MD/check_spec.json" "$OUT/j2/o1" --device cpu > "$SLOG/j2_o1.log" 2>&1; rc=$?
fi
if [ "$rc" -ne 0 ]; then NOTES="$NOTES j2"; status j2_o1 "FAIL rc=$rc: $(tail -2 "$SLOG/j2_o1.log" | tr '\n' ' ' | cut -c1-200)"
else
  status j2_o1 "ok $(tail -1 "$SLOG/j2_o1.log" | cut -c1-120)"
  if "$PY" "$KIT/displacement_check.py" "$MD/model_site.blend" "$MD/check_spec.json" "$OUT/j2/o1/displacement" --device "$DEVICE" > "$SLOG/dispchk_o1.log" 2>&1; then
    status j2_o1 "displacement silhouette check PASS ($(tail -1 "$SLOG/dispchk_o1.log" | cut -c1-160))"
  else NOTES="$NOTES displacement"; status j2_o1 "DISPLACEMENT SILHOUETTE CHECK FAILED/ERROR: $(tail -1 "$SLOG/dispchk_o1.log" | cut -c1-200)"; fi
fi

# ------------------------------------------------------------------------------ turntable (TT_FORCE=1: whenever it fits the whole-job cap)
CURRENT=tt_o1
TT_N="$("$PY" -c 'import json,sys; print(int((json.load(open(sys.argv[1])).get("turntable") or {}).get("frames", 240)))' "$MD/render_job.json")"
[ -n "${TT_FRAMES_LIMIT:-}" ] && TT_N="$TT_FRAMES_LIMIT"
TT_EST_S="$(awk -v s="$STILL_S" -v n="$TT_N" 'BEGIN{printf "%d", n * s * 1.1 + 30}')"
LEFT=$(( TOTAL_CAP_S - $(elapsed) - RESERVE_S ))
FREE_GB="$(df -BG --output=avail "$RL_ROOT" | tail -1 | tr -dc 0-9)"; NEED_GB=$(( TT_N * 60 / 1000 + 5 ))
status tt_o1 "estimate ${TT_N} x ${STILL_S}s x 1.1 = $(( TT_EST_S / 60 )) min; ${LEFT}s left before the ${TOTAL_CAP_S}s cap (reserve ${RESERVE_S}s); disk ${FREE_GB} GB free, ~${NEED_GB} GB needed"
TT_GO=0; WHY=""
if [ "$TT_FORCE" = 1 ]; then [ "$TT_EST_S" -le "$LEFT" ] && TT_GO=1 || WHY="over the whole-job cap"
else [ "$TT_EST_S" -le "$(( J12_BUDGET_S - $(elapsed) ))" ] && TT_GO=1 || WHY="old policy (J12_BUDGET_S); set TT_FORCE=1"; fi
[ "$TT_GO" = 1 ] && [ "${FREE_GB:-0}" -lt "$NEED_GB" ] && { TT_GO=0; WHY="disk: ${FREE_GB} GB free, ${NEED_GB} GB needed for 16-bit 4K frames"; }
if [ "$TT_GO" != 1 ]; then
  TT_STATE="skipped: $WHY"
  printf '{"frames": %s, "still_seconds": %s, "estimate_s": %s, "left_s": %s, "reason": "%s", "credits_per_hour": 98, "est_credits": %s}\n' "$TT_N" "$STILL_S" "$TT_EST_S" "$LEFT" "$WHY" "$(awk -v s="$TT_EST_S" 'BEGIN{printf "%.0f", s/3600*98}')" > "$OUT/j1/o1/tt_skipped.json"
  status tt_o1 "tt_skipped ($WHY)"
else
  status tt_o1 "start ${TT_N} frames 3840x2160 (rtx6000/1 beauty, no label on the video frames)"
  TT_DEADLINE=$(( T0 + TOTAL_CAP_S - RESERVE_S ))
  "$PY" "$KIT/render_demo_owner.py" "$MD/model_site.blend" "$RD_OUT" --job "$MD/render_job.json" --device "$DEVICE" --only turntable ${TT_FRAMES_LIMIT:+--limit $TT_FRAMES_LIMIT} ${RENDER_ARGS:-} > "$SLOG/tt_o1.log" 2>&1 &
  TT_PID=$!
  while kill -0 "$TT_PID" 2>/dev/null; do
    if [ "$(date +%s)" -ge "$TT_DEADLINE" ]; then kill "$TT_PID" 2>/dev/null; sleep 3; pkill -P "$TT_PID" 2>/dev/null; NOTES="$NOTES tt_cut_at_cap"; status tt_o1 "STOPPED at the cap: $(ls "$RD_OUT/turntable/frames" 2>/dev/null | grep -c '^tt_.*[0-9].png$') frames done"; break; fi
    sleep 5
  done
  wait "$TT_PID" 2>/dev/null; rc=$?
  NF="$(ls "$RD_OUT/turntable/frames" 2>/dev/null | grep -c '^tt_[0-9]*\.png$')"
  cp "$RD_OUT/owner_manifest_turntable.json" "$OUT/j1/o1/" 2>/dev/null; cp "$RD_OUT/timings.json" "$OUT/j1/o1/render_timings.json" 2>/dev/null
  if [ "$NF" -lt "$TT_N" ]; then TT_STATE="incomplete: $NF of $TT_N frames (rc $rc)"; NOTES="$NOTES turntable"; status tt_o1 "FAIL $TT_STATE: $(tail -2 "$SLOG/tt_o1.log" | tr '\n' ' ' | cut -c1-160)"
  else
    if check_manifest "$OUT/j1/o1/owner_manifest_turntable.json" "$OUT/j1/o1/settings_check_turntable.json" "$SLOG/owner_check_tt.log"; then status tt_o1 "ok $NF frames; settings check PASS"
    else NOTES="$NOTES tt_settings"; status tt_o1 "SETTINGS CHECK FAILED: $(head -3 "$SLOG/owner_check_tt.log" | tr '\n' ' ' | cut -c1-200)"; fi
    CURRENT=encode; status encode start
    (
      set -e
      FPS="$("$PY" -c 'import json,sys; print(int((json.load(open(sys.argv[1])).get("turntable") or {}).get("fps", 24)))' "$MD/render_job.json")"
      SRC="$RD_OUT/turntable/frames/tt_%04d.png"
      ffmpeg -y -loglevel error -framerate "$FPS" -i "$SRC" -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -movflags +faststart "$OUT/j1/o1/media/turntable_2160p.mp4"
      ffmpeg -y -loglevel error -framerate "$FPS" -i "$SRC" -vf "scale=1920:1080:flags=lanczos" -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -movflags +faststart "$OUT/j1/o1/media/turntable_1080p.mp4"
      for m in turntable_2160p turntable_1080p; do
        n="$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames,width,height -of csv=p=0 "$OUT/j1/o1/media/$m.mp4")"
        echo "$m $n"
        [ "${n##*,}" = "$NF" ] || { echo "$m has ${n##*,} frames, expected $NF"; exit 3; }
      done
    ) > "$SLOG/encode.log" 2>&1
    if [ $? -eq 0 ]; then TT_STATE="done $NF frames: $(tr '\n' ' ' < "$SLOG/encode.log" | cut -c1-120)"; status encode "ok $(tr '\n' ' ' < "$SLOG/encode.log" | cut -c1-160)"
    else TT_STATE="frames done, encode failed"; NOTES="$NOTES encode"; status encode "FAIL: $(tail -2 "$SLOG/encode.log" | tr '\n' ' ' | cut -c1-200)"; fi
  fi
fi

# ------------------------------------------------------------------------------ results
CURRENT=results; status results start
{ kv chain "$ID"; kv still_s "$STILL_S"; kv turntable "$TT_STATE"; kv problems "${NOTES:-none}"; kv total_s "$(elapsed)"; } > "$OUT/chain_summary.txt"
python3 -I -c 'import json,sys; d=dict(l.rstrip("\n").split("=",1) for l in open(sys.argv[1]) if "=" in l); json.dump(d, open(sys.argv[2],"w"), indent=1)' "$OUT/chain_summary.txt" "$OUT/chain_summary.json"
build_results > "$SLOG/results.log" 2>&1 || fail results "results zips could not be built"
upload_all
status results "ok $(awk -F'\t' '{print $1":"$2}' "$OUT/uploads.tsv" 2>/dev/null | paste -sd, -)"
stop_hb
failed_up="$(awk -F'\t' '$2=="failed"{print $1}' "$OUT/uploads.tsv" 2>/dev/null | paste -sd, -)"
{ kv status done; kv id "$ID"; kv still_s "$STILL_S"; kv turntable "$TT_STATE"; kv problems "${NOTES:-none}"; kv uploads_failed "${failed_up:-none}"
  kv uploads "$(awk -F'\t' '{print $1":"$2}' "$OUT/uploads.tsv" | paste -sd, -)"; kv total_s "$(elapsed)"; kv time "$(date -u +%FT%TZ)"; } > "$OUT/DONE.marker.part"
mv -f "$OUT/DONE.marker.part" "$OUT/DONE.marker"
status job "DONE.marker written (turntable: $TT_STATE; problems: ${NOTES:-none}; uploads failed: ${failed_up:-none}); stop the box"
exit 0
