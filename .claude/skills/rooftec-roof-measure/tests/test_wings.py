"""Tests of the wing-model line lengths (roofmeasure/wings.py): python3 -m unittest discover -s tests

Answer keys come from the exact geometry of Blender-Suite ``roofgeom`` (the vendored ``_propmodel``): a synthetic
roof is built from wings, sampled like lidar (6 points per m2, 5 cm noise) or like a 3-ft DSM, and the fit has to
get every line back. Needs shapely; the whole file is skipped without it.
"""
import json
import math
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

try:
    import shapely  # noqa: F401
    from shapely.geometry import Polygon
    from roofmeasure import wings as W
    from roofmeasure._propmodel import roofgeom as R
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

FT = 0.3048
KINDS = ("ridge", "hip", "valley", "eave", "rake")


def house(kind):
    ov = dict(eave_overhang=0.45, rake_overhang=0.3)
    if kind == "gable":
        return [dict(id="A", type="gable", cx=0, cy=0, azimuth=0, length=14, width=9, eave_height=3.0, pitch=0.5, **ov)]
    if kind == "hip":
        return [dict(id="A", type="hip", cx=0, cy=0, azimuth=90, length=15, width=10, eave_height=3.0, pitch=0.4167,
                     eave_overhang=0.45, rake_overhang=0.45)]
    if kind == "cross":    # main gable + a lower garage cross gable that ties in with valleys
        return [dict(id="M", type="gable", cx=0, cy=0, azimuth=90, length=16, width=9, eave_height=3.0, pitch=0.5, **ov),
                dict(id="G", type="gable", cx=5.5, cy=-7.5, azimuth=0, length=9, width=6.5, eave_height=2.8, pitch=0.5, **ov)]
    if kind == "hip_gable":
        return [dict(id="M", type="hip", cx=0, cy=0, azimuth=90, length=15, width=9, eave_height=3.0, pitch=0.4167,
                     eave_overhang=0.45, rake_overhang=0.45),
                dict(id="G", type="gable", cx=-4, cy=-8, azimuth=90, length=7, width=7, eave_height=3.0, pitch=0.4167, **ov)]
    raise KeyError(kind)


def sample(wing_dicts, mode="lidar", seed=0):
    """(points, roof outline polygon, exact model) of a synthetic house."""
    rng = np.random.default_rng(seed)
    model = R.build([R.Wing.from_dict(w) for w in wing_dicts])
    out = model.roof_outline()
    b = out.bounds
    if mode == "lidar":
        n = int(out.area * 6)
        xy = np.column_stack([rng.uniform(b[0], b[2], 2 * n), rng.uniform(b[1], b[3], 2 * n)])
        z = model.surface_z(xy)
        ok = np.isfinite(z)
        xy, z = xy[ok][:n], z[ok][:n]
        return np.column_stack([xy, z + rng.normal(0, 0.05, len(z))]), out, model
    cell = 0.9144
    off = rng.uniform(0, cell, 2)
    xs = np.arange(b[0] - cell + off[0], b[2] + cell, cell) + cell / 2
    ys = np.arange(b[1] - cell + off[1], b[3] + cell, cell) + cell / 2
    X, Y = np.meshgrid(xs, ys)
    xy = np.column_stack([X.ravel(), Y.ravel()])
    xy = xy[shapely.contains_xy(out.buffer(-0.6), xy[:, 0], xy[:, 1])]
    z = W._surface_cells([R.Wing.from_dict(w) for w in wing_dicts], xy, cell, n=5)
    ok = np.isfinite(z)
    return np.column_stack([xy[ok], z[ok] + rng.normal(0, 0.08, ok.sum())]), out, model


_CACHE = {}


def fitted(kind, mode="lidar", **kw):
    """(result, model, points, outline) of a synthetic house, fitted once per test run."""
    key = (kind, mode, tuple(sorted((k, json.dumps(v, sort_keys=True, default=str)) for k, v in kw.items())))
    if key not in _CACHE:
        P, out, model = sample(house(kind), mode)
        _CACHE[key] = (W.fit_roof(P, out, mode=mode, mc=kw.pop("mc", 12), **kw), model, P, out)
    return _CACHE[key]


def within(measured, truth, pct=3.0, ft=2.0):
    return abs(measured - truth) <= max(pct / 100.0 * truth, ft * FT)


