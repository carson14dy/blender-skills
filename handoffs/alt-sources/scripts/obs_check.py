#!/usr/bin/env python3
"""Offline check that an observations CSV imports into Blender-Suite `pm.py obs import`.

    python3 obs_check.py office/obs.csv

Mirrors what propmodel.fusion.prepare does with each row (property-model-pipeline, branch claude/upbeat-franklin-at23bw):
columns target,value,sigma,source,kind,date; the value parses by the target's kind (slope "3.8/12", area "2533 sqft" / "29.1 sq" /
"257 m2", else a length "241.9 ft" / "4.78 m" or a plain number), and sigma must parse the same way (a trailing % is a fraction of
the value) and be positive. The pipeline itself needs numpy and shapely; this copy has no dependencies so the test runs anywhere.
"""
import csv
import re
import sys

COLS = ["target", "value", "sigma", "source", "kind", "date"]
SQFT_PER_M2 = 1 / 0.3048 ** 2


def kind_of(target):
    t = target.lower()
    last = t.rsplit(".", 1)[-1]
    if "pitch" in last or t.startswith("pitch@"):
        return "slope"
    if "area" in t:
        return "area"
    if t.endswith("azimuth") or t.startswith("azimuth@"):
        return "angle"
    if t.endswith("facets"):
        return "count"
    return "length"


def parse_length(v):
    s = str(v).strip().lower().replace(" ", "")
    for suf, f in (("mm", 0.001), ("ft", 0.3048), ("in", 0.0254), ("m", 1.0)):
        if s.endswith(suf):
            return float(s[: -len(suf)]) * f
    return float(s)


def parse_area(v):
    s = str(v).strip().lower().replace(" ", "").replace(",", "")
    for suf, f in (("sqft", 1 / SQFT_PER_M2), ("squares", 100 / SQFT_PER_M2), ("sq", 100 / SQFT_PER_M2), ("m2", 1.0), ("sqm", 1.0)):
        if s.endswith(suf):
            return float(s[: -len(suf)]) * f
    return float(s)


def parse_value(target, v):
    k = kind_of(target)
    if k == "slope":
        s = str(v)
        return float(s.split("/")[0]) / float(s.split("/")[1]) if "/" in s else float(s) / 12
    if k == "area":
        return parse_area(v)
    if k in ("angle", "count"):
        return float(re.sub(r"[^0-9.\-]", "", str(v)))
    return parse_length(v)


def parse_sigma(target, s, value):
    s = str(s).strip()
    if s.endswith("%"):
        return abs(value) * float(s[:-1]) / 100.0
    return parse_value(target, s)


def check_rows(rows):
    """Returns (parsed rows, errors)."""
    out, err = [], []
    for i, r in enumerate(rows, start=2):
        try:
            if not r.get("target") or not r.get("source"):
                raise ValueError("target and source are required")
            v = parse_value(r["target"], r["value"])
            s = parse_sigma(r["target"], r["sigma"], v)
            if not s > 0:
                raise ValueError("sigma must be positive")
            out.append({**r, "valueSI": v, "sigmaSI": s})
        except Exception as e:  # noqa: BLE001
            err.append("line %d (%s): %s" % (i, r.get("target"), e))
    return out, err


def check_file(path):
    with open(path, newline="") as f:
        rd = csv.DictReader(f)
        if rd.fieldnames != COLS:
            return [], ["header must be %s, got %s" % (COLS, rd.fieldnames)]
        return check_rows(list(rd))


def main(argv=None):
    path = (argv or sys.argv[1:])[0]
    rows, err = check_file(path)
    for e in err:
        print("ERROR", e)
    print("%d rows ok, %d errors" % (len(rows), len(err)))
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main())
