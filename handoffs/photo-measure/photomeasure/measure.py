"""Measurements from one photo: rectify a plane with a reference object, read lengths / heights / pitch /
overhang off it, every value with a Monte-Carlo 1-sigma over click noise and over the reference's size.

Picks file (see tests and office/picks/*.json):
{"photo_id": "...", "date": "2025-08", "px_sigma": 2.0,
 "image": {"width": 1920, "height": 1080, "hfov_deg": 90, "f_px": null, "f_sigma_px": null},
 "planes": {"front_wall": {"ref": {"object": "entry_door", "px": [BL, BR, TR, TL]}, "mode": "reference"}},
 "measure": [{"name": ..., "plane": "front_wall", "kind": "height", "a": [u, v], "b": [u, v], "target": "M.eave_height"}]}

kinds: height (b above a, plane y), horizontal (|dx|), distance, pitch (low, high), apex_fraction (a, b, c),
overhang (fascia_px, wall_top_px; needs a focal length), scale_check (a, b, expect: {object|nominal_m, sigma_m}).
"""
from __future__ import annotations

import math

import numpy as np

from . import geometry as G
from . import refs as R

FT = 0.3048
N_MC = 1500


class PickError(ValueError):
    pass


def _f_and_centre(spec):
    im = spec.get("image", {})
    if not im.get("width") or not im.get("height"):
        raise PickError("image.width and image.height (the screenshot's pixel size) are needed")
    W, Hh = float(im["width"]), float(im["height"])
    f = im.get("f_px")
    if f is None and im.get("hfov_deg"):
        f = G.f_from_hfov(W, float(im["hfov_deg"]))
    if f is None and im.get("f35"):
        f = float(im["f35"]) / G.DIAG_35MM * math.hypot(W, Hh)
    sf = im.get("f_sigma_px")
    if f is not None and sf is None:
        sf = 0.10 * f
    return (float(f) if f else None), (float(sf) if sf else 0.0), (W / 2.0, Hh / 2.0)


def _ref_dims(ref):
    w, sw, h, sh = R.get(ref["object"], ref.get("width"), ref.get("height"))
    return w, sw, h, sh


def rectify_draw(plane, spec, rng, noise=True):
    """One draw of the plane's image->plane homography (metric when the reference size is drawn)."""
    sig = float(spec.get("px_sigma", 2.0))
    if plane.get("mode") == "vanishing":
        f, sf, (cx, cy) = _f_and_centre(spec)
        if f is None:
            raise PickError("mode 'vanishing' needs image.f_px, image.hfov_deg or image.f35")
        if noise and sf:
            f = max(rng.normal(f, sf), 0.3 * f)
        jit = (lambda L: [[(np.asarray(p) + rng.normal(0, sig, 2)).tolist() for p in ln] for ln in L]) if noise else (lambda L: L)
        Hv = G.vp_rectifier(jit(plane["horizontals"]), jit(plane["verticals"]), f, cx, cy)
        sc = plane.get("scale")
        if not sc:
            return Hv, f                               # angles only: pitch and ratios
        # one known object sets the scale of the (angle-true) rectified plane; height and width each give a factor,
        # weighted by how well the object's own size is known
        w0, sw, h0, sh = _ref_dims(sc)
        px = np.asarray(sc["px"], float)
        if noise:
            px = px + rng.normal(0, sig, px.shape)
            w0, h0 = max(rng.normal(w0, sw), 0.05), max(rng.normal(h0, sh), 0.05)
        P = G.apply_h(Hv, px)
        wr = (np.linalg.norm(P[1] - P[0]) + np.linalg.norm(P[2] - P[3])) / 2
        hr = (np.linalg.norm(P[3] - P[0]) + np.linalg.norm(P[2] - P[1])) / 2
        wgt = np.array([1 / (sw / w0) ** 2, 1 / (sh / h0) ** 2])
        k = float((wgt[0] * w0 / wr + wgt[1] * h0 / hr) / wgt.sum())
        return np.diag([k, k, 1.0]) @ Hv, f
    ref = plane["ref"]
    px = np.asarray(ref["px"], float)
    if px.shape != (4, 2):
        raise PickError("a reference object needs exactly 4 picks: bottom-left, bottom-right, top-right, top-left")
    w0, sw, h0, sh = _ref_dims(ref)
    if noise:
        px = px + rng.normal(0, sig, px.shape)
        w, h = max(rng.normal(w0, sw), 0.05), max(rng.normal(h0, sh), 0.05)
    else:
        w, h = w0, h0
    mode = plane.get("mode", "reference")
    if mode == "reference":
        return G.homography(px, G.rect_corners(w, h)), None
    if mode == "calibrated":
        f, sf, (cx, cy) = _f_and_centre(spec)
        if f is None:
            raise PickError("mode 'calibrated' needs image.f_px, image.hfov_deg or image.f35")
        if noise and sf:
            f = max(rng.normal(f, sf), 0.3 * f)
        H0 = G.homography(px, G.rect_corners(w0, h0))      # assumed aspect; corrected from the focal length
        k = G.aspect_correction(H0, f, cx, cy)
        s = h / h0 if plane.get("scale_from", "height") == "height" else w / (w0 * k)
        return np.diag([k * s, s, 1.0]) @ H0, f
    raise PickError("plane mode must be 'reference' or 'calibrated', got %r" % mode)


