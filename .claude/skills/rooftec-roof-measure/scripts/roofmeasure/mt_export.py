"""roof.json, report and aerial overlay for the Missoula desk estimate.

Same file format as the Sioux Falls tier (`format: rooftec-roof`, version 1, source and confidence on every
plane and edge). Added on top, all optional for readers that only know tier A:
  measurement   the tier ("desk-estimate" or "field-confirmed"), its label, and whether the order list is unlocked;
  fieldConfirm  the short form the studio shows: which faces need a pitch-gauge reading and which two edges to tape;
  aerial        the cropped city aerial and how it maps onto the local frame, for the studio's overlay;
  origin        EPSG 6514 here instead of 32164, and `frame` says x is true east and y true north.
"""
import datetime
import io
import math

import numpy as np

from . import __version__
from .export import EDGE_LABEL, _compass, _prov, _r, area_range
from .units import FT2_PER_SQUARE, m2_to_ft2, m_to_ft, pitch_label

TIER_LABEL = "Desk estimate from a 2019 survey: area within about 5 to 10%, pitch within about one step in twelve"
FIELD_LABEL = "Field-confirmed: pitch gauge readings and two tape lengths entered on site"
LIDAR_CAPTURED = "2019-05"
AERIAL_CAPTURED = "2026"
OUTLINE_TOLERANCE_M = 0.30      # the state footprint is good to 0.49 m (RMSE, absolute); its shape is better than that
PITCH_TOLERANCE_MIN_DEG = 1.0
MAIN_FACE_SHARE = 0.08          # a plane with at least this share of the sloped area is a "main" face for the field form
MAIN_FACE_MIN_M2 = 8.0
RATINGS = (("good", 20, 0.8), ("fair", 10, 2.0))     # (name, min cells, max pitch standard error in degrees)


def pitch_rating(cells, se_deg):
    for name, c, s in RATINGS:
        if cells >= c and (se_deg == se_deg) and se_deg <= s:
            return name
    return "poor"


def nearest_step(pitch_deg):
    p = 12 * math.tan(math.radians(pitch_deg))
    return int(round(p)), p - round(p)


def area_range_desk(model, fits):
    """Likely range of the sloped area: the outline (0.30 m on every open edge) and each plane's pitch (its fit error,
    at least 1 degree). Same arithmetic as tier A, different tolerances; see references/missoula.md."""
    plan, sloped = model.plan_area, model.sloped_area
    if plan <= 0 or sloped <= 0:
        return None
    open_m = sum(math.hypot(e["b"][0] - e["a"][0], e["b"][1] - e["a"][1]) for e in model.edges if e["type"] in ("eave", "rake", "top"))
    outline_pct = 100.0 * open_m * OUTLINE_TOLERANCE_M / plan
    pitch_pct = 0.0
    for P, f in zip(model.planes, fits):
        tol = max(PITCH_TOLERANCE_MIN_DEG, 2.0 * (f["pitchSeDeg"] if f["pitchSeDeg"] == f["pitchSeDeg"] else 0.0))
        pitch_pct += P["areaM2"] * math.tan(math.radians(P["pitchDeg"])) * math.radians(tol)
    pitch_pct = 100.0 * pitch_pct / sloped
    pct = math.hypot(outline_pct, pitch_pct)
    ft2 = m2_to_ft2(sloped)
    ar = area_range(model)          # reuse the overhang strip
    return {"plusMinusPct": _r(pct, 1), "plusMinusFt2": _r(ft2 * pct / 100, 0),
            "lowFt2": _r(ft2 * (1 - pct / 100), 0), "highFt2": _r(ft2 * (1 + pct / 100), 0),
            "outlinePct": _r(outline_pct, 1), "pitchPct": _r(pitch_pct, 1),
            "outlineToleranceM": OUTLINE_TOLERANCE_M, "openEdgePlanM": _r(open_m, 1),
            "underOverhang": ar["underOverhang"] if ar else None,
            "note": "likely range from the state footprint (known to about 1 ft) and each plane's pitch fit; not a guarantee, and it "
                    "does not cover a roof changed since 2019, a roof part the raster misses, or the strip in underOverhang"}


