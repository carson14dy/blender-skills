"""Missoula desk estimate end to end: address -> roof.json, roof.glb, takeoff.md, aerial.jpg, overlay.jpg.

    python3 roof.py desk --address "2238 42nd St, Missoula, MT" --out out/roofs

Folder: <out>/mt-<state footprint id>/ with raw/ (cached answers; nothing with a person's name is ever saved).
"""
import json
import math
import os

import numpy as np

from . import mt_desk, mt_dims, mt_export, mt_proj, mt_sources as S, planes as PL
from .cityapi import LookupError_
from .export import write_glb
from .mt_units import M2_PER_FT2, FT_M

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


def run(http, out_root, address=None, latlon=None, trace=None, with_property=True, log=None, fp_radius_m=60.0, route=None, owner=None, regularize=True, wings=None):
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
    wing_supports = None
    wing_pitch = {k: (float(v["in12"]), float(v["pmIn12"])) for k, v in ((owner or {}).get("wingPitch") or {}).items()} or None
    if wings:       # True: the office's two wings from the named corners of the trace; or a list of supports (see mt_wings)
        from . import mt_wings
        if wings is True:
            names = (trace or {}).get("vertexNames")
            if not (trace and names):
                raise LookupError_("wings=True needs a trace with vertexNames (the office's NW NE E3 GNE GSE GSW J7 SW)")
            wing_supports = mt_wings.office_supports(dict(zip(names, np.array(outline_from_trace(trace, frame, aer_info)))))
        else:
            wing_supports = wings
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
    res = mt_desk.estimate(F, P, wings=wing_supports, wing_pitch=wing_pitch)
    filled = []
    if outline_source == "state-footprint":
        F2, filled = mt_desk.canopy_fill(F, res["planes"], X, Y, Z)
        if filled:
            log("filled %d notch(es) under tree canopy" % len(filled))
            F = F2
            res = mt_desk.estimate(F, P, wings=wing_supports, wing_pitch=wing_pitch)
    res["info"]["canopyFilled"] = filled
    model = PL.build_model(res["faces"] + res["walls"], unit_m=1.0, origin=(0.0, 0.0, 0.0))
    raw_metrics = _outline_metrics(model, F)
    reg_info = {"applied": False}
    F_raw = F
    if regularize:
        axis = mt_desk.roof_axis_deg(res["stats"])
        F_reg, reg_info = mt_desk.regularize_outline(F, axis)
        reg_info["roofAxisDeg"] = None if axis is None else round(axis, 2)
        reg_info["footprintAxisDeg"] = round(mt_desk.edge_axis_deg(F), 2)
        if reg_info["applied"] or reg_info["turnedDeg"]:
            inner = shapely.contains_xy(F_reg.buffer(-mt_desk.ERODE_M), X, Y)
            P2 = np.column_stack([X[inner], Y[inner], Z[inner]])
            res2 = mt_desk.estimate(F_reg, P2, wings=wing_supports, wing_pitch=wing_pitch)
            res2["info"]["canopyFilled"] = filled
            model2 = PL.build_model(res2["faces"] + res2["walls"], unit_m=1.0, origin=(0.0, 0.0, 0.0))
            F, P, res, model = F_reg, P2, res2, model2
    reg_metrics = _outline_metrics(model, F)
    non_roof = _non_roof(model, F, Polygon(ring_local).buffer(0), X, Y, Z)
    dims = mt_dims.compute(model, X, Y, Z, dtm, ground, F, outline_source, chimney=(owner or {}).get("chimneyHeightAboveRoof"))
    east_jog, east_pieces = _east_jog(model, F)
    res["info"]["stepArtifacts"] = _drop_step_artifacts(model)
    fits = _fits_for(model, res)
    # property record (year built, remodel, stories, roof: Montana Cadastral API, no owner fields)
    record, rec_err = None, None
    if with_property:
        try:
            gc = S.parcel_geocode(http, clon, clat, raw)
            record = S.property_record(http, gc, raw) if gc else None
        except Exception as e:   # the cadastral API is a convenience; the estimate stands without it
            rec_err = "%s: %s" % (type(e).__name__, e)
    flags = assess(model, fits, res, F, P, Z, X, Y, inner, fp, record, rec_err, (dx, dy), outline_source, ground, where)
    shift = 100.0 * (reg_metrics['slopedAreaFt2'] - raw_metrics['slopedAreaFt2']) / max(raw_metrics['slopedAreaFt2'], 1.0)
    if reg_info.get('applied') and abs(shift) > 3.0:
        flags.append({'code': 'outline-regularised-area-shift', 'severity': 'review', 'message': 'Squaring the outline moved the sloped area by %.1f%% (%.0f to %.0f sq ft). Check the overlay; the raw footprint numbers are in checks.outline.raw.' % (shift, raw_metrics['slopedAreaFt2'], reg_metrics['slopedAreaFt2'])})
    if reg_info.get('applied'):
        flags.append({'code': 'outline-regularised', 'severity': 'info', 'message': 'The outline was turned %.1f degrees onto the roof axes and its edges squared (%d snapped, %d jogs under 1 m dropped): rake %d pieces %.0f ft, eave %d pieces %.0f ft, against %d / %.0f and %d / %.0f from the raw footprint.' % (reg_info['turnedDeg'], reg_info['edgesSnapped'], reg_info['jogsDropped'], reg_metrics['rakePieces'], reg_metrics['rakeFt'], reg_metrics['eavePieces'], reg_metrics['eaveFt'], raw_metrics['rakePieces'], raw_metrics['rakeFt'], raw_metrics['eavePieces'], raw_metrics['eaveFt'])})
    if route and route.get("path") != "desk":
        from . import mt_towns
        flags.append({"code": "wrong-path-for-area", "severity": "review", "message": mt_towns.message(route)})
    blocked = [f for f in flags if f["severity"] == "site-check"]
    site_check = (blocked[0]["message"] if blocked else
                  "Desk estimate: confirm a pitch gauge reading on every main face and two tape lengths before pricing.")
    rz = mt_export.raised_eaves(model)
    if rz:
        flags.append({"code": "raised-eave-edge", "severity": "review", "message": "%d edge(s) typed as eave (%s ft) sit %.1f m or more above the other eaves: a roof meeting a wall, or a valley the 3-ft cells did not resolve. Look at it on site before ordering flashing." % (
            len(rz), ", ".join("%.0f" % (e["lengthM"] / FT_M) for e in rz), min(e["_rise"] for e in rz))})
    if non_roof["pct"] >= 2.0:
        flags.append({"code": "outline-includes-non-roof", "severity": "review", "message": "%d of the %d raster cells inside the outline (%.1f%%, about %.0f sq ft) are well below the eave (under it less 0.5 m): ground, a fence strip or a deck. Check the outline there; the range stays symmetric because an outline errs both ways (a deck in, a tree-hidden end out)." % (non_roof["cells"], non_roof["total"], non_roof["pct"], non_roof["areaFt2"])})
    if non_roof.get("treeCellsAtEdge", 0) >= 3:
        flags.append({"code": "tree-height-cells-at-outline-edge", "severity": "review", "message": "%d raster cells within 0.9 m of the outline stand more than 0.5 m above the ridge: tree crowns at the edge. The edge there may be hidden or pulled out by the canopy; compare the overlay with the roof." % non_roof["treeCellsAtEdge"]})
    for lv in ((res["info"].get("wings") or {}).get("levelled") or []):
        if lv.get("applied"):
            flags.append({"code": "eave-levelled-at-corner", "severity": "review", "message": "The %s plane was moved %+.2f m (the raster read it %.2f m %s) so its eave is level with the other wing's eave at the inner corner %s: the valley ends at the corner, with no sliver of eave and rake past it. This is a modelling constraint, not a measurement; a gutter line or a photo of the corner settles it." % (
                lv["wing"], lv["shiftM"], abs(lv["gapM"]), "higher" if lv["gapM"] < 0 else "lower", lv["corner"])})
    lip = (trace or {}).get("lipAssumption")
    if lip:
        flags.append({"code": "outline-gutter-lip-assumption", "severity": "review", "message": lip["text"] + " (%.1f%% of the area, %.2f +- %.2f m inward)." % (lip["pct"], lip["inwardM"], lip["plusMinusM"])})
    ctx = {"lipAssumption": lip, "planSpread": (trace or {}).get("planSpread"), "nonRoofPct": non_roof["pct"], "nonRoof": non_roof, "dims": dims, "eastJogM": east_jog, "eastMainPieces": east_pieces, "frame": frame, "footprint": fp, "origin_grid": (frame.gx0, frame.gy0), "ground_m": ground, "address": address,
           "outlineSource": outline_source, "attribution": S.ATTRIBUTION,
           "aerial": dict(aer_info, file="aerial.jpg"),
           "owner": owner,
           "outline": {"basis": "the lidar footprint is the roof drip edge (eaves included), not the wall line: overhang is already in every area and length",
                       "source": outline_source, "regularisation": reg_info, "raw": raw_metrics, "regularised": reg_metrics},
           "checks": {"wingLevel": (res["info"].get("wings") or {}).get("levelled"), "rasterCells": int(len(P)), "datumShiftMercM": [round(dx, 3), round(dy, 3)],
                      "footprintPlanDiffPct": round(100.0 * (model.plan_area - F.area) / F.area, 2),
                      "stateFootprintAreaFt2": round(fp["areaFt2"], 1), "propertyRecordError": rec_err,
                      "lidar": {"project": "MISSOULA_2019_ClrkFrkBttrtRvr", "collected": "2019-04 to 2019-06", "cellM": S.NATIVE_PS},
                      "fit": res["info"] | {"snapped": len(res["info"]["snapped"]), "steps": len(res["info"]["steps"])},
                      "outline": {"raw": raw_metrics, "regularised": reg_metrics, "turnedDeg": reg_info.get("turnedDeg", 0.0)}}}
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


