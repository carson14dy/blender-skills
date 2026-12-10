"""trim_common.py - roof-edge chains and trim elements, shared by trim_fix.py (bundle time) and trim_gate.py (the v4.2 trim gate). bpy.

Roof edges come from the bundle's facets.json (rg_common.geometric_edges of the measured roof: eave, rake, ridge, valley, ...).
  chains(): collinear, contiguous edges of one kind joined into one line (the house's east gable rake is two edges, one per plane).
  raised eave: an eave edge more than RAISED_M above its own plane's lowest eave (the office garage plane's 1.9 m level edge where it
  meets the house's east gable: the measure lane's 'raised-eave-edge' flag): a roof-to-wall junction (flashing), not an eave.
Trim elements: the loose parts of a trim mesh (the body builds every board / gutter / cap as separate boxes or strips) grouped into one
element per board: parts that are parallel and lie within GROUP_M of each other.
"""
import math

import numpy as np

RAISED_M = 0.5
GROUP_M = 0.22


def roof_chains(edges, kinds=("eave", "rake", "ridge"), ang_deg=2.0, join_m=0.03):
    """[{kind, a, b, length_m, edges:[...], raised}] in world metres."""
    out = []
    by_kind = {}
    lowest_eave = {}
    for e in edges:
        if e["kind"] == "eave":
            z = min(e["a"][2], e["b"][2])
            for f in e["facets"]:
                lowest_eave[f] = min(lowest_eave.get(f, 9e9), z)
    for e in edges:
        if e["kind"] not in kinds:
            continue
        raised = e["kind"] == "eave" and min(e["a"][2], e["b"][2]) > min(lowest_eave.get(f, 9e9) for f in e["facets"]) + RAISED_M
        by_kind.setdefault((e["kind"], raised), []).append([np.array(e["a"], float), np.array(e["b"], float), [e]])
    cos_t = math.cos(math.radians(ang_deg))
    for (kind, raised), segs in by_kind.items():
        merged = True
        while merged:
            merged = False
            for i in range(len(segs)):
                for j in range(len(segs)):
                    if i == j:
                        continue
                    a1, b1, e1 = segs[i]
                    a2, b2, e2 = segs[j]
                    d1, d2 = b1 - a1, b2 - a2
                    if abs(d1 @ d2) / (np.linalg.norm(d1) * np.linalg.norm(d2)) < cos_t:
                        continue
                    for (p, q, r, t) in ((a1, b1, a2, b2), (a1, b1, b2, a2), (b1, a1, a2, b2), (b1, a1, b2, a2)):
                        if np.linalg.norm(q - r) < join_m:          # end of one = start of the other: p .. t
                            segs[i] = [p, t, e1 + e2]
                            del segs[j]
                            merged = True
                            break
                    if merged:
                        break
                if merged:
                    break
        for a, b, es in segs:
            out.append({"kind": kind, "a": a, "b": b, "length_m": float(np.linalg.norm(b - a)), "raised": raised,
                        "facets": sorted({f for e in es for f in e["facets"]})})
    return out


def loose_parts(obj):
    """World-space vertex arrays of the loose parts of a mesh object, with the mesh vertex indices of each."""
    me = obj.data
    mw = obj.matrix_world
    n = len(me.vertices)
    parent = list(range(n))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for e in me.edges:
        a, b = root(e.vertices[0]), root(e.vertices[1])
        if a != b:
            parent[b] = a
    groups = {}
    for i in range(n):
        groups.setdefault(root(i), []).append(i)
    out = []
    for idx in groups.values():
        P = np.array([tuple(mw @ me.vertices[i].co) for i in idx])
        out.append((P, idx))
    return out


def axis(P):
    c = P.mean(0)
    X = P - c
    if len(P) < 2:
        return c, np.array([1.0, 0, 0]), 0.0, 0.0
    ax = np.linalg.svd(X, full_matrices=False)[2][0]
    t = X @ ax
    return c, ax, float(t.min()), float(t.max())


