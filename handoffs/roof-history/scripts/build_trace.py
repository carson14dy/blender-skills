#!/usr/bin/env python3
"""Fit file + outline config -> one epoch's trace as GeoJSON (EPSG:6514) with per-vertex and per-edge uncertainty.

    python3 build_trace.py office/lines/outline_2023.json --out office/traces/city-2023-04-15.geojson

The config names the fit file, the heights file, the vertex list (vertex = intersection of two fitted lines) and the lean
settings. Coordinates in the file are EPSG:6514 (NAD83(2011) / Montana, metres: easting, northing). Each vertex also carries
local metres (x true east, y true north from the state address point) because the reconcile tool works in that frame.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import geo  # noqa: E402
import outline as ol  # noqa: E402

CRS = {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::6514"}}
LABEL = "Draft"
RELIABLE_RMS_PX = 1.2         # a line with larger along-edge scatter (shadow, trees) is flagged and gets a wider sigma


def build(cfg, base_dir):
    fit = json.load(open(os.path.join(base_dir, cfg["fit"])))
    heights = json.load(open(os.path.join(base_dir, cfg["heights"])))
    hs = {k: v["midM"] for k, v in heights["edges"].items()}      # height of each line at its mid point (offset is measured there)
    hs.update(cfg.get("heightOverrideM", {}))
    slopes = {k: v["slopePerM"] for k, v in heights["edges"].items()}
    with_polygon = cfg.get("polygon", True)       # check epochs (coarse imagery, some edges not found) keep only their fitted lines
    pairs = [tuple(v["lines"]) for v in cfg["vertices"]] if with_polygon else []
    names = sorted({k for p in pairs for k in p} | set(cfg.get("extraLines", [])))
    lines = ol.lines_from_fit(fit, names, hs)
    missing = [k for k in names if k not in lines]
    if missing:
        raise SystemExit("fit failed for %s" % missing)
    a_hat = tuple(cfg.get("leanAHat", [0.0, 0.0]))
    sig_a = tuple(cfg.get("leanSigmaA", [0.10, 0.10]))
    r = ol.propagate(lines, pairs, a_hat=a_hat, sigma_a=sig_a, n=cfg.get("mcSamples", 3000)) if with_polygon else None
    feats = []
    V = r["vertices"] if with_polygon else np.zeros((0, 2))
    vn = [v["name"] for v in cfg["vertices"]] if with_polygon else []
    gx, gy = geo.local_to_grid(V[:, 0], V[:, 1]) if with_polygon else ([], [])
    ring = [[float(gx[i]), float(gy[i])] for i in range(len(V))]
    if with_polygon:
        ring.append(ring[0])
    area_ft2 = r["area"] * ol.M2_TO_FT2 if with_polygon else 0.0
    if with_polygon:
      feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": {
        "kind": "roofOutline", "epoch": cfg["epoch"], "valueLabel": LABEL,
        "planAreaFt2": round(area_ft2, 0), "planAreaFt2Sd": round(r["areaSd"] * ol.M2_TO_FT2, 0),
        "planAreaM2": round(r["area"], 2), "planAreaM2Sd": round(r["areaSd"], 2),
        "perimeterFt": round(r["perimeter"] * ol.M_TO_FT, 1), "perimeterFtSd": round(r["perimeterSd"] * ol.M_TO_FT, 1),
        "leanAHat": list(a_hat), "leanSigmaA": list(sig_a), "leanApplied": any(abs(v) > 0 for v in a_hat),
        "complete": bool(all(lines[k]["rms_px"] <= RELIABLE_RMS_PX and lines[k]["coverage"] >= 0.6 for p_ in pairs for k in p_)),
        "unreliableLines": sorted({k for p_ in pairs for k in p_ if lines[k]["rms_px"] > RELIABLE_RMS_PX or lines[k]["coverage"] < 0.6}),
        "note": cfg.get("note", "")}})
    vsd = []
    for i, nm in enumerate(vn):
        c = r["vertexCov"][i]
        w, ev = np.linalg.eigh(c)
        sd = np.sqrt(np.maximum(w, 0))
        vsd.append(float(np.sqrt(np.trace(c))))
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(gx[i]), float(gy[i])]}, "properties": {
            "kind": "vertex", "name": nm, "localXY_m": [round(float(V[i, 0]), 3), round(float(V[i, 1]), 3)],
            "lines": list(pairs[i]), "reliable": bool(all(lines[k]["rms_px"] <= RELIABLE_RMS_PX and lines[k]["coverage"] >= 0.6 for k in pairs[i])),
            "sdEast_m": round(float(math.sqrt(c[0][0])), 3), "sdNorth_m": round(float(math.sqrt(c[1][1])), 3),
            "covLocal_m2": [[round(float(c[0][0]), 5), round(float(c[0][1]), 5)], [round(float(c[1][0]), 5), round(float(c[1][1]), 5)]],
            "sdMajor_m": round(float(sd[1]), 3), "sdMinor_m": round(float(sd[0]), 3), "valueLabel": LABEL}})
    for i, nm in enumerate(vn):
        j = (i + 1) % len(vn)
        feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[float(gx[i]), float(gy[i])], [float(gx[j]), float(gy[j])]]},
                      "properties": {"kind": "outlineEdge", "from": nm, "to": vn[j], "lengthFt": round(float(r["lengths"][i]) * ol.M_TO_FT, 1),
                                     "lengthFtSd": round(float(r["lengthsSd"][i]) * ol.M_TO_FT, 1), "lengthM": round(float(r["lengths"][i]), 3),
                                     "lengthMSd": round(float(r["lengthsSd"][i]), 3), "valueLabel": LABEL}})
    # every fitted line (outline lines and diagnostics) as a long segment with its own fit quality, for the precision lane
    fit_lines = {}
    all_names = [k for k, f in fit["edges"].items() if f.get("ok")]
    all_lines = ol.lines_from_fit(fit, all_names, hs, slopes=slopes)
    for k, l in all_lines.items():
        h = l["len_px"] / 2 * ol.frame_converter(fit.get("frame"))[1]
        a = l["p"] - l["u"] * h
        b = l["p"] + l["u"] * h
        ga = geo.local_to_grid(*a)
        gb = geo.local_to_grid(*b)
        fit_lines[k] = {"lengthSpanM": round(2 * h, 3), "offsetSePx": fit["edges"][k]["se_offset_px"], "angleSeDeg": fit["edges"][k]["se_angle_deg"],
                        "rmsPx": fit["edges"][k]["rms_px"], "inliers": fit["edges"][k]["n_inlier"], "profiles": fit["edges"][k]["n_profiles"],
                        "coverage": round(l["coverage"], 2), "heightAboveGroundM": round(l["h"], 2), "heightSlopePerM": round(l["s_h"], 3),
                        "localEnds_m": [[round(float(v), 3) for v in a], [round(float(v), 3) for v in b]]}
        feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[float(ga[0]), float(ga[1])], [float(gb[0]), float(gb[1])]]},
                      "properties": dict(kind="fittedLine", name=k, valueLabel=LABEL, **fit_lines[k])})
    meta = {"epoch": cfg["epoch"], "date": cfg.get("date"), "dateCertainty": cfg.get("dateCertainty"), "resolutionCm": cfg.get("resolutionCm"),
            "leaf": cfg.get("leaf"), "source": cfg.get("source"), "credit": cfg.get("credit"), "imageFrame": cfg.get("imageFrame", "City tile mosaic z21, ground 5.107 cm/px"), "groundMPerPx": ol.frame_converter(fit.get("frame"))[1],
            "usedInConsensus": cfg.get("usedInConsensus", True), "polygon": with_polygon,
            "georef": "local frame = state address point, aerial placed with the measure lane's Web Mercator datum shift; common georef sigma %.1f m" % ol.GEOREF_COMMON_M,
            "mcSamples": cfg.get("mcSamples", 3000), "uncertaintyModel": "fit se x%.0f, edge definition %.2f m per line, lean sigma_a %s with DSM heights +-%.1f m" % (
                ol.FIT_INFLATE, ol.SYS_OFF_M, list(sig_a), ol.H_SIGMA_M)}
    return {"type": "FeatureCollection", "crs": CRS, "name": cfg["epoch"], "metadata": meta, "features": feats}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    base = os.path.join(os.path.dirname(os.path.abspath(a.config)), "..", "..")
    cfg = json.load(open(a.config))
    gj = build(cfg, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(a.config)), "..")))
    json.dump(gj, open(a.out, "w"), indent=1)
    p = gj["features"][0]["properties"]
    if p.get("kind") == "roofOutline":
        print("%s: plan area %.0f +- %.0f ft2, perimeter %.1f +- %.1f ft" % (cfg["epoch"], p["planAreaFt2"], p["planAreaFt2Sd"], p["perimeterFt"], p["perimeterFtSd"]))
    else:
        print("%s: %d fitted lines (no polygon)" % (cfg["epoch"], len(gj["features"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