def field_confirm_spec(model, fits):
    """The short form for the studio: a pitch-gauge reading for every main face and two tape lengths."""
    sloped = model.sloped_area
    faces = []
    for P, f in zip(model.planes, fits):
        if P["areaM2"] >= max(MAIN_FACE_MIN_M2, MAIN_FACE_SHARE * sloped):
            az = P["azimuthGridDeg"]     # the model frame is true north already, so this is a true azimuth
            faces.append({"planeId": P["id"], "label": ("%s face" % _compass(az).split(" ")[0]) if az is not None else "Flat face",
                          "azimuthDeg": None if az is None else _r(az, 1),
                          "areaFt2": _r(m2_to_ft2(P["areaM2"]), 0), "rasterPitchIn12": _r(P["pitchIn12"], 2)})
    # two tapes, both along a wall from the ground: the longest eave, then the longest eave or rake that runs at least
    # 45 degrees away from it (so the two lengths fix the outline in both directions)
    open_edges = [e for e in model.edges if e["type"] in ("eave", "rake")]
    tapes = []
    if open_edges:
        def vec(e):
            return np.array([e["b"][0] - e["a"][0], e["b"][1] - e["a"][1]])
        eaves = [e for e in model.edges if e["type"] == "eave"] or open_edges
        a = max(eaves, key=lambda e: np.hypot(*vec(e)))
        ua = vec(a) / max(np.hypot(*vec(a)), 1e-9)
        cands = []
        for e in open_edges:
            v = vec(e)
            L = float(np.hypot(*v))
            if L < 1.5:
                continue
            c = abs(float(v @ ua)) / L
            if c <= math.cos(math.radians(45.0)):
                cands.append((L, e))
        b = max(cands, key=lambda t: t[0])[1] if cands else None
        for e in (a, b):
            if e is not None:
                tapes.append({"edgeId": e["id"], "type": e["type"], "modelLengthM": _r(e["lengthM"], 3),
                              "modelLengthFt": _r(m_to_ft(e["lengthM"]), 2), "a": [_r(c) for c in e["a"]], "b": [_r(c) for c in e["b"]]})
    return {"required": True, "faces": faces, "tapes": tapes,
            "text": "Pitch-gauge reading on every main face and two tape lengths unlock the order list."}


