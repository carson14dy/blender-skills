#!/usr/bin/env python3
"""Build office/obs.csv (pm.py `obs import` format) and the desk-against-source table from the saved inputs.

    python3 build_obs.py --inputs office/inputs --roof ROOF.json --out office

Inputs (all small, public-data, no owner fields): trace_2023.json, footprints.json, cadastral_dims.json, permits.json,
shadow_2023.json, shadow_2026.json. Columns: target,value,sigma,source,kind,date. Units are written the way
propmodel.units / fusion.parse_* read them ("2533 sqft", "241.9 ft", "4.78 m", "3.8/12", "4%").
Targets starting `ctx.` have no model target: they are context for the measure lane (the pipeline never sees them in a fit);
every other target is a key of BuildingModel.measurements.

Comparison with the lane's desk estimate (roof.json `quantities`): a source is "inside" when it lies within the desk's
half-width (plusMinus, about 2 sigma) and CONFLICT when |difference| > 3 sqrt(sigma_src^2 + sigma_desk^2).
"""
import argparse
import csv
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import footprints as FP  # noqa: E402
import outline_trace as OT  # noqa: E402
import shadow_height as SH  # noqa: E402

COLS = ["target", "value", "sigma", "source", "kind", "date"]
FT, FT2 = 3.28084, 10.7639


def load(p):
    with open(p) as f:
        return json.load(f)


def desk_from_roof(roof):
    q = {x["id"]: x for x in roof["quantities"]}
    z = max(pt[2] for p in roof["planes"] for pt in p["polygon"])
    eave, rake = q["line-eave"], q["line-rake"]
    return {
        "outlinePlanArea": (q["outlinePlanArea"]["value"], q["outlinePlanArea"]["sigma"], q["outlinePlanArea"]["plusMinus"], "ft2"),
        "eaveRake": (eave["value"] + rake["value"], math.hypot(eave["sigma"], rake["sigma"]), math.hypot(eave["plusMinus"], rake["plusMinus"]), "ft"),
        "ridgeHeight": (z, 0.1, 0.2, "m"),
        "squares": (q["slopedArea"]["value"], q["slopedArea"]["sigma"], q["slopedArea"]["plusMinus"], "sq"),
    }


def garage_wing_south(trace, tr):
    """Plan area (ft2) of the traced roof south of the main block's south eave line (J7 -> SW extended east)."""
    from shapely.geometry import Polygon, box
    from shapely.ops import split
    from shapely.geometry import LineString
    names = tr["names"]
    pts = trace["polyPx"]
    sw, j7 = pts[names.index("SW")], pts[names.index("J7")]
    dx, dy = j7[0] - sw[0], j7[1] - sw[1]
    far = 1000
    line = LineString([(sw[0] - far * dx, sw[1] - far * dy), (j7[0] + far * dx, j7[1] + far * dy)])
    parts = split(Polygon(pts), line)
    south = [g for g in parts.geoms if g.centroid.y < line.interpolate(0.5, normalized=True).y - 0]  # y is metres up: south = smaller y
    if not south:
        return None
    # the garage is the part below the line that touches the garage south corners
    gs = min(south, key=lambda g: g.centroid.y)
    return gs.area * FT2


