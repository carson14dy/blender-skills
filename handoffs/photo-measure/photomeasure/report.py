"""Compare photo readings with the desk estimate, write the observation csv and PHOTO_REPORT.md."""
from __future__ import annotations

import csv
import math

from . import measure as M

CONFLICT_SIGMAS = 3.0
# targets that mean the same thing in Blender-Suite's fusion (wing fields); the rest stay in the json and the report
FUSION_TARGETS = {"G.pitch", "M.pitch", "M.eave_height", "G.eave_height", "G.width", "M.length", "M.width", "M.eave_overhang", "G.eave_overhang"}
CSV_FIELDS = ["target", "value", "sigma", "source", "kind", "date", "note"]


def compare(result, desk_row, k=CONFLICT_SIGMAS):
    """Photo reading vs desk value. inside = within the desk's own +-1 sigma; z uses both sigmas; CONFLICT past k sigma."""
    d = result["value"] - desk_row["value"]
    sc = math.hypot(result["sigma"], desk_row["sigma"])
    z = d / sc if sc else float("inf")
    if abs(z) > k:
        status = "CONFLICT"
    elif abs(d) <= desk_row["sigma"]:
        status = "inside"
    else:
        status = "outside"
    return {"diff": d, "z": z, "status": status, "desk_value": desk_row["value"], "desk_sigma": desk_row["sigma"],
            "desk_basis": desk_row["basis"], "desk_exact": desk_row["exact"]}


def compare_all(results, desk_rows, k=CONFLICT_SIGMAS):
    by = {r["target"]: r for r in desk_rows}
    out = []
    for r in results:
        t = r.get("target")
        if r["kind"] == "scale_check" or t not in by:
            out.append(dict(r, comparison=None))
            continue
        c = compare(r, by[t], k)
        c["usable"] = M.usable(r)
        out.append(dict(r, comparison=c))
    # the headline pitch: a garage or main pitch also answers roof.pitch
    return out


def _fmt(unit, v):
    return {"ft": "%.2f ft", "in12": "%.2f/12", "fraction": "%.3f"}[unit] % v


def obs_rows(results, source_prefix="photo"):
    """Observation rows in the Blender-Suite csv format: target, value, sigma, source, kind, date (+ note)."""
    rows = []
    for r in results:
        t = r.get("target")
        if t not in FUSION_TARGETS or not M.usable(r):
            continue
        if r["unit"] == "in12":
            v, s = "%.2f/12" % r["value"], "%.2f/12" % r["sigma"]
        elif r["unit"] == "ft":
            v, s = "%.2fft" % r["value"], "%.2fft" % r["sigma"]
        else:
            continue
        rows.append({"target": t, "value": v, "sigma": s, "source": "%s:%s" % (source_prefix, r.get("photo_id")),
                     "kind": "photo_rectified", "date": r.get("date") or "", "note": "%s; ref %s" % (r["method"], r["assumed"]["object"])})
    return rows


JOINT_OBS_TARGETS = {"G.pitch"}     # a joint-solve row goes into the observation file only where the photos moved the value off its prior


def write_obs_csv(results, path, joint=()):
    rows = obs_rows(results)
    for j in joint:
        if j["target"] in JOINT_OBS_TARGETS and j["unit"] == "in12" and j["sigma"] <= M.MAX_PITCH_SIGMA_IN12:
            rows.append({"target": j["target"], "value": "%.2f/12" % j["value"], "sigma": "%.2f/12" % j["sigma"], "source": "photo:streetview-B+C-joint",
                         "kind": "photo_joint", "date": "2025-08", "note": "joint camera+model solve, %d assumption sets, sigma = within-run and between-run in quadrature; weak-prior desk geometry" % j["n_runs"]})
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(rows)
    return rows


def summary_lines(joint_rows, photos, n_photos):
    by = {r["derived"]: r for r in joint_rows}
    L = ["## Summary", ""]
    g, a = by.get("garage"), by.get("apex_fraction")
    if g and a:
        cg, ca = g["comparison"], a["comparison"]
        L.append("From %d owner screenshots (a joint camera and model solve, assumption spread included in every sigma):" % len(photos))
        L.append("")
        L.append("- **Garage gable pitch %.2f +- %.2f in 12** against the desk's %.2f +- %.2f: %s (z %+.1f). Entered in `photo-obs.csv` as `G.pitch`, a cross-check and not a gauge reading." % (
            g["value"], g["sigma"], cg["desk_value"], cg["desk_sigma"], cg["status"], cg["z"]))
        L.append("- **Garage ridge position %.3f +- %.3f of the gable span from the left** against the desk's %.3f +- %.3f: %s (z %+.1f). Square-on, the picked gable columns alone give 0.417; "
                 "the desk's value needs the wall turned about 50 degrees or more from the camera (`photomeasure/gable.py`), which the door tops and rake slopes do not show." % (
                     a["value"], a["sigma"], ca["desk_value"], ca["desk_sigma"], ca["status"], ca["z"]))
        for k, label in (("main", "Main roof pitch"), ("front_eave_ft", "Front eave height (ft)"), ("main_ridge_ft", "Main ridge height (ft)"), ("garage_ridge_ft", "Garage ridge height (ft)")):
            r = by.get(k)
            if r and r.get("comparison"):
                c = r["comparison"]
                L.append("- %s: %s +- %s against the desk's %s +- %s: %s (z %+.1f)." % (label, _fmt(r["unit"], r["value"]), _fmt(r["unit"], r["sigma"]), _fmt(r["unit"], c["desk_value"]), _fmt(r["unit"], c["desk_sigma"]), c["status"], c["z"]))
        L.append("- Not measurable from these photos: overhang depth (a level street view cannot pin it), and anything on the roof behind the front plane beyond what the joint solve ties to the model.")
        L.append("- The level-camera brief (pitch and roll 0 +- 1 degree, one focal length, shared street level) does not fit the picks; those runs are listed under the joint solve and are not averaged.")
        L.append("")
    return L


