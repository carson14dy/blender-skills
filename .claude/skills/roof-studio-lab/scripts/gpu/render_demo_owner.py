#!/usr/bin/env python3
"""render_demo_owner.py - Blender-Suite's render_demo.py, unmodified, run with the owner's mandatory render settings and the
true-displacement shingle roof. gpu_job.sh calls it through its RENDER_DEMO variable with render_demo.py's own arguments.

    RENDER_DEMO_ORIG=<Blender-Suite>/property-model-pipeline/scripts/blender/render_demo.py python3 render_demo_owner.py BLEND OUTDIR --job JOB ...

What is added (nothing in render_demo.py is edited; its functions are wrapped):
  * the owner's rtx6000/1 profile (render_rtx6000.py, unedited), beauty tier: every set at 3840x2160 and 1024 samples, adaptive threshold 0.01,
    OIDN on the GPU, AgX Medium High Contrast, 16-bit RGBA PNG, viewport preview 128 + denoise. It is applied in setup_device, i.e. AFTER
    render_demo's setup_look, which would otherwise leave 8-bit RGB PNG;
  * OptiX only: the stage fails (exit 4) when there is no OptiX GPU; every CPU device use=False;
  * the roof is replaced, in memory and for the render only, by the displaced shingle copy (OWNER_DISPLACEMENT=0 turns it off);
  * OUTDIR/owner_manifest_<set>.json: the full profile readback for EVERY image (render_rtx6000.readback + time + GPU memory peak in MB from
    nvidia-smi), the displacement info and the sha256 of render_demo.py. owner_check.py asserts render_rtx6000.verify() on each image.
"""
import atexit
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ORIG = os.environ.get("RENDER_DEMO_ORIG")
if not ORIG or not os.path.exists(ORIG):
    sys.exit("render_demo_owner: set RENDER_DEMO_ORIG to Blender-Suite's scripts/blender/render_demo.py")
sys.path.insert(0, os.path.dirname(ORIG))

import render_demo as RDM  # noqa: E402  (Blender-Suite's, unmodified)
import owner_look as OL  # noqa: E402

MANIFEST = {"schema": "owner_manifest/2", "profile": OL.RR.PROFILE_ID, "render_demo_sha256": hashlib.sha256(open(ORIG, "rb").read()).hexdigest(),
            "required": OL.OWNER, "displacement": None, "images": [], "argv": sys.argv[1:], "note": {
                "profile": "render_rtx6000.py rtx6000/1, beauty tier, unedited", "check_passes": "J2 flat-colour passes and the J4 synthetic sensor are measurement checks, not beauty renders: the profile does not apply"}}
OUT = {"dir": None, "name": "owner_manifest.json"}


def write_manifest():
    if OUT["dir"] and (MANIFEST["images"] or not os.path.exists(os.path.join(OUT["dir"], OUT["name"]))):   # a resumed run that skipped every frame keeps the earlier manifest
        tmp = os.path.join(OUT["dir"], OUT["name"] + ".tmp")
        with open(tmp, "w") as f:
            json.dump(MANIFEST, f, indent=1, default=float)
        os.replace(tmp, os.path.join(OUT["dir"], OUT["name"]))


atexit.register(write_manifest)

_apply_overrides = RDM.apply_overrides


def apply_overrides(job, a):
    job = _apply_overrides(job, a)
    # rtx6000/1 beauty tier: stills, turntable (and the crops) at 3840x2160 and 1024 samples (2048 with RTX6000_HEAVY=1); an explicit
    # --samples (a rehearsal) is kept
    n = a.samples or (2048 if os.environ.get("RTX6000_HEAVY") == "1" else OL.OWNER["samples_min"])
    for k in ("stills", "turntable"):
        job.setdefault(k, {})["samples"] = n
        job[k]["size"] = list(OL.OWNER["resolution"])
    job.setdefault("train", {})["samples"] = n
    return job


