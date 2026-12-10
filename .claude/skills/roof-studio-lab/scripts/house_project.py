#!/usr/bin/env python3
"""Build the Missoula house project in a Roof Studio Lab site folder. Rerunnable: run it again when the final renders or the house body land.

    python3 house_project.py --site SITE [--run RUN] [--renders DIR] [--body body.glb] [--body-note TEXT] [--drone RENDER]

RUN is the folder `roof.py desk` wrote (default: the committed house example, .claude/skills/rooftec-roof-measure/references/office-example).
Without --renders and --body the project ships with placeholders: the report page shows "Render pending" boxes and the card says what is missing.

What it writes under SITE (the Missoula house, 2238 42nd St):
  houses/missoula-house.gltf.json, houses/missoula-house/{roof,detail,aerial}.json|jpg, lab/data/sun-missoula-house.json
        by add_missoula_house.py (the roof model, the measurement the studio's tier label and field-confirm form read)
  houses/missoula-house/drone.jpg   the project thumbnail, 800x600: a studio render of the model from the saved view (node render_drone.js; scripts/house_drone.jpg is the committed one)
  houses/index.json       the house entry with its summary rows READ FROM roof.json (never typed), `report`, `media`, `body`
  houses/missoula-house/report.html   the takeoff report: every number with its label and range, rules, flags, renders, body
  houses/missoula-house/media.json    the render slots (status ready/pending, bytes, caption, label)
  houses/missoula-house/media/*.jpg|mp4   renders, when --renders is given (1600 px JPEG, 300 KB each; crops 1600 px; video re-encoded to fit)
  houses/missoula-house/body.gltf.json    the house body as gzip-packed embedded glTF, when --body is given

--renders DIR looks for hero_street, aerial_34, top_down (png/jpg/jpeg/webp/tif), a crop whose name holds eave and one that holds valley (crop_eave.jpg) and turntable_1080p.mp4.
The 16-bit 4K PNGs never go into the site: they are scaled and compressed to the page budget (test/size.test.mjs) and the originals stay out of git.
The renders are labelled Illustrative: the 3D look only, never a quantity. Nothing here is Measured, so nothing prices.
"""
import argparse
import hashlib
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import add_missoula_house  # noqa: E402
import shrink_site  # noqa: E402

REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
DEFAULT_RUN = os.path.join(REPO, ".claude", "skills", "rooftec-roof-measure", "references", "office-example")
HID = "missoula-house"
LABEL = "2238 42nd St, Missoula"
JOB_NAME = "2238 42nd St, Missoula, MT"
FT = 0.3048

# Render budget, the same numbers as test/size.test.mjs: 1600 px, 300 KB per image, 1.5 MB of images per house.
STILL_PX, STILL_MAX = 1600, 295_000
CROP_PX, CROP_MAX = 1600, 250_000
HOUSE_IMG_MAX = 1_450_000
SITE_MAX = 14_900_000   # the guard is 15 MB decimal; keep a little under it
RENDER_LABEL = "Illustrative: the 3D look only, not a quantity. Every number comes from the measurements in this report, never from an image."
STILLS = [("hero_street", "Street view (rendered)"), ("aerial_34", "Aerial 3/4 view (rendered)"), ("top_down", "Top-down view (rendered)")]
CROPS = [("eave", "Eave detail (rendered crop)"), ("valley", "Valley detail (rendered crop)")]
VIDEO = "turntable_1080p.mp4"
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff")


def normalise_roof_json(path):
    """The roof lane's roof.json says "office" in a few strings; the studio calls the place a house (house_wording.json). Stops if any is left."""
    t = open(path, encoding="utf-8").read()
    for old, new in json.load(open(os.path.join(HERE, "house_wording.json"), encoding="utf-8"))["replace"]:
        t = t.replace(old, new)
    left = re.findall(r".{0,40}office.{0,40}", t, re.I)
    if left:
        raise SystemExit("roof.json still says office: %s (add the wording to scripts/house_wording.json)" % left[:3])
    open(path, "w", encoding="utf-8").write(t)


def esc(t):
    return html.escape(str(t), quote=True)


# ---------------------------------------------------------------------------
# numbers read from roof.json

