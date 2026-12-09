"""Missoula desk estimate end to end: address -> roof.json, roof.glb, takeoff.md, aerial.jpg, overlay.jpg.

    python3 roof.py desk --address "2238 42nd St, Missoula, MT" --out out/roofs

Folder: <out>/mt-<state footprint id>/ with raw/ (cached answers; nothing with a person's name is ever saved).
"""
import json
import math
import os

import numpy as np

from . import mt_desk, mt_export, mt_proj, mt_sources as S, planes as PL
from .cityapi import LookupError_
from .export import write_glb
from .units import M2_PER_FT2

import shapely
from shapely.geometry import Polygon

RASTER_MARGIN_M = 8.0
AERIAL_HALF_M = 45.0
STUDIO_CROP_PAD_M = 7.0


def locate(http, address=None, latlon=None, cache_dir="."):
    if latlon:
        lat, lon = latlon
        return dict(lon=lon, lat=lat, matched=None, score=None, addrType="latlon")
    if not address:
        raise LookupError_("give --address or --latlon")
    return S.geocode(http, address, cache_dir)


def outline_from_trace(trace, frame, aerial_info=None):
    """Local-metre polygon from a trace file dict. coords: 'local' (metres, frame of this run), 'lonlat', 'merc', or
    'aerial-px' (pixels of aerial.jpg from an earlier run: needs aerial_info)."""
    pts = np.array(trace["outline"], float)
    kind = trace.get("coords", "lonlat")
    if kind == "local":
        x, y = pts[:, 0], pts[:, 1]
    elif kind == "lonlat":
        mx, my = mt_proj.lonlat_to_webmerc(pts[:, 0], pts[:, 1])
        x, y = frame.from_merc(mx, my)
    elif kind == "merc":
        x, y = frame.from_merc(pts[:, 0], pts[:, 1])
    elif kind == "aerial-px":
        if not aerial_info:
            raise LookupError_("trace in aerial pixels needs the aerial info of a first run")
        x = aerial_info["x0"] + pts[:, 0] * aerial_info["mPerPx"]
        y = aerial_info["y0"] - pts[:, 1] * aerial_info["mPerPx"]
    else:
        raise LookupError_("trace coords must be local, lonlat, merc or aerial-px")
    return np.column_stack([x, y])


