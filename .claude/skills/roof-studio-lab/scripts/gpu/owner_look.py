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
    objs = [o for o in (coll.all_objects if coll else []) if o.type == "MESH" and not o.name.endswith(("(displaced)", "(render)"))]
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


def plane_frame(normal, eave_dir=None):
    """(s, a): a = the course direction (u), s = the in-plane DOWNSLOPE unit vector perpendicular to it, v = -s increases up the slope.
    With eave_dir (the plane's own measured eave edge): a runs along that eave, so the courses are parallel to the eave/drip edge even
    where the measured eave is not quite level (the office garage plane's eave drops 0.9 deg along 8.4 m, i.e. 2.9 deg inside the
    plane: level courses would taper 0.4 m against the gutter). Without one: a = the level contour of the plane (world -Z projected
    onto the plane gives s). A flat plane (no slope) gets s = -Y."""
    from mathutils import Vector
    n = Vector(normal).normalized()
    if eave_dir is not None:
        a = Vector(eave_dir) - n * Vector(eave_dir).dot(n)
        if a.length > 1e-6:
            a = a.normalized()
            s = n.cross(a).normalized()
            if s.z > 0:
                s = -s
            a = s.cross(n).normalized()
            return s, a
    s = Vector((0, 0, -1)) - n * (-n.z)
    s = s.normalized() if s.length > 1e-6 else Vector((0, -1, 0))
    a = s.cross(n).normalized()
    return s, a