def q_by_id(doc):
    return {q["id"]: q for q in doc.get("quantities", [])}


def summary_rows(doc, media, body):
    """The project card's rows. Every number comes from roof.json."""
    s, qs, tot = doc["summary"], q_by_id(doc), doc["summary"]["edgeTotals"]
    ft = lambda m: m / FT  # noqa: E731
    pw = (doc.get("checks", {}).get("fit", {}).get("wings", {}) or {}).get("planeWing") or []
    main = [q for q in (qs.get("pitch-%d" % i) for i, w in enumerate(pw) if w == 0) if q]
    garage = [q for q in (qs.get("pitch-%d" % i) for i, w in enumerate(pw) if w == 1) if q]
    if not main:
        main = [q for k, q in qs.items() if k.startswith("pitch-")]
    pitch = "%.1f/12 ± %.1f main (%s)" % (main[0]["value"], max(q["plusMinus"] for q in main), main[0]["valueLabel"])
    if garage:
        pitch += " · %.1f/12 ± %.1f garage (%s)" % (garage[0]["value"], max(q["plusMinus"] for q in garage), garage[0]["valueLabel"])
    pitch += ", not gauged"
    vq, rq, eq = qs.get("line-valley"), qs.get("line-ridgehip"), qs.get("line-eave")
    wall = ft(tot["step_flashing"]["lengthM"]) + ft(tot["headwall"]["lengthM"])
    pc = media["counts"]
    renders = ("%d stills, %d crops and a turntable ready" % (pc["stillsReady"], pc["cropsReady"]) if pc["allReady"]
               else "pending the GPU run (%d of %d stills, %d of %d crops%s)" % (pc["stillsReady"], pc["stills"], pc["cropsReady"], pc["crops"], ", turntable ready" if pc["videoReady"] else ", no turntable yet"))
    return [
        ["Roof area", "%s sq ft · %.2f ± %.1f sq (Inferred, desk estimate)" % ("{:,.0f}".format(s["slopedAreaFt2"]), s["squares"], s["areaRange"]["plusMinusFt2"] / 100.0)],
        ["Pitch", pitch],
        ["Ridge cap / valley", "%.0f ft (%s) / %.0f ft in %d valleys (%s)" % (ft(tot["ridge"]["lengthM"]) + ft(tot["hip"]["lengthM"]), rq["valueLabel"] if rq else "Inferred", ft(tot["valley"]["lengthM"]), tot["valley"]["count"], vq["valueLabel"] if vq else "Draft")],
        ["Eaves / rakes", "%.0f ft / %.0f ft (%s)" % (ft(tot["eave"]["lengthM"]), ft(tot["rake"]["lengthM"]), eq["valueLabel"] if eq else "Inferred")],
        ["Wall flashing", "%.0f ft (none in the desk fit)" % wall],
        ["Tier", "Desk estimate: no priced list until field-confirmed"],
        ["Renders", renders],
        ["House body", body["card"]],
    ]


# ---------------------------------------------------------------------------
# images and video

def _open_image(path):
    from PIL import Image
    try:
        im = Image.open(path)
        im.load()
    except Exception:
        im = None
    if im is None or im.mode in ("I;16", "I;16B", "I"):
        # 16-bit: let ffmpeg convert with proper rounding
        buf = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "image2pipe", "-vcodec", "png", "-pix_fmt", "rgb24", "-"], check=True, capture_output=True).stdout
        im = Image.open(io.BytesIO(buf))
        im.load()
    if im.mode != "RGB":
        im = im.convert("RGB")
    return im


def encode_jpeg(src, dst, max_px, max_bytes, q_start=84, q_min=52):
    """Scale to max_px on the long side and lower the JPEG quality until the file fits max_bytes. Returns (bytes, quality, size)."""
    from PIL import Image
    im = _open_image(src)
    w, h = im.size
    k = min(1.0, max_px / max(w, h))
    if k < 1:
        im = im.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
    q = q_start
    while True:
        im.save(dst, "JPEG", quality=q, optimize=True, progressive=True, subsampling="4:2:0")
        n = os.path.getsize(dst)
        if n <= max_bytes or q <= q_min:
            return n, q, im.size
        q -= 3


