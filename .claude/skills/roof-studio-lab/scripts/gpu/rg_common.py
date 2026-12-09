"""Shared Blender-side helpers for the GPU render lane (needs bpy; also used by the CPU rehearsal).

* import_gltf(path): the studio's embedded .gltf.json (or a .glb) -> objects in the current scene, Z up
  (x east, y north, z up, metres; the studio's Y-up frame with north = -Z is converted by the glTF importer).
* roof_facets(...): planar roof facets by region growing, the same rules and thresholds as
  property-model-pipeline/scripts/blender/measure_mesh.py (angle 5 deg, plane offset 0.08 m, normal.z > 0.2), but
  with the facet id of every face and the roof edges (kind, end points) kept, which measure_mesh does not export.
  measure_mesh.py itself is run unmodified for gate G6; the two must agree (see build_models.py).
* The colour table for the flat ID renders.
"""
from __future__ import annotations

import json
import math
import os
import sys
from collections import defaultdict

import bpy
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

SQFT_PER_M2 = 10.7639104
EDGE_KINDS = ("ridge", "hip", "valley", "eave", "rake", "flashing", "transition")
# one colour per edge kind (8-bit sRGB, read back exactly by the compare scripts)
EDGE_COLOURS = {"ridge": (255, 0, 0), "hip": (255, 128, 0), "valley": (0, 0, 255), "eave": (0, 200, 0),
                "rake": (255, 0, 255), "flashing": (0, 220, 220), "transition": (160, 160, 160)}
BACKGROUND = (0, 0, 0)
WALL_COLOUR = (90, 90, 90)
OTHER_COLOUR = (50, 50, 50)
GROUND_COLOUR = (0, 0, 0)


def facet_colour(i):
    """Colour of roof facet i (0-based): well separated, never black / grey (those are background, walls, props)."""
    base = [(230, 25, 75), (60, 180, 75), (255, 225, 25), (0, 130, 200), (245, 130, 48), (145, 30, 180), (70, 240, 240),
            (240, 50, 230), (210, 245, 60), (250, 190, 212), (0, 128, 128), (220, 190, 255), (170, 110, 40),
            (255, 250, 200), (128, 0, 0), (170, 255, 195), (128, 128, 0), (255, 215, 180), (0, 0, 128)]
    if i < len(base):
        return base[i]
    # beyond the table: a deterministic spread that stays away from the table by construction (i is small in practice)
    k = i - len(base) + 1
    return ((37 * k) % 200 + 40, (91 * k) % 200 + 40, (53 * k) % 200 + 40)


def import_gltf(path):
    """Import a glTF with an embedded buffer (.gltf, .gltf.json) or a .glb. Returns the new objects."""
    src = path
    tmp = None
    if path.endswith(".gltf.json"):
        import shutil
        import tempfile
        tmp = tempfile.mkdtemp(prefix="gl_")
        src = os.path.join(tmp, "model.gltf")
        shutil.copyfile(path, src)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=src)
    if tmp:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    return [o for o in bpy.data.objects if o not in before]


def roof_objects(objs):
    return [o for o in objs if o.type == "MESH" and (o.name == "Roof" or o.name.startswith("Roof F") or any(c.name == "Roof facets" for c in o.users_collection))]


def wall_objects(objs):
    return [o for o in objs if o.type == "MESH" and o.name.startswith("Walls")]


def merged_bmesh(objs, weld=1e-4):
    """One bmesh in world coordinates from several mesh objects; vertices closer than ``weld`` are welded (own KD-tree
    weld, no remove_doubles: that one silently deletes duplicate faces and shifts every face index) so that facets that
    come from different objects share their edges. Returns (bm, owner, src_to_face): the object name and the bmesh face
    index of every ORIGINAL face in order (coincident duplicate faces map to the same bmesh face)."""
    from mathutils.kdtree import KDTree
    bm = bmesh.new()
    owner, src = [], []
    allv = []
    faces = []
    for o in objs:
        me = o.data
        mw = o.matrix_world
        base = len(allv)
        allv.extend(mw @ v.co for v in me.vertices)
        for p in me.polygons:
            faces.append([base + i for i in p.vertices])
            owner.append(o.name)
    kd = KDTree(len(allv))
    for i, co in enumerate(allv):
        kd.insert(co, i)
    kd.balance()
    rep = list(range(len(allv)))
    for i, co in enumerate(allv):
        if rep[i] != i:
            continue
        for (_, j, _) in kd.find_range(co, weld):
            if j > i and rep[j] == j:
                rep[j] = i
    bv = {}
    for i in range(len(allv)):
        r = rep[i]
        if r not in bv:
            bv[r] = bm.verts.new(allv[r])
    for vs in faces:
        ids = []
        for i in vs:
            v = bv[rep[i]]
            if v not in ids:
                ids.append(v)
        if len(ids) < 3:
            src.append(None)
            continue
        f = bm.faces.get(ids)
        if f is None:
            try:
                f = bm.faces.new(ids)
            except ValueError:
                f = None
        src.append(f)
    bm.faces.index_update()
    src = [f.index if f is not None else -1 for f in src]
    bm.normal_update()
    bm.faces.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    # face.index of new faces is only valid after the lookup table is built: recompute the mapping through the faces
    return bm, owner, src


