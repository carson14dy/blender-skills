#!/usr/bin/env bash
# One chained job on one rented GPU box: J1 beauty renders + J2 deterministic check passes for every house model in the
# bundle, then J3 virtual homes. A wrapper around Blender-Suite's scripts/gpu/gpu_job.sh and render_demo.py (not a fork):
# J1 is gpu_job.sh run once per model with SKIP_SPLAT=1; J2 is check_passes.py; J3 is virtual-homes make_house.py.
#
#   render_chain.sh CHAIN_ID [--dry-run]
#
# CHAIN_ID  neutral id, rj-<6 hex> (the bundle's id).
# Env (set by the launcher, see GPU_JOB.md):
#   BUNDLE_SHA256 optional: sha256 of that zip, checked before it is unpacked
#   BUNDLE_URL    the chain bundle zip (raw.githubusercontent.com URL of the bundle on the branch, or file:// / a path)
#   PUT_JSON      optional file {"checks.zip": URL, "media.zip": URL, "vh_a.zip": URL, "vh_b.zip": URL, "vh_c.zip": URL,
#                 "vh_d.zip": URL}: presigned PUT URLs (missing slot = not uploaded, never fails the job)
#   PUT_HEADERS   optional extra headers for every PUT ('|'-separated)
#   RL_ROOT (/workspace/rl)   CODE (RL_ROOT/code: the Blender-Suite checkout)   DEVICE (gpu|cpu)   DRY_RUN=1
#   SEEDS ("1 2 ... 12"; more seeds are tried while the J3 budget lasts)   J12_BUDGET_S (1500)   J3_BUDGET_S (2700)
#   J3_PAR (2: seeds rendered side by side)   J3_JPEG (1: images in the result zips as JPEG q93; the PNG stays on the box)
#   SKIP_J1=1 / SKIP_J2=1 / SKIP_J3=1 (re-runs)   UPLOAD_ONLY=1 (new PUT_JSON, re-send the zips already built, no rendering)   TT_SIZE, RENDER_ARGS (CPU smoke: "--max-size 320 --samples 4")
#   J2_ARGS (check_passes.py extra flags, e.g. "--scale 0.25"), J3_ARGS (make_house.py extra flags, e.g. "--max-per-rig 2
#   --long-side 480 --samples 8"), SMOKE=1 (shrinks every stage for a CPU smoke run)
#
# Polling (like gpu_job.sh): logs/<CHAIN_ID>.status gets one line per stage event and a progress line (only when the
# output grew) at least every minute while a stage runs; out/<CHAIN_ID>/DONE.marker or FAIL.marker ends it (stop the box).
# Stages: bundle, env(gpu_job), j1_<model>..., j2_<model>..., j3 (seed_<n> lines), results.
# Time limits: J1+J2 <= 25 min (J12_BUDGET_S: a model not started by then is skipped and listed), J3 <= 45 min
# (no new seed starts when the next would not fit), whole chain <= 75 min.

set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ID=""; DRY="${DRY_RUN:-0}"
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    -h|--help) awk 'NR==1{next} /^#/{sub(/^# ?/,""); print; next} {exit}' "${BASH_SOURCE[0]}"; exit 0 ;;
    -*) echo "render_chain: unknown option $1" >&2; exit 2 ;;
    *) [ -z "$ID" ] || { echo "render_chain: one id only" >&2; exit 2; }; ID="$1" ;;
  esac
  shift
done
[[ "$ID" =~ ^rj-[0-9a-f]{6}$ ]] || { echo "render_chain: id must look like rj-<6 hex> (neutral, no address)" >&2; exit 2; }

