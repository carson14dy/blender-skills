#!/usr/bin/env bash
# One chained job on one rented GPU box (v4: TT_FORCE, ONLY_MODELS; the office bundle may carry a kit/ overlay). A wrapper around Blender-Suite's scripts/gpu/gpu_job.sh, render_demo.py and
# virtual-homes make_house.py (none of them edited; wrappers apply the owner's rtx6000/1 profile, render_rtx6000.py, unedited):
#   gpu_smoke  FIRST: Blender 5.3.0 CLI downloaded (sha256 checked) + test_rtx6000/run_tests.py --gpu; any FAIL = FAIL.marker, so no chain is
#              paid for that is not on OptiX
#   J1  beauty renders per model, beauty tier (3840x2160, 1024 samples, threshold 0.01, OptiX only, GPU OIDN accurate, AgX MHC, 16-bit RGBA PNG):
#       stills first; the turntable (240 frames, same quality) only if 240 x still_s x 1.1 fits what is left of J12_BUDGET_S, else
#       'tt_skipped estimate_min=.. est_credits=..' (98 credits/h); true-displacement shingle roof; owner_check.py asserts render_rtx6000.verify()
#       on every image; eave/valley detail crops
#   J2  deterministic check passes per model (check_passes.py: flat emission, 1 sample, no denoiser, UNDISPLACED mesh): measurement checks,
#       exempt from the profile; displacement silhouette check (<= 1 px)
#   J4  synthetic sensors (Worker P's script, unmodified): measurement inputs, exempt from the profile
#   J3  virtual homes, dataset tier (their 1440 px + samples kept, everything else of the profile) + export_colmap.py, time-budgeted
# Order: gpu_smoke -> env -> main models (J1, J2) -> J4 -> J3 -> the OFFICE bundle if given (its own zip, swappable at launch).
#
#   render_chain.sh CHAIN_ID [--dry-run]
#
# Env (set by the launcher, see GPU_JOB.md):
#   BUNDLE_URL, BUNDLE_SHA256               the main chain bundle (kit + Sioux Falls + the studio-model check variants)
#   OFFICE_BUNDLE_URL, OFFICE_BUNDLE_SHA256 the office bundle (own zip, chain.json + models/o1); optional: without it the chain ends
#                                           with 'office: pending' and can be re-run with OFFICE_ONLY=1 and the URL, same box
#   OFFICE_ONLY=1                           skip main models, J3 and J4; run only the office bundle (the venv and code are cached)
#   PUT_JSON                                {"checks.zip","media.zip","vh_a.zip".."vh_d.zip","j4.zip","office_checks.zip","office_media.zip"}: presigned PUT URLs
#   PUT_HEADERS ('|'-separated extra headers)   RL_ROOT (/workspace/rl)   CODE (RL_ROOT/code: Blender-Suite)   DEVICE (gpu|cpu)   DRY_RUN=1
#   SEEDS (J3 seeds, default 1..24, capped by 3 per vh_ slot)   J3_MAX_S (2700)   J4_BUDGET_S (600)   TOTAL_CAP_S (4500)   J3_PAR (2)
#   J3_SAMPLES (64: the virtual homes' own; dataset tier)   J3_JPEG (1)   SKIP_SMOKE=1 (rehearsal)   RTX6000_HEAVY=1 (2048 samples)   TT_REMAIN_CAP (test: seconds)   TT_FORCE=1 (turntable without the budget check, still under TOTAL_CAP_S)   ONLY_MODELS="m1"   J12_BUDGET_S (1500)   SKIP_J1 / SKIP_J2 / SKIP_J3 / SKIP_J4 = 1   UPLOAD_ONLY=1
#   OWNER_DISPLACEMENT (1)   OWNER_DICING_PX (1.0)   SKIP_CROPS=1   RENDER_ARGS (CPU rehearsal only)   J2_ARGS   J3_ARGS   RTX6000_ALLOW_CPU=1 (rehearsal only, never on the box)
#
# Polling like gpu_job.sh: logs/<CHAIN_ID>.status gets one line per stage event and a progress line at least every 30 s while the
# output grows (silence = stall); out/<CHAIN_ID>/DONE.marker or FAIL.marker ends it (stop the box).
# Time: J3 gets what is left of TOTAL_CAP_S after the reserved J4, office and results time (never more than J3_MAX_S).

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
RD_ORIG="$CODE/property-model-pipeline/scripts/blender/render_demo.py"
VH="${VH:-$CODE/virtual-homes}"
KIT="$IN/bundle/kit"
SEEDS="${SEEDS:-1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24}"
NSLOT="$(python3 -I -c 'import json,sys
try: d=json.load(open(sys.argv[1]))
except Exception: d={}
print(sum(1 for k in d if k.startswith("vh_") and k.endswith(".zip")))' "${PUT_JSON:-/dev/null}" 2>/dev/null || echo 0)"
if [ "${NSLOT:-0}" -gt 0 ]; then SEEDS="$(echo $SEEDS | tr ' ' '\n' | head -n $((NSLOT * 3)) | tr '\n' ' ')"; fi
J12_BUDGET_S="${J12_BUDGET_S:-1500}"; J3_MAX_S="${J3_MAX_S:-2700}"; J4_BUDGET_S="${J4_BUDGET_S:-600}"; TOTAL_CAP_S="${TOTAL_CAP_S:-4500}"
J3_PAR="${J3_PAR:-2}"; J3_SAMPLES="${J3_SAMPLES:-64}"; J3_JPEG="${J3_JPEG:-1}"; OFFICE_ONLY="${OFFICE_ONLY:-0}"
T0=$(date +%s); CURRENT=init; LOCKED=0; HB_PID=""
mkdir -p "$OUT" "$SLOG" "$IN" "$LOGS"
export PATH="$HOME/.local/bin:$PATH"
export RENDER_DEMO_ORIG="$RD_ORIG" VH OWNER_DISPLACEMENT="${OWNER_DISPLACEMENT:-1}" OWNER_DICING_PX="${OWNER_DICING_PX:-1.0}"