def build_roof_json(model, ctx, fits, flags, site_check=None, record=None):
    """ctx: dict(frame, footprint (state record), origin_grid (x, y), ground_m (NAVD88 m), address, aerial (dict or None),
    outlineSource ('state-footprint' or 'trace'))."""
    fr = ctx["frame"]
    fp = ctx.get("footprint") or {}
    ox, oy = ctx["origin_grid"]
    blocked = any(f.get("severity") == "site-check" for f in flags)

    def prov(source, note=None, tier="M1", captured=LIDAR_CAPTURED):
        return _prov(source, tier, captured, note, "estimate")
    planes = []
    for P, f in zip(model.planes, fits):
        step, off = nearest_step(P["pitchDeg"])
        rating = pitch_rating(f["cells"], f["pitchSeDeg"])
        note = "pitch fitted to %d cells of the 3-ft surface raster (rms %.2f m, standard error %s deg)" % (
            f["cells"], f["rmsM"], "n/a" if f["pitchSeDeg"] != f["pitchSeDeg"] else "%.2f" % f["pitchSeDeg"])
        if f.get("tied"):
            note += "; tied to the opposite face (same pitch)"
        rec = {
            "id": P["id"],
            "polygon": [[_r(c) for c in p] for p in P["polygon"]],
            "holes": [[[_r(c) for c in p] for p in h] for h in P["holes"]],
            "pitchDeg": _r(P["pitchDeg"], 2), "pitchIn12": _r(P["pitchIn12"], 2),
            "azimuthDeg": None if P["azimuthGridDeg"] is None else _r(P["azimuthGridDeg"] % 360, 1),
            "planAreaM2": _r(P["planAreaM2"], 2), "areaM2": _r(P["areaM2"], 2), "areaFt2": _r(m2_to_ft2(P["areaM2"]), 1),
            "planarityM": _r(P["planarityM"]), "faceCount": P["faceCount"],
            "pitchFit": {"cells": f["cells"], "rmsM": _r(f["rmsM"], 3), "pitchSeDeg": None if f["pitchSeDeg"] != f["pitchSeDeg"] else _r(f["pitchSeDeg"], 2),
                         "rating": rating, "nearestStepIn12": step, "offsetFromStepIn12": _r(off, 2), "tied": bool(f.get("tied"))},
            "provenance": prov("montana-lidar-dsm-3ft", note),
        }
        planes.append(rec)
    edges = [{"id": e["id"], "type": e["type"], "a": [_r(c) for c in e["a"]], "b": [_r(c) for c in e["b"]],
              "lengthM": _r(e["lengthM"]), "lengthFt": _r(m_to_ft(e["lengthM"]), 2), "planes": e["planes"],
              "provenance": prov("dsm-plane-intersection" if e["type"] in ("ridge", "hip", "valley") else "state-footprint-outline",
                                 "line where two fitted planes meet" if e["type"] in ("ridge", "hip", "valley") else
                                 "outline from the %s" % ("traced aerial outline" if ctx.get("outlineSource") == "trace" else "state lidar footprint")),
              **({"lowSide": True} if e.get("lowSide") else {})} for e in model.edges]
    tot = model.totals()
    sloped = model.sloped_area
    order = sorted(model.planes, key=lambda p: p["pitchDeg"])
    acc, pred = 0.0, None
    for p in order:
        acc += p["areaM2"]
        if acc >= sloped / 2:
            pred = p["pitchDeg"]
            break
    ar = area_range_desk(model, fits)
    rec_res = ((record or {}).get("Residentials") or [{}])[0]
    doc = {
        "format": "rooftec-roof", "version": 1,
        "generator": "rooftec-roof-measure %s (missoula desk estimate)" % __version__,
        "createdOn": datetime.date.today().isoformat(),
        "address": ctx.get("address"), "footprintId": fp.get("id"), "solidId": None,
        "profile": "missoula-desk",
        "measurement": {"tier": "desk-estimate", "label": TIER_LABEL, "unlocksOrderList": False,
                        "sources": {"surface": "Montana State Library lidar DSM 2019 (3-ft)", "aerial": "City of Missoula 2026",
                                    "footprint": "Montana DNRC / State Library lidar building footprint (2019)"}},
        "units": {"length": "m", "area": "m2", "angle": "deg",
                  "axes": "x true east, y true north, z up; z = 0 at the lidar ground under the building",
                  "note": "feet and squares are repeated in summary and in edges for reports"},
        "origin": {"epsg": 6514, "eastingM": _r(ox, 3), "northingM": _r(oy, 3), "elevationM": _r(ctx["ground_m"], 3),
                   "lat": _r(fr.lat0, 7), "lon": _r(fr.lon0, 7), "gridConvergenceDeg": _r(fr.conv, 3),
                   "frame": "local x true east, y true north (state-plane axes rotated by the grid convergence)",
                   "verticalDatum": "NAVD88"},
        "building": {"stories": rec_res.get("StoryHeight"), "yearBuilt": None if not rec_res.get("YearBuilt") else int(rec_res["YearBuilt"]),
                     "groundElevationM": _r(ctx["ground_m"], 2), "footprintAreaFt2": _r(fp.get("areaFt2"), 1),
                     "footprintAvgHeightFt": _r(fp.get("avgHeightFt"), 1),
                     "permits": [{"type": p.get("Type"), "issued": str(p.get("IssueDate") or "")[:10], "status": p.get("Status")}
                                 for p in (record or {}).get("Permits", [])]},
        "summary": {
            "tier": "desk-estimate", "tierLabel": TIER_LABEL,
            "confidence": "estimate",
            "siteCheckRequired": blocked, "siteCheck": site_check,
            "planeCount": len(planes),
            "planAreaM2": _r(model.plan_area, 2), "planAreaFt2": _r(m2_to_ft2(model.plan_area), 1),
            "slopedAreaM2": _r(sloped, 2), "slopedAreaFt2": _r(m2_to_ft2(sloped), 1),
            "squares": _r(m2_to_ft2(sloped) / FT2_PER_SQUARE, 2),
            "areaRange": ar,
            "predominantPitchDeg": _r(pred, 2), "predominantPitchIn12": _r(12 * math.tan(math.radians(pred or 0)), 2),
            "edgeTotals": {t: {"lengthM": _r(v["lengthM"]), "lengthFt": _r(m_to_ft(v["lengthM"]), 1), "count": v["count"]}
                           for t, v in tot.items()},
            "provenance": prov("montana-lidar-dsm-3ft", "waste factor not included; desk estimate"),
        },
        "planes": planes, "edges": edges,
        "fieldConfirm": field_confirm_spec(model, fits),
        "assumptions": {"overhangM": {"value": 0.3048, "provenance": _prov(
            "default", "-", None, "wall line is not in the data; typed default 12 in. Only used for summary.areaRange.underOverhang", "assumed")}},
        "checks": ctx.get("checks", {}),
        "flags": flags,
        "attribution": [ctx["attribution"]],
        "license": {"aerial": "City of Missoula, public imagery; not a survey", "surface": "Montana State Library, public",
                    "footprint": "Montana DNRC / State Library, public"},
    }
    if ctx.get("aerial"):
        doc["aerial"] = ctx["aerial"]
    return doc