def _eval(m, plane, H, f_used, spec, pts):
    """Value of one measurement for one homography and one set of (possibly noisy) picks. Metres or slope."""
    kind = m["kind"]
    P = {k: G.apply_h(H, v)[0] for k, v in pts.items()}
    if kind == "height":
        return P["b"][1] - P["a"][1]
    if kind == "horizontal":
        return abs(P["b"][0] - P["a"][0])
    if kind == "distance":
        return float(np.linalg.norm(P["b"] - P["a"]))
    if kind == "pitch":
        return abs(P["high"][1] - P["low"][1]) / max(abs(P["high"][0] - P["low"][0]), 1e-9)
    if kind == "apex_fraction":
        return (P["c"][0] - P["a"][0]) / (P["b"][0] - P["a"][0])
    if kind == "scale_check":
        return float(np.linalg.norm(P["b"] - P["a"]))
    if kind == "overhang":
        f, _, (cx, cy) = _f_and_centre(spec)
        f = f_used or f
        if f is None:
            raise PickError("kind 'overhang' needs a focal length (image.f_px / hfov_deg / f35)")
        Rm, t, C = G.pose_from_plane(H, f, cx, cy)
        y_top = P["wall_top"][1]
        hit = G.ray_hit_y(Rm, C, f, cx, cy, pts["fascia"][0], y_top - m.get("fascia_drop_m", 0.0))
        return float(hit[2]) if hit is not None else float("nan")
    raise PickError("unknown measurement kind %r" % kind)


PICK_KEYS = {"height": ("a", "b"), "horizontal": ("a", "b"), "distance": ("a", "b"), "pitch": ("low", "high"),
             "apex_fraction": ("a", "b", "c"), "scale_check": ("a", "b"), "overhang": ("fascia", "wall_top")}


def _pts(m):
    keys = PICK_KEYS[m["kind"]]
    if m["kind"] == "overhang":
        src = {"fascia": m["fascia_px"], "wall_top": m["wall_top_px"]}
    else:
        src = {k: m[k] for k in keys}
    return {k: np.asarray(v, float).reshape(1, 2) for k, v in src.items()}


def _unit(m, v):
    if m["kind"] in ("height", "horizontal", "distance", "overhang", "scale_check"):
        return v / FT, "ft"
    if m["kind"] == "pitch":
        return v * 12.0, "in12"
    return v, "fraction"


def unfilled(node, path=""):
    """Paths of every null in a picks file: a template still has the pixels to fill."""
    if node is None:
        return [path]
    if isinstance(node, dict):
        return [p for k, v in node.items() if not k.startswith("_") for p in unfilled(v, "%s/%s" % (path, k))]
    if isinstance(node, list):
        return [p for i, v in enumerate(node) for p in unfilled(v, "%s[%d]" % (path, i))]
    return []