def markdown(manifest, compared, flags=(), desk_rows=(), cross_checks=(), title="Photo measurements: Rooftec office", joint=()):
    L = ["# %s" % title, ""]
    L.append("Photo evidence for the 2238 42nd St office, set against the desk estimate (2019 3-ft DSM + state footprint). "
             "Every photo reading is a rectified-plane or camera-match value with a Monte-Carlo 1-sigma; the desk's own 1-sigma is shown beside it. "
             "`inside` = within the desk's own +-1 sigma, `outside` = beyond it, `CONFLICT` = |difference| over %.0f combined sigma." % CONFLICT_SIGMAS)
    L.append("")
    photos = manifest.get("photos", [])
    got = [p for p in photos if p.get("measured")]
    if joint:
        L += summary_lines(joint[0], got, len(photos))
    L.append("## Photos")
    L.append("")
    L.append("No public photo of this building was found (see below). %d owner-supplied screenshot(s) were measured; %d photo entries in the manifest." % (len(got), len(photos)))
    for p in photos:
        L.append("- `%s`: %s, %s, licence: %s (%s)" % (p["id"], p["source"], p.get("capture_date") or "date unknown", p["licence"], p["status"]))
    L.append("")
    L.append("## Where the search came up empty")
    L.append("")
    for a in manifest.get("attempts", []):
        L.append("- %s: %s. %s" % (a["source"], a["outcome"], a.get("detail", "")))
    L.append("")
    L.append("## Measurements against the desk estimate")
    L.append("")
    if not compared and joint:
        L.append("No single-photo rectified reading yet (that needs a filled `office/picks/streetview_front_elevation.json`; the template is beside it). The numbers from the owner screenshots are in the Summary and in the joint solve below.")
    elif not compared:
        L.append("No photo has been measured yet. See `README.md` (\"How to measure the coordinator's screenshot\"): the picks file for it is `office/picks/streetview_front_elevation.TEMPLATE.json`.")
    else:
        L.append("| Target | Photo | Desk | Diff | z | Result | Method | Assumed size |")
        L.append("|---|---|---|---|---|---|---|---|")
        for r in compared:
            c = r["comparison"]
            ref = r["assumed"]["object"]
            wh = "%.2f+-%.2f x %.2f+-%.2f ft" % (r["assumed"]["width_ft"][0], r["assumed"]["width_ft"][1], r["assumed"]["height_ft"][0], r["assumed"]["height_ft"][1])
            photo = "%s +- %s" % (_fmt(r["unit"], r["value"]), _fmt(r["unit"], r["sigma"]))
            use = "" if M.usable(r) else " (not usable: sigma too large)"
            if c:
                L.append("| %s | %s | %s +- %s | %+.2f | %+.1f | %s%s | %s | %s %s |" % (
                    r["name"], photo, _fmt(r["unit"], c["desk_value"]), _fmt(r["unit"], c["desk_sigma"]), c["diff"], c["z"], c["status"], use, r["method"], ref, wh))
            else:
                L.append("| %s | %s | no desk comparable | | | | %s | %s %s |" % (r["name"], photo, r["method"], ref, wh))
    if joint:
        rows, ok, bad = joint
        L += ["", "## Joint camera solve of the owner screenshots (photos B and C)", "",
              "Photos B (garage gable) and C (eave side) solved together against the desk model with its own numbers free "
              "(`pm_photo.py solve`, `photomeasure/bundle.py`). Photo A has one usable point and teaches nothing. Each value is the median over the "
              "assumption sets whose fit is sound (chi2 per residual up to %.1f); sigma = within-run bootstrap and spread between the runs, in quadrature. "
              "Single-run bootstrap sigmas are optimistic when a solution sits against a prior or a pitch limit, so they are not used alone." % MAX_CHI2_PER_RESIDUAL, "",
              "| Quantity | Joint value | Range over runs | Desk | Diff | z | Result |", "|---|---|---|---|---|---|---|"]
        for r in rows:
            c = r.get("comparison")
            u = r["unit"]
            L.append("| %s | %s +- %s | %s to %s | %s | %s | %s | %s |" % (
                r["derived"], _fmt(u, r["value"]), _fmt(u, r["sigma"]), _fmt(u, r["lo"]), _fmt(u, r["hi"]),
                "%s +- %s" % (_fmt(u, c["desk_value"]), _fmt(u, c["desk_sigma"])) if c else "-", "%+.2f" % c["diff"] if c else "-", "%+.1f" % c["z"] if c else "-", c["status"] if c else "no desk comparable"))
        L += ["", "Runs averaged: %d (%s)." % (len(ok), ", ".join("%s %s, prior x%g, chi2 %.0f/%d" % (r["_file"].replace("joint-", "").replace(".json", ""), "+".join(r["assume"]) or "no extra assumption", r["prior_scale"], r["chi2"], r["n_resid"]) for r in ok))]
        if bad:
            L += ["", "Runs **not** averaged, because the picks do not fit their constraint set (chi2 per residual over %.1f): %s." % (
                MAX_CHI2_PER_RESIDUAL, "; ".join("%s (%s, chi2 %.0f for %d residuals, camera pitch %s deg, priors pulled past 2 sigma: %s)" % (
                    r["_file"].replace("joint-", "").replace(".json", ""), "+".join(r["assume"]) or "no extra assumption", r["chi2"], r["n_resid"],
                    "/".join("%.0f" % c["pitch_deg"] for c in r["cameras"].values()), ", ".join("%s %+.1f" % kv for kv in r["prior_tension"].items()) or "none") for r in bad)),
                  "Reading: forcing both cameras level (pitch and roll 0 +- 1 degree) with one focal length and a shared street level needs a roll of about 7 degrees on photo C and puts the front eave at 5 ft or lower; the picks and the 'level camera' assumption cannot both hold. With the tilt left free both cameras sit about 12 degrees pitched down."]
    if flags:
        L += ["", "## Scale checks (a second known object measured with the first one's scale)", ""]
        for f in flags:
            L.append("- %s: measured %.2f ft against %.2f ft assumed, z = %+.1f (%s)" % (f["name"], f["measured_ft"], f["expected_ft"], f["z"], "agrees" if f["ok"] else "DISAGREES: the reference size is probably wrong"))
    if cross_checks:
        L += ["", "## Cross-checks", ""]
        L += ["- %s" % c for c in cross_checks]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------------------------------------