def _non_roof(model, F, F_state, X, Y, Z):
    """Cells inside the outline `F` far below the eave (less 0.5 m) or far above the ridge (more than 0.5 m): not roof. Also the same count
    for the part of the state footprint that the outline in use leaves out, classified low / roof height / tree height: where a deck, fence
    strip or tree edge went."""
    pts = [c[2] for P in model.planes for c in P["polygon"]]
    eave, top = (min(pts), max(pts)) if pts else (0.0, 0.0)
    fin = np.isfinite(Z)
    inF = shapely.contains_xy(F.buffer(-mt_desk.ERODE_M), X, Y) & fin      # whole cells only: a cell on the edge mixes roof and ground
    bad = inF & (Z < eave - 0.5)               # ground, deck, fence. Tree crowns over the roof are not non-roof (the roof is under them): the tree-over-roof flag covers those
    trees = int((inF & (Z > top + 0.5)).sum())
    n_in, n_bad = int(inF.sum()), int(bad.sum())
    out = {"cells": n_bad, "total": n_in, "pct": round(100.0 * n_bad / max(n_in, 1), 1), "areaFt2": round(n_bad * 0.9144 ** 2 / M2_PER_FT2, 0),
           "eaveM": round(eave, 2), "ridgeM": round(top, 2), "treeCellsInside": trees}
    edge_band = shapely.contains_xy(F.buffer(0.9), X, Y) & ~shapely.contains_xy(F.buffer(-0.9), X, Y) & fin
    out["treeCellsAtEdge"] = int((edge_band & (Z > top + 0.5)).sum())
    only = shapely.contains_xy(F_state, X, Y) & fin & ~shapely.contains_xy(F, X, Y)
    z = Z[only]
    out.update({"footprintOnlyCells": int(only.sum()), "footprintOnlyLow": int((z < eave - 0.5).sum()), "footprintOnlyRoofHeight": int(((z >= eave - 0.5) & (z <= top + 0.5)).sum()),
                "footprintOnlyTree": int((z > top + 0.5).sum())})
    return out


