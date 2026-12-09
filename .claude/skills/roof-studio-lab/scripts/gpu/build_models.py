#!/usr/bin/env python3
"""build_models.py - the studio's house models -> frozen .blend files, with gate G6 on each.

    python3 build_models.py SITE_DIR FIELD_DIR OUT_DIR [--blender-suite ../blender-suite] [--only sf,mo-desk,mo-field]
    (needs bpy: the scratch venv, pip install bpy==5.3.0 numpy pillow)

Variants (neutral keys; the key -> house mapping stays in scratch notes, never in a bundle):
    sf        the Sioux Falls test house (houses/<id>.gltf.json)
    mo-desk   the Rooftec Missoula office desk estimate (houses/<id>.gltf.json, roof.json)
    mo-field  the same office after the field-confirm form with 4/12 on every face and both tapes +3 % (made by
              make_field_variant.mjs with the studio's own js/measure.js)

For each variant OUT_DIR/<key>/ gets model.blend (collections Walls, Roof facets, Props, Site; a flat grade plane;
neutral object names; a per-face `facet_id` attribute on the roof meshes), facets.json (facets, edges by kind, frame) and
g6.json. Gate G6 (runbook section 5): measure_mesh.py from Blender-Suite, run unmodified on the roof mesh, must give the
house's total sloped roof area within 0.5 % and each face's pitch within 0.5 % (or, where the house record only gives
a pitch with a sigma, within that sigma) of roof.json / detail.json / the studio card. Exit 1 if any gate fails.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import rg_common as C  # noqa: E402

AREA_TOL_PCT = 0.5
PITCH_TOL_PCT = 0.5


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def run_measure_mesh(suite, bm_roof_objs, out_json):
    """measure_mesh.py unmodified (PM_ARGS), on one welded copy of the roof in world coordinates."""
    bm, _, _ = C.merged_bmesh(bm_roof_objs)
    me = bpy.data.meshes.new("g6-roof")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("G6Roof", me)
    bpy.context.scene.collection.objects.link(ob)
    path = os.path.join(suite, "property-model-pipeline", "scripts", "blender", "measure_mesh.py")
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        runpy.run_path(path, init_globals={"PM_ARGS": ["--object", "G6Roof", "--out", out_json]}, run_name="__main__")
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.meshes.remove(me)
    with open(out_json) as f:
        return json.load(f)


def match_pitch(facets, expected):
    """Pair each measured facet with the expected plane of nearest azimuth (flat planes pair by area)."""
    used, rows = set(), []
    for f in sorted(facets, key=lambda x: -x["area_m2"]):
        best, bd = None, 1e9
        for j, e in enumerate(expected):
            if j in used:
                continue
            if f["azimuth"] is None or e.get("azimuth") is None:
                d = abs(f["area_m2"] - e["area_m2"])
            else:
                d = abs((f["azimuth"] - e["azimuth"] + 180) % 360 - 180) + 0.01 * abs(f["area_m2"] - e["area_m2"])
            if d < bd:
                best, bd = j, d
        if best is not None:
            used.add(best)
            rows.append((f, expected[best]))
    return rows


def gate(g6, name, ok, warn=False, **kw):
    """warn=True: recorded (ok stays False in the row) but does not stop the run: per-plane area is not a G6 criterion
    (total area and per-face pitch are); where the studio rebuilds corners as exact plane intersections the shared
    boundary between two faces moves, so single-face areas differ from recompute()'s while the total agrees."""
    g6["checks"].append({"name": name, "ok": bool(ok), "warn": bool(warn), **kw})
    if not ok and not warn:
        g6["ok"] = False


