#!/usr/bin/env python3
"""The additive publish plan for Roof Layer Studio after port_to_rls.py: what to add, what to replace, what stays, with hashes. No file content.

    python3 rls_publish_plan.py --rls RLS_DIR --out OUT_DIR [--md PLAN.md]

RLS_DIR is what is published now (the original RLS files, or those after an earlier port). Files under an old house id (house_wording.json legacyIds) that
OUT no longer has are "superseded by the rename": listed, never counted as removed.
Checks the rules the owner set: nothing is removed (every RLS file is still in OUT), houses/index.json keeps every RLS project entry exactly,
and the only files that change are listed. Prints the plan; with --md it also writes a markdown copy (hashes and sizes only: the RLS files stay out of git).
Exit code 1 when a rule is broken.
"""
import argparse
import hashlib
import json
import os
import sys


def walk(root):
    out = {}
    for d, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(d, f)
            out[os.path.relpath(p, root).replace(os.sep, "/")] = p
    return out


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rls", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--md", default=None)
    a = ap.parse_args(argv)
    r, o = walk(a.rls), walk(a.out)
    problems = []
    legacy = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "house_wording.json"), encoding="utf-8")).get("legacyIds", [])
    is_old = lambda k: any(("houses/%s" % i) in k or ("sun-%s" % i) in k for i in legacy)   # noqa: E731
    removed = sorted(k for k in set(r) - set(o) if not is_old(k))
    superseded = sorted(k for k in set(r) - set(o) if is_old(k))
    if removed:
        problems.append("files removed: %s" % removed)
    add = sorted(set(o) - set(r))
    same, replace = [], []
    for k in sorted(set(r) & set(o)):
        (same if sha(r[k]) == sha(o[k]) else replace).append(k)
    ri = json.load(open(r["houses/index.json"], encoding="utf-8"))["houses"]
    oi = json.load(open(o["houses/index.json"], encoding="utf-8"))["houses"]
    oids = {h["id"] for h in oi}
    # RLS's own entries must stay exactly as they are; the house entry is ours (when RLS_DIR already holds an earlier port it may change)
    if [h for h in ri if h["id"] in oids and h["id"] != "missoula-house"] != [h for h in oi if h["id"] in {x["id"] for x in ri} and h["id"] != "missoula-house"]:
        problems.append("an RLS project entry in houses/index.json changed")
    gone = [h["id"] for h in ri if h["id"] not in oids]
    if any(g not in legacy for g in gone):
        problems.append("a project entry is gone from houses/index.json: %s" % [g for g in gone if g not in legacy])
    lines = ["# Roof Layer Studio: additive publish plan (house project)", "",
             "Publish into https://claude.ai/artifact/VYuREoj6UhHXQ5G5Mst7Du with `files` for the paths below only. Files not listed stay as they are. Hashes are sha256 of the OUTPUT file.", "",
             "Projects in houses/index.json after: %s (RLS's %d entries unchanged, %d added)." % (", ".join(h["id"] if h["id"] in ("1601-s-discovery-ave", "missoula-house") else "(RLS project, id not printed: it is a house address)" for h in oi), len(ri), len(oi) - len(ri)), "",
             "## Add (%d files, new paths)" % len(add)]
    for k in add:
        lines.append("- `%s`  %d bytes  %s" % (k, os.path.getsize(o[k]), sha(o[k])[:16]))
    lines += ["", "## Replace (%d files, same path, new content)" % len(replace)]
    for k in replace:
        lines.append("- `%s`  was %d bytes %s, now %d bytes %s" % (k, os.path.getsize(r[k]), sha(r[k])[:16], os.path.getsize(o[k]), sha(o[k])[:16]))
    legacy = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "house_wording.json"), encoding="utf-8")).get("legacyIds", [])
    orphans = [k for k in sorted(o) if any(("houses/%s" % i) in k or ("sun-%s" % i) in k for i in legacy)]
    if orphans:
        lines += ["", "## Left behind by the rename (%d files under the old house id, still in the artifact; nothing in the studio links to them)" % len(orphans),
                  "Not removed by this plan. Delete them (set the path to null when publishing) to free %.1f MB, or keep them so an old direct link to the old report page still opens." % (sum(os.path.getsize(o[k]) for k in orphans) / 1e6)]
        lines += ["- `%s`" % k for k in orphans]
    same = [k for k in same if k not in orphans]
    replace = [k for k in replace if k not in orphans]
    if superseded:
        lines += ["", "## Superseded by the rename (%d files under the old house id; still published, nothing in the studio links to them)" % len(superseded),
                  "Not removed by this plan. Delete them (path set to null when publishing) to free %.1f MB, or keep them so an old direct link to the old report page still opens." % (sum(os.path.getsize(r[k]) for k in superseded) / 1e6)]
        lines += ["- `%s`" % k for k in superseded]
    lines += ["", "## Unchanged (%d files): do not publish" % len(same), "",
              "Add + replace = %d files, %.2f MB. Nothing is removed." % (len(add) + len(replace), sum(os.path.getsize(o[k]) for k in add + replace) / 1e6)]
    if problems:
        lines += ["", "## PROBLEMS"] + ["- " + p for p in problems]
    text = "\n".join(lines) + "\n"
    print(text)
    if a.md:
        open(a.md, "w", encoding="utf-8").write(text)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
