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
from .units import FT2_PER_SQUARE, pitch_label
from .mt_units import m2_to_ft2, m_to_ft

TIER_LABEL = "Desk estimate from a 2019 survey: area within about 5 to 10%, pitch within about one step in twelve"
FIELD_LABEL = "Field-confirmed: pitch gauge readings and two tape lengths entered on site"
LIDAR_CAPTURED = "2019-05"
AERIAL_CAPTURED = "2026"
OUTLINE_TOLERANCE_M = 0.30      # the state footprint is good to 0.49 m (RMSE, absolute); its shape is better than that
PITCH_TOLERANCE_MIN_DEG = 1.0
SMALL_FACE_CELLS = 30           # a face fitted to fewer cells moves with the outline and the cell choice (garage faces: 3.0 to 4.6 in 12 across variants)
SMALL_FACE_PITCH_PM_IN12 = 0.5


def pitch_tol_deg(pitch_deg, fit):
    """Half-width of the pitch range in degrees: at least 1 degree, twice the fit's standard error, and for a face fitted to fewer than 30 cells
    the equivalent of 0.5 in 12 (the accuracy and advisor reviews: the garage faces read 3.0 to 4.6 depending on the outline and the cells)."""
    if fit.get("pitchFixedIn12"):       # a pitch fixed from the sources taken together carries their spread, not the cell fit's error
        pm = fit["pitchFixedIn12"][1]
        return math.degrees(pm / 12.0 / (1.0 + math.tan(math.radians(pitch_deg)) ** 2))
    se = fit["pitchSeDeg"]
    tol = max(PITCH_TOLERANCE_MIN_DEG, 2.0 * (se if se == se else 0.0))
    if fit.get("cells", 0) < SMALL_FACE_CELLS:
        t = math.tan(math.radians(pitch_deg))
        tol = max(tol, math.degrees(SMALL_FACE_PITCH_PM_IN12 / 12.0 / (1.0 + t * t)))
    return tol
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


