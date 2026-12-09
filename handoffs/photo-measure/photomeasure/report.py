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


def write_obs_csv(results, path):
    rows = obs_rows(results)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(rows)
    return rows


def markdown(manifest, compared, flags=(), desk_rows=(), cross_checks=(), title="Photo measurements: Rooftec office"):
    L = ["# %s" % title, ""]
    L.append("Photo evidence for the 2238 42nd St office, set against the desk estimate (2019 3-ft DSM + state footprint). "
             "Every photo reading is a rectified-plane or camera-match value with a Monte-Carlo 1-sigma; the desk's own 1-sigma is shown beside it. "
             "`inside` = within the desk's own +-1 sigma, `outside` = beyond it, `CONFLICT` = |difference| over %.0f combined sigma." % CONFLICT_SIGMAS)
    L.append("")
    n = len(manifest.get("photos", []))
    got = [p for p in manifest.get("photos", []) if p.get("measured")]
    L.append("## Photos")
    L.append("")
    L.append("%d public photo(s) of this building were found and measured; %d entries in the manifest." % (len(got), n))
    for p in manifest.get("photos", []):
        L.append("- `%s`: %s, %s, licence: %s (%s)" % (p["id"], p["source"], p.get("capture_date") or "date unknown", p["licence"], p["status"]))
    L.append("")
    L.append("## Where the search came up empty")
    L.append("")
    for a in manifest.get("attempts", []):
        L.append("- %s: %s. %s" % (a["source"], a["outcome"], a.get("detail", "")))
    L.append("")
    L.append("## Measurements against the desk estimate")
    L.append("")
    if not compared:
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
    if flags:
        L += ["", "## Scale checks (a second known object measured with the first one's scale)", ""]
        for f in flags:
            L.append("- %s: measured %.2f ft against %.2f ft assumed, z = %+.1f (%s)" % (f["name"], f["measured_ft"], f["expected_ft"], f["z"], "agrees" if f["ok"] else "DISAGREES: the reference size is probably wrong"))
    if cross_checks:
        L += ["", "## Cross-checks", ""]
        L += ["- %s" % c for c in cross_checks]
    return "\n".join(L) + "\n"