def _east_jog(model, F):
    """(step, pieces): the step in the east side of the outline in metres along the main ridge (edges that run across the main ridge and face
    its east end), and how many of those pieces make up the main block's own east wall (1 = one straight segment)."""
    ridges = sorted((e for e in model.edges if e["type"] == "ridge"), key=lambda e: -e["lengthM"])
    if not ridges:
        return None, 0
    e0 = ridges[0]
    u = np.array([e0["b"][0] - e0["a"][0], e0["b"][1] - e0["a"][1]])
    u = u / np.hypot(*u)
    if u[0] < 0:
        u = -u                                           # points toward the east end
    n_ = np.array([-u[1], u[0]])
    pos = []
    ring = np.array(F.exterior.coords)
    for a, b in zip(ring[:-1], ring[1:]):
        t = b - a
        L = float(np.hypot(*t))
        if L < 1.5 or abs((t / L) @ u) > 0.35:           # keep the pieces that run across the ridge
            continue
        outward = np.array([t[1], -t[0]]) / L
        mid = (a + b) / 2
        if F.contains(shapely.Point(mid[0] + 0.1 * outward[0], mid[1] + 0.1 * outward[1])):     # a point just outside is not inside the outline
            outward = -outward
        if outward @ u > 0.7:
            pos.append(float(((a + b) / 2) @ u))
    return (round(max(pos) - min(pos), 2), sum(1 for q in pos if q - min(pos) < 1.0)) if len(pos) >= 2 else (0.0, len(pos))


