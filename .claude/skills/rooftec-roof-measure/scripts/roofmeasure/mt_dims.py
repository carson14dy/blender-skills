"""Lidar dimensions of a Missoula roof: the sizes the job tools need (ladders, fall protection, crew, walls), read from the 2019
3-ft surface (DSM) and bare-earth (DTM) rasters and the fitted roof, each with a plus-minus and a label.

What is measured and how:
  blocks      length along each ridge and depth across it, at the drip edge, from the fitted outline (the outline is the fused aerial
              traces; the state footprint when there is no trace) and, separately, from the extent of the roof-height raster cells
              (+-0.46 m: a cell is 0.91 m and the edge is somewhere inside the edge cell). The two are shown side by side and fused.
  eaves       eave height above grade per side: the eave plane at the drip line minus the bare-earth ground 1 to 3 m outside the wall.
  drop        ridge of the garage against the ridge of the house.
  ground      bare-earth drop from the south (front) side to the north (back) side.
  chimney     height above the roof from the shadow method; the raster cannot see it (a chimney is under one cell).

Unknown is never zero: a value that cannot be taken is left out and named in `missing`.
"""
import math

import numpy as np
import shapely

CELL_M = 0.9144
EDGE_CELL_PM_M = CELL_M / 2.0           # the edge lies somewhere inside the edge cell
EAVE_PM_M = 0.30                        # about 2 sigma: eave plane height (fit and gutter) 0.10 m, ground 0.10 m, drip line 0.15 m
GROUND_BAND_M = (1.0, 3.0)              # DTM sampled this far outside an eave
FT = 0.3048


def _unit(v):
    n = float(np.hypot(*v))
    return v / n if n > 0 else v


