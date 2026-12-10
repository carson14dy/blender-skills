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


def _ground_object_hulls(bpy, terrain):
    """Plan hulls of everything that stands on the ground (visible HouseBody objects, the Site collection's draped beds): the terrain
    under them is never smoothed."""
    from shapely.geometry import MultiPoint
    out = []
    obs = []
    for cn in ("HouseBody", "Site"):
        c = bpy.data.collections.get(cn)
        obs += [o for o in (c.all_objects if c else []) if o.type == "MESH" and not o.hide_render and o not in terrain]
    for o in obs:
        pts = [tuple((o.matrix_world @ v.co).xy) for v in o.data.vertices]
        if len(pts) >= 3:
            h = MultiPoint(pts).convex_hull
            if h.geom_type == "Polygon":
                out.append(list(h.exterior.coords))
            elif len(pts):
                out.append(list(h.buffer(0.2).exterior.coords))
    return out


# lane E (v4): fix_site_edges, merged unchanged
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
    if terrain:
        box = RDM.world_bbox([o for o in terrain if o.data.vertices])
        MANIFEST["_tile_box"] = [list(box[0]), list(box[1])] if box else None
    if terrain and os.environ.get("OWNER_TERRAIN_SMOOTH", "1") == "1":   # v4: LiDAR grid ripple off the lawn, >3 m from the roof (beauty only)
        polys = [[tuple((o.matrix_world @ o.data.vertices[i].co).xy) for i in p.vertices] for o in OL._roof_objects(bpy) for p in o.data.polygons]
        polys += _ground_object_hulls(bpy, terrain)
        MANIFEST["terrain_smooth"] = OL.smooth_terrain(bpy, terrain, polys)
    if terrain and os.environ.get("OWNER_SKIRT", "1") == "1":       # v4: no cliff / crack where the 60 m LiDAR tile ends (beauty only)
        MANIFEST["terrain_skirt"] = OL.add_terrain_skirt(bpy, terrain)["terrain_skirt"]
    if os.environ.get("OWNER_DISPLACEMENT", "1") == "1":
        dpx = float(os.environ.get("OWNER_DICING_PX", "1.0"))
        MANIFEST["displacement"] = OL.apply_roof_displacement(bpy, sc, HERE, dicing_px=dpx)
        if os.environ.get("OWNER_RIDGE_CAPS", "1") == "1":
            MANIFEST["ridge_caps"] = OL.build_ridge_caps(bpy, sc)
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
    MANIFEST["static"] = OL.readback(bpy, sc)

    label = os.environ.get("OWNER_LABEL", "") if "stills" in a.only else ""

    def pre(scene, *_):
        state["t"] = time.time()
        vram.reset()
        if label:                                       # the stamp size follows each image's resolution
            MANIFEST["label"] = OL.apply_label(scene, label)

    def post(scene, *_):
        rb = OL.readback(bpy, scene)
        MANIFEST["images"].append({"image": os.path.basename(scene.render.filepath).replace(".part.png", ".png"), "seconds": round(time.time() - state["t"], 2),
                                   "gpu_memory_peak_mb": vram.peak(), "tier": "beauty", **rb})
        if len(MANIFEST["images"]) % 10 == 0:
            write_manifest()
    bpy.app.handlers.render_pre.append(pre)
    bpy.app.handlers.render_post.append(post)
    # crop/debug mode (local CPU before/after checks only; never set on the box): OWNER_DEBUG_CAM=hero_street,aerial_34 keeps only those
    # stills, OWNER_BORDER=x0,y0,x1,y1 (fractions of the frame, y up) renders only that window (render border, cropped to it)
    dbg = [s for s in os.environ.get("OWNER_DEBUG_CAM", "").split(",") if s]
    if dbg:
        plan = dict(plan)
        plan["stills"] = [c for c in plan["stills"] if c["name"] in dbg]
        plan["turntable"] = [c for c in plan["turntable"] if c["name"] in dbg] if any(x.startswith("tt_") for x in dbg) else plan["turntable"]
        MANIFEST["debug"] = {"cams": dbg}
    if os.environ.get("OWNER_BORDER"):
        x0, y0, x1, y1 = (float(v) for v in os.environ["OWNER_BORDER"].split(","))
        sc.render.use_border = True
        sc.render.use_crop_to_border = True
        sc.render.border_min_x, sc.render.border_min_y, sc.render.border_max_x, sc.render.border_max_y = x0, y0, x1, y1
        MANIFEST.setdefault("debug", {})["border"] = [x0, y0, x1, y1]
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


