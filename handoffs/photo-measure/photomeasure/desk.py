"""Desk-estimate comparables read from a roof.json (the measure lane's output), so photo readings can be set
against the same numbers the fusion uses. Nothing here is measured: every value says how it was derived."""
from __future__ import annotations

import json
import math
import os

FT = 0.3048
DSM_PITCH_SIGMA_FLOOR = 0.30      # rooftec-roof-measure mt_field.DSM_SIGMA_FLOOR_IN12: a plane on the 3-ft raster
OUTLINE_SIGMA_M = 0.15            # mt_field.OUTLINE_SIGMA_M: the desk outline edge, 1 sigma
HEIGHT_SIGMA_M = 0.30             # eave / ridge height above the lidar ground: a 3-ft cell mixes roof and ground
RAKE_OVERHANG_FT = (1.0, 0.4)     # assumed (nominal, sigma) when a wall width is derived from a drip-edge span
FASCIA_BOARD_FT = (0.5, 0.2)      # drip edge sits about one fascia board above the fascia's lower edge

DEFAULT_ROOF_JSON = os.path.normpath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", ".claude", "skills", "rooftec-roof-measure", "references", "office-example", "roof.json"))


def _angdiff(a, b):
    return abs((a - b + 180) % 360 - 180)


def load(path=None):
    with open(path or DEFAULT_ROOF_JSON) as f:
        return json.load(f)


