"""The Rooftec Missoula office (2238 42nd St) through the precision pipeline: real inputs, hand-built topology.

Inputs (all public, committed or cached in the repo): the 2019 state 3-ft surface raster (tests/fixtures/mt/cache), and the City of
Missoula 2023-04-15 5 cm aerial crop (handoffs/precision-6in/inputs). Topology from the owner facts: a main gable block whose ridge runs
parallel to the street (east-west in roof axes) and a lower gable garage wing facing south that ties in with valleys, no wall flashing;
no solar panels; the 320 sq ft deck north of the house is not roof (it is not in the model).
The starting rectangles are read off the step-1 edge fits (image-plane, not lean-corrected) and the roof axis from the DSM plane
fits (13.46 degrees); the pipeline then re-fits everything.

`office_lines(...)` returns a list of records (value, plus-minus at 95%, label, provenance, meets-6-in) for the measure lane's mt_desk.
"""
import json
import math
import os

import numpy as np
from PIL import Image

from . import fit as F
from . import pipeline as P
from . import wings as WG

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", "..", ".."))
SKILL = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
ORTHO_DIR = os.path.join(REPO, "handoffs", "precision-6in", "inputs")
MERC_ORIGIN = 20037508.342787
MERC_RES0 = 156543.033928
FT = 3.280839895
GRID_TO_GROUND = 1.000754     # EPSG:6514 grid-to-ground (0.999398 x 0.999848) inverted: lengths are ground lengths
GUTTER_IN, GUTTER_SIGMA_IN = 5.0, 1.5      # lip beyond the drip edge: a prior from the street photos and the roof-history lane, not measured
K_CAL_PROVISIONAL = 4.9      # kFor95 of the first 12-house answer-key gate (printed sigma covered 72% of the real errors); replaced when the 24-house gate lands
THETA_DEG = -13.46            # roof axis (ridge direction) from the DSM plane fits, as angle from east, counter-clockwise
LABEL_SOURCE = ("Aerial: City of Missoula 2023-04-15 (5 cm). Surface model: Montana State Library lidar 2019 (3-ft). "
                "Footprint and parcel: Montana State Library. Not a survey.")


def load_inputs(cache_root=None):
    """Returns dict(dsm, ortho, frame, theta, wings0, fixed, step1)."""
    from .. import study
    cache_root = cache_root or os.path.join(SKILL, "tests", "fixtures", "mt", "cache")
    d = study.gather_office(cache_root)
    Z = d["Z"].astype(float)
    dsm = {"X": d["X"], "Y": d["Y"], "Z": Z, "cell": 0.9144}
    meta = json.load(open(os.path.join(ORTHO_DIR, "ortho2023_office_crop.json")))
    img = np.array(Image.open(os.path.join(ORTHO_DIR, "ortho2023_office_crop.jpg")).convert("L"), float)
    frame = d["frame"]
    res = MERC_RES0 / 2 ** meta["tileLevel"]
    gx0 = (meta["mosaicTileCol0"] * 256 + meta["cropOriginMosaicPx"][0])
    gy0 = (meta["mosaicTileRow0"] * 256 + meta["cropOriginMosaicPx"][1])
    mx_left, my_top = gx0 * res - MERC_ORIGIN, MERC_ORIGIN - gy0 * res
    x0, y0 = frame.from_merc(mx_left, my_top)
    mpp = res / frame.merc_k
    # ellipsoid scale (advisor): per z21 pixel the ground size is 0.10232/2 m east-west and 0.10200/2 m north-south, not the sphere's 0.05107.
    # Resample the rows so both axes are 0.05116 m/px.
    mpp_ew, mpp_ns = 0.10232 / 2, 0.10200 / 2
    ny = img.shape[0]
    new_ny = int(round(ny * mpp_ns / mpp_ew))
    rows = (np.arange(new_ny) + 0.5) * (ny / new_ny)
    cols = np.arange(img.shape[1]) + 0.5
    CC, RR = np.meshgrid(cols, rows)
    img = F.E.bilinear(img, CC, RR)
    ortho = F.Ortho(img, float(mpp_ew), float(x0), float(y0))
    step1 = json.load(open(os.path.join(REPO, "handoffs", "precision-6in", "step1_office_edges.json")))
    theta = math.radians(THETA_DEG)
    # lean from the east gable kink (step 1), converted from image axes (y down) to local axes (y up)
    L1 = step1["lean"]["vectorImagePerM"]
    L0 = np.array([L1[0], -L1[1]])
    R0 = np.array([0.8, 0.0])      # measured DSM-to-aerial offset (aerial east of the DSM frame); the start model is put in the DSM frame
    wings0, fixed = initial_wings(ortho, step1, theta, L0, R0=R0)
    return {"dsm": dsm, "ortho": ortho, "frame": frame, "theta": theta, "wings0": wings0, "fixed": fixed, "step1": step1, "ground": d["ground"], "L0": L0, "R0": R0}


