#!/usr/bin/env python3
"""append_body.py - put the house body into a model .blend (the GPU lane's neutral bundle model) with bpy.

    python3 append_body.py --model model.blend --body out/body.blend --out model_with_body.blend \
        [--shift-xy DX DY] [--terrain TERRAIN_OBJECT_NAME] [--keep-patch]

* appends the collection HouseBody (objects, materials, custom properties) from body.blend; nothing is linked, the blend is self-contained
* body.blend is in the roof.json local frame (x east, y north, z up, 0 = lidar ground under the house). If the model is in the same frame
  use no shift; if the model moved the house (facets.json frame roof_json_to_model_shift_xy) pass that shift: it is added to every body vertex
* --terrain NAME: the model's terrain mesh. Its faces whose centre lies inside body.json ground_patch_polygon_xy (plus the shift) are deleted,
  and the body's ground_patch object (the bare earth re-estimated under the footprint: the state raster interpolates across the house)
  fills the hole. Without --terrain the ground_patch object is left in the collection and you decide; --keep-patch keeps it either way
* writes the blend uncompressed, overwrites the source-file paths that appended data keeps with a neutral name, reopens it to prove it
  loads, and scans it for the address/place/path tokens the bundle builder uses (exit 3 on a hit)
The roof mesh in the model is never touched.
"""
import argparse, json, os, re, sys

TOKENS = [r"discovery", r"(?<![\d.])1601(?![\d.])", r"sioux", r"missoula", r"\b42nd\b", r"(?<![\d.])2238(?![\d.])", r"montana", r"south dakota",
          r"rooftec", r"43\.531\d", r"46\.829\d", r"-96\.82\d", r"-114\.03\d", r"/tmp/claude", r"/home/user", r"scratchpad"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--body", required=True, help="body.blend (body.json must sit beside it)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--shift-xy", nargs=2, type=float, default=[0.0, 0.0])
    ap.add_argument("--terrain", default=None)
    ap.add_argument("--keep-patch", action="store_true")
    a = ap.parse_args()
    import bpy
    import bmesh
    from mathutils import Vector
    from shapely.geometry import Point, Polygon

    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.model))
    body_json = json.load(open(os.path.join(os.path.dirname(os.path.abspath(a.body)), "body.json")))
    dx, dy = a.shift_xy
    with bpy.data.libraries.load(os.path.abspath(a.body), link=False) as (src, dst):
        dst.collections = [c for c in src.collections if c == "HouseBody"]
    for lib in list(bpy.data.libraries):          # the appended data is local; drop the Library record (it holds the source file path)
        bpy.data.libraries.remove(lib)
    col = bpy.data.collections.get("HouseBody")
    if col is None:
        print("append_body: no collection HouseBody in", a.body, file=sys.stderr)
        return 2
    bpy.context.scene.collection.children.link(col)
    for ob in col.objects:
        if ob.type == "MESH" and (dx or dy):
            for v in ob.data.vertices:
                v.co.x += dx
                v.co.y += dy
            ob.data.update()
    removed = 0
    if a.terrain:
        ter = bpy.data.objects[a.terrain]
        poly = Polygon([(x + dx, y + dy) for x, y in body_json["ground_patch_polygon_xy"]])
        bm = bmesh.new()
        bm.from_mesh(ter.data)
        mw = ter.matrix_world
        dead = []
        for f in bm.faces:
            c = mw @ f.calc_center_median()
            if poly.contains(Point(c.x, c.y)):
                dead.append(f)
        removed = len(dead)
        bmesh.ops.delete(bm, geom=dead, context="FACES")
        bm.to_mesh(ter.data)
        bm.free()
    patch = col.objects.get("ground_patch")
    if patch is not None and not a.terrain and not a.keep_patch:
        print("append_body: no --terrain given, ground_patch stays in the collection (hide it or pass --terrain)")
    bpy.context.scene.render.filepath = "//render_"
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out), compress=False, relative_remap=False)
    n_obj = len(col.objects)
    # appended IDs keep a weak reference to the file they came from (its absolute path): overwrite it in place with a neutral name
    blob = open(a.out, "rb").read()
    for p in {os.path.abspath(a.body), os.path.abspath(a.model)}:
        pb = p.encode()
        neutral = (b"//" + os.path.basename(p).encode())[:len(pb)]
        blob = blob.replace(pb, neutral + b"\0" * (len(pb) - len(neutral)))
    open(a.out, "wb").write(blob)
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.out))                       # still opens
    raw = open(a.out, "rb").read().decode("latin-1")
    rx = re.compile("|".join(TOKENS), re.I)
    hit = rx.search(raw)
    print(json.dumps({"out": a.out, "body_objects": n_obj, "terrain_faces_removed": removed, "scan_hit": hit.group(0) if hit else None}))
    return 3 if hit else 0


if __name__ == "__main__":
    sys.exit(main())