HERO_FILL = float(os.environ.get("OWNER_HERO_FILL", "0.80"))


def _house_points(bpy, n_max=6000):
    """World points of what a viewer sees as the house: roof facets + the visible HouseBody (or Walls) meshes, no ground patch."""
    import numpy as np
    obs = []
    for cn in ("Roof facets", "HouseBody", "Walls"):
        c = bpy.data.collections.get(cn)
        obs += [o for o in (c.all_objects if c else []) if o.type == "MESH" and not o.hide_render and not o.name.startswith("ground_patch")]
    P = np.array([tuple(o.matrix_world @ v.co) for o in obs for v in o.data.vertices]) if obs else np.zeros((0, 3))
    if len(P) > n_max:
        P = P[np.random.default_rng(7).choice(len(P), n_max, replace=False)]
    return P


def reframe_hero(bpy, plan, ground_fn, terrain_box=None):
    """Render fault 4 (v4): render_demo fits the hero to the corners of the house bbox (walls + roof + the walkout ground, ~1.6x the real
    silhouette at a 3/4 swing) and aims at the bbox centre, so the house filled about a third of the frame width. Same bearing, same
    58 deg hfov, same eye height (1.7 m over the ground under the camera); the distance is searched so the REAL house points (roof +
    body vertices) fill HERO_FILL (0.80) of the width and stay inside 0.85 of the height, aimed at the middle of the house's height."""
    import numpy as np
    RD = RDM.RD
    P = _house_points(bpy)
    if not len(P):
        return {"hero": "kept (no house points)"}
    cams = plan["stills"]
    k = next((i for i, c in enumerate(cams) if c["name"] == "hero_street"), None)
    if k is None:
        return {"hero": "kept (no hero_street)"}
    c0 = cams[k]
    intr = c0["intrinsics"]
    W, H = intr["width"], intr["height"]
    flat = RD.bearing_vec(float(c0["bearing"]))
    cxy = 0.5 * (P[:, :2].min(0) + P[:, :2].max(0))
    eye = float(c0.get("eye_height", 1.7))

    def cam_at(d):
        c = np.array([cxy[0] + flat[0] * d, cxy[1] + flat[1] * d, 0.0])
        c[2] = float(ground_fn(c[0], c[1])) + eye
        # aim: the middle of the house's height as seen from here (lowest visible base .. roof top), on the house centre
        t = np.array([cxy[0], cxy[1], 0.5 * (P[:, 2].max() + max(P[:, 2].min(), float(ground_fn(cxy[0], cxy[1])) - 0.5))])
        return c, t

    def fits(d):
        c, t = cam_at(d)
        cam = {"pose": RD.pose_dict(c, RD.look_at(c, t)), "intrinsics": intr}
        uv, z = RD.project(P, cam)
        if np.any(z <= 0.5):
            return False, 0.0
        wx = np.abs(uv[:, 0] - W / 2).max() / (W / 2)
        wy = np.abs(uv[:, 1] - H / 2).max() / (H / 2)
        return bool(wx <= HERO_FILL and wy <= 0.85), float(wx)
    lo, hi = 3.0, 400.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if fits(mid)[0]:
            hi = mid
        else:
            lo = mid
    d = hi
    c, t = cam_at(d)
    old_c = np.asarray(c0["pose"]["center"], float) if "center" in c0["pose"] else None
    new = RD._cam("hero_street", "still", c0.get("index", 0), intr, c, t, split="still", eye_height=eye, bearing=c0["bearing"])
    new["image"] = c0.get("image", "stills/hero_street.png")
    cams[k] = new
    inside = None
    if terrain_box:
        lo_, hi_ = terrain_box
        inside = bool(lo_[0] <= c[0] <= hi_[0] and lo_[1] <= c[1] <= hi_[1])
    return {"hero": "reframed", "fill_width": round(fits(d)[1], 3), "target_fill": HERO_FILL, "distance_m": round(float(d), 2),
            "camera": [round(float(x), 2) for x in c], "look_at": [round(float(x), 2) for x in t],
            "was_camera": None if old_c is None else [round(float(x), 2) for x in old_c], "camera_inside_lidar_tile": inside}