def measure_all(spec, n=N_MC, seed=0):
    """Run every measurement in a picks dict. Returns a list of result dicts (value, sigma, unit, assumptions)."""
    holes = [h for h in unfilled({k: v for k, v in spec.items() if k not in ("image",)})]
    if holes:
        raise PickError("picks not filled in yet: %s%s" % (", ".join(holes[:6]), " ..." if len(holes) > 6 else ""))
    out = []
    sig = float(spec.get("px_sigma", 2.0))
    planes = spec["planes"]
    for m in spec["measure"]:
        plane = planes[m["plane"]]
        if m["kind"] not in PICK_KEYS:
            raise PickError("unknown measurement kind %r" % m["kind"])
        base = _pts(m)
        rng = np.random.default_rng(seed)
        H0, f0 = rectify_draw(plane, spec, rng, noise=False)
        v0 = _eval(m, plane, H0, f0, spec, base)
        vals = []
        for _ in range(n):
            H, f = rectify_draw(plane, spec, rng, noise=True)
            noisy = {k: v + rng.normal(0, sig, v.shape) for k, v in base.items()}
            vals.append(_eval(m, plane, H, f, spec, noisy))
        vals = np.asarray(vals, float)
        vals = vals[np.isfinite(vals)]
        v, mc_sigma = v0, float(np.std(vals)) if len(vals) > 3 else float("nan")
        note = []
        if len(vals) > 3 and m["kind"] != "overhang":
            mad_s = 1.4826 * float(np.median(np.abs(vals - np.median(vals))))
            if mc_sigma > 2.0 * mad_s > 0:
                note.append("heavy-tailed: rms spread %.2f x robust spread; the reference is small for what is measured" % (mc_sigma / mad_s))
        if m["kind"] == "overhang" and len(vals) > 3:
            # the ray to the fascia is nearly level, so a few draws put the intersection far away: use the
            # robust spread (1.4826 x MAD) and say so
            mad = 1.4826 * float(np.median(np.abs(vals - np.median(vals))))
            if mc_sigma > 1.5 * mad:
                note.append("heavy-tailed (ray to the fascia is nearly level): sigma is 1.4826 x MAD, rms spread was %.2f ft" % (mc_sigma / FT))
                mc_sigma = mad
        off = float(m.get("offplane_m", 0.0))
        offs = float(m.get("offplane_sigma_m", 0.5 * off if off else 0.0))
        model_sigma = 0.0
        if off and m["kind"] in ("horizontal", "distance", "height"):
            # a feature standing proud of the plane (fascia, barge board) is magnified by Z/(Z-d); correct and
            # keep the uncertainty of d, with the camera distance Z from the pose when a focal length exists
            Z = float(m.get("camera_distance_m", 15.0))
            Zs = float(m.get("camera_distance_sigma_m", 5.0))
            v = v0 * (Z - off) / Z
            model_sigma = abs(v0) * math.hypot(offs / Z, off * Zs / Z ** 2)
            note.append("standing %.2f m proud of the plane: scaled by (Z-d)/Z with Z=%.0f m" % (off, Z))
        if m["kind"] == "pitch":
            off = float(m.get("offplane_m", 0.3))
            Z = float(m.get("camera_distance_m", 15.0))
            # a line in a parallel plane keeps its slope; the residual is the change of viewing angle across
            # the run, a second-order term (taken as off/Z of the value)
            model_sigma = abs(v0) * off / Z
            note.append("barge board %.2f m proud of the wall: slope kept, +%.1f%% model term" % (off, 100 * off / Z))
        val, unit = _unit(m, v)
        s_val, _ = _unit(m, mc_sigma)
        s_mod, _ = _unit(m, model_sigma)
        if m.get("offset_ft"):
            # e.g. a pick on the lower edge of the fascia board, a reading wanted at the drip edge one board higher
            add, add_s = m["offset_ft"]
            val += add
            s_mod = math.hypot(s_mod, add_s)
            note.append("+%.2f ft (+-%.2f) to turn the picked line into the line the target means" % (add, add_s))
        total = math.hypot(s_val, s_mod)
        if plane.get("mode") == "vanishing":
            if plane.get("scale"):
                ref = {"object": plane["scale"]["object"]}
                w0, sw, h0, sh = _ref_dims(plane["scale"])
            else:
                if m["kind"] not in ("pitch", "apex_fraction"):
                    raise PickError("a vanishing-point plane without a 'scale' object has no scale: only pitch and apex_fraction can be measured on it")
                ref, w0, sw, h0, sh = {"object": "none (vanishing points, no size assumed)"}, 0.0, 0.0, 0.0, 0.0
        else:
            ref = plane["ref"]
            w0, sw, h0, sh = _ref_dims(ref)
        expect = None
        if m["kind"] == "scale_check":
            e = m["expect"]
            if "object" in e:
                ew, esw, eh, esh = R.get(e["object"])
                expect = [(ew if e.get("dim", "width") == "width" else eh) / FT,
                          (esw if e.get("dim", "width") == "width" else esh) / FT]
            else:
                expect = [float(e["nominal_ft"]), float(e["sigma_ft"])]
        out.append({
            "expect_ft": expect,
            "name": m["name"], "target": m.get("target"), "kind": m["kind"], "plane": m["plane"], "unit": unit,
            "value": float(val), "sigma": float(total), "sigma_mc": float(s_val), "sigma_model": float(s_mod),
            "mc_mean": float(_unit(m, float(np.mean(vals)))[0]) if len(vals) else None, "n_mc": int(len(vals)),
            "method": "%s rectification of plane '%s' from %s" % (plane.get("mode", "reference"), m["plane"], ref["object"]),
            "assumed": {"object": ref["object"], "width_ft": [w0 / FT, sw / FT], "height_ft": [h0 / FT, sh / FT],
                        "px_sigma": sig, "f_px": (f0 or _f_and_centre(spec)[0])},
            "notes": note, "photo_id": spec.get("photo_id"), "date": spec.get("date")})
    return out


def scale_check_flags(results, z=R.SCALE_CHECK_Z):
    """scale_check rows: the measured size of a known object against its nominal (ft)."""
    flags = []
    for r in results:
        if r["kind"] != "scale_check":
            continue
        exp = r.get("expect_ft")
        if not exp:
            continue
        dz = (r["value"] - exp[0]) / math.hypot(r["sigma"], exp[1])
        flags.append({"name": r["name"], "measured_ft": r["value"], "expected_ft": exp[0], "z": dz,
                      "ok": abs(dz) <= z})
    return flags


MAX_REL_SIGMA = 0.5          # a length with a sigma over half its value is not an observation
MAX_PITCH_SIGMA_IN12 = 1.0   # a pitch worse than +-1 in 12 says nothing the desk estimate does not


def usable(r):
    """May this row go into the observation file? A value with a huge sigma would only dilute the fit's report."""
    if r["kind"] in ("scale_check",):
        return False
    if r["kind"] == "pitch":
        return r["sigma"] <= MAX_PITCH_SIGMA_IN12
    if r["kind"] == "apex_fraction":
        return r["sigma"] <= 0.15
    return abs(r["value"]) > 0 and r["sigma"] <= MAX_REL_SIGMA * abs(r["value"])