def area_range_desk(model, fits, non_roof_pct=0.0):
    """Likely range of the sloped area: the outline (0.30 m on every open edge) and each plane's pitch (its fit error,
    at least 1 degree). Same arithmetic as tier A, different tolerances; see references/missoula.md.
    The range stays symmetric (the coordinator withdrew the lopsided range: the footprint errs both ways, a deck in and a tree-hidden end
    out). `non_roof_pct`, the share of the outline's whole cells well under the eave, is reported (`nonRoofPct`) and flagged, not used to
    move the range."""
    plan, sloped = model.plan_area, model.sloped_area
    if plan <= 0 or sloped <= 0:
        return None
    open_m = sum(math.hypot(e["b"][0] - e["a"][0], e["b"][1] - e["a"][1]) for e in model.edges if e["type"] in ("eave", "rake", "top"))
    outline_pct = 100.0 * open_m * OUTLINE_TOLERANCE_M / plan
    pitch_pct = 0.0
    for P, f in zip(model.planes, fits):
        tol = pitch_tol_deg(P["pitchDeg"], f)
        pitch_pct += P["areaM2"] * math.tan(math.radians(P["pitchDeg"])) * math.radians(tol)
    pitch_pct = 100.0 * pitch_pct / sloped
    pct = math.hypot(outline_pct, pitch_pct)
    low_pct = pct
    ft2 = m2_to_ft2(sloped)
    ar = area_range(model)          # reuse the overhang strip
    half = max(low_pct, pct)       # the printed plus-minus is the larger side; lowPct and highPct are the two sides
    return {"plusMinusPct": _r(half, 1), "plusMinusFt2": _r(ft2 * half / 100, 0), "lowPct": _r(low_pct, 1), "highPct": _r(pct, 1),
            "lowFt2": _r(ft2 * (1 - low_pct / 100), 0), "highFt2": _r(ft2 * (1 + pct / 100), 0),
            "outlinePct": _r(outline_pct, 1), "pitchPct": _r(pitch_pct, 1), "nonRoofPct": _r(max(non_roof_pct, 0.0), 1),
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
                tapes.append({"edgeId": e["id"], "type": e["type"], "kind": "full run, corner to corner on the outline", "modelLengthM": _r(e["lengthM"], 3),
                              "modelLengthFt": _r(m_to_ft(e["lengthM"]), 2), "a": [_r(c) for c in e["a"]], "b": [_r(c) for c in e["b"]]})
    return {"required": True, "faces": faces, "tapes": tapes,
            "text": "Pitch-gauge reading on every main face and two tape lengths unlock the order list. The tapes run the full length of a wall from "
                    "corner to corner; they check the outline the desk estimate already measured from the aerial and the 2019 lidar.",
            "tapesAre": "check"}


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
        if f.get("pitchFixedIn12"):
            note = "pitch fixed at %.2f +- %.2f in 12 from the cell fits, the photo reading and the lines lane taken together (the cells alone give %s); Draft until a gauge reading" % (
                f["pitchFixedIn12"][0], f["pitchFixedIn12"][1], "3.4 to 4.1")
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
    ar = area_range_desk(model, fits, ctx.get("nonRoofPct", 0.0))
    if ar and ctx.get("planSpread"):
        ps = ctx["planSpread"]
        ar["planSpread"] = dict(ps, usedAs="source spread, shown beside the range; the range above already covers it (outline %.1f%% alone)" % ar["outlinePct"])
    if ar and ctx.get("lipAssumption"):
        ar["lipAssumption"] = dict(ctx["lipAssumption"], appliedToRange=False, slopedFt2IfDrip=_r(m2_to_ft2(model.sloped_area) * (1 + ctx["lipAssumption"]["pct"] / 100.0), 0))
    rec_res = ((record or {}).get("dwellings") or [{}])[0]
    owner = ctx.get("owner")
    roles = tag_owner_roles(model, owner)
    ar_ = ar
    quantities = quantity_records(model, fits, ar_, ctx)
    rules = take_off_rules(model, fits)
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
                   "frame": "local x true east, y true north, GROUND metres (state-plane axes rotated by the grid convergence and divided by the grid scale and elevation factors)",
                   "groundScale": fr.scale_info(),
                   "verticalDatum": "NAVD88"},
        "building": {"stories": rec_res.get("storyHeight"), "yearBuilt": None if not rec_res.get("yearBuilt") else int(rec_res["yearBuilt"]),
                     "yearRemodel": None if not rec_res.get("yearRemodel") else int(rec_res["yearRemodel"]),
                     "roofType": rec_res.get("roofTypeDescription"), "roofMaterial": rec_res.get("roofMaterialDescription"),
                     "livingAreaSqft": rec_res.get("sfla"), "fireplaceStacks": rec_res.get("fireplaceStacks"),
                     "additions": [{"what": a.get("firstDescription"), "areaSqft": a.get("area"), "year": a.get("year") or None} for a in (record or {}).get("additions", [])],
                     "note": "county living area excludes garages and porches; it is never the roof footprint. Unknown years are null, never 0.",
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
    for rec in doc["planes"]:
        rec["valueLabel"] = "Inferred"
        if roles.get(rec["id"]):
            rec["givenTag"] = {"role": roles[rec["id"]], "source": "owner", "note": "tagged from the owner's facts; the DSM fit alone does not say which roof is the garage"}
    for e in doc["edges"]:
        e["valueLabel"] = "Inferred"
    doc["summary"]["valueLabel"] = "Inferred"
    doc["summary"]["lowSlopeUnderlayment"] = any(r["id"] == "low-slope-underlayment" for r in rules)
    doc["valueLabels"] = VALUE_LABELS
    doc["credits"] = CREDITS
    doc["quantities"] = quantities
    doc["takeoffRules"] = rules
    doc["outline"] = ctx.get("outline")
    if ctx.get("dims"):
        doc["lidarDimensions"] = ctx["dims"]
    doc["summary"]["lowSlopeUnderlaymentUnknown"] = any(r["id"] == "low-slope-underlayment-unknown" for r in rules)
    if owner:
        doc["givenFacts"] = dict(owner, source="owner", note="owner facts override lidar and photo readings; they are inputs, not measurements")
        doc["penetrations"] = penetrations(owner, record)
        doc["photoCheck"] = owner_check(model, fits, owner, record, ctx, flags)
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
    mPerPx = georef["res"] * frame.mscale_mean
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
        L.append("| Likely range of the sloped area | %s to %s sq ft (minus %.1f%% / plus %.1f%%: outline %.1f%%, pitch %.1f%%%s) |"
                 % ("{:,.0f}".format(ar["lowFt2"]), "{:,.0f}".format(ar["highFt2"]), ar.get("lowPct", ar["plusMinusPct"]), ar.get("highPct", ar["plusMinusPct"]),
                    ar["outlinePct"], ar["pitchPct"], ", cells that are not roof %.1f%% (low side only)" % ar["nonRoofPct"] if ar.get("nonRoofPct") else ""))
        if ar.get("planSpread"):
            ps = ar["planSpread"]
            L.append("| Plan area across sources | %s to %s sq ft (about +-%.1f%% around 2,600 sq ft, before the gutter lip); one fit's own scatter (roof-history +-35 sq ft) is not used for the area range |" % (
                "{:,.0f}".format(ps["lowFt2"]), "{:,.0f}".format(ps["highFt2"]), ps["halfPct"]))
        if ar.get("lipAssumption"):
            L.append("| Flagged assumption: gutter lip against drip edge | %.1f%% (%s sq ft if every traced edge is a gutter lip and the drip edge is %.2f +- %.2f m inside it); not applied, not in the range above |" % (
                ar["lipAssumption"]["pct"], "{:,.0f}".format(s["slopedAreaFt2"] * (1 + ar["lipAssumption"]["pct"] / 100.0)), ar["lipAssumption"]["inwardM"], ar["lipAssumption"]["plusMinusM"]))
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
    L.append("| State lidar footprint | %s, %s sq ft, mean height %s ft%s |" % (doc.get("footprintId"), "{:,.0f}".format(b.get("footprintAreaFt2") or 0), b.get("footprintAvgHeightFt"),
             "; includes the attached garage (owner); the county's %s sq ft is living area only" % "{:,.0f}".format(b["livingAreaSqft"]) if doc.get("givenFacts", {}).get("garageAttached") and b.get("livingAreaSqft") else ""))
    tagged = [p_ for p_ in doc["planes"] if p_.get("givenTag")]
    if tagged:
        ga = sum(p_["areaFt2"] for p_ in tagged)
        L.append("| Attached garage roof (owner), faces %s | %s sq ft = %.1f squares of the total; house roof %s sq ft |" % (
            ", ".join(str(p_["id"] + 1) for p_ in tagged), "{:,.0f}".format(ga), ga / 100.0, "{:,.0f}".format(s["slopedAreaFt2"] - ga)))
    L.append("")
    L.append("## Lines")
    L.append("")
    L.append("| Line | Feet | Pieces |")
    L.append("|---|---|---|")
    for t, v in s["edgeTotals"].items():
        if v["count"]:
            L.append("| %s | %.0f | %d |" % (EDGE_LABEL[t], v["lengthFt"], v["count"]))
    for vc in (doc.get("givenFacts") or {}).get("valleyCrossChecks") or []:
        L.append("")
        L.append("Valley cross-check, %s: %.1f ft, %s" % (vc["source"], vc["lengthFt"], vc["text"]))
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
    L.append("## Every number, with its label and range")
    L.append("")
    L.append("Labels: " + "; ".join("**%s** = %s" % (k, v) for k, v in doc["valueLabels"].items()) + ". Only Measured values may price.")
    L.append("")
    L.append("| Quantity | Value | Label | Source and method |")
    L.append("|---|---|---|---|")
    for q in doc["quantities"]:
        pm = "" if q["plusMinus"] is None else " ± %s" % q["plusMinus"]
        L.append("| %s | %s%s %s | %s | %s; %s; %s |" % (q["label"], q["value"], pm, q["unit"], q["valueLabel"], q["source"], q["method"], q["capturedOn"]))
    L.append("")
    L.append("Ranges are the likely half-width (about two standard deviations), not a guarantee. Unknown is never zero: a value that is not known is written \"unknown\".")
    L.append("")
    ol = doc.get("outline") or {}
    if ol.get("raw"):
        r, g = ol["raw"], ol["regularised"]
        L.append("**Outline.** %s." % ol["basis"].capitalize())
        reg = ol.get("regularisation") or {}
        if reg.get("applied"):
            L.append("Squared: turned %.1f degrees onto the roof axes (%s), edges snapped, jogs under 1 m dropped. Before and after: rake %d pieces %.0f ft to %d pieces %.0f ft, eave %d pieces %.0f ft to %d pieces %.0f ft, sloped area %s to %s sq ft; corners %d to %d." % (
                reg["turnedDeg"], "roof axis %s, footprint axis %s" % (reg.get("roofAxisDeg"), reg.get("footprintAxisDeg")), r["rakePieces"], r["rakeFt"], g["rakePieces"], g["rakeFt"],
                r["eavePieces"], r["eaveFt"], g["eavePieces"], g["eaveFt"], "{:,.0f}".format(r["slopedAreaFt2"]), "{:,.0f}".format(g["slopedAreaFt2"]), r["corners"], g["corners"]))
        L.append("")
    dm = doc.get("lidarDimensions")
    if dm:
        L.append("## Lidar dimensions (from the 2019 rasters and the fitted roof, not from tapes)")
        L.append("")
        L.append("| Dimension | Value | Label | Method |")
        L.append("|---|---|---|---|")
        for r in dm["rows"]:
            L.append("| %s | %.1f ft (%.2f m) +- %.1f ft | %s | %s; %s |" % (r["label"], r["valueFt"], r["valueM"], r["plusMinusFt"], r["valueLabel"], r["method"], r["source"]))
        L.append("")
        L.append(dm["note"])
        if dm.get("missing"):
            L.append("")
            L.append("Not available: " + "; ".join(dm["missing"]) + ".")
        L.append("")
    if doc.get("takeoffRules"):
        L.append("## Takeoff rules from the pitch")
        L.append("")
        for r in doc["takeoffRules"]:
            L.append("- **%s** (%s, faces %s): %s" % (r["id"], r["valueLabel"], ", ".join(str(i + 1) for i in r.get("planes", [])), r["text"]))
        L.append("")
    if doc.get("penetrations"):
        L.append("## Roof penetrations (owner photo count, confirm on site)")
        L.append("")
        for p_ in doc["penetrations"]:
            L.append("- %s%s: %s" % (p_["item"], "" if p_["count"] is None else ", %s" % p_["count"], p_["note"]))
        L.append("")
    if doc.get("photoCheck"):
        L.append("## Owner photo check")
        L.append("")
        L.append("| Item | Owner photo | Desk estimate | Result |")
        L.append("|---|---|---|---|")
        for r in doc["photoCheck"]:
            L.append("| %s | %s | %s | **%s** |" % (r["item"], r["photo"], r["desk"], r["result"]))
        L.append("")
    L.append("## Field confirm")
    L.append("")
    fc = doc["fieldConfirm"]
    L.append("The gauge readings are what the priced list needs. The tapes are a check on the outline above (full wall runs, corner to corner); the desk dimensions stand without them.")
    L.append("Pitch gauge on: " + ", ".join("%s (plane %d, raster %s)" % (f["label"], f["planeId"], pitch_label(math.degrees(math.atan(f["rasterPitchIn12"] / 12.0)))) for f in fc["faces"]) + ".")
    for i, t in enumerate(fc["tapes"], 1):
        L.append("Tape %d (optional check): the full %s run from %s to %s, modelled at %.1f ft." % (i, t["type"], tuple(t["a"][:2]), tuple(t["b"][:2]), t["modelLengthFt"]))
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
    L.append("_%s_" % doc["credits"])
    L.append("")
    return "\n".join(L)


# --------------------------------------------------------------------------- value labels, plus-minus, provenance per quantity (owner rules)

VALUE_LABELS = {
    "Draft": "from the outline only (footprint or traced outline), nothing fitted",
    "Inferred": "fitted from public data (the desk estimate)",
    "Measured": "entered by the owner with a gauge or a tape on site, or recomputed from those entries (only Measured values may price)",
    "Illustrative": "the 3D look only, not a quantity",
}
CREDITS = ("Aerial: City of Missoula 2026. Lidar surface: Montana State Library 2019 (3-ft). Footprints: Montana State Library. "
           "Parcel and building record: Montana State Library cadastral. Not a survey.")
LINE_PM_PER_PIECE_M = 0.42      # each piece is known to 0.30 m at each end (outline tolerance): 0.30 * sqrt(2)
# End-point tolerance is the floor only. The accuracy study ran this method on a Sioux Falls roof with a known answer, over 16 raster
# placements (handoffs/reviews/measure-reviews-accuracy.md): the 90th-percentile error as a share of the true total was eave 9%, rake 19%,
# ridge 42%, valley 95% (ridge and hip trade places: the model has no hips and the method called 22 ft of ridge a hip). The shares printed are
# rounded from that and are what a desk total is good to, not what its end points say.
# The accuracy lane asked for at least a quarter on eave, rake and valley, and ridge plus hip as one number: the two trade places, so their
# sum is steadier (median error 12%, 90th percentile 30% of the true total on the Sioux Falls roof over 16 placements; the accuracy lane saw
# within 6% on medians). Printed 15%.
LINE_PM_FRAC = {"eave": 0.25, "rake": 0.25, "ridge": 0.40, "hip": 0.40, "valley": 0.60}
LINE_PM_RIDGEHIP = 0.15
LINE_DRAFT = ("ridge", "hip", "valley")
STEEP_IN12 = 7.0
LOW_SLOPE_IN12 = 4.0
MIN_SHINGLE_IN12 = 2.0


def pitch_pm_in12(P, fit):
    """Half-width of the pitch range in inches per 12: max(1 degree, twice the fit's standard error), turned into rise per 12."""
    tol = pitch_tol_deg(P["pitchDeg"], fit)
    return 12.0 * (1.0 + math.tan(math.radians(P["pitchDeg"])) ** 2) * math.radians(tol)


def quantity_records(model, fits, ar, ctx):
    """Every number the studio or a report shows, with its label, range, source, method, units, date and version."""
    ver = "rooftec-roof-measure %s" % __version__
    today = datetime.date.today().isoformat()

    def q(qid, label, value, unit, pm, vlabel="Inferred", source="montana-lidar-dsm-3ft + state-footprint", method="plane fit and plane intersections",
          date="2019-05 (lidar), 2026 (aerial)", extra=None):
        r = {"id": qid, "label": label, "value": _r(value, 2), "unit": unit, "plusMinus": _r(pm, 2),
             "sigma": _r(pm / 2.0, 2) if pm is not None else None, "valueLabel": vlabel, "source": source, "method": method,
             "capturedOn": date, "version": ver, "computedOn": today, "override": None}
        if extra:
            r.update(extra)
        return r
    sloped = model.sloped_area
    out = [q("slopedArea", "Roof area", m2_to_ft2(sloped) / 100.0, "squares", ar["plusMinusFt2"] / 100.0 if ar else None,
             extra={"note": "outline basis: the lidar footprint is the roof drip edge, not the wall line, so overhang is already included; do not add it again"}),
           q("outlinePlanArea", "Outline plan area", m2_to_ft2(model.plan_area), "sq ft", m2_to_ft2(model.plan_area) * (ar["outlinePct"] / 100.0) if ar else None,
             vlabel="Draft", source="state-footprint", method="outline only, no fit", date="2019-05")]
    tot = model.totals()
    n_by = {t: v["count"] for t, v in tot.items()}
    for t, lab in (("eave", "Eaves"), ("rake", "Rakes"), ("ridge", "Ridges"), ("hip", "Hips"), ("valley", "Valleys")):
        if not n_by.get(t):
            continue
        ft = m_to_ft(tot[t]["lengthM"])
        pm = max(m_to_ft(LINE_PM_PER_PIECE_M * math.sqrt(n_by[t])), LINE_PM_FRAC[t] * ft)
        out.append(q("line-" + t, lab, ft, "ft", pm, vlabel="Draft" if t in LINE_DRAFT else "Inferred",
                     method="plane intersections; the +- is from the accuracy study, not the end points" + ("; ridge and hip can swap in a desk fit" if t in ("ridge", "hip") else ""),
                     extra={"pieces": n_by[t]}))
    rh = tot["ridge"]["lengthM"] + tot["hip"]["lengthM"]
    if rh > 0:
        out.append(q("line-ridgehip", "Ridge and hip (cap run)", m_to_ft(rh), "ft", LINE_PM_RIDGEHIP * m_to_ft(rh), vlabel="Inferred",
                     method="ridge plus hip as one number; the desk fit can call a ridge a hip, the sum is steadier",
                     extra={"pieces": n_by.get("ridge", 0) + n_by.get("hip", 0)}))
    for P, f in zip(model.planes, fits):
        fx = f.get("pitchFixedIn12")
        out.append(q("pitch-%d" % P["id"], "Pitch, face %d" % (P["id"] + 1), P["pitchIn12"], "in 12", pitch_pm_in12(P, f), vlabel="Draft" if fx else "Inferred",
                     method=("fixed from the sources taken together (cell fits, photo, lines lane); Draft until a gauge reading" if fx else "plane fit to %d raster cells" % f["cells"]),
                     extra={"planeId": P["id"], "rating": pitch_rating(f["cells"], f["pitchSeDeg"])}))
    return out


def take_off_rules(model, fits):
    """Rules that change the takeoff, from the fitted pitches. Unknown stays unknown: a range that includes 7 in 12 makes the steep tier unknown."""
    rules = []
    pms = {P["id"]: pitch_pm_in12(P, f) for P, f in zip(model.planes, fits)}
    # a pitch range that includes 4 in 12 is unknown, like 7: roofs are framed at whole steps and most roofers gauge before ordering
    lows = [P for P in model.planes if MIN_SHINGLE_IN12 <= P["pitchIn12"] + pms[P["id"]] < LOW_SLOPE_IN12]
    straddle = [P for P in model.planes if P["pitchIn12"] + pms[P["id"]] >= LOW_SLOPE_IN12 and P["pitchIn12"] - pms[P["id"]] < LOW_SLOPE_IN12 and P["pitchIn12"] >= MIN_SHINGLE_IN12]
    if straddle:
        share_u = sum(P["areaM2"] for P in straddle) / max(model.sloped_area, 1e-9)
        rules.append({"id": "low-slope-underlayment-unknown", "applies": None, "planes": [P["id"] for P in straddle], "areaShare": _r(share_u, 3),
                      "text": "The pitch range of face(s) %s includes 4 in 12: whether low-slope underlayment is needed is unknown until a gauge reading. "
                              "Under 4 in 12 it is two layers (IRC R905.1.1) or ice and water over the whole deck; at 4 in 12 or more it is one layer. "
                              "Both quantities are shown; neither is counted until gauged." % ", ".join(str(P["id"] + 1) for P in straddle),
                      "options": [{"layers": 1, "underlaymentArea": 1.0, "when": "gauge reads 4 in 12 or more"},
                                  {"layers": 2, "underlaymentArea": 2.0, "when": "gauge reads under 4 in 12", "alternative": "iceWater over the whole deck"}],
                      "valueLabel": "Draft"})
    if lows:
        share = sum(P["areaM2"] for P in lows) / max(model.sloped_area, 1e-9)
        rules.append({"id": "low-slope-underlayment", "applies": True, "planes": [P["id"] for P in lows], "areaShare": _r(share, 3),
                      "text": "Pitch under 4 in 12: low-slope underlayment. Two layers of underlayment (IRC R905.1.1), or ice and water over the whole deck, "
                              "as the shingle maker requires (IRC R905.2.2 sets 2 in 12 as the minimum for shingles). A gauge reading of 4 in 12 or more on every face removes this.",
                      "quantityEffect": {"underlaymentArea": 2.0, "alternative": "iceWater over the whole deck"}, "valueLabel": "Inferred"})
    flat = [P for P in model.planes if 0.5 < P["pitchIn12"] < MIN_SHINGLE_IN12]
    if flat:
        rules.append({"id": "below-minimum-pitch", "applies": True, "planes": [P["id"] for P in flat],
                      "text": "Pitch under 2 in 12: shingles are not allowed (IRC R905.2.2). Check the manufacturer's low-slope options.", "valueLabel": "Inferred"})
    steep_unknown = []
    for P, f in zip(model.planes, fits):
        pm = pitch_pm_in12(P, f)
        if P["pitchIn12"] - pm <= STEEP_IN12 <= P["pitchIn12"] + pm:
            steep_unknown.append(P["id"])
    if steep_unknown:
        rules.append({"id": "steep-charge-unknown", "applies": True, "planes": steep_unknown,
                      "text": "The pitch range of face(s) %s includes 7 in 12 (the steep-charge line): the steep-charge tier is unknown until gauged." % ", ".join(str(i + 1) for i in steep_unknown),
                      "valueLabel": "Inferred"})
    steep = [P["id"] for P, f in zip(model.planes, fits) if P["pitchIn12"] - pitch_pm_in12(P, f) > STEEP_IN12]
    if steep:
        rules.append({"id": "steep-charge", "applies": True, "planes": steep, "text": "Pitch over 7 in 12 on face(s) %s: steep-charge tier applies." % ", ".join(str(i + 1) for i in steep), "valueLabel": "Inferred"})
    return rules


def penetrations(owner, record):
    """Roof penetrations from the owner's photo. The DSM cannot see them: counts are the owner's, to be confirmed on site."""
    if not owner:
        return []
    note = "owner photo count, confirm on site"
    rows = []
    if owner.get("chimneys") is not None:
        on = owner.get("chimneysOnSlope")
        rows.append({"kind": "chimney", "item": "Chimney flashing kit", "count": owner["chimneys"], "defaultSizesFt": owner.get("chimneySizesFt", ["2x2", "2x3"]),
                     "valueLabel": "Inferred", "source": "owner", "note": note + ("; both on the %s slope near the ridge (owner photo of a 3D view from the back; slope only, plan positions to come from the roof-history lane)" % on if on else "")})
    if owner.get("flues") is not None:
        rows.append({"kind": "flue", "item": "Flue boot / storm collar", "count": owner["flues"], "valueLabel": "Inferred", "source": "owner", "note": note})
    if owner.get("plumbingVents") is not None:
        rows.append({"kind": "pipe", "item": "Pipe boot", "count": owner["plumbingVents"], "valueLabel": "Inferred", "source": "owner", "note": note + " (2 or 3 seen)"})
    pos = owner.get("penetrationPositions") or []
    for r_ in rows:
        mine = [dict(x, positionSigmaM={"reading": x["sdReadingM"], "commonShift": x["sdCommonLeanM"]}, valueLabel="Inferred") for x in pos if x["kind"] == r_["kind"]]
        for x in mine:
            x.pop("kind", None)
        if mine:
            r_["positions"] = mine
            r_["positionNote"] = owner.get("penetrationPositionsNote")
            r_["positionSource"] = owner.get("penetrationPositionsSource")
    stacks = None
    for d in (record or {}).get("dwellings", []):
        stacks = d.get("fireplaceStacks")
    if stacks is not None and owner.get("chimneys") is not None and stacks != owner["chimneys"]:
        rows.append({"kind": "note", "item": "County record shows %s fireplace stack(s); the owner photo shows %s chimneys (one may be unused)." % (stacks, owner["chimneys"]),
                     "count": None, "valueLabel": "Inferred", "source": "county record vs owner", "note": "not a quantity"})
    return rows


def _ridge_info(model):
    """Ridges with their azimuth (line direction, true), length and mean height above ground."""
    out = []
    for e in model.edges:
        if e["type"] != "ridge":
            continue
        dx, dy = e["b"][0] - e["a"][0], e["b"][1] - e["a"][1]
        out.append({"id": e["id"], "azDeg": math.degrees(math.atan2(dx, dy)) % 180.0, "lengthM": e["lengthM"], "zM": (e["a"][2] + e["b"][2]) / 2.0, "planes": e["planes"]})
    return sorted(out, key=lambda r: -r["lengthM"])


def tag_owner_roles(model, owner):
    """Wing (the attached garage) = the planes of the ridge that is not the main one. Tag from owner facts; nothing is guessed without them."""
    if not owner or not owner.get("garageAttached"):
        return {}
    ridges = _ridge_info(model)
    if len(ridges) < 2:
        return {}
    main = ridges[0]
    roles = {}
    for r in ridges[1:]:
        d = abs(((r["azDeg"] - main["azDeg"]) + 90.0) % 180.0 - 90.0)
        if 60.0 <= d <= 90.0:        # runs across the main ridge
            for pid in r["planes"]:
                roles[pid] = "attached garage (owner)"
    return roles


def raised_eaves(model, rise_m=0.8, min_len_m=1.5):
    """Edges typed eave whose height is more than `rise_m` above the median eave height: not a drip edge but a roof meeting something higher
    (a wall) or a valley the 3-ft cells did not resolve. Each gets `_rise`, metres above the median eave."""
    eaves = [e for e in model.edges if e["type"] == "eave" and e["lengthM"] >= min_len_m]
    if len(eaves) < 3:
        return []
    zs = sorted((e["a"][2] + e["b"][2]) / 2.0 for e in eaves)
    med = zs[len(zs) // 2]
    out = []
    for e in eaves:
        r = (e["a"][2] + e["b"][2]) / 2.0 - med
        if r > rise_m:
            e["_rise"] = r
            out.append(e)
    return out


def _edge_faces(e, model, az_true, tol=45.0):
    """True when the edge's outward side faces compass `az_true` (the side away from its planes)."""
    a, b = np.array(e["a"][:2]), np.array(e["b"][:2])
    t = b - a
    L = float(np.hypot(*t))
    if L <= 0:
        return False
    n = np.array([t[1], -t[0]]) / L
    pts = np.array([[c[0], c[1]] for pid in e["planes"] for c in model.planes[pid]["polygon"]])
    if ((pts.mean(axis=0) - (a + b) / 2) @ n) > 0:
        n = -n
    az = math.degrees(math.atan2(n[0], n[1])) % 360.0
    return abs(((az - az_true) + 180.0) % 360.0 - 180.0) <= tol


def owner_check(model, fits, owner, record, ctx, flags):
    """The 'owner photo check' table: each thing the owner sees in the street photo against what the desk estimate found."""
    if not owner:
        return []
    rows = []
    roles_ = tag_owner_roles(model, owner)

    def add(item, seen, found, result):
        rows.append({"item": item, "photo": seen, "desk": found, "result": result})
    ridges = _ridge_info(model)
    front = owner.get("frontFacesDeg")
    main = ridges[0] if ridges else None
    if main and front is not None:
        off = abs(((main["azDeg"] - (front + 90.0)) + 90.0) % 180.0 - 90.0)
        add("Main ridge parallel to the street", "long front plane, ridge parallel to the street", "main ridge runs %d degrees true, the street line is %d degrees: %.0f degrees apart" % (round(main["azDeg"]), round((front + 90) % 180), off),
            "matches" if off <= 20 else "differs")
    if len(ridges) > 1 and front is not None and main:
        w = ridges[1]
        across = abs(((w["azDeg"] - main["azDeg"]) + 90.0) % 180.0 - 90.0)
        toward = abs(((w["azDeg"] - front) + 90.0) % 180.0 - 90.0)
        add("Garage gable faces the street (owner)", "front-facing gable on the right, ridge across the main ridge", "wing ridge runs %d degrees true, %.0f degrees across the main ridge and %.0f degrees from the street-facing line" % (round(w["azDeg"]), across, toward),
            "matches" if across >= 60 and toward <= 25 else "differs")
        diff = main["zM"] - w["zM"]
        add("Garage ridge slightly lower than the house ridge (owner)", "slightly lower", "main ridge %.1f ft above ground, wing ridge %.1f ft, %.1f ft lower" % (m_to_ft(main["zM"]), m_to_ft(w["zM"]), m_to_ft(diff)),
            "matches" if 0 < diff < 1.0 else "differs")
    tot = model.totals()
    walls = tot["step_flashing"]["count"] + tot["headwall"]["count"]
    raised = raised_eaves(model)
    vpieces = [e for e in model.edges if e["type"] == "valley"]
    add("Garage ties in with valleys, no wall (owner)", "cross-gable valleys, no wall",
        "%d valley piece(s), %.1f ft in all, %d wall-flashing piece(s)%s" % (tot["valley"]["count"], m_to_ft(tot["valley"]["lengthM"]), walls, "" if not raised else "; the %s ft free edge(s) at %.1f to %.1f m above the other eaves sit where the garage face meets the house's gable-end line: a modelled roof edge, not a wall piece, so a site check decides whether wall flashing is there" % (
            ", ".join("%.0f" % m_to_ft(e["lengthM"]) for e in raised), min(e["_rise"] for e in raised), max(e["_rise"] for e in raised))),
        "matches" if len(vpieces) >= 1 and walls == 0 else "differs")
    ps = [P["pitchIn12"] for P in model.planes]
    add("Pitch looks low, 3/12 to 4/12", "about 3/12 to 4/12", "fitted %.1f to %.1f in 12 (see each face's range)" % (min(ps), max(ps)), "matches" if 2.8 <= min(ps) and max(ps) <= 4.6 else "differs")
    stories = [d.get("storyHeight") for d in (record or {}).get("dwellings", [])]
    add("Single-story ranch", "one story", "county record: %s" % (stories[0] if stories else "unknown"), "matches" if stories and str(stories[0]).startswith("1") else "cannot check")
    pen = penetrations(owner, record)
    cnt = {p["kind"]: p["count"] for p in pen if p.get("count") is not None}
    add("Penetrations: %s chimneys, %s flue, %s vents" % (owner.get("chimneys"), owner.get("flues"), owner.get("plumbingVents")), "2 brick chimneys, 1 metal flue, 2 or 3 plumbing vents",
        "the 3-ft raster cannot see them; county fireplace stacks: %s" % ((record or {}).get("dwellings") or [{}])[0].get("fireplaceStacks"), "cannot check")
    codes = {f["code"] for f in flags}
    add("Trees behind the right end and at the front left", "large conifer behind, deciduous behind, branch at front left",
        "canopy over the roof raises: %s" % (", ".join(sorted(codes & {"tree-over-roof", "outline-filled-under-trees", "weak-pitch-fit", "unfitted-cells"})) or "no tree flag"),
        "matches" if codes & {"tree-over-roof", "outline-filled-under-trees", "weak-pitch-fit", "unfitted-cells"} else "cannot check")
    # facts given on 2026-12-09 (F5 to F11); facts override lidar, but a difference is shown, never forced
    dims = {r["id"]: r for r in ((ctx.get("dims") or {}).get("rows") or [])}
    if owner.get("backWallFlat"):
        npl = [P for P in model.planes if P["azimuthGridDeg"] is not None and abs(((P["azimuthGridDeg"] - 0.0) + 180.0) % 360.0 - 180.0) <= 45.0]
        ne = [e for e in model.edges if e["type"] == "eave" and e["lengthM"] >= 1.5 and _edge_faces(e, model, 0.0)]
        nh, sh = dims.get("eave-height-north"), dims.get("eave-height-south")
        found = "%d north-facing roof face(s), %d north eave line(s)" % (len(npl), len(ne))
        if nh and sh:
            found += "; eave above grade %.1f ft north, %.1f ft south" % (nh["valueFt"], sh["valueFt"])
        res = "matches" if len(npl) == 1 and len(ne) == 1 and (not (nh and sh) or nh["valueM"] - sh["valueM"] >= 1.5) else "differs"
        add("Back (north) is one flat wall, 2 stories, walkout (owner, F5)", "one straight north eave, about 2 stories at the back and 1 at the front", found, res)
    if owner.get("deckOnBack"):
        nr = ctx.get("nonRoof") or {}
        add("Uncovered deck on the back is not roof (owner, F6)", "deck of about 320 sq ft (county record) north of the house",
            "state footprint cells outside the outline in use: %s; of those low (under the eave less 0.5 m): %s, tree height: %s. Outline in use: %s" % (
                nr.get("footprintOnlyCells", "unknown"), nr.get("footprintOnlyLow", "unknown"), nr.get("footprintOnlyTree", "unknown"), ctx.get("outlineSource")),
            "matches" if (nr.get("footprintOnlyLow") or 0) >= 5 else "cannot check")
    if owner.get("eastWallStraight") and ctx.get("eastJogM") is not None:
        n_ = ctx.get("eastMainPieces")
        add("House block's east wall runs straight, deck to garage, no jogs or bump-outs (owner, F8)", "one straight east wall on the house block",
            "%s east wall segment(s) on the house block in the outline" % n_, "matches" if n_ == 1 else "differs")
    if owner.get("garageSticksOutEast") and ctx.get("eastJogM") is not None:
        j = ctx["eastJogM"]
        add("The garage sticks out east past the house, steps behind it (owner, F13; distance not known by the owner)", "garage east wall past the house block's east wall",
            "the garage's east eave is %.1f m (%.0f ft) past the house block's east edge in the traced outline (leaf-off 2023 trace: 4.65 +- 0.3 m)" % (j, m_to_ft(j)),
            "matches" if j > 0.5 else "differs")
    if owner.get("jobSiteNotes"):
        add("Steps and a door behind the garage, A/C condenser on the east side (owner, F9, F10)", "not roof; protect the condenser at tear-off", "job-site notes only; no roof number changes", "cannot check")
    if owner.get("solarPanelsOnRoof") is False:
        add("No solar panels on the roof yet (owner, F11)", "none", "the 3-ft raster cannot see panels; the 2026-08 electrical permit is not panels on the roof (owner)", "cannot check")
    rem = [d.get("yearRemodel") for d in (record or {}).get("dwellings", [])]
    for rd in owner.get("otherReadings") or []:
        if rd.get("what") == "plan area":
            plan_ft2 = m2_to_ft2(model.plan_area)
            diff = abs(plan_ft2 - rd["valueFt2"])
            lim = 3.0 * math.hypot(0.04 * plan_ft2 / 2.0, rd["sigmaFt2"])
            add("Plan area, %s (cross-check)" % rd["source"], "%.0f +- %.0f sq ft" % (rd["valueFt2"], rd["sigmaFt2"]),
                "outline in use: %.0f sq ft plan, %.0f apart, 3 sigma is %.0f" % (plan_ft2, diff, lim), "CONFLICT" if diff > lim else "agrees")
            continue
        if rd.get("what") != "pitch":
            continue
        pl = [(P, f) for P, f in zip(model.planes, fits) if (("attached garage" in (roles_ or {}).get(P["id"], "")) == (rd.get("faces") == "garage"))]
        if not pl:
            continue
        w = sum(P["areaM2"] for P, _ in pl)
        dv = sum(P["areaM2"] * P["pitchIn12"] for P, _ in pl) / w
        ds = max(pitch_pm_in12(P, f) for P, f in pl) / 2.0
        lim = 3.0 * math.hypot(ds, rd["sigmaIn12"])
        diff = abs(dv - rd["valueIn12"])
        add("%s pitch, %s (cross-check, not a gauge)" % (rd["faces"].capitalize(), rd["source"]), "%.2f +- %.2f in 12" % (rd["valueIn12"], rd["sigmaIn12"]),
            "desk %.2f +- %.2f in 12 (1 sigma), %.2f apart, 3 sigma is %.2f" % (dv, ds, diff, lim), "CONFLICT" if diff > lim else "agrees")
    gh = owner.get("garageRidgeHistory")
    garage_ids = [pid for pid, role in (roles_ or {}).items() if "garage" in role]
    if gh and garage_ids and len(ridges) > 1:
        r1 = ridges[1]
        e1 = next(e for e in model.edges if e["id"] == r1["id"])
        south = e1["a"] if e1["a"][1] < e1["b"][1] else e1["b"]
        u = np.array([e1["b"][0] - e1["a"][0], e1["b"][1] - e1["a"][1]])
        u = u / np.hypot(*u)
        if u[1] < 0:
            u = -u                                           # points north
        n_e = np.array([u[1], -u[0]])                         # points east
        pts = np.array([[c[0], c[1]] for pid in garage_ids for c in model.planes[pid]["polygon"]])
        near = pts[(pts @ u) < (pts @ u).min() + 0.6]
        if len(near) >= 2:
            vw, ve, va = (near @ n_e).min(), (near @ n_e).max(), float(np.array(south[:2]) @ n_e)
            frac = (va - vw) / max(ve - vw, 1e-6)
            sd = 0.05
            diff = abs(frac - gh["fractionFromWestCorner"])
            add("Garage ridge position along the gable span, from the west corner (roof-history lane)", "%.2f +- %.2f (City 2026 lit/unlit boundary)" % (gh["fractionFromWestCorner"], gh["fractionSd"]),
                "desk %.2f of the span (%.2f apart; 3 sigma is %.2f)" % (frac, diff, 3 * math.hypot(sd, gh["fractionSd"])), "CONFLICT" if diff > 3 * math.hypot(sd, gh["fractionSd"]) else "agrees")
    rp = owner.get("reroofPermit") or {}
    add("Reroofed 2022 (owner; the owner's year wins over the county's)", "reroof 2022, weathered gray-brown shingles",
        "owner: %s%s; county record: remodelled %s%s, roof material %s" % (owner.get("reroofYear"), " (permit final %s)" % rp["final"] if rp.get("final") else "",
            rem[0] if rem and rem[0] else "unknown", " (the permit was applied %s, so the county year is the application year)" % rp["applied"] if rp.get("applied") else "",
            ((record or {}).get("dwellings") or [{}])[0].get("roofMaterialDescription") or "unknown"),
        "matches" if owner.get("reroofYear") and (rp.get("final") or not rem or not rem[0]) else ("differs" if rem and rem[0] and rem[0] != owner.get("reroofYear") else "cannot check"))
    return rows
