#!/usr/bin/env python3
"""J4 synthetic sensor: seeded houses -> exact geometry -> synthetic DSM + leaning 5 cm ortho rendered by Blender (Cycles), for the
precision answer-key gate. TEST INPUTS ONLY: nothing made here is a measurement of a real roof.

    pip install bpy==5.3.0 numpy shapely scipy pillow      # Python 3.13
    python3 j4_synthetic_sensor.py --out j4_out --first 0 --count 24 --samples 128 [--device GPU]
    python3 j4_score.py --dir j4_out --out j4_out/gate.json   # needs no Blender; offline; one command

Per house <out>/h<seed>/ : truth.json (wings = the answer key, lines with 3D ends and lengths, plan dimensions), dsm.npz (cell centres
X, Y and Z above ground, 0.9144 m cells, random grid offset, 8 pts/m2, 0.10 m vertical noise, mean binned), ortho.png (8 bit grey,
5.107 cm/px, 700 x 700 px), meta.json (lean L, registration offset R, camera height, sun, seed, image geometry x0, y0).

Sensor model (the same as roofmeasure/precision/synth.py's numpy renderer, but shaded by Cycles so the test does not share the
algorithm's own renderer):
  * the camera is a pinhole at height H (700-1200 m) above a nadir point chosen so a point at height z appears z*(L + (xy - c)/H)
    away; the image is orthorectified to the BARE GROUND plane (every ortho pixel samples the ray through its ground point), so
    roofs and walls lean exactly as in a county orthophoto;
  * sun az 207 deg, el 50 deg (sun lamp, strength 3, a little sky light); roofs: procedural shingle courses and tabs, random albedo;
    walls inset 0.35 m under the roof edge down to the ground; lawn with grass-scale noise;
  * a random registration offset R (+-0.5 m) between aerial and DSM frames; Gaussian blur 1.4 px and noise 2.5 grey levels are added
    after rendering (lens/JPEG stand-in).
Runs in about 20 s per house on a CPU at 64 samples; on the RTX PRO 6000 box all 24 houses take a few minutes.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".claude", "skills", "rooftec-roof-measure", "scripts"))

from roofmeasure.precision import synth as S, wings as WG, edgefit as E  # noqa: E402

MPP = 0.05107
HALF = 17.0
NPX = int(round(2 * HALF / MPP))
NRES = 2048


def build_scene(house):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    th = house.theta
    c, s = math.cos(th), math.sin(th)

    def w3(u, v, z):
        return (c * u - s * v, s * u + c * v, z)

    def add_mesh(name, verts, faces, mat):
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        me.update()
        ob = bpy.data.objects.new(name, me)
        sc.collection.objects.link(ob)
        ob.data.materials.append(mat)
        return ob

    def material(name, base, rough=0.9, shingle=False):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        bsdf.inputs["Roughness"].default_value = rough
        if shingle:
            tex = nt.nodes.new("ShaderNodeTexBrick")
            tex.inputs["Color1"].default_value = (base, base, base, 1)
            tex.inputs["Color2"].default_value = (base * 0.85, base * 0.85, base * 0.85, 1)
            tex.inputs["Mortar"].default_value = (base * 0.7, base * 0.7, base * 0.7, 1)
            tex.inputs["Scale"].default_value = 3.3
            tex.inputs["Mortar Size"].default_value = 0.01
            tex.inputs["Brick Width"].default_value = 0.5
            tex.inputs["Row Height"].default_value = 0.25
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        else:
            bsdf.inputs["Base Color"].default_value = (base, base, base, 1)
        return m

    rng = np.random.default_rng(house.seed + 7)
    roof_m = material("roof", float(rng.uniform(0.14, 0.34)), shingle=True)
    wall_m = material("wall", float(rng.uniform(0.35, 0.6)))
    gr = bpy.data.materials.new("ground")
    gr.use_nodes = True
    nt = gr.node_tree
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 40.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    base = float(rng.uniform(0.22, 0.38))
    ramp.color_ramp.elements[0].color = (base * 0.8,) * 3 + (1,)
    ramp.color_ramp.elements[1].color = (base * 1.15,) * 3 + (1,)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    add_mesh("ground", [(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [(0, 1, 2, 3)], gr)
    for f in WG.facets(house.wings):
        polys = [f["poly"]] if f["poly"].geom_type == "Polygon" else list(f["poly"].geoms)
        for pg in polys:
            ring = list(pg.exterior.coords)[:-1]
            verts = [w3(u, v, WG._z(f["abc"], (u, v))) for u, v in ring]
            add_mesh("roof_" + f["name"], verts, [tuple(range(len(verts)))], roof_m)
    inner = WG.outline(house.wings).buffer(-0.35)
    geoms = [inner] if inner.geom_type == "Polygon" else list(inner.geoms)
    for g in geoms:
        ring = list(g.exterior.coords)
        for a, b in zip(ring[:-1], ring[1:]):
            za = float(WG.roof_height(house.wings, np.array(a[0]), np.array(a[1])))
            zb = float(WG.roof_height(house.wings, np.array(b[0]), np.array(b[1])))
            za = za if np.isfinite(za) else house.meta.get("he", 2.8)
            zb = zb if np.isfinite(zb) else house.meta.get("he", 2.8)
            add_mesh("wall", [w3(a[0], a[1], 0), w3(b[0], b[1], 0), w3(b[0], b[1], zb), w3(a[0], a[1], za)], [(0, 1, 2, 3)], wall_m)
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = 3.0
    sun.angle = math.radians(0.53)
    so = bpy.data.objects.new("sun", sun)
    sc.collection.objects.link(so)
    saz, sel = math.radians(213.0), math.radians(49.0)
    # sun direction toward the sun: (sin az cos el, cos az cos el, sin el); the lamp points along -z of its own frame
    d = np.array([math.sin(saz) * math.cos(sel), math.cos(saz) * math.cos(sel), math.sin(sel)])
    so.rotation_euler = (math.acos(d[2]), 0.0, math.atan2(d[0], -d[1]))
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
    sc.world = world
    return sc


def render_house(seed, kind, out_dir, samples, device):
    import bpy
    house = S.random_house(seed, kind)
    rng = np.random.default_rng(seed)
    tilt = math.radians(rng.uniform(7, 20))
    az = math.radians(rng.uniform(0, 360))
    L = math.tan(tilt) * np.array([math.cos(az), math.sin(az)])
    R = rng.uniform(-0.5, 0.5, 2)
    Hc = float(rng.uniform(700, 1200))
    sc = build_scene(house)
    # camera: nadir point N = -L*Hc (so displacement = z (P - N)/H = z (L + P/H)); perspective with a long lens
    N = -L * Hc
    cam_d = bpy.data.cameras.new("cam")
    cam_d.lens = 650.0
    cam_d.sensor_width = 36.0
    cam_d.clip_end = 5000
    cam = bpy.data.objects.new("cam", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.location = (N[0], N[1], Hc)
    # look at the house centre (origin): the lens FOV is narrow, so pixels map to the ground plane by a near-affine homography
    target = np.array([0.0, 0.0, 0.0])
    v = target - np.array([N[0], N[1], Hc])
    v /= np.linalg.norm(v)
    cam.rotation_euler = (math.acos(-v[2]) if False else 0.0, 0.0, 0.0)
    import mathutils
    quat = mathutils.Vector(v).to_track_quat("-Z", "Y")
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = quat
    nres = NRES
    sc.render.resolution_x = nres
    sc.render.resolution_y = nres
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = False
    if device == "GPU":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for t in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = t
                prefs.get_devices()
                for d in prefs.devices:
                    d.use = True
                sc.cycles.device = "GPU"
                break
            except Exception:
                continue
    sc.view_settings.view_transform = "Standard"
    path = os.path.join(out_dir, "_persp.png")
    sc.render.filepath = path
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "BW"
    bpy.ops.render.render(write_still=True)
    # orthorectify to the ground plane: for every ortho pixel (ground point X) find the camera pixel of the ray through X
    from PIL import Image
    persp = np.array(Image.open(path).convert("L"), float)
    cpos = np.array([N[0], N[1], Hc])
    right = np.array(cam.matrix_world.to_3x3() @ mathutils.Vector((1, 0, 0)))
    up = np.array(cam.matrix_world.to_3x3() @ mathutils.Vector((0, 1, 0)))
    fwd = np.array(cam.matrix_world.to_3x3() @ mathutils.Vector((0, 0, -1)))
    f_px = cam_d.lens / cam_d.sensor_width * nres
    xs = -HALF + (np.arange(NPX) + 0.5) * MPP
    ys = HALF - (np.arange(NPX) + 0.5) * MPP
    GX, GY = np.meshgrid(xs, ys)
    Dx, Dy, Dz = GX - cpos[0], GY - cpos[1], 0.0 - cpos[2]
    dz = Dx * fwd[0] + Dy * fwd[1] + Dz * fwd[2]
    u = (Dx * right[0] + Dy * right[1] + Dz * right[2]) / dz * f_px + nres / 2
    w = -(Dx * up[0] + Dy * up[1] + Dz * up[2]) / dz * f_px + nres / 2
    img = E.bilinear(persp, u, w)
    rr = np.random.default_rng(seed + 11)
    img = E.gauss_blur(img, 1.4) + rr.normal(0, 2.5, img.shape)
    img = np.clip(img, 0, 255)
    os.remove(path)
    return house, img, L, R, Hc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="j4_out")
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--count", type=int, default=24)
    ap.add_argument("--samples", type=int, default=128)
    ap.add_argument("--device", default="CPU")
    ap.add_argument("--stat", default="mean,max,tin", help="DSM variants to write, comma separated: mean, max (highest hit per cell), tin (TIN sampled at the cell centre)")
    a = ap.parse_args()
    from PIL import Image
    kinds = ["office", "gable", "T", "hip", "L", "office"]
    for seed in range(a.first, a.first + a.count):
        d = os.path.join(a.out, "h%03d" % seed)
        os.makedirs(d, exist_ok=True)
        house, img, L, R, Hc = render_house(seed, kinds[seed % len(kinds)], d, a.samples, a.device)
        # registration offset: the aerial's frame is the DSM frame shifted by R, so its origin moves by R
        for st in a.stat.split(","):
            dsm = S.make_dsm(house, seed, half=HALF, stat=st)
            np.savez_compressed(os.path.join(d, "dsm_%s.npz" % st), X=dsm["X"], Y=dsm["Y"], Z=dsm["Z"], cell=dsm["cell"])
        Image.fromarray(img.astype(np.uint8)).save(os.path.join(d, "ortho.png"))
        lines = [{"id": l["id"], "type": l["type"], "a": l["a"].tolist(), "b": l["b"].tolist(), "lengthM": l["lengthM"]} for l in WG.lines(house.wings)]
        truth = {"seed": seed, "kind": house.meta["kind"], "theta": house.theta, "hidden": house.meta["hidden"], "he": house.meta["he"],
                 "wings": [{"params": w.params(), "axis": w.axis, "hip": w.hip, "u0": w.u0, "u1": w.u1, "v0": w.v0, "v1": w.v1, "he": w.he, "t": w.ta} for w in house.wings],
                 "lines": lines, "plan": WG.plan_dims(house.wings)}
        json.dump(truth, open(os.path.join(d, "truth.json"), "w"), indent=1)
        meta = {"seed": seed, "L": L.tolist(), "R": R.tolist(), "cameraHeightM": Hc, "sun": [213.0, 49.0], "mPerPx": MPP, "x0": -HALF + float(R[0]), "y0": HALF + float(R[1]),
                "dsmVariants": a.stat.split(","), "note": "synthetic test input; x0, y0 already include R"}
        json.dump(meta, open(os.path.join(d, "meta.json"), "w"), indent=1)
        print("house", seed, house.meta["kind"], "done")


if __name__ == "__main__":
    main()
