#!/usr/bin/env python3
"""Photo measurement tool for Rooftec roof jobs. CPU only (numpy + Pillow); photos never leave this machine.

  python3 pm_photo.py info IMAGE                     EXIF: focal length in px, date, size (no GPS is printed)
  python3 pm_photo.py grid IMAGE [--crop x0,y0,x1,y1 --scale 2]   labelled pixel grid to read picks off (kept in photos/)
  python3 pm_photo.py marks PICKS IMAGE              draw the picks on the photo to check them (kept in photos/)
  python3 pm_photo.py desk                           the desk-estimate comparables read from roof.json
  python3 pm_photo.py points                         named model points (ridge0.a, eave5.b ...) for photo<->model pairs
  python3 pm_photo.py measure PICKS.json             rectified measurements with Monte-Carlo sigma -> office/results/
  python3 pm_photo.py ingest FOLDER --origin ... --licence ... --source ...   register a folder of photos in the manifest
  python3 pm_photo.py solve JOINT.json               joint camera + model solve of several photos, Monte-Carlo sigma
  python3 pm_photo.py measure-all                    every filled office/picks/*.json (walk-around of many photos)
  python3 pm_photo.py match PAIRS.json --image IMG   camera resection + model-edge overlay (kept in photos/)
  python3 pm_photo.py report                         office/photo-obs.csv + office/PHOTO_REPORT.md from all results
  python3 pm_photo.py check                          manifest, no tracked images, no private text
"""
import argparse
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

from photomeasure import desk as D  # noqa: E402
from photomeasure import geometry as G  # noqa: E402
from photomeasure import manifest as MF  # noqa: E402
from photomeasure import measure as M  # noqa: E402
from photomeasure import model as MD  # noqa: E402
from photomeasure import overlay as OV  # noqa: E402
from photomeasure import report as RP  # noqa: E402

OFFICE = os.path.join(HERE, "office")
DEFAULT_GLTF = os.path.normpath(os.path.join(HERE, "..", "studio-lab", "site", "houses", "missoula-office.gltf.json"))


def cmd_info(a):
    for p in a.images:
        print(json.dumps(G.exif(p), indent=2, default=str))