def initial_wings(ortho, step1, theta, L0=(0.0, 0.0), he=2.9, R0=(0.0, 0.0)):
    """Starting rectangles from the step-1 corners (image plane): main block and garage wing in roof axes."""
    C = step1["corners"]

    def uv(name):
        c = C[name]
        x, y = ortho.metric(np.array([c["xPx"], c["yPx"]]))
        # these corners are eave corners seen at eave height: take the lean out (the aerial puts them he * L away from the ground)
        return F.to_roof(theta, x - he * L0[0] - R0[0], y - he * L0[1] - R0[1])

    nw, ne, e3, gne, gse, gsw, j7, sw = (uv(k) for k in ("W2^N", "N^E1", "E2^GN", "GN^GE", "GE^GS1", "GS2^GW", "GW^S", "S^W1"))
    u0 = 0.5 * (nw[0] + sw[0])
    u1 = 0.5 * (ne[0] + e3[0])
    v1 = 0.5 * (nw[1] + ne[1])
    v0 = 0.5 * (sw[1] + j7[1])
    main = WG.Wing(u0, u1, v0, v1, 2.9, 0.32, axis="u")
    g_u0 = 0.5 * (gsw[0] + j7[0])
    g_u1 = 0.5 * (gse[0] + gne[0])
    g_v0 = 0.5 * (gse[1] + gsw[1])
    g_v1 = 0.5 * (e3[1] + gne[1])
    gar = WG.Wing(g_u0, g_u1, g_v0, g_v1, 2.9, 0.32, axis="v")
    return [main, gar], set()


def run(cache_root=None, log=None):
    inp = load_inputs(cache_root)
    r = P.measure(inp["wings0"], inp["theta"], inp["fixed"], inp["dsm"], inp["ortho"], log=log,
                  register_cands=[(inp["L0"], inp["R0"]), (inp["L0"], inp["R0"] + [0.3, 0.0]), (inp["L0"], inp["R0"] - [0.3, 0.0])], reject_non_roof=True)
    r["inputs"] = inp
    return r


def office_lines(result=None, cache_root=None, target_m=0.1524, k_cal=K_CAL_PROVISIONAL, log=None, max_chi2=3.0):
    """Records for the measure lane: one per roof line and per plan dimension.
    Each: dict(id, type, kind 'line'|'plan', valueM, valueFt, plusMinus95M, plusMinus95Ft, label, meets6in, source, provenance, flags).
    Label rule (owner): only Measured gets a price, and nothing here is Measured until a tape or gauge confirms it; the fitted lines
    are Inferred (a model fitted to lidar and imagery). The +- is 1.96 sigma times `k_cal` (the factor the answer-key gate needs for 95%
    coverage; see gate results). Unknown is never zero: a line the fit could not form is absent, not 0."""
    r = result or run(cache_root, log=log)
    ws = r["wings"]
    out = []
    if r["chi2"] > max_chi2:
        # the fit does not agree with its own inputs: print no numbers (unknown is never zero, and a wrong number with a small +- is worse)
        return [{"id": "office", "type": "all", "kind": "status", "valueM": None, "valueFt": None, "plusMinus95M": None, "plusMinus95Ft": None, "label": None,
                 "meets6in": False, "source": LABEL_SOURCE, "provenance": {"chi2": float(r["chi2"]), "maxChi2": max_chi2},
                 "flags": ["fit-rejected", "chi2-too-high"], "note": "joint fit residuals are %.0f times what the inputs allow; no line is reported" % r["chi2"]}]
    for k, ln in sorted(r["lines"].items()):
        v = r["lengths"][k] * GRID_TO_GROUND
        gut = 0.0
        if ln["type"] == "rake" and (k.startswith("rake:W0.") or k.startswith("rake:W1.B")):
            # the aerial edge on the north, main south and garage east eaves is the OUTER LIP of a gutter (roof-history lane), 5 +- 1.5 in
            # beyond the drip edge: the eave end of these rakes is that much too long in the aerial's reading
            gut = GUTTER_IN * 0.0254 * math.sqrt(1.0 + float(r["wings"][0].ta) ** 2)
        sg = r["sigma"].get(k, float("nan"))
        pm = 1.96 * k_cal * sg
        if gut:
            pm = math.hypot(pm, 1.96 * GUTTER_SIGMA_IN * 0.0254 * math.sqrt(1.0 + float(r["wings"][0].ta) ** 2))
        out.append({"id": k, "type": ln["type"], "kind": "line", "valueM": v - gut, "valueFt": (v - gut) * FT, "valueLipFt": v * FT, "gutterPriorM": gut,
                    "plusMinus95M": pm, "plusMinus95Ft": pm * FT,
                    "label": "Inferred", "meets6in": bool(pm <= target_m), "source": LABEL_SOURCE,
                    "provenance": {"method": "joint fit of a 2-wing roof model to the 3-ft DSM and the 5 cm aerial edges, lean from the gable kinks",
                                   "aerial": "City of Missoula 2023-04-15", "lidar": "Montana 2019 3-ft DSM", "lean": [float(x) for x in r["L"]],
                                   "chi2": float(r["chi2"]), "answerKeyChecked": "synthetic houses only, not this roof (no tape yet)"},
                    "flags": ["topology-by-hand", "no-tape"] + (["wall-line-unverified"] if ln["type"] == "wall" else [])})
    for k, v in sorted(r["plan"].items()):
        sg = r["planSigma"].get(k, float("nan"))
        pm = 1.96 * k_cal * sg
        out.append({"id": k, "type": "plan", "kind": "plan", "valueM": v, "valueFt": v * FT, "plusMinus95M": pm, "plusMinus95Ft": pm * FT, "label": "Inferred",
                    "meets6in": bool(pm <= target_m), "source": LABEL_SOURCE, "provenance": {"method": "same fit"}, "flags": ["topology-by-hand", "no-tape"]})
    return out