DRONE_PX = (800, 600)
DRONE_MAX = 150_000
DEFAULT_DRONE = os.path.join(HERE, "house_drone.jpg")   # the committed render: node render_drone.js ... then --drone (or copy it here)


def build_drone(site, src):
    """houses/<id>/drone.jpg: the project thumbnail, 800x600, a studio render of the model from the saved view (render_drone.js).
    Without --drone the committed scripts/house_drone.jpg is used, so a regenerate keeps the thumbnail."""
    from PIL import Image
    dst = os.path.join(site, "houses", HID, "drone.jpg")
    src = src or DEFAULT_DRONE
    if not os.path.exists(src):
        raise SystemExit("no thumbnail render: run render_drone.js and pass --drone (or put it at %s)" % DEFAULT_DRONE)
    im = _open_image(src)
    if im.size != DRONE_PX:
        im = im.resize(DRONE_PX, Image.LANCZOS)
    q = 88
    while True:
        im.save(dst, "JPEG", quality=q, optimize=True, progressive=True, subsampling="4:2:0")
        if os.path.getsize(dst) <= DRONE_MAX or q <= 60:
            return os.path.getsize(dst)
        q -= 3


def probe_video(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,nb_frames,r_frame_rate,codec_name:format=duration", "-of", "json", path], check=True, capture_output=True, text=True).stdout
    j = json.loads(out)
    st = j["streams"][0]
    return {"width": st["width"], "height": st["height"], "frames": int(st.get("nb_frames") or 0), "fps": st.get("r_frame_rate"), "codec": st.get("codec_name"), "seconds": float(j["format"]["duration"])}


def fit_video(src, dst, max_bytes):
    """Copy the turntable when it fits, else re-encode H.264 (no audio, faststart) at the highest CRF step that fits at 1080p, then 960 px wide."""
    n = os.path.getsize(src)
    if n <= max_bytes:
        shutil.copy(src, dst)
        return n, "copied"
    for width in (1920, 1600, 1280):
        for crf in (20, 22, 24, 26, 28, 30, 32, 34, 36):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-an", "-vf", "scale=%d:-2:flags=lanczos" % width, "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", dst], check=True)
            if os.path.getsize(dst) <= max_bytes:
                return os.path.getsize(dst), "re-encoded %d px, crf %d" % (width, crf)
    return os.path.getsize(dst), "re-encoded 1280 px, crf 36 (still over budget)"


def find_image(folder, stem, prefix=False):
    if not folder:
        return None
    names = sorted(os.listdir(folder))
    for n in names:
        base, ext = os.path.splitext(n)
        if ext.lower() in IMG_EXT and ((stem in base.lower()) if prefix else (base.lower() == stem)):   # crops: any name that holds eave / valley (crop_eave.jpg)
            return os.path.join(folder, n)
    return None


def build_media(site, renders, site_other_bytes):
    """Make the render files and the media.json content. Slots without a source file stay pending."""
    mdir = os.path.join(site, "houses", HID, "media")
    if os.path.isdir(mdir):
        shutil.rmtree(mdir)
    stills, crops, video = [], [], None
    notes = []
    for name, caption in STILLS + [(c, cap) for c, cap in CROPS]:
        is_crop = name in dict(CROPS)
        src = find_image(renders, name, prefix=is_crop)
        slot = {"name": name, "src": "houses/%s/media/%s.jpg" % (HID, name), "caption": caption, "label": "Illustrative", "status": "pending", "bytes": 0}
        if src:
            os.makedirs(mdir, exist_ok=True)
            dst = os.path.join(mdir, name + ".jpg")
            n, q, size = encode_jpeg(src, dst, CROP_PX if is_crop else STILL_PX, CROP_MAX if is_crop else STILL_MAX)
            slot.update(status="ready", bytes=n, quality=q, width=size[0], height=size[1])
            notes.append("%s: %d KB, %dx%d, q%d" % (name, n // 1000, size[0], size[1], q))
        (crops if is_crop else stills).append(slot)
    imgs = sum(s["bytes"] for s in stills + crops)
    aerial = os.path.join(site, "houses", HID, "aerial.jpg")
    imgs += os.path.getsize(aerial) if os.path.exists(aerial) else 0
    drone = os.path.join(site, "houses", HID, "drone.jpg")
    imgs += os.path.getsize(drone) if os.path.exists(drone) else 0
    if imgs > HOUSE_IMG_MAX:
        raise SystemExit("images for the house are %d bytes, over the %d budget" % (imgs, HOUSE_IMG_MAX))
    vsrc = os.path.join(renders, VIDEO) if renders else None
    vslot = {"name": "turntable", "src": "houses/%s/media/%s" % (HID, VIDEO), "caption": "Turntable, 1080p, rendered from the measured model.", "label": "Illustrative", "status": "pending", "bytes": 0}
    if vsrc and os.path.exists(vsrc):
        os.makedirs(mdir, exist_ok=True)
        room = SITE_MAX - site_other_bytes - sum(s["bytes"] for s in stills + crops)
        budget = max(600_000, min(3_000_000, room))
        n, how = fit_video(vsrc, os.path.join(mdir, VIDEO), budget)
        info = probe_video(os.path.join(mdir, VIDEO))
        vslot.update(status="ready", bytes=n, encode=how, **info)
        notes.append("video: %d KB, %s, %dx%d, %.1f s" % (n // 1000, how, info["width"], info["height"], info["seconds"]))
        video = vslot
    else:
        video = vslot
    counts = {"stills": len(stills), "stillsReady": sum(s["status"] == "ready" for s in stills), "crops": len(crops), "cropsReady": sum(s["status"] == "ready" for s in crops), "videoReady": video["status"] == "ready"}
    counts["allReady"] = counts["stillsReady"] == counts["stills"] and counts["cropsReady"] == counts["crops"] and counts["videoReady"]
    media = {"label": "rendered from the measured model (Illustrative, 3D look only)", "renderLabel": RENDER_LABEL, "status": "ready" if counts["allReady"] else "pending",
             "stills": stills, "crops": crops, "video": video, "counts": counts,
             "budget": {"stillPx": STILL_PX, "stillMaxBytes": STILL_MAX, "cropPx": CROP_PX, "cropMaxBytes": CROP_MAX, "houseImageMaxBytes": 1_500_000},
             "note": "Stills and video are made from the measured model; the report and roof.json are the source of truth for every number. The 4K 16-bit PNGs are not in the site."}
    return media, notes


# ---------------------------------------------------------------------------
# house body

def build_body(site, body_glb, note):
    """Pack the house body GLB as gzip embedded glTF next to the roof model. Returns the media.json `body` block."""
    bdir = os.path.join(site, "houses", HID)
    dst = os.path.join(bdir, "body.gltf.json")
    if os.path.exists(dst):
        os.remove(dst)
    if not body_glb:
        return {"status": "pending", "card": "pending (the walls, openings and deck come from the house-body lane)",
                "text": "The house body (walls, foundation line, openings, deck, steps, soffit and gutters) is built from this roof and the lidar ground by the house-body lane and has not been added to this project yet. The studio shows the roof alone until it is."}
    raw = open(body_glb, "rb").read()
    sha = hashlib.sha256(raw).hexdigest()
    add_missoula_house.glb_to_gltf_json(body_glb, dst)
    shrink_site.shrink_gltf_json(dst)
    return {"status": "ready", "src": "houses/%s/body.gltf.json" % HID, "glbBytes": len(raw), "packedBytes": os.path.getsize(dst), "sha256": sha,
            "card": "walls, openings, deck (Illustrative, 3D look only) · body sha256 %s" % sha[:8],
            "text": "House body packed from body.glb (sha256 %s). Walls, foundation line, openings, deck, steps, soffit and gutters stand under and around the measured roof; the openings are typical for the building's era and are Illustrative (the 3D look only). Nothing in the body is Measured, so nothing in it prices.%s" % (sha, (" " + note) if note else "")}


# ---------------------------------------------------------------------------
# report.html

CSS = """
:root { --bg:#eef1f4; --panel:#fff; --panel-2:#f2f4f7; --line:#d8dde4; --fg:#18202c; --fg-dim:#5a6577; --accent:#1d6ad8; --caution:#b9650a; --ok:#1f8556;
  --font-body:"Barlow",system-ui,-apple-system,"Segoe UI",sans-serif; --font-ui:"Barlow Semi Condensed","Barlow",system-ui,sans-serif; --font-mono:"JetBrains Mono",ui-monospace,Menlo,monospace; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --bg:#0f1318; --panel:#161b22; --panel-2:#1d232c; --line:#2a323d; --fg:#e8ecf1; --fg-dim:#97a3b3; --accent:#4c9cff; --caution:#f0a23a; --ok:#4fc08d; color-scheme:dark; } }
:root[data-theme="dark"] { --bg:#0f1318; --panel:#161b22; --panel-2:#1d232c; --line:#2a323d; --fg:#e8ecf1; --fg-dim:#97a3b3; --accent:#4c9cff; --caution:#f0a23a; --ok:#4fc08d; color-scheme:dark; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--fg); font:15px/1.5 var(--font-body); -webkit-font-smoothing:antialiased; }
main { max-width:980px; margin:0 auto; padding:28px 16px 48px; display:grid; gap:20px; }
header h1 { margin:0; font:700 28px/1.15 var(--font-ui); text-wrap:balance; }
header p { margin:6px 0 0; color:var(--fg-dim); }
.badge { display:inline-block; font:600 11px/1 var(--font-ui); letter-spacing:.08em; text-transform:uppercase; color:var(--caution); border:1px solid var(--caution); border-radius:999px; padding:4px 8px; margin-top:10px; }
.kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:10px; }
.kpi { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:12px 14px; }
.kpi .k { font:600 11px/1 var(--font-ui); letter-spacing:.08em; text-transform:uppercase; color:var(--fg-dim); }
.kpi .v { font:700 24px/1.2 var(--font-ui); margin-top:6px; font-variant-numeric:tabular-nums; }
.kpi .s { color:var(--fg-dim); font-size:13px; }
section { background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:16px 18px; display:grid; gap:10px; min-width:0; }
section h2 { margin:0; font:700 13px/1 var(--font-ui); letter-spacing:.09em; text-transform:uppercase; color:var(--fg-dim); }
.scroll { overflow-x:auto; }
table { width:100%; border-collapse:collapse; font-size:14px; }
th, td { text-align:left; padding:7px 8px; border-bottom:1px solid var(--line); vertical-align:top; }
th { font:600 12px/1.2 var(--font-ui); letter-spacing:.05em; text-transform:uppercase; color:var(--fg-dim); }
td.n, th.n { text-align:right; font-family:var(--font-mono); font-size:13px; font-variant-numeric:tabular-nums; white-space:nowrap; }
.figs { display:grid; grid-template-columns:repeat(auto-fit,minmax(260px,1fr)); gap:12px; }
figure { margin:0; display:grid; gap:6px; }
figure img { width:100%; height:auto; border-radius:8px; border:1px solid var(--line); display:block; background:var(--panel-2); }
figcaption { color:var(--fg-dim); font-size:13px; }
.slot { display:grid; place-items:center; text-align:center; aspect-ratio:16/9; border:2px dashed var(--line); border-radius:8px; background:var(--panel-2); color:var(--fg-dim); font:600 13px/1.4 var(--font-ui); padding:12px; }
video { width:100%; border-radius:8px; border:1px solid var(--line); background:#000; }
p { margin:0; }
.note { color:var(--fg-dim); font-size:13.5px; }
ul { margin:0; padding-left:18px; display:grid; gap:4px; }
.warn { border-left:3px solid var(--caution); padding:8px 10px; background:var(--panel-2); border-radius:0 7px 7px 0; font-size:14px; }
.lab { font:600 11px/1 var(--font-ui); letter-spacing:.06em; text-transform:uppercase; color:var(--fg-dim); border:1px solid var(--line); border-radius:999px; padding:2px 7px; white-space:nowrap; }
.lab.Measured { color:var(--ok); border-color:var(--ok); } .lab.Draft { color:var(--caution); border-color:var(--caution); }
@media print { body { background:#fff; } .screen-only { display:none; } section { break-inside:avoid; } }
"""


def fmt_num(v):
    return "{:,.2f}".format(v).rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def table(head, rows, num_cols=()):
    th = "".join('<th%s>%s</th>' % (' class="n"' if i in num_cols else "", esc(h)) for i, h in enumerate(head))
    body = "".join("<tr>%s</tr>" % "".join('<td%s>%s</td>' % (' class="n"' if i in num_cols else "", c) for i, c in enumerate(r)) for r in rows)
    return '<div class="scroll"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (th, body)


def lab(label):
    return '<span class="lab %s">%s</span>' % (esc(label), esc(label))


def renders_section(media):
    parts = ['<section class="part renders" id="s-renders"><h2>Renders</h2><p class="note">%s</p>' % esc(media["renderLabel"])]
    v = media["video"]
    if v["status"] == "ready":
        parts.append('<video class="turntable screen-only" controls playsinline preload="metadata" src="%s"></video><p class="note screen-only">%s</p>' % (esc(os.path.relpath(v["src"], "houses/" + HID)), esc(v["caption"])))
    else:
        parts.append('<div class="slot screen-only" data-slot="turntable">Turntable pending: turntable_1080p.mp4 (the GPU run has not finished)</div>')

    def figs(slots, title):
        out = ['<div class="figs">']
        for s in slots:
            if s["status"] == "ready":
                out.append('<figure class="still"><img src="%s" alt="%s" loading="lazy" width="%d" height="%d"><figcaption>%s</figcaption></figure>' % (esc(os.path.relpath(s["src"], "houses/" + HID)), esc(s["caption"]), s["width"], s["height"], esc(s["caption"])))
            else:
                out.append('<figure class="still"><div class="slot" data-slot="%s">Render pending: %s</div><figcaption>%s</figcaption></figure>' % (esc(s["name"]), esc(s["name"]), esc(s["caption"])))
        out.append("</div>")
        return "".join(out)
    parts.append(figs(media["stills"], "Stills"))
    parts.append('<p class="note">Crops of the roof edges and valley from the same model.</p>')
    parts.append(figs(media["crops"], "Crops"))
    parts.append("</section>")
    return "".join(parts)


def build_report(doc, media, body):
    s, qs, tot = doc["summary"], doc["quantities"], doc["summary"]["edgeTotals"]
    ar = s["areaRange"]
    ft = lambda m: m / FT  # noqa: E731
    kpis = [("Roof area", "%.1f sq" % s["squares"], "%s sq ft sloped, ± %.1f sq (%s)" % ("{:,.0f}".format(s["slopedAreaFt2"]), ar["plusMinusFt2"] / 100.0, s["valueLabel"])),
            ("Predominant pitch", "%.1f/12" % s["predominantPitchIn12"], "not gauged; garage 3.9 ± 0.5 (Draft)"),
            ("Valleys", "%d" % tot["valley"]["count"], "%.0f ft (Draft)" % ft(tot["valley"]["lengthM"])),
            ("Wall flashing", "%.0f ft" % (ft(tot["step_flashing"]["lengthM"]) + ft(tot["headwall"]["lengthM"])), "none in the desk fit"),
            ("Roof planes", "%d" % s["planeCount"], "2 house, 2 garage")]
    kp = "".join('<div class="kpi"><div class="k">%s</div><div class="v">%s</div><div class="s">%s</div></div>' % (esc(a), esc(b), esc(c)) for a, b, c in kpis)
    lines = [["Ridge", fmt_num(ft(tot["ridge"]["lengthM"])), tot["ridge"]["count"]], ["Hip", fmt_num(ft(tot["hip"]["lengthM"])), tot["hip"]["count"]],
             ["Valley", fmt_num(ft(tot["valley"]["lengthM"])), tot["valley"]["count"]], ["Eave", fmt_num(ft(tot["eave"]["lengthM"])), tot["eave"]["count"]],
             ["Rake", fmt_num(ft(tot["rake"]["lengthM"])), tot["rake"]["count"]], ["Step flashing", fmt_num(ft(tot["step_flashing"]["lengthM"])), tot["step_flashing"]["count"]],
             ["Headwall", fmt_num(ft(tot["headwall"]["lengthM"])), tot["headwall"]["count"]]]
    planes = [[p["id"] + 1, "%.1f/12" % p["pitchIn12"], esc((doc["fieldConfirm"]["faces"][i]["label"] if i < len(doc["fieldConfirm"]["faces"]) else "")), "%.0f" % p["areaFt2"],
               esc("%s cells, %s" % (p["pitchFit"]["cells"], p["pitchFit"]["rating"])) if p.get("pitchFit") else ""] for i, p in enumerate(doc["planes"])]
    qrows = [[esc(q["label"]), "%s %s" % (fmt_num(q["value"]), esc(q["unit"])), "± %s" % fmt_num(q["plusMinus"]), lab(q["valueLabel"]), esc("%s; %s; %s" % (q["source"], q["method"], q["capturedOn"]))] for q in qs]
    lrows = [[esc(r["label"]), fmt_num(r["valueFt"]), "± %s" % fmt_num(r["plusMinusFt"]), lab(r["valueLabel"]), esc(r["method"])] for r in doc.get("lidarDimensions", {}).get("rows", [])]
    pen = [[esc(p["item"]), str(p["count"]) if p.get("count") is not None else "", lab(p["valueLabel"]), esc(p.get("note", ""))] for p in doc.get("penetrations", [])]
    flags = "".join('<li><b>%s</b> (%s): %s</li>' % (esc(f["code"]), esc(f["severity"]), esc(f["message"])) for f in doc.get("flags", []))
    rules = "".join("<li>%s</li>" % esc(r["text"]) for r in doc.get("takeoffRules", []))
    labels = "".join("<li><b>%s</b>: %s</li>" % (esc(k), esc(v)) for k, v in doc["valueLabels"].items())
    body_html = '<section class="part body" id="s-body"><h2>House body</h2><p class="note" data-body="%s">%s</p></section>' % (esc(body["status"]), esc(body["text"]))
    h = "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
    h += "<title>Roof takeoff report: %s</title>" % esc(doc["address"])
    h += '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    h += '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600&family=Barlow+Semi+Condensed:wght@500;600;700&family=JetBrains+Mono:wght@400;500&display=swap">'
    h += "<style>%s</style></head><body><main>" % CSS
    h += "<header><h1>Roof takeoff report: %s</h1><p>House at 2238 42nd St. Desk estimate from public data, generated %s by %s.</p><span class=\"badge\">Desk estimate: not priced</span></header>" % (esc(doc["address"]), esc(doc["quantities"][0].get("computedOn", "")), esc(doc["generator"]))
    h += '<section class="part status" id="s-status"><h2>Status</h2><p class="warn"><b>%s.</b> %s</p><p class="note">No order list and no prices come from this tier. A price shows only after a pitch-gauge reading on every main face and two tape lengths are entered in the studio (the field-confirm form on the List tab) and each quantity meets its tolerance. Nothing here is Measured.</p></section>' % (esc(doc["measurement"]["label"]), esc(s["siteCheck"]))
    h += '<div class="kpis">%s</div>' % kp
    h += '<section class="part lines" id="s-lines"><h2>Roof area and lines</h2>%s<p class="note">Roof area %s sq ft sloped (%s to %s sq ft likely range, ±%s%%), plan area %s sq ft. No waste added. The traced outline is the roof drip edge, so the overhang is already in every area and length.</p></section>' % (
        table(["Line", "Feet", "Pieces"], lines, num_cols=(1, 2)), "{:,.0f}".format(s["slopedAreaFt2"]), "{:,.0f}".format(ar["lowFt2"]), "{:,.0f}".format(ar["highFt2"]), ar["plusMinusPct"], "{:,.0f}".format(s["planAreaFt2"]))
    h += '<section class="part planes" id="s-planes"><h2>Roof planes</h2>%s</section>' % table(["#", "Pitch", "Face", "Sloped sq ft", "Pitch fit"], planes, num_cols=(0, 3))
    h += '<section class="part numbers" id="s-numbers"><h2>Every number, with its label and range</h2><ul>%s</ul>%s</section>' % (labels, table(["Quantity", "Value", "Range", "Label", "Source and method"], qrows, num_cols=(1, 2)))
    h += '<section class="part rules" id="s-rules"><h2>Takeoff rules and flags</h2><ul>%s</ul><ul>%s</ul></section>' % (rules, flags)
    if lrows:
        h += '<section class="part lidar" id="s-lidar"><h2>Dimensions from the lidar and the aerial</h2>%s</section>' % table(["Dimension", "Feet", "Range", "Label", "Method"], lrows, num_cols=(1, 2))
    if pen:
        h += '<section class="part counted" id="s-counted"><h2>Counted items and flashing (never priced)</h2>%s</section>' % table(["Item", "Count", "Label", "Note"], pen, num_cols=(1,))
    h += renders_section(media)
    h += body_html
    h += '<section class="part sources" id="s-sources"><h2>Sources and credits</h2><p class="note">%s</p><p class="note">Desk estimate from public data. Not a survey.</p></section>' % esc(doc["credits"])
    h += "</main></body></html>\n"
    return h


# ---------------------------------------------------------------------------

def site_bytes(site, skip_prefix):
    total = 0
    for d, _, fs in os.walk(site):
        for f in fs:
            p = os.path.join(d, f)
            if os.path.relpath(p, site).startswith(skip_prefix):
                continue
            total += os.path.getsize(p)
    return total


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", required=True)
    ap.add_argument("--run", default=DEFAULT_RUN)
    ap.add_argument("--renders", default=None, help="folder with the GPU renders (hero_street, aerial_34, top_down, eave*, valley*, turntable_1080p.mp4)")
    ap.add_argument("--body", default=None, help="body.glb from the house-body lane (same frame as roof.glb)")
    ap.add_argument("--body-note", default="")
    ap.add_argument("--drone", default=None, help="the project thumbnail render from render_drone.js (png/jpg, 800x600); default scripts/house_drone.jpg")
    a = ap.parse_args(argv)
    site = a.site
    add_missoula_house.main(["--run", a.run, "--site", site, "--id", HID, "--label", LABEL, "--job-name", JOB_NAME, "--facing", "180", "--waste", "12"])
    normalise_roof_json(os.path.join(site, "houses", HID, "roof.json"))
    drone_bytes = build_drone(site, a.drone)
    doc = json.load(open(os.path.join(site, "houses", HID, "roof.json"), encoding="utf-8"))
    # a rerun starts from the committed media/body state, then adds what was given
    prev_dir = os.path.join(site, "houses", HID)
    other = site_bytes(site, os.path.join("houses", HID, "media"))
    media, notes = build_media(site, a.renders, other)
    body = build_body(site, a.body, a.body_note)
    media["body"] = {k: v for k, v in body.items() if k not in ("card",)}
    json.dump(media, open(os.path.join(prev_dir, "media.json"), "w", encoding="utf-8"), indent=1)
    open(os.path.join(prev_dir, "report.html"), "w", encoding="utf-8").write(build_report(doc, media, body))
    idx_path = os.path.join(site, "houses", "index.json")
    idx = json.load(open(idx_path, encoding="utf-8"))
    legacy = set(json.load(open(os.path.join(HERE, "house_wording.json"), encoding="utf-8")).get("legacyIds", []))
    idx["houses"] = [e for e in idx["houses"] if e["id"] not in legacy]
    for e in idx["houses"]:
        if e["id"] == HID:
            e["summary"] = {"rows": summary_rows(doc, media, body)}
            e["report"] = "houses/%s/report.html" % HID
            e["media"] = "houses/%s/media.json" % HID
            e["thumb"] = "houses/%s/drone.jpg" % HID
            if body["status"] == "ready":
                e["body"] = body["src"]
            else:
                e.pop("body", None)
    json.dump(idx, open(idx_path, "w", encoding="utf-8"), indent=2)
    total = site_bytes(site, "\0")
    print("house project in %s: report.html, media.json (%s), body %s, site %.2f MB" % (site, media["status"], body["status"], total / 1e6))
    for n in notes:
        print("  " + n)
    if total > SITE_MAX + 100_000:
        print("WARNING: site is over the 15 MB guard", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