status() { local line; line="$(date -u +%Y-%m-%dT%H:%M:%SZ) +$(( $(date +%s) - T0 ))s $1 $2"; echo "$line" >> "$STATUS"; echo "$line"; case "$1" in progress|job) ;; *) echo "$1" > "$OUT/.stage" 2>/dev/null ;; esac; }
kv() { printf '%s=%s\n' "$1" "$2"; }
redact() { local u="$1"; [[ "$u" == *\?* ]] && echo "${u%%\?*}?<signature>" || echo "$u"; }
plan() { echo "PLAN $1: $2" | tee -a "$OUT/plan.txt"; }
sig() { find "$OUT" "$RL_ROOT/out" -maxdepth 6 -type f -printf '%s\n' 2>/dev/null | awk '{n++; s+=$1} END {printf "%d files %d KB", n, s/1024}'; }
heartbeat() { local last=""; while sleep 30; do local s; s="$(sig)"; if [ "$s" != "$last" ]; then status "$(cat "$OUT/.stage" 2>/dev/null || echo "$CURRENT")" "progress $s"; last="$s"; fi; done; }
stop_hb() { [ -n "$HB_PID" ] && kill "$HB_PID" 2>/dev/null; HB_PID=""; }

fail() {
  local st="$1" why="$2"
  stop_hb
  { kv stage "$st"; kv reason "$why"; kv time "$(date -u +%FT%TZ)"; kv elapsed_s "$(( $(date +%s) - T0 ))"; kv dry_run "$DRY"
    echo "--- last lines of logs/$ID/$st.log"; tail -n 20 "$SLOG/$st.log" 2>/dev/null | cut -c1-300; } > "$OUT/FAIL.marker.part"
  status "$st" "FAIL: $why"
  pkill -P $$ 2>/dev/null
  [ "$DRY" = 1 ] || { build_results main >/dev/null 2>&1; build_results office >/dev/null 2>&1; upload_all >/dev/null 2>&1; }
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
  for m in DONE.marker FAIL.marker timings.json plan.txt; do [ -e "$OUT/$m" ] && { mkdir -p "$HIST"; mv -f "$OUT/$m" "$HIST/"; }; done
  [ "$OFFICE_ONLY" = 1 ] || { [ -e "$OUT/results" ] && { mkdir -p "$HIST"; mv -f "$OUT/results" "$HIST/"; }; }
else
  for m in DONE.marker FAIL.marker; do [ -e "$OUT/$m" ] && { mkdir -p "$HIST"; mv -f "$OUT/$m" "$HIST/"; }; done
fi
status job "start id=$ID dry_run=$DRY device=$DEVICE office_only=$OFFICE_ONLY upload_only=${UPLOAD_ONLY:-0} pid=$$"

# ------------------------------------------------------------------------------ helpers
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
cfg() { python3 -I - "$1/chain.json" "$2" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); v = d
for part in sys.argv[2].split("."):
    v = v.get(part) if isinstance(v, dict) else None
if isinstance(v, bool): print(1 if v else 0)
elif isinstance(v, list): print(" ".join(str(x) for x in v))
elif v is None: print("")
else: print(v)
PY
}