def coplanar_groups(facets, angle_deg=0.75, offset_m=0.015):
    """Facets that lie on ONE plane (normal within angle_deg, plane offset within offset_m) -> groups of facet ids. They share one
    course frame and are re-joined before the edge guard, so a split of one roof plane (two facets that touch at a T-junction, or a
    plane cut in two by the measured mesh) does not get a guard band or a course break along the split."""
    from mathutils import Vector
    cos_t = math.cos(math.radians(angle_deg))
    parent = list(range(len(facets)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(facets)):
        ni, ci = Vector(facets[i]["normal"]).normalized(), Vector(facets[i]["centre"])
        for j in range(i + 1, len(facets)):
            nj, cj = Vector(facets[j]["normal"]).normalized(), Vector(facets[j]["centre"])
            if ni.dot(nj) >= cos_t and abs((cj - ci).dot(ni)) <= offset_m and abs((ci - cj).dot(nj)) <= offset_m:
                parent[root(j)] = root(i)
    groups = {}
    for i in range(len(facets)):
        groups.setdefault(root(i), []).append(i)
    return list(groups.values())


def _fix_t_junctions(bm, faces, tol=0.004):
    """Split every boundary edge of the face set at a vertex of the set that lies on it (within tol), and weld: afterwards the set is
    one connected surface where it touches itself (no T-junction, so no crack in adaptive subdivision and no guard band inside)."""
    import bmesh
    fset = set(faces)
    changed, n = True, 0
    while changed and n < 200:
        changed = False
        verts = {v for f in fset if f.is_valid for v in f.verts}
        bnd = [e for f in fset if f.is_valid for e in f.edges if sum(1 for g in e.link_faces if g in fset) == 1]
        for e in bnd:
            if not e.is_valid:
                continue
            p0, p1 = e.verts[0].co, e.verts[1].co
            d = p1 - p0
            L2 = d.length_squared
            if L2 < 1e-12:
                continue
            for v in verts:
                if not v.is_valid or v in e.verts:
                    continue
                t = (v.co - p0).dot(d) / L2
                if 1e-4 < t < 1 - 1e-4 and (p0 + d * t - v.co).length < tol:
                    ne, nv = bmesh.utils.edge_split(e, e.verts[0], t)
                    bmesh.ops.pointmerge(bm, verts=[nv, v], merge_co=v.co.copy())
                    changed, n = True, n + 1
                    break
            if changed:
                break
    return n


# lane E (v4): UV-space frame check per plane, merged unchanged (owner_check.py fails on uv_check_ok == False)
def uv_frame_check(bm, uvl, facets_frames, tol=1e-6):
    """UV-space check of the shingle mapping, per roof plane: u must run along the plane's eave (the courses are lines of constant v), v up the slope,
    and one UV unit must be one metre in both directions (no stretch, no shear). For every face of the plane: the 3D derivatives dP/du and dP/dv of
    the face's UV map are measured; |dP/du| = |dP/dv| = 1 and dP/du . dP/dv = 0 (tol), and dP/du is parallel to the plane's own eave edge direction
    (the facet's eave edges when it has them, else the horizontal contour). Returns {facet: {"faces","max_scale_err","max_shear","max_eave_angle_deg"}}."""
    import numpy as np
    out = {}
    for fid, faces, eave_dirs in facets_frames:
        worst = {"faces": 0, "max_scale_err": 0.0, "max_shear": 0.0, "max_eave_angle_deg": 0.0}
        for fc in faces:
            if not fc.is_valid or len(fc.verts) < 3:
                continue
            loops = list(fc.loops)
            P = [np.array(lp.vert.co[:]) for lp in loops[:3]]
            Q = [np.array(lp[uvl].uv[:]) for lp in loops[:3]]
            B = np.array([Q[1] - Q[0], Q[2] - Q[0]]).T
            if abs(np.linalg.det(B)) < 1e-12:
                continue
            J = np.array([P[1] - P[0], P[2] - P[0]]).T @ np.linalg.inv(B)
            ju, jv = J[:, 0], J[:, 1]
            worst["faces"] += 1
            worst["max_scale_err"] = max(worst["max_scale_err"], abs(np.linalg.norm(ju) - 1.0), abs(np.linalg.norm(jv) - 1.0))
            worst["max_shear"] = max(worst["max_shear"], abs(float(ju @ jv)))
            for d in eave_dirs:
                cosang = abs(float(ju @ d)) / (np.linalg.norm(ju) * np.linalg.norm(d))
                worst["max_eave_angle_deg"] = max(worst["max_eave_angle_deg"], math.degrees(math.acos(min(1.0, cosang))))
        worst["ok"] = worst["max_scale_err"] <= tol * 1e3 and worst["max_shear"] <= tol * 1e3 and worst["max_eave_angle_deg"] <= 0.1
        out[str(fid)] = worst
    return out


def apply_roof_displacement(bpy, sc, scripts_dir, dicing_px=1.0, base_rgb=None, flat_white=False):
    """Replace the roof in the RENDER by a displaced shingle copy. Returns an info dict (for the manifest).

    v4 (render faults 1 and 2 of run rj-e72a46): per roof PLANE (coplanar facets joined), T-junctions are split and welded, the faces are
    dissolved into one polygon per connected region, then the two 1 cm guard rings are inset on that polygon only (so the guard sits on
    real plane edges, never along an internal mesh edge) and the interior is re-triangulated (beauty: no long sliver fans, no n-gon
    fan centre outside a concave plane). UVs (courses) come from each plane's own normal: u along the level eave, v up the slope."""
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
    dm = bm.verts.layers.float.new("dmask")
    for v in bm.verts:
        v[dm] = 0.0
    info_f = []
    bm.faces.ensure_lookup_table()
    facet_faces = [[bm.faces[i] for i in f["faces"]] for f in res["facets"]]
    keep = {fc for fs in facet_faces for fc in fs}
    # faces that are not in a kept facet (clutter below min_area, walls) are not part of the shingle roof copy
    bmesh.ops.delete(bm, geom=[fc for fc in bm.faces if fc not in keep], context="FACES_ONLY")
    groups = coplanar_groups(res["facets"])
    plane_faces = []                       # [(group facet ids, frame, [faces of the rebuilt plane])]
    tj_total = 0
    n_quads = 0
    for g in groups:
        faces = [fc for i in g for fc in facet_faces[i] if fc.is_valid]
        nrm = Vector((0, 0, 0))
        for i in g:
            nrm += Vector(res["facets"][i]["normal"]) * res["facets"][i]["area_m2"]
        eaves = [e for e in (res.get("edges") or []) if e["kind"] == "eave" and any(i in g for i in e["facets"]) and e["length_m"] >= 0.3]
        eave_dir = None
        if eaves:                                   # the plane's longest measured eave: the courses run parallel to it
            e_ = max(eaves, key=lambda e: e["length_m"])
            eave_dir = Vector(e_["b"]) - Vector(e_["a"])
        s, a = plane_frame(nrm, eave_dir)
        tj_total += _fix_t_junctions(bm, faces)
        faces = [fc for fc in faces if fc.is_valid]
        # one polygon per connected region of the plane (dissolve keeps the outline, drops every internal edge)
        r = bmesh.ops.dissolve_faces(bm, faces=faces, use_verts=False)
        regions = [fc for fc in r["region"] if fc.is_valid]
        bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=list({e for fc in regions for e in fc.edges}))
        regions = [fc for fc in regions if fc.is_valid]
        # two 1 cm insets: ring 1 (0..1 cm) mask 0, ring 2 (1..2 cm) ramps to 1, the interior is 1
        r1 = bmesh.ops.inset_region(bm, faces=regions, thickness=EDGE_GUARD_M, use_boundary=True, use_even_offset=True, use_interpolate=False)
        inner = [fc for fc in regions if fc.is_valid]
        ring1 = [fc for fc in r1["faces"] if fc.is_valid]
        for v in {v for fc in inner for v in fc.verts}:
            v[dm] = 0.0
        r2 = bmesh.ops.inset_region(bm, faces=inner, thickness=EDGE_GUARD_M, use_boundary=True, use_even_offset=True, use_interpolate=False)
        ring2 = [fc for fc in r2["faces"] if fc.is_valid]
        inner = [fc for fc in inner if fc.is_valid]
        for v in {v for fc in inner for v in fc.verts}:
            v[dm] = 1.0
        tri = bmesh.ops.triangulate(bm, faces=inner, quad_method="BEAUTY", ngon_method="BEAUTY")
        inner = [fc for fc in tri["faces"] if fc.is_valid]
        bmesh.ops.beautify_fill(bm, faces=inner, edges=list({e for fc in inner for e in fc.edges if all(g in inner for g in e.link_faces)}))
        if os.environ.get("OWNER_QUADS", "1") == "1":       # lane E: coplanar triangle pairs -> convex quads (Cycles' native patch)
            inner = [fc for fc in bm.faces if fc.is_valid and fc not in set(ring1) | set(ring2) and all(v[dm] == 1.0 for v in fc.verts)]
            bmesh.ops.join_triangles(bm, faces=inner, angle_face_threshold=0.01, angle_shape_threshold=math.pi)
            n_quads += sum(1 for fc in bm.faces if fc.is_valid and len(fc.verts) == 4 and all(v[dm] == 1.0 for v in fc.verts))
        plane_faces.append((g, (s, a), ring1 + ring2, nrm.normalized()))
        for i in g:
            f = res["facets"][i]
            info_f.append({"facet": f["id"], "area_m2": f["area_m2"], "pitch_in12": f["pitch_in12"], "plane_group": sorted(g)})
    # UVs per plane from its own frame; a face belongs to the plane whose (unit) normal and plane offset it matches
    bm.normal_update()
    uvl = bm.loops.layers.uv.new("UVMap")
    planes = []
    for g, (s, a), _, n in plane_faces:
        pts = [Vector(res["facets"][i]["centre"]) for i in g]
        planes.append((n, pts[0].dot(n), s, a))
    vmin = [None] * len(planes)
    owner_plane = {}
    for fc in bm.faces:
        c = fc.calc_center_median()
        best = min(range(len(planes)), key=lambda k: (1 - abs(fc.normal.dot(planes[k][0]))) * 100 + abs(c.dot(planes[k][0]) - planes[k][1]))
        owner_plane[fc] = best
        lo = min(v.co.dot(-planes[best][2]) for v in fc.verts)
        vmin[best] = lo if vmin[best] is None else min(vmin[best], lo)
    for fc, k in owner_plane.items():
        n, _, s, a = planes[k]
        for lp in fc.loops:
            lp[uvl].uv = (lp.vert.co.dot(a), lp.vert.co.dot(-s) - vmin[k])
    # proof for the manifest: the course direction (u) of each plane against every eave edge of that plane (expected 0 deg)
    gid = {i: k for k, (g, *_r) in enumerate(plane_faces) for i in g}
    for e in res.get("edges") or []:
        if e["kind"] != "eave" or e["length_m"] < 0.3:
            continue
        for fid in e["facets"]:
            k = gid.get(fid)
            if k is None:
                continue
            d = (Vector(e["b"]) - Vector(e["a"])).normalized()
            ang = math.degrees(math.acos(min(1.0, abs(d.dot(planes[k][3])))))
            for row in info_f:
                if row["facet"] == fid:
                    row.setdefault("course_vs_eave_deg", []).append(round(ang, 3))
    import numpy as np
    frames = []
    for k in range(len(planes)):
        fids = plane_faces[k][0]
        dirs = [np.array(Vector(e["b"]) - Vector(e["a"])) / (Vector(e["b"]) - Vector(e["a"])).length for e in (res.get("edges") or [])
                if e["kind"] == "eave" and e["length_m"] >= 0.3 and any(f_ in fids for f_ in e["facets"])]
        frames.append(("+".join(str(x) for x in sorted(fids)), [fc for fc, kk in owner_plane.items() if kk == k], dirs or [np.array(planes[k][3])]))
    uv_check = uv_frame_check(bm, uvl, frames)
    uv_ok = all(v["ok"] for v in uv_check.values())
    print("owner_look: shingle UV frame per plane (courses parallel to the eave, 1 UV = 1 m, no shear):", "PASS" if uv_ok else "FAIL",
          json.dumps({k: {"eave_deg": round(v["max_eave_angle_deg"], 4), "scale": round(v["max_scale_err"], 7), "shear": round(v["max_shear"], 7)} for k, v in uv_check.items()}), flush=True)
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
            "facets": info_f, "original_roof_meshes_hidden_from_render": [o.name for o in objs],
            "uv_check": uv_check, "uv_check_ok": uv_ok,
            "rebuild": {"plane_groups": [sorted(g) for g in groups], "t_junctions_fixed": tj_total, "interior_quads": n_quads, "guard": "on the dissolved plane outline only",
                        "courses": "u along each plane's level eave (frame from the plane normal), v up the slope"}}


