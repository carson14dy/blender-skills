#!/usr/bin/env python3
"""Step 1: roof edges of the Rooftec Missoula office on the 2023 City of Missoula 5 cm aerial, each edge one straight line fitted
by least squares over all its gradient pixels; corners as line intersections; Monte Carlo spread; lean from the gable kinks.

    python3 step1_office_edges.py            # offline, uses inputs/ortho2023_office_crop.jpg; writes step1_office_edges.{json,md}, step1_overlay.jpg

Lengths here are IMAGE-PLANE lengths. A leaning (non-true) ortho only keeps the length of a line whose two ends are at the same
height (eaves); rakes and anything that climbs are not corrected in this step (step 2 does it, from DSM heights and the lean
fitted below). Nothing here is a measurement of a tape-checked roof: the sigma is modelled (see SIGMA_SYS_PX) and has not been
compared with a tape.
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".claude", "skills", "rooftec-roof-measure", "scripts"))

from PIL import Image, ImageDraw  # noqa: E402

from roofmeasure.precision import edgefit as E, outline as O  # noqa: E402

M_PER_PX = 0.05107                 # ground metres per pixel of the z21 tiles at 46.83 N
FT = 3.280839895
SIGMA_SYS_PX = 1.0                 # ASSUMED, not validated: 1 px (5 cm) of position error per edge that the scatter cannot show
SIGMA_SYS_WEAK_PX = 4.0            # the west rake: only a short lit strip is visible
TAN_PITCH = {"main": math.tan(math.radians(17.66)), "garageW": math.tan(math.radians(17.67)), "garageE": math.tan(math.radians(16.42))}
SEEDS_MOSAIC = [[220, 207], [527, 278], [487, 443], [574, 470], [537, 622], [362, 580], [380, 458], [181, 405]]  # alt-sources trace, 8 corners
CROP_ORIGIN = (520, 520)
SEED_SHIFT = (371, 379)
LEAN_EDGES = ("E", "GS")          # gables used for the lean; W is shown but left out: its colour-mix edge is noisy (3 px rms) and its kink has the wrong sign for the lean the east rake shows
LDA_EDGES = ("W",)                # edges fitted on their best colour mix (the west rake is brown ground against blue-grey roof)
NAMES = ["N", "E", "GN", "GE", "GS", "GW", "S", "W"]
POL = [-1, 1, 1, 1, -1, -1, -1, -1]      # sign of d(brightness)/d(normal into the roof); chosen with the zoomed image in view
BAND = [6, 8, 8, 8, 8, 8, 8, 8]
HINGE = [False, True, False, False, True, False, False, True]   # gable rakes: E (main, east), GS (garage, south end), W (main, west)
LABEL = {"N": "main north eave", "E": "main east rake (2 pieces)", "GN": "garage north end edge", "GE": "garage east eave", "GS": "garage south gable (2 pieces)",
         "GW": "garage west eave", "S": "main south eave", "W": "main west rake (2 pieces)"}


def specs():
    out = []
    for n, p, b, h in zip(NAMES, POL, BAND, HINGE):
        out.append({"name": n, "polarity": p, "band": b, "hinge": h, "sigma_sys_px": SIGMA_SYS_PX, "channel": "lda" if n in LDA_EDGES else "gray"})
    return out


def run(img_path=None, k=4000, seed=1):
    img_path = img_path or os.path.join(HERE, "inputs", "ortho2023_office_crop.jpg")
    rgb = np.array(Image.open(img_path).convert("RGB"))
    gray = E.to_gray(rgb)
    seeds = np.array(SEEDS_MOSAIC, float) + np.array(SEED_SHIFT, float) - np.array(CROP_ORIGIN, float)
    sp = specs()
    res = O.fit_outline(gray, seeds, sp, rgb=rgb)
    ring = O.ring_of_lines(sp, res)
    draws, hinge_s = O.line_draws(res, sp, k=k, seed=seed)
    C = O.ring_corners(draws, ring)                       # (k, m, 2) pixels
    return gray, sp, res, ring, draws, C


def lean_from_kinks(res):
    """L . n_i from each hinged gable: kink = b2 - b1 = (m2 - m1) L.n, with the roof rising at m1 then falling at m2 along the rake.
    Returns (L vector in image pixels per metre of height (x right, y down), its covariance, rows)."""
    rows = []
    den = {"E": 2 * TAN_PITCH["main"], "W": 2 * TAN_PITCH["main"], "GS": TAN_PITCH["garageE"] + TAN_PITCH["garageW"]}
    for nm, h in res["hinges"].items():
        if h is None:
            continue
        f = res["fits"][nm]
        # gain below 3 means the second piece is not significant: kept out of the lean
        ln = -h["kink"] / den[nm]
        sg = h["kinkSigma"] / den[nm]
        rows.append({"edge": nm, "n": f["n"].tolist(), "LdotN": ln, "sigma": sg, "gain": h["gain"], "kinkDeg": math.degrees(math.atan(h["kink"])),
                     "hingeFromStartM": (h["sk"] - f["s0"]) * M_PER_PX})
    use = [r for r in rows if r["edge"] in LEAN_EDGES]
    if len(use) >= 2:
        A = np.array([r["n"] for r in use]) / np.array([[r["sigma"]] for r in use])
        b = np.array([r["LdotN"] for r in use]) / np.array([r["sigma"] for r in use])
        cov = np.linalg.inv(A.T @ A)
        L = cov @ A.T @ b
        return L, cov, rows
    return None, None, rows


def main():
    gray, sp, res, ring, draws, C = run()
    L, Lcov, lean_rows = lean_from_kinks(res)
    m = len(ring)
    cname = {i: "%s^%s" % (ring[i - 1], ring[i]) for i in range(m)}
    out = {"image": "inputs/ortho2023_office_crop.jpg", "mPerPx": M_PER_PX, "sigmaSysPx": SIGMA_SYS_PX,
           "note": "image-plane, not lean-corrected; sigma is modelled, not checked against a tape", "edges": {}, "corners": {}, "lengths": {}, "lean": {}}
    for s_ in sp:
        nm = s_["name"]
        f = res["fits"][nm]
        out["edges"][nm] = {"what": LABEL[nm], "points": f["nInl"], "of": f["nPts"], "rmsPx": round(f["rmsPx"], 3), "corrFactor": round(f["tau"], 1),
                            "scatterSigmaPx": round(f["offsetSigmaPx"], 3), "sysSigmaPx": s_["sigma_sys_px"],
                            "hinge": None if res["hinges"][nm] is None else {k_: round(float(v), 4) for k_, v in res["hinges"][nm].items() if np.ndim(v) == 0}}
    for i in range(m):
        p = C[:, i, :]
        out["corners"][cname[i]] = {"xPx": round(float(p[:, 0].mean()), 2), "yPx": round(float(p[:, 1].mean()), 2),
                                    "sigmaXm": round(float(p[:, 0].std() * M_PER_PX), 3), "sigmaYm": round(float(p[:, 1].std() * M_PER_PX), 3)}
    cN0, cN1 = ring.index("N"), ring.index("N") + 1                       # corners (before N) and (before E1)
    pairs = {"main north eave (NW to NE)": (cN0, cN1),
             "garage north end edge": (ring.index("GN"), ring.index("GN") + 1),
             "garage east eave": (ring.index("GE"), ring.index("GE") + 1),
             "garage south end, eave corner to eave corner": (ring.index("GS1"), ring.index("GW")),
             "garage west eave": (ring.index("GW"), ring.index("S")),
             "main south eave (garage corner to SW)": (ring.index("S"), ring.index("W1"))}
    for nm, (i, j) in pairs.items():
        d = np.hypot(*(C[:, j, :] - C[:, i, :]).T) * M_PER_PX
        mean, sd = float(d.mean()), float(d.std())
        out["lengths"][nm] = {"meters": round(mean, 3), "feet": round(mean * FT, 2), "sigmaM": round(sd, 3), "sigmaFt": round(sd * FT, 2),
                              "ci95HalfFt": round(1.96 * sd * FT, 2), "within6in95": bool(1.96 * sd <= 0.1524), "note": "image plane; eave ends at equal height"}
    out["lean"] = {"rows": lean_rows}
    if L is not None:
        mag = float(np.hypot(*L))
        out["lean"].update({"vectorImagePerM": [round(float(L[0]), 4), round(float(L[1]), 4)], "sigma": [round(float(math.sqrt(Lcov[0, 0])), 4), round(float(math.sqrt(Lcov[1, 1])), 4)],
                            "tiltDeg": round(math.degrees(math.atan(mag)), 1),
                            "meaning": "a point h metres above the ground that the ortho put on the ground appears h * this vector away (x right/east, y down/south), so higher points shift east when x > 0",
                            "usedEdges": list(LEAN_EDGES), "needsSecondGable": False})
    else:
        r = [r for r in lean_rows if r["gain"] >= 3.0]
        if r:
            n = np.array(r[0]["n"])
            out["lean"].update({"onlyComponent": {"edge": r[0]["edge"], "LdotN": round(r[0]["LdotN"], 4), "sigma": round(r[0]["sigma"], 4), "normalImg": [round(float(n[0]), 3), round(float(n[1]), 3)]},
                                "needsSecondGable": True})
    json.dump(out, open(os.path.join(HERE, "step1_office_edges.json"), "w"), indent=1)
    # overlay
    im = Image.fromarray(np.stack([np.clip(gray, 0, 255).astype(np.uint8)] * 3, -1)).resize((gray.shape[1] * 2, gray.shape[0] * 2), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    for nm, f in res["fits"].items():
        for x, y in f["points"][::2]:
            d.ellipse((2 * x - 1, 2 * y - 1, 2 * x + 1, 2 * y + 1), fill=(255, 230, 0))
    for i in range(m):
        x, y = C[:, i, :].mean(0)
        d.ellipse((2 * x - 5, 2 * y - 5, 2 * x + 5, 2 * y + 5), outline=(255, 0, 0), width=2)
    im.save(os.path.join(HERE, "step1_overlay.jpg"), quality=88)
    # markdown
    L_ = ["# Step 1: office roof edges on the 2023 5 cm aerial", "",
          "Image-plane lengths. One straight line per edge, least squares over all gradient pixels; corners are line intersections; Monte Carlo (4,000 draws) over the line covariances plus an assumed %.1f px (%.1f cm) edge-definition error per edge (`sigma_sys`, not validated against a tape; 4 px on the west rake, which is only partly visible)." % (SIGMA_SYS_PX, SIGMA_SYS_PX * M_PER_PX * 100), "",
          "| Edge | points used | scatter rms (px) | along-edge correlation factor | scatter sigma (cm) |", "|---|---|---|---|---|"]
    for nm, e in out["edges"].items():
        L_.append("| %s | %d of %d | %.2f | %.1f | %.1f |" % (e["what"], e["points"], e["of"], e["rmsPx"], e["corrFactor"], e["scatterSigmaPx"] * M_PER_PX * 100))
    L_ += ["", "## Corner spread (1 sigma, metres, image x east / y south)", "", "| Corner (lines meeting) | x px | y px | sigma x (cm) | sigma y (cm) |", "|---|---|---|---|---|"]
    for nm, c in out["corners"].items():
        L_.append("| %s | %.1f | %.1f | %.1f | %.1f |" % (nm, c["xPx"], c["yPx"], c["sigmaXm"] * 100, c["sigmaYm"] * 100))
    L_ += ["", "## Eave and edge lengths, image plane", "", "| Line | length (ft) | 95% half-width (ft) | within 6 in at 95% |", "|---|---|---|---|"]
    for nm, l in out["lengths"].items():
        L_.append("| %s | %.2f | %.2f | %s |" % (nm, l["feet"], l["ci95HalfFt"], "yes" if l["within6in95"] else "NO"))
    L_ += ["", "## Lean of the ortho (from the gable kinks)", ""]
    for r in lean_rows:
        L_.append("- %s: kink %.1f deg at %.1f m from the start, gain %.1f, L.n = %.3f +- %.3f%s" % (r["edge"], r["kinkDeg"], r["hingeFromStartM"], r["gain"], r["LdotN"], r["sigma"], "" if r["edge"] in LEAN_EDGES else " (shown, not used in the lean)"))
    L_.append("")
    open(os.path.join(HERE, "step1_office_edges.md"), "w").write("\n".join(L_))
    print("\n".join(L_))


if __name__ == "__main__":
    main()