RL_ROOT="${RL_ROOT:-/workspace/rl}"
CODE="${CODE:-$RL_ROOT/code}"
DEVICE="${DEVICE:-gpu}"
IN="$RL_ROOT/in/$ID"; OUT="$RL_ROOT/out/$ID"; LOGS="$RL_ROOT/logs"; SLOG="$LOGS/$ID"; STATUS="$LOGS/$ID.status"
VENV="${VENV:-$RL_ROOT/venv}"; PY="$VENV/bin/python"
GPU_JOB="${GPU_JOB:-$CODE/property-model-pipeline/scripts/gpu/gpu_job.sh}"
VH="${VH:-$CODE/virtual-homes}"
SEEDS="${SEEDS:-1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24}"
# three seeds per vh_<letter>.zip slot: never render a seed whose result has no slot to leave the box in
NSLOT="$(python3 -I -c 'import json,sys
try: d=json.load(open(sys.argv[1]))
except Exception: d={}
print(sum(1 for k in d if k.startswith("vh_") and k.endswith(".zip")))' "${PUT_JSON:-/dev/null}" 2>/dev/null || echo 0)"
if [ "${NSLOT:-0}" -gt 0 ]; then SEEDS="$(echo $SEEDS | tr ' ' '\n' | head -n $((NSLOT * 3)) | tr '\n' ' ')"; fi
J12_BUDGET_S="${J12_BUDGET_S:-1500}"; J3_BUDGET_S="${J3_BUDGET_S:-2700}"; J3_PAR="${J3_PAR:-2}"; J3_JPEG="${J3_JPEG:-1}"
SMOKE="${SMOKE:-0}"
T0=$(date +%s); CURRENT=init; LOCKED=0; HB_PID=""
mkdir -p "$OUT" "$SLOG" "$IN" "$LOGS"
export PATH="$HOME/.local/bin:$PATH"

status() { local line; line="$(date -u +%Y-%m-%dT%H:%M:%SZ) +$(( $(date +%s) - T0 ))s $1 $2"; echo "$line" >> "$STATUS"; echo "$line"; }
kv() { printf '%s=%s\n' "$1" "$2"; }
redact() { local u="$1"; [[ "$u" == *\?* ]] && echo "${u%%\?*}?<signature>" || echo "$u"; }
plan() { echo "PLAN $1: $2" | tee -a "$OUT/plan.txt"; }
sig() { find "$OUT" "$RL_ROOT/out" -maxdepth 6 -type f -printf '%s\n' 2>/dev/null | awk '{n++; s+=$1} END {printf "%d files %d KB", n, s/1024}'; }

heartbeat() {   # a progress line every 30 s, only while the output grows (so a stall is visible as silence)
  local last=""
  while sleep 30; do
    local s; s="$(sig)"
    if [ "$s" != "$last" ]; then status "$CURRENT" "progress $s"; last="$s"; fi
  done
}
stop_hb() { [ -n "$HB_PID" ] && kill "$HB_PID" 2>/dev/null; HB_PID=""; }