def freeze_scene(key, objs, res, ground_z):
    """Neutral names, collections, grade plane; per-face facet ids on the roof meshes. Returns (roof, walls, props)."""
    roof, walls = C.roof_objects(objs), C.wall_objects(objs)
    props = [o for o in objs if o.type == "MESH" and o not in roof and o not in walls]
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    sc = bpy.context.scene
    cols = {n: bpy.data.collections.new(n) for n in ("Walls", "Roof facets", "Props", "Site")}
    for c in cols.values():
        sc.collection.children.link(c)
    for o in list(o for o in bpy.data.objects):
        for c in list(o.users_collection):
            c.objects.unlink(o)
    # per-face facet id: merged face order = objects in `roof` order, faces in polygon order
    offset = 0
    for o in roof:
        attr = o.data.attributes.new("facet_id", "INT", "FACE")
        for i in range(len(o.data.polygons)):
            fi = res["src_to_face"][offset + i]
            attr.data[i].value = res["face_label"].get(fi, -1) if fi >= 0 else -1
        offset += len(o.data.polygons)
        cols["Roof facets"].objects.link(o)
    for o in walls:
        cols["Walls"].objects.link(o)
    for n, o in enumerate(props):
        o.name = f"prop-{n}"
        cols["Props"].objects.link(o)
    # a flat grade plane (no terrain, no vegetation)
    me = bpy.data.meshes.new("grade")
    s = 400.0
    me.from_pydata([(-s, -s, ground_z), (s, -s, ground_z), (s, s, ground_z), (-s, s, ground_z)], [], [(0, 1, 2, 3)])
    g = bpy.data.objects.new("Ground (grade)", me)
    cols["Site"].objects.link(g)
    m = bpy.data.materials.new("grade")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    if b:
        b.inputs["Base Color"].default_value = (0.20, 0.21, 0.17, 1.0)
        b.inputs["Roughness"].default_value = 0.95
    me.materials.append(m)
    sc.unit_settings.system = "METRIC"
    return roof, walls, props


def scrub_props():
    """The glTF importer keeps the asset block (generator, copyright / attribution text) as custom properties: drop every
    custom property and text block, so a bundle carries geometry and colours only."""
    n = 0
    for name in ("scenes", "objects", "meshes", "materials", "collections", "cameras", "lights", "worlds", "node_groups", "images"):
        for idb in getattr(bpy.data, name):
            for k in list(idb.keys()):
                del idb[k]
                n += 1
    for t in list(bpy.data.texts):
        bpy.data.texts.remove(t)
    return n


def scrub_names():
    """No digit runs of 4+ (house numbers) and no 'address' words in any datablock name."""
    rx = re.compile(r"\d{4,}")
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.collections):
        for idb in list(coll):
            if rx.search(idb.name) or "address" in idb.name.lower():
                idb.name = "item-" + str(abs(hash(idb.name)) % 10 ** 6)