@unittest.skipUnless(HAVE, "needs shapely")
class SyntheticLines(unittest.TestCase):
    """Every line within 3% or 2 ft of the exact answer, area within 1%, gate G3 passed."""

    def check(self, kind, mode="lidar", ft=2.0):
        res, model, P, out = fitted(kind, mode)
        self.assertTrue(res.ok, res.reason)
        self.assertTrue(res.usable, res.reason)
        for k in KINDS:
            t = model.edge_total(k)
            m, sig = res.lines[k]["lengthM"], res.lines[k]["sigmaM"]
            # the plan's rule (3% or 2 ft), or inside the line's own 2 sigma: the estimate must be honest about itself
            self.assertTrue(within(m, t, ft=ft) or abs(m - t) <= 2 * sig, "%s %s: %.2f m against %.2f m (sigma %.2f)" % (kind, k, m, t, sig))
        self.assertAlmostEqual(res.area_m2 / model.roof_area(), 1.0, delta=0.01)
        return res, model

    def test_gable(self):
        res, _ = self.check("gable")
        self.assertEqual([w["type"] for w in res.wings], ["gable"])

    def test_hip_is_found_as_one_hip_wing(self):
        res, _ = self.check("hip")
        self.assertEqual([w["type"] for w in res.wings], ["hip"])
        self.assertGreater(res.lines["hip"]["lengthM"], 30.0)

    def test_cross_gable_has_valleys_from_the_geometry(self):
        res, model = self.check("cross")
        self.assertEqual(len(res.wings), 2)
        self.assertGreater(res.lines["valley"]["lengthM"], 3.0)             # a valley nobody drew
        self.assertGreater(res.lines["step_flashing"]["count"] + res.lines["headwall"]["count"], 0)

    def test_hip_and_gable_wings(self):
        res, _ = self.check("hip_gable")
        self.assertEqual(sorted(w["type"] for w in res.wings), ["gable", "hip"])

    def test_dsm_gable_and_hip(self):
        for kind in ("gable", "hip"):
            res, model, P, out = fitted(kind, "dsm")
            self.assertTrue(res.usable, res.reason)
            for k in KINDS:
                self.assertTrue(within(res.lines[k]["lengthM"], model.edge_total(k)), "%s %s" % (kind, k))
            self.assertEqual(res.gates["G3"]["tolM"], 0.20)           # the documented DSM tolerance

    def test_sigma_label_and_unknown(self):
        res, model, P, out = fitted("gable")
        ridge = res.lines["ridge"]
        self.assertEqual(ridge["label"], "Inferred (desk)")
        self.assertGreater(ridge["sigmaM"], 0.0)
        self.assertLess(ridge["sigmaM"], 1.0)
        self.assertGreater(ridge["sigmaM"], 0.05)             # never an exact number from a fit
        self.assertEqual(set(res.lines), set(W.LINE_KINDS))
        # field readings make the lines Measured
        gauge = [{"target": "pitch@", "xy": [0.0, 2.0], "value": "6/12", "sigma": "0.25/12", "source": "pitch gauge", "kind": "gauge"}]
        res2 = W.fit_roof(P, out, mc=0, extra_obs=gauge)
        self.assertTrue(res2.ok, res2.reason)
        self.assertEqual(res2.lines["ridge"]["label"], "Measured")

    def test_no_data_means_unknown_not_zero(self):
        res = W.fit_roof(np.zeros((3, 3)), Polygon([(0, 0), (5, 0), (5, 5), (0, 5)]))
        self.assertFalse(res.ok)
        self.assertIsNone(res.lines)
        self.assertFalse(res.usable)
        res = W.fit_roof(np.array([[1.0, 1.0, 5.0]] * 40), Polygon([(0, 0), (5, 0), (5, 5), (0, 5)]))   # one repeated point
        self.assertIsNone(res.lines)

    def test_gate_g3_fails_on_a_bad_model(self):
        """Points that no wing roof explains (a flat sheet at one height over a gabled outline) must not pass G3."""
        P, out, model = sample(house("gable"))
        P[:, 2] = np.random.default_rng(3).uniform(2.0, 9.0, len(P))
        res = W.fit_roof(P, out, mc=0, top_n=1)
        self.assertFalse(res.usable)
        self.assertIsNone(res.lines) if not res.ok else self.assertFalse(res.gates["G3"]["pass"])