fail() {
  local st="$1" why="$2"
  stop_hb
  { kv stage "$st"; kv reason "$why"; kv time "$(date -u +%FT%TZ)"; kv elapsed_s "$(( $(date +%s) - T0 ))"; kv dry_run "$DRY"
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
    echo "render_chain: $ID already running (pid ${owner##* }); not starting a second copy"; exit 0
  fi
  rm -rf "$OUT/.lock"; mkdir "$OUT/.lock" || exit 1
fi
LOCKED=1
echo "$(cat /proc/sys/kernel/random/boot_id 2>/dev/null || hostname) $$" > "$OUT/.lock/owner"
HIST="$OUT/history/$(date -u +%Y%m%dT%H%M%SZ)"
if [ "${UPLOAD_ONLY:-0}" != 1 ]; then
  for m in DONE.marker FAIL.marker timings.json results plan.txt; do [ -e "$OUT/$m" ] && { mkdir -p "$HIST"; mv -f "$OUT/$m" "$HIST/"; }; done
else
  for m in DONE.marker FAIL.marker; do [ -e "$OUT/$m" ] && { mkdir -p "$HIST"; mv -f "$OUT/$m" "$HIST/"; }; done
fi
status job "start id=$ID dry_run=$DRY device=$DEVICE upload_only=${UPLOAD_ONLY:-0} pid=$$"

# ------------------------------------------------------------------------------ stage helpers
run_logged() {   # run_logged STAGE CMD...  (output to logs/ID/STAGE.log)
  local name="$1"; shift
  CURRENT="$name"
  if [ "$DRY" = 1 ]; then plan "$name" "$*"; return 0; fi
  "$@" > "$SLOG/$name.log" 2>&1
}
put_url() { python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1])).get(sys.argv[2],""))' "${PUT_JSON:-/dev/null}" "$1" 2>/dev/null; }
put_file() {   # put_file NAME FILE : never fails the job
  local name="$1" file="$2" url code; url="$(put_url "$name")"
  if [ -z "$url" ]; then printf '%s\tskipped\tno-slot\n' "$name" >> "$OUT/uploads.tsv"; return 0; fi
  if [ "$DRY" = 1 ]; then plan upload "curl -X PUT -T $file -H 'Content-Type: application/octet-stream' $(redact "$url")"; printf '%s\tdry\t-\n' "$name" >> "$OUT/uploads.tsv"; return 0; fi
  [ -s "$file" ] || { printf '%s\tfailed\tno-file\n' "$name" >> "$OUT/uploads.tsv"; return 0; }
  local hdr=(-H "Content-Type: application/octet-stream") h
  if [ -n "${PUT_HEADERS:-}" ]; then IFS='|' read -r -a extra <<< "$PUT_HEADERS"; for h in "${extra[@]}"; do [ -n "$h" ] && hdr+=(-H "$h"); done; fi
  code="$(curl -sS -o "$SLOG/put_$name.out" -w '%{http_code}' --retry 3 --retry-delay 5 --retry-all-errors --connect-timeout 20 --max-time 1200 -X PUT -T "$file" "${hdr[@]}" "$url" 2>"$SLOG/put_$name.err")"
  if [[ "$code" =~ ^2[0-9][0-9]$ ]]; then printf '%s\tok\t%s\n' "$name" "$code" >> "$OUT/uploads.tsv"; else printf '%s\tfailed\t%s\n' "$name" "${code:-none}" >> "$OUT/uploads.tsv"; fi
}

cfg() { python3 -I - "$IN/bundle/chain.json" "$@" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); k = sys.argv[2]
v = d
for part in k.split("."):
    v = v.get(part) if isinstance(v, dict) else None
if isinstance(v, bool): print(1 if v else 0)
elif isinstance(v, list): print(" ".join(str(x) for x in v))
elif v is None: print("")
else: print(v)
PY
}

# ------------------------------------------------------------------------------ results
build_results() {
  mkdir -p "$OUT/results"
  python3 -I - "$OUT" "$LOGS" "$ID" "$J3_JPEG" <<'PY'
import glob, json, os, sys, zipfile
out, logs, cid, jpeg = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] == "1"
res = os.path.join(out, "results")
def zopen(name):
    return zipfile.ZipFile(os.path.join(res, name + ".part"), "w", zipfile.ZIP_DEFLATED, compresslevel=6)
def fin(name):
    os.replace(os.path.join(res, name + ".part"), os.path.join(res, name))
# checks.zip: everything the local compare scripts need (small)
z = zopen("checks.zip")
for root, _, files in os.walk(os.path.join(out, "j2")):
    for f in files:
        p = os.path.join(root, f); z.write(p, os.path.relpath(p, out))
for p in glob.glob(os.path.join(out, "models", "*", "*.json")):
    z.write(p, os.path.relpath(p, out))
for p in glob.glob(os.path.join(out, "j1", "*", "media", "*.jpg")) + glob.glob(os.path.join(out, "j1", "*", "*.json")):
    z.write(p, os.path.relpath(p, out))
for name in ("timings.json", "uploads.tsv", "plan.txt", "chain_summary.json", "box.txt"):
    p = os.path.join(out, name)
    if os.path.isfile(p): z.write(p, name)
st = os.path.join(logs, cid + ".status")
if os.path.isfile(st): z.write(st, "status.txt")
for p in sorted(glob.glob(os.path.join(logs, cid, "*.log"))):
    lines = open(p, errors="replace").read().splitlines()[-300:]
    z.writestr("logs/" + os.path.basename(p), "\n".join(lines) + "\n")
z.close(); fin("checks.zip")
# media.zip: the turntables (large)
z = zopen("media.zip")
for p in glob.glob(os.path.join(out, "j1", "*", "media", "*.mp4")):
    z.write(p, os.path.relpath(p, out), compress_type=zipfile.ZIP_STORED)