def build_variant(key, glb, site, suite, out_root, field_dir):
    reset()
    objs = C.import_gltf(glb)
    roof, walls = C.roof_objects(objs), C.wall_objects(objs)
    out = os.path.join(out_root, key)
    os.makedirs(out, exist_ok=True)
    wall_bvh = C.bvh_of(walls)
    bm, owner, src_to_face = C.merged_bmesh(roof)
    res = C.roof_facets(bm, wall_bvh=wall_bvh)
    res["edges"] = C.geometric_edges(bm, res["face_label"], res["facets"], wall_bvh=wall_bvh)
    res["edges_m"] = {}
    for e in res["edges"]:
        res["edges_m"][e["kind"]] = res["edges_m"].get(e["kind"], 0.0) + e["length_m"]
    bm.free()
    tmp = os.path.join(out, "measure_mesh.json")
    mm = run_measure_mesh(suite, roof, tmp)
    g6 = {"variant": key, "ok": True, "tolerance_pct": {"area": AREA_TOL_PCT, "pitch": PITCH_TOL_PCT}, "checks": [],
          "measure_mesh": {"roof_area_m2": mm["roof_area_m2"], "roof_area_ft2": mm["roof_area_sqft"],
                           "clutter_m2": mm["clutter_area_m2"], "edges_m": mm["edges_m"],
                           "facets": [{"area_m2": f["area_m2"], "pitch_in12": f["pitch_rise_per_12"], "azimuth": f["azimuth"]}
                                      for f in mm["facets"]]},
          "ours": {"roof_area_m2": res["area_m2"], "edges_m": res["edges_m"],
                   "facets": [{k: f[k] for k in ("id", "area_m2", "pitch_in12", "azimuth")} for f in res["facets"]]}}
    # our facet rules must reproduce measure_mesh.py
    gate(g6, "facets_equal_measure_mesh", len(res["facets"]) == len(mm["facets"]) and
         abs(res["area_m2"] - mm["roof_area_m2"]) <= 1e-6 * mm["roof_area_m2"],
         ours=len(res["facets"]), measure_mesh=len(mm["facets"]))
    frame = {"origin": "model origin = the glTF origin; x east, y north, z up, metres"}
    houses = os.path.join(site, "houses")
    if key == "sf":
        det = json.load(open(os.path.join(houses, "1601-s-discovery-ave", "detail.json")))
        ver = det["verified"]
        main_p = float(re.match(r"([\d.]+)", det["pitch"]["main"]).group(1))
        gar_p = float(re.match(r"([\d.]+)", det["pitch"]["garage"]).group(1))
        sig_main = float(re.search(r"±\s*([\d.]+)", det["pitch"]["main"]).group(1))
        sig_gar = float(re.search(r"±\s*([\d.]+)", det["pitch"]["garage"]).group(1))
        want_area = ver["areaM2"]
        err = 100 * (mm["roof_area_m2"] - want_area) / want_area
        gate(g6, "total_area_vs_detail_json", abs(err) <= AREA_TOL_PCT, expected_m2=want_area, measured_m2=mm["roof_area_m2"], error_pct=err,
             source="detail.json verified.areaM2 (studio card: 2,388 ft2 / 23.9 sq)")
        for f in mm["facets"]:
            p = f["pitch_rise_per_12"]
            dm, dg = abs(p - main_p), abs(p - gar_p)
            near, sig, nm = (main_p, sig_main, "main") if dm <= dg else (gar_p, sig_gar, "garage")
            rel = 100 * abs(p - near) / near
            gate(g6, f"pitch_facet_{f['id']}", rel <= PITCH_TOL_PCT or abs(p - near) <= sig,
                 measured_in12=p, expected_in12=near, which=nm, error_pct=rel, sigma_in12=sig, azimuth=f["azimuth"],
                 area_m2=f["area_m2"])
        g6["lines_vs_detail"] = {k: {"detail_m": ver.get(k2), "ours_m": res["edges_m"].get(k)} for k, k2 in
                                 (("ridge", "ridgeM"), ("valley", "valleyM"), ("eave", "eaveM"), ("rake", "rakeM"))}
        g6["lines_vs_detail"]["flashing"] = {"detail_m": (ver.get("stepFlashingM", 0) + ver.get("headwallM", 0)),
                                             "ours_m": res["edges_m"].get("flashing")}
        frame["house_slot"] = "sf"
    else:
        if key == "mo-desk":
            doc = json.load(open(os.path.join(houses, "missoula-office", "roof.json")))
            planes = doc["planes"]
            want_area = doc["summary"]["slopedAreaM2"]
            polys = [p["polygon"] for p in planes]
            src = "roof.json planes (slopedAreaM2 %.2f)" % want_area
        else:
            doc = json.load(open(os.path.join(field_dir, "missoula-field.json")))
            planes = doc["planes"]
            want_area = doc["totals"]["areaM2"]
            polys = [p["polygon"] for p in planes]
            src = "measure.js recompute totals.areaM2 %.2f" % want_area
        err = 100 * (mm["roof_area_m2"] - want_area) / want_area
        gate(g6, "total_area_vs_" + ("roof_json" if key == "mo-desk" else "measure_js"), abs(err) <= AREA_TOL_PCT,
             expected_m2=want_area, measured_m2=mm["roof_area_m2"], error_pct=err, source=src)
        if key == "mo-desk":
            et = doc["summary"]["edgeTotals"]
            g6["lines_vs_detail"] = {k: {"detail_m": et[k]["lengthM"], "ours_m": res["edges_m"].get(k)} for k in ("ridge", "valley", "eave", "rake")}
        exp = [{"area_m2": p["areaM2"], "pitch_in12": p["pitchIn12"], "azimuth": p.get("azimuthDeg"), "id": p["id"]} for p in planes]
        for f, e in match_pitch(mm["facets"], [dict(x) for x in exp]):
            p = f["pitch_rise_per_12"]
            rel = 100 * abs(p - e["pitch_in12"]) / e["pitch_in12"]
            ra = 100 * abs(f["area_m2"] - e["area_m2"]) / e["area_m2"]
            gate(g6, f"plane_{e['id']}_pitch", rel <= PITCH_TOL_PCT, measured_in12=p, expected_in12=e["pitch_in12"], error_pct=rel,
                 azimuth_measured=f["azimuth"], azimuth_expected=e["azimuth"])
            gate(g6, f"plane_{e['id']}_area", ra <= AREA_TOL_PCT, warn=(key == "mo-field"), measured_m2=f["area_m2"], expected_m2=e["area_m2"], error_pct=ra)
        # the roof.json frame -> model frame shift: the studio's GLB is centred on the roof bounding box
        xs = [c[0] for poly in polys for c in poly]
        ys = [c[1] for poly in polys for c in poly]
        shift = [(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2]
        if key == "mo-field":
            shift = doc["glbCentreXY"]
        # every roof.json vertex (minus the shift) must be a mesh vertex of the model (mm)
        verts = [o.matrix_world @ v.co for o in roof for v in o.data.vertices]
        worst = 0.0
        for poly in polys:
            for c in poly:
                p = Vector((c[0] - shift[0], c[1] - shift[1], c[2]))
                worst = max(worst, min((p - v).length for v in verts))
        gate(g6, "roofjson_vertices_on_mesh", worst < 0.01, warn=(key == "mo-field"), worst_m=worst, note="roof.json vertex minus frame shift vs nearest mesh vertex")
        frame["roof_json_to_model_shift_xy"] = shift
        frame["note"] = "model x,y = roof.json x,y minus roof_json_to_model_shift_xy; z is the same"
    ground_z = min(C.world_bbox(walls)[0][2], C.world_bbox(roof)[0][2]) if walls else C.world_bbox(roof)[0][2]
    g6["ground_z"] = ground_z
    res["src_to_face"] = src_to_face
    roof, walls, props = freeze_scene(key, objs, res, ground_z)
    scrub_names()
    scrub_props()
    bb_w, bb_r = C.world_bbox(walls) or C.world_bbox(roof), C.world_bbox(roof)
    facets = {"variant": key, "facets": [{k: f[k] for k in ("id", "area_m2", "pitch_in12", "pitch_deg", "azimuth", "normal", "centre")}
                                         for f in res["facets"]],
              "edges": res["edges"], "edges_m": res["edges_m"], "area_m2": res["area_m2"], "ground_z": ground_z,
              "bbox": {"walls": bb_w, "roof": bb_r}, "frame": frame,
              "colours": {"facets": [list(C.facet_colour(f["id"])) for f in res["facets"]], "walls": list(C.WALL_COLOUR),
                          "props": list(C.OTHER_COLOUR), "background": list(C.BACKGROUND), "edges": {k: list(v) for k, v in C.EDGE_COLOURS.items()}}}
    C.jdump(os.path.join(out, "facets.json"), facets)
    C.jdump(os.path.join(out, "g6.json"), g6)
    os.remove(tmp)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "model.blend"), compress=False)
    return g6


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("site")
    ap.add_argument("field_dir")
    ap.add_argument("out")
    ap.add_argument("--blender-suite", default=os.path.join(HERE, "..", "..", "..", "..", "..", "blender-suite"))
    ap.add_argument("--only", default="sf,mo-desk,mo-field")
    a = ap.parse_args()
    suite = os.path.abspath(a.blender_suite)
    houses = os.path.join(a.site, "houses")
    src = {"sf": os.path.join(houses, "1601-s-discovery-ave.gltf.json"),
           "mo-desk": os.path.join(houses, "missoula-office.gltf.json"),
           "mo-field": os.path.join(a.field_dir, "missoula-field.glb")}
    allok = True
    for key in a.only.split(","):
        g = build_variant(key, src[key], a.site, suite, a.out, a.field_dir)
        bad = [c["name"] for c in g["checks"] if not c["ok"] and not c.get("warn")]
        print(f"G6 {key}: {'PASS' if g['ok'] else 'STOP'}  roof {g['measure_mesh']['roof_area_m2']:.3f} m2  "
              f"facets {len(g['measure_mesh']['facets'])}  failed: {bad or 'none'}")
        allok &= g["ok"]
    sys.exit(0 if allok else 1)


if __name__ == "__main__":
    main()