# --------------------------------------------------------------------------- overlay and report

def overlay_png(img, georef, frame, model_polys, edges=None, ring_local=None, scale_px=None):
    """Draw the fitted faces on the aerial. `img` is a PIL image from `mt_sources.aerial`; faces are local-metre polygons."""
    from PIL import ImageDraw
    img = img.convert("RGB").copy()
    dr = ImageDraw.Draw(img, "RGBA")

    def px(x, y):
        mx, my = frame.to_merc(x, y)
        return ((float(mx) - georef["ox"]) / georef["res"], (georef["oy"] - float(my)) / georef["res"])
    cols = [(230, 60, 60), (60, 200, 90), (60, 140, 240), (240, 210, 40), (200, 80, 220), (60, 210, 210), (250, 140, 40)]
    for pid, poly in model_polys:
        pts = [px(x, y) for x, y in poly]
        c = cols[pid % len(cols)]
        dr.polygon(pts, fill=c + (60,), outline=c + (255,))
    ecol = {"ridge": (255, 255, 255), "hip": (255, 255, 120), "valley": (120, 200, 255), "eave": (255, 120, 60), "rake": (255, 60, 200)}
    for e in edges or []:
        c = ecol.get(e["type"])
        if c:
            dr.line([px(e["a"][0], e["a"][1]), px(e["b"][0], e["b"][1])], fill=c + (255,), width=2)
    if ring_local is not None:
        dr.line([px(x, y) for x, y in ring_local], fill=(0, 255, 255, 255), width=1)
    return img


def crop_aerial(img, georef, frame, center_local, half_m):
    """Crop the aerial to +-half_m ground metres around a local point. Returns (jpeg bytes, info dict) where info maps the
    picture onto the local frame: local x = x0 + col * mPerPx, local y = y0 - row * mPerPx."""
    from PIL import Image
    mPerPx = georef["res"] / frame.merc_k
    mx, my = frame.to_merc(center_local[0], center_local[1])
    cx, cy = (float(mx) - georef["ox"]) / georef["res"], (georef["oy"] - float(my)) / georef["res"]
    h = half_m / mPerPx
    box = (int(round(cx - h)), int(round(cy - h)), int(round(cx + h)), int(round(cy + h)))
    out = img.crop(box)
    buf = io.BytesIO()
    out.convert("RGB").save(buf, "JPEG", quality=82, optimize=True)
    # local coordinates of the crop's top-left corner
    x0, y0 = frame.from_merc(georef["ox"] + box[0] * georef["res"], georef["oy"] - box[1] * georef["res"])
    return buf.getvalue(), {"widthPx": out.size[0], "heightPx": out.size[1], "mPerPx": _r(mPerPx, 5),
                            "x0": _r(float(x0), 3), "y0": _r(float(y0), 3), "capturedOn": AERIAL_CAPTURED,
                            "note": "north-up city aerial, local x = x0 + col * mPerPx, local y = y0 - row * mPerPx; "
                                    "roof edges lean away from the camera nadir, so outlines can sit up to about 1 m off the aerial edge"}