z.close(); fin("media.zip")
# vh_<a..d>.zip: virtual homes in groups of 3 seeds, JPEG q93 (the PNG stays on the box), answer keys, cameras, scene
houses = sorted(glob.glob(os.path.join(out, "vh", "house_*")))
for gi in range(0, len(houses), 3):
    name = "vh_%s.zip" % "abcdefgh"[gi // 3]
    z = zopen(name)
    for hd in houses[gi:gi + 3]:
        base = os.path.basename(hd)
        for root, _, files in os.walk(hd):
            if "/colmap/images" in root.replace("\\", "/") or "_raw" in root:
                continue
            for f in files:
                p = os.path.join(root, f); arc = os.path.join(base, os.path.relpath(p, hd))
                if jpeg and f.endswith(".png") and "/renders/" in p.replace("\\", "/"):
                    from PIL import Image
                    import io
                    b = io.BytesIO(); Image.open(p).convert("RGB").save(b, "JPEG", quality=93, subsampling=0)
                    z.writestr(arc[:-4] + ".jpg", b.getvalue(), compress_type=zipfile.ZIP_STORED)
                else:
                    z.write(p, arc, compress_type=zipfile.ZIP_STORED if f.endswith((".png", ".jpg")) else zipfile.ZIP_DEFLATED)
    z.close(); fin(name)
PY
}
upload_all() {
  : > "$OUT/uploads.tsv"
  local f
  for f in "$OUT"/results/*.zip; do [ -e "$f" ] && put_file "$(basename "$f")" "$f"; done
}

# ------------------------------------------------------------------------------ UPLOAD_ONLY: new presigned URLs, same results
if [ "${UPLOAD_ONLY:-0}" = 1 ]; then
  CURRENT=results; status results "UPLOAD_ONLY: re-sending $OUT/results/*.zip"
  ls "$OUT"/results/*.zip > /dev/null 2>&1 || fail results "UPLOAD_ONLY=1 but $OUT/results has no zips"
  upload_all
  failed_up="$(awk -F'\t' '$2=="failed"{print $1}' "$OUT/uploads.tsv" | paste -sd, -)"
  { kv status done; kv id "$ID"; kv upload_only 1; kv uploads_failed "${failed_up:-none}"; kv uploads "$(awk -F'\t' '{print $1":"$2}' "$OUT/uploads.tsv" | paste -sd, -)"; kv time "$(date -u +%FT%TZ)"; } > "$OUT/DONE.marker"
  status job "DONE.marker written (UPLOAD_ONLY, failed: ${failed_up:-none}); stop the box"
  exit 0
fi

# ------------------------------------------------------------------------------ 1. bundle
CURRENT=bundle; status bundle start
if [ "$DRY" = 1 ]; then
  plan bundle "curl -fsSL --retry 3 -o $IN/bundle.zip $(redact "${BUNDLE_URL:-<BUNDLE_URL>}") && python3 -m zipfile -e $IN/bundle.zip $IN/bundle/"
  rm -rf "$IN/bundle" "$IN/_x"; mkdir -p "$IN/bundle"
  case "${BUNDLE_URL:-}" in   # a local bundle is unpacked even in a dry run, so the plan names the real models
    file://*|/*) python3 -I -m zipfile -e "${BUNDLE_URL#file://}" "$IN/_x/" && mv "$IN/_x/$ID"/* "$IN/bundle"/ && rm -rf "$IN/_x" ;;
  esac
  [ -f "$IN/bundle/chain.json" ] || plan bundle "(dry run without a local bundle: model list is a stand-in)"
else
  [ -n "${BUNDLE_URL:-}" ] || fail bundle "BUNDLE_URL is not set"
  rm -rf "$IN/bundle" "$IN/bundle.zip"
  case "$BUNDLE_URL" in
    file://*) cp "${BUNDLE_URL#file://}" "$IN/bundle.zip" ;;
    /*) cp "$BUNDLE_URL" "$IN/bundle.zip" ;;
    *) curl -fsSL --retry 3 --retry-delay 5 --connect-timeout 20 --max-time 900 -o "$IN/bundle.zip" "$BUNDLE_URL" > "$SLOG/bundle.log" 2>&1 ;;
  esac || fail bundle "bundle download failed ($(redact "$BUNDLE_URL"))"
  if [ -n "${BUNDLE_SHA256:-}" ]; then
    [ "$(sha256sum "$IN/bundle.zip" | cut -d' ' -f1)" = "$BUNDLE_SHA256" ] || fail bundle "bundle sha256 differs from BUNDLE_SHA256 (a stale cached copy? wait a few minutes and start again)"
  fi
  python3 -I -m zipfile -e "$IN/bundle.zip" "$IN/_x/" >> "$SLOG/bundle.log" 2>&1 || fail bundle "bundle unzip failed"
  mv "$IN/_x/$ID" "$IN/bundle" 2>/dev/null || mv "$IN/_x"/* "$IN/bundle" || fail bundle "bundle has no $ID/ folder"
  rm -rf "$IN/_x"
  [ -f "$IN/bundle/chain.json" ] || fail bundle "no chain.json in the bundle"
  ( cd "$IN/bundle" && sha256sum -c SHA256SUMS > "$SLOG/bundle_sha.log" 2>&1 ) || fail bundle "bundle checksum mismatch (see bundle_sha.log)"
fi
status bundle "ok $(redact "${BUNDLE_URL:-dry}")"
MODELS="$(cfg models_order)"
[ "$DRY" = 1 ] && [ -z "$MODELS" ] && MODELS="m1 m2 m3"
[ -d "$CODE/property-model-pipeline/scripts/gpu" ] || [ "$DRY" = 1 ] || fail bundle "Blender-Suite checkout missing at $CODE"
mkdir -p "$OUT/j1" "$OUT/j2" "$OUT/models" "$OUT/vh"

# Environment (bpy venv, ffmpeg, GPU check) comes from gpu_job.sh's own env stage on the first J1 run. When J1 is skipped,
# run just that stage by hand here.
heartbeat_start() { heartbeat & HB_PID=$!; }
[ "$DRY" = 1 ] || heartbeat_start

# ------------------------------------------------------------------------------ 2. J1 beauty + J2 checks, per model
J12_START=$(date +%s)
J1_FAILED=""; J2_FAILED=""; SKIPPED=""
over_budget() { [ $(( $(date +%s) - J12_START )) -ge "$J12_BUDGET_S" ]; }
for M in $MODELS; do
  MID="$(cfg models.$M.id)"; BEAUTY="$(cfg models.$M.beauty)"; CHECK="$(cfg models.$M.check)"
  [ "$DRY" = 1 ] && { MID="${MID:-rj-0000$M}"; BEAUTY="${BEAUTY:-1}"; CHECK="${CHECK:-1}"; }
  MD="$IN/bundle/models/$M"
  if [ "$DRY" != 1 ] && over_budget; then SKIPPED="$SKIPPED $M"; status "j12" "SKIP $M: J1+J2 budget ${J12_BUDGET_S}s used"; continue; fi
  if [ "$BEAUTY" = 1 ] && [ "${SKIP_J1:-0}" != 1 ]; then
    CURRENT="j1_$M"; status "j1_$M" start
    if [ "$DRY" = 1 ]; then
      plan "j1_$M" "python3 zip model_site.blend + render_job.json -> $IN/$MID.zip; BUNDLE_URL=file://$IN/$MID.zip SKIP_SPLAT=1 RL_ROOT=$RL_ROOT bash $GPU_JOB $MID"
      BUNDLE_URL="file://$IN/$MID.zip" SKIP_SPLAT=1 DRY_RUN=1 RL_ROOT="$RL_ROOT" bash "$GPU_JOB" "$MID" > "$SLOG/j1_$M.log" 2>&1 || status "j1_$M" "dry gpu_job.sh failed: $(tail -2 "$SLOG/j1_$M.log" | tr '\n' ' ')"
      grep -h '^PLAN' "$SLOG/j1_$M.log" | head -12
    else
      python3 -I - "$MD" "$IN/$MID.zip" "$MID" <<'PY' || fail "j1_$M" "could not build the J1 sub-bundle"
import os, sys, zipfile
md, out, mid = sys.argv[1:4]
with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
    for n in ("model_site.blend", "render_job.json"):
        z.write(os.path.join(md, n), f"{mid}/{n}")
PY
      BUNDLE_URL="file://$IN/$MID.zip" SKIP_SPLAT=1 RL_ROOT="$RL_ROOT" DEVICE="$DEVICE" PUT_JSON="" \
        PUT_STILLS="" PUT_MP4="" PUT_RESULTS="" TT_SIZE="${TT_SIZE:-}" RENDER_ARGS="${RENDER_ARGS:-}" \
        bash "$GPU_JOB" "$MID" > "$SLOG/j1_$M.log" 2>&1
      rc=$?
      if [ "$rc" -ne 0 ] || [ ! -f "$RL_ROOT/out/$MID/DONE.marker" ]; then
        J1_FAILED="$J1_FAILED $M"; status "j1_$M" "FAIL rc=$rc (continuing: $(head -3 "$RL_ROOT/out/$MID/FAIL.marker" 2>/dev/null | tr '\n' ' '))"
      else
        mkdir -p "$OUT/j1/$M"
        cp -r "$RL_ROOT/out/$MID/media" "$OUT/j1/$M/" 2>/dev/null
        cp "$RL_ROOT/out/$MID/timings.json" "$RL_ROOT/out/$MID/qa.json" "$RL_ROOT/out/$MID/encode.json" "$OUT/j1/$M/" 2>/dev/null
        cp "$RL_ROOT/out/$MID/render/timings.json" "$OUT/j1/$M/render_timings.json" 2>/dev/null
        cp "$RL_ROOT/out/$MID/box.txt" "$OUT/box.txt" 2>/dev/null
        status "j1_$M" "ok"
      fi
    fi
  fi
  if [ "$CHECK" = 1 ] && [ "${SKIP_J2:-0}" != 1 ]; then
    CURRENT="j2_$M"; status "j2_$M" start
    mkdir -p "$OUT/j2/$M" "$OUT/models/$M"
    cp "$MD"/*.json "$OUT/models/$M/" 2>/dev/null
    if [ "$DRY" = 1 ]; then
      plan "j2_$M" "$PY $IN/bundle/kit/check_passes.py $MD/model_site.blend $MD/check_spec.json $OUT/j2/$M --device $DEVICE ${J2_ARGS:-}"
    else
      "$PY" "$IN/bundle/kit/check_passes.py" "$MD/model_site.blend" "$MD/check_spec.json" "$OUT/j2/$M" --device "$DEVICE" ${J2_ARGS:-} > "$SLOG/j2_$M.log" 2>&1
      rc=$?
      if [ "$rc" = 4 ]; then fail "j2_$M" "no GPU visible to Cycles (check_passes exit 4)"; fi
      if [ "$rc" -ne 0 ] && [ "$DEVICE" = gpu ]; then
        # the check passes are 1-sample flat-colour renders (seconds on a CPU): a GPU-side error must not cost the checks
        status "j2_$M" "GPU attempt failed rc=$rc ($(tail -1 "$SLOG/j2_$M.log" | cut -c1-120)); retrying on CPU"
        cp "$SLOG/j2_$M.log" "$SLOG/j2_${M}_gpu_attempt.log"
        "$PY" "$IN/bundle/kit/check_passes.py" "$MD/model_site.blend" "$MD/check_spec.json" "$OUT/j2/$M" --device cpu ${J2_ARGS:-} > "$SLOG/j2_$M.log" 2>&1
        rc=$?
      fi
      if [ "$rc" -ne 0 ]; then J2_FAILED="$J2_FAILED $M"; status "j2_$M" "FAIL rc=$rc: $(tail -2 "$SLOG/j2_$M.log" | tr '\n' ' ' | cut -c1-200)"
      else status "j2_$M" "ok $(grep -h 'device' "$SLOG/j2_$M.log" | head -1 | cut -c1-120)"; fi
    fi
  fi
done
J12_S=$(( $(date +%s) - J12_START ))
status j12 "J1+J2 done in ${J12_S}s (budget ${J12_BUDGET_S}s) j1_failed:${J1_FAILED:- none} j2_failed:${J2_FAILED:- none} skipped:${SKIPPED:- none}"
if [ "$DRY" != 1 ] && [ "${SKIP_J2:-0}" != 1 ] && [ -n "$J2_FAILED" ] && [ "$(echo $MODELS | wc -w)" -eq "$(echo $J2_FAILED | wc -w)" ]; then fail j2 "every check pass failed"; fi

# ------------------------------------------------------------------------------ 3. J3 virtual homes
SEEDS_DONE=""; SEEDS_FAILED=""
run_seed() {   # run_seed N : make_house + export_colmap, answer key cross-check from its own log
  local n="$1" h; h="$(printf 'house_%03d' "$n")"
  local log="$SLOG/seed_$n.log"
  echo "$(date +%s)" > "$OUT/vh/.seed_$n.start"
  "$PY" "$VH/scripts/make_house.py" --seed "$n" --out "$OUT/vh" --long-side 1440 --samples 64 --device "$DEVICE" ${J3_ARGS:-} > "$log" 2>&1 \
    && "$PY" "$VH/scripts/export_colmap.py" "$OUT/vh/$h" > "$SLOG/seed_${n}_colmap.log" 2>&1
  local rc=$?
  echo "$(date +%s)" > "$OUT/vh/.seed_$n.end"
  echo "$rc" > "$OUT/vh/.seed_$n.rc"
  return $rc
}
if [ "${SKIP_J3:-0}" != 1 ]; then
  set +u      # empty arrays under nounset fail on older bash
  CURRENT=j3; status j3 "start budget ${J3_BUDGET_S}s seeds ${SEEDS} par ${J3_PAR}"
  J3_START=$(date +%s); EST=0; RUNNING=(); SEEDLIST=($SEEDS)
  if [ "$DRY" = 1 ]; then
    for n in "${SEEDLIST[@]:0:12}"; do plan "j3_seed_$n" "$PY $VH/scripts/make_house.py --seed $n --out $OUT/vh --long-side 1440 --samples 64 --device $DEVICE && $PY $VH/scripts/export_colmap.py $OUT/vh/house_$(printf '%03d' "$n")"; done
  else
    declare -A PIDS
    next=0
    reap() {   # collect finished seeds, learn the seed time
      local n pid
      for n in "${!PIDS[@]}"; do
        pid="${PIDS[$n]}"
        if ! kill -0 "$pid" 2>/dev/null; then
          wait "$pid" 2>/dev/null
          local rc; rc="$(cat "$OUT/vh/.seed_$n.rc" 2>/dev/null || echo 1)"
          local dt=$(( $(cat "$OUT/vh/.seed_$n.end" 2>/dev/null || date +%s) - $(cat "$OUT/vh/.seed_$n.start") ))
          if [ "$rc" = 0 ]; then SEEDS_DONE="$SEEDS_DONE $n"; [ "$EST" -lt "$dt" ] && EST=$dt
            status "seed_$n" "ok ${dt}s ($(grep -h 'cross-check' "$SLOG/seed_$n.log" | head -1 | cut -c1-110); $(grep -h 'render device' "$SLOG/seed_$n.log" | head -1 | cut -c1-70))"
          else SEEDS_FAILED="$SEEDS_FAILED $n"; status "seed_$n" "FAIL rc=$rc: $(tail -2 "$SLOG/seed_$n.log" | tr '\n' ' ' | cut -c1-200)"
            grep -q "was asked for but Cycles found no GPU" "$SLOG/seed_$n.log" && fail "seed_$n" "no GPU for the virtual homes"
          fi
          unset "PIDS[$n]"
        fi
      done
    }
    while [ "$next" -lt "${#SEEDLIST[@]}" ] || [ "${#PIDS[@]}" -gt 0 ]; do
      reap
      el=$(( $(date +%s) - J3_START ))
      # start a seed when a slot is free and one more seed (about EST s, learned from the first) still fits in the budget
      if [ "$next" -lt "${#SEEDLIST[@]}" ] && [ "${#PIDS[@]}" -lt "$J3_PAR" ]; then
        need=$(( EST > 0 ? EST * 11 / 10 : 0 ))
        if [ "$el" -lt "$J3_BUDGET_S" ] && [ $(( el + need )) -le "$J3_BUDGET_S" ]; then
          n="${SEEDLIST[$next]}"; next=$((next + 1))
          status "seed_$n" start; run_seed "$n" & PIDS[$n]=$!
          continue
        else
          # no more starts; wait for the running ones
          next="${#SEEDLIST[@]}"
        fi
      fi
      sleep 2
      # hard stop: a seed still running past budget + 5 min is killed (its half-built folder is left out of the results)
      if [ "$el" -gt $(( J3_BUDGET_S + 300 )) ] && [ "${#PIDS[@]}" -gt 0 ]; then
        for n in "${!PIDS[@]}"; do kill "${PIDS[$n]}" 2>/dev/null; pkill -P "${PIDS[$n]}" 2>/dev/null; SEEDS_FAILED="$SEEDS_FAILED $n(budget)"; rm -rf "$OUT/vh/$(printf 'house_%03d' "$n")"; unset "PIDS[$n]"; done
        status j3 "stopped the running seeds: budget ${J3_BUDGET_S}s + 300 s used"
      fi
    done
  fi
  status j3 "done seeds ok:${SEEDS_DONE:- none} failed:${SEEDS_FAILED:- none} in $(( $(date +%s) - J3_START ))s"
  set -u
fi

# ------------------------------------------------------------------------------ 4. results
CURRENT=results; status results start
{
  kv chain "$ID"; kv models "$MODELS"; kv j1_failed "${J1_FAILED:-none}"; kv j2_failed "${J2_FAILED:-none}"; kv skipped "${SKIPPED:-none}"
  kv seeds_ok "${SEEDS_DONE:-none}"; kv seeds_failed "${SEEDS_FAILED:-none}"; kv j12_s "$J12_S"; kv total_s "$(( $(date +%s) - T0 ))"
} > "$OUT/chain_summary.txt"
python3 -I - "$OUT" <<'PY'
import json, os, sys
out = sys.argv[1]
d = dict(l.rstrip("\n").split("=", 1) for l in open(os.path.join(out, "chain_summary.txt")) if "=" in l)
json.dump(d, open(os.path.join(out, "chain_summary.json"), "w"), indent=1)
PY
if [ "$DRY" = 1 ]; then
  plan results "zip checks.zip (j2, models json, stills jpg, logs), media.zip (turntables), vh_a.zip.. (3 seeds each) -> $OUT/results/ and PUT each slot"
  : > "$OUT/uploads.tsv"
  for n in checks.zip media.zip vh_a.zip vh_b.zip vh_c.zip vh_d.zip; do put_file "$n" "$OUT/results/$n"; done
else
  build_results > "$SLOG/results.log" 2>&1 || fail results "results zips could not be built"
  upload_all
fi
status results "ok $(awk -F'\t' '{print $1":"$2}' "$OUT/uploads.tsv" 2>/dev/null | paste -sd, -)"
stop_hb
failed_up="$(awk -F'\t' '$2=="failed"{print $1}' "$OUT/uploads.tsv" 2>/dev/null | paste -sd, -)"
{
  kv status done; kv id "$ID"; kv j1_failed "${J1_FAILED:-none}"; kv j2_failed "${J2_FAILED:-none}"; kv skipped "${SKIPPED:-none}"
  kv seeds_ok "${SEEDS_DONE:-none}"; kv seeds_failed "${SEEDS_FAILED:-none}"; kv uploads_failed "${failed_up:-none}"
  kv uploads "$(awk -F'\t' '{print $1":"$2}' "$OUT/uploads.tsv" | paste -sd, -)"
  kv total_s "$(( $(date +%s) - T0 ))"; kv time "$(date -u +%FT%TZ)"; kv dry_run "$DRY"
} > "$OUT/DONE.marker.part"
mv -f "$OUT/DONE.marker.part" "$OUT/DONE.marker"
status job "DONE.marker written (uploads failed: ${failed_up:-none}); stop the box"
exit 0