def build(inputs, roof_path):
    roof = load(roof_path)
    desk = desk_from_roof(roof)
    tr = load(os.path.join(inputs, "trace_2023.json"))
    tm, poly = OT.trace_metrics(tr)
    fps = load(os.path.join(inputs, "footprints.json"))
    cad = load(os.path.join(inputs, "cadastral_dims.json"))
    perm = load(os.path.join(inputs, "permits.json"))
    sh23 = SH.analyse(load(os.path.join(inputs, "shadow_2023.json")))
    ref = FP.lane_outline(roof)

    rows, cmp_rows = [], []
    d23 = "2023-04-15"

    def add(target, value, sigma, source, kind, date):
        rows.append({"target": target, "value": value, "sigma": sigma, "source": source, "kind": kind, "date": date or ""})

    # aerial trace: area, perimeter, edges
    src = "City of Missoula 2023 aerial, roof outline traced at 5 cm/px (alt-sources)"
    add("roof_outline.area", "%.0f sqft" % tm["areaFt2"], "%.1f%%" % tm["areaSigmaPct"], src, "aerial_trace", d23)
    add("roof_outline.perimeter", "%.1f ft" % tm["perimeterFt"], "%.1f ft" % (tm["perimeterSigmaM"] * FT), src, "aerial_trace", d23)
    label = {"NW->NE": "main_north_eave", "NE->E3": "main_east_rake", "E3->GNE": "garage_north_east_edge", "GNE->GSE": "garage_east_eave",
             "GSE->GSW": "garage_south_end", "GSW->J7": "garage_west_eave", "J7->SW": "main_south_eave", "SW->NW": "main_west_rake"}
    for e in tm["edges"]:
        add("ctx.edge." + label["%s->%s" % (e["from"], e["to"])], "%.1f ft" % e["lengthFt"], "%.1f ft" % (e["sigmaM"] * FT), src, "aerial_trace", d23)
    # other outlines
    for o in fps["outlines"]:
        r = FP.compare(o, ref, tuple(fps.get("officePointInLaneFrameM", [0, 0])))
        sig = "10%"
        kind = "osm_footprint" if "OSM" in o["name"] else "ml_footprint"
        add("roof_outline.area", "%.0f sqft" % r["areaFt2"], sig, o["source"], kind, o.get("date") or "")
        if o.get("heightM") and "Microsoft" in o["name"]:      # Overture re-publishes the same Microsoft height: one observation, not two
            add("building.height", "%.2f m" % o["heightM"], "1.5 m", "Microsoft ML building height (also in Overture Maps)", "ml_height", o.get("date") or "")
    # assessor
    det = cad["dwelling"]["details"][0]
    adds = {a["firstDescription"]: a for a in cad["dwelling"]["additions"]}
    garage = next(a for k, a in adds.items() if "Garage" in k)
    deck = next(a for k, a in adds.items() if "Deck" in k)
    porches = sum(a["area"] for k, a in adds.items() if "Porch" in k)
    acs = "Montana Cadastral API api/Dwelling (tax year %s)" % cad["taxYear"]
    walls = det["firstCostArea"] + garage["area"]
    add("footprint.area", "%d sqft" % walls, "20%", acs + ": first floor + garage", "assessor", str(cad["taxYear"]))
    add("ctx.main_floor.area", "%d sqft" % det["firstCostArea"], "15%", acs, "assessor", str(cad["taxYear"]))
    add("ctx.garage.area", "%d sqft" % garage["area"], "15%", acs + ": addition 69 garage, frame, unfinished", "assessor", str(cad["taxYear"]))
    add("ctx.deck.area", "%d sqft" % deck["area"], "15%", acs + ": addition 33 deck, wood", "assessor", str(cad["taxYear"]))
    add("ctx.basement.area", "%d sqft" % det["basementCostArea"], "10%", acs, "assessor", str(cad["taxYear"]))
    add("ctx.stories", "%.1f" % float(det["storyHeight"]), "0.1", acs, "assessor", str(cad["taxYear"]))
    # permits
    reroof = [p for p in perm if "re-roof" in p["words"] or "reroof" in p["words"]]
    if reroof:
        p = reroof[0]
        add("ctx.reroof.year", p["RecordStatusDate"][:4], "0.5", "City of Missoula permit layer: Residential Construction, re-roof words, applied %s" % p["ApplicationDate"], "permit", p["RecordStatusDate"])
    solar = [p for p in perm if "solar" in p["words"] and "roof" in p["words"]]
    if solar:
        p = solar[0]
        add("ctx.solar_permit.year", p["ApplicationDate"][:4], "0.1", "City of Missoula permit layer: Electrical, roof and solar words, status %s" % p["RecordStatus"], "permit", p["ApplicationDate"])
    # shadows
    for f in sh23["features"]:
        key = "chimney" if "chimney" in f["name"] else "vent"
        add("ctx.%s.height_above_roof" % key, "%.2f m" % f["heightAboveRoofM"], "%.2f m" % max(f["sigmaM"], 0.35),
            "shadow in the 2023 aerial, sun az %.0f el %.0f (%s MDT)" % (sh23["sunAzimuthDeg"], sh23["sunElevationDeg"], sh23["localTime"]), "shadow", d23)

    # --- comparison with the desk estimate
    def cmp(name, src_v, src_s, desk_key, unit, note=""):
        dv, ds, dpm, _ = desk[desk_key]
        diff = src_v - dv
        z = diff / math.hypot(src_s, ds)
        inside = abs(diff) <= dpm
        cmp_rows.append({"source": name, "quantity": desk_key, "srcValue": round(src_v, 2), "srcSigma": round(src_s, 2), "deskValue": round(dv, 2),
                         "deskSigma": round(ds, 2), "deskPlusMinus": round(dpm, 2), "diff": round(diff, 2), "z": round(z, 2), "unit": unit,
                         "inside": inside, "conflict": abs(z) > 3, "note": note})
    cmp("2023 aerial trace", tm["areaFt2"], tm["areaFt2"] * tm["areaSigmaPct"] / 100, "outlinePlanArea", "ft2")
    cmp("2023 aerial trace (perimeter vs eave + rake)", tm["perimeterFt"], tm["perimeterSigmaM"] * FT, "eaveRake", "ft")
    for o in fps["outlines"]:
        r = FP.compare(o, ref, tuple(fps.get("officePointInLaneFrameM", [0, 0])))
        cmp(o["name"], r["areaFt2"], r["areaFt2"] * 0.10, "outlinePlanArea", "ft2", "IoU with the lane outline %.2f, %.2f after a %.1f m shift" % (r["iou"], r["bestIou"], math.hypot(*r["bestShiftM"])))
        if o.get("heightM") and "Microsoft" in o["name"]:
            cmp("Microsoft ML height (also in Overture)", o["heightM"], 1.5, "ridgeHeight", "m")
    # assessor: expected roof outline = walls + overhang x perimeter (1 ft +- 0.5)
    perim_ft = tm["perimeterFt"]
    exp = walls + perim_ft * 1.0
    cmp("MT cadastral: first floor + garage + 1 ft overhang", exp, math.hypot(walls * 0.20, perim_ft * 0.5), "outlinePlanArea", "ft2",
        "porches (%d ft2) and the 320 ft2 deck are not in this sum; the 2021 remodel may have added area the record lacks" % porches)
    gs = garage_wing_south(tm, tr)
    reg_path = os.path.join(inputs, "reg_2026.json")
    vs = OT.compare(OT.to_local(poly, load(reg_path)), OT.lane_outline(roof)) if os.path.exists(reg_path) else None
    return rows, cmp_rows, {"trace": tm, "garageSouthFt2": gs, "shadow2023": sh23, "walls": walls, "traceVsLane": vs}