def run(http, out_root, address=None, latlon=None, trace=None, with_property=True, log=None, fp_radius_m=60.0, route=None):
    log = log or (lambda m: None)
    probe_dir = os.path.join(out_root, "_probe")
    where = locate(http, address, latlon, os.path.join(probe_dir, "raw"))
    lon, lat = where["lon"], where["lat"]
    fps = S.footprints_near(http, lon, lat, fp_radius_m, os.path.join(probe_dir, "raw"))
    fp, dist = S.pick_footprint(fps, lon, lat)
    if fp is None:
        raise LookupError_("no state lidar building footprint within 15 m of that point (%d footprints nearby). The building is newer "
                           "than the 2019 flight, or this is outside the lidar area: use a typed pitch on a traced outline" % len(fps))
    house = os.path.join(out_root, "mt-%d" % fp["id"])
    raw = os.path.join(house, "raw")
    os.makedirs(raw, exist_ok=True)
    ring_grid = fp["rings"][0]
    cg = ring_grid[:-1].mean(axis=0)
    clon, clat = (float(v) for v in mt_proj.mt_to_lonlat(*cg))
    frame = S.LocalFrame(clon, clat)
    dx, dy, nshift = S.datum_shift(http, clon, clat, 40, raw)
    frame.merc_shift = (dx, dy)
    log("footprint %s, %.0f sq ft; aerial datum shift %.2f, %.2f m (%d corners)" % (fp["id"], fp["areaFt2"], dx, dy, nshift))
    rx, ry = frame.from_grid(ring_grid[:, 0], ring_grid[:, 1])
    ring_local = np.column_stack([rx, ry])
    outline_source = "state-footprint"
    # aerial first: a trace may be given in its pixels
    aer_img, aer_geo = S.aerial(http, clon, clat, AERIAL_HALF_M, raw)
    F = Polygon(ring_local).buffer(0)
    ext = F.bounds
    aer_jpg, aer_info = mt_export.crop_aerial(aer_img, aer_geo, frame, ((ext[0] + ext[2]) / 2, (ext[1] + ext[3]) / 2),
                                              max(ext[2] - ext[0], ext[3] - ext[1]) / 2 + STUDIO_CROP_PAD_M)
    if trace:
        tr = outline_from_trace(trace, frame, aer_info)
        F = Polygon(tr).buffer(0)
        outline_source = "trace"
        if F.is_empty or F.geom_type != "Polygon":
            raise LookupError_("the traced outline is not a simple polygon")
    # rasters
    ex = np.array(F.exterior.coords)
    gxs, gys = frame.to_grid(ex[:, 0], ex[:, 1])
    x0g, y0g, x1g, y1g = float(gxs.min()), float(gys.min()), float(gxs.max()), float(gys.max())
    nx = int(math.ceil((x1g - x0g + 2 * RASTER_MARGIN_M) / S.NATIVE_PS)) + 1
    ny = int(math.ceil((y1g - y0g + 2 * RASTER_MARGIN_M) / S.NATIVE_PS)) + 1
    if nx > 200 or ny > 200:
        raise LookupError_("building is %d x %d cells; this tool does one house at a time" % (nx, ny))
    dsm, gx0, gy1 = S.raster(http, "dsm", x0g - RASTER_MARGIN_M, y0g - RASTER_MARGIN_M, nx, ny, raw)
    dtm, _, _ = S.raster(http, "dtm", x0g - RASTER_MARGIN_M, y0g - RASTER_MARGIN_M, nx, ny, raw)
    cgx = gx0 + (np.arange(nx) + 0.5) * S.NATIVE_PS
    cgy = gy1 - (np.arange(ny) + 0.5) * S.NATIVE_PS
    GX, GY = np.meshgrid(cgx, cgy)
    X, Y = frame.from_grid(GX, GY)
    band = shapely.contains_xy(F.buffer(3.5), X, Y) & ~shapely.contains_xy(F.buffer(0.5), X, Y) & ((dsm - dtm) < 0.5)
    ground = float(np.median(dtm[band])) if band.sum() >= 5 else float(np.median(dtm))
    Z = dsm - ground
    inner = shapely.contains_xy(F.buffer(-mt_desk.ERODE_M), X, Y)
    P = np.column_stack([X[inner], Y[inner], Z[inner]])
    if len(P) < mt_desk.MIN_PLANE_CELLS:
        raise LookupError_("only %d raster cells fall inside the outline: too small for a desk estimate" % len(P))
    log("%d raster cells inside the outline, ground %.1f m" % (len(P), ground))
    res = mt_desk.estimate(F, P)
    filled = []
    if outline_source == "state-footprint":
        F2, filled = mt_desk.canopy_fill(F, res["planes"], X, Y, Z)
        if filled:
            log("filled %d notch(es) under tree canopy" % len(filled))
            F = F2
            res = mt_desk.estimate(F, P)
    res["info"]["canopyFilled"] = filled
    model = PL.build_model(res["faces"] + res["walls"], unit_m=1.0, origin=(0.0, 0.0, 0.0))
    fits = _fits_for(model, res)
    # property record (year built, permits)
    record, rec_err = None, None
    if with_property:
        try:
            gc = S.parcel_geocode(http, clon, clat, raw)
            record = S.property_record(http, gc, raw) if gc else None
        except Exception as e:   # the county API is a convenience; the estimate stands without it
            rec_err = "%s: %s" % (type(e).__name__, e)
    flags = assess(model, fits, res, F, P, Z, X, Y, inner, fp, record, rec_err, (dx, dy), outline_source, ground, where)
    if route and route.get("path") != "desk":
        from . import mt_towns
        flags.append({"code": "wrong-path-for-area", "severity": "review", "message": mt_towns.message(route)})
    blocked = [f for f in flags if f["severity"] == "site-check"]
    site_check = (blocked[0]["message"] if blocked else
                  "Desk estimate: confirm a pitch gauge reading on every main face and two tape lengths before pricing.")
    ctx = {"frame": frame, "footprint": fp, "origin_grid": (frame.gx0, frame.gy0), "ground_m": ground, "address": address,
           "outlineSource": outline_source, "attribution": S.ATTRIBUTION,
           "aerial": dict(aer_info, file="aerial.jpg"),
           "checks": {"rasterCells": int(len(P)), "datumShiftMercM": [round(dx, 3), round(dy, 3)],
                      "footprintPlanDiffPct": round(100.0 * (model.plan_area - F.area) / F.area, 2),
                      "stateFootprintAreaFt2": round(fp["areaFt2"], 1), "propertyRecordError": rec_err,
                      "lidar": {"project": "MISSOULA_2019_ClrkFrkBttrtRvr", "collected": "2019-04 to 2019-06", "cellM": S.NATIVE_PS},
                      "fit": res["info"] | {"snapped": len(res["info"]["snapped"]), "steps": len(res["info"]["steps"])}}}
    doc = mt_export.build_roof_json(model, ctx, fits, flags, site_check, record)
    # outputs
    paths = {"roof": os.path.join(house, "roof.json"), "glb": os.path.join(house, "roof.glb"),
             "report": os.path.join(house, "takeoff.md"), "aerial": os.path.join(house, "aerial.jpg"),
             "overlay": os.path.join(house, "overlay.jpg")}
    with open(paths["aerial"], "wb") as f:
        f.write(aer_jpg)
    polys = [(P_["id"], [(p[0], p[1]) for p in P_["polygon"]]) for P_ in model.planes]
    ov = mt_export.overlay_png(aer_img, aer_geo, frame, polys, model.edges, ring_local=np.array(Polygon(ring_local).exterior.coords))
    _crop_overlay(ov, aer_geo, frame, F, paths["overlay"])
    glb = write_glb(paths["glb"], model, S.ATTRIBUTION, floor_z=0.0,
                    extras={"siteCheckRequired": bool(blocked), "tier": "desk-estimate", "tierLabel": mt_export.TIER_LABEL})
    doc["checks"]["glb"] = glb
    with open(paths["roof"], "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
    with open(paths["report"], "w", encoding="utf-8") as f:
        f.write(mt_export.takeoff_markdown(doc))
    return doc, paths


def _crop_overlay(img, geo, frame, F, path):
    ext = F.bounds
    mPerPx = geo["res"] / frame.merc_k
    cx, cy = (ext[0] + ext[2]) / 2, (ext[1] + ext[3]) / 2
    mx, my = frame.to_merc(cx, cy)
    px, py = (float(mx) - geo["ox"]) / geo["res"], (geo["oy"] - float(my)) / geo["res"]
    h = (max(ext[2] - ext[0], ext[3] - ext[1]) / 2 + 5.0) / mPerPx
    img.crop((int(px - h), int(py - h), int(px + h), int(py + h))).save(path, quality=88)


def _fits_for(model, res):
    """Per model plane: the fit statistics of the fitted plane it came from (nearest in pitch and facing)."""
    out = []
    for P_ in model.planes:
        best, bd = None, 1e9
        for st in res["stats"]:
            if (P_["azimuthGridDeg"] is None) != (st["azimuthDeg"] is None):
                continue
            da = 0.0 if P_["azimuthGridDeg"] is None else abs((P_["azimuthGridDeg"] - st["azimuthDeg"] + 180) % 360 - 180)
            d = da / 10.0 + abs(P_["pitchDeg"] - st["pitchDeg"])
            if d < bd:
                best, bd = st, d
        out.append(best or {"cells": 0, "rmsM": float("nan"), "pitchSeDeg": float("nan")})
    return out


def assess(model, fits, res, F, P, Z, X, Y, inner, fp, record, rec_err, shift, outline_source, ground, where):
    flags = []

    def flag(code, sev, msg):
        flags.append({"code": code, "severity": sev, "message": msg})
    pred, why = S.survey_predates(record)
    if pred:
        flag("survey-predates-building", "site-check",
             "Survey predates this building: the county record shows %s, after the 2019 lidar flight. Measure on site." % "; ".join(why))
    if record is None:
        flag("no-property-record", "info", "The county property record could not be read%s, so a build or remodel after 2019 cannot be ruled out. "
             "Check the year built before using this estimate." % ((" (%s)" % rec_err) if rec_err else ""))
    flag("desk-estimate", "info", mt_export.TIER_LABEL + ". No order list until the field-confirm form is filled.")
    sloped = model.sloped_area
    for P_, f in zip(model.planes, fits):
        rating = mt_export.pitch_rating(f["cells"], f["pitchSeDeg"])
        if rating == "poor" and P_["areaM2"] >= 0.05 * sloped:
            flag("weak-pitch-fit", "review", "Plane %d (%s, %.0f sq ft) was fitted on %d raster cells only: its pitch is uncertain, read it with a gauge."
                 % (P_["id"], "flat" if P_["azimuthGridDeg"] is None else "faces %d deg" % round(P_["azimuthGridDeg"]),
                    P_["areaM2"] / M2_PER_FT2, f["cells"]))
        if P_["pitchDeg"] < math.degrees(math.atan(2 / 12)) and P_["pitchDeg"] > 0.5:
            flag("low-slope", "review", "Plane %d is lower than 2 in 12 (%.1f/12): shingles may not be allowed; check the manufacturer's minimum." % (P_["id"], P_["pitchIn12"]))
    if res["info"].get("droppedPlaneCells"):
        flag("small-planes-merged", "info", "%d small roof part(s) (under %d raster cells, about 7 m2 each) were too small to fit and are counted with the neighbouring plane."
             % (len(res["info"]["droppedPlaneCells"]), mt_desk.MIN_PLANE_CELLS))
    if res["info"]["steps"]:
        flag("step-boundary", "info", "%d place(s) where two roof levels meet inside the outline: the border there comes from the 3-ft raster and can be off by about 3 ft."
             % len(res["info"]["steps"]))
    # cells that no plane explains
    resid = np.full(len(P), np.inf)
    above = np.zeros(len(P), bool)
    for pl in res["planes"]:
        a, b, c = pl["abc"]
        r = P[:, 2] - (a * P[:, 0] + b * P[:, 1] + c)
        better = np.abs(r) < np.abs(resid)
        resid = np.where(better, r, resid)
    far = np.abs(resid) > 0.3
    if far.mean() > 0.25:
        flag("unfitted-cells", "review", "%.0f%% of the raster cells inside the outline sit more than 1 ft off every fitted plane (small roof parts, trees or dormers): "
             "look at the overlay before trusting the lines." % (100 * far.mean()))
    if (resid > 1.0).mean() > 0.06:
        flag("tree-over-roof", "review", "%.0f%% of the cells inside the outline sit over 3 ft above the fitted roof: a tree, chimney or dormer may overhang it."
             % (100 * (resid > 1.0).mean()))
    # footprint height check: the state's mean building height vs the mean modelled roof height
    zmean = sum(p["areaM2"] * p["centroid"][2] for p in model.planes) / max(sloped, 1e-9)
    hft = fp.get("avgHeightFt")
    if hft and abs(zmean - hft * 0.3048006) > 1.2:
        flag("footprint-height-mismatch", "review", "The state footprint's mean building height is %.1f ft; the fitted roof averages %.1f ft above the ground. "
             "A different building, or the ground level is off." % (hft, zmean / 0.3048006))
    diff = 100.0 * (model.plan_area - F.area) / F.area
    if abs(diff) > 3.0:
        flag("plan-area-mismatch", "review", "The roof planes' plan area differs from the outline by %.1f%%." % diff)
    if res["info"].get("canopyFilled"):
        n = res["info"]["canopyFilled"]
        flag("outline-filled-under-trees", "review", "%d notch(es) in the state footprint (%.0f m2 in all) sit under tree canopy; the roof was assumed to continue "
             "under the trees. Look at the overlay and confirm with a tape on site." % (len(n), sum(x["areaM2"] for x in n)))
    if outline_source == "trace":
        flag("outline-traced", "info", "The outline was traced on the 2026 aerial instead of using the state footprint. Roof edges lean away from the camera, up to about 3 ft.")
    sx = math.hypot(*shift)
    if sx > 3.0:
        flag("datum-shift-large", "review", "The aerial and the state data are %.1f m apart (expected 1 to 2 m): the overlay may not line up." % sx)
    if where.get("addrType") not in ("PointAddress", "latlon") and where.get("matched"):
        flag("address-not-point", "review", "The address matched a %s, not a point address: check that the right building was picked." % where.get("addrType"))
    return flags
