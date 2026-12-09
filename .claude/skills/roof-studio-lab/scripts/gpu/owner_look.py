"""owner_look.py - the owner's RTX PRO 6000 render profile (render_rtx6000.py, "rtx6000/1") and the true-displacement shingle roof, for the BEAUTY renders (J1).

Not used by the J2 check passes (flat emission IDs, 1 sample, no denoiser: measurement checks, not beauty renders).

apply_owner_settings(bpy, sc, tier="beauty"):  render_rtx6000.apply_profile (never edited here): OptiX only (every CPU device off),
    persistent data, no auto tile, 3840x2160, adaptive threshold 0.01, 1024 samples (2048 with RTX6000_HEAVY=1), OIDN RGB_ALBEDO_NORMAL on
    the GPU with ACCURATE prefilter, GPU compositor, AgX Medium High Contrast, 16-bit RGBA PNG, viewport preview 128 + denoise.
    SystemExit(4) without an OptiX GPU (RTX6000_ALLOW_CPU=1 is a rehearsal-only switch, never set on the box).
readback(bpy, sc): every setting read back from the scene at render time (what is written into the manifest).
apply_roof_displacement(bpy, sc, ...): the roof as true displacement of real-scale architectural laminated asphalt shingles:
    strips 39 3/8 x 13 1/4 in, 5 5/8 in exposure, laminated tab pattern, staggered offset per course, a starter course at the
    eave, relief <= 6 mm, outward only (midlevel 0), no displacement within 1 cm of a roof-plane edge (a 1 cm ramp from 0 to full
    over the next 1 cm, built into the mesh), Simple subdivision (planes stay flat, corners do not round), adaptive subdivision
    (Cycles, dicing 1 px). The measured mesh is untouched in the .blend: the displaced copy is built in memory for the render
    and the original roof meshes are hidden from rendering only.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import threading
import time

import render_rtx6000 as RR   # the owner's RTX PRO 6000 profile ("rtx6000/1"): values live there, never copied here

OWNER = {"profile": RR.PROFILE_ID, "tier": "beauty", "samples_min": RR.BEAUTY["samples"], "adaptive_threshold": RR.BEAUTY["adaptive_threshold"],
         "resolution": RR.BEAUTY["resolution"], "preview_samples": RR.BEAUTY["preview_samples"]}
MAX_DISP_M = 0.006
EDGE_GUARD_M = 0.01
# real-scale architectural shingle (metres): strip 39 3/8 x 13 1/4 in, exposure 5 5/8 in, tab = a third of the strip
IN = 0.0254
STRIP_L = 39.375 * IN
EXPOSURE = 5.625 * IN
TAB_W = STRIP_L / 3.0


# ------------------------------------------------------------------------------------------------ settings
def apply_owner_settings(bpy, sc, tier="beauty"):
    """The rtx6000/1 profile (beauty tier: 3840x2160, 1024 samples, threshold 0.01, OptiX only, GPU OIDN accurate, GPU compositor, AgX
    Medium High Contrast, 16-bit RGBA PNG). SystemExit(4) without an OptiX GPU. Returns 'OPTIX' (or None in a CPU rehearsal)."""
    heavy = True if os.environ.get("RTX6000_HEAVY") == "1" else False
    info = RR.apply_profile(bpy, sc, tier=tier, heavy=heavy if tier == "beauty" else None, set_output=False)
    kind = info["optix"]["compute_device_type"] if info["optix"]["gpus"] else None
    print("owner_look: rtx6000/1 applied:", json.dumps({"tier": tier, "optix": info["optix"], "samples_reason": info.get("samples_reason")}), flush=True)
    return kind


def readback(bpy, sc):
    rb = RR.readback(bpy, sc)
    rb["profile"] = RR.PROFILE_ID
    rb["dicing_rate"] = sc.cycles.dicing_rate
    rb["final_denoise"] = {"use_denoising": rb["use_denoising"], "denoiser": rb["denoiser"], "denoising_use_gpu": rb["denoising_use_gpu"]}
    return rb


class Vram:
    """Peak GPU memory (MB, nvidia-smi) between reset() and peak(): a sampler thread, 1 s."""

    def __init__(self):
        self.peak_mb = None
        self._run = True
        self._cur = 0.0
        self._t = threading.Thread(target=self._loop, daemon=True)
        self._t.start()

    def _loop(self):
        while self._run:
            try:
                out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True,
                                     text=True, timeout=5).stdout.split()
                if out:
                    v = max(float(x) for x in out)
                    self._cur = max(self._cur, v)
            except Exception:                                   # noqa: BLE001 - no nvidia-smi: stays None
                self._cur = 0.0
            time.sleep(1.0)

    def reset(self):
        self._cur = 0.0

    def peak(self):
        return self._cur or None


# ------------------------------------------------------------------------------------------------ shingle material
def _node(nt, kind, loc, **inputs):
    n = nt.nodes.new(kind)
    n.location = loc
    for k, v in inputs.items():
        if k in n.inputs:
            n.inputs[k].default_value = v
    return n


def _math(nt, op, a, b=None, clamp=False, loc=(0, 0)):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    n.location = loc
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = float(v)
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def shingle_material(bpy, base_rgb, name="owner shingle", flat_white=False):
    """Procedural shingle height (<= 6 mm) + colour, on the UV map 'UVMap' (u along the eave, v up the slope from the eave, metres)
    and the point attribute 'dmask' (0 on a 1 cm band at every plane edge, ramping to 1 over the next 1 cm)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    uv = _node(nt, "ShaderNodeUVMap", (-1800, 0))
    uv.uv_map = "UVMap"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv.outputs["UV"], sep.inputs[0])
    U, V = sep.outputs[0], sep.outputs[1]
    # course number and position inside the exposure (0 at the butt edge, 1 at the next course)
    vc = _math(nt, "DIVIDE", V, EXPOSURE)
    course = _math(nt, "FLOOR", vc)
    fv = _math(nt, "FRACT", vc)
    # stagger: a random offset (0..strip length) per course
    wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "1D"
    nt.links.new(course, wn.inputs["W"])
    off = _math(nt, "MULTIPLY", wn.outputs["Value"], STRIP_L)
    un = _math(nt, "ADD", U, off)
    tabpos = _math(nt, "FRACT", _math(nt, "DIVIDE", un, TAB_W))
    strip = _math(nt, "FLOOR", _math(nt, "DIVIDE", un, STRIP_L))
    # sawtooth in the exposure: thick butt edge falling to the cover of the next course
    inv = _math(nt, "SUBTRACT", 1.0, fv)
    saw = _math(nt, "POWER", inv, 1.6)
    butt = _math(nt, "MULTIPLY", saw, 0.0042)
    # laminated tab slots: narrow cut-outs between tabs in the lower part of the exposure
    slot_w = _math(nt, "LESS_THAN", tabpos, 0.035)
    low = _math(nt, "LESS_THAN", fv, 0.62)
    slot = _math(nt, "MULTIPLY", slot_w, low)
    slot_f = _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", slot, 0.55))
    # strip-to-strip lift (a few tenths of a mm), granule grain
    strip_rand = nt.nodes.new("ShaderNodeTexWhiteNoise")
    strip_rand.noise_dimensions = "2D"
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(strip, comb.inputs[0])
    nt.links.new(course, comb.inputs[1])
    nt.links.new(comb.outputs[0], strip_rand.inputs["Vector"]) if "Vector" in strip_rand.inputs else None
    lift = _math(nt, "MULTIPLY", strip_rand.outputs["Value"], 0.0004)
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.noise_dimensions = "2D"
    nz.inputs["Scale"].default_value = 420.0
    nz.inputs["Detail"].default_value = 3.0
    nt.links.new(uv.outputs["UV"], nz.inputs["Vector"])
    grain = _math(nt, "MULTIPLY", nz.outputs["Fac"], 0.0006)
    starter = _math(nt, "MULTIPLY", _math(nt, "LESS_THAN", course, 0.5), 0.0010)     # starter course at the eave
    h = _math(nt, "ADD", _math(nt, "MULTIPLY", butt, slot_f), _math(nt, "ADD", _math(nt, "ADD", lift, grain), starter))
    h = _math(nt, "MINIMUM", h, MAX_DISP_M)
    h = _math(nt, "MAXIMUM", h, 0.0)
    att = nt.nodes.new("ShaderNodeAttribute")
    att.attribute_type = "GEOMETRY"
    att.attribute_name = "dmask"
    hm = _math(nt, "MULTIPLY", h, att.outputs["Fac"])
    disp = nt.nodes.new("ShaderNodeDisplacement")
    disp.space = "OBJECT"
    disp.inputs["Midlevel"].default_value = 0.0
    disp.inputs["Scale"].default_value = 1.0
    nt.links.new(hm, disp.inputs["Height"])
    # colour: the measured/weathered grey, small variation per course and per strip, darker in the slots
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    vary = _math(nt, "ADD", _math(nt, "MULTIPLY", wn.outputs["Value"], 0.10), 0.95)
    mixc = nt.nodes.new("ShaderNodeMix")
    mixc.data_type = "RGBA"
    mixc.blend_type = "MULTIPLY"
    mixc.inputs[0].default_value = 1.0
    mixc.inputs[6].default_value = (base_rgb[0], base_rgb[1], base_rgb[2], 1.0)
    vv = nt.nodes.new("ShaderNodeCombineColor")
    for i in range(3):
        nt.links.new(vary, vv.inputs[i])
    nt.links.new(vv.outputs[0], mixc.inputs[7])
    darken = _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", slot, 0.45))
    dv = nt.nodes.new("ShaderNodeCombineColor")
    for i in range(3):
        nt.links.new(darken, dv.inputs[i])
    mix2 = nt.nodes.new("ShaderNodeMix")
    mix2.data_type = "RGBA"
    mix2.blend_type = "MULTIPLY"
    mix2.inputs[0].default_value = 1.0
    nt.links.new(mixc.outputs[2], mix2.inputs[6])
    nt.links.new(dv.outputs[0], mix2.inputs[7])
    nt.links.new(mix2.outputs[2], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.92
    if flat_white:                                   # silhouette check: same displacement, white emission, nothing else
        em = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(em.outputs[0], out.inputs["Surface"])
    else:
        nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    nt.links.new(disp.outputs[0], out.inputs["Displacement"])
    mat.displacement_method = "DISPLACEMENT"          # true displacement: not bump, not BOTH
    return mat


# ------------------------------------------------------------------------------------------------ the displaced roof copy
def _roof_objects(bpy):
    coll = bpy.data.collections.get("Roof facets")
    objs = [o for o in (coll.all_objects if coll else []) if o.type == "MESH"]
    if not objs:
        objs = [o for o in bpy.data.objects if o.type == "MESH" and (o.name == "Roof" or o.name.startswith("Roof F"))]
    return objs


def _base_colour(objs):
    for o in objs:
        for m in o.data.materials:
            if m and m.use_nodes:
                b = m.node_tree.nodes.get("Principled BSDF")
                if b:
                    c = b.inputs["Base Color"].default_value
                    return (c[0], c[1], c[2])
    return (0.13, 0.125, 0.12)


def apply_roof_displacement(bpy, sc, scripts_dir, dicing_px=1.0, base_rgb=None, flat_white=False):
    """Replace the roof in the RENDER by a displaced shingle copy. Returns an info dict (for the manifest)."""
    import sys
    sys.path.insert(0, scripts_dir)
    import bmesh
    from mathutils import Vector
    import rg_common as C
    objs = _roof_objects(bpy)
    if not objs:
        return {"displacement": "no roof objects found: nothing displaced"}
    bm, owner, src_to_face = C.merged_bmesh(objs)
    res = C.roof_facets(bm)
    label = res["face_label"]
    dm = bm.verts.layers.float.new("dmask")
    uvl = bm.loops.layers.uv.new("UVMap")
    for v in bm.verts:
        v[dm] = 0.0
    inner_all = []
    info_f = []
    bm.faces.ensure_lookup_table()
    facet_faces = [[bm.faces[i] for i in f["faces"]] for f in res["facets"]]   # BMFace objects: they survive the insets
    for f, faces in zip(res["facets"], facet_faces):
        n = Vector(f["normal"])
        az = f["azimuth"]
        if az is None:
            down = Vector((0, -1, 0))
        else:
            r = math.radians(az)
            down = Vector((math.sin(r), math.cos(r), 0))
        s = (down - n * down.dot(n))
        s = s.normalized() if s.length > 1e-9 else Vector((0, -1, 0))
        a = s.cross(n).normalized()
        verts = {v for fc in faces for v in fc.verts}
        v0 = min((p.co.dot(-s)) for p in verts)
        for fc in faces:
            for lp in fc.loops:
                lp[uvl].uv = (lp.vert.co.dot(a), lp.vert.co.dot(-s) - v0)
        # two 1 cm insets: ring 1 (0..1 cm) mask 0, ring 2 (1..2 cm) ramps to 1, the interior is 1
        for v in verts:
            v[dm] = 0.0
        r1 = bmesh.ops.inset_region(bm, faces=faces, thickness=EDGE_GUARD_M, use_boundary=True, use_even_offset=True, use_interpolate=True)
        inner = [fc for fc in faces if fc.is_valid]
        for v in {v for fc in inner for v in fc.verts}:
            v[dm] = 0.0
        r2 = bmesh.ops.inset_region(bm, faces=inner, thickness=EDGE_GUARD_M, use_boundary=True, use_even_offset=True, use_interpolate=True)
        for v in {v for fc in inner for v in fc.verts}:
            v[dm] = 1.0
        inner_all.extend(inner)
        info_f.append({"facet": f["id"], "area_m2": f["area_m2"], "pitch_in12": f["pitch_in12"]})
    bm.normal_update()
    me = bpy.data.meshes.new("roof-displaced")
    bm.to_mesh(me)
    bm.free()
    mat = shingle_material(bpy, base_rgb or _base_colour(objs), flat_white=flat_white)
    me.materials.append(mat)
    ob = bpy.data.objects.new("Roof (displaced)", me)
    (bpy.data.collections.get("Roof facets") or sc.collection).objects.link(ob)
    mod = ob.modifiers.new("Subdivision", "SUBSURF")
    mod.subdivision_type = "SIMPLE"
    mod.use_adaptive_subdivision = True
    mod.adaptive_pixel_size = float(dicing_px)
    mod.levels = 0
    mod.render_levels = 0
    sc.cycles.dicing_rate = float(dicing_px)
    for o in objs:
        o.hide_render = True
    return {"displacement": "true (material.displacement_method=DISPLACEMENT)", "max_height_mm": MAX_DISP_M * 1000, "midlevel": 0.0,
            "edge_guard_cm": EDGE_GUARD_M * 100, "subdivision": "SIMPLE, adaptive", "adaptive_pixel_size": mod.adaptive_pixel_size,
            "scene_dicing_rate": sc.cycles.dicing_rate, "feature_set": "n/a in Blender 5.3 (adaptive subdivision is a modifier option)",
            "shingle": {"strip_in": [39.375, 13.25], "exposure_in": 5.625, "tab_in": 39.375 / 3, "starter_course": True, "stagger": "random per course"},
            "not_modelled": "ridge/hip cap shingles, drip edge geometry, closed-cut valley detail, pipe boots (no positions given)",
            "facets": info_f, "original_roof_meshes_hidden_from_render": [o.name for o in objs]}