def _dist(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def table(doc):
    """Desk comparables: list of dicts target/label/value/sigma/unit/basis/exact (exact = read straight from the desk)."""
    front = float((doc.get("givenFacts") or {}).get("frontFacesDeg", 180.0))
    planes = {p["id"]: p for p in doc["planes"]}
    sig = {q["id"]: q["sigma"] for q in doc.get("quantities", []) if q["id"].startswith("pitch-")}

    def pitch_sigma(ids):
        s = math.sqrt(sum(sig.get("pitch-%d" % i, DSM_PITCH_SIGMA_FLOOR) ** 2 for i in ids)) / len(ids)
        return max(s, DSM_PITCH_SIGMA_FLOOR)

    main = [i for i, p in planes.items() if p.get("azimuthDeg") is not None and min(_angdiff(p["azimuthDeg"], front), _angdiff(p["azimuthDeg"], front + 180)) < 45]
    gar = [i for i, p in planes.items() if p.get("azimuthDeg") is not None and i not in main]
    rows = []
    summ = doc["summary"]
    rows.append(dict(target="roof.pitch", label="roof pitch (headline)", value=summ["predominantPitchIn12"], sigma=0.2, unit="in12",
                     basis="summary.predominantPitchIn12; coordinator's stated 3.8 +- 0.2", exact=True))
    if main:
        v = sum(planes[i]["pitchIn12"] for i in main) / len(main)
        rows.append(dict(target="M.pitch", label="main roof pitch", value=v, sigma=pitch_sigma(main), unit="in12",
                         basis="planes %s (az %s) fitted to the 3-ft raster; sigma floor %.2f as in mt_field" % (main, [planes[i]["azimuthDeg"] for i in main], DSM_PITCH_SIGMA_FLOOR), exact=True))
    if gar:
        v = sum(planes[i]["pitchIn12"] for i in gar) / len(gar)
        rows.append(dict(target="G.pitch", label="garage gable roof pitch", value=v, sigma=pitch_sigma(gar), unit="in12",
                         basis="planes %s (az %s) fitted to the 3-ft raster" % (gar, [planes[i]["azimuthDeg"] for i in gar]), exact=True))
    # front eave of the main roof
    fp = min(main, key=lambda i: _angdiff(planes[i]["azimuthDeg"], front)) if main else None
    eaves = [e for e in doc["edges"] if e["type"] == "eave" and e["planes"] == [fp]] if fp is not None else []
    if eaves:
        z = sum((e["a"][2] + e["b"][2]) / 2 * _dist(e["a"], e["b"]) for e in eaves) / sum(_dist(e["a"], e["b"]) for e in eaves)
        rows.append(dict(target="M.eave_height", label="front eave (drip edge) height above grade", value=z / FT, sigma=HEIGHT_SIGMA_M / FT, unit="ft",
                         basis="eave edge(s) %s of plane %d, z above the lidar ground under the building" % ([e["id"] for e in eaves], fp), exact=True))
        L = sum(e["lengthFt"] for e in eaves)
        rows.append(dict(target="M.front_eave_length", label="front eave length, drip edge to drip edge", value=L, sigma=math.sqrt(2) * OUTLINE_SIGMA_M / FT * math.sqrt(len(eaves)), unit="ft",
                         basis="eave edge(s) %s (the part of the front eave the garage does not cover)" % [e["id"] for e in eaves], exact=True))
    # street-facing gable of the garage
    if gar:
        rakes = [e for e in doc["edges"] if e["type"] == "rake" and set(e["planes"]) <= set(gar)]
        ridge = next((e for e in doc["edges"] if e["type"] == "ridge" and set(e["planes"]) == set(gar)), None)
        if ridge and rakes:
            rd = (ridge["b"][0] - ridge["a"][0], ridge["b"][1] - ridge["a"][1])
            rn = math.hypot(*rd)
            # the rake pieces that run across the ridge (the gable end), the southern-most pair
            cross = [e for e in rakes if abs((e["b"][0] - e["a"][0]) * rd[0] + (e["b"][1] - e["a"][1]) * rd[1]) / (rn * max(_dist(e["a"], e["b"]), 1e-9)) < 0.45]
            if cross:
                # keep the end of the garage that faces the front (the one furthest toward `front`)
                fx, fy = math.sin(math.radians(front)), math.cos(math.radians(front))
                cross.sort(key=lambda e: -((e["a"][0] + e["b"][0]) / 2 * fx + (e["a"][1] + e["b"][1]) / 2 * fy))
                gable = [e for e in cross if abs(((e["a"][0] + e["b"][0]) / 2 - (cross[0]["a"][0] + cross[0]["b"][0]) / 2) * fx + ((e["a"][1] + e["b"][1]) / 2 - (cross[0]["a"][1] + cross[0]["b"][1]) / 2) * fy) < 2.0]
                pts = [e["a"] for e in gable] + [e["b"] for e in gable]
                ux, uy = -fy, fx                                # along the wall, to the right as seen from the street
                span = max(p[0] * ux + p[1] * uy for p in pts) - min(p[0] * ux + p[1] * uy for p in pts)
                rows.append(dict(target="G.span", label="garage gable span, drip edge to drip edge", value=span / FT, sigma=math.sqrt(2) * OUTLINE_SIGMA_M / FT, unit="ft",
                                 basis="rake edges %s, plan extent along the wall" % [e["id"] for e in gable], exact=True))
                w, sw = RAKE_OVERHANG_FT
                rows.append(dict(target="G.width", label="garage gable wall width (corner to corner)", value=span / FT - 2 * w, sigma=math.hypot(math.sqrt(2) * OUTLINE_SIGMA_M / FT, 2 * sw), unit="ft",
                                 basis="span minus two rake overhangs assumed %.1f +- %.1f ft (derived, loose)" % (w, sw), exact=False))
                apex = ridge["a"] if (ridge["a"][0] * fx + ridge["a"][1] * fy) > (ridge["b"][0] * fx + ridge["b"][1] * fy) else ridge["b"]
                xs = sorted(p[0] * ux + p[1] * uy for p in pts)
                frac = (apex[0] * ux + apex[1] * uy - xs[0]) / (xs[-1] - xs[0])
                rows.append(dict(target="G.apex_fraction", label="garage gable apex, fraction of the span from the left (street view)", value=frac, sigma=0.06, unit="fraction",
                                 basis="ridge end vs rake ends along the wall; sigma from 0.5 m on a 9 m span", exact=True))
                rows.append(dict(target="G.ridge_height", label="garage ridge height above grade", value=ridge["a"][2] / FT, sigma=HEIGHT_SIGMA_M / FT, unit="ft",
                                 basis="ridge edge %d z above the lidar ground" % ridge["id"], exact=True))
    mr = [e for e in doc["edges"] if e["type"] == "ridge" and set(e["planes"]) == set(main)]
    if mr:
        rows.append(dict(target="M.ridge_height", label="main ridge height above grade", value=mr[0]["a"][2] / FT, sigma=HEIGHT_SIGMA_M / FT, unit="ft",
                         basis="ridge edge %d z above the lidar ground" % mr[0]["id"], exact=True))
    rows.append(dict(target="M.eave_overhang", label="eave overhang depth (assumed by the desk)", value=float(summ["areaRange"]["underOverhang"]["assumedOverhangIn"]) / 12.0, sigma=0.33, unit="ft",
                     basis="assumed 12 in in the desk estimate; not measured by anything", exact=False))
    return rows


def by_target(doc):
    return {r["target"]: r for r in table(doc)}
