"""Offline tests for the Missoula desk estimate (plane fit, outline, edges, true-north azimuth, the office end to end).

python3 -m unittest discover -s tests   (from the skill folder). Needs numpy, pillow and shapely 2.1+.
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

from shapely.geometry import Polygon  # noqa: E402
from shapely import affinity  # noqa: E402

from roofmeasure import cityapi, export, mt_desk, mt_export, mt_pipeline, mt_proj, mt_sources as S, planes as PL  # noqa: E402

FIX = os.path.join(HERE, "fixtures", "mt", "cache")
PS = 0.9144


def synth_cells(F, height, seed=0, noise=0.03, ps=PS):
    """Raster cell centres inside the outline (shrunk like the pipeline does) with z = height(x, y) + noise."""
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = F.bounds
    off = rng.uniform(0, ps, 2)
    xs = np.arange(x0 - 2, x1 + 2, ps) + off[0]
    ys = np.arange(y0 - 2, y1 + 2, ps) + off[1]
    X, Y = np.meshgrid(xs, ys)
    import shapely
    inner = shapely.contains_xy(F.buffer(-mt_desk.ERODE_M), X, Y)
    z = height(X[inner], Y[inner]) + rng.normal(0, noise, inner.sum())
    return np.column_stack([X[inner], Y[inner], z])


def gable(rot_deg, pitch_in12=6.0, L=12.0, W=8.0, eave=3.0):
    """12 x 8 m gable, ridge along its long axis, rotated rot_deg counter-clockwise about the origin."""
    t = pitch_in12 / 12.0
    F = affinity.rotate(Polygon([(-L / 2, -W / 2), (L / 2, -W / 2), (L / 2, W / 2), (-L / 2, W / 2)]), rot_deg, origin=(0, 0))
    c, s = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))

    def height(x, y):
        v = -s * x + c * y            # across the ridge, in the roof's own axes
        return eave + t * (W / 2 - np.abs(v))
    return F, height


def run_model(F, P):
    res = mt_desk.estimate(F, P)
    m = PL.build_model(res["faces"] + res["walls"], unit_m=1.0, origin=(0.0, 0.0, 0.0))
    return res, m


class Planes(unittest.TestCase):
    def test_gable_pitch_area_lines(self):
        F, h = gable(30.0, 6.0)
        res, m = run_model(F, synth_cells(F, h))
        self.assertEqual(len(m.planes), 2)
        for p in m.planes:
            self.assertAlmostEqual(p["pitchIn12"], 6.0, delta=0.25)
        exact = F.area / math.cos(math.atan(0.5))
        self.assertAlmostEqual(m.sloped_area / exact, 1.0, delta=0.01)
        t = m.totals()
        self.assertAlmostEqual(t["ridge"]["lengthM"], 12.0, delta=0.3)
        self.assertAlmostEqual(t["eave"]["lengthM"], 24.0, delta=0.5)
        self.assertEqual(t["valley"]["count"], 0)
        self.assertEqual(t["hip"]["count"], 0)
        self.assertAlmostEqual(t["rake"]["lengthM"], 4 * 4.0 / math.cos(math.atan(0.5)), delta=0.6)

    def test_gable_azimuth_follows_the_roof(self):
        F, h = gable(0.0, 6.0)       # ridge east-west: faces north and south
        _, m = run_model(F, synth_cells(F, h))
        az = sorted(round(p["azimuthGridDeg"]) for p in m.planes)
        self.assertLessEqual(abs(az[0] - 0), 2)
        self.assertLessEqual(abs(az[1] - 180), 2)

    def test_hip_roof(self):
        L, W, t = 14.0, 9.0, 0.5
        F = Polygon([(-L / 2, -W / 2), (L / 2, -W / 2), (L / 2, W / 2), (-L / 2, W / 2)])
        h = lambda x, y: 3.0 + t * np.minimum.reduce([x + L / 2, L / 2 - x, y + W / 2, W / 2 - y])   # noqa: E731
        res, m = run_model(F, synth_cells(F, h))
        self.assertEqual(len(m.planes), 4)
        tot = m.totals()
        self.assertEqual(tot["hip"]["count"], 4)
        self.assertEqual(tot["ridge"]["count"], 1)
        self.assertAlmostEqual(tot["ridge"]["lengthM"], L - W, delta=0.7)
        for p in m.planes:
            self.assertAlmostEqual(p["pitchIn12"], 6.0, delta=0.4)

    def test_cross_gable_has_valleys(self):
        main = Polygon([(-8, -4), (8, -4), (8, 4), (-8, 4)])
        wing = Polygon([(-2, 4), (2, 4), (2, 12), (-2, 12)])
        F = main.union(wing)
        t = 0.5

        def h(x, y):
            main_h = 3.0 + t * (4 - np.abs(y))
            wing_h = 3.0 + t * (2 - np.abs(x)) + t * (-0.0)
            # wing ridge is at the same height as the main ridge: it meets the main roof along the valleys
            wing_h = wing_h + t * 2.0
            return np.where(y > 0, np.maximum(main_h, np.where(np.abs(x) < 2, wing_h, -9)), main_h)
        res, m = run_model(F, synth_cells(F, h, noise=0.02))
        tot = m.totals()
        self.assertGreaterEqual(len(m.planes), 4)
        self.assertGreaterEqual(tot["valley"]["count"], 1)

    def test_small_plane_is_merged_not_kept(self):
        F, h = gable(0.0, 6.0)
        P = synth_cells(F, h)
        res = mt_desk.estimate(F, P)
        self.assertEqual(len(res["planes"]), 2)

    def test_flat_roof_has_no_azimuth(self):
        F = Polygon([(-5, -4), (5, -4), (5, 4), (-5, 4)])
        _, m = run_model(F, synth_cells(F, lambda x, y: 3.0 + 0 * x))
        self.assertEqual(len(m.planes), 1)
        self.assertIsNone(m.planes[0]["azimuthGridDeg"])
        self.assertAlmostEqual(m.sloped_area, F.area, delta=0.5)

    def test_tied_pitch_for_opposite_faces(self):
        F, h = gable(0.0, 6.0)
        t = 0.5

        def lopsided(x, y):     # south face 6.1/12, north face 5.9/12
            return 3.0 + np.where(y < 0, 0.5083 * (4 + y), 0.4917 * (4 - y)) * 1.0
        res = mt_desk.estimate(F, synth_cells(F, lopsided, noise=0.0))
        ps = sorted(round(s["pitchDeg"], 2) for s in res["stats"])
        self.assertAlmostEqual(ps[0], ps[1], places=2)
        self.assertTrue(all(s["tied"] for s in res["stats"]))


class TrueNorth(unittest.TestCase):
    def test_grid_south_face_is_true_176_7(self):
        """A plane that faces grid south (the raster's own -y axis) faces true azimuth 176.7 at Missoula."""
        lon, lat = -114.0348, 46.8294
        fr = S.LocalFrame(lon, lat)
        gx0, gy0 = fr.gx0, fr.gy0
        # roof in GRID coordinates: ridge along grid x, faces grid north and grid south, 6/12
        t = 0.5
        gxs = np.arange(-10, 10, PS) + gx0
        gys = np.arange(-8, 8, PS) + gy0
        GX, GY = np.meshgrid(gxs, gys)
        Zg = 3.0 + t * (4 - np.abs(GY - gy0))
        keep = np.abs(GY - gy0) < 3.6
        X, Y = fr.from_grid(GX, GY)
        P = np.column_stack([X[keep], Y[keep], Zg[keep]])
        ring = np.array([[-10, -4], [10, -4], [10, 4], [-10, 4]], float)
        rx, ry = fr.from_grid(ring[:, 0] + gx0, ring[:, 1] + gy0)
        F = Polygon(np.column_stack([rx, ry]))
        import shapely
        P = P[shapely.contains_xy(F.buffer(-mt_desk.ERODE_M), P[:, 0], P[:, 1])]
        _, m = run_model(F, P)
        az = sorted(p["azimuthGridDeg"] for p in m.planes)
        # grid north face -> true 356.7 ; grid south face -> true 176.7
        self.assertTrue(any(abs(a - 176.7) <= 1.5 for a in az), az)
        self.assertTrue(any(abs(((a - 356.7) + 180) % 360 - 180) <= 1.5 for a in az), az)


class Outline(unittest.TestCase):
    def test_canopy_notch_is_filled_but_a_ground_notch_is_not(self):
        main = Polygon([(-8, -4), (8, -4), (8, 4), (-8, 4)])
        notch = Polygon([(-8, 2), (-4, 2), (-4, 4), (-8, 4)])
        F = main.difference(notch)
        t = 0.5
        h = lambda x, y: 3.0 + t * (4 - np.abs(y))    # noqa: E731
        P = synth_cells(F, h)
        planes = mt_desk.ransac_planes(P)
        for pl in planes:
            pl["cellsxy"] = P[pl["idx"], :2]
        xs = np.arange(-12, 12, PS)
        ys = np.arange(-6, 8, PS)
        X, Y = np.meshgrid(xs, ys)
        Z = h(X, Y) + 0.0
        # tree in the notch: 5 m above the roof
        inn = (X > -8) & (X < -4) & (Y > 2) & (Y < 4)
        Zt = np.where(inn, Z + 5.0, Z)
        out, filled = mt_desk.canopy_fill(F, planes, X, Y, Zt)
        self.assertEqual(len(filled), 1)
        self.assertGreater(out.area, F.area + 3.0)      # the hull triangle of the notch (4 m2 of its 8) is filled
        self.assertLessEqual(out.area, main.area + 0.1)
        # ground in the notch (no roof there): not filled
        Zg = np.where(inn, 0.0, Z)
        out2, filled2 = mt_desk.canopy_fill(F, planes, X, Y, Zg)
        self.assertEqual(len(filled2), 0)
        self.assertAlmostEqual(out2.area, F.area, delta=0.01)

    def test_trace_coordinates(self):
        fr = S.LocalFrame(-114.0348, 46.8294)
        tr = mt_pipeline.outline_from_trace({"coords": "local", "outline": [[0, 0], [1, 0], [1, 1]]}, fr)
        self.assertEqual(tr.tolist(), [[0, 0], [1, 0], [1, 1]])
        mx, my = fr.to_merc(5.0, 7.0)
        tr = mt_pipeline.outline_from_trace({"coords": "merc", "outline": [[float(mx), float(my)]]}, fr)
        self.assertAlmostEqual(float(tr[0, 0]), 5.0, places=6)
        self.assertAlmostEqual(float(tr[0, 1]), 7.0, places=6)
        info = {"x0": -10.0, "y0": 10.0, "mPerPx": 0.1}
        tr = mt_pipeline.outline_from_trace({"coords": "aerial-px", "outline": [[100, 50]]}, fr, info)
        self.assertEqual(tr.tolist(), [[0.0, 5.0]])
        with self.assertRaises(cityapi.LookupError_):
            mt_pipeline.outline_from_trace({"coords": "nope", "outline": [[0, 0]]}, fr)


class Confidence(unittest.TestCase):
    def test_pitch_rating(self):
        self.assertEqual(mt_export.pitch_rating(40, 0.2), "good")
        self.assertEqual(mt_export.pitch_rating(12, 1.5), "fair")
        self.assertEqual(mt_export.pitch_rating(6, 0.2), "poor")
        self.assertEqual(mt_export.pitch_rating(40, float("nan")), "poor")

    def test_nearest_step(self):
        step, off = mt_export.nearest_step(math.degrees(math.atan(5.9 / 12)))
        self.assertEqual(step, 6)
        self.assertAlmostEqual(off, -0.1, places=2)


class Office(unittest.TestCase):
    """The Rooftec Missoula office (2238 42nd St), from the cached public answers in tests/fixtures/mt/cache."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.out = os.path.join(cls.tmp, "out")
        shutil.copytree(FIX, cls.out)
        http = cityapi.Http(offline=True)
        with open(os.path.join(os.path.dirname(HERE), "references", "office-example", "owner-facts.json"), encoding="utf-8") as f:
            cls.owner = json.load(f)
        cls.doc, cls.paths = mt_pipeline.run(http, cls.out, address="2238 42nd St, Missoula, MT", owner=cls.owner)
        cls.s = cls.doc["summary"]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_makes_no_request(self):
        # the run above used offline=True: a missing cache entry would have raised
        self.assertEqual(self.doc["footprintId"], 83288)

    def test_numbers(self):
        self.assertEqual(self.s["planeCount"], 4)
        self.assertGreater(self.s["squares"], 27.5)
        self.assertLess(self.s["squares"], 30.5)
        self.assertAlmostEqual(self.s["predominantPitchIn12"], 3.8, delta=0.3)
        tot = self.s["edgeTotals"]
        self.assertAlmostEqual(tot["ridge"]["lengthFt"], 90.0, delta=6)
        self.assertGreaterEqual(tot["valley"]["count"], 1)
        self.assertGreater(tot["eave"]["lengthFt"], 100)

    def test_azimuths_are_true_north(self):
        az = sorted(p["azimuthDeg"] for p in self.doc["planes"])
        # main roof faces 13.7 / 193.3 true; the cross wing 284 / 102
        self.assertTrue(any(abs(a - 13.7) < 2.0 for a in az), az)
        self.assertTrue(any(abs(a - 193.3) < 2.0 for a in az), az)
        self.assertAlmostEqual(self.doc["origin"]["gridConvergenceDeg"], -3.317, places=2)

    def test_tier_label_and_no_order_list(self):
        self.assertEqual(self.doc["measurement"]["tier"], "desk-estimate")
        self.assertFalse(self.doc["measurement"]["unlocksOrderList"])
        self.assertIn("Desk estimate from a 2019 survey: area within about 5 to 10%, pitch within about one step in twelve",
                      self.doc["measurement"]["label"])
        self.assertTrue(self.doc["fieldConfirm"]["required"])
        self.assertEqual(len(self.doc["fieldConfirm"]["tapes"]), 2)

    def test_every_value_has_provenance_and_nothing_is_verified(self):
        self.assertEqual(export.validate_roof_json(self.doc), [])
        for it in self.doc["planes"] + self.doc["edges"]:
            self.assertEqual(it["provenance"]["confidence"], "estimate")
        self.assertEqual(self.s["confidence"], "estimate")

    def test_flags(self):
        codes = {f["code"] for f in self.doc["flags"]}
        self.assertIn("desk-estimate", codes)
        sp = [f for f in self.doc["flags"] if f["code"] == "survey-predates-building"]
        self.assertEqual([f["severity"] for f in sp], ["review"])    # built 1965; the county shows a 2021 remodel (a review, not a block)
        self.assertFalse(self.s["siteCheckRequired"])
        self.assertIn("low-slope-underlayment", codes)               # all four faces fit under 4 in 12
        self.assertIn("outline-regularised", codes)

    def test_area_range_matches_the_label(self):
        ar = self.s["areaRange"]
        self.assertGreaterEqual(ar["plusMinusPct"], 4.0)
        self.assertLessEqual(ar["plusMinusPct"], 12.0)

    def test_outputs_exist_and_are_small(self):
        for k in ("roof", "glb", "report", "aerial", "overlay"):
            self.assertTrue(os.path.getsize(self.paths[k]) > 500, k)
        self.assertLess(os.path.getsize(self.paths["aerial"]) + os.path.getsize(self.paths["glb"]) + os.path.getsize(self.paths["roof"]), 150_000)
        with open(self.paths["report"], encoding="utf-8") as f:
            self.assertIn("Desk estimate from a 2019 survey", f.read())

    def test_glb_area_equals_summary(self):
        g = export.read_glb_json(self.paths["glb"])
        self.assertEqual(g["scenes"][0]["extras"]["tier"], "desk-estimate")
        self.assertAlmostEqual(self.doc["checks"]["glb"]["roofAreaM2"], self.s["slopedAreaM2"], delta=0.2)

    def test_aerial_maps_onto_the_local_frame(self):
        a = self.doc["aerial"]
        xs = [c[0] for p in self.doc["planes"] for c in p["polygon"]]
        ys = [c[1] for p in self.doc["planes"] for c in p["polygon"]]
        self.assertLess(a["x0"], min(xs))
        self.assertGreater(a["x0"] + a["widthPx"] * a["mPerPx"], max(xs))
        self.assertGreater(a["y0"], max(ys))
        self.assertLess(a["y0"] - a["heightPx"] * a["mPerPx"], min(ys))

    def test_property_record_is_filtered(self):
        txt = json.dumps(self.doc)
        for bad in ("Owner", "Deed", "Party", "Amount"):
            self.assertNotIn(bad, txt)
        self.assertEqual(self.doc["building"]["yearBuilt"], 1965)
        self.assertEqual(self.doc["building"]["yearRemodel"], 2021)
        self.assertTrue(all(a["year"] is None for a in self.doc["building"]["additions"]))   # unknown is never 0

    def test_labels_ranges_and_provenance_on_every_quantity(self):
        qs = self.doc["quantities"]
        self.assertTrue(qs)
        for q in qs:
            self.assertIn(q["valueLabel"], ("Draft", "Inferred", "Measured", "Illustrative"))
            self.assertNotEqual(q["valueLabel"], "Measured")      # nothing is measured by a desk estimate
            for k in ("source", "method", "unit", "capturedOn", "version", "override"):
                self.assertIn(k, q)
            self.assertIsNotNone(q["plusMinus"])
        area = next(q for q in qs if q["id"] == "slopedArea")
        self.assertEqual(area["valueLabel"], "Inferred")
        self.assertAlmostEqual(area["value"], self.s["squares"], delta=0.01)
        self.assertEqual(next(q for q in qs if q["id"] == "outlinePlanArea")["valueLabel"], "Draft")
        self.assertIn("drip edge", self.doc["outline"]["basis"])
        self.assertIn("Aerial: City of Missoula 2026", self.doc["credits"])

    def test_outline_regularised_with_before_and_after(self):
        o = self.doc["outline"]
        self.assertTrue(o["regularisation"]["applied"])
        self.assertAlmostEqual(o["regularisation"]["turnedDeg"], 7.3, delta=1.5)
        self.assertLess(o["regularised"]["corners"], o["raw"]["corners"])
        self.assertLess(abs(o["regularised"]["slopedAreaFt2"] / o["raw"]["slopedAreaFt2"] - 1), 0.03)

    def test_owner_facts_tags_penetrations_and_photo_check(self):
        tagged = [p for p in self.doc["planes"] if p.get("givenTag")]
        self.assertEqual(len(tagged), 2)
        self.assertEqual(tagged[0]["givenTag"]["source"], "owner")
        counts = {p["kind"]: p["count"] for p in self.doc["penetrations"] if p["count"] is not None}
        self.assertEqual(counts, {"chimney": 2, "flue": 1, "pipe": 3})
        rows = {r["item"].split(" (")[0]: r["result"] for r in self.doc["photoCheck"]}
        self.assertEqual(rows["Main ridge parallel to the street"], "matches")
        self.assertEqual(rows["Garage gable faces the street"], "matches")
        self.assertEqual(rows["Garage ridge slightly lower than the house ridge"], "matches")
        self.assertEqual(rows["Garage ties in with valleys, no wall"], "matches")
        self.assertEqual(self.doc["building"]["livingAreaSqft"], 1288)

    def test_takeoff_rules_low_slope(self):
        r = {x["id"]: x for x in self.doc["takeoffRules"]}
        self.assertIn("low-slope-underlayment", r)
        self.assertIn("R905.1.1", r["low-slope-underlayment"]["text"])
        self.assertNotIn("steep-charge-unknown", r)


class LinePlusMinus(unittest.TestCase):
    def test_line_range_is_at_least_the_study_share_and_ridge_valley_are_draft(self):
        doc, _ = mt_pipeline.run(cityapi.Http(offline=True), self._copy(), address="2238 42nd St, Missoula, MT", with_property=False)
        lines = {q["id"]: q for q in doc["quantities"] if q["id"].startswith("line-")}
        self.assertTrue(lines)
        for qid, q in lines.items():
            t = qid[5:]
            self.assertGreaterEqual(q["plusMinus"] + 0.01, mt_export.LINE_PM_FRAC[t] * q["value"], qid)
            self.assertEqual(q["valueLabel"], "Draft" if t in mt_export.LINE_DRAFT else "Inferred", qid)

    def _copy(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        out = os.path.join(d, "o")
        shutil.copytree(FIX, out)
        return out


if __name__ == "__main__":
    unittest.main()