def _photos_dir(path):
    """Anything drawn on a photo must stay in the git-ignored photos/ folder."""
    full = os.path.abspath(path)
    if not full.startswith(os.path.join(HERE, "photos") + os.sep):
        raise SystemExit("refusing to write %s: images made from a photo go only in handoffs/photo-measure/photos/ (git-ignored)" % path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    return full


def cmd_grid(a):
    crop = tuple(int(v) for v in a.crop.split(",")) if a.crop else None
    out = _photos_dir(a.out or os.path.join(HERE, "photos", "grid.png"))
    print("wrote", out, OV.grid(a.image, out, crop, a.step, a.scale), "(labels are original-image pixels)")


def cmd_marks(a):
    out = _photos_dir(a.out or os.path.join(HERE, "photos", "marks.png"))
    print("wrote", out, "with", OV.marks(a.image, json.load(open(a.picks)), out), "marks")


def cmd_desk(a):
    for r in D.table(D.load(a.roof)):
        print("%-18s %8.2f +- %.2f %-8s %s" % (r["target"], r["value"], r["sigma"], r["unit"], r["basis"]))


def cmd_points(a):
    doc = D.load(a.roof)
    for k, v in MD.named_points(doc).items():
        print("%-14s %8.3f %8.3f %7.3f" % (k, *v))


def _load_results():
    res = []
    for f in sorted(glob.glob(os.path.join(OFFICE, "results", "*.json"))):
        d = json.load(open(f))
        res += d.get("results", [])
    return res


def cmd_ingest(a):
    path = os.path.join(OFFICE, "photos_manifest.json")
    mf = json.load(open(path))
    n = MF.ingest(a.folder, mf, a.origin, a.licence, a.source, a.prefix)
    json.dump(mf, open(path, "w"), indent=2)
    print("added %d photos to the manifest (images stay in %s; people_visible is null until you look: set true and blur, or false)" % (n, a.folder))


def cmd_solve(a):
    """Joint camera + model solve of several street photos against the desk model (photomeasure/bundle.py)."""
    from photomeasure import bundle as B
    spec = json.load(open(a.picks))
    doc = D.load(a.roof)
    out = {"picks": a.picks, "runs": []}
    for assume in ([[]] if not a.assume else [x.split("+") if x != "none" else [] for x in a.assume]):
        for scale in a.prior_scale:
            cprior = {}
            if a.camera_pitch_sigma is not None:
                cprior["pitch_deg"] = (0.0, a.camera_pitch_sigma)
            if a.camera_roll_sigma is not None:
                cprior["roll_deg"] = (0.0, a.camera_roll_sigma)
            opts = {}
            if a.coordinator:       # the coordinator's brief: level cameras, one focal prior, shared street level, door-top line
                cprior.update(pitch_deg=(0.0, 1.0), roll_deg=(0.0, 1.0), camera_height_m=(2.5, 0.5))
                opts = dict(shared_focal=(60.0, 90.0), shared_street=True, doors=True)
            opts.update({k: v for k, v in (("shared_focal", tuple(a.shared_focal) if a.shared_focal else None), ("shared_street", a.shared_street or None), ("doors", a.doors or None)) if v})
            P = B.Problem(doc, spec, photos=tuple(a.photos.split(",")), prior_scale=scale, assume=assume, camera_prior=cprior or None, **opts)
            r = P.run(n=a.n, seed=a.seed)
            r["prior_scale"] = scale
            out["runs"].append(r)
            print("assume %-28s prior x%.0f  chi2 %.1f for %d residuals, %d draws" % ("+".join(assume) or "nothing", scale, r["chi2"], r["n_resid"], r["n_draws"]))
            for k in ("garage", "garage_left", "garage_right", "main", "apex_fraction", "garage_ridge_ft", "main_ridge_ft", "front_eave_ft"):
                d = r["derived"][k]
                print("   %-16s %7.2f +- %-5.2f (prior %7.2f +- %.2f, info %s)" % (k, d["value"], d["sigma"], d["prior_value"], d["prior_sigma"], "%.2f" % d["info"] if d["info"] is not None else "-"))
            for ph, c in r["fit"].items():
                print("   photo %s: rms %.1f px over %d points; camera pitch %.1f deg, f %.0f px (hfov %.0f deg)" % (ph, c["rms_px"], c["n"], r["cameras"][ph]["pitch_deg"], r["cameras"][ph]["f_px"], r["cameras"][ph]["hfov_deg"]))
            if r["prior_tension"]:
                print("   priors pulled past 2 sigma:", r["prior_tension"])
    os.makedirs(os.path.join(OFFICE, "results"), exist_ok=True)
    path = a.out or os.path.join(OFFICE, "results", "joint-%s.json" % os.path.splitext(os.path.basename(a.picks))[0])
    json.dump(out, open(path, "w"), indent=1)
    print("wrote", path)


def cmd_measure_all(a):
    """Every filled picks file in office/picks (a walk-around of 40 photos = 40 picks files), one results file each."""
    import copy
    done = 0
    for f in sorted(glob.glob(os.path.join(OFFICE, "picks", "*.json"))):
        spec = json.load(open(f))
        if "_template" in spec or "TEMPLATE" in f:
            continue
        b = copy.copy(a)
        b.picks, b.out = f, None
        cmd_measure(b)
        done += 1
    print("measured %d picks files" % done)


def cmd_measure(a):
    spec = json.load(open(a.picks))
    if "_template" in spec and M.unfilled({k: v for k, v in spec.items() if k != "image"}):
        raise SystemExit("this picks file is still a template: fill in the pixels first (%s)" % ", ".join(M.unfilled({k: v for k, v in spec.items() if k != "image"})[:4]))
    results = M.measure_all(spec, n=a.n, seed=a.seed)
    flags = M.scale_check_flags(results)
    out = a.out or os.path.join(OFFICE, "results", "%s.json" % spec.get("photo_id", "photo"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump({"photo_id": spec.get("photo_id"), "picks": os.path.relpath(a.picks, HERE) if os.path.isabs(a.picks) else a.picks,
               "results": results, "scale_checks": flags}, open(out, "w"), indent=1)
    desk_rows = D.table(D.load(a.roof))
    for r in RP.compare_all(results, desk_rows):
        c = r["comparison"]
        print("%-34s %9s +- %-7s %s" % (r["name"], RP._fmt(r["unit"], r["value"]), RP._fmt(r["unit"], r["sigma"]),
                                        ("desk %s +- %s  z %+.1f  %s" % (RP._fmt(r["unit"], c["desk_value"]), RP._fmt(r["unit"], c["desk_sigma"]), c["z"], c["status"])) if c else "(no desk comparable)"))
    for f in flags:
        print("scale check %s: %.2f ft vs %.2f ft assumed (z %+.1f) %s" % (f["name"], f["measured_ft"], f["expected_ft"], f["z"], "ok" if f["ok"] else "DISAGREES"))
    print("wrote", out)


def _resolve(pair, pts):
    if "xyz" in pair:
        return pair["xyz"]
    if pair["model"] not in pts:
        raise SystemExit("unknown model point %r; run `pm_photo.py points`" % pair["model"])
    return pts[pair["model"]]


def cmd_match(a):
    d = json.load(open(a.pairs))
    doc = D.load(a.roof)
    pts = MD.named_points(doc)
    uv = [p["px"] for p in d["pairs"]]
    X = [_resolve(p, pts) for p in d["pairs"]]
    im = d.get("image", {})
    W, H = im.get("width"), im.get("height")
    if a.image:
        info = G.exif(a.image)
        W, H = info["width"], info["height"]
    K = None
    f, _, _ = M._f_and_centre({"image": im}) if W else (None, 0, 0)
    if f:
        K = [[f, 0, W / 2], [0, f, H / 2], [0, 0, 1]]
    cam = G.solve_camera(uv, X, K=K if not a.free_focal else None, refine_focal=a.refine_focal)
    out = {k: cam[k] for k in ("centre", "rms_px", "rms_m_at_depth", "mean_depth_m", "errors_px", "K")}
    out["names"] = [p.get("model") or "xyz" for p in d["pairs"]]
    out["verdict"] = "OK" if cam["rms_px"] <= 5.0 else "RMS over 5 px: a pick or the model is wrong"
    os.makedirs(os.path.join(OFFICE, "results"), exist_ok=True)
    json.dump({"photo_id": d.get("photo_id"), "match": out}, open(os.path.join(OFFICE, "results", "match-%s.json" % d.get("photo_id", "photo")), "w"), indent=1)
    print(json.dumps({k: out[k] for k in ("centre", "rms_px", "mean_depth_m", "verdict")}, indent=1))
    for n, e in zip(out["names"], cam["errors_px"]):
        print("  %-14s %.1f px" % (n, e))
    gl = a.gltf or DEFAULT_GLTF
    walls = None
    if os.path.exists(gl):
        g = MD.load_gltf(gl)
        c, _ = MD.centre_from_roof(doc, g["Roof"])
        walls = MD.gltf_to_local(g["Walls"], c)
    ov = _photos_dir(a.overlay or os.path.join(HERE, "photos", "%s_overlay.png" % d.get("photo_id", "photo")))
    OV.draw(cam, MD.edge_list(doc, walls), size=(W, H), image_path=a.image, out_path=ov)
    print("overlay (contains the photo, git-ignored):", ov)


def _joint_runs():
    runs = []
    for f in sorted(glob.glob(os.path.join(OFFICE, "results", "joint-*.json"))):
        for r in json.load(open(f)).get("runs", []):
            r = dict(r)
            r["_file"] = os.path.basename(f)
            runs.append(r)
    return runs


def cmd_report(a):
    results = _load_results()
    desk_rows = D.table(D.load(a.roof))
    compared = RP.compare_all([r for r in results if r["kind"] != "scale_check"], desk_rows)
    flags = []
    for f in sorted(glob.glob(os.path.join(OFFICE, "results", "*.json"))):
        flags += json.load(open(f)).get("scale_checks", [])
    manifest = json.load(open(os.path.join(OFFICE, "photos_manifest.json")))
    extra = [open(f).read().strip() for f in sorted(glob.glob(os.path.join(OFFICE, "crosschecks", "*.txt")))]
    joint = []
    if _joint_runs():
        joint = RP.summarize_joint(_joint_runs(), desk_rows)
    RP.write_obs_csv(results, os.path.join(OFFICE, "photo-obs.csv"), joint=joint[0] if joint else ())
    open(os.path.join(OFFICE, "PHOTO_REPORT.md"), "w").write(RP.markdown(manifest, compared, flags, desk_rows, extra, joint=joint))
    print("wrote office/photo-obs.csv and office/PHOTO_REPORT.md (%d readings)" % len(results))


PRIVATE_PATTERNS = [(r"[\w.+-]+@[\w-]+\.[\w.]+", "email"), (r"\b\d{3}[-. ]\d{3}[-. ]\d{4}\b", "phone"),
                    (r"\b\d{3,5} (?:[NSEW] )?(?!42nd St\b)[0-9A-Za-z]+(?: [A-Za-z0-9]+)? (?:St|Street|Ave|Avenue|Rd|Road|Dr|Drive|Ln|Lane|Blvd|Ct|Court|Way)\b", "street address")]


def cmd_check(a):
    problems = []
    mf = json.load(open(os.path.join(OFFICE, "photos_manifest.json")))
    problems += MF.check(mf)
    problems += ["tracked image file: %s" % f for f in MF.tracked_images(HERE)]
    for root, _, files in os.walk(HERE):
        if "__pycache__" in root or os.sep + "photos" in root:
            continue
        for n in files:
            if n.endswith((".json", ".csv", ".md", ".py", ".txt")) and not n.startswith("test_"):
                text = open(os.path.join(root, n), errors="ignore").read()
                for pat, what in PRIVATE_PATTERNS:
                    for m in re.finditer(pat, text):
                        problems.append("%s: %s %r" % (os.path.relpath(os.path.join(root, n), HERE), what, m.group(0)))
    print("\n".join(problems) if problems else "check passed: manifest ok, no tracked images, no private text")
    sys.exit(1 if problems else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--roof", default=None, help="roof.json (default: the office example in the roof-measure skill)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("info"); s.add_argument("images", nargs="+"); s.set_defaults(fn=cmd_info)
    s = sp.add_parser("grid"); s.add_argument("image"); s.add_argument("--crop", help="x0,y0,x1,y1 in image pixels"); s.add_argument("--step", type=int, default=100)
    s.add_argument("--scale", type=float, default=1.0); s.add_argument("--out"); s.set_defaults(fn=cmd_grid)
    s = sp.add_parser("marks"); s.add_argument("picks"); s.add_argument("image"); s.add_argument("--out"); s.set_defaults(fn=cmd_marks)
    s = sp.add_parser("desk"); s.set_defaults(fn=cmd_desk)
    s = sp.add_parser("points"); s.set_defaults(fn=cmd_points)
    s = sp.add_parser("ingest"); s.add_argument("folder"); s.add_argument("--origin", required=True); s.add_argument("--licence", required=True)
    s.add_argument("--source", required=True); s.add_argument("--prefix", default="walk"); s.set_defaults(fn=cmd_ingest)
    s = sp.add_parser("solve"); s.add_argument("picks"); s.add_argument("--photos", default="B,C"); s.add_argument("--n", type=int, default=40); s.add_argument("--seed", type=int, default=0)
    s.add_argument("--prior-scale", type=float, nargs="+", default=[3.0], help="multiply the desk sigmas of the model parameters (1 = trust the desk, 3 = let the photos move it)")
    s.add_argument("--camera-pitch-sigma", type=float, help="sigma (deg) of the camera pitch prior, default 5; 1 = 'verticals are vertical', 20 = free")
    s.add_argument("--camera-roll-sigma", type=float, help="sigma (deg) of the camera roll prior, default 1.5")
    s.add_argument("--shared-focal", type=float, nargs=2, metavar=("HFOV_LO", "HFOV_HI"), help="one focal length for all photos, uniform in this horizontal field of view (deg)")
    s.add_argument("--shared-street", action="store_true", help="camera z = one shared street level + height above the street (2.5 +- 0.5 m)")
    s.add_argument("--doors", action="store_true", help="use the level_lines of the picks file (door tops: one level 3-D line on the gable wall face)")
    s.add_argument("--coordinator", action="store_true", help="level cameras (pitch, roll 0 +- 1 deg), shared focal 60-90 deg, shared street level, door-top line")
    s.add_argument("--assume", nargs="*", help="extra assumptions per run: none, level-eaves, symmetric-gable, level-eaves+symmetric-gable"); s.add_argument("--out"); s.set_defaults(fn=cmd_solve)
    s = sp.add_parser("measure-all"); s.add_argument("--n", type=int, default=2000); s.add_argument("--seed", type=int, default=0); s.set_defaults(fn=cmd_measure_all)
    s = sp.add_parser("measure"); s.add_argument("picks"); s.add_argument("--n", type=int, default=2000); s.add_argument("--seed", type=int, default=0); s.add_argument("--out"); s.set_defaults(fn=cmd_measure)
    s = sp.add_parser("match"); s.add_argument("pairs"); s.add_argument("--image"); s.add_argument("--gltf"); s.add_argument("--overlay")
    s.add_argument("--refine-focal", action="store_true"); s.add_argument("--free-focal", action="store_true"); s.set_defaults(fn=cmd_match)
    s = sp.add_parser("report"); s.set_defaults(fn=cmd_report)
    s = sp.add_parser("check"); s.set_defaults(fn=cmd_check)
    a = ap.parse_args()
    a.roof = a.roof
    a.fn(a)


if __name__ == "__main__":
    main()
