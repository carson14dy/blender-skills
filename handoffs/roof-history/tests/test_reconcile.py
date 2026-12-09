import json, math, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import numpy as np
import lean
import reconcile as rc

ROOT = os.path.join(os.path.dirname(__file__), "..")
OFFICE = os.path.join(ROOT, "office")


def _line(p, ang_deg, h, s_h=0.0, rms=0.2):
    a = math.radians(ang_deg)
    u = np.array([math.cos(a), math.sin(a)])
    return {"p": np.array(p, float), "u": u, "n": np.array([-u[1], u[0]]), "se_off_m": 0.01, "sig_fit_m": 0.02, "se_ang": math.radians(0.1),
            "h": h, "s_h": s_h, "rms_px": rms, "coverage": 1.0}


def _shifted(lines, b, a):
    """What an epoch with registration b and lean a sees: every line moved by b + h a (and rotated by s_h n.a)."""
    out = {}
    for k, l in lines.items():
        m = dict(l)
        m["p"] = l["p"] + b + l["h"] * np.asarray(a)
        if l["s_h"]:
            rot = l["s_h"] * float(l["n"] @ np.asarray(a))
            c, s = math.cos(rot), math.sin(rot)
            u = np.array([c * l["u"][0] - s * l["u"][1], s * l["u"][0] + c * l["u"][1]])
            m["u"], m["n"] = u, np.array([-u[1], u[0]])
        out[k] = m
    return out


def _truth():
    return {"N": _line((0, 6), 0, 4.6), "S": _line((0, -4), 0, 3.6), "R": _line((0, 1), 0, 5.8), "W": _line((-8, 0), 90, 4.8, s_h=-0.4),
            "E": _line((8, 0), 90, 5.3, s_h=0.2), "GW": _line((1, -9), 90, 3.7, s_h=-0.1)}


def test_relative_lean_recovered():
    T = _truth()
    ref = _shifted(T, np.zeros(2), (0.05, 0.02))
    ep = _shifted(T, np.array([0.4, -0.3]), (-0.20, 0.10))
    r = lean.relative_lean(ep, ref, list(T))
    assert np.allclose(r["da"], [-0.25, 0.08], atol=0.03), r["da"]
    assert np.allclose(r["db"], [0.4, -0.3], atol=0.1), r["db"]


def test_gauge_is_zero_mean_lean():
    rel = {"a": {"da": np.array([-0.2, -0.1])}, "b": {"da": np.array([0.1, 0.0])}}
    a_ref, sig, n = rc.gauge(rel, 0.15)
    leans = [a_ref, a_ref + rel["a"]["da"], a_ref + rel["b"]["da"]]
    assert np.allclose(np.mean(leans, axis=0), 0, atol=1e-12)
    assert abs(sig - 0.15 / math.sqrt(3)) < 1e-12 and n == 3


def test_committed_reconcile_runs_and_is_consistent():
    cfg = json.load(open(os.path.join(OFFICE, "reconcile_config.json")))
    out = rc.run(cfg, OFFICE)
    area_ft2 = out["areaM2"] * 10.7639
    assert 2450 < area_ft2 < 2750, area_ft2
    assert out["areaM2Sd"] * 10.7639 < 80
    assert out["conflicts"] == [], out["conflicts"]
    # the relative lean of the 2020 epoch against 2023 is about (-0.22, -0.14) +- 0.1
    d20 = out["relative"]["city-2020"]["da"]
    assert abs(d20[0] + 0.22) < 0.1 and abs(d20[1] + 0.14) < 0.1
    # lines used in the regression agree to a few cm across the City epochs after correction
    for k in ("N_eave", "S_main", "G_west", "Ridge"):
        assert (out["lines"][k]["sdBetweenEpochsM"] or 0) < 0.08, k
    # the 2011 and 2018 Wayback check epochs show no shape change on the eave lines (|z| < 3)
    for e, c in out["checkEpochs"].items():
        for k in ("N_eave", "S_main", "G_west"):
            assert abs(c["lines"][k]["z"]) < 3, (e, k, c["lines"][k])


def test_committed_outputs_match_a_rerun():
    cfg = json.load(open(os.path.join(OFFICE, "reconcile_config.json")))
    out = rc.run(cfg, OFFICE)
    gj = json.load(open(os.path.join(OFFICE, "consensus.geojson")))
    assert gj["crs"]["properties"]["name"].endswith("EPSG::6514")
    poly = [f for f in gj["features"] if f["properties"]["kind"] == "roofOutline"][0]["properties"]
    assert abs(poly["planAreaM2"] - out["areaM2"]) < 0.05
    ans = json.load(open(os.path.join(OFFICE, "answers.json")))
    assert 3.5 < ans["a_east_eave"]["E_up"]["garageEastEaveBeyondWallM"] < 5.0


def test_follow_up_files():
    pen = json.load(open(os.path.join(OFFICE, "penetrations.json")))
    byname = {i["name"]: i for i in pen["items"]}
    ch = byname["east brick chimney structure (both caps, centre)"]
    assert ch["sdBetweenEpochsM"] < 0.4 and 1.0 < ch["meanLocalM"][0] < 2.5
    for k in ("pipe boot A (main south slope)", "pipe boot B (main south slope)", "pipe boot C (garage east plane)"):
        assert byname[k]["sdBetweenEpochsM"] < 0.25
    er = json.load(open(os.path.join(OFFICE, "edge_reading_2023.json")))
    assert er["N_eave"]["reading"].startswith("outer lip") and er["S_main"]["reading"].startswith("outer lip")
    ef = json.load(open(os.path.join(OFFICE, "edge_fits.json")))
    assert ef["edges"]["N_eave"]["edgeReading2023"]["inwardToDripEdgeM"][0] == 0.11


def test_garage_ridge_and_mapping():
    gr = json.load(open(os.path.join(OFFICE, "garage_ridge.json")))
    s = gr["southEndAtGableEdge"]["local_m"]
    assert abs(s[0] - 4.3) < 0.3 and abs(s[1] + 12.3) < 0.3
    assert 0.4 < gr["gableFractionFromWestCorner"][0] < 0.6
    assert abs(gr["lidarPlanesEstimate"]["southEnd_local_m"][0] - s[0]) < 0.5
    pen = json.load(open(os.path.join(OFFICE, "penetrations.json")))
    m = pen["mappingToOwnerFacts"]["map"]
    assert any(x["owner"] == "flue" for x in m) and all(0 < x["confidence"] <= 1 for x in m)