def fix_site_edges(bpy):
    """Ground cover (the lawn tile) is a draped mesh whose OPEN edge hovers a few cm above the flat grade plane: from an eye-height camera the gap
    shows the occluded underside of the tile as a thin black crack (hero_street of the first GPU run). Every boundary vertex of such a mesh is
    lowered to just under the grade plane, so the tile meets the plane in a clean intersection line like the rest of the lawn does. Site fill, not
    measured geometry; changes only vertices of the tile's outer boundary (<= a few cm). Returns what was done (for the manifest)."""
    from mathutils import Vector
    grade = bpy.data.objects.get("Ground (grade)")
    if grade is None or os.environ.get("OWNER_SITE_EDGE_FIX", "1") != "1":
        return {"applied": False, "reason": "no grade plane" if grade is None else "disabled"}
    gz = max((grade.matrix_world @ Vector(c)).z for c in grade.bound_box)
    roof = [o for o in bpy.data.objects if o.type == "MESH" and (o.name == "Roof" or o.name.startswith("Roof F"))]
    big = 20.0
    done = []
    for o in bpy.data.objects:
        if o.type != "MESH" or o in roof or o.name.startswith(("Ground", "Terrain", "RenderDemo")) or not o.data.polygons:
            continue
        ext = [max((o.matrix_world @ Vector(c))[i] for c in o.bound_box) - min((o.matrix_world @ Vector(c))[i] for c in o.bound_box) for i in (0, 1)]
        if min(ext) < big:
            continue
        me = o.data
        bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
        lo_x, hi_x = min(p.x for p in bb), max(p.x for p in bb)
        lo_y, hi_y = min(p.y for p in bb), max(p.y for p in bb)
        eps = 0.05
        inv = o.matrix_world.inverted()
        moved, maxd, edge_n = 0, 0.0, 0
        for v_ in me.vertices:                        # the tile's own outer rim (its bounding-box edge); the mesh is made of loose triangles, so "open edges" are everywhere
            w = o.matrix_world @ v_.co
            if w.x <= lo_x + eps or w.x >= hi_x - eps or w.y <= lo_y + eps or w.y >= hi_y - eps:
                edge_n += 1
                if w.z > gz - 0.01:
                    maxd = max(maxd, w.z - (gz - 0.01))
                    w.z = gz - 0.01
                    v_.co = inv @ w
                    moved += 1
        me.update()
        done.append({"object": o.name, "rim_vertices": edge_n, "lowered": moved, "max_drop_cm": round(maxd * 100, 2)})
    return {"applied": True, "grade_z": gz, "objects": done}


_open_scene = RDM.open_scene


def open_scene(bpy, blend):
    sc, terrain = _open_scene(bpy, blend)
    MANIFEST["site_edge_fix"] = fix_site_edges(bpy)
    if os.environ.get("OWNER_DISPLACEMENT", "1") == "1":
        dpx = float(os.environ.get("OWNER_DICING_PX", "1.0"))
        MANIFEST["displacement"] = OL.apply_roof_displacement(bpy, sc, HERE, dicing_px=dpx)
        print("render_demo_owner: roof displacement:", json.dumps({k: v for k, v in MANIFEST["displacement"].items() if k != "facets"})[:400], flush=True)
    else:
        MANIFEST["displacement"] = {"displacement": "off (OWNER_DISPLACEMENT=0)"}
    return sc, terrain


def setup_device(bpy, sc, device):
    if device != "gpu" and os.environ.get("RTX6000_ALLOW_CPU") != "1":
        raise SystemExit("render_demo_owner: the owner's profile is OptiX GPU only (--device gpu)")
    kind = OL.apply_owner_settings(bpy, sc)        # AFTER setup_look (PNG 8-bit RGB / its AgX look): the profile has the last word
    names = sorted({d.name for d in bpy.context.preferences.addons["cycles"].preferences.devices if d.type == kind}) if kind else ["CPU (rehearsal)"]
    return f"GPU {kind}: " + ", ".join(names) if kind else "CPU (RTX6000_ALLOW_CPU rehearsal)"


_render_sets = RDM.render_sets