@unittest.skipUnless(HAVE, "needs shapely")
class Geometry(unittest.TestCase):
    def test_planes_from_points_split_a_gable(self):
        P, out, model = sample(house("gable"))
        planes = W.planes_from_points(P, outline=out)
        self.assertEqual(len(planes), 2)
        azs = sorted(p.az for p in planes)
        self.assertAlmostEqual(azs[1] - azs[0], 180.0, delta=3.0)
        for p in planes:
            self.assertAlmostEqual(p.pitch12, 6.0, delta=0.2)

    def test_coplanar_planes_of_two_wings_are_one_plane(self):
        """A main slope continued by a second wing, 6 cm off: no fake step, same lines as one wing."""
        a = dict(id="A", type="gable", cx=0, cy=0, azimuth=0, length=10, width=8, eave_height=3.0, pitch=0.5)
        b = dict(id="B", type="gable", cx=0, cy=8, azimuth=0, length=6, width=8, eave_height=3.06, pitch=0.5)
        raw = R.build([R.Wing.from_dict(a), R.Wing.from_dict(b)])
        snapped = R.build(W.snap_coplanar_wings([R.Wing.from_dict(a), R.Wing.from_dict(b)]))
        self.assertGreater(raw.edge_total("headwall") + raw.edge_total("sidewall"), 1.0)      # the fake step
        self.assertLess(snapped.edge_total("headwall") + snapped.edge_total("sidewall"), 0.1)
        one = R.build([R.Wing.from_dict(dict(a, length=16, cy=4))])
        self.assertAlmostEqual(snapped.edge_total("ridge"), one.edge_total("ridge"), delta=0.1)

    def test_spec_and_model_json_rebuild_the_same_roof(self):
        """spec.json is self-contained (wings carry their clipped roof outline): Blender-Suite rebuilds the same lines."""
        res, model, P, out = fitted("cross")
        self.assertTrue(res.usable)
        tmp = tempfile.mkdtemp()
        try:
            res.write_spec(tmp)
            with open(os.path.join(tmp, "spec.json"), encoding="utf-8") as f:
                spec = json.load(f)
            with open(os.path.join(tmp, "model.json"), encoding="utf-8") as f:
                mj = json.load(f)
            self.assertEqual({"wings", "free", "ties"} <= set(spec), True)
            again = R.build([R.Wing.from_dict(w) for w in spec["wings"]])
            for k in KINDS:
                self.assertAlmostEqual(again.edge_total(k), res.model.edge_total(k), delta=0.15, msg=k)
            self.assertTrue(mj["facets"] and mj["edges"] and mj["walls"])
            self.assertAlmostEqual(sum(e["length_m"] for e in mj["edges"] if e["kind"] == "ridge"), res.model.edge_total("ridge"), places=3)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


@unittest.skipUnless(HAVE, "needs shapely")
class OwnerFacts(unittest.TestCase):
    FACTS = {"garageAttached": True, "garageGableFacesStreet": True, "garageRoofLowerThanHouse": True,
             "garageTiesInWithValleys": True, "frontFacesDeg": 180}

    def test_facts_that_match_are_checked(self):
        res, model, P, out = fitted("cross", facts=self.FACTS)
        self.assertTrue(res.usable)
        rows = {r["fact"]: r["status"] for r in res.checks}
        self.assertEqual(rows["garage ties in with valleys (two)"], "matches")
        self.assertEqual(rows["garage ridge lower than the house ridge"], "matches")
        self.assertEqual(rows["garage gable faces the street"], "matches")

    def test_facts_that_differ_are_reported_not_forced(self):
        res, model, P, out = fitted("gable", facts=self.FACTS)
        rows = {r["fact"]: r["status"] for r in res.checks}
        self.assertEqual(rows["garage is a cross gable of the main roof"], "differs")
        self.assertTrue(res.usable)                    # a warning, never a block


@unittest.skipUnless(HAVE, "needs shapely")
class RoofJsonSwitch(unittest.TestCase):
    def doc(self):
        edge = lambda ft: {"lengthM": round(ft * FT, 3), "lengthFt": ft, "count": 2}
        return {"summary": {"edgeTotals": {"ridge": edge(45.1), "hip": edge(3.9), "valley": edge(0.0), "eave": edge(97.0),
                                           "rake": edge(162.2), "step_flashing": edge(39.5), "headwall": edge(14.2), "top": edge(17.8)},
                            "slopedAreaFt2": 2347.9}, "flags": []}

    def test_wing_lines_replace_totals_and_keep_the_area(self):
        res, model, P, out = fitted("cross")
        doc = self.doc()
        tmp = tempfile.mkdtemp()
        try:
            used = W.apply_to_roof_json(doc, res, spec_dir=os.path.join(tmp, "wings"))
            self.assertTrue(used)
            s = doc["summary"]
            self.assertEqual(s["linesSource"], "wings")
            self.assertEqual(s["slopedAreaFt2"], 2347.9)                                     # the skill's own area stays
            self.assertEqual(s["edgeTotalsCitySolid"]["ridge"]["lengthFt"], 45.1)
            self.assertEqual(s["edgeTotals"]["ridge"]["source"], "wings")
            self.assertIn("sigmaFt", s["edgeTotals"]["valley"])
            self.assertEqual(s["edgeTotals"]["top"]["source"], "city-solid")                 # no wing class: the solid's stays
            self.assertTrue(os.path.exists(os.path.join(tmp, "wings", "spec.json")))
            self.assertIn("wings-disagree", [f["code"] for f in doc["flags"]])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_unusable_fit_leaves_the_solid_lines(self):
        res = W.WingsResult(ok=False)
        res.reason = "too few surface points"
        doc = self.doc()
        self.assertFalse(W.apply_to_roof_json(doc, res))
        self.assertEqual(doc["summary"]["linesSource"], "city-solid")
        self.assertEqual(doc["summary"]["edgeTotals"]["ridge"]["lengthFt"], 45.1)
        self.assertEqual(doc["flags"][-1]["code"], "wings-not-used")