# joint camera solves: one number per quantity, with the spread over the assumption sets as part of its sigma
# ---------------------------------------------------------------------------------------------------------
JOINT_TO_DESK = {"garage": ("G.pitch", "in12"), "main": ("M.pitch", "in12"), "apex_fraction": ("G.apex_fraction", "fraction"),
                 "garage_ridge_ft": ("G.ridge_height", "ft"), "main_ridge_ft": ("M.ridge_height", "ft"), "front_eave_ft": ("M.eave_height", "ft")}
MAX_CHI2_PER_RESIDUAL = 1.5


def summarize_joint(runs, desk_rows):
    """runs: the 'runs' lists of office/results/joint-*.json, each with derived values, chi2 and n_resid. A run whose chi2 per
    residual is over 1.5 says its constraint set is not what the picks show: it is listed, not averaged. For the rest the
    value is the median, the sigma is the quadrature of the median within-run sigma (bootstrap) and the spread between runs."""
    import statistics
    by = {r["target"]: r for r in desk_rows}
    ok = [r for r in runs if r["chi2"] / r["n_resid"] <= MAX_CHI2_PER_RESIDUAL]
    bad = [r for r in runs if r not in ok]
    rows = []
    for key, (target, unit) in JOINT_TO_DESK.items():
        vals = [r["derived"][key]["value"] for r in ok]
        if len(vals) < 2:
            continue
        within = statistics.median(r["derived"][key]["sigma"] for r in ok)
        between = statistics.pstdev(vals)
        row = {"derived": key, "target": target, "unit": unit, "value": statistics.median(vals), "sigma": math.hypot(within, between), "sigma_within": within,
               "sigma_between": between, "lo": min(vals), "hi": max(vals), "n_runs": len(vals), "kind": "joint", "name": "joint solve: " + key,
               "method": "joint camera + model solve of photos B and C (%d assumption sets)" % len(vals), "photo_id": "streetview-B+C", "date": "2025-08",
               "assumed": {"object": "desk model with weak priors, camera priors from the viewer", "width_ft": [0, 0], "height_ft": [0, 0], "px_sigma": 3.0, "f_px": None}, "notes": []}
        if target in by:
            row["comparison"] = compare(row, by[target])
        rows.append(row)
    return rows, ok, bad