def render_sets(bpy, sc, plan, paths, a, out, timings, device_desc):
    OUT["dir"] = out
    OUT["name"] = "owner_manifest_" + "-".join(a.only) + ".json"        # one manifest per render_demo process (stills, turntable)
    vram = OL.Vram()
    state = {"t": 0.0}
    only_cam = os.environ.get("OWNER_DEBUG_CAM")                 # rehearsal / crop proofs only: render one named camera, optionally a border
    if only_cam:
        plan["stills"] = [c for c in plan["stills"] if c["name"] == only_cam]
        plan["turntable"], plan["train"], plan["holdout"] = [], [], []
        paths = {k: v for k, v in paths.items() if os.path.splitext(os.path.basename(v))[0] == only_cam}
    border = os.environ.get("OWNER_BORDER")                      # "x0,y0,x1,y1" fractions of the frame (0..1, y from the top)
    if border:
        x0, y0, x1, y1 = (float(v) for v in border.split(","))
        sc.render.use_border, sc.render.use_crop_to_border = True, True
        sc.render.border_min_x, sc.render.border_max_x = x0, x1
        sc.render.border_min_y, sc.render.border_max_y = 1.0 - y1, 1.0 - y0
    MANIFEST["static"] = OL.readback(bpy, sc)

    def pre(scene, *_):
        state["t"] = time.time()
        vram.reset()

    def post(scene, *_):
        rb = OL.readback(bpy, scene)
        MANIFEST["images"].append({"image": os.path.basename(scene.render.filepath).replace(".part.png", ".png"), "seconds": round(time.time() - state["t"], 2),
                                   "gpu_memory_peak_mb": vram.peak(), "tier": "beauty", **rb})
        if len(MANIFEST["images"]) % 10 == 0:
            write_manifest()
    bpy.app.handlers.render_pre.append(pre)
    bpy.app.handlers.render_post.append(post)
    try:
        return _render_sets(bpy, sc, plan, paths, a, out, timings, device_desc)
    finally:
        write_manifest()


_scene_bboxes = RDM.scene_bboxes


def scene_bboxes(bpy):
    """render_demo takes the walls bbox from the Walls collection's NON-hidden meshes. With the house body the pipeline Walls are hidden
    (the body replaces them), so the walls bbox is the body's own wall_* objects (same frame, same height reference)."""
    wb, rb, cb = _scene_bboxes(bpy)
    # the clear bbox (what ground cameras must stay outside of) is every non-hidden mesh: that includes the 68 m lawn tile, which pushed the street
    # hero out to 52 m and left the house at a third of the frame. Ground cover (a mesh wider than 3x the house footprint) is not an obstacle.
    if os.environ.get("OWNER_HERO_LEGACY") != "1" and (wb is not None or rb is not None):
        base = RDM.RD.union_bbox(wb, rb)
        foot = max(base[1][0] - base[0][0], base[1][1] - base[0][1])
        objs = [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_render and not o.name.startswith(("Terrain", "Ground", "RenderDemo"))
                and "Site" not in [c.name for c in o.users_collection]]
        keep = []
        for o in objs:
            bb = RDM.world_bbox([o])
            if bb and max(bb[1][0] - bb[0][0], bb[1][1] - bb[0][1]) <= 3.0 * foot:
                keep.append(o)
        cb2 = RDM.world_bbox(keep)
        if cb2:
            MANIFEST["clear_bbox"] = {"objects_kept": len(keep), "objects_dropped_as_ground_cover": len(objs) - len(keep)}
            cb = cb2
    col = bpy.data.collections.get("HouseBody")
    if col is not None and wb is None:
        ws = [o for o in col.all_objects if o.type == "MESH" and not o.hide_render and o.name.startswith("wall_")]
        wb = RDM.world_bbox(ws) if ws else None
        MANIFEST["walls_bbox_source"] = "HouseBody wall_* objects (%d)" % len(ws)
    return wb, rb, cb


_make_ground_fn = RDM.make_ground_fn


def make_ground_fn(bpy, terrain, fallback_z):
    """render_demo's ground function returns the terrain minimum for any xy outside the terrain tile, which puts an eye-height camera that
    sits beyond the tile (the street hero is ~8 m outside a 60 m tile) UNDER the terrain's rim. Clamp xy to the tile (0.5 m inside), so
    the eye is 1.7 m above the nearest tile-edge ground."""
    fn, zmin = _make_ground_fn(bpy, terrain, fallback_z)
    box = RDM.world_bbox([o for o in terrain if o.data.vertices]) if terrain else None
    if not box:
        return fn, zmin
    lo, hi = box
    MANIFEST["ground_fn"] = "terrain, xy clamped to the tile (%.1f..%.1f, %.1f..%.1f)" % (lo[0], hi[0], lo[1], hi[1])
    return (lambda x, y: fn(min(max(x, lo[0] + 0.5), hi[0] - 0.5), min(max(y, lo[1] + 0.5), hi[1] - 0.5))), zmin


