#!/usr/bin/env python3
"""build_body.py - the house body (everything under and around the roof) as a Blender collection "HouseBody", exported to body.glb.

    pip install bpy==5.3.0 shapely numpy pillow        (Python 3.13)
    python3 build_body.py [--inputs inputs] [--roof-in inputs/roof_in.json] [--outline OUTLINE.json] [--out out]
                          [--preview] [--samples 24] [--no-export] [--chimneys roof_items.json]

Inputs (neutral, from prep_inputs.py): roof planes + 3-ft lidar cells in the roof.json local frame (x east, y north, z up, 0 = lidar
ground under the house). A new outline (the roof-history consensus) or a refit roof.json rebuilds the whole body in this one command.
Outputs in --out: body.glb (HouseBody only, same recentre / Y-up frame as roof.glb), body.blend (the collection with its procedural
materials), body.json (every element: value label, source, dimensions with a +-, notes), and with --preview four elevation PNGs.
The roof mesh is never touched: it is only read (planes in, nothing out; the preview draws its own copy and does not export it).

Value labels: Draft | Inferred | Illustrative (nothing here is Measured, so nothing here may price). Every number has a +-.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from body_geom import Mesh  # noqa: E402
from body_house import House, PM_HEIGHT  # noqa: E402

HOUSEBODY = "HouseBody"

# material name -> (base colour, roughness, metallic, notes). Colours are linear-ish sRGB picks, see body.json "materials".
MATS = {
    "siding": ((0.105, 0.135, 0.185), 0.78, 0.0, "horizontal lap siding, dark slate blue-grey (street image)"),
    "trim": ((0.86, 0.86, 0.83), 0.55, 0.0, "white painted trim, window frames, corner boards, fascia (street image)"),
    "concrete": ((0.43, 0.43, 0.41), 0.92, 0.0, "poured concrete"),
    "glass": ((0.015, 0.022, 0.03), 0.03, 0.0, "dark reflective glass (no transmission: no light leaks, no caustics)"),
    "interior": ((0.012, 0.012, 0.014), 1.0, 0.0, "dark matte backing behind glass and inside the shell"),
    "door": ((0.80, 0.77, 0.66), 0.6, 0.0, "light-coloured entry doors (street image)"),
    "door_garage": ((0.88, 0.88, 0.86), 0.55, 0.0, "white barn-style garage door (street image)"),
    "gutter": ((0.86, 0.86, 0.84), 0.38, 0.0, "white gutters and downspouts (street image)"),
    "soffit": ((0.84, 0.84, 0.81), 0.6, 0.0, "white soffit"),
    "wood_deck": ((0.34, 0.26, 0.18), 0.85, 0.0, "weathered pressure-treated deck wood (typical, not seen)"),
    "wood_rail": ((0.40, 0.31, 0.22), 0.85, 0.0, "deck rail wood (typical, not seen)"),
    "porch_wood": ((0.38, 0.30, 0.22), 0.85, 0.0, "porch boards (typical, not seen)"),
    "metal_ac": ((0.74, 0.75, 0.74), 0.5, 0.2, "A/C condenser casing"),
    "masonry": ((0.62, 0.50, 0.38), 0.9, 0.0, "light tan masonry chimney (street image)"),
    "brick": ((0.42, 0.15, 0.10), 0.9, 0.0, "red brick chimney (owner-supplied back view)"),
    "earth": ((0.20, 0.18, 0.12), 1.0, 0.0, "bare earth patch under the house (the GPU lane's terrain look applies outside it)"),
}


# ----------------------------------------------------------------------------------------------------------- record
def make_record(H: House, args):
    els = []
    for e in H.elements:
        allv = np.vstack([np.array(m.v) for m in e.parts.values() if m.v])
        tri = sum(len(m.triangles()) for m in e.parts.values())
        els.append({"id": e.id, "kind": e.kind, "label": e.label, "source": e.source, "dims": e.dims, "notes": e.notes,
                    "materials": sorted(e.parts), "triangles": int(tri),
                    "bbox_min": [round(float(v), 3) for v in allv.min(0)], "bbox_max": [round(float(v), 3) for v in allv.max(0)]})
    walls = []
    for w in H.walls:
        raw = np.array([H.terrain_raw.z(*(w.a + w.fr.t * s)) for s in w.s])
        walls.append({"id": w.id, "facing": w.facing, "azimuth_out_deg": round(w.az_out, 1), "length_m": round(w.L, 3), "kind": w.kind,
                      "garage": w.garage, "runs": [[round(a, 2), round(b, 2), k] for a, b, k in w.runs],
                      "top_mean_m": round(float(w.top.mean()), 3), "ground_mean_m": round(float(w.ground.mean()), 3),
                      "ground_raw_dtm_mean_m": round(float(raw.mean()), 3), "height_mean_m": round(float((w.top - w.ground).mean()), 3),
                      "height_pm_m": round(PM_HEIGHT, 2), "pm": {"length_m": 0.3, "top_m": 0.2, "ground_m": 0.2, "height_m": round(PM_HEIGHT, 2), "azimuth_deg": 3.0},
                      "wall_a": [round(float(v), 3) for v in w.a], "wall_b": [round(float(v), 3) for v in w.b]})
    cr = H.county
    rec = {
        "schema": "house-body/1",
        "about": "House body for the office: walls, foundation, openings, deck, steps, A/C, soffit and gutters, under and around a "
                 "separately measured roof. Local frame x east, y north, z up, z = 0 at the lidar ground under the house.",
        "labels": {"Draft": "from an outline or a rule only, nothing fitted", "Inferred": "from public data (2019 lidar, county record, roof fit) by a stated rule",
                   "Measured": "none here: nothing in this body is measured on site, so nothing in it may price",
                   "Illustrative": "the 3D look only (typical size and position), not a quantity"},
        "units": {"length": "m", "area": "m2", "angle": "deg"},
        "every_number_has_pm": True,
        "inputs": {"roof": {"tier": H.roof_in.get("source_tier"), "about": H.roof_in.get("about"), "standin": H.roof_in.get("standin"),
                            "roof_z_sigma_m": H.roof_in.get("roof_z_sigma_m")},
                   "outline": H.outline_info, "lidar": H.site.get("source"), "county_record": cr,
                   "owner_facts": H.roof_in.get("owner_facts")},
        "frame": {"glb_recentre_xy": H.roof_in.get("glb_recentre_xy"), "glb_note": H.roof_in.get("glb_recentre_note"),
                  "blend_frame": "local (no shift): x east, y north, z up"},
        "constants": {"roof_assembly_below_roof_surface_m": {"value": 0.20, "pm": 0.05, "label": "Illustrative"},
                      "overhang_m": {"value": 0.3048, "pm": 0.1, "label": "Illustrative", "source": "12 in default of the measure lane, not measured"},
                      "wall_thickness_m": {"value": 0.20, "pm": 0.05, "label": "Illustrative"},
                      "stem_above_grade_m": {"value": 0.40, "pm": 0.15, "label": "Illustrative"},
                      "height_pm_m": {"value": round(PM_HEIGHT, 3), "label": "Inferred", "source": "2 x sqrt(roof sigma 0.12^2 + bare-earth sigma 0.10^2)"}},
        "first_floor": {"z_m": round(H.ffe, 3), "pm": 0.10, "label": H.ffe_info["label"], "source": H.ffe_info["note"]},
        "ground": {"source": "2019 3-ft bare-earth cells re-estimated under and beside the footprint and the deck (the state model interpolates "
                             "across buildings); cells re-estimated: %d; halo %.1f m" % (H.terrain.refilled_cells, H.mask_halo),
                   "sigma_m": 0.10, "label": "Inferred"},
        "deck": ({"label": "Inferred", **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in H.deck["info"].items()},
                  "top_z_m": round(H.deck["top_z"], 3), "rail_height_m": 1.0,
                  "pm": {"depth_m": 0.5, "length_m": 1.5, "s_m": 0.5, "area_m2": round(0.15 * H.deck["info"]["area_m2"], 2), "top_z_m": 0.05, "rail_height_m": 0.1},
                  "pm_note": "area +-15%: the county 320 ft2 may be stale; length is derived from it; depth +-0.5 m from the lidar rail line (one 0.9 m cell)"}
                 if H.deck else None),
        "ground_patch_polygon_xy": getattr(H, "ground_patch_polygon", None),
        "ground_patch_note": "cut your terrain faces inside this polygon (local frame, plus your shift) and use the ground_patch object; its edge sits on unchanged lidar cells",
        "walls": walls,
        "openings": [{"id": o.id, "wall": o.wall, "kind": o.kind, "level": o.level, "s_m": round(o.s_c, 3), "width_m": round(o.w, 3),
                      "z0_m": round(o.z0, 3), "z1_m": round(o.z1, 3), "label": "Illustrative",
                      "pm": {"s_m": 0.5, "width_m": 0.15, "z_m": 0.15}} for o in H.openings],
        "dropped_openings": H.dropped_openings,
        "elements": els,
        "materials": {k: {"base_color": v[0], "roughness": v[1], "note": v[3]} for k, v in MATS.items()},
        "render_settings_note": "Cycles, 128 samples, denoise, noise threshold 0.1, GPU only are the owner's settings, applied by the GPU lane; "
                                "the materials use no transmission, no volume and no emission, so they converge at these settings.",
        "excluded": ["vehicles", "trailers", "toys", "yard items", "the basketball hoop", "roof items (roof lane)", "exact chimney positions (placed Illustratively near the ridge until the roof lane gives them)"],
    }
    return rec


# --------------------------------------------------------------------------------------------------------- bpy side
def bpy_build(H: House, out_dir, args, roof_for_preview=None):
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0          # no body.blend1 backup
    scene = bpy.context.scene
    col = bpy.data.collections.new(HOUSEBODY)
    scene.collection.children.link(col)
    mats = {}

    def material(name):
        if name in mats:
            return mats[name]
        base, rough, metal, note = MATS[name]
        m = bpy.data.materials.new("hb_" + name)
        m.use_nodes = True
        nt = m.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = (*base, 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        if name == "glass":
            bsdf.inputs["Specular IOR Level"].default_value = 0.9
        if name == "siding":
            # lap lines: a sawtooth band texture in object Z (one band = 0.14 m, the 5.5 in exposure) drives a dark shadow line at the
            # lower edge of each board and a small bump; the geometry stays flat. Cycles band period = 2*pi/(20*scale)... measured:
            # scale 2.24 gives 12 bands per 1.6 m.
            tc = nt.nodes.new("ShaderNodeTexCoord")
            wv = nt.nodes.new("ShaderNodeTexWave")
            wv.wave_type = "BANDS"
            wv.bands_direction = "Z"
            wv.wave_profile = "SAW"
            wv.inputs["Scale"].default_value = 2.24
            wv.inputs["Distortion"].default_value = 0.0
            cr = nt.nodes.new("ShaderNodeValToRGB")
            cr.color_ramp.elements[0].position = 0.0
            cr.color_ramp.elements[0].color = (0.55, 0.55, 0.55, 1)
            cr.color_ramp.elements[1].position = 0.12
            cr.color_ramp.elements[1].color = (1, 1, 1, 1)
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type = "RGBA"
            mx.blend_type = "MULTIPLY"
            mx.inputs["Factor"].default_value = 1.0
            mx.inputs[6].default_value = (*base, 1.0)
            bp = nt.nodes.new("ShaderNodeBump")
            bp.inputs["Strength"].default_value = 0.8
            bp.inputs["Distance"].default_value = 0.003
            nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
            nt.links.new(wv.outputs["Fac"], cr.inputs["Fac"])
            nt.links.new(cr.outputs["Color"], mx.inputs[7])
            nt.links.new(mx.outputs[2], bsdf.inputs["Base Color"])
            nt.links.new(wv.outputs["Fac"], bp.inputs["Height"])
            nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
        if name in ("concrete", "wood_deck", "wood_rail", "porch_wood", "masonry"):
            tc = nt.nodes.new("ShaderNodeTexCoord")
            nz = nt.nodes.new("ShaderNodeTexNoise")
            nz.inputs["Scale"].default_value = 90.0 if name != "concrete" else 40.0
            nz.inputs["Detail"].default_value = 3.0
            bp = nt.nodes.new("ShaderNodeBump")
            bp.inputs["Strength"].default_value = 0.12
            bp.inputs["Distance"].default_value = 0.004
            nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
            nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
            nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
        mats[name] = m
        return m

    def make_obj(name, mesh: Mesh, mat, label, source, collection):
        me = bpy.data.meshes.new(name)
        verts = [tuple(v) for v in mesh.v]
        me.from_pydata(verts, [], [tuple(f) for f in mesh.f])
        me.update(calc_edges=True)
        me.validate(verbose=False)
        ob = bpy.data.objects.new(name, me)
        collection.objects.link(ob)
        ob.data.materials.append(material(mat))
        for p in me.polygons:
            p.use_smooth = False
        ob["hb_label"] = label
        ob["hb_source"] = source[:240]
        return ob

    objs = []
    for e in H.elements:
        for mat, mesh in e.parts.items():
            if mesh.empty():
                continue
            nm = e.id if len(e.parts) == 1 else "%s.%s" % (e.id, mat)
            objs.append(make_obj(nm, mesh, mat, e.label, e.source, col))
    H.object_names = {e.id: [(e.id if len(e.parts) == 1 else "%s.%s" % (e.id, m)) for m, mm in e.parts.items() if not mm.empty()] for e in H.elements}
    os.makedirs(out_dir, exist_ok=True)
    cx, cy = H.roof_in.get("glb_recentre_xy", [0.0, 0.0])
    scene.render.filepath = "//render_"          # no absolute path in the saved blend
    if not args.no_export:
        # body.blend: the collection alone (procedural materials), local frame
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, "body.blend"), compress=False, relative_remap=False)
        # body.glb: recentred like roof.glb (shift baked into the vertices), Y up
        def shift(dx, dy):
            bpy.ops.object.select_all(action="DESELECT")
            for ob in objs:
                ob.select_set(True)
                ob.location = (ob.location[0] + dx, ob.location[1] + dy, ob.location[2])
            bpy.context.view_layer.objects.active = objs[0]
            bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
        shift(-cx, -cy)
        bpy.ops.object.select_all(action="DESELECT")
        for ob in objs:
            ob.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        bpy.ops.export_scene.gltf(filepath=os.path.join(out_dir, "body.glb"), export_format="GLB", use_selection=True, export_apply=True,
                                  export_yup=True, export_extras=True, export_materials="EXPORT", export_cameras=False, export_lights=False)
        shift(cx, cy)
    if args.preview:
        preview(H, out_dir, args, col, material)
    return objs


def preview(H: House, out_dir, args, body_col, material):
    import bpy
    from mathutils import Vector

    scene = bpy.context.scene
    pv = bpy.data.collections.new("PreviewOnly")
    scene.collection.children.link(pv)
    # roof copy (preview only; never exported), terrain patch (raw bare earth and the refilled ground), sun and sky
    roof = Mesh()
    for tri in H.roof.triangles():
        roof.tri(*[tuple(p) for p in tri])
    me = bpy.data.meshes.new("preview_roof")
    me.from_pydata([tuple(v) for v in roof.v], [], [tuple(f) for f in roof.f])
    ob = bpy.data.objects.new("preview_roof", me)
    pv.objects.link(ob)
    rm = bpy.data.materials.new("pv_roof")
    rm.use_nodes = True
    rm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.16, 0.17, 1)
    rm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.92
    me.materials.append(rm)
    # ground patch from the refilled cells around the house
    b0 = H.roof.union.bounds
    pad = 9.0
    bounds = (b0[0] - pad, b0[1] - pad, b0[2] + pad, b0[3] + pad)
    from body_geom import Terrain
    gmesh = H.terrain.mesh(bounds)
    # close the patch into a block so the elevations show a clean ground section
    gz = np.array(gmesh.v)
    zmin = float(gz[:, 2].min()) - 1.5
    edge = {}
    for f in gmesh.f:
        for i in range(len(f)):
            a_, b_ = f[i], f[(i + 1) % len(f)]
            edge[(min(a_, b_), max(a_, b_))] = edge.get((min(a_, b_), max(a_, b_)), 0) + 1
    for f in list(gmesh.f):
        for i in range(len(f)):
            a_, b_ = f[i], f[(i + 1) % len(f)]
            if edge[(min(a_, b_), max(a_, b_))] == 1:
                pa, pb = gmesh.v[a_], gmesh.v[b_]
                gmesh.quad((pa[0], pa[1], zmin), (pb[0], pb[1], zmin), pb, pa)
    ge = bpy.data.meshes.new("preview_ground")
    ge.from_pydata([tuple(v) for v in gmesh.v], [], [tuple(f) for f in gmesh.f])
    go = bpy.data.objects.new("preview_ground", ge)
    pv.objects.link(go)
    gm = bpy.data.materials.new("pv_ground")
    gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.20, 0.19, 0.12, 1)
    gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1.0
    ge.materials.append(gm)
    # world: simple sky colour, a sun
    w = bpy.data.worlds.new("pv_world")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.55, 0.68, 0.88, 1)
    bg.inputs["Strength"].default_value = 1.0
    scene.world = w
    sun = bpy.data.lights.new("pv_sun", "SUN")
    sun.energy = 4.0
    sun.angle = math.radians(2.0)
    so = bpy.data.objects.new("pv_sun", sun)
    pv.objects.link(so)
    so.rotation_euler = (math.radians(50), 0, math.radians(215))
    # render settings: the owner's Cycles settings, CPU and few samples here
    scene.render.engine = "CYCLES"
    cy = scene.cycles
    cy.device = "CPU"
    cy.samples = args.samples
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.1
    cy.use_denoising = True
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    scene.render.resolution_x, scene.render.resolution_y = 1200, 640
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    cam = bpy.data.cameras.new("pv_cam")
    cam.type = "ORTHO"
    co = bpy.data.objects.new("pv_cam", cam)
    scene.collection.objects.link(co)
    scene.camera = co
    xs, ys = b0[0::2], b0[1::2]
    ctr = Vector(((b0[0] + b0[2]) / 2, (b0[1] + b0[3]) / 2, 1.0))
    axis = (H.theta % 90) - 90                      # main ridge direction as a math angle (about -13.6 deg)
    for key, base_az in ((() if args.only_cams else (("S", 180.0), ("E", 90.0), ("N", 0.0), ("W", 270.0)))):
        az = base_az + (-axis)                       # true azimuth of the wall normal for a house turned by the roof axis
        # camera sits out along the outward normal and looks back at the house
        d = Vector((math.sin(math.radians(az)), math.cos(math.radians(az)), 0.0))
        co.location = ctr + d * 60 + Vector((0, 0, 0.5))
        look = (ctr - co.location)
        co.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
        cam.ortho_scale = 26.0 if key in ("S", "N") else 28.0
        scene.render.filepath = os.path.join(out_dir, "elev_%s.png" % key)
        bpy.ops.render.render(write_still=True)
        print("preview", key, scene.render.filepath, flush=True)
    if not args.only_cams:
        try:
            from PIL import Image, ImageDraw
            tiles = []
            for key in ("S", "E", "N", "W"):
                im = Image.open(os.path.join(out_dir, "elev_%s.png" % key)).convert("RGB").crop((100, 60, 1100, 600)).resize((640, 346), Image.LANCZOS)
                ImageDraw.Draw(im).text((8, 6), {"S": "South (front)", "E": "East", "N": "North (back)", "W": "West"}[key], fill=(20, 20, 20))
                tiles.append(im)
            sheet = Image.new("RGB", (1280, 692), "white")
            for i, im in enumerate(tiles):
                sheet.paste(im, ((i % 2) * 640, (i // 2) * 346))
            sheet.save(os.path.join(out_dir, "preview_elevations.jpg"), quality=82)
        except Exception as ex:      # the montage is a convenience
            print("montage skipped:", ex)
    for spec in (args.cam or []):
        # name:x,y,z:tx,ty,tz:lens  (local metres; a perspective close-up)
        nm, p, t, ln = spec.split(":")
        px_, py_, pz_ = (float(v) for v in p.split(","))
        tx_, ty_, tz_ = (float(v) for v in t.split(","))
        cam.type = "PERSP"
        cam.lens = float(ln)
        scene.render.resolution_x, scene.render.resolution_y = 1100, 750
        co.location = Vector((px_, py_, pz_))
        co.rotation_euler = (Vector((tx_, ty_, tz_)) - co.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = os.path.join(out_dir, "cam_%s.png" % nm)
        bpy.ops.render.render(write_still=True)
        print("preview", nm, scene.render.filepath, flush=True)
    if args.persp:
        cam.type = "PERSP"
        cam.lens = 32.0
        scene.render.resolution_x, scene.render.resolution_y = 1200, 800
        for key, az, dist, hgt in (("SW", 180.0 + 40.0, 34.0, 9.0), ("NE", 40.0, 34.0, 10.0)):
            a2 = az - axis
            d = Vector((math.sin(math.radians(a2)), math.cos(math.radians(a2)), 0.0))
            co.location = ctr + d * dist + Vector((0, 0, hgt))
            look = (ctr + Vector((0, 0, 0.5))) - co.location
            co.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
            scene.render.filepath = os.path.join(out_dir, "persp_%s.png" % key)
            bpy.ops.render.render(write_still=True)
            print("preview", key, scene.render.filepath, flush=True)


# ------------------------------------------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inputs", default=os.path.join(HERE, "inputs"))
    ap.add_argument("--roof-in", default=None, help="roof planes json (default inputs/roof_in.json)")
    ap.add_argument("--outline", default=None, help="outline json {polygon: [[x, y], ...]} (default inputs/outline_fused.json if present)")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--chimneys", default=None, help="json list of chimney items given by the roof lane (x, y, w, d, yaw_deg, top_above_roof_m)")
    ap.add_argument("--preview", action="store_true", help="render four elevation PNGs with Cycles on the CPU")
    ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--persp", action="store_true", help="two extra perspective previews (SW, NE)")
    ap.add_argument("--cam", action="append", help="extra preview camera name:x,y,z:tx,ty,tz:lens (local metres)")
    ap.add_argument("--only-cams", action="store_true", help="skip the four elevations")
    ap.add_argument("--no-export", action="store_true")
    ap.add_argument("--no-bpy", action="store_true", help="geometry and body.json only (no Blender)")
    ap.add_argument("--check", action="store_true", help="run check_body.py on the result")
    args = ap.parse_args()
    ri = args.roof_in
    ol = args.outline
    if ol is None and os.path.exists(os.path.join(args.inputs, "outline_fused.json")):
        ol = os.path.join(args.inputs, "outline_fused.json")
    H = House(args.inputs, ri, ol)
    items = json.load(open(args.chimneys)) if args.chimneys else None
    H.build(items)
    rec = make_record(H, args)
    os.makedirs(args.out, exist_ok=True)
    if not args.no_bpy:
        bpy_build(H, args.out, args)
        for e in rec["elements"]:
            e["objects"] = H.object_names.get(e["id"], [])
    json.dump(rec, open(os.path.join(args.out, "body.json"), "w"), indent=1)
    tri = sum(e["triangles"] for e in rec["elements"])
    print("body: %d elements, %d triangles, %d walls, %d openings -> %s" % (len(rec["elements"]), tri, len(rec["walls"]), len(rec["openings"]), args.out))
    if args.check:
        import check_body
        return check_body.main(["--write", "--out", args.out, "--inputs", args.inputs] + (["--roof-in", ri] if ri else []) + (["--outline", ol] if ol else []))
    return 0


if __name__ == "__main__":
    sys.exit(main())
