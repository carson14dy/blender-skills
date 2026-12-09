"""Field confirm for a Missoula desk estimate: pitch-gauge readings and two tape lengths in, new area and lines out.

This is the reference implementation of what the studio's `measure.js` does in the browser; both read the same
roof.json and must give the same numbers (tests/test_missoula_field.py writes a fixture the studio's node test reads).

Rules (all in plan view first, heights after). Warnings never block: a reading that disagrees with the 2019 survey is applied
and raised as a CONFLICT (more than 3 sigma), because the owner's entry overrides the fit.
1. Each main face's gauge reading (inches of rise per 12 in. of run) replaces its raster pitch. Faces with no
   reading keep the raster pitch.
2. The two tapes (an eave or a rake each) rescale the outline: the first tape sets the scale along its own edge,
   the second sets the scale across it. A rake tape is a length along the slope, so it is turned into a plan
   length with the new pitch before it is used. The outline is scaled about its centre; a scale outside 0.7 to
   1.3 is refused (almost certainly the wrong edge was taped).
3. Every face keeps its eave line and tilts about it to its new pitch, facing perpendicular to its contour lines.
4. Area = plan area / cos(pitch). A line's length = its plan length times sqrt(1 + s^2), where s is the rise per
   run along it: 0 for an eave, ridge or level top, the mean over its two faces for a hip, valley or rake.
"""
import math


FT_M = 0.3048
SCALE_MIN, SCALE_MAX = 0.5, 2.0          # sanity limit only: outside it the tape is ignored (a warning, never a block)
GAUGE_SIGMA_IN12 = 0.25                  # accuracy budget: a pitch gauge reading, 1 sigma, inches per 12
DSM_SIGMA_FLOOR_IN12 = 0.30              # a plane fitted to the 3-ft raster is good to about 0.3 in 12 (plan section 4.1)
TAPE_SIGMA_M = 0.01                      # a tape length, 1 sigma (budget: 0.5 to 2 cm)
OUTLINE_SIGMA_M = 0.15                   # the desk outline, 1 sigma (0.30 m is two sigma)
OUTLINE_AFTER_TAPES_M = 0.10             # outline edges nobody taped, 2 sigma, after the two tapes fixed the scale
CONFLICT_SIGMAS = 3.0
LEVEL_TYPES = ("eave", "ridge", "top", "headwall")


def _shoelace(poly):
    a = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i][0], poly[i][1]
        x2, y2 = poly[(i + 1) % len(poly)][0], poly[(i + 1) % len(poly)][1]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


def hypot2(v):
    return math.hypot(v[0], v[1])


def _unit(v):
    n = math.hypot(v[0], v[1])
    return (v[0] / n, v[1] / n) if n > 1e-12 else (0.0, 0.0)


def _down(az_deg):
    r = math.radians(az_deg)
    return (math.sin(r), math.cos(r))


def pitch_from_in12(x):
    return math.degrees(math.atan(x / 12.0))