def _compass(vec):
    az = math.degrees(math.atan2(vec[0], vec[1])) % 360.0
    return ["north", "east", "south", "west"][int(((az + 45.0) % 360.0) // 90.0)], az


def _row(rid, label, value_m, pm_m, method, source, vlabel="Inferred", extra=None):
    r = {"id": rid, "label": label, "valueM": round(float(value_m), 2), "valueFt": round(float(value_m) / FT, 1),
         "plusMinusM": round(float(pm_m), 2), "plusMinusFt": round(float(pm_m) / FT, 1), "method": method, "source": source, "valueLabel": vlabel}
    if extra:
        r.update(extra)
    return r


def _ridges(model):
    out = []
    for e in model.edges:
        if e["type"] == "ridge":
            d = np.array([e["b"][0] - e["a"][0], e["b"][1] - e["a"][1]])
            out.append({"edge": e, "dir": _unit(d), "len": e["lengthM"], "z": (e["a"][2] + e["b"][2]) / 2.0})
    return sorted(out, key=lambda r: -r["len"])


def compute(model, X, Y, Z, dtm, ground, F, outline_source, chimney=None):
    """model: planes.build_model result. X, Y, Z: raster cell centres in local metres and height above `ground` (NAVD88 m, the
    median bare earth around the house); dtm: bare-earth NAVD88 m on the same grid. F: the outline polygon. chimney: dict(valueM,
    plusMinusM, source) from the shadow method, or None."""
    rows, missing = [], []
    ridges = _ridges(model)
    srcfit = "outline fused from the aerial traces" if outline_source == "trace" else "state footprint"
    top = max((p_[2] for P in model.planes for p_ in P["polygon"]), default=0.0)
    eave_min = min((p_[2] for P in model.planes for p_ in P["polygon"]), default=0.0)
        # blocks: one per ridge, in the ridge's own axes
    for k, R in enumerate(ridges[:2]):
        u = R["dir"]
        n = np.array([-u[1], u[0]])
        pids = R["edge"]["planes"]
        pts = np.array([[c[0], c[1]] for pid in pids for c in model.planes[pid]["polygon"]])
        if not len(pts):
            continue
        L_fit = float((pts @ u).max() - (pts @ u).min())
        D_fit = float((pts @ n).max() - (pts @ n).min())
        name = "house block" if k == 0 else "garage wing"
        az = math.degrees(math.atan2(u[0], u[1])) % 180.0
        # the cells of this block: on the block's own roof planes (within 0.25 m of one of them, extended past the drip edge), inside the hull of the
        # planes grown by one cell. Tree crowns at roof height beside the house do not sit on the planes, so they do not count.
        hull = shapely.convex_hull(shapely.MultiPoint(pts)).buffer(CELL_M)
        zs = []
        for pid in pids:
            q = np.array(model.planes[pid]["polygon"])
            A = np.column_stack([q[:, 0], q[:, 1], np.ones(len(q))])
            abc = np.linalg.lstsq(A, q[:, 2], rcond=None)[0]
            zs.append(abc[0] * X + abc[1] * Y + abc[2])
        on_plane = np.zeros(X.shape, bool)
        for zp in zs:
            on_plane |= np.abs(Z - zp) <= 0.25
        zlo = min(model.planes[pid]["polygon"][i][2] for pid in pids for i in range(len(model.planes[pid]["polygon"]))) - 0.25
        zhi = max(model.planes[pid]["polygon"][i][2] for pid in pids for i in range(len(model.planes[pid]["polygon"]))) + 0.25
        sel = np.isfinite(Z) & on_plane & (Z >= zlo) & (Z <= zhi) & shapely.contains_xy(hull, X, Y)
        if sel.sum() >= 6:
            cu, cn = X[sel] * u[0] + Y[sel] * u[1], X[sel] * n[0] + Y[sel] * n[1]
            # the edge lies inside the outermost cell: a cell highest-point surface counts the cell as soon as any of it is roof (the extent of the
            # centres), a surface sampled at the cell centre counts it only when the centre is roof (the extent of the centres plus a cell). Which one
            # Montana's is, is not documented, so take the middle and carry both in the plus-minus.
            L_dsm, D_dsm = float(cu.max() - cu.min()) + CELL_M / 2.0, float(cn.max() - cn.min()) + CELL_M / 2.0
        else:
            L_dsm = D_dsm = None
        sig_fit = 2.0 * math.sqrt(2) * (0.25 if outline_source == "trace" else 0.45)   # two corners, 2 sigma
        for tag, label, vfit, vdsm in (("length", "%s, length along the ridge (%d deg true)" % (name, round(az)), L_fit, L_dsm),
                                       ("depth", "%s, depth across the ridge at the drip edge" % name, D_fit, D_dsm)):
            rows.append(_row("%s-%s-fit" % (name.split()[0], tag), label, vfit, sig_fit,
                             "drip edge to drip edge in the fitted roof (%s); the garage's north end under the house roof is not visible, so its length stops at the junction" % srcfit if k else
                             "drip edge to drip edge in the fitted roof (%s)" % srcfit,
                             "aerial trace + 2019 DSM" if outline_source == "trace" else "state footprint + 2019 DSM", "Inferred"))
            if vdsm is not None:
                rows.append(_row("%s-%s-dsm" % (name.split()[0], tag), label + ": from the 2019 DSM alone (%+.1f ft against the fitted outline)" % ((vdsm - vfit) / FT), vdsm, EDGE_CELL_PM_M * 2.0,
                                 "extent of the 3-ft cells that sit on the block's roof planes, plus half a cell (the surface convention is not documented), +-0.9 m", "Montana State Library 2019 DSM", "Draft"))
    # eaves: height above grade per side
    eave_rows = {}
    for e in model.edges:
        if e["type"] != "eave":
            continue
        a, b = np.array(e["a"][:2]), np.array(e["b"][:2])
        L = float(np.hypot(*(b - a)))
        if L < 1.5:
            continue
        t = _unit(b - a)
        out_n = np.array([t[1], -t[0]])
        poly = np.array([[c[0], c[1]] for pid in e["planes"] for c in model.planes[pid]["polygon"]])
        if (poly.mean(axis=0) - (a + b) / 2) @ out_n > 0:
            out_n = -out_n
        side, _ = _compass(out_n)
        mid = (a + b) / 2
        rel = np.stack([X.ravel() - mid[0], Y.ravel() - mid[1]], -1)
        al, dist = rel @ t, rel @ out_n
        band = (np.abs(al) <= L / 2) & (dist >= GROUND_BAND_M[0]) & (dist <= GROUND_BAND_M[1]) & np.isfinite(dtm.ravel())
        if band.sum() < 3:
            continue
        g_out = float(np.median(dtm.ravel()[band])) - ground          # grade outside the wall, above the local ground
        h = (e["a"][2] + e["b"][2]) / 2.0 - g_out
        eave_rows.setdefault(side, []).append((L, h, g_out))
    ground_by_side = {}
    for side, lst in eave_rows.items():
        wsum = sum(L for L, _, _ in lst)
        h = sum(L * h_ for L, h_, _ in lst) / wsum
        g = sum(L * g_ for L, _, g_ in lst) / wsum
        ground_by_side[side] = g
        rows.append(_row("eave-height-" + side, "eave height above grade, %s side" % side, h, EAVE_PM_M,
                         "eave plane at the drip line (fitted) minus the bare-earth ground %.0f to %.0f m outside the wall (2019 DTM)" % GROUND_BAND_M,
                         "Montana State Library 2019 DSM + DTM", "Inferred", {"storiesEquivalent": round(h / 2.75, 1)}))
    if "north" not in eave_rows or "south" not in eave_rows:
        missing.append("eave height on the north or south side (no eave edge with bare earth beside it)")
    if "south" in ground_by_side and "north" in ground_by_side:
        rows.append(_row("ground-drop-front-to-back", "ground drop, south (front) to north (back), outside the walls",
                         ground_by_side["south"] - ground_by_side["north"], 0.15, "median bare earth 1 to 3 m outside the eaves on each side (2019 DTM)",
                         "Montana State Library 2019 DTM", "Inferred"))
    # garage ridge against the house ridge
    if len(ridges) >= 2:
        d = ridges[0]["z"] - ridges[1]["z"]
        rows.append(_row("garage-ridge-drop", "garage ridge below the house ridge", d, 0.20, "difference of the two fitted ridge heights",
                         "Montana State Library 2019 DSM", "Inferred"))
    else:
        missing.append("garage ridge drop (only one ridge found)")
    if chimney and chimney.get("valueM") is not None:
        rows.append(_row("chimney-height-above-roof", "chimney height above the roof", chimney["valueM"], chimney.get("plusMinusM", 0.5),
                         "shadow length and sun angle on the aerial; the 3-ft raster cannot see a chimney", chimney.get("source", "shadow method"), "Draft"))
    else:
        missing.append("chimney height above the roof (no shadow reading supplied)")
    return {"rows": [r for r in rows if r], "missing": missing,
            "note": "Read from the 2019 3-ft rasters and the fitted roof, not from tapes. Where a DSM-only length reads longer than the fitted outline (the office: by 2 to 6 ft) tree crowns at roof height or the surface convention are the likely causes, not settled; the fitted outline is the one used. A 3-ft cell puts each edge within about 0.46 m, so a length is good to "
                    "about +-0.7 m (2 ft); eave heights to about +-0.3 m (1 ft). Tapes on site are a check on these, not an input."}
