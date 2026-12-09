#!/usr/bin/env python3
"""make_check_report.py - run every local check on the box's results and write handoffs/gpu-render/CHECK_REPORT.md.

    python3 make_check_report.py RESULTS_DIR [--out CHECK_REPORT.md] [--studio-flat DIR] [--vh DIR] [--cpu-ref RESULTS_DIR2]
    RESULTS_DIR  checks.zip unzipped (j2/, models/, j1/, status.txt, ...)
    --studio-flat  folder with studio_flat_<key>.png/json (node studio_flat.js SITE OUT); made here if missing
    --vh           folder with house_NNN/ (unzipped vh_*.zip side by side) for vh_check
    --cpu-ref      a second results tree (a CPU rehearsal): the ID renders must be pixel-identical to the box's

Real photos are used only here: the Missoula aerial from the studio data and NAIP 2025 (public) for Sioux Falls.
The report names the houses (this repo may: 1601 S Discovery Ave and 2238 42nd St are the two allowed addresses).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cmp_common as K  # noqa: E402

NAMES = {"m1": "Sioux Falls test house (1601 S Discovery Ave)", "m2": "Rooftec Missoula office (2238 42nd St), desk estimate",
         "m3": "Rooftec Missoula office, field-example variant (4/12 on every face, tapes +3 %)"}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def jl(p, d=None):
    try:
        return K.jload(p)
    except (OSError, ValueError):
        return d


def tf(ok):
    return {True: "PASS", False: "FAIL", None: "n/a", "WARN": "WARN"}.get(ok, str(ok))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("results")
    ap.add_argument("--out", default=os.path.join(K.REPO, "handoffs", "gpu-render", "CHECK_REPORT.md"))
    ap.add_argument("--studio-flat")
    ap.add_argument("--vh")
    ap.add_argument("--cpu-ref")
    ap.add_argument("--models", default="m1,m2,m3")
    a = ap.parse_args(argv)
    R = a.results
    L = []
    w = L.append
    models = a.models.split(",")
    status = open(os.path.join(R, "status.txt")).read().splitlines() if os.path.exists(os.path.join(R, "status.txt")) else []
    summ = jl(os.path.join(R, "chain_summary.json"), {})
    w("# GPU render and check report\n")
    w("Deterministic Cycles renders of the measured models, checked against the reported numbers, the real aerials and the "
      "three.js studio. Nothing generative: flat emission colours, one sample, pixel filter 0.01, no denoiser on the check passes. "
      "Stills and turntables are \"rendered from the measured model\". Real photos were used only on this machine.\n")
    # ---- box run
    w("## 1. The box run\n")
    gpu = [l for l in status if " j2_" in l and "device" in l]
    w(f"- chain `{summ.get('chain', '?')}`, total {summ.get('total_s', '?')} s; J1+J2 {summ.get('j12_s', '?')} s; "
      f"J1 failed: {summ.get('j1_failed', '?')}; J2 failed: {summ.get('j2_failed', '?')}; seeds ok: {summ.get('seeds_ok', '?')}; seeds failed: {summ.get('seeds_failed', '?')}")
    w("- GPU used (from the status lines): " + ("; ".join(sorted({re.sub(r'^.*?(check_passes: )?device ', '', l)[:90] for l in gpu})) or "NOT FOUND in status.txt: check logs/") + "\n")
    bt = [l for l in status if re.search(r" (j1_m\d|j2_m\d|j12|j3|results) ", l) and (" ok" in l or "done" in l)]
    w("```\n" + "\n".join(x[:170] for x in bt[-14:]) + "\n```\n")
    # ---- G6
    w("## 2. Gate G6: Blender re-measure of each frozen model (before the box)\n")
    rows = []
    for m in models:
        g = jl(os.path.join(R, "models", m, "g6.json"))
        if not g:
            continue
        mm = g["measure_mesh"]
        bad = [c["name"] for c in g["checks"] if not c["ok"]]
        main_check = next((c for c in g["checks"] if c["name"].startswith("total_area")), {})
        rows.append([NAMES.get(m, m), f"{mm['roof_area_m2']:.2f}", f"{main_check.get('expected_m2', 0):.2f}", f"{main_check.get('error_pct', 0):+.3f} %",
                     len(mm["facets"]), tf(g["ok"]), ", ".join(bad) or "-"])
    w(K.md_table(rows, ["model", "Blender area m2", "reported m2", "error", "faces", "G6", "failed checks"]) + "\n")
    w("Area tolerance 0.5 %; per-face pitch 0.5 % (or the reading's sigma). The field-example variant fails the pitch check: the studio's "
      "`measure.js` `buildGlb` averages the height of shared vertices, so its faces are not planar (up to 13 mm) and the drawn pitch "
      "differs from the typed 4/12. Its beauty renders were not made.\n")
    # ---- renders sanity
    w("## 3. Render integrity (J2)\n")
    rows = []
    for m in models:
        p = jl(os.path.join(R, "j2", m, "passes.json"))
        if not p:
            continue
        worst = max((v["id_colours"]["n_unique"] for v in p["cameras"].values()), default=0)
        rows.append([m, p["device"][:40], p["samples"], p["filter_width"], p["denoise"], len(p["cameras"]), f"{p['total_s']} s", worst])
    w(K.md_table(rows, ["model", "device", "samples", "filter width", "denoise", "cameras", "time", "max colours in one ID image"]) + "\n")
    if a.cpu_ref:
        same, tot = 0, 0
        diffs = []
        for m in models:
            for f in glob.glob(os.path.join(R, "j2", m, "id_*.png")):
                g = os.path.join(a.cpu_ref, "j2", m, os.path.basename(f))
                if os.path.exists(g):
                    A, B = np.asarray(Image.open(f)), np.asarray(Image.open(g))
                    tot += 1
                    if A.shape == B.shape and (A == B).all():
                        same += 1
                    else:
                        diffs.append(f"{m}/{os.path.basename(f)}")
        w(f"GPU vs CPU: {same} of {tot} ID images are pixel-identical to the CPU rehearsal" + (f"; different: {', '.join(diffs[:8])}" if diffs else "") + ".\n")
    # ---- pitch
    w("## 4. pitch_check: pitch of each face measured from the rendered silhouettes\n")
    pj = os.path.join(R, "compare", "pitch_check.json")
    os.makedirs(os.path.dirname(pj), exist_ok=True)
    rc, out = run([sys.executable, os.path.join(HERE, "pitch_check.py"), R, "--models", a.models, "--out", pj])
    P = jl(pj, {})
    for m in models:
        if m not in P.get("models", {}):
            continue
        d = P["models"][m]
        w(f"**{NAMES.get(m, m)}**: {tf(d['ok'])}\n")
        w(K.md_table([[f["facet"], "-" if f["azimuth"] is None else f"{f['azimuth']:.0f}", f"{f['area_m2']:.1f}", f"{f['reported_in12']:.2f}",
                       "-" if f["measured_in12"] is None else f"{f['measured_in12']:.3f}", "-" if f["diff_in12"] is None else f"{f['diff_in12']:+.3f}",
                       f["method"], tf(f["ok"])] for f in d["facets"]],
                     ["face", "azimuth", "m2", "reported /12", "measured /12", "diff", "method", ""]) + "\n")
    w(f"Tolerance {P.get('tolerance_in12', 0.1)} in 12. `silhouette` = the profile of an edge-on face in an elevation along its contour lines; "
      "`depth` = a plane fitted to the face's exact 3-D pixels (used where no clean profile exists).\n")
    # ---- parity
    w("## 5. parity_check: three.js studio vs Cycles at the studio's own camera\n")
    sf = a.studio_flat or os.path.join(R, "compare", "studio_flat")
    if not glob.glob(os.path.join(sf, "studio_flat_*.png")):
        site = K.SITE
        env = dict(os.environ)
        r = subprocess.run(["node", os.path.join(HERE, "studio_flat.js"), site, sf], capture_output=True, text=True, env=env)
        if r.returncode:
            w(f"(studio_flat.js failed: {r.stderr[-200:]})\n")
    pr = os.path.join(R, "compare", "parity_check.json")
    rc, out = run([sys.executable, os.path.join(HERE, "parity_check.py"), R, sf, "--models", a.models, "--out", pr])
    Q = jl(pr, {})
    rows = []
    for m in models:
        d = Q.get("models", {}).get(m)
        if not d:
            continue
        bad = [f"face {f['facet']} {f['status']}" for f in d["faces"] if f["status"] not in ("ok", "not visible at this camera")]
        rows.append([NAMES.get(m, m), f"{d['camera']['position_diff_m']:.4f} / {d['camera']['target_diff_m']:.4f}", f"{d['camera']['canvas'][0]}x{d['camera']['canvas'][1]}",
                     d["silhouette_iou"], d["per_class"]["roof"]["iou"], d["per_class"]["wall"]["iou"], d["studio_flipped_roof_triangles"], ", ".join(bad) or "none", tf(d["ok"])])
    w(K.md_table(rows, ["model", "camera diff pos / target (m)", "canvas", "silhouette IoU", "roof IoU", "wall IoU", "flipped roof triangles", "missing / flipped / misplaced faces", ""]) + "\n")
    w("Pass: silhouette IoU >= 0.97, no face below 90 % roof coverage, camera identical. The studio's roof is its own build-up layers "
      "(`roofLayers`) derived from the glTF; the comparison covers what a user sees.\n")
    # ---- outline
    w("## 6. outline_check: rendered roof outline vs the real aerial\n")
    rows = []
    bullets = []
    jobs = [("m2", ["--aerial", os.path.join(K.SITE, "houses", "missoula-office", "aerial.jpg"), "--cam", "top_aerial"], "City of Missoula 2026 aerial, 0.102 m/px"),
            ("m3", ["--aerial", os.path.join(K.SITE, "houses", "missoula-office", "aerial.jpg"), "--cam", "top_aerial"], "same aerial (the variant is not what the aerial shows)"),
            ("m1", ["--naip", "--cam", "top_naip"], "NAIP 2025, 0.30 m/px"), ("m1", ["--naip", "--cam", "top_fine"], "NAIP 2025 resampled at 0.15 m/px")]
    for m, extra, what in jobs:
        if m not in models:
            continue
        tag = m + ("_" + extra[extra.index("--cam") + 1] if m == "m1" else "")
        od = os.path.join(R, "compare", tag)
        rc, out = run([sys.executable, os.path.join(HERE, "outline_check.py"), R, "--model", m, "--out", od] + extra)
        o = jl(os.path.join(od, "outline_check.json"))
        if not o:
            rows.append([NAMES.get(m, m), what, "failed: " + out.strip()[-80:], "", "", "", "", "", ""])
            continue
        rows.append([NAMES.get(m, m), what, o["mask_iou"], f"{o['all']['raw'].get('median_abs_m', '-')} / {o['all']['raw'].get('p90_abs_m', '-')}",
                     f"{o['best_shift_m']['east']:+.2f} E {o['best_shift_m']['north']:+.2f} N ({o['best_shift_m']['length']} m)",
                     f"{o['all']['shift_removed'].get('median_abs_m', '-')} / {o['all']['shift_removed'].get('p90_abs_m', '-')}", o["samples_with_edge"], o["verdict"]])
        side = ", ".join(f"{s}: {v['raw'].get('median_abs_m', '-')}/{v['raw'].get('p90_abs_m', '-')} m" for s, v in o["per_side"].items())
        kinds = ", ".join(f"{k}: {v['raw'].get('median_abs_m', '-')}/{v['raw'].get('p90_abs_m', '-')} m (n {v['raw'].get('n', 0)})" for k, v in o["per_kind"].items() if v["raw"].get("n"))
        bullets.append(f"- {NAMES.get(m, m)} on {what}: per side median/p90 |offset|: {side}. Per edge kind: {kinds}.")
    w(K.md_table(rows, ["model", "aerial", "mask IoU", "|edge offset| median / p90 m", "best uniform shift of the aerial edge", "median / p90 after the shift", "samples", ""]) + "\n")
    w("\n".join(bullets) + "\n")
    w("A p90 of 2.0 m means the search limit (+-2 m) was reached: read it as \"at least\". Method (in `outline_check.py`): IoU of the rendered roof mask with a grabCut segmentation of the aerial (+-3 m band around the render, "
      "so it leans toward the render); edge offset = the strongest luminance edge within +-2 m along the outline's outward normal (positive = the aerial "
      "edge lies outside the model). A uniform shift is roof lean / ortho or datum error, not a wrong outline. Pass: median after the shift <= 0.30 m "
      "and IoU >= 0.90; warn up to 1.0 m. Trees and cast shadows on the N and E sides of the office lift the p90 values. NAIP is not a survey (its horizontal "
      "accuracy is metres), so the Sioux Falls numbers say little about the model; the city solid + lidar fit (planIoU 0.987, p95 0.15 m in detail data) is the better evidence.\n")
    # ---- virtual homes
    if a.vh:
        w("## 7. vh_check: virtual-home answer keys and the exact 3-ft DSM inputs\n")
        vo = os.path.join(R, "compare", "vh")
        rc, out = run([sys.executable, os.path.join(HERE, "vh_check.py"), a.vh, "--out", vo])
        V = jl(os.path.join(vo, "vh_check.json"), {})
        w(K.md_table([[h["house"], h["roof_type"], h["squares"], h["facets"], h["builder_cross_check"][:20], f"{h['area_geo_rel_diff']:.0e}",
                       "-" if h["blender_rel_diff"] is None else f"{h['blender_rel_diff']:.0e}", tf(h["ok"])] for h in V.get("houses", [])],
                     ["house", "roof", "squares", "faces", "answer key vs builder", "key vs house.json geometry", "key vs Blender re-measure", ""]) + "\n")
        w(f"DSM inputs (3 ft = 0.9144 m grid, exact roof planes, no noise) for the accuracy lane: `{os.path.relpath(vo, K.REPO)}/house_NNN/dsm_3ft.{{npy,asc,json}}`, `footprint.json`, `answer_key.json`.\n")
    open(a.out, "w").write("\n".join(L) + "\n")
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