fetch_bundle() {   # fetch_bundle NAME URL SHA DEST : download, sha256, unzip, SHA256SUMS
  local name="$1" url="$2" sha="$3" dest="$4"
  if [ "$DRY" = 1 ]; then
    plan "$name" "curl -fsSL -o $IN/$name.zip $(redact "$url") && sha256 ${sha:-<none>} && unzip -> $dest"
    case "$url" in file://*|/*) rm -rf "$dest" "$IN/_x"; python3 -I -m zipfile -e "${url#file://}" "$IN/_x/" && mv "$IN/_x"/*/ "$dest" ;; esac
    return 0
  fi
  [ -n "$url" ] || return 1
  rm -rf "$dest" "$IN/$name.zip" "$IN/_x"
  case "$url" in
    file://*) cp "${url#file://}" "$IN/$name.zip" ;;
    /*) cp "$url" "$IN/$name.zip" ;;
    *) curl -fsSL --retry 3 --retry-delay 5 --connect-timeout 20 --max-time 900 -o "$IN/$name.zip" "$url" > "$SLOG/$name.log" 2>&1 ;;
  esac || fail "$name" "bundle download failed ($(redact "$url"))"
  if [ -n "$sha" ] && [ "$(sha256sum "$IN/$name.zip" | cut -d' ' -f1)" != "$sha" ]; then fail "$name" "bundle sha256 differs from the expected one (a stale cached copy? wait a few minutes and start again)"; fi
  python3 -I -m zipfile -e "$IN/$name.zip" "$IN/_x/" >> "$SLOG/$name.log" 2>&1 || fail "$name" "bundle unzip failed"
  local top; top="$(ls "$IN/_x" | head -1)"
  mv "$IN/_x/$top" "$dest" || fail "$name" "bundle has no folder"
  rm -rf "$IN/_x"
  [ -f "$dest/chain.json" ] || fail "$name" "no chain.json in the bundle"
  ( cd "$dest" && sha256sum -c SHA256SUMS > "$SLOG/${name}_sha.log" 2>&1 ) || fail "$name" "bundle SHA256SUMS mismatch (see ${name}_sha.log)"
}

# ------------------------------------------------------------------------------ results
build_results() {   # build_results main|office
  mkdir -p "$OUT/results"
  python3 -I - "$OUT" "$LOGS" "$ID" "$J3_JPEG" "$1" <<'PY'
import glob, io, os, sys, zipfile
out, logs, cid, jpeg, part = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] == "1", sys.argv[5]
res = os.path.join(out, "results")
pre = "office_" if part == "office" else ""
pat = "o*" if part == "office" else "m*"
def zopen(name): return zipfile.ZipFile(os.path.join(res, name + ".part"), "w", zipfile.ZIP_DEFLATED, compresslevel=6)
def fin(name): os.replace(os.path.join(res, name + ".part"), os.path.join(res, name))
has = glob.glob(os.path.join(out, "j2", pat)) or glob.glob(os.path.join(out, "j1", pat))
if has:
    z = zopen(pre + "checks.zip")
    for d in glob.glob(os.path.join(out, "j2", pat)):
        for root, _, files in os.walk(d):
            for f in files:
                p = os.path.join(root, f); z.write(p, os.path.relpath(p, out))
    for d in glob.glob(os.path.join(out, "models", pat)):
        for p in glob.glob(os.path.join(d, "*.json")): z.write(p, os.path.relpath(p, out))
    for d in glob.glob(os.path.join(out, "j1", pat)):
        for root, _, files in os.walk(d):
            for f in files:
                if not f.endswith(".mp4"):
                    p = os.path.join(root, f); z.write(p, os.path.relpath(p, out))
    for root, _, files in os.walk(os.path.join(out, "smoke")):
        for f in files:
            p = os.path.join(root, f); z.write(p, os.path.relpath(p, out))
    for name in ("timings.json", "uploads.tsv", "plan.txt", "chain_summary.json", "box.txt", "pins.json"):
        p = os.path.join(out, name)
        if os.path.isfile(p): z.write(p, name)
    st = os.path.join(logs, cid + ".status")
    if os.path.isfile(st): z.write(st, "status.txt")
    for p in sorted(glob.glob(os.path.join(logs, cid, "*.log"))):
        lines = open(p, errors="replace").read().splitlines()[-300:]
        z.writestr("logs/" + os.path.basename(p), "\n".join(lines) + "\n")
    z.close(); fin(pre + "checks.zip")
    z = zopen(pre + "media.zip")
    for d in glob.glob(os.path.join(out, "j1", pat)):
        for p in glob.glob(os.path.join(d, "media", "*.mp4")): z.write(p, os.path.relpath(p, out), compress_type=zipfile.ZIP_STORED)
    z.close(); fin(pre + "media.zip")
if part == "main":
    d4 = os.path.join(out, "j4")
    if os.path.isdir(d4) and os.listdir(d4):
        z = zopen("j4.zip")
        for root, _, files in os.walk(d4):
            for f in files:
                p = os.path.join(root, f)
                z.write(p, os.path.relpath(p, out), compress_type=zipfile.ZIP_STORED if f.endswith((".png", ".npy")) else zipfile.ZIP_DEFLATED)
        z.close(); fin("j4.zip")
    houses = sorted(glob.glob(os.path.join(out, "vh", "house_*")))
    for gi in range(0, len(houses), 3):
        name = "vh_%s.zip" % "abcdefgh"[gi // 3]
        z = zopen(name)
        for hd in houses[gi:gi + 3]:
            base = os.path.basename(hd)
            for root, _, files in os.walk(hd):
                if "/colmap/images" in root.replace("\\", "/") or "_raw" in root: continue
                for f in files:
                    p = os.path.join(root, f); arc = os.path.join(base, os.path.relpath(p, hd))
                    if jpeg and f.endswith(".png") and "/renders/" in p.replace("\\", "/"):
                        from PIL import Image
                        b = io.BytesIO(); Image.open(p).convert("RGB").save(b, "JPEG", quality=93, subsampling=0)
                        z.writestr(arc[:-4] + ".jpg", b.getvalue(), compress_type=zipfile.ZIP_STORED)
                    else:
                        z.write(p, arc, compress_type=zipfile.ZIP_STORED if f.endswith((".png", ".jpg")) else zipfile.ZIP_DEFLATED)
        for p in glob.glob(os.path.join(out, "vh", "owner_manifest_seed*.json")):
            z.write(p, "owner/" + os.path.basename(p))
        z.close(); fin(name)
PY
}
upload_all() {
  : > "$OUT/uploads.tsv"
  local f
  for f in "$OUT"/results/*.zip; do [ -e "$f" ] && put_file "$(basename "$f")" "$f"; done
}

# ------------------------------------------------------------------------------ UPLOAD_ONLY
if [ "${UPLOAD_ONLY:-0}" = 1 ]; then
  CURRENT=results; status results "UPLOAD_ONLY: re-sending $OUT/results/*.zip"
  ls "$OUT"/results/*.zip > /dev/null 2>&1 || fail results "UPLOAD_ONLY=1 but $OUT/results has no zips"
  upload_all
  failed_up="$(awk -F'\t' '$2=="failed"{print $1}' "$OUT/uploads.tsv" | paste -sd, -)"
  { kv status done; kv id "$ID"; kv upload_only 1; kv uploads_failed "${failed_up:-none}"; kv uploads "$(awk -F'\t' '{print $1":"$2}' "$OUT/uploads.tsv" | paste -sd, -)"; kv time "$(date -u +%FT%TZ)"; } > "$OUT/DONE.marker"
  status job "DONE.marker written (UPLOAD_ONLY, failed: ${failed_up:-none}); stop the box"
  exit 0
fi

# ------------------------------------------------------------------------------ 1. main bundle + pins
CURRENT=bundle; status bundle start
if [ "$DRY" != 1 ]; then [ -n "${BUNDLE_URL:-}" ] || fail bundle "BUNDLE_URL is not set"; fi
fetch_bundle bundle "${BUNDLE_URL:-}" "${BUNDLE_SHA256:-}" "$IN/bundle"
status bundle "ok $(redact "${BUNDLE_URL:-dry}")"
# the Blender-Suite scripts that run unmodified must be the ones the bundle was rehearsed with
PINS_OK=1
python3 -I - "$IN/bundle/chain.json" "$CODE" "$OUT/pins.json" > "$SLOG/pins.log" 2>&1 <<'PY' || PINS_OK=0
import hashlib, json, os, sys
d = json.load(open(sys.argv[1])); code = sys.argv[2]
pins = d.get("pins") or {}
rows, bad = {}, []
for rel, want in pins.get("files", {}).items():
    p = os.path.join(code, rel)
    got = hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.exists(p) else None
    rows[rel] = {"want": want, "got": got, "ok": got == want}
    if got != want: bad.append(rel)
json.dump({"blender_suite_commit_expected": pins.get("blender_suite_commit"), "files": rows, "ok": not bad}, open(sys.argv[3], "w"), indent=1)
print("pinned Blender-Suite scripts:", "all match" if not bad else "DIFFER: " + ", ".join(bad))
sys.exit(1 if bad else 0)
PY
if [ "$DRY" != 1 ] && [ "$PINS_OK" = 0 ]; then fail bundle "Blender-Suite scripts differ from the pinned ones ($(tail -1 "$SLOG/pins.log"))"; fi
[ "$DRY" = 1 ] || status bundle "$(tail -1 "$SLOG/pins.log")"
[ "$DRY" = 1 ] || { [ -d "$CODE/property-model-pipeline/scripts/gpu" ] || fail bundle "Blender-Suite checkout missing at $CODE"; }
mkdir -p "$OUT/j1" "$OUT/j2" "$OUT/models" "$OUT/vh" "$OUT/j4"
[ "$DRY" = 1 ] || { heartbeat & HB_PID=$!; }

# ------------------------------------------------------------------------------ gpu_smoke (first paid stage) and env
APT_PKGS=(libxrender1 libxxf86vm1 libxfixes3 libxi6 libxkbcommon0 libsm6 libgl1 libegl1 libglib2.0-0 libx11-6 libxext6 ffmpeg curl ca-certificates xz-utils)
BL_VER=5.3.0; BL_BASE="https://download.blender.org/release/Blender5.3"; BL_TAR="blender-$BL_VER-linux-x64.tar.xz"
BL_DIR="$RL_ROOT/blender"; BL="$BL_DIR/blender-$BL_VER-linux-x64/blender"
export UV_PYTHON_INSTALL_DIR="${UV_PYTHON_INSTALL_DIR:-$RL_ROOT/uv/python}" UV_CACHE_DIR="${UV_CACHE_DIR:-$RL_ROOT/uv/cache}"
if [ "$OFFICE_ONLY" != 1 ]; then
  CURRENT=gpu_smoke; status gpu_smoke "start (Blender $BL_VER CLI + test_rtx6000 --gpu)"
  if [ "$DRY" = 1 ]; then
    plan gpu_smoke "apt-get install ${APT_PKGS[*]}; curl $BL_BASE/$BL_TAR + $BL_TAR.sha256 -> sha256 check -> tar -xf into $BL_DIR; $BL --version; BLENDER=$BL python3 $KIT/test_rtx6000/run_tests.py $RL_ROOT/smoke --gpu"
  elif [ "${SKIP_SMOKE:-0}" = 1 ]; then
    status gpu_smoke "skipped (SKIP_SMOKE=1: rehearsal only)"
  else
    (
      need_apt=0
      for lib in libXrender.so.1 libxkbcommon.so.0 libSM.so.6 libEGL.so.1 libXi.so.6; do ldconfig -p 2>/dev/null | grep -q "$lib" || need_apt=1; done
      command -v xz >/dev/null && command -v ffmpeg >/dev/null || need_apt=1
      if [ "$need_apt" = 1 ]; then
        mkdir -p "$RL_ROOT/apt/partial"
        apt-get -o DPkg::Lock::Timeout=600 -o "Dir::Cache::archives=$RL_ROOT/apt" update -qq && DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=600 -o "Dir::Cache::archives=$RL_ROOT/apt" install -y -qq "${APT_PKGS[@]}" || { echo "apt-get failed"; exit 11; }
      fi
      nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader || { echo "no GPU visible"; exit 12; }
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
      BLENDER="$BL" python3 "$KIT/test_rtx6000/run_tests.py" "$RL_ROOT/smoke" --gpu
    ) > "$SLOG/gpu_smoke.log" 2>&1
    rc=$?
    mkdir -p "$OUT/smoke"; cp "$SLOG/gpu_smoke.log" "$OUT/smoke/"; find "$RL_ROOT/smoke" -name "*.json" -size -2M -exec cp --parents {} "$OUT/smoke/" \; 2>/dev/null
    if [ "$rc" -ne 0 ] || grep -q "^FAIL" "$SLOG/gpu_smoke.log"; then fail gpu_smoke "the OptiX smoke test failed (rc $rc): $(grep -E '^FAIL|failed|mismatch|no GPU' "$SLOG/gpu_smoke.log" | head -3 | tr '\n' ' ' | cut -c1-240)"; fi
    status gpu_smoke "ok: $(grep -c '^PASS' "$SLOG/gpu_smoke.log") checks PASS; $(grep -h 'Blender 5' "$SLOG/gpu_smoke.log" | head -1 | cut -c1-60); $(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)"
  fi
  CURRENT=env; status env start
  if [ "$DRY" = 1 ]; then
    plan env "pip install uv; uv venv -p 3.13 $VENV; uv pip install bpy==5.3.0 numpy pillow shapely scipy (reused when it imports); nvidia-smi -> box.txt"
  elif [ "${SKIP_ENV:-0}" = 1 ]; then
    status env "skipped (SKIP_ENV=1: rehearsal only)"
  else
    (
      command -v uv >/dev/null || pip install -q uv || { echo "no uv"; exit 21; }
      if ! "$PY" -c 'import bpy, numpy, PIL, shapely, scipy' 2>/dev/null; then
        [ -x "$PY" ] || uv venv -q -p 3.13 "$VENV" || { echo "uv venv failed"; exit 22; }
        uv pip install -q -p "$PY" "bpy==5.3.0" numpy pillow shapely scipy || { echo "pip install bpy failed"; exit 23; }
      fi
      "$PY" -c 'import bpy; print("bpy", bpy.app.version_string)'
      { printf 'gpu=%s\n' "$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)"; printf 'cores=%s\n' "$(nproc)"; } > "$OUT/box.txt"
    ) > "$SLOG/env.log" 2>&1 || fail env "environment setup failed ($(tail -1 "$SLOG/env.log" | cut -c1-120))"
    status env "ok ($(tail -1 "$SLOG/env.log" | cut -c1-60))"
  fi
fi

# ------------------------------------------------------------------------------ models: J1 + J2
J1_FAILED=""; J2_FAILED=""; SKIPPED=""; J12_S=0; TT_SKIPPED=""
process_models() {   # process_models BUNDLE_DIR LABEL
  local BD="$1" LBL="$2" MODELS M MID BEAUTY CHECK MD rc J12_START
  MODELS="$(cfg "$BD" models_order)"
  [ "$DRY" = 1 ] && [ -z "$MODELS" ] && MODELS="m1"
  if [ -n "${ONLY_MODELS:-}" ] && [ "$LBL" = main ]; then       # e.g. ONLY_MODELS="m1": a re-render of the beauty model only (the check variants are not redone)
    NEWM=""; for M in $MODELS; do case " $ONLY_MODELS " in *" $M "*) NEWM="$NEWM $M";; esac; done; MODELS="$NEWM"
  fi
  J12_START=$(date +%s)
  for M in $MODELS; do
    MID="$(cfg "$BD" models.$M.id)"; BEAUTY="$(cfg "$BD" models.$M.beauty)"; CHECK="$(cfg "$BD" models.$M.check)"
    MD="$BD/models/$M"
    if [ "$DRY" != 1 ] && [ $(( $(date +%s) - J12_START )) -ge "$J12_BUDGET_S" ]; then SKIPPED="$SKIPPED $M"; status "j12" "SKIP $M: J1+J2 budget ${J12_BUDGET_S}s used"; continue; fi
    if [ "$BEAUTY" = 1 ] && [ "${SKIP_J1:-0}" != 1 ]; then
      CURRENT="j1_$M"; status "j1_$M" "start ($LBL; rtx6000/1 beauty tier, OptiX only, displaced roof)"
      if [ "$DRY" = 1 ]; then
        plan "j1_$M" "zip model_site.blend + render_job.json -> $IN/$MID.zip; RENDER_DEMO=$KIT/render_demo_owner.py RENDER_DEMO_ORIG=$RD_ORIG BUNDLE_URL=file://$IN/$MID.zip SKIP_SPLAT=1 DEVICE=gpu bash $GPU_JOB $MID; owner_check.py; detail_crops.py"
        RENDER_DEMO="$KIT/render_demo_owner.py" BUNDLE_URL="file://$IN/$MID.zip" SKIP_SPLAT=1 DRY_RUN=1 RL_ROOT="$RL_ROOT" bash "$GPU_JOB" "$MID" > "$SLOG/j1_$M.log" 2>&1 || status "j1_$M" "dry gpu_job.sh failed: $(tail -2 "$SLOG/j1_$M.log" | tr '\n' ' ')"
        grep -h '^PLAN \(stills\|turntable\)' "$SLOG/j1_$M.log" | cut -c1-260 | head -2
      else
        python3 -I - "$MD" "$IN/$MID.zip" "$MID" <<'PY' || fail "j1_$M" "could not build the J1 sub-bundle"
import os, sys, zipfile
md, out, mid = sys.argv[1:4]
with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
    for n in ("model_site.blend", "render_job.json"):
        z.write(os.path.join(md, n), f"{mid}/{n}")
PY
        # 1) stills first, straight through render_demo_owner.py into the directory gpu_job.sh will use (render_demo skips frames that exist)
        RD_OUT="$RL_ROOT/out/$MID/render"; mkdir -p "$RD_OUT" "$OUT/j1/$M"
        "$PY" "$KIT/render_demo_owner.py" "$MD/model_site.blend" "$RD_OUT" --job "$MD/render_job.json" --device "$DEVICE" --only stills ${RENDER_ARGS:-} > "$SLOG/j1_${M}_stills.log" 2>&1
        rc=$?
        if [ "$rc" = 4 ] || grep -q "NO OPTIX GPU" "$SLOG/j1_${M}_stills.log"; then fail "j1_$M" "no OptiX GPU: the owner's profile is OptiX only"; fi
        if [ "$rc" -ne 0 ]; then
          J1_FAILED="$J1_FAILED $M"; status "j1_$M" "FAIL stills rc=$rc (continuing): $(tail -2 "$SLOG/j1_${M}_stills.log" | tr '\n' ' ' | cut -c1-200)"
        else
          # 2) the turntable policy: 240 x seconds-per-still x 1.1 must fit what is left of J12_BUDGET_S; never lower frames or quality
          read -r STILL_S TT_FRAMES_N <<<"$("$PY" - "$RD_OUT/owner_manifest_stills.json" "$MD/render_job.json" <<'PY'
import json, sys
m = json.load(open(sys.argv[1])); secs = [i["seconds"] for i in m["images"] if i.get("seconds")]
j = json.load(open(sys.argv[2])); n = int((j.get("turntable") or {}).get("frames", 240))
print(round(sum(secs) / len(secs), 2) if secs else 0, n)
PY
)"
          TT_EST_S="$(awk -v s="$STILL_S" -v n="$TT_FRAMES_N" 'BEGIN{printf "%d", n * s * 1.1}')"
          REMAIN=$(( J12_BUDGET_S - ($(date +%s) - J12_START) )); [ -n "${TT_REMAIN_CAP:-}" ] && [ "$TT_REMAIN_CAP" -lt "$REMAIN" ] && REMAIN="$TT_REMAIN_CAP"
          status "j1_$M" "stills done: ${STILL_S} s per still; turntable estimate ${TT_FRAMES_N} x ${STILL_S} x 1.1 = $(( TT_EST_S / 60 )) min against ${REMAIN} s left of the J1+J2 budget"
          TT_GO=0
          if [ "$TT_EST_S" -le "$REMAIN" ]; then TT_GO=1
          elif [ "${TT_FORCE:-0}" = 1 ]; then                # explicit opt-in: no J1+J2 budget check, but never past TOTAL_CAP_S (office + results time stay reserved)
            TT_ROOM=$(( TOTAL_CAP_S - ($(date +%s) - T0) - 300 - $([ -n "${OFFICE_BUNDLE_URL:-}" ] && echo 900 || echo 0) ))
            if [ "$TT_EST_S" -le "$TT_ROOM" ]; then TT_GO=1; status "j1_$M" "TT_FORCE=1: turntable ${TT_EST_S}s forced (J1+J2 budget ignored; ${TT_ROOM}s left under TOTAL_CAP_S)"
            else status "j1_$M" "TT_FORCE=1 but the turntable (${TT_EST_S}s) does not fit TOTAL_CAP_S (${TT_ROOM}s left after the reserves): skipped"; fi
          fi
          if [ "$TT_GO" = 1 ]; then
            RENDER_DEMO="$KIT/render_demo_owner.py" BUNDLE_URL="file://$IN/$MID.zip" SKIP_SPLAT=1 RL_ROOT="$RL_ROOT" DEVICE="$DEVICE" PUT_JSON="" \
              PUT_STILLS="" PUT_MP4="" PUT_RESULTS="" TT_SIZE="${TT_SIZE:-}" RENDER_ARGS="${RENDER_ARGS:-}" \
              bash "$GPU_JOB" "$MID" > "$SLOG/j1_$M.log" 2>&1
            rc=$?
            if [ "$rc" -eq 0 ] && [ -f "$RL_ROOT/out/$MID/DONE.marker" ]; then
              cp -r "$RL_ROOT/out/$MID/media" "$OUT/j1/$M/" 2>/dev/null
              cp "$RL_ROOT/out/$MID/timings.json" "$RL_ROOT/out/$MID/qa.json" "$RL_ROOT/out/$MID/encode.json" "$OUT/j1/$M/" 2>/dev/null
              cp "$RL_ROOT/out/$MID/render/timings.json" "$OUT/j1/$M/render_timings.json" 2>/dev/null
            else
              J1_FAILED="$J1_FAILED $M(turntable)"; status "j1_$M" "FAIL turntable/encode rc=$rc (continuing): $(head -3 "$RL_ROOT/out/$MID/FAIL.marker" 2>/dev/null | tr '\n' ' ')"
            fi
          else
            TT_EST_MIN="$(awk -v s="$TT_EST_S" 'BEGIN{printf "%.0f", s/60}')"; TT_CREDITS="$(awk -v s="$TT_EST_S" 'BEGIN{printf "%.0f", s/3600*98}')"
            TT_SKIPPED="$TT_SKIPPED $M"
            status "j1_$M" "tt_skipped estimate_min=${TT_EST_MIN} est_credits=${TT_CREDITS} (240 frames at the full profile do not fit; frames and quality are not lowered)"
            printf '{"model": "%s", "still_seconds": %s, "frames": %s, "estimate_min": %s, "est_credits": %s, "credits_per_hour": 98, "remaining_budget_s": %s}\n' \
              "$M" "$STILL_S" "$TT_FRAMES_N" "$TT_EST_MIN" "$TT_CREDITS" "$REMAIN" > "$OUT/j1/$M/tt_skipped.json"
            mkdir -p "$OUT/j1/$M/media"
            for f in hero_street aerial_34 top_down; do [ -f "$RD_OUT/stills/$f.jpg" ] && cp "$RD_OUT/stills/$f.jpg" "$OUT/j1/$M/media/"; [ -f "$RD_OUT/stills/$f.png" ] && cp "$RD_OUT/stills/$f.png" "$OUT/j1/$M/media/${f}_16bit.png"; done
            cp "$RD_OUT/timings.json" "$OUT/j1/$M/render_timings.json" 2>/dev/null
          fi
          cp "$RD_OUT/"owner_manifest_*.json "$OUT/j1/$M/" 2>/dev/null
          cp "$RL_ROOT/out/$MID/box.txt" "$OUT/box.txt" 2>/dev/null
          if "$PY" "$KIT/owner_check.py" "$OUT/j1/$M/"owner_manifest_*.json --out "$OUT/j1/$M/settings_check.json" > "$SLOG/owner_check_$M.log" 2>&1; then
            status "j1_$M" "ok; settings check PASS ($(head -1 "$SLOG/owner_check_$M.log" | cut -c1-120))"
          else
            J1_FAILED="$J1_FAILED $M(settings)"; status "j1_$M" "SETTINGS CHECK FAILED: $(head -4 "$SLOG/owner_check_$M.log" | tr '\n' ' ' | cut -c1-240)"
          fi
          CURRENT="crops_$M"; status "crops_$M" start
          if [ "${SKIP_CROPS:-0}" = 1 ]; then status "crops_$M" "skipped (SKIP_CROPS=1)"
          elif "$PY" "$KIT/detail_crops.py" "$MD/model_site.blend" "$MD/facets.json" "$OUT/j1/$M/crops" > "$SLOG/crops_$M.log" 2>&1 \
             && "$PY" "$KIT/owner_check.py" "$OUT/j1/$M/crops/owner_manifest_crops.json" --out "$OUT/j1/$M/crops/settings_check.json" >> "$SLOG/crops_$M.log" 2>&1; then
            status "crops_$M" "ok (eave + valley close-ups)"
          else
            status "crops_$M" "FAIL (continuing): $(tail -2 "$SLOG/crops_$M.log" | tr '\n' ' ' | cut -c1-200)"
          fi
        fi
      fi
    fi
    if [ "$CHECK" = 1 ] && [ "${SKIP_J2:-0}" != 1 ]; then
      CURRENT="j2_$M"; status "j2_$M" "start (UNDISPLACED mesh, flat emission, 1 sample, no denoiser)"
      mkdir -p "$OUT/j2/$M" "$OUT/models/$M"
      cp "$MD"/*.json "$OUT/models/$M/" 2>/dev/null
      if [ "$DRY" = 1 ]; then
        plan "j2_$M" "$PY $KIT/check_passes.py $MD/model_site.blend $MD/check_spec.json $OUT/j2/$M --device $DEVICE ${J2_ARGS:-}; displacement_check.py (beauty models)"
      else
        "$PY" "$KIT/check_passes.py" "$MD/model_site.blend" "$MD/check_spec.json" "$OUT/j2/$M" --device "$DEVICE" ${J2_ARGS:-} > "$SLOG/j2_$M.log" 2>&1
        rc=$?
        if [ "$rc" = 4 ]; then fail "j2_$M" "no GPU visible to Cycles (check_passes exit 4)"; fi
        if [ "$rc" -ne 0 ] && [ "$DEVICE" = gpu ]; then
          status "j2_$M" "GPU attempt failed rc=$rc ($(tail -1 "$SLOG/j2_$M.log" | cut -c1-120)); retrying on CPU (checks are 1-sample flat colour)"
          cp "$SLOG/j2_$M.log" "$SLOG/j2_${M}_gpu_attempt.log"
          "$PY" "$KIT/check_passes.py" "$MD/model_site.blend" "$MD/check_spec.json" "$OUT/j2/$M" --device cpu ${J2_ARGS:-} > "$SLOG/j2_$M.log" 2>&1
          rc=$?
        fi
        if [ "$rc" -ne 0 ]; then J2_FAILED="$J2_FAILED $M"; status "j2_$M" "FAIL rc=$rc: $(tail -2 "$SLOG/j2_$M.log" | tr '\n' ' ' | cut -c1-200)"
        else
          status "j2_$M" "ok $(grep -h 'device' "$SLOG/j2_$M.log" | head -1 | cut -c1-120)"
          if [ "$BEAUTY" = 1 ]; then
            if "$PY" "$KIT/displacement_check.py" "$MD/model_site.blend" "$MD/check_spec.json" "$OUT/j2/$M/displacement" --device "$DEVICE" > "$SLOG/dispchk_$M.log" 2>&1; then
              status "j2_$M" "displacement silhouette check PASS ($(tail -1 "$SLOG/dispchk_$M.log" | cut -c1-150))"
            else
              status "j2_$M" "DISPLACEMENT SILHOUETTE CHECK FAILED/ERROR: $(tail -1 "$SLOG/dispchk_$M.log" | cut -c1-200)"
            fi
          fi
        fi
      fi
    fi
  done
  J12_S=$(( J12_S + $(date +%s) - J12_START ))
  status j12 "$LBL: J1+J2 done in $(( $(date +%s) - J12_START ))s (budget ${J12_BUDGET_S}s) j1_failed:${J1_FAILED:- none} j2_failed:${J2_FAILED:- none} skipped:${SKIPPED:- none}"
}

if [ "$OFFICE_ONLY" != 1 ]; then
  process_models "$IN/bundle" main
  if [ "$DRY" != 1 ] && [ "${SKIP_J2:-0}" != 1 ] && [ -n "$J2_FAILED" ] && [ "$(echo $(cfg "$IN/bundle" models_order) | wc -w)" -eq "$(echo $J2_FAILED | wc -w)" ]; then fail j2 "every check pass failed"; fi
fi

# ------------------------------------------------------------------------------ J4 synthetic sensors
J4_OK=""; J4_FAILED=""
J4_SCRIPT="$KIT/j4/handoffs/precision-6in/j4_synthetic_sensor.py"
if [ "$OFFICE_ONLY" != 1 ] && [ "${SKIP_J4:-0}" != 1 ]; then
  CURRENT=j4
  if [ -f "$J4_SCRIPT" ] || [ "$DRY" = 1 ]; then
    J4_HOUSES="${J4_HOUSES:-$(cfg "$IN/bundle" j4.houses | grep . || echo 24)}"; J4_CHUNK="${J4_CHUNK:-4}"; J4_PAR="${J4_PAR:-2}"; J4_SAMPLES="${J4_SAMPLES:-128}"
    J4_DEV="$([ "$DEVICE" = gpu ] && echo GPU || echo CPU)"
    status j4 "start budget ${J4_BUDGET_S}s houses 0..$((J4_HOUSES - 1)) in chunks of $J4_CHUNK, $J4_PAR at a time, ${J4_SAMPLES} samples, DSM variants mean,max,tin (Worker P's j4_synthetic_sensor.py, unmodified)"
    if [ "$DRY" = 1 ]; then
      plan j4 "for first in 0 $J4_CHUNK ..: $PY $J4_SCRIPT --out $OUT/j4 --first F --count $J4_CHUNK --samples $J4_SAMPLES --device $J4_DEV"
    else
      J4_START=$(date +%s); set +u; declare -A J4P
      f=0
      while [ "$f" -lt "$J4_HOUSES" ] || [ "${#J4P[@]}" -gt 0 ]; do
        for k in "${!J4P[@]}"; do
          if ! kill -0 "${J4P[$k]}" 2>/dev/null; then
            wait "${J4P[$k]}" 2>/dev/null; rc=$?
            if [ "$rc" = 0 ]; then J4_OK="$J4_OK $k"; status "j4_$k" "ok (4 houses from $k)"; else J4_FAILED="$J4_FAILED $k"; status "j4_$k" "FAIL rc=$rc: $(tail -1 "$SLOG/j4_$k.log" | cut -c1-150)"; fi
            unset "J4P[$k]"
          fi
        done
        if [ "$f" -lt "$J4_HOUSES" ] && [ "${#J4P[@]}" -lt "$J4_PAR" ] && [ $(( $(date +%s) - J4_START )) -lt "$J4_BUDGET_S" ]; then
          n=$(( J4_HOUSES - f < J4_CHUNK ? J4_HOUSES - f : J4_CHUNK ))
          status "j4_$f" "start houses $f..$((f + n - 1))"
          "$PY" "$J4_SCRIPT" --out "$OUT/j4" --first "$f" --count "$n" --samples "$J4_SAMPLES" --device "$J4_DEV" > "$SLOG/j4_$f.log" 2>&1 & J4P[$f]=$!
          f=$((f + n)); continue
        elif [ "$f" -lt "$J4_HOUSES" ] && [ $(( $(date +%s) - J4_START )) -ge "$J4_BUDGET_S" ]; then
          status j4 "budget ${J4_BUDGET_S}s used: no new chunk after house $((f - 1))"; f="$J4_HOUSES"
        fi
        sleep 2
      done
      set -u
    fi
    status j4 "done chunks ok:${J4_OK:- none} failed:${J4_FAILED:- none}; houses written: $(ls -d "$OUT"/j4/h* 2>/dev/null | wc -l)"
  else
    status j4 "SKIPPED: no kit/j4 in the bundle"
  fi
fi

# ------------------------------------------------------------------------------ J3 virtual homes
SEEDS_DONE=""; SEEDS_FAILED=""
run_seed() {
  local n="$1" h; h="$(printf 'house_%03d' "$n")"
  local log="$SLOG/seed_$n.log"
  echo "$(date +%s)" > "$OUT/vh/.seed_$n.start"
  "$PY" "$KIT/make_house_owner.py" --seed "$n" --out "$OUT/vh" --long-side 1440 --samples "$J3_SAMPLES" --device "$DEVICE" ${J3_ARGS:-} > "$log" 2>&1 \
    && "$PY" "$VH/scripts/export_colmap.py" "$OUT/vh/$h" > "$SLOG/seed_${n}_colmap.log" 2>&1
  local rc=$?
  echo "$(date +%s)" > "$OUT/vh/.seed_$n.end"; echo "$rc" > "$OUT/vh/.seed_$n.rc"
  return $rc
}
J3_BUDGET_S=0
if [ "$OFFICE_ONLY" != 1 ] && [ "${SKIP_J3:-0}" != 1 ]; then
  CURRENT=j3
  # what is left of the whole-job cap after the reserved J4, office and results time
  OFF_RES=0; [ -n "${OFFICE_BUNDLE_URL:-}" ] && OFF_RES=900          # the office stage is reserved only when a bundle is given (v3: pending)
  RESERVE=$(( 300 + OFF_RES ))                                       # J4 already ran (it comes before J3): only the results time is left
  J3_BUDGET_S=$(( TOTAL_CAP_S - ($(date +%s) - T0) - RESERVE )); [ "$J3_BUDGET_S" -gt "$J3_MAX_S" ] && J3_BUDGET_S="$J3_MAX_S"; [ "$J3_BUDGET_S" -lt 120 ] && J3_BUDGET_S=120
  status j3 "start budget ${J3_BUDGET_S}s (cap ${TOTAL_CAP_S}s - used - reserve ${RESERVE}s) seeds ${SEEDS} samples ${J3_SAMPLES} (dataset tier: their own), profile threshold 0.01, par ${J3_PAR}"
  J3_START=$(date +%s); EST=0; SEEDLIST=($SEEDS)
  if [ "$DRY" = 1 ]; then
    for n in "${SEEDLIST[@]:0:3}"; do plan "j3_seed_$n" "$PY $KIT/make_house_owner.py --seed $n --out $OUT/vh --long-side 1440 --samples $J3_SAMPLES --device $DEVICE && $PY $VH/scripts/export_colmap.py $OUT/vh/house_$(printf '%03d' "$n")"; done
  else
    set +u
    declare -A PIDS
    next=0
    reap() {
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
            grep -q "GPU only\|was asked for but Cycles found no GPU" "$SLOG/seed_$n.log" && fail "seed_$n" "no GPU for the virtual homes (the owner's settings are GPU only)"
          fi
          unset "PIDS[$n]"
        fi
      done
    }
    while [ "$next" -lt "${#SEEDLIST[@]}" ] || [ "${#PIDS[@]}" -gt 0 ]; do
      reap
      el=$(( $(date +%s) - J3_START ))
      if [ "$next" -lt "${#SEEDLIST[@]}" ] && [ "${#PIDS[@]}" -lt "$J3_PAR" ]; then
        need=$(( EST > 0 ? EST * 11 / 10 : 0 ))
        if [ "$el" -lt "$J3_BUDGET_S" ] && [ $(( el + need )) -le "$J3_BUDGET_S" ]; then
          n="${SEEDLIST[$next]}"; next=$((next + 1))
          status "seed_$n" start; run_seed "$n" & PIDS[$n]=$!
          continue
        else
          next="${#SEEDLIST[@]}"
        fi
      fi
      sleep 2
      if [ "$el" -gt $(( J3_BUDGET_S + 300 )) ] && [ "${#PIDS[@]}" -gt 0 ]; then
        for n in "${!PIDS[@]}"; do kill "${PIDS[$n]}" 2>/dev/null; pkill -P "${PIDS[$n]}" 2>/dev/null; SEEDS_FAILED="$SEEDS_FAILED $n(budget)"; rm -rf "$OUT/vh/$(printf 'house_%03d' "$n")"; unset "PIDS[$n]"; done
        status j3 "stopped the running seeds: budget ${J3_BUDGET_S}s + 300 s used"
      fi
    done
    set -u
  fi
  status j3 "done seeds ok:${SEEDS_DONE:- none} failed:${SEEDS_FAILED:- none} in $(( $(date +%s) - J3_START ))s"
fi

# ------------------------------------------------------------------------------ office bundle (last, swappable)
OFFICE_STATE="pending (no OFFICE_BUNDLE_URL)"
if [ -n "${OFFICE_BUNDLE_URL:-}" ]; then
  CURRENT=office; status office "start $(redact "$OFFICE_BUNDLE_URL")"
  fetch_bundle office "$OFFICE_BUNDLE_URL" "${OFFICE_BUNDLE_SHA256:-}" "$IN/office"
  status office "bundle ok (chain $(cfg "$IN/office" chain_id), source commit $(cfg "$IN/office" source.commit))"
  if [ "$DRY" != 1 ] && [ -d "$IN/office/kit" ]; then      # kit overlay: scripts fixed after the main bundle was built (the main bundle itself is untouched)
    for f in "$IN/office/kit"/*.py; do [ -e "$f" ] && cp -f "$f" "$KIT/" && status office "kit overlay $(basename "$f") $(sha256sum "$f" | cut -c1-12)"; done
  fi
  process_models "$IN/office" office
  OFFICE_STATE="done ($(cfg "$IN/office" chain_id))"
fi

# ------------------------------------------------------------------------------ results
CURRENT=results; status results start
{
  kv chain "$ID"; kv j1_failed "${J1_FAILED:-none}"; kv j2_failed "${J2_FAILED:-none}"; kv skipped "${SKIPPED:-none}"
  kv seeds_ok "${SEEDS_DONE:-none}"; kv seeds_failed "${SEEDS_FAILED:-none}"; kv j3_budget_s "$J3_BUDGET_S"; kv j4_ok "${J4_OK:-none}"; kv j4_failed "${J4_FAILED:-none}"
  kv tt_skipped "${TT_SKIPPED:-none}"; kv office "$OFFICE_STATE"; kv j12_s "$J12_S"; kv total_s "$(( $(date +%s) - T0 ))"
} > "$OUT/chain_summary.txt"
python3 -I - "$OUT" <<'PY'
import json, os, sys
out = sys.argv[1]
d = dict(l.rstrip("\n").split("=", 1) for l in open(os.path.join(out, "chain_summary.txt")) if "=" in l)
json.dump(d, open(os.path.join(out, "chain_summary.json"), "w"), indent=1)
PY
if [ "$DRY" = 1 ]; then
  plan results "zip checks.zip, media.zip, j4.zip, vh_a.zip.., office_checks.zip, office_media.zip -> $OUT/results/ and PUT each slot"
  : > "$OUT/uploads.tsv"
  for n in checks.zip media.zip j4.zip vh_a.zip vh_b.zip vh_c.zip vh_d.zip office_checks.zip office_media.zip; do put_file "$n" "$OUT/results/$n"; done
else
  build_results main > "$SLOG/results.log" 2>&1 && build_results office >> "$SLOG/results.log" 2>&1 || fail results "results zips could not be built"
  upload_all
fi
status results "ok $(awk -F'\t' '{print $1":"$2}' "$OUT/uploads.tsv" 2>/dev/null | paste -sd, -)"
stop_hb
failed_up="$(awk -F'\t' '$2=="failed"{print $1}' "$OUT/uploads.tsv" 2>/dev/null | paste -sd, -)"
{
  kv status done; kv id "$ID"; kv j1_failed "${J1_FAILED:-none}"; kv j2_failed "${J2_FAILED:-none}"; kv skipped "${SKIPPED:-none}"
  kv seeds_ok "${SEEDS_DONE:-none}"; kv seeds_failed "${SEEDS_FAILED:-none}"; kv j4_ok "${J4_OK:-none}"; kv j4_failed "${J4_FAILED:-none}"; kv tt_skipped "${TT_SKIPPED:-none}"; kv office "$OFFICE_STATE"
  kv uploads_failed "${failed_up:-none}"; kv uploads "$(awk -F'\t' '{print $1":"$2}' "$OUT/uploads.tsv" | paste -sd, -)"
  kv total_s "$(( $(date +%s) - T0 ))"; kv time "$(date -u +%FT%TZ)"; kv dry_run "$DRY"
} > "$OUT/DONE.marker.part"
mv -f "$OUT/DONE.marker.part" "$OUT/DONE.marker"
status job "DONE.marker written (office: $OFFICE_STATE; uploads failed: ${failed_up:-none}); stop the box"
exit 0
