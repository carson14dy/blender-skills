#!/usr/bin/env python3
"""prep_office_bundle.py - the measure lane's render bundle (property-model-pipeline render_bundle.py output) -> the office bundle
the chain runs LAST: their model_site.blend + render_job.json unchanged in substance, plus the J2 inputs (facets, camera table, G6).

    python3 prep_office_bundle.py MEASURE_BUNDLE.zip OUT_DIR --roof-json roof.json [--source-commit SHA] [--blender-suite DIR]
            [--scratch DIR] [--expect-walls north=8.5,south=4.0,tol=0.5] [--chain-id rj-xxxxxx]
    (needs bpy: the scratch venv)

Does, in Blender, on a copy: gate G6 with an EXACT Newell polygon area per roof face (the pipeline's fan sum over-counts concave faces)
against roof.json (total sloped area within 0.5 %, each face's pitch within 0.5 % or 0.05 in 12 by nearest azimuth) and Blender-Suite's
measure_mesh.py (unmodified) as a cross-check; facets and roof edges by kind (rg_common); the `facet_id` attribute on the roof faces;
the roof.json -> model frame shift (vertex matching) and the top-down camera on the Missoula aerial's own pixel grid (0.10214 m/px,
345 px) so the ID render lines up with the real aerial; the elevations; the north / south wall heights above the terrain next to the
lane's lidar eave heights (--expect-walls) printed in g6.json. No studio-camera pair: the studio's glTF is a different file.
Writes OUT_DIR/rj-<id>.zip (chain.json models_order [o1], models/o1/{model_site.blend, render_job.json, check_spec.json, facets.json,
g6.json}, SHA256SUMS), scanned for address / place tokens and coordinates (exit 3 on a hit). The mapping to the house goes to SCRATCH.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402

import build_bundles as BB  # noqa: E402
import build_models as BM  # noqa: E402
import make_check_spec as MS  # noqa: E402
import rg_common as C  # noqa: E402


FULL_KIT = ("trim_gate.py", "trim_common.py", "render_rtx6000.py", "owner_look.py", "render_demo_owner.py", "detail_crops.py", "check_passes.py", "rg_common.py",
            "displacement_check.py", "owner_check.py", "test_rtx6000/run_tests.py", "test_rtx6000/make_scenes.py")
PIN_COMMIT = "ac02c0b0daa8698e44712b9004dada4b8224325b"          # Blender-Suite main: the box clones it and runs these unmodified
PIN_FILES = ("property-model-pipeline/scripts/blender/render_demo.py", "property-model-pipeline/propmodel/rigs_demo.py")


def newell_area(poly):
    P = np.asarray(poly, float)
    c = np.zeros(3)
    for i in range(len(P)):
        c += np.cross(P[i], P[(i + 1) % len(P)])
    return 0.5 * float(np.linalg.norm(c))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bundle")
    ap.add_argument("out")
    ap.add_argument("--roof-json", required=True)
    ap.add_argument("--source-commit", default="")
    ap.add_argument("--blender-suite", default=os.path.join(HERE, "..", "..", "..", "..", "..", "..", "blender-suite"))
    ap.add_argument("--scratch", default=os.path.join(HERE, "..", "..", "..", "..", "handoffs", "gpu-render", "scratch"))
    ap.add_argument("--expect-walls", default="")
    ap.add_argument("--chain-id")
    ap.add_argument("--body-dir", default="", help="house-body lane out/ dir (body.blend + body.json): appended with its append_body.py and the pipeline Walls/Details hidden")
    ap.add_argument("--overlay", action="store_true", help="ship the kit/ overlay (check_passes, rg_common, displacement_check) even without a body")
    ap.add_argument("--body-script", default="", help="the lane's append_body.py (unmodified)")
    ap.add_argument("--body-commit", default="", help="the house-body lane commit whose scripts built body.* (recorded in the manifest)")
    ap.add_argument("--require-trim-gate", action="store_true", help="refuse the bundle unless trim_gate.py passes (caps, fascia, gutters on their edges; water table <= 3 steps per wall)")
    ap.add_argument("--body-note", default="", help="how body.* was built, for the manifest (e.g. the v4.2 wrapper)")
    ap.add_argument("--require-body-fit", action="store_true", help="refuse the bundle unless body_fit_check.py passes (0 pokes above the shingles, walls under the overhang)")
    ap.add_argument("--full-kit", action="store_true", help="v4: ship every kit script and the Blender-Suite pins (self-contained bundle)")
    ap.add_argument("--label", default="rendered from the measured model; openings and trim illustrative", help="caption burnt into the office stills and crops")
    ap.add_argument("--ground", choices=("conform", "cut"), default="conform", help="conform (v4): the body's bare earth is merged into the terrain mesh; cut (v3): terrain hole + the body's patch cells")
    a = ap.parse_args()
    suite = os.path.abspath(a.blender_suite)
    tmp = tempfile.mkdtemp(prefix="ob_")
    try:
        with zipfile.ZipFile(a.bundle) as z:
            z.extractall(os.path.join(tmp, "src"))
        sd = os.path.join(tmp, "src", os.listdir(os.path.join(tmp, "src"))[0])
        job = json.load(open(os.path.join(sd, "render_job.json")))
        mid = job["id"]
        doc = json.load(open(a.roof_json))
        bpy.ops.wm.open_mainfile(filepath=os.path.join(sd, "model_site.blend"))
        coll = bpy.data.collections.get("Roof facets")
        roofs = [o for o in coll.objects if o.type == "MESH"]
        walls = [o for o in bpy.data.collections["Walls"].objects if o.type == "MESH"]
        terr = [o for o in bpy.data.objects if o.name.startswith("Terrain") and o.type == "MESH"]
        g6 = {"variant": "o1", "ok": True, "tolerance_pct": {"area": 0.5, "pitch": 0.5}, "checks": [], "source_bundle": mid}
        # exact Newell area per roof face + facets
        bm, owner, src_to_face = C.merged_bmesh(roofs)
        wall_bvh = C.bvh_of(walls)
        res = C.roof_facets(bm, wall_bvh=wall_bvh)
        res["edges"] = C.geometric_edges(bm, res["face_label"], res["facets"], wall_bvh=wall_bvh)
        res["edges_m"] = {}
        for e in res["edges"]:
            res["edges_m"][e["kind"]] = res["edges_m"].get(e["kind"], 0.0) + e["length_m"]
        newell = []
        for f in res["facets"]:
            tot = 0.0
            for i in f["faces"]:
                tot += newell_area([tuple(v.co) for v in bm.faces[i].verts])
            newell.append(tot)
            f["area_newell_m2"] = tot
        total_newell = sum(newell)
        bm.free()
        mm = BM.run_measure_mesh(suite, roofs, os.path.join(tmp, "mm.json"))
        planes = doc["planes"]
        want = doc["summary"]["slopedAreaM2"]
        err = 100 * (total_newell - want) / want
        BM.gate(g6, "total_area_newell_vs_roof_json", abs(err) <= 0.5, expected_m2=want, measured_m2=total_newell, error_pct=err,
                note="exact Newell polygon area; measure_mesh.py gives %.3f m2 (%.2f %%)" % (mm["roof_area_m2"], 100 * (mm["roof_area_m2"] - want) / want))
        exp = [{"area_m2": p["areaM2"], "pitch_in12": p["pitchIn12"], "azimuth": p.get("azimuthDeg"), "id": p["id"]} for p in planes]
        mf = [{"area_m2": f["area_newell_m2"], "pitch_rise_per_12": f["pitch_in12"], "azimuth": f["azimuth"], "id": f["id"]} for f in res["facets"]]
        for f, e in BM.match_pitch(mf, [dict(x) for x in exp]):
            rel = 100 * abs(f["pitch_rise_per_12"] - e["pitch_in12"]) / e["pitch_in12"]
            BM.gate(g6, f"plane_{e['id']}_pitch", rel <= 0.5 or abs(f["pitch_rise_per_12"] - e["pitch_in12"]) <= 0.05, measured_in12=f["pitch_rise_per_12"],
                    expected_in12=e["pitch_in12"], error_pct=rel, azimuth_measured=f["azimuth"], azimuth_expected=e["azimuth"])
            ra = 100 * abs(f["area_m2"] - e["area_m2"]) / e["area_m2"]
            BM.gate(g6, f"plane_{e['id']}_area", ra <= 0.5, warn=True, measured_m2=f["area_m2"], expected_m2=e["area_m2"], error_pct=ra)
        # frame: roof.json local -> blend model frame (vertex matching: shift, then the worst residual)
        verts = np.array([tuple(o.matrix_world @ v.co) for o in roofs for v in o.data.vertices])
        pj = np.array([c for p in planes for c in p["polygon"]])
        shift = np.median(pj[:, :2].mean(0) - verts[:, :2].mean(0)) * 0 + (pj[:, :2].mean(0) - verts[:, :2].mean(0))
        for _ in range(6):                                     # refine on nearest vertices
            d = []
            for q in pj:
                p = np.array([q[0] - shift[0], q[1] - shift[1], q[2]])
                j = int(np.argmin(((verts - p) ** 2).sum(1)))
                d.append(verts[j] - p)
            d = np.array(d)
            shift = shift - np.median(d[:, :2], axis=0)
        worst = float(np.sqrt(((np.array([verts[int(np.argmin(((verts - np.array([q[0] - shift[0], q[1] - shift[1], q[2]])) ** 2).sum(1)))] -
                                          np.array([q[0] - shift[0], q[1] - shift[1], q[2]]) for q in pj]) ** 2).sum(1)).max()))
        BM.gate(g6, "roofjson_vertices_vs_mesh", worst < 0.35, warn=True, worst_m=worst, shift_xy=[float(shift[0]), float(shift[1])],
                note="roof.json vertex minus the frame shift vs the nearest mesh vertex (the pipeline model and roof.json are separate fits)")
        # walls above the terrain: eave height per side
        from mathutils.bvhtree import BVHTree
        tb = C.bvh_of(terr) if terr else None
        wall_rows = []
        for o in walls:
            if not o.data.polygons:
                continue
            p = o.data.polygons[0]
            n = (o.matrix_world.to_3x3() @ p.normal).normalized()
            if abs(n.z) > 0.5:
                continue
            az = (math.degrees(math.atan2(n.x, n.y)) + 360) % 360
            side = "north" if (az < 45 or az >= 315) else "east" if az < 135 else "south" if az < 225 else "west"
            vs = [o.matrix_world @ o.data.vertices[i].co for i in p.vertices]
            lowtop = min(v.z for v in vs if v.z > min(x.z for x in vs) + 0.3) if any(v.z > min(x.z for x in vs) + 0.3 for v in vs) else max(v.z for v in vs)
            wmid = sum((v for v in vs), Vector()) / len(vs)
            gz = None
            if tb:
                hit = tb.ray_cast(Vector((wmid.x, wmid.y, 500.0)), Vector((0, 0, -1)))
                gz = hit[0].z if hit[0] is not None else None
            base = min(v.z for v in vs)
            wall_rows.append({"wall": o.name, "side": side, "azimuth": round(az, 1), "base_z": round(base, 2), "eave_top_z": round(lowtop, 2), "top_z_max": round(max(v.z for v in vs), 2),
                              "terrain_z": None if gz is None else round(gz, 2), "eave_height_above_terrain_m": None if gz is None else round(lowtop - gz, 2)})
        g6["wall_heights"] = wall_rows
        if a.expect_walls:
            kv = dict(x.split("=") for x in a.expect_walls.split(","))
            tol = float(kv.pop("tol", 0.5))
            for side, val in kv.items():
                rows = [w for w in wall_rows if w["side"] == side and w["eave_height_above_terrain_m"] is not None]
                got = max((w["eave_height_above_terrain_m"] for w in rows), default=None)
                BM.gate(g6, f"wall_height_{side}", got is not None and abs(got - float(val)) <= tol, warn=True, rendered_m=got, lidar_m=float(val), tol_m=tol)
        # per-face facet_id attribute on the roof meshes (merged face order = roofs order)
        bm2, _, s2f = C.merged_bmesh(roofs)
        bm2.free()
        offset = 0
        for o in roofs:
            attr = o.data.attributes.get("facet_id") or o.data.attributes.new("facet_id", "INT", "FACE")
            for i in range(len(o.data.polygons)):
                fi = s2f[offset + i]
                attr.data[i].value = res["face_label"].get(fi, -1) if fi >= 0 else -1
            offset += len(o.data.polygons)
        ground_z = min(C.world_bbox(walls)[0][2], 0.0) if walls else 0.0
        bb_w, bb_r = job["bbox"]["walls"], job["bbox"]["roof"]
        facets = {"variant": "o1", "facets": [{k: f[k] for k in ("id", "area_m2", "pitch_in12", "pitch_deg", "azimuth", "normal", "centre")} for f in res["facets"]],
                  "edges": res["edges"], "edges_m": res["edges_m"], "area_m2": res["area_m2"], "area_newell_m2": total_newell, "ground_z": job["ground_z"],
                  "bbox": {"walls": bb_w, "roof": bb_r}, "frame": {"origin": "the pipeline model frame: x east, y north, z up, metres"},
                  "colours": {"facets": [list(C.facet_colour(f["id"])) for f in res["facets"]], "walls": list(C.WALL_COLOUR), "props": list(C.OTHER_COLOUR),
                              "background": list(C.BACKGROUND), "edges": {k: list(v) for k, v in C.EDGE_COLOURS.items()}}}
        # camera table: the aerial grid shifted into the model frame, elevations; no studio pair
        ae = doc["aerial"]
        m_, w_, h_ = ae["mPerPx"], ae["widthPx"], ae["heightPx"]
        sx, sy = float(shift[0]), float(shift[1])
        os.makedirs(os.path.join(tmp, "o1"), exist_ok=True)
        fj = os.path.join(tmp, "o1", "facets.json")
        json.dump(facets, open(fj, "w"))
        studio = os.path.join(tmp, "studio.json")
        json.dump({"mo-pipeline": {"rootPosition": [0, 0, 0], "position": [0, 0, 0], "target": [0, 1, 0], "fovV": 38, "aspect": 1.135, "near": 0.1, "far": 2000, "canvas": [908, 800]}}, open(studio, "w"))
        # reuse make_check_spec for the elevations, then replace the aerial top camera and drop the studio ones
        site_stub = os.path.join(tmp, "site")
        os.makedirs(os.path.join(site_stub, "houses", "missoula-office"))
        json.dump({"aerial": ae}, open(os.path.join(site_stub, "houses", "missoula-office", "roof.json"), "w"))
        facets["frame"]["roof_json_to_model_shift_xy"] = [sx, sy]
        json.dump(facets, open(fj, "w"))
        spec_p = os.path.join(tmp, "o1", "check_spec.json")
        MS.main("mo-pipeline", os.path.join(tmp, "o1"), studio, site_stub, spec_p)
        spec = json.load(open(spec_p))
        spec["cameras"] = [c for c in spec["cameras"] if not c["name"].startswith("studio")]
        spec["variant"] = "o1"
        for c in spec["cameras"]:
            if "note" in c:
                c["note"] = "see the repo's handoffs/gpu-render docs"
        facets["frame"].pop("roof_json_to_model_shift_xy", None)           # the map transform stays in the container
        # glue
        chain_id = a.chain_id or "rj-" + secrets.token_hex(3)
        root = os.path.join(tmp, chain_id)
        md = os.path.join(root, "models", "o1")
        os.makedirs(md)
        job["samples_note"] = "the chain's render_demo_owner.py applies the rtx6000/1 beauty tier (1024 samples, 3840x2160)"
        for k in ("stills", "turntable"):
            job.setdefault(k, {})["samples"] = 1024
            job[k]["size"] = [3840, 2160]
        job.setdefault("train", {})["samples"] = 1024
        json.dump(job, open(os.path.join(md, "render_job.json"), "w"), indent=1)
        json.dump(facets, open(os.path.join(md, "facets.json"), "w"), indent=1)
        json.dump(spec, open(os.path.join(md, "check_spec.json"), "w"), indent=1)
        BM.scrub_props()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(md, "model_site.blend"), compress=False)
        body_info = None
        if a.body_dir:
            ter_name = terr[0].name if terr else None
            ab = os.path.abspath(a.body_script)
            mb = os.path.join(md, "model_site.blend")
            conform = a.ground == "conform" and ter_name
            cmd = [sys.executable, ab, "--model", mb, "--body", os.path.join(os.path.abspath(a.body_dir), "body.blend"), "--out", mb,
                   "--shift-xy", repr(-sx), repr(-sy)] + (["--terrain", ter_name] if ter_name and not conform else [])
            r = subprocess.run(cmd, capture_output=True, text=True)
            sys.stdout.write(r.stdout[-600:])
            if r.returncode != 0:
                print("prep_office_bundle: append_body failed:", r.stderr[-800:], file=sys.stderr)
                return 5
            if conform:          # v4: the body's bare earth goes INTO the terrain (one welded surface; no hole, no loose patch cells)
                gr = os.path.join(tmp, "ground_conform.json")
                r = subprocess.run([sys.executable, os.path.join(HERE, "ground_conform.py"), mb, os.path.join(os.path.abspath(a.body_dir), "body.json"),
                                    "--terrain", ter_name, "--shift-xy", repr(-sx), repr(-sy), "--report", gr], capture_output=True, text=True)
                sys.stdout.write(r.stdout[-700:])
                if r.returncode != 0:
                    print("prep_office_bundle: ground_conform failed:", r.stderr[-800:], file=sys.stderr)
                    return 5
                ground_rep = json.load(open(gr))
            r = subprocess.run([sys.executable, os.path.join(HERE, "body_apply.py"), mb], capture_output=True, text=True)
            sys.stdout.write(r.stdout[-300:])
            if r.returncode != 0:
                print("prep_office_bundle: body_apply failed:", r.stderr[-800:], file=sys.stderr)
                return 5
            tf_p = os.path.join(tmp, "trim_fix.json")              # v4.2: no eave trim on a raised (roof-to-wall) edge
            r = subprocess.run([sys.executable, os.path.join(HERE, "trim_fix.py"), mb, os.path.join(md, "facets.json"), tf_p], capture_output=True, text=True)
            sys.stdout.write(r.stdout[-300:])
            if r.returncode != 0:
                print("prep_office_bundle: trim_fix failed:", r.stderr[-800:], file=sys.stderr)
                return 5
            trim_fix = json.load(open(tf_p))
            fit_p = os.path.join(tmp, "body_fit.json")             # v4: the body must sit under the roof: 0 cm above the shingles, under the overhang
            r = subprocess.run([sys.executable, os.path.join(HERE, "body_fit_check.py"), mb, fit_p], capture_output=True, text=True)
            sys.stdout.write(r.stdout[-400:])
            fit = json.load(open(fit_p)) if os.path.exists(fit_p) else {"ok": False, "error": r.stderr[-300:]}
            if a.require_body_fit and not fit.get("ok"):
                print("prep_office_bundle: body fit FAILED (pokes / overhang / wall tops):", json.dumps(fit)[:800], file=sys.stderr)
                return 6
            gate_p = os.path.join(tmp, "trim_gate.json")           # v4.2: the trim gate on the scene the beauty renders see
            r = subprocess.run([sys.executable, os.path.join(HERE, "trim_gate.py"), mb, os.path.join(md, "facets.json"), gate_p], capture_output=True, text=True)
            sys.stdout.write(r.stdout[-600:])
            trim_gate = json.load(open(gate_p)) if os.path.exists(gate_p) else {"ok": False, "error": r.stderr[-300:]}
            if a.require_trim_gate and not trim_gate.get("ok"):
                print("prep_office_bundle: trim gate FAILED:", json.dumps(trim_gate.get("fails") or trim_gate)[:900], file=sys.stderr)
                return 7
            bdir = os.path.abspath(a.body_dir)
            bj = json.load(open(os.path.join(bdir, "body.json")))
            body_info = {"elements": len(bj.get("elements", [])), "checks": [(c["id"], c["status"]) for c in bj.get("checks", [])],
                         "fit": fit, "trim_fix": trim_fix, "trim_gate": {k: trim_gate.get(k) for k in ("ok", "fails", "water_table", "raised_eave_edges", "limits")},
                         "provenance": {
                             "scripts": "house-body lane, unmodified: " + (a.body_commit or "?") + (a.body_note or " (prep_inputs.py --roof <input roof.json> && build_body.py --check)"),
                             "stem_levels": json.load(open(os.path.join(bdir, "stem_levels.json"))) if os.path.exists(os.path.join(bdir, "stem_levels.json")) else None,
                             "input_roof_json_sha256": hashlib.sha256(open(a.roof_json, "rb").read()).hexdigest(),
                             "body_glb_sha256": hashlib.sha256(open(os.path.join(bdir, "body.glb"), "rb").read()).hexdigest() if os.path.exists(os.path.join(bdir, "body.glb")) else None,
                             "body_blend_sha256": hashlib.sha256(open(os.path.join(bdir, "body.blend"), "rb").read()).hexdigest()},
                         "walls_and_trim_source": "HouseBody only (single source): the bundle's Walls and Details collections are hidden from render "
                                                  "(body_apply.py); the beauty renders also hide the pipeline ridge caps and rebuild them from the measured ridges",
                         "labels": sorted({e.get("label", "") for e in bj.get("elements", [])}), "shift_xy_applied": [-sx, -sy]}
            if conform:
                body_info["ground"] = ground_rep
            g6["body"] = body_info
        for c in g6["checks"]:
            c.pop("source", None)
            if "note" in c:
                c["note"] = re.sub(r"[^ ]*(roof\.json|Missoula)[^ ]*", "reference", c["note"])
        g6["roof_area_newell_m2"] = total_newell
        g6["measure_mesh_m2"] = mm["roof_area_m2"]
        json.dump(g6, open(os.path.join(md, "g6.json"), "w"), indent=1)
        chain = {"schema": "render_chain/1", "chain_id": chain_id, "models_order": ["o1"],
                 "models": {"o1": {"id": mid, "beauty": True, "check": True, "g6_ok": bool(g6["ok"]), "body": body_info is not None, "label": a.label,
                                   "body_provenance": (body_info or {}).get("provenance"), "walls_and_trim_source": (body_info or {}).get("walls_and_trim_source"),
                                   "body_fit_ok": ((body_info or {}).get("fit") or {}).get("ok"),
                                   "trim_gate_ok": ((body_info or {}).get("trim_gate") or {}).get("ok")}},
                 "source": {"commit": a.source_commit, "bundle": mid, "bundle_sha256": hashlib.sha256(open(a.bundle, "rb").read()).hexdigest()},
                 "note": "office bundle: the pipeline model (render_bundle.py output) plus the J2 inputs"}
        if a.full_kit:
            chain["pins"] = {"blender_suite_commit": PIN_COMMIT, "files": {rel: hashlib.sha256(open(os.path.join(suite, rel), "rb").read()).hexdigest() for rel in PIN_FILES}}
            chain["kit"] = "full (v4: render_chain_office_v4.sh)"
        json.dump(chain, open(os.path.join(root, "chain.json"), "w"), indent=1)
        for dp, _, fs in os.walk(root):               # Blender's .blend1 backups from the repeated saves
            for f in fs:
                if f.endswith(".blend1"):
                    os.remove(os.path.join(dp, f))
        if a.full_kit:                               # v4: a self-contained bundle (no main bundle on the box): every script the runner calls
            kd = os.path.join(root, "kit")
            os.makedirs(os.path.join(kd, "test_rtx6000"), exist_ok=True)
            for f in FULL_KIT:
                shutil.copy(os.path.join(HERE, f), os.path.join(kd, f))
        elif a.body_dir or a.overlay:                # scripts fixed after the main bundle (roof objects by collection, body colours, displacement report)
            kd = os.path.join(root, "kit")
            os.makedirs(kd, exist_ok=True)
            for f in ("check_passes.py", "rg_common.py", "displacement_check.py", "render_demo_owner.py"):
                shutil.copy(os.path.join(HERE, f), os.path.join(kd, f))
        rx = re.compile("|".join(BB.TOKENS), re.I)
        sums = []
        for dp, _, fs in os.walk(root):
            for f in sorted(fs):
                p = os.path.join(dp, f)
                data = open(p, "rb").read()
                try:
                    BB.scan(os.path.relpath(p, root), data, rx)
                except BB.Refused as e:
                    print(f"prep_office_bundle: REFUSED: {e}", file=sys.stderr)
                    return 3
                sums.append(f"{hashlib.sha256(data).hexdigest()}  {os.path.relpath(p, root)}")
        open(os.path.join(root, "SHA256SUMS"), "w").write("\n".join(sorted(sums, key=lambda s: s.split()[-1])) + "\n")
        os.makedirs(a.out, exist_ok=True)
        zp = os.path.join(a.out, chain_id + ".zip")
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for dp, _, fs in os.walk(root):
                for f in sorted(fs):
                    p = os.path.join(dp, f)
                    z.write(p, os.path.join(chain_id, os.path.relpath(p, root)))
        os.makedirs(a.scratch, exist_ok=True)
        json.dump({"office_chain": chain_id, "pipeline_bundle": mid}, open(os.path.join(a.scratch, "office_idmap.json"), "w"), indent=1)
        print(json.dumps({"zip": zp, "bytes": os.path.getsize(zp), "sha256": hashlib.sha256(open(zp, "rb").read()).hexdigest(), "chain": chain_id, "g6_ok": g6["ok"],
                          "area_newell_m2": round(total_newell, 3), "area_roofjson_m2": want, "facets": len(res["facets"]),
                          "failed": [c["name"] for c in g6["checks"] if not c["ok"]], "walls": [(w["side"], w["eave_height_above_terrain_m"]) for w in wall_rows]}))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