_plan_cameras = RDM.RD.plan_cameras


def _house_points(bpy):
    """World-space vertices of the house itself (walls or the house body's walls, plus the roof): what the owner means by 'the house' in the frame."""
    import numpy as np
    objs = []
    for cn in ("Walls", "Roof facets"):
        col = bpy.data.collections.get(cn)
        objs += [o for o in (col.all_objects if col else []) if o.type == "MESH" and not o.hide_render and "displaced" not in o.name and not o.name.startswith("Roof (")]
    col = bpy.data.collections.get("HouseBody")
    if col is not None:
        objs += [o for o in col.all_objects if o.type == "MESH" and not o.hide_render and o.name.startswith("wall_")]
    pts = []
    for o in objs:
        mw = o.matrix_world
        pts += [tuple(mw @ v.co) for v in o.data.vertices]
    return np.array(pts, float) if pts else None


def plan_cameras(house_bbox, front_az, ground_fn=None, job=None, **kw):
    """Blender-Suite's street hero is fitted so that the house's bounding-BOX corners fill 78 % of the half-frame, then pushed out to clear the
    site's extent: the house itself ended at about a third of the frame width with an empty foreground. The owner wants the house at 60-70 % of the
    width. The hero camera keeps Blender-Suite's direction, target, eye height and lens and is only moved along its own line of sight until the
    house's real vertices (walls/body walls + roof) span OWNER_HERO_WIDTH (0.65) of the image width. Other cameras are untouched."""
    import numpy as np
    plan = _plan_cameras(house_bbox, front_az, ground_fn, job=job, **kw)
    if os.environ.get("OWNER_HERO_LEGACY") == "1":
        return plan
    import bpy
    pts = _house_points(bpy)
    if pts is None:
        return plan
    RD = RDM.RD
    want = float(os.environ.get("OWNER_HERO_WIDTH", "0.65"))
    for i, c in enumerate(plan["stills"]):
        if c["name"] != "hero_street":
            continue
        tgt = np.array(c["look_at"], float)
        c0 = np.array(c["pose"]["center"], float)
        flat = c0 - tgt
        flat[2] = 0.0
        flat /= np.linalg.norm(flat)
        intr = c["intrinsics"]
        W = intr["width"]
        foot = float(np.hypot(*(pts[:, :2].max(0) - pts[:, :2].min(0))))
        lo_d, hi_d = 0.5 * foot + 3.0, 400.0

        def cam_at(d):
            cc = tgt + flat * d
            cc[2] = float(ground_fn(cc[0], cc[1])) + RD.EYE_HEIGHT if ground_fn else cc[2]
            return RD._cam("hero_street", "still", 0, intr, cc, tgt, split="still", eye_height=RD.EYE_HEIGHT, bearing=c.get("bearing"))

        def width_frac(d):
            uv, z = RD.project(pts, cam_at(d))
            ok = z > 0.05
            return (uv[ok, 0].max() - uv[ok, 0].min()) / W if ok.any() else 9.0
        lo, hi = lo_d, hi_d
        for _ in range(60):
            mid = (lo + hi) / 2
            if width_frac(mid) > want:
                lo = mid
            else:
                hi = mid
        d = max(hi, lo_d)
        new = cam_at(d)
        plan["stills"][i] = new
        wf = width_frac(d)
        plan.setdefault("notes", []).append("hero_street moved along its line of sight to %.1f m: house width %.0f %% of the frame (Blender-Suite's rig put it at %.0f %%)" % (d, 100 * wf, 100 * (lambda uv: (uv[:, 0].max() - uv[:, 0].min()) / W)(RD.project(pts, c)[0])))
        MANIFEST["hero_framing"] = {"house_width_fraction": round(float(wf), 3), "target": want, "distance_m": round(float(d), 2)}
    return plan


RDM.RD.plan_cameras = plan_cameras
RDM.make_ground_fn = make_ground_fn
RDM.scene_bboxes = scene_bboxes
RDM.apply_overrides = apply_overrides
RDM.open_scene = open_scene
RDM.setup_device = setup_device
RDM.render_sets = render_sets

if __name__ == "__main__":
    sys.exit(RDM.main(sys.argv[1:]))
