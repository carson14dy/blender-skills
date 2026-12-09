"""Field confirm for a Missoula desk estimate: pitch-gauge readings and two tape lengths in, new area and lines out.

This is the reference implementation of what the studio's `measure.js` does in the browser; both read the same
roof.json and must give the same numbers (tests/test_missoula_field.py writes a fixture the studio's node test reads).

Rules (all in plan view first, heights after):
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
SCALE_MIN, SCALE_MAX = 0.7, 1.3
LEVEL_TYPES = ("eave", "ridge", "top", "headwall")


def _shoelace(poly):
    a = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i][0], poly[i][1]
        x2, y2 = poly[(i + 1) % len(poly)][0], poly[(i + 1) % len(poly)][1]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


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
            warnings.append("A taped length is more than 30%% away from the model (scale %.2f along, %.2f across): check that the right edge was taped. The outline was not rescaled." % (s1, s2))
            s1 = s2 = 1.0
        else:
            sc["applied"] = True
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
    return {"planes": new_planes, "edges": new_edges, "totals": totals, "scale": sc, "warnings": warnings, "complete": complete}
