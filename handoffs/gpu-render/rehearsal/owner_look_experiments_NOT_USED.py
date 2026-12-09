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
UNDERLAY_DROP_M = 0.002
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
    if os.environ.get("OWNER_ABL") == "uvdebug":      # diagnostic: show the UV the shader receives as colour (red = u, green = v, 0.2 m cells)
        em = nt.nodes.new("ShaderNodeEmission")
        cu = _math(nt, "FRACT", _math(nt, "DIVIDE", U, 0.2))
        cv = _math(nt, "FRACT", _math(nt, "DIVIDE", V, 0.2))
        cc = nt.nodes.new("ShaderNodeCombineColor")
        nt.links.new(cu, cc.inputs[0])
        nt.links.new(cv, cc.inputs[1])
        nt.links.new(cc.outputs[0], em.inputs[0])
        nt.links.new(em.outputs[0], out.inputs["Surface"])
    elif flat_white:                                 # silhouette check: same displacement, white emission, nothing else
        em = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(em.outputs[0], out.inputs["Surface"])
    else:
        nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    nt.links.new(disp.outputs[0], out.inputs["Displacement"])
    mat.displacement_method = "DISPLACEMENT"          # true displacement: not bump, not BOTH
    return mat


def _regrid_facet(bm, f, faces, a, s, n, cell_m):
    """Replace a facet's faces (long sliver triangles of the measured model) by a regular grid of small patches in the facet's own plane:
    the facet outline (union of its faces, in plane coordinates) is clipped by a cell_m square grid aligned with the courses (u along the eave,
    v up the slope); whole cells are quads, boundary cells are clipped polygons (triangulated when not a convex quad). Adaptive subdivision
    then dices equal-sized patches whose shared edges match on both sides (the long internal diagonals of the measured triangulation crack
    under adaptive subdivision). The outline and every outline vertex stay exactly where they were (only extra vertices on the outline's own
    edges and inside the plane are added), so the measured geometry is unchanged. Returns (new faces, info)."""
    from mathutils import Vector
    from mathutils.geometry import tessellate_polygon
    from shapely.geometry import Polygon, box
    from shapely.ops import unary_union
    b = -s
    c0 = Vector(f["centre"])
    polys = [Polygon([((v.co - c0).dot(a), (v.co - c0).dot(b)) for v in fc.verts]) for fc in faces]
    U = unary_union([p.buffer(2e-6, join_style=2) for p in polys]).buffer(-2e-6, join_style=2).simplify(1e-7)
    orig = {}
    for fc in faces:
        for v in fc.verts:
            orig[(round((v.co - c0).dot(a) * 1e6), round((v.co - c0).dot(b) * 1e6))] = v.co.copy()
    parts = list(U.geoms) if hasattr(U, "geoms") else [U]
    minx, miny, maxx, maxy = U.bounds
    verts = {}
    new_faces = []
    stats = {"quads": 0, "tris": 0, "dropped": 0}

    def vert(u_, v_):
        k = (round(u_ * 1e6), round(v_ * 1e6))
        if k not in verts:
            co = orig.get(k)
            if co is None:
                co = c0 + a * u_ + b * v_
            verts[k] = bm.verts.new(co)
        return verts[k]
    i0, i1 = math.floor(minx / cell_m), math.ceil(maxx / cell_m)
    j0, j1 = math.floor(miny / cell_m), math.ceil(maxy / cell_m)
    for i in range(i0, i1):
        for j in range(j0, j1):
            cellbox = box(i * cell_m, j * cell_m, (i + 1) * cell_m, (j + 1) * cell_m)
            for part in parts:
                if not part.intersects(cellbox):
                    continue
                piece = part.intersection(cellbox)
                for pg in (list(piece.geoms) if hasattr(piece, "geoms") else [piece]):
                    if pg.geom_type != "Polygon" or pg.area < 1e-6:
                        stats["dropped"] += 1 if pg.geom_type == "Polygon" else 0
                        continue
                    ring = list(pg.exterior.coords)[:-1]
                    if pg.exterior.is_ccw is False:
                        ring = ring[::-1]
                    # drop collinear points that are not original vertices or cell corners? keep them all (T-junction free inside the facet)
                    if len(ring) == 4:
                        try:
                            nf = bm.faces.new([vert(*q) for q in ring])
                            new_faces.append(nf)
                            stats["quads"] += 1
                            continue
                        except ValueError:
                            pass
                    tess = tessellate_polygon([[Vector((q[0], q[1], 0.0)) for q in ring]])
                    for t in tess:
                        try:
                            nf = bm.faces.new([vert(*ring[k]) for k in t])
                            new_faces.append(nf)
                            stats["tris"] += 1
                        except ValueError:
                            stats["dropped"] += 1
    return new_faces, stats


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