def _drop_step_artifacts(model, max_len_m=1.5):
    """Wall-flashing pieces under 1.5 m are where two faces' corners differ by 0.35 to 0.5 m at a junction (a few centimetres of
    fit error turned into a step), not a roof meeting a wall. They are taken out of the lines and counted in a flag. A real
    step is longer and higher."""
    keep, gone = [], []
    for e in model.edges:
        (gone if e["type"] in ("step_flashing", "headwall") and e["lengthM"] < max_len_m else keep).append(e)
    model.edges = keep
    return {"pieces": len(gone), "lengthFt": round(sum(e["lengthM"] for e in gone) / FT_M, 1)}


def _outline_metrics(model, F):
    t = model.totals()
    return {"outlineAreaFt2": round(F.area / M2_PER_FT2, 1), "slopedAreaFt2": round(model.sloped_area / M2_PER_FT2, 1),
            "rakePieces": t["rake"]["count"], "rakeFt": round(t["rake"]["lengthM"] / FT_M, 1),
            "eavePieces": t["eave"]["count"], "eaveFt": round(t["eave"]["lengthM"] / FT_M, 1), "corners": len(F.exterior.coords) - 1}


def _crop_overlay(img, geo, frame, F, path):
    ext = F.bounds
    mPerPx = geo["res"] * frame.mscale_mean
    cx, cy = (ext[0] + ext[2]) / 2, (ext[1] + ext[3]) / 2
    mx, my = frame.to_merc(cx, cy)
    px, py = (float(mx) - geo["ox"]) / geo["res"], (geo["oy"] - float(my)) / geo["res"]
    h = (max(ext[2] - ext[0], ext[3] - ext[1]) / 2 + 5.0) / mPerPx
    img.crop((int(px - h), int(py - h), int(px + h), int(py + h))).save(path, quality=88)