def elements(obj, min_len=0.15):
    """Parts grouped per board: [{"P": all vertices, "parts": [vertex index lists], "a": end, "b": end, "length_m"}]."""
    parts = []
    for P, idx in loose_parts(obj):
        c, ax, t0, t1 = axis(P)
        parts.append({"P": P, "idx": idx, "c": c, "ax": ax, "a": c + ax * t0, "b": c + ax * t1, "L": t1 - t0})
    used = [False] * len(parts)
    out = []
    for i, p in enumerate(parts):
        if used[i]:
            continue
        grp = [i]
        used[i] = True
        if p["L"] >= min_len:
            for j in range(i + 1, len(parts)):
                q = parts[j]
                if used[j] or q["L"] < min_len:
                    continue
                if abs(p["ax"] @ q["ax"]) < 0.995:
                    continue
                # same board: the other part's axis lies within GROUP_M of this one and they overlap along it
                d = q["c"] - p["c"]
                perp = np.linalg.norm(d - p["ax"] * (d @ p["ax"]))
                tq = sorted([(q["a"] - p["c"]) @ p["ax"], (q["b"] - p["c"]) @ p["ax"]])
                tp = sorted([(p["a"] - p["c"]) @ p["ax"], (p["b"] - p["c"]) @ p["ax"]])
                if perp < GROUP_M and min(tq[1], tp[1]) - max(tq[0], tp[0]) > 0.5 * min(p["L"], q["L"]):
                    grp.append(j)
                    used[j] = True
        P = np.vstack([parts[k]["P"] for k in grp])
        c, ax, t0, t1 = axis(P)
        out.append({"P": P, "parts": [parts[k]["idx"] for k in grp], "a": c + ax * t0, "b": c + ax * t1, "ax": ax, "length_m": t1 - t0})
    return out


def plan_dist_to_segment(p, a, b):
    p2, a2, b2 = np.asarray(p)[:2], np.asarray(a)[:2], np.asarray(b)[:2]
    d = b2 - a2
    L2 = float(d @ d)
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, float((p2 - a2) @ d) / L2))
    return float(np.linalg.norm(a2 + d * t - p2))


def match_chain(el, chains, kinds, max_plan_m=0.35, cos_min=0.97, facet_centres=None):
    """The chain an element belongs to: parallel in plan, both element ends near the chain's segment. -> (chain, info) or (None, None)."""
    ax2 = el["ax"][:2]
    if np.linalg.norm(ax2) < 0.2:
        return None, None
    ax2 = ax2 / np.linalg.norm(ax2)
    best = None
    for ch in chains:
        if ch["kind"] not in kinds:
            continue
        d2 = (ch["b"] - ch["a"])[:2]
        if np.linalg.norm(d2) < 1e-6 or abs(ax2 @ (d2 / np.linalg.norm(d2))) < cos_min:
            continue
        da, db = plan_dist_to_segment(el["a"], ch["a"], ch["b"]), plan_dist_to_segment(el["b"], ch["a"], ch["b"])
        score = max(da, db)
        if score <= max_plan_m and (best is None or score < best[0]):
            best = (score, ch)
    if best is None:
        return None, None
    ch = best[1]
    u = (ch["b"] - ch["a"])[:2]
    L = float(np.linalg.norm(u))
    u = u / L
    n2 = np.array([-u[1], u[0]])
    if facet_centres:                                       # orient n2 OUT of the roof (away from the parent planes' centres)
        cs = [facet_centres[f] for f in ch["facets"] if f in facet_centres]
        if cs and (np.mean(cs, axis=0)[:2] - ch["a"][:2]) @ n2 > 0:
            n2 = -n2
    P2 = el["P"][:, :2] - ch["a"][:2]
    t = P2 @ u
    sgn = P2 @ n2
    off = np.abs(sgn)
    return ch, {"min_plan_offset_m": float(off.min()), "max_plan_offset_m": float(off.max()),
                "inner_face_signed_m": float(sgn.min()), "outer_face_signed_m": float(sgn.max()),
                "overrun_start_m": float(-t.min()), "overrun_end_m": float(t.max() - L), "chain_length_m": L}