def roof_facets(bm, up_threshold=0.2, angle_tol=5.0, dist_tol=0.08, min_area=0.3, wall_bvh=None):
    """measure_mesh.py's facet rules on a bmesh. Returns a dict:
    facets [{id, area_m2, pitch_in12, pitch_deg, azimuth, normal, centre, faces}], face_label {face index: facet id}
    (only for faces in a kept facet >= min_area), edges [{a, b, kind, length_m, facets}], edges_m {kind: m},
    area_m2, clutter_area_m2. ``wall_bvh`` (BVHTree of the wall faces) turns roof edges that run into a wall
    that rises above them into 'flashing' (step flashing / headwall)."""
    cos_tol = math.cos(math.radians(angle_tol))
    roof = [f for f in bm.faces if f.normal.z > up_threshold and f.calc_area() > 1e-8]
    label = {}
    facets = []
    for seed in sorted(roof, key=lambda f: -f.calc_area()):
        if seed.index in label:
            continue
        fid = len(facets)
        n0, p0 = seed.normal.copy(), seed.calc_center_median()
        stack, members = [seed], []
        label[seed.index] = fid
        while stack:
            f = stack.pop()
            members.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g.index in label or g.normal.z <= up_threshold:
                        continue
                    if g.normal.dot(n0) >= cos_tol and abs((g.calc_center_median() - p0).dot(n0)) < dist_tol:
                        label[g.index] = fid
                        stack.append(g)
        area = sum(f.calc_area() for f in members)
        n = Vector((0, 0, 0))
        for f in members:
            n += f.normal * f.calc_area()
        n.normalize()
        slope = math.hypot(n.x, n.y) / max(n.z, 1e-9)
        az = (math.degrees(math.atan2(n.x, n.y)) + 360) % 360 if slope > 0.02 else None
        facets.append({"id": fid, "area_m2": area, "pitch_in12": slope * 12, "pitch_deg": math.degrees(math.atan(slope)),
                       "azimuth": az, "normal": list(n),
                       "centre": list(sum((f.calc_center_median() for f in members), Vector()) / len(members)),
                       "faces": [f.index for f in members]})
    big = [f for f in facets if f["area_m2"] >= min_area]
    keep = {f["id"] for f in big}
    # renumber the kept facets 0..n-1 by decreasing area (stable, deterministic)
    renum = {f["id"]: i for i, f in enumerate(big)}
    for f in big:
        f["id"] = renum[f["id"]]
    face_label = {i: renum[l] for i, l in label.items() if l in keep}
    edges = []
    lengths = defaultdict(float)
    for e in bm.edges:
        lf = [f for f in e.link_faces if f.index in face_label]
        if not lf:
            continue
        v0, v1 = e.verts[0].co, e.verts[1].co
        L = e.calc_length()
        horiz = abs(v1.z - v0.z) <= 0.05 * max((v1.xy - v0.xy).length, 1e-9)
        ids = {face_label[f.index] for f in lf}
        kind = None
        if len(lf) == 2 and len(ids) == 2:
            f1, f2 = lf
            convex = (f2.calc_center_median() - f1.calc_center_median()).dot(f1.normal) < 0
            opposite = f1.normal.xy.length > 1e-6 and f2.normal.xy.length > 1e-6 and \
                f1.normal.xy.normalized().dot(f2.normal.xy.normalized()) < -0.7
            if horiz:
                kind = ("ridge" if opposite else "transition") if convex else ("valley" if opposite else "transition")
            else:
                kind = "hip" if convex else "valley"
        elif len(lf) == 2:
            continue                                  # interior edge of one facet
        elif len(lf) == 1 and len(e.link_faces) == 1:
            kind = "eave" if horiz else "rake"
            if wall_bvh is not None:
                mid = (v0 + v1) / 2
                hit = wall_bvh.ray_cast(mid + Vector((0, 0, 0.03)), Vector((0, 0, 1)), 2.5)
                if hit[0] is not None:
                    kind = "flashing"
        elif len(lf) == 1:
            kind = "flashing"
        if kind is None:
            continue
        lengths[kind] += L
        edges.append({"a": [v0.x, v0.y, v0.z], "b": [v1.x, v1.y, v1.z], "kind": kind, "length_m": L,
                      "facets": sorted(ids)})
    return {"facets": big, "face_label": face_label, "edges": edges, "edges_m": dict(lengths),
            "area_m2": sum(f["area_m2"] for f in big),
            "clutter_area_m2": sum(f["area_m2"] for f in facets if f["area_m2"] < min_area)}