def takeoff_markdown(doc):
    s = doc["summary"]
    ms = doc["measurement"]
    L = []
    title = doc.get("address") or "footprint %s" % doc.get("footprintId")
    L.append("# Roof takeoff (desk estimate): %s" % title)
    L.append("")
    status = "SITE CHECK REQUIRED" if s.get("siteCheckRequired") else "DESK ESTIMATE"
    L.append("**Status: %s.** %s" % (status, s.get("siteCheck") or ""))
    L.append("")
    L.append("> %s" % ms["label"])
    L.append("> No order list from this tier. Fill in the field-confirm form (a pitch-gauge reading for each main face and two tape lengths) to unlock it.")
    L.append("")
    L.append("| Measure | Value |")
    L.append("|---|---|")
    L.append("| Sloped roof area | %s sq ft = **%.1f squares** (no waste added) |" % ("{:,.0f}".format(s["slopedAreaFt2"]), s["squares"]))
    ar = s.get("areaRange")
    if ar:
        L.append("| Likely range of the sloped area | %s to %s sq ft (plus or minus %.1f%%: outline %.1f%%, pitch %.1f%%) |"
                 % ("{:,.0f}".format(ar["lowFt2"]), "{:,.0f}".format(ar["highFt2"]), ar["plusMinusPct"], ar["outlinePct"], ar["pitchPct"]))
        uo = ar.get("underOverhang") or {}
        if (uo.get("areaFt2") or 0) >= 5:
            L.append("| Not counted: roof hidden under an upper roof's overhang | up to about %s sq ft more (%.1f%%), if the overhang "
                     "along the %.0f ft of roof-to-wall joints is %.0f in (assumed) |"
                     % ("{:,.0f}".format(uo["areaFt2"]), uo["pct"], uo["jointFt"], uo["assumedOverhangIn"]))
    L.append("| Plan (flat) area | %s sq ft |" % "{:,.0f}".format(s["planAreaFt2"]))
    L.append("| Predominant pitch | **%s** (%.1f deg) |" % (pitch_label(s["predominantPitchDeg"]), s["predominantPitchDeg"]))
    L.append("| Roof planes | %d |" % s["planeCount"])
    b = doc.get("building") or {}
    L.append("| Year built (county record) | %s |" % (b.get("yearBuilt") or "not in the record"))
    L.append("| State lidar footprint | %s, %s sq ft, mean height %s ft |" % (doc.get("footprintId"), "{:,.0f}".format(b.get("footprintAreaFt2") or 0), b.get("footprintAvgHeightFt")))
    L.append("")
    L.append("## Lines")
    L.append("")
    L.append("| Line | Feet | Pieces |")
    L.append("|---|---|---|")
    for t, v in s["edgeTotals"].items():
        if v["count"]:
            L.append("| %s | %.0f | %d |" % (EDGE_LABEL[t], v["lengthFt"], v["count"]))
    L.append("")
    L.append("## Planes")
    L.append("")
    L.append("| # | Pitch | Nearest step | Faces (compass) | Sloped sq ft | Fit (cells, std error, rating) |")
    L.append("|---|---|---|---|---|---|")
    for p in doc["planes"]:
        f = p["pitchFit"]
        L.append("| %d | %s (%.1f deg) | %d/12 (%+.2f) | %s | %.0f | %d cells, %s deg, %s%s |" % (
            p["id"], pitch_label(p["pitchDeg"]), p["pitchDeg"], f["nearestStepIn12"], f["offsetFromStepIn12"], _compass(p["azimuthDeg"]),
            p["areaFt2"], f["cells"], "n/a" if f["pitchSeDeg"] is None else "%.2f" % f["pitchSeDeg"], f["rating"], ", tied" if f["tied"] else ""))
    L.append("")
    L.append("## Field confirm")
    L.append("")
    fc = doc["fieldConfirm"]
    L.append("Pitch gauge on: " + ", ".join("%s (plane %d, raster %s)" % (f["label"], f["planeId"], pitch_label(math.degrees(math.atan(f["rasterPitchIn12"] / 12.0)))) for f in fc["faces"]) + ".")
    for i, t in enumerate(fc["tapes"], 1):
        L.append("Tape %d: the %s from %s to %s, modelled at %.1f ft." % (i, t["type"], tuple(t["a"][:2]), tuple(t["b"][:2]), t["modelLengthFt"]))
    L.append("")
    L.append("## Flags")
    L.append("")
    if doc["flags"]:
        for f in doc["flags"]:
            L.append("- **%s** (%s): %s" % (f["code"], f["severity"], f["message"]))
    else:
        L.append("- None.")
    L.append("")
    L.append("## How to read this")
    L.append("")
    L.append("- Every number is an **estimate** from the 2019 survey. Do not put it on a customer document or price a job from it.")
    L.append("- The outline is the state footprint, drawn from the spring 2019 lidar. Its corners can be 3 to 5 ft off (on the office it is turned about 6 degrees from the roof's own axes) and a roof under trees can be missing from it; the overlay shows how it sits on the 2026 aerial. The surface raster has 3-ft cells, so a face narrower than about 9 ft cannot be fitted and is merged into its neighbour.")
    L.append("- Pitch is fitted per plane; opposite faces of one gable are tied to the same pitch. \"Nearest step\" shows the whole-number pitch a roofer would likely call it; confirm with a gauge.")
    L.append("- The model does not show chimneys, pipe boots, skylights or small dormers, or anything built after the 2019 flight.")
    L.append("")
    L.append("_%s_" % doc["attribution"][0])
    L.append("")
    return "\n".join(L)