def write_csv(rows, path):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)


def md_table(cmp_rows):
    out = ["| Source | Quantity | Source value ± σ | Desk value ± ½-width (σ) | Difference | z | Verdict |", "|---|---|---|---|---|---|---|"]
    for r in cmp_rows:
        v = "CONFLICT (> 3σ)" if r["conflict"] else ("inside the desk ±" if r["inside"] else "outside the desk ±, within 3σ")
        out.append("| %s | %s | %s ± %s %s | %s ± %s (σ %s) %s | %+.1f | %+.1f | %s |" % (
            r["source"], r["quantity"], r["srcValue"], r["srcSigma"], r["unit"], r["deskValue"], r["deskPlusMinus"], r["deskSigma"], r["unit"], r["diff"], r["z"], v))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inputs", required=True)
    ap.add_argument("--roof", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    rows, cmp_rows, extra = build(a.inputs, a.roof)
    os.makedirs(a.out, exist_ok=True)
    write_csv(rows, os.path.join(a.out, "obs.csv"))
    with open(os.path.join(a.out, "comparison.json"), "w") as f:
        json.dump({"comparison": cmp_rows, "extra": {k: v for k, v in extra.items() if k != "trace"}}, f, indent=1)
    with open(os.path.join(a.out, "comparison.md"), "w") as f:
        f.write(md_table(cmp_rows) + "\n")
    print(md_table(cmp_rows))
    print("\n%d observations -> %s" % (len(rows), os.path.join(a.out, "obs.csv")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