TT_FILL = float(os.environ.get("OWNER_TT_FILL", "0.78"))


def reframe_turntable(bpy, plan, ground_fn, job_tt):
    """v4: render_demo orbits the centre of the house bbox at a radius fitted to the bbox corners (walkout ground included), so the
    house sat small and off-centre. Same frame count, start bearing, elevation and hfov; the orbit centre is the centre of the REAL
    house points and the one radius is the smallest at which every frame keeps them inside TT_FILL of the width / 0.85 of the height."""
    import numpy as np
    RD = RDM.RD
    tt = plan.get("turntable") or []
    if not tt:
        return {"turntable": "none"}
    P = _house_points(bpy)
    if not len(P):
        return {"turntable": "kept (no house points)"}
    intr = tt[0]["intrinsics"]
    W, H = intr["width"], intr["height"]
    el = float((job_tt or {}).get("elev_deg", 22.0))
    cxy = 0.5 * (P[:, :2].min(0) + P[:, :2].max(0))
    target = np.array([cxy[0], cxy[1], 0.5 * (P[:, 2].max() + max(P[:, 2].min(), float(ground_fn(cxy[0], cxy[1])) - 0.5))])
    bearings = [float(c.get("bearing", 0.0)) for c in tt]

    def ok(a, d):
        c = target + RD.bearing_vec(a, el) * d
        cam = {"pose": RD.pose_dict(c, RD.look_at(c, target)), "intrinsics": intr}
        uv, z = RD.project(P, cam)
        if np.any(z <= 0.5):
            return False
        return bool(np.abs(uv[:, 0] - W / 2).max() <= TT_FILL * W / 2 and np.abs(uv[:, 1] - H / 2).max() <= 0.85 * H / 2)
    radius = 0.0
    for a in range(0, 360, 10):
        lo, hi = 3.0, 500.0
        for _ in range(50):
            mid = (lo + hi) / 2
            if ok(a, mid):
                hi = mid
            else:
                lo = mid
        radius = max(radius, hi)
    new = []
    for i, (c0, a) in enumerate(zip(tt, bearings)):
        c = RD._place_above_ground(target + RD.bearing_vec(a, el) * radius, ground_fn, 2.0)
        n = RD._cam(c0["name"], "turntable", c0.get("index", i), intr, c, target, split="turntable", bearing=a % 360)
        for k in ("image",):
            if k in c0:
                n[k] = c0[k]
        new.append(n)
    plan["turntable"] = new
    return {"turntable": "reframed", "frames": len(new), "radius_m": round(radius, 2), "elev_deg": el, "fill": TT_FILL,
            "centre": [round(float(x), 2) for x in target]}


_plan_cameras = RDM.RD.plan_cameras


def plan_cameras(house_bbox, front_az, ground_fn=None, *args, **kw):
    plan = _plan_cameras(house_bbox, front_az, ground_fn, *args, **kw)
    if os.environ.get("OWNER_REFRAME_HERO", "1") == "1" and ground_fn is not None:
        try:
            import bpy
            MANIFEST["hero_framing"] = reframe_hero(bpy, plan, ground_fn, MANIFEST.get("_tile_box"))
        except ImportError:
            pass
    if os.environ.get("OWNER_CAMERAS_FROM"):                 # local A/B crops only (never on the box): reuse the still cameras of an earlier run
        prev = {c["name"]: c for c in json.load(open(os.environ["OWNER_CAMERAS_FROM"]))["cameras"]}
        for i, c in enumerate(plan["stills"]):
            if c["name"] in prev:
                n = dict(c)
                n["pose"], n["intrinsics"] = prev[c["name"]]["pose"], prev[c["name"]]["intrinsics"]
                plan["stills"][i] = n
        MANIFEST["cameras_from"] = os.path.basename(os.environ["OWNER_CAMERAS_FROM"])
    if os.environ.get("OWNER_REFRAME_TT", "1") == "1" and ground_fn is not None:
        try:
            import bpy
            MANIFEST["turntable_framing"] = reframe_turntable(bpy, plan, ground_fn, (kw.get("job") or {}).get("turntable"))
        except ImportError:
            pass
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
