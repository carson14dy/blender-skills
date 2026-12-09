#!/usr/bin/env python3
"""check_passes.py - the deterministic CHECK renders of one frozen house model (J2). Needs bpy; GPU (OptiX / CUDA) or CPU.

    python3 check_passes.py MODEL.blend CHECK_SPEC.json OUTDIR [--device gpu|cpu] [--scale 1.0] [--samples 1]

Nothing generative, nothing decorative: flat emission colours, one sample, pixel filter width ~0 (no anti-aliasing), no
denoiser, no tone mapping (view transform Standard, 8-bit sRGB PNG), black world, ground hidden. Read the colour of a
pixel back exactly with the table in check_spec.json (colours).

Per camera in CHECK_SPEC.json:
    id_<name>.png        per-face ID render: roof facet i = colours.facets[i], walls, props, background (black)
    depth_<name>.exr     Z pass (float32, metres along the view axis) for the cameras that list "depth"
    edges_<name>.png     every roof edge, 1 px wide, coloured by kind (ridge, hip, valley, eave, rake, flashing; colours.edges)
    edges_visible_<name>.png  the same, only where the edge is not hidden behind other geometry
    cam_<name>.json      the exact camera used (matrix, projection, size) so a result can be re-projected
Also writes passes.json (timings, device, unique colours per image) and prints one progress line per image.
Exit codes: 0 done, 1 input error, 4 a GPU was asked for and Cycles found none.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import rg_common as C  # noqa: E402


def setup_device(sc, device):
    if device == "cpu":
        sc.cycles.device = "CPU"
        return "CPU"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        try:
            prefs.refresh_devices()
        except AttributeError:
            prefs.get_devices()
        devs = [d for d in prefs.devices if d.type == kind]
        if devs:
            for d in prefs.devices:
                d.use = d.type == kind
            sc.cycles.device = "GPU"
            return f"GPU {kind}: " + ", ".join(sorted({d.name for d in devs}))
    print("check_passes: --device gpu but Cycles finds no GPU (OptiX / CUDA / HIP / oneAPI / Metal)", file=sys.stderr)
    raise SystemExit(4)


def emission_material(name, rgb8):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    lin = C.srgb_to_linear(rgb8)
    em.inputs["Color"].default_value = (lin[0], lin[1], lin[2], 1.0)
    em.inputs["Strength"].default_value = 1.0
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], out.inputs[0])
    return m


def setup_scene(spec, device, samples):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    desc = setup_device(sc, device)
    cy.samples = samples
    cy.use_adaptive_sampling = False
    cy.use_denoising = False
    cy.max_bounces = 0
    cy.diffuse_bounces = cy.glossy_bounces = cy.transmission_bounces = cy.volume_bounces = 0
    cy.transparent_max_bounces = 0
    cy.pixel_filter_type = "BOX"
    cy.filter_width = 0.01          # the smallest Cycles accepts: one sample, centre of the pixel, no blending
    try:
        cy.use_light_tree = False
    except AttributeError:
        pass
    sc.render.use_motion_blur = False
    sc.render.film_transparent = False
    sc.render.dither_intensity = 0.0
    vs = sc.view_settings
    vs.view_transform = "Standard"
    try:
        vs.look = "None"
    except TypeError:
        pass
    vs.exposure = 0.0
    vs.gamma = 1.0
    sc.display_settings.display_device = "sRGB"
    sc.sequencer_colorspace_settings.name = "sRGB"
    sc.render.resolution_percentage = 100
    sc.render.pixel_aspect_x = sc.render.pixel_aspect_y = 1.0
    sc.render.use_persistent_data = True
    # black world
    w = bpy.data.worlds.new("check-world")
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs[0].default_value = (0, 0, 0, 1)
    bg.inputs[1].default_value = 0.0
    nt.links.new(bg.outputs[0], nt.nodes.new("ShaderNodeOutputWorld").inputs[0])
    sc.world = w
    for o in list(bpy.data.objects):
        if o.type == "LIGHT":
            bpy.data.objects.remove(o, do_unlink=True)
    return sc, desc


def is_roof(o):
    """roof facet object: build_models' 'Roof' / 'Roof F<i>' names, or any mesh in the 'Roof facets' collection (the pipeline's own office model
    names them 'F1 3.8-12'...)"""
    return o.name == "Roof" or o.name.startswith("Roof F") or any(c.name == "Roof facets" for c in o.users_collection)


def assign_materials(spec):
    col = spec["colours"]
    fm = [emission_material(f"id-facet-{i}", c) for i, c in enumerate(col["facets"])]
    wall_m = emission_material("id-walls", col["walls"])
    prop_m = emission_material("id-props", col["props"])
    n_unlabelled = 0
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        if o.name.startswith(("Ground", "Terrain")) or any(c.name == "Site" for c in o.users_collection):
            o.hide_render = True                  # grade plane / lidar terrain / draped site: not part of the roof check
            continue
        if o.hide_render:                         # hidden in the model itself (the house body replaces the pipeline Walls/Details)
            continue
        if any(c.name == "HouseBody" for c in o.users_collection) and o.name.startswith("ground_patch"):
            o.hide_render = True                  # bare earth under the footprint: ground, not part of the roof check
            continue
        me = o.data
        me.materials.clear()
        if is_roof(o):
            for m in fm:
                me.materials.append(m)
            me.materials.append(prop_m)          # roof faces outside every kept facet (clutter)
            attr = me.attributes.get("facet_id")
            for i, p in enumerate(me.polygons):
                fid = attr.data[i].value if attr else -1
                if fid < 0 or fid >= len(fm):
                    p.material_index = len(fm)
                    n_unlabelled += 1
                else:
                    p.material_index = fid
        elif o.name.startswith("Walls") or (any(c.name == "HouseBody" for c in o.users_collection) and o.name.startswith("wall_")):
            me.materials.append(wall_m)
        else:
            me.materials.append(prop_m)
        for p in me.polygons:
            if not (is_roof(o)):
                p.material_index = 0
    return n_unlabelled


def make_camera(c):
    cd = bpy.data.cameras.new("chk")
    ob = bpy.data.objects.new("chk", cd)
    bpy.context.scene.collection.objects.link(ob)
    if c["type"] == "ortho":
        cd.type = "ORTHO"
        cd.ortho_scale = float(c["ortho_scale"])
    else:
        cd.type = "PERSP"
        cd.sensor_fit = "VERTICAL"
        cd.sensor_height = 24.0
        cd.lens_unit = "FOV"
        cd.angle_y = math.radians(float(c["fov_v_deg"]))
    cd.shift_x = cd.shift_y = 0.0
    cd.clip_start, cd.clip_end = float(c.get("near", 0.05)), float(c.get("far", 3000.0))
    ob.matrix_world = Matrix(c["matrix_world"])
    bpy.context.view_layer.update()
    return ob


def visible_at(scene, dg, cam, p, tol=0.06):
    """Is the world point p seen by the camera (nothing nearer along the ray)?"""
    cam_loc = cam.matrix_world.translation
    if cam.data.type == "ORTHO":
        d = (cam.matrix_world.to_quaternion() @ Vector((0, 0, -1))).normalized()
        o = p - d * 500.0
    else:
        o = cam_loc.copy()
        d = (p - o).normalized()
    dist = (p - o).dot(d)
    ok, loc, nrm, idx, ob, mat = scene.ray_cast(dg, o, d, distance=dist + 1.0)
    if not ok:
        return True
    return (loc - o).dot(d) >= dist - tol


def draw_edges(cam, sc, edges, w, h, colours, visible_only, dg):
    im = Image.new("RGB", (w, h), tuple(colours["background"]))
    dr = ImageDraw.Draw(im)
    scale = {"x": 1, "y": 1}
    for e in edges:
        a, b = Vector(e["a"]), Vector(e["b"])
        L = (b - a).length
        n = max(2, int(math.ceil(L / 0.02)))
        pts = []
        for i in range(n + 1):
            p = a + (b - a) * (i / n)
            q = world_to_camera_view(sc, cam, p)
            if q.z <= 0:
                pts.append(None)
                continue
            px = (q.x * w, (1.0 - q.y) * h)
            vis = True
            if visible_only:
                vis = visible_at(sc, dg, cam, p)
            pts.append((px, vis))
        col = tuple(colours["edges"][e["kind"]])
        for p0, p1 in zip(pts[:-1], pts[1:]):
            if p0 is None or p1 is None or not (p0[1] and p1[1]):
                continue
            dr.line([p0[0], p1[0]], fill=col, width=1)
    return im


def unique_colours(path):
    a = np.asarray(Image.open(path).convert("RGB")).reshape(-1, 3)
    u, n = np.unique(a, axis=0, return_counts=True)
    order = np.argsort(-n)[:24]
    return {"n_unique": int(len(u)), "top": [[list(map(int, u[i])), int(n[i])] for i in order]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("blend")
    ap.add_argument("spec")
    ap.add_argument("outdir")
    ap.add_argument("--device", choices=("gpu", "cpu"), default="gpu")
    ap.add_argument("--scale", type=float, default=1.0, help="image size multiplier (smoke tests)")
    ap.add_argument("--samples", type=int, default=1)
    ap.add_argument("--only", help="comma list of camera names")
    a = ap.parse_args(argv)
    spec = json.load(open(a.spec))
    os.makedirs(a.outdir, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.blend))
    sc, desc = setup_scene(spec, a.device, a.samples)
    print(f"check_passes: device {desc}", flush=True)
    n_unl = assign_materials(spec)
    edges = json.load(open(os.path.join(os.path.dirname(os.path.abspath(a.spec)), "facets.json")))["edges"] \
        if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(a.spec)), "facets.json")) else spec["edges"]
    log = {"device": desc, "samples": a.samples, "filter_width": 0.01, "denoise": False, "unlabelled_roof_faces": n_unl,
           "cameras": {}, "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    t_all = time.time()
    names = set(a.only.split(",")) if a.only else None
    for c in spec["cameras"]:
        if names and c["name"] not in names:
            continue
        w, h = max(8, int(round(c["width"] * a.scale))), max(8, int(round(c["height"] * a.scale)))
        cam = make_camera(c)
        if a.scale != 1.0 and c["type"] == "ortho":
            pass            # the same extent in fewer pixels: ortho_scale is unchanged
        sc.camera = cam
        sc.render.resolution_x, sc.render.resolution_y = w, h
        rec = {"size": [w, h]}
        t0 = time.time()
        sc.render.image_settings.media_type = "IMAGE"
        sc.render.image_settings.file_format = "PNG"
        sc.render.image_settings.color_mode = "RGB"
        sc.render.image_settings.color_depth = "8"
        sc.render.image_settings.compression = 15
        sc.render.use_file_extension = False
        sc.view_layers[0].use_pass_z = False
        p_id = os.path.join(a.outdir, f"id_{c['name']}.png")
        sc.render.filepath = p_id
        bpy.ops.render.render(write_still=True)
        rec["id_s"] = round(time.time() - t0, 2)
        rec["id_colours"] = unique_colours(p_id)
        if "depth" in c.get("passes", []):
            t1 = time.time()
            sc.view_layers[0].use_pass_z = True
            im = sc.render.image_settings
            im.media_type = "MULTI_LAYER_IMAGE"
            im.file_format, im.color_depth, im.exr_codec = "OPEN_EXR_MULTILAYER", "32", "ZIP"
            sc.render.filepath = os.path.join(a.outdir, f"depth_{c['name']}.exr")
            bpy.ops.render.render(write_still=True)
            sc.view_layers[0].use_pass_z = False
            rec["depth_s"] = round(time.time() - t1, 2)
        if "edges" in c.get("passes", []):
            dg = bpy.context.evaluated_depsgraph_get()
            draw_edges(cam, sc, edges, w, h, spec["colours"], False, dg).save(os.path.join(a.outdir, f"edges_{c['name']}.png"))
            draw_edges(cam, sc, edges, w, h, spec["colours"], True, dg).save(os.path.join(a.outdir, f"edges_visible_{c['name']}.png"))
        info = {k: c[k] for k in c if k not in ("passes",)} | {"size": [w, h]}
        if "px_per_m" in info:
            info["px_per_m"] = info["px_per_m"] * (w / c["width"])      # smoke runs with --scale: the pixel size changes
        json.dump(info, open(os.path.join(a.outdir, f"cam_{c['name']}.json"), "w"), indent=1)
        rec["total_s"] = round(time.time() - t0, 2)
        log["cameras"][c["name"]] = rec
        print(f"check_passes: {c['name']} {w}x{h} {rec['total_s']}s ({rec['id_colours']['n_unique']} colours)", flush=True)
        bpy.data.objects.remove(cam, do_unlink=True)
    log["total_s"] = round(time.time() - t_all, 2)
    log["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    C.jdump(os.path.join(a.outdir, "passes.json"), log)
    print(f"check_passes: done {len(log['cameras'])} cameras in {log['total_s']}s on {desc}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else None))