def _fits_for(model, res):
    """Per model plane: the fit statistics of the fitted plane it came from (nearest in pitch and facing), one fitted plane per model plane
    where there are enough of them. A plane the outline split in two has more model planes than fits: those share one fit, and each gets its
    share of the cells (marked `shared`), so the pitch rating and the plus-minus do not count the same cells twice."""
    pairs = []
    for i, P_ in enumerate(model.planes):
        for j, st in enumerate(res["stats"]):
            if (P_["azimuthGridDeg"] is None) != (st["azimuthDeg"] is None):
                continue
            da = 0.0 if P_["azimuthGridDeg"] is None else abs((P_["azimuthGridDeg"] - st["azimuthDeg"] + 180) % 360 - 180)
            pairs.append((da / 10.0 + abs(P_["pitchDeg"] - st["pitchDeg"]), i, j))
    pairs.sort()
    pick, used = {}, set()
    for d, i, j in pairs:                           # one to one, best pairs first
        if i not in pick and j not in used:
            pick[i] = j
            used.add(j)
    for d, i, j in pairs:                           # the rest share their nearest fit
        if i not in pick:
            pick[i] = j
    users = {}
    for i, j in pick.items():
        users[j] = users.get(j, 0) + 1
    out = []
    for i, P_ in enumerate(model.planes):
        if i not in pick:
            out.append({"cells": 0, "rmsM": float("nan"), "pitchSeDeg": float("nan")})
            continue
        st = res["stats"][pick[i]]
        n = users[pick[i]]
        if n > 1:
            st = dict(st, cells=max(1, int(st["cells"] // n)), shared=n)
        out.append(st)
    return out


def assess(model, fits, res, F, P, Z, X, Y, inner, fp, record, rec_err, shift, outline_source, ground, where):
    flags = []

    def flag(code, sev, msg):
        flags.append({"code": code, "severity": sev, "message": msg})
    sev, why = S.survey_predates(record)
    if sev:
        flag("survey-predates-building", sev,
             "Survey predates this building (or part of it): the county record shows %s, after the 2019 lidar flight. %s" % (
                 "; ".join(why), "Measure on site." if sev == "site-check" else "A remodel can be a reroof that leaves the shape alone: compare the overlay with the roof and confirm on site."))
    if record is None:
        flag("no-property-record", "info", "The county building record could not be read%s, so the year built is unknown (not zero) and a build or remodel after 2019 cannot be ruled out. "
             "Check it before using this estimate." % ((" (%s)" % rec_err) if rec_err else ""))
    flag("desk-estimate", "info", mt_export.TIER_LABEL + ". No order list until the field-confirm form is filled.")
    sloped = model.sloped_area
    for P_, f in zip(model.planes, fits):
        rating = mt_export.pitch_rating(f["cells"], f["pitchSeDeg"])
        if rating == "poor" and P_["areaM2"] >= 0.05 * sloped:
            flags_planes = [P_["id"]]
            flag("weak-pitch-fit", "review", "Plane %d (%s, %.0f sq ft) was fitted on %d raster cells only: its pitch is uncertain, read it with a gauge."
                 % (P_["id"], "flat" if P_["azimuthGridDeg"] is None else "faces %d deg" % round(P_["azimuthGridDeg"]),
                    P_["areaM2"] / M2_PER_FT2, f["cells"]))
            flags[-1]["planes"] = flags_planes
        if f["rmsM"] == f["rmsM"] and f["rmsM"] > 0.10:
            flag("plane-fit-rms", "review", "Plane %d fits its raster cells to %.2f m rms (over 0.10 m): the roof there is not one flat plane, or a tree is in the cells." % (P_["id"], f["rmsM"]))
            flags[-1]["planes"] = [P_["id"]]
    for r in mt_export.take_off_rules(model, fits):
        flags.append({"code": r["id"], "severity": "review", "message": r["text"], "planes": r.get("planes")})
    if res["info"].get("stepArtifacts", {}).get("pieces"):
        sa = res["info"]["stepArtifacts"]
        flag("step-artifacts-ignored", "info", "%d wall-flashing piece(s), %.1f ft in all, under 1.5 m long were not counted: they come from a 0.35 to 0.5 m height mismatch at a junction, not from a roof meeting a wall. A real wall joint is longer and higher than 0.5 m." % (sa["pieces"], sa["lengthFt"]))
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
    if hft and abs(zmean - hft * FT_M) > 1.2:
        flag("footprint-height-mismatch", "review", "The state footprint's mean building height is %.1f ft; the fitted roof averages %.1f ft above the ground. "
             "A different building, or the ground level is off." % (hft, zmean / FT_M))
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