def geometric_edges(bm, face_label, facets, wall_bvh=None, tol=0.1, min_len=0.02):
    """Roof edges from the facet outlines, not from mesh topology: facets that come from different meshes meet in T
    junctions (a long edge against two short ones), which topology-based classification (measure_mesh.py) splits or
    drops. Every facet's boundary segments are compared with the other facets' segments; the collinear overlap of two
    facets is a ridge / hip / valley (by convexity and slope, measure_mesh's rules), what no other facet covers is an
    eave / rake (by slope) or flashing (a wall rises above the edge). Returns [{a, b, kind, length_m, facets}]."""
    segs = {}
    for f in facets:
        fid = f["id"]
        inf = {i for i in f["faces"]}
        out = []
        for i in f["faces"]:
            face = bm.faces[i]
            for e in face.edges:
                if sum(1 for g in e.link_faces if g.index in inf) == 1:
                    out.append((e.verts[0].co.copy(), e.verts[1].co.copy()))
        segs[fid] = out
    byid = {f["id"]: f for f in facets}

    def along(a, d, p):
        return (p - a).dot(d)

    def dist_line(a, d, p):
        v = p - a
        return (v - d * v.dot(d)).length

    res = []
    for fid, lst in segs.items():
        for (a, b) in lst:
            L = (b - a).length
            if L < 1e-6:
                continue
            d = (b - a) / L
            covered = []     # (t0, t1, other facet id)
            for gid, lst2 in segs.items():
                if gid == fid:
                    continue
                for (c, e) in lst2:
                    if dist_line(a, d, c) > tol or dist_line(a, d, e) > tol:
                        continue
                    t0, t1 = sorted((along(a, d, c), along(a, d, e)))
                    t0, t1 = max(t0, 0.0), min(t1, L)
                    if t1 - t0 > 0.01:
                        covered.append((t0, t1, gid))
            # shared pieces: emitted once, by the lower facet id
            for (t0, t1, gid) in covered:
                if gid < fid:
                    continue
                n1, n2 = Vector(byid[fid]["normal"]), Vector(byid[gid]["normal"])
                horiz = abs(d.z) <= 0.05
                convex = (Vector(byid[gid]["centre"]) - Vector(byid[fid]["centre"])).dot(n1) < 0
                opposite = n1.xy.length > 1e-6 and n2.xy.length > 1e-6 and n1.xy.normalized().dot(n2.xy.normalized()) < -0.7
                if horiz:
                    kind = ("ridge" if opposite else "transition") if convex else ("valley" if opposite else "transition")
                else:
                    kind = "hip" if convex else "valley"
                res.append({"a": list(a + d * t0), "b": list(a + d * t1), "kind": kind, "length_m": t1 - t0,
                            "facets": sorted((fid, gid))})
            # the rest is open boundary
            ivs = sorted((t0, t1) for t0, t1, _ in covered)
            cur, open_ = 0.0, []
            for t0, t1 in ivs:
                if t0 > cur + 1e-4:
                    open_.append((cur, t0))
                cur = max(cur, t1)
            if cur < L - 1e-4:
                open_.append((cur, L))
            for t0, t1 in open_:
                if t1 - t0 < 1e-4:
                    continue
                m = a + d * ((t0 + t1) / 2)
                horiz = abs(d.z) <= 0.05
                kind = "eave" if horiz else "rake"
                if wall_bvh is not None:
                    # a wall that rises above the edge: a wall face within 6 cm of the point 0.3 m straight above it
                    near = wall_bvh.find_nearest(m + Vector((0, 0, 0.3)), 0.06)
                    if near[0] is not None:
                        kind = "flashing"
                res.append({"a": list(a + d * t0), "b": list(a + d * t1), "kind": kind, "length_m": t1 - t0, "facets": [fid]})
    res = [r for r in res if r["length_m"] >= min_len]
    return res


def bvh_of(objs):
    verts, polys = [], []
    for o in objs:
        base = len(verts)
        me = o.data
        verts.extend(o.matrix_world @ v.co for v in me.vertices)
        polys.extend(tuple(base + i for i in p.vertices) for p in me.polygons)
    return BVHTree.FromPolygons(verts, polys) if polys else None


def world_bbox(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    if not pts:
        return None
    return ([min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)],
            [max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)])


def jdump(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, default=float)
    os.replace(tmp, path)


def srgb_to_linear(c8):
    """8-bit sRGB triple -> linear floats (what an Emission colour needs to come out as exactly that 8-bit value)."""
    out = []
    for v in c8:
        s = v / 255.0
        out.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return tuple(out)