def recompute(doc, gauges, tapes):
    """doc: roof.json dict. gauges: {planeId: inches per 12}. tapes: [{'edgeId': id, 'lengthFt': ft}] (two).
    Returns dict(planes, edges, totals, scale, warnings, complete)."""
    planes = {p["id"]: p for p in doc["planes"]}
    edges = {e["id"]: e for e in doc["edges"]}
    warnings = []
    conflicts = []
    # 1. pitches
    pitch = {}
    for pid, p in planes.items():
        g = gauges.get(pid, gauges.get(str(pid)))
        pitch[pid] = pitch_from_in12(float(g)) if g not in (None, "") else p["pitchDeg"]
    # downslope unit vectors from the original azimuth (flat planes have none)
    d0 = {pid: (_down(p["azimuthDeg"]) if p.get("azimuthDeg") is not None else None) for pid, p in planes.items()}

    # 2. plan scale from the tapes
    S = ((1.0, 0.0), (0.0, 1.0))
    sc = {"s1": 1.0, "s2": 1.0, "applied": False}
    uA = None
    if len(tapes) >= 2:
        eA, eB = edges[tapes[0]["edgeId"]], edges[tapes[1]["edgeId"]]

        def plan_target(e, ft):
            L = ft * FT_M
            if e["type"] in LEVEL_TYPES:
                return L
            u = _unit((e["b"][0] - e["a"][0], e["b"][1] - e["a"][1]))
            ss = [math.tan(math.radians(pitch[q])) * abs(d0[q][0] * u[0] + d0[q][1] * u[1]) for q in e["planes"] if d0.get(q)]
            s = sum(ss) / len(ss) if ss else 0.0
            return L / math.sqrt(1 + s * s)
        vA = (eA["b"][0] - eA["a"][0], eA["b"][1] - eA["a"][1])
        vB = (eB["b"][0] - eB["a"][0], eB["b"][1] - eB["a"][1])
        tA, tB = plan_target(eA, tapes[0]["lengthFt"]), plan_target(eB, tapes[1]["lengthFt"])
        uA = _unit(vA)
        uP = (-uA[1], uA[0])
        s1 = tA / math.hypot(*vA)
        bA, bP = vB[0] * uA[0] + vB[1] * uA[1], vB[0] * uP[0] + vB[1] * uP[1]
        if abs(bP) < 0.5 * math.hypot(*vB):
            warnings.append("The two taped edges run nearly the same way, so the scale across the roof could not be set; it is taken equal to the first.")
            s2 = s1
        else:
            s2 = math.sqrt(max(tB * tB - (s1 * bA) ** 2, 0.0)) / abs(bP)
        if not (SCALE_MIN <= s1 <= SCALE_MAX and SCALE_MIN <= s2 <= SCALE_MAX):
            warnings.append("A taped length is far from the model (scale %.2f along, %.2f across): check that the right edge was taped. The tapes were not used to rescale the outline." % (s1, s2))
            s1 = s2 = 1.0
        else:
            sc["applied"] = True
            for k, (L, sx) in enumerate(((hypot2(vA), s1), (hypot2(vB), s2))):
                sig = OUTLINE_SIGMA_M / max(L, 1e-9)
                if abs(sx - 1.0) > CONFLICT_SIGMAS * sig:
                    conflicts.append({"what": "tape %d" % (k + 1), "scale": sx, "limit": CONFLICT_SIGMAS * sig,
                                      "text": "Tape %d is %.1f%% away from the model; the desk outline is good to about %.1f%% there (3 sigma %.1f%%). Applied as typed; check the taped edge." % (k + 1, 100 * (sx - 1), 100 * sig, 300 * sig)})
        sc.update(s1=s1, s2=s2)
        # M = R^T diag(s1, s2) R with R = rows (uA, uP)
        S = ((s1 * uA[0] * uA[0] + s2 * uP[0] * uP[0], s1 * uA[0] * uA[1] + s2 * uP[0] * uP[1]),
             (s1 * uA[0] * uA[1] + s2 * uP[0] * uP[1], s1 * uA[1] * uA[1] + s2 * uP[1] * uP[1]))
    pts = [c for p in planes.values() for c in p["polygon"]]
    cx = sum(c[0] for c in pts) / len(pts)
    cy = sum(c[1] for c in pts) / len(pts)

    def mp(x, y):
        dx, dy = x - cx, y - cy
        return (cx + S[0][0] * dx + S[0][1] * dy, cy + S[1][0] * dx + S[1][1] * dy)

    def mv(v):
        return (S[0][0] * v[0] + S[0][1] * v[1], S[1][0] * v[0] + S[1][1] * v[1])

    # 3. new downslope direction: perpendicular to the mapped contour direction, on the side of the mapped downslope
    d1 = {}
    for pid, d in d0.items():
        if d is None:
            d1[pid] = None
            continue
        c = mv((-d[1], d[0]))
        n = _unit((-c[1], c[0]))
        mdv = mv(d)
        if n[0] * mdv[0] + n[1] * mdv[1] < 0:
            n = (-n[0], -n[1])
        d1[pid] = n
    # 4. heights, area
    zkey = {}
    new_planes = []
    for pid, p in planes.items():
        poly = [mp(c[0], c[1]) for c in p["polygon"]]
        z_old = [c[2] for c in p["polygon"]]
        k0 = min(range(len(poly)), key=lambda i: z_old[i])
        t = math.tan(math.radians(pitch[pid]))
        z = []
        for i, (x, y) in enumerate(poly):
            if d1[pid] is None:
                z.append(z_old[k0])
            else:
                z.append(z_old[k0] - t * ((x - poly[k0][0]) * d1[pid][0] + (y - poly[k0][1]) * d1[pid][1]))
        plan_area = _shoelace(poly) - sum(_shoelace([mp(c[0], c[1]) for c in h]) for h in p.get("holes", []))
        area = plan_area / math.cos(math.radians(pitch[pid]))
        new_planes.append({"id": pid, "pitchDeg": pitch[pid], "pitchIn12": 12 * math.tan(math.radians(pitch[pid])),
                           "azimuthDeg": None if d1[pid] is None else math.degrees(math.atan2(d1[pid][0], d1[pid][1])) % 360.0,
                           "planAreaM2": plan_area, "areaM2": area, "polygon": [[x, y, zz] for (x, y), zz in zip(poly, z)],
                           "gauged": gauges.get(pid, gauges.get(str(pid))) not in (None, "")})
        for c, zz, (x, y) in zip(p["polygon"], z, poly):
            zkey.setdefault((round(c[0], 3), round(c[1], 3), round(c[2], 3)), []).append(zz)
    zavg = {k: sum(v) / len(v) for k, v in zkey.items()}
    for np_, p in zip(new_planes, planes.values()):
        for c_new, c_old in zip(np_["polygon"], p["polygon"]):
            c_new[2] = zavg[(round(c_old[0], 3), round(c_old[1], 3), round(c_old[2], 3))]
    # 5. lines
    new_edges = []
    tot = {t: 0.0 for t in ("ridge", "hip", "valley", "eave", "rake", "step_flashing", "headwall", "top")}
    for eid, e in edges.items():
        a, b = mp(e["a"][0], e["a"][1]), mp(e["b"][0], e["b"][1])
        plan = math.hypot(b[0] - a[0], b[1] - a[1])
        u = _unit((b[0] - a[0], b[1] - a[1]))
        if e["type"] in LEVEL_TYPES:
            s = 0.0
        else:
            ss = [math.tan(math.radians(pitch[q])) * abs(d1[q][0] * u[0] + d1[q][1] * u[1]) for q in e["planes"] if d1.get(q)]
            s = sum(ss) / len(ss) if ss else 0.0
        L = plan * math.sqrt(1 + s * s)
        tot[e["type"]] += L
        new_edges.append({"id": eid, "type": e["type"], "lengthM": L, "a": [a[0], a[1]], "b": [b[0], b[1]], "planes": e["planes"]})
    area = sum(p["areaM2"] for p in new_planes)
    totals = {"areaM2": area, "areaFt2": area / (FT_M * FT_M), "squares": area / (FT_M * FT_M) / 100.0,
              "planAreaM2": sum(p["planAreaM2"] for p in new_planes),
              "eaveM": tot["eave"], "rakeM": tot["rake"], "ridgeM": tot["ridge"], "hipM": tot["hip"], "valleyM": tot["valley"],
              "stepFlashingM": tot["step_flashing"], "headwallM": tot["headwall"]}
    need = [f["planeId"] for f in doc.get("fieldConfirm", {}).get("faces", [])]
    complete = all(gauges.get(pid, gauges.get(str(pid))) not in (None, "") for pid in need) and len(tapes) >= 2 and sc["applied"]
    # fusion: the gauge and the DSM fit are two observations of one pitch; the owner's reading overrides (it is the working value)
    # and the pair gives the cross-check, the post-fit sigma and the conflict test
    fused = {}
    for pid, p in planes.items():
        if not any(np_["id"] == pid and np_["gauged"] for np_ in new_planes):
            continue
        d_in12 = p["pitchIn12"]
        se = (p.get("pitchFit") or {}).get("pitchSeDeg")
        sd = max(DSM_SIGMA_FLOOR_IN12, 12.0 * (1 + math.tan(math.radians(p["pitchDeg"])) ** 2) * math.radians(2.0 * se) if se else 0.0)
        g = float(gauges.get(pid, gauges.get(str(pid))))
        w1, w2 = 1.0 / GAUGE_SIGMA_IN12 ** 2, 1.0 / sd ** 2
        fused[pid] = {"gaugeIn12": g, "dsmIn12": d_in12, "dsmSigmaIn12": sd, "gaugeSigmaIn12": GAUGE_SIGMA_IN12,
                      "fusedIn12": (g * w1 + d_in12 * w2) / (w1 + w2), "fusedSigmaIn12": math.sqrt(1.0 / (w1 + w2))}
        lim = CONFLICT_SIGMAS * math.hypot(GAUGE_SIGMA_IN12, sd)
        if abs(g - d_in12) > lim:
            conflicts.append({"what": "face %d" % (pid + 1), "planeId": pid, "gauge": g, "dsm": d_in12, "limit": lim,
                              "text": "Face %d: gauge %.2f in 12 against %.2f from the 2019 survey, %.2f apart (3 sigma is %.2f). Applied as read; check the gauge and the face." % (pid + 1, g, d_in12, abs(g - d_in12), lim)})
    plan_total = sum(p["planAreaM2"] for p in new_planes)
    open_m = sum(e["lengthM"] if e["type"] in ("eave",) else math.hypot(e["b"][0] - e["a"][0], e["b"][1] - e["a"][1]) for e in new_edges if e["type"] in ("eave", "rake", "top"))
    outline_pct = 100.0 * open_m * OUTLINE_AFTER_TAPES_M / plan_total if sc["applied"] else 100.0 * open_m * 0.30 / plan_total
    pitch_pct = 0.0
    per_plane = []
    for np_, p in zip(new_planes, planes.values()):
        if np_["gauged"]:
            pm_in12, src = 2.0 * GAUGE_SIGMA_IN12, "gauge"
        else:
            se = (p.get("pitchFit") or {}).get("pitchSeDeg") or 0.0
            tol = max(1.0, 2.0 * se)
            if ((p.get("pitchFit") or {}).get("cells") or 0) < 30:
                tol = max(tol, math.degrees(0.5 / 12.0 / (1.0 + (np_["pitchIn12"] / 12.0) ** 2)))
            pm_in12, src = 12.0 * (1 + math.tan(math.radians(np_["pitchDeg"])) ** 2) * math.radians(tol), "desk"
        dth = pm_in12 / 12.0 / (1 + (np_["pitchIn12"] / 12.0) ** 2)
        pitch_pct += np_["areaM2"] * math.tan(math.radians(np_["pitchDeg"])) * dth
        per_plane.append({"id": np_["id"], "pitchPmIn12": pm_in12, "source": src})
    pitch_pct = 100.0 * pitch_pct / max(area, 1e-9)
    area_pct = math.hypot(outline_pct, pitch_pct)
    uncertainty = {"areaPct": area_pct, "outlinePct": outline_pct, "pitchPct": pitch_pct, "areaSquaresPm": totals["squares"] * area_pct / 100.0,
                   "perPlane": per_plane, "tapeSigmaM": TAPE_SIGMA_M,
                   "linePmM": {t: math.sqrt(max(1, sum(1 for e in new_edges if e["type"] == t))) * 0.14 for t in ("eave", "rake", "ridge", "hip", "valley")}}
    lows = [np_["id"] for np_ in new_planes if 2.0 <= np_["pitchIn12"] < 4.0]
    steep_unknown = [np_["id"] for np_, u in zip(new_planes, per_plane) if abs(np_["pitchIn12"] - 7.0) <= u["pitchPmIn12"]]
    rules = {"lowSlopeUnderlayment": bool(lows), "lowSlopePlanes": lows, "steepChargeUnknown": steep_unknown,
             "steepCharge": [np_["id"] for np_, u in zip(new_planes, per_plane) if np_["pitchIn12"] - u["pitchPmIn12"] > 7.0]}
    return {"planes": new_planes, "edges": new_edges, "totals": totals, "scale": sc, "warnings": warnings, "conflicts": conflicts,
            "fused": fused, "uncertainty": uncertainty, "rules": rules, "complete": complete}


# One rule for what may be priced (coordinator, 2026-12-09), same as `TOLERANCE` / `toleranceFor` in js/measure.js: a quantity is Measured, and so
# priceable, when its plus-minus meets a tolerance from any source (a tape, or a precision method checked against answer keys). Area within 3%; a line
# within 6 in or 2% of its total, whichever is larger; a pitch from a gauge or a checked method within 0.25 in 12.
TOLERANCE = {"areaPct": 3.0, "lineInches": 6.0, "linePct": 2.0, "pitchIn12": 0.25}


def tolerance_for(quantity_id, total_m=None):
    """Tolerance in percent for 'slopedArea' or a 'line-*' id with its total length in metres."""
    if quantity_id == "slopedArea":
        return TOLERANCE["areaPct"]
    m = TOLERANCE["lineInches"] * 0.0254
    return max(TOLERANCE["linePct"], 100.0 * m / total_m) if total_m and total_m > 0 else TOLERANCE["linePct"]


def meets_tolerance(quantity_id, pct, total_m=None):
    return pct is not None and pct <= tolerance_for(quantity_id, total_m)