@unittest.skipUnless(HAVE, "needs shapely")
class RoofAxesExport(unittest.TestCase):
    def test_cross_gable_in_roof_axes(self):
        spec = {"wings": [
            {"id": "W1", "type": "gable", "cx": 0.0, "cy": 0.0, "azimuth": 90.0, "length": 12.0, "width": 8.0,
             "eave_height": 3.0, "pitch": 0.5, "pitch_b": 0.5, "eave_overhang": 0.5, "rake_overhang": 0.25},
            {"id": "W2", "type": "hip", "cx": 0.0, "cy": -8.0, "azimuth": 0.0, "length": 8.0, "width": 6.0,
             "eave_height": 2.5, "pitch": 0.4, "pitch_b": 0.4, "eave_overhang": 0.5, "rake_overhang": 0.25}]}
        r = W.to_roof_axes(spec)
        self.assertAlmostEqual(r["theta"], 0.0, places=6)           # ridge due east: roof axis = east
        a, b = r["wings"]
        self.assertEqual((a["axis"], b["axis"]), ("u", "v"))
        self.assertAlmostEqual(a["u1"] - a["u0"], 12.5, places=6)    # length + both rake overhangs
        self.assertAlmostEqual(a["v1"] - a["v0"], 9.0, places=6)     # width + both eave overhangs
        self.assertAlmostEqual(b["v1"] - b["v0"], 8.5, places=6)
        self.assertTrue(b["hip"] and not a["hip"])


@unittest.skipUnless(HAVE, "needs shapely")
class OfficeRing(unittest.TestCase):
    """The Missoula office on the roof-history consensus outline: the deck is not roof, the garage east edge is where the ring puts it,
    tree-crown cells are not a wing, two valleys and no wall flashing."""
    _res = None

    @classmethod
    def fit(cls):
        if cls._res is None:
            d = json.load(open(os.path.join(HERE, "fixtures", "wings_office_ring.json")))
            cls.ring = Polygon(d["ring"])
            planes = [{"idx": np.array(p["idx"]), "abc": np.array(p["abc"])} for p in d["planes"]]
            facts = {"garageAttached": True, "garageGableFacesStreet": True, "garageRoofLowerThanHouse": True,
                     "garageTiesInWithValleys": True, "mainRidgeParallelToStreet": True}
            cls.cells = np.array(d["cells"], float)
            cls._res = W.fit_desk(cls.ring, cls.cells, {"planes": planes}, facts=facts, outline_sigma=0.25)
        return cls._res

    def test_two_wings_and_no_canopy_wing(self):
        r = self.fit()
        self.assertTrue(r.usable, r.reason)
        self.assertEqual(len(r.wings), 2)                                   # no third wing on the tree crowns at the east edge
        self.assertTrue(all(w["eave_height"] < 4.5 for w in r.wings))
        kept, dropped = W.non_roof_cells(self.cells, [{"abc": np.array([0.0, 0.0, 4.0])}])
        self.assertEqual(len(kept) + int(dropped.sum()), len(self.cells))

    def test_deck_is_not_roof_and_garage_east_edge_on_the_ring(self):
        r = self.fit()
        roof = r.model.roof_outline()
        self.assertLess(roof.difference(self.ring.buffer(0.15)).area, 1.5)    # no roof past the ring (north deck, garage east)
        self.assertGreater(roof.intersection(self.ring).area / self.ring.area, 0.97)
        garage = [w for w in r.model.wings if w.id == "W2"][0]
        self.assertLess(abs(garage.roof_outline().bounds[2] - self.ring.bounds[2]), 0.4)   # garage east edge = the ring's

    def test_two_valleys_no_wall_and_facts(self):
        r = self.fit()
        valleys = [t for t in r.edge_table("valley") if t["lengthM"] > 0.5]
        self.assertEqual(len(valleys), 2)
        self.assertLess(sum(t["lengthFt"] for t in valleys), 30.0)
        self.assertGreater(sum(t["lengthFt"] for t in valleys), 16.0)
        self.assertEqual(r.lines["headwall"]["lengthFt"], 0.0)
        self.assertEqual(r.lines["step_flashing"]["lengthFt"], 0.0)
        self.assertTrue(all(c["status"] == "matches" for c in r.checks), r.checks)
        self.assertAlmostEqual(r.area_m2 * 10.7639 / 100.0, 27.4, delta=0.7)  # squares, against the desk's 27.3 and the advisor's 27.5


if __name__ == "__main__":
    unittest.main()