def _add_underlay(bpy, sc, objs, base_rgb, drop_m=UNDERLAY_DROP_M):
    """A flat copy of the measured roof drop_m (2 mm) BELOW the base plane, in the shingle base colour. Displacement is outward only (>= 0), so the
    displaced skin never goes below the base plane and never touches this copy; where adaptive subdivision leaves a hairline gap between two patches
    the eye lands on lit shingle-coloured roof instead of the dark space under it. Not part of the measured model (render only, 2 mm below it)."""
    import rg_common as C
    bm_u, _, _ = C.merged_bmesh(objs)
    for v in bm_u.verts:
        v.co.z -= drop_m
    me = bpy.data.meshes.new("roof-underlay")
    bm_u.to_mesh(me)
    bm_u.free()
    mat = bpy.data.materials.new("owner shingle underlay")
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (base_rgb[0], base_rgb[1], base_rgb[2], 1.0)
    b.inputs["Roughness"].default_value = 0.92
    me.materials.append(mat)
    ob = bpy.data.objects.new("Roof (underlay)", me)
    sc.collection.objects.link(ob)
    return {"drop_mm": drop_m * 1000.0, "faces": len(me.polygons)}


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
        _abl = os.environ.get("OWNER_ABL", "")
        if _abl in ("merge", "joinq"):
            c0p = Vector(f["centre"])
            vset0 = {v for fc in faces for v in fc.verts}

            def facet_faces_now2(vset):
                out_, seen_ = [], set()
                for v_ in vset:
                    if not v_.is_valid:
                        continue
                    for fc_ in v_.link_faces:
                        if fc_ in seen_ or not fc_.is_valid:
                            continue
                        if abs(fc_.normal.dot(n)) > 0.9999 and abs((fc_.calc_center_median() - c0p).dot(n)) < 2e-3:
                            seen_.add(fc_)
                            out_.append(fc_)
                return out_
            if _abl == "merge":
                ie = list({e for fc in faces for e in fc.edges if len(e.link_faces) == 2 and all(x in faces for x in e.link_faces)})
                bmesh.ops.dissolve_edges(bm, edges=ie, use_verts=False)
            else:
                bmesh.ops.join_triangles(bm, faces=list(faces), angle_face_threshold=0.01, angle_shape_threshold=3.14159)
            faces = facet_faces_now2({v for v in vset0 if v.is_valid})
            verts = {v for fc in faces for v in fc.verts}
            print("ABL", _abl, "facet", f["id"], "faces", len(faces), [len(x.verts) for x in faces])
            for fc in faces:
                for lp in fc.loops:
                    lp[uvl].uv = (lp.vert.co.dot(a), lp.vert.co.dot(-s) - v0)
        if _abl == "regrid":
            cell = float(os.environ.get("OWNER_GRID", "0.5"))
            old_faces = [fc for fc in faces if fc.is_valid]
            nf_, st_ = _regrid_facet(bm, f, old_faces, a, s, n, cell)
            bmesh.ops.delete(bm, geom=old_faces, context="FACES")
            for fc in nf_:
                fc.normal_update()
                if fc.normal.dot(n) < 0:
                    fc.normal_flip()
            faces = nf_
            verts = {v for fc in faces for v in fc.verts}
            for fc in faces:
                for lp in fc.loops:
                    lp[uvl].uv = (lp.vert.co.dot(a), lp.vert.co.dot(-s) - v0)
            print("ABL regrid: facet", f["id"], "cell", cell, st_, "faces", len(faces), "z", round(min(v.co.z for v in verts), 2), round(max(v.co.z for v in verts), 2),
                  "plane dist max", round(max(abs((v.co - Vector(f["centre"])).dot(n)) for v in verts), 4))
        if _abl == "subdiv":
            cuts = int(os.environ.get("OWNER_CUTS", "7"))
            ed = list({e for fc in faces for e in fc.edges})
            bmesh.ops.subdivide_edges(bm, edges=ed, cuts=cuts, use_grid_fill=True)
            faces = [fc for fc in faces if fc.is_valid]
            vset_ = {v for fc in faces for v in fc.verts}
            fl = list({fc for v in vset_ for fc in v.link_faces if abs(fc.normal.dot(n)) > 0.9999 and abs((fc.calc_center_median() - Vector(f["centre"])).dot(n)) < 2e-3})
            faces = fl
            verts = {v for fc in faces for v in fc.verts}
            print("ABL subdiv: facet", f["id"], "cuts", cuts, "faces", len(faces), "tri", sum(1 for x in faces if len(x.verts) == 3), "quad", sum(1 for x in faces if len(x.verts) == 4))
            for fc in faces:
                for lp in fc.loops:
                    lp[uvl].uv = (lp.vert.co.dot(a), lp.vert.co.dot(-s) - v0)
        if _abl in ("grid", "gridq"):
            cell = float(os.environ.get("OWNER_GRID", "0.5"))
            c0p = Vector(f["centre"])

            def facet_faces_now(vset):
                out_, seen_ = [], set()
                for v_ in vset:
                    if not v_.is_valid:
                        continue
                    for fc_ in v_.link_faces:
                        if fc_ in seen_ or not fc_.is_valid:
                            continue
                        if abs(fc_.normal.dot(n)) > 0.9999 and abs((fc_.calc_center_median() - c0p).dot(n)) < 2e-3:
                            seen_.add(fc_)
                            out_.append(fc_)
                return out_
            vset = {v for fc in faces for v in fc.verts}
            if _abl == "gridq":
                ie = list({e for fc in faces for e in fc.edges if len(e.link_faces) == 2 and all(x in faces for x in e.link_faces)})
                bmesh.ops.dissolve_edges(bm, edges=ie, use_verts=False)
                vset = {v for v in vset if v.is_valid}
            lo_hi = {}
            for nm, axis in (("a", a), ("s", -s)):
                lo_hi[nm] = (min(v.co.dot(axis) for v in vset), max(v.co.dot(axis) for v in vset), axis)
            for nm, (lo, hi, axis) in lo_hi.items():
                k = math.floor(lo / cell) + 1
                while k * cell < hi:
                    fs_ = facet_faces_now(vset)
                    geom = list(fs_) + list({e for fc in fs_ for e in fc.edges}) + list({v for fc in fs_ for v in fc.verts})
                    bmesh.ops.bisect_plane(bm, geom=geom, dist=0.0005, plane_co=axis * (k * cell), plane_no=axis, clear_inner=False, clear_outer=False)
                    vset = {v for v in vset if v.is_valid} | {v for fc in facet_faces_now(vset) for v in fc.verts}
                    k += 1
            bm.faces.ensure_lookup_table()
            faces = facet_faces_now(vset)
            big = [fc for fc in faces if len(fc.verts) > 4]
            if big:
                bmesh.ops.triangulate(bm, faces=big)
                faces = facet_faces_now({v for fc in faces if fc.is_valid for v in fc.verts} | vset)
            nq = sum(1 for fc in faces if len(fc.verts) == 4); nt = sum(1 for fc in faces if len(fc.verts) == 3)
            print("ABL grid: facet", f["id"], "cell", cell, "faces", len(faces), "quads", nq, "tris", nt, "ngons", len(big))
            verts = {v for fc in faces for v in fc.verts}
            for fc in faces:                       # UVs of the new loops: affine from position (exact on a plane)
                for lp in fc.loops:
                    lp[uvl].uv = (lp.vert.co.dot(a), lp.vert.co.dot(-s) - v0)
        if _abl == "noinset":
            for v in verts:
                v[dm] = 1.0
            continue
        # two 1 cm insets: ring 1 (0..1 cm) mask 0, ring 2 (1..2 cm) ramps to 1, the interior is 1
        for v in verts:
            v[dm] = 0.0
        r1 = bmesh.ops.inset_region(bm, faces=faces, thickness=EDGE_GUARD_M, use_boundary=True, use_even_offset=(os.environ.get("OWNER_EVEN", "1") == "1"), use_interpolate=True)
        inner = [fc for fc in faces if fc.is_valid]
        for v in {v for fc in inner for v in fc.verts}:
            v[dm] = 0.0
        r2 = bmesh.ops.inset_region(bm, faces=inner, thickness=EDGE_GUARD_M, use_boundary=True, use_even_offset=(os.environ.get("OWNER_EVEN", "1") == "1"), use_interpolate=True)
        for v in {v for fc in inner for v in fc.verts}:
            v[dm] = 1.0
        if os.environ.get("OWNER_DEBUG_INSET"):
            zz = [v.co.z for fc in bm.faces if fc.is_valid for v in fc.verts]
            print("DBG after facet", f["id"], "mesh z range", round(min(zz), 2), round(max(zz), 2), "r1 faces", len(r1["faces"]), "r2 faces", len(r2["faces"]))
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
    if os.environ.get("OWNER_ABL_FIX") == "1":
        mod.use_adaptive_subdivision = False
        mod.levels = mod.render_levels = int(os.environ.get("OWNER_ABL_LEVELS", "8"))
    sc.cycles.dicing_rate = float(dicing_px)
    if os.environ.get("OWNER_MAXSUB"):
        sc.cycles.max_subdivisions = int(os.environ["OWNER_MAXSUB"])
    underlay = None
    if not flat_white and os.environ.get("OWNER_UNDERLAY", "1") == "1":
        underlay = _add_underlay(bpy, sc, objs, base_rgb or _base_colour(objs))
    for o in objs:
        o.hide_render = True
    return {"displacement": "true (material.displacement_method=DISPLACEMENT)", "underlay": underlay, "max_height_mm": MAX_DISP_M * 1000, "midlevel": 0.0,
            "edge_guard_cm": EDGE_GUARD_M * 100, "subdivision": "SIMPLE, adaptive", "adaptive_pixel_size": mod.adaptive_pixel_size,
            "scene_dicing_rate": sc.cycles.dicing_rate, "feature_set": "n/a in Blender 5.3 (adaptive subdivision is a modifier option)",
            "shingle": {"strip_in": [39.375, 13.25], "exposure_in": 5.625, "tab_in": 39.375 / 3, "starter_course": True, "stagger": "random per course"},
            "not_modelled": "ridge/hip cap shingles, drip edge geometry, closed-cut valley detail, pipe boots (no positions given)",
            "facets": info_f, "original_roof_meshes_hidden_from_render": [o.name for o in objs]}