# ------------------------------------------------------------------------------------------------ terrain skirt (render only)
SKIRT_OFFSETS_M = (0.6, 2.0, 5.0, 10.0, 20.0, 45.0, 100.0, 250.0, 600.0, 1600.0)


def add_terrain_skirt(bpy, terrain, eps=0.05):
    """Render fault 3/the hero black band (v4): the LiDAR terrain is a 60 m tile and render_demo puts a flat apron 8 cm under its LOWEST
    point, so where the tile edge stands higher (up to ~3 m at the office) a street camera sees a cliff, its black underside and a crack
    at the seam. The tile's outer edge is extended outward IN THE SAME MESH (welded to the edge vertices, the terrain's own material):
    rings at SKIRT_OFFSETS_M, the height easing from the edge height to the median edge height, so ground meets the horizon with no
    seam. For the beauty renders only (the .blend on disk and the J2 check passes keep the tile as it is). Returns an info dict."""
    import bmesh
    from mathutils import Vector
    info = []
    for ob in terrain:
        me = ob.data
        if not me.polygons:
            continue
        bm = bmesh.new()
        bm.from_mesh(me)
        mw = ob.matrix_world
        mwi = mw.inverted()
        W = {v: mw @ v.co for v in bm.verts}
        xs = [W[v].x for v in bm.verts if v.link_faces]
        ys = [W[v].y for v in bm.verts if v.link_faces]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        bnd = {v for e in bm.edges if e.is_boundary for v in e.verts}
        sides = {"E": [v for v in bnd if abs(W[v].x - x1) < eps], "W": [v for v in bnd if abs(W[v].x - x0) < eps],
                 "N": [v for v in bnd if abs(W[v].y - y1) < eps], "S": [v for v in bnd if abs(W[v].y - y0) < eps]}
        normal = {"E": Vector((1, 0, 0)), "W": Vector((-1, 0, 0)), "N": Vector((0, 1, 0)), "S": Vector((0, -1, 0))}
        edge_z = [W[v].z for s in sides.values() for v in s]
        if len(edge_z) < 8:
            bm.free()
            continue
        zf = float(sorted(edge_z)[len(edge_z) // 2])
        mat_i = 0

        def ring_pos(p, d, off):
            w = 1.0 - math.exp(-off / 12.0)                      # eases to the far height over ~12-40 m
            q = p + d * off
            return Vector((q.x, q.y, p.z * (1 - w) + zf * w))

        def strip(col0, cols):                                 # col0: list of edge verts in order; cols: list of ring lists
            faces = 0
            prev = col0
            for ring in cols:
                for i in range(len(prev) - 1):
                    try:
                        f = bm.faces.new((prev[i], prev[i + 1], ring[i + 1], ring[i]))
                        f.material_index = mat_i
                        f.smooth = True
                        faces += 1
                    except ValueError:
                        pass
                prev = ring
            return faces
        nf = 0
        order = {"E": (lambda v: W[v].y), "W": (lambda v: -W[v].y), "N": (lambda v: -W[v].x), "S": (lambda v: W[v].x)}
        corner_rings = {}
        for k, vs in sides.items():
            vs = sorted(vs, key=order[k])
            d = normal[k]
            rings = []
            zs = [W[v].z for v in vs]
            for off in SKIRT_OFFSETS_M:
                h = max(1, int(round(off * 1.5)))              # the further out, the wider the moving average along the edge
                zm = [sum(zs[max(0, i - h):i + h + 1]) / len(zs[max(0, i - h):i + h + 1]) for i in range(len(zs))]
                rings.append([bm.verts.new(mwi @ ring_pos(Vector((W[v].x, W[v].y, zm[i])), d, off)) for i, v in enumerate(vs)])
            nf += strip(vs, rings)
            corner_rings[k] = (vs, rings)
        # corners: fill the wedge between two sides with a diagonal ring (E->N, N->W, W->S, S->E in the walking order)
        for a_, b_ in (("E", "N"), ("N", "W"), ("W", "S"), ("S", "E")):
            va, ra = corner_rings[a_]
            vb, rb = corner_rings[b_]
            c = va[-1] if va[-1] is vb[0] else None
            if c is None:
                continue
            dg = (normal[a_] + normal[b_])
            diag = [bm.verts.new(mwi @ ring_pos(W[c], dg, off)) for off in SKIRT_OFFSETS_M]
            pa, pd, pb = c, c, c
            for i in range(len(SKIRT_OFFSETS_M)):
                for quad in ((pa, ra[i][-1], diag[i], pd), (pd, diag[i], rb[i][0], pb)):
                    try:
                        q = [quad[0]] + [x for x in quad[1:] if x is not quad[0]]
                        f = bm.faces.new(tuple(dict.fromkeys(q)))
                        f.material_index = mat_i
                        f.smooth = True
                        nf += 1
                    except ValueError:
                        pass
                pa, pd, pb = ra[i][-1], diag[i], rb[i][0]
        bm.normal_update()
        flipped = 0                                            # every skirt face must face up
        for f in bm.faces:
            if f.normal.z < -0.2 and any(v not in W for v in f.verts):
                f.normal_flip()
                flipped += 1
        bm.to_mesh(me)
        bm.free()
        me.update()
        info.append({"terrain": ob.name, "tile_xy": [round(x0, 2), round(x1, 2), round(y0, 2), round(y1, 2)], "edge_verts": len(edge_z),
                     "far_z": round(zf, 3), "skirt_faces": nf, "flipped": flipped, "reach_m": SKIRT_OFFSETS_M[-1]})
    return {"terrain_skirt": info or "no terrain tile"}


def smooth_terrain(bpy, terrain, keep_xy_polys, keep_m=0.6, falloff_m=1.5, iterations=40, factor=0.6):
    """Beauty renders only (v4): the 2019 3-ft LiDAR bare earth carries a 0.9 m grid ripple that renders as plough furrows across the
    lawn. Z-only Laplacian smoothing (xy grid kept). Kept EXACT (weight 0): within keep_m of keep_xy_polys (the roof outline and the
    plan hull of every object that stands on the ground: house body, pads, steps, deck, draped beds), so every height they sit on is
    as built; full smoothing beyond keep_m + falloff_m, a smoothstep in between (no ridge at the edge). Returns info."""
    import bmesh
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    from shapely.prepared import prep
    keep = unary_union([Polygon(p).buffer(0) for p in keep_xy_polys if len(p) >= 3])
    zone, outer = prep(keep.buffer(keep_m)), prep(keep.buffer(keep_m + falloff_m))
    kb = keep.buffer(keep_m)
    info = []
    for ob in terrain:
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        mw = ob.matrix_world
        allv = [v for v in bm.verts if v.link_faces]
        z0 = {v: v.co.z for v in allv}
        wt = {}
        for v in allv:
            w = mw @ v.co
            p = Point(w.x, w.y)
            if zone.contains(p):
                wt[v] = 0.0
            elif outer.contains(p):
                t = min(1.0, kb.exterior.distance(p) / falloff_m) if kb.geom_type == "Polygon" else min(1.0, kb.boundary.distance(p) / falloff_m)
                wt[v] = t * t * (3 - 2 * t)
            else:
                wt[v] = 1.0
        for _ in range(iterations):
            bmesh.ops.smooth_vert(bm, verts=allv, factor=factor, use_axis_x=False, use_axis_y=False, use_axis_z=True)
        dz = []
        for v in allv:
            v.co.z = z0[v] + wt[v] * (v.co.z - z0[v])
            dz.append(abs(v.co.z - z0[v]))
        bm.to_mesh(ob.data)
        bm.free()
        ob.data.update()
        info.append({"terrain": ob.name, "vertices": len(allv), "kept_exact": sum(1 for x in wt.values() if x == 0.0), "keep_m": keep_m,
                     "falloff_m": falloff_m, "iterations": iterations, "max_dz_m": round(max(dz), 3) if dz else 0.0,
                     "mean_dz_m": round(sum(dz) / len(dz), 4) if dz else 0.0})
    return info


def apply_label(sc, text):
    """Burn a caption into the rendered image (Blender's render stamp: a strip along the bottom, the note field only). Used for the
    office stills and crops: 'rendered from the measured model; openings and trim illustrative'. Returns the settings it set."""
    if not text:
        return None
    r = sc.render
    r.use_stamp = True
    for k in dir(r):
        if k.startswith("use_stamp_") and k not in ("use_stamp_note", "use_stamp_labels"):
            try:
                setattr(r, k, False)
            except (AttributeError, TypeError):
                pass
    r.use_stamp_note = True
    r.stamp_note_text = text
    r.use_stamp_labels = False
    r.stamp_font_size = max(12, int(round(r.resolution_y * r.resolution_percentage / 100 * 0.018)))
    r.stamp_foreground = (1.0, 1.0, 1.0, 1.0)
    r.stamp_background = (0.0, 0.0, 0.0, 0.55)
    return {"label": text, "stamp_font_size": r.stamp_font_size}


CAP_HALF_W = 0.15         # 12 in hip/ridge cap shingles: 6 in down each slope
CAP_LIFT = 0.009          # cap surface above the plane (the displaced field shingles reach 6 mm)
CAP_CROWN = 0.012


CAP_JUNCTION_EXT = 0.6    # a cap whose ridge ends ON another roof plane is built this far past the end, then clipped by that plane
CAP_CLIP_ABOVE = 0.004    # ... at 4 mm above the plane (inside the 0-6 mm shingle relief): the cap dives under the other roof's shingles


def _ridge_junction_planes(res, bm0, e, end, tol=0.03):
    """The roof planes (other than the ridge's own two) that the ridge end point lies ON: a garage ridge that runs into the main roof.
    Returns [(normal, point_on_plane, facet id)]."""
    from mathutils import Vector
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    p = Vector(end)
    out = []
    bm0.faces.ensure_lookup_table()
    for f in res["facets"]:
        if f["id"] in e["facets"]:
            continue
        n = Vector(f["normal"]).normalized()
        c = Vector(f["centre"])
        if abs((p - c).dot(n)) > tol:
            continue
        poly = unary_union([Polygon([(v.co.x, v.co.y) for v in bm0.faces[i].verts]).buffer(0) for i in f["faces"]])
        if poly.buffer(0.15).contains(Point(p.x, p.y)):
            out.append((n, c, f["id"]))
    return out


def build_ridge_caps(bpy, sc, base_rgb=None):
    """Beauty renders only (v4): ridge cap shingles rebuilt from the MEASURED ridge edges (the roof planes' shared convex horizontal
    edges, rg_common.roof_facets), 12 in wide, sitting on both planes. The pipeline's own 'ridge cap *' Details are hidden from render:
    in rj-8c232c they were left at the pre-checkpoint-2 garage ridge (0.2 m west of it, overrunning the south gable by ~0.25 m).
    v4.2 (render fault A of rj-ab9b88): a ridge END that lies on another roof plane (the garage ridge running into the main roof) is
    not a gable: the cap is built CAP_JUNCTION_EXT past it and clipped by that plane (CAP_CLIP_ABOVE over it), so it dies into the main
    roof instead of stopping with a square end standing proud of it. A free (gable) end stays a closed square end, flush with the ridge
    end. Returns an info dict."""
    import bmesh
    from mathutils import Vector
    import rg_common as C
    objs = _roof_objects(bpy)
    if not objs:
        return {"ridge_caps": "no roof"}
    bm0, _, _ = C.merged_bmesh(objs)
    res = C.roof_facets(bm0)
    F = {f["id"]: f for f in res["facets"]}
    bm = bmesh.new()
    rows = []
    for e in res["edges"]:
        if e["kind"] != "ridge" or len(e["facets"]) != 2 or e["length_m"] < 0.2:   # ridges only: the hip test (facet centres) is unreliable on concave L planes
            continue
        a0, b0 = Vector(e["a"]), Vector(e["b"])
        d = (b0 - a0).normalized()
        clip_on = os.environ.get("OWNER_CAP_CLIP", "1") == "1"           # 0 = the v4.1 caps (square ends at every ridge end), for A/B only
        ja = _ridge_junction_planes(res, bm0, e, a0) if clip_on else []
        jb = _ridge_junction_planes(res, bm0, e, b0) if clip_on else []
        a = a0 - d * CAP_JUNCTION_EXT if ja else a0
        b = b0 + d * CAP_JUNCTION_EXT if jb else b0
        piece = bmesh.new()
        up = Vector((0, 0, 1))
        top_a, top_b = a + up * (CAP_LIFT + CAP_CROWN), b + up * (CAP_LIFT + CAP_CROWN)
        wings = []
        for fid in e["facets"]:
            n = Vector(F[fid]["normal"]).normalized()
            s_, _a = plane_frame(n)
            w = s_ - d * s_.dot(d)                      # the downslope direction of this plane, perpendicular to the ridge
            w = w.normalized()
            wings.append(((a + w * CAP_HALF_W + n * CAP_LIFT), (b + w * CAP_HALF_W + n * CAP_LIFT), (a + w * CAP_HALF_W), (b + w * CAP_HALF_W)))
        V = lambda p: piece.verts.new(p)   # noqa: E731
        ta, tb = V(top_a), V(top_b)
        ends = []
        for wa, wb, ga, gb in wings:
            va, vb, xa, xb = V(wa), V(wb), V(ga), V(gb)
            piece.faces.new((ta, tb, vb, va))       # the cap surface on this side
            piece.faces.new((va, vb, xb, xa))       # its butt edge down to the plane
            ends.append((va, vb, xa, xb))
        (va0, vb0, xa0, xb0), (va1, vb1, xa1, xb1) = ends
        if not ja:
            piece.faces.new((ta, va0, xa0, xa1, va1))   # a gable end shows a closed cap
        if not jb:
            piece.faces.new((tb, vb1, xb1, xb0, vb0))
        clipped = []
        for (n, c, fid) in ja + jb:
            mid = (a0 + b0) / 2 + up * (CAP_LIFT + CAP_CROWN)
            if (mid - c).dot(n) <= CAP_CLIP_ABOVE:       # this plane is not under the cap's own run: clipping would cut it all away
                continue
            geom = list(piece.verts) + list(piece.edges) + list(piece.faces)
            bmesh.ops.bisect_plane(piece, geom=geom, dist=1e-6, plane_co=c + n * CAP_CLIP_ABOVE, plane_no=n, clear_inner=True)
            clipped.append(fid)
        if clipped:                                      # close the cut (it lies on the other roof's plane)
            cut = [ed for ed in piece.edges if ed.is_boundary]
            if cut:
                bmesh.ops.holes_fill(piece, edges=cut, sides=0)
        me_ = bpy.data.meshes.new("cap piece")
        piece.to_mesh(me_)
        piece.free()
        bm.from_mesh(me_)
        bpy.data.meshes.remove(me_)
        rows.append({"edge": e["kind"], "length_m": round(e["length_m"], 2), "facets": e["facets"],
                     "ends": ["junction (clipped by plane %s)" % [x[2] for x in ja] if ja else "gable", "junction (clipped by plane %s)" % [x[2] for x in jb] if jb else "gable"]})
    bm0.free()
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # end caps: close each ridge end with the triangle fan (top, wing0, wing1) so the cap reads as a solid strip at a gable
    bm.normal_update()
    me = bpy.data.meshes.new("ridge caps (render)")
    bm.to_mesh(me)
    bm.free()
    m = bpy.data.materials.new("ridge cap shingle")
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    rgb = base_rgb or _base_colour(objs)
    bsdf.inputs["Base Color"].default_value = (rgb[0] * 0.85, rgb[1] * 0.85, rgb[2] * 0.85, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    me.materials.append(m)
    ob = bpy.data.objects.new("Ridge caps (render)", me)
    (bpy.data.collections.get("Roof facets") or sc.collection).objects.link(ob)
    ob.data.polygons.foreach_set("use_smooth", [False] * len(ob.data.polygons))
    hidden = []
    for o in bpy.data.objects:
        if o.name.startswith("ridge cap") and not o.hide_render:
            o.hide_render = True
            hidden.append(o.name)
    return {"ridge_caps": rows, "width_m": 2 * CAP_HALF_W, "lift_m": CAP_LIFT, "pipeline_caps_hidden": hidden}
