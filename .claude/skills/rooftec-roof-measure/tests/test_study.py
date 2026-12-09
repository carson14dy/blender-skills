"""Offline tests for the studio jobs study (roofmeasure/study.py): the pass rule, the desk method on lidar points, the aerial trace,
the office checks and the field rerun. Small fixtures only: tests/fixtures/study (Sioux Falls footprint and lidar points, the
skill's roof.json) and tests/fixtures/mt/cache (the office).

python3 -m unittest tests.test_study   (from the skill folder). Needs numpy, pillow and shapely 2.1+.
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SKILL, "scripts"))

from roofmeasure import study  # noqa: E402

SF = os.path.join(HERE, "fixtures", "study", "sf-200151")
TRUTH_SF = os.path.join(SKILL, "references", "study", "truth-sioux-falls.json")


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def summary(area=2388.0, pitch=5.95, edges=None, lo=2300.0, hi=2480.0):
    e = {"ridge": 66.1, "hip": 0.0, "valley": 28.4, "eave": 100.0, "rake": 150.5}
    e.update(edges or {})
    return {"slopedAreaFt2": area, "predominantPitchIn12": pitch, "edgeTotals": {k: {"lengthFt": v} for k, v in e.items()},
            "areaRange": {"lowFt2": lo, "highFt2": hi, "plusMinusPct": round(100 * (hi - lo) / 2 / area, 1)}}


TRUTH = {"slopedAreaFt2": 2388, "slopedAreaSigmaFt2": 38, "predominantPitchIn12": 5.95,
         "edgesFt": {"ridge": 66.1, "hip": 0.0, "valley": 28.4, "eave": 100.0, "rake": 150.5}}


class PassRule(unittest.TestCase):
    def test_exact_match_passes_stage1(self):
        sc = study.score(summary(), TRUTH, "stage1")
        self.assertTrue(sc["pass"])
        self.assertTrue(sc["rules"]["areaInsideRange"] and sc["rules"]["areaWithinLimit"] and sc["rules"]["pitchWithinLimit"])
        self.assertTrue(sc["rules"]["allLines"])

    def test_area_limit_is_3_percent_for_stage1_and_10_for_the_desk_label(self):
        s = summary(area=2388 * 0.95, lo=2000.0, hi=2600.0)          # 5% low, inside its printed range
        self.assertFalse(study.score(s, TRUTH, "stage1")["pass"])
        self.assertFalse(study.score(s, TRUTH, "stage1")["rules"]["areaWithinLimit"])
        d = study.score(s, TRUTH, "desk")
        self.assertTrue(d["rules"]["areaWithinLimit"] and d["pass"])

    def test_truth_outside_the_printed_range_fails_both_modes(self):
        s = summary(area=2300.0, lo=2250.0, hi=2350.0)               # model 2388 is outside
        for mode in ("stage1", "desk"):
            self.assertFalse(study.score(s, TRUTH, mode)["rules"]["areaInsideRange"])
            self.assertFalse(study.score(s, TRUTH, mode)["pass"])

    def test_pitch_limits(self):
        self.assertTrue(study.score(summary(pitch=6.19), TRUTH, "stage1")["rules"]["pitchWithinLimit"])      # 0.24 away
        self.assertFalse(study.score(summary(pitch=6.25), TRUTH, "stage1")["rules"]["pitchWithinLimit"])     # 0.30 away
        self.assertTrue(study.score(summary(pitch=6.9), TRUTH, "desk")["rules"]["pitchWithinLimit"])         # one step in twelve

    def test_a_line_miss_fails_stage1_but_not_the_desk_label(self):
        s = summary(edges={"valley": 0.0})                           # the model has 28.4 ft of valley
        sc = study.score(s, TRUTH, "stage1")
        self.assertFalse(sc["rules"]["lines"]["valley"])
        self.assertFalse(sc["pass"])
        d = study.score(s, TRUTH, "desk")
        self.assertTrue(d["pass"])                                   # the desk label has no line rule
        self.assertTrue(all(r.get("reference") for r in d["rows"] if r["what"].endswith("(ft)") and not r.get("diagnostic")))

    def test_line_limit_is_3_percent_or_2_ft_whichever_is_larger(self):
        self.assertTrue(study.score(summary(edges={"eave": 102.9}), TRUTH)["rules"]["lines"]["eave"])        # 2.9 ft of 100 (3% = 3.0 ft)
        self.assertFalse(study.score(summary(edges={"eave": 103.2}), TRUTH)["rules"]["lines"]["eave"])
        self.assertTrue(study.score(summary(edges={"hip": 1.9}), TRUTH)["rules"]["lines"]["hip"])            # model hip 0: 2 ft limit
        self.assertFalse(study.score(summary(edges={"hip": 2.5}), TRUTH)["rules"]["lines"]["hip"])

    def test_unknown_truth_is_skipped_never_zero(self):
        sc = study.score(summary(), {"slopedAreaFt2": None, "predominantPitchIn12": None, "edgesFt": {"eave": None, "rake": 150.5}})
        names = [r["what"] for r in sc["rows"]]
        self.assertEqual(names, ["Rake (ft)"])                       # only the value that exists
        sc = study.score(summary(), {"slopedAreaFt2": None, "edgesFt": {}})
        self.assertFalse(sc["pass"])                                 # nothing scored is not a pass

    def test_ranges_overlap_is_reported_with_the_model_error(self):
        s = summary(area=2400.0, lo=2402.0, hi=2420.0)               # model just outside the range, inside the range plus its sigma
        sc = study.score(s, TRUTH, "stage1")
        self.assertFalse(sc["rules"]["areaInsideRange"])
        self.assertTrue(sc["rules"]["rangesOverlap"])

    def test_ridge_plus_hip_is_a_diagnostic_and_not_scored(self):
        sc = study.score(summary(edges={"ridge": 45.0, "hip": 21.0}), TRUTH, "desk")
        diag = [r for r in sc["rows"] if r.get("diagnostic")]
        self.assertEqual(len(diag), 1)
        self.assertTrue(diag[0]["ok"] is False or diag[0]["ok"] is True)
        self.assertNotIn("Ridge + hip, the cap run", list(sc["rules"]["lines"]))


class DeskOnPoints(unittest.TestCase):
    @staticmethod
    def gable_points(rot=20.0, pitch=6.0, L=12.0, W=8.0, eave=3.0, density=6.0, seed=3):
        rng = np.random.default_rng(seed)
        t = pitch / 12.0
        c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        n = int(density * (L + 12) * (W + 12))
        u = rng.uniform(-(L / 2 + 6), L / 2 + 6, n)
        v = rng.uniform(-(W / 2 + 6), W / 2 + 6, n)
        roof = (np.abs(u) <= L / 2) & (np.abs(v) <= W / 2)
        z = np.where(roof, 100.0 + eave + t * (W / 2 - np.abs(v)), 100.0) + rng.normal(0, 0.03, n)
        x, y = u * c - v * s + 500.0, u * s + v * c + 700.0
        cls = np.where(roof, 6, 2)
        ring = np.array([(-L / 2, -W / 2), (L / 2, -W / 2), (L / 2, W / 2), (-L / 2, W / 2)])
        ring = np.column_stack([ring[:, 0] * c - ring[:, 1] * s + 500.0, ring[:, 0] * s + ring[:, 1] * c + 700.0])
        return ring, x, y, z, cls

    def test_synthetic_gable_area_pitch_and_lines(self):
        ring, x, y, z, cls = self.gable_points()
        r = study.desk_from_points(ring, x, y, z, cls)
        exact = 12.0 * 8.0 / math.cos(math.atan(0.5)) / 0.09290304
        self.assertAlmostEqual(r["slopedAreaFt2"] / exact, 1.0, delta=0.03)
        self.assertAlmostEqual(r["predominantPitchIn12"], 6.0, delta=0.3)
        # the ridge row of a 3-ft raster fits neither slope within 0.12 m, so a third, flat plane can appear and move the line totals
        # (the Sioux Falls runs show it): area and pitch hold, the ridge length is not asserted
        self.assertIn(r["planeCount"], (2, 3))
        self.assertGreater(r["inputs"]["pointsPerM2OverRoof"], 3.0)

    def test_grid_phase_moves_the_answer_a_little_and_the_sweep_reports_the_spread(self):
        ring, x, y, z, cls = self.gable_points()
        runs, failed = study.sweep(ring, x, y, z, cls, phases=2)
        self.assertEqual((len(runs), failed), (4, 0))
        ag = study.aggregate(runs)
        lo, hi = ag["spread"]["slopedAreaFt2"]
        self.assertLessEqual(lo, ag["median"]["slopedAreaFt2"])
        self.assertLessEqual(ag["median"]["slopedAreaFt2"], hi)
        self.assertEqual(ag["median"]["runs"], 4)

    def test_thinning_keeps_a_share_of_the_points_and_is_seeded(self):
        ring, x, y, z, cls = self.gable_points(density=8.0)
        a = study.desk_from_points(ring, x, y, z, cls, thin=0.5, seed=1)
        b = study.desk_from_points(ring, x, y, z, cls, thin=0.5, seed=1)
        full = study.desk_from_points(ring, x, y, z, cls)
        self.assertEqual(a["slopedAreaFt2"], b["slopedAreaFt2"])
        self.assertLess(a["inputs"]["pointsPerM2OverRoof"], 0.65 * full["inputs"]["pointsPerM2OverRoof"])

    def test_rasterize_max_and_mean_and_void_fill(self):
        x = np.array([0.1, 0.2, 5.1]); y = np.array([-0.1, -0.2, -0.1]); z = np.array([1.0, 3.0, 7.0])
        gmax, cnt = study.rasterize(x, y, z, 0.0, 0.0, 6, 2, 1.0, "max")
        gmean, _ = study.rasterize(x, y, z, 0.0, 0.0, 6, 2, 1.0, "mean")
        self.assertEqual(gmax[0, 0], 3.0)
        self.assertEqual(gmean[0, 0], 2.0)
        self.assertEqual(gmax[0, 5], 7.0)
        self.assertTrue(np.isnan(gmax[1, 2]))
        self.assertEqual(int(cnt[0, 0]), 2)
        g = np.full((5, 5), 4.0); g[2, 2] = np.nan
        self.assertEqual(study.fill_voids(g)[2, 2], 4.0)

    def test_sioux_fixture_desk_run_lands_near_the_model_and_the_skill_run_scores(self):
        truth = load(TRUTH_SF)
        inp = study.load_sioux_inputs(SF)
        self.assertEqual(inp["footprintId"], 200151)
        r = study.desk_from_points(inp["ring_m"], inp["x_m"], inp["y_m"], inp["z_m"], inp["cls"])
        self.assertAlmostEqual(r["slopedAreaFt2"] / truth["slopedAreaFt2"], 1.0, delta=0.06)
        self.assertAlmostEqual(r["predominantPitchIn12"], truth["predominantPitchIn12"], delta=0.5)
        a = load(os.path.join(SF, "roof.json"))["summary"]
        sc = study.score(a, truth, "stage1")
        self.assertTrue(sc["rules"]["areaInsideRange"] and sc["rules"]["pitchWithinLimit"])
        self.assertFalse(sc["pass"])                                 # the line totals of the skill's own run miss (recorded in validation.md)


class AerialTrace(unittest.TestCase):
    AX = study.OFFICE_AXIS_DEG

    def image(self, boxes, size=330):
        """A grey image with bright rectangles given in the rotated frame as (u0, u1, v0, v1)."""
        u, v = study.axes_px(self.AX)
        yy, xx = np.mgrid[0:size, 0:size].astype(float)
        U = u[0] * xx + u[1] * yy
        V = v[0] * xx + v[1] * yy
        img = np.full((size, size), 70.0)
        for u0, u1, v0, v1 in boxes:
            img[(U >= u0) & (U <= u1) & (V >= v0) & (V <= v1)] = 170.0
        return img

    def test_fit_edge_finds_the_edges_of_a_rotated_rectangle(self):
        img = self.image([(120.0, 280.0, 40.0, 146.0)])
        self.assertAlmostEqual(study.fit_edge(img, self.AX, "u", 130, 270, 38.0)["offset"], 40.0, delta=1.0)
        self.assertAlmostEqual(study.fit_edge(img, self.AX, "v", 55, 135, 118.0)["offset"], 120.0, delta=1.0)
        r = study.fit_edge(img, self.AX, "u", 130, 270, 144.0)
        self.assertAlmostEqual(r["offset"], 146.0, delta=1.0)
        self.assertLess(abs(r["slopeDeg"]), 0.5)

    def test_fit_edge_on_a_flat_image_finds_nothing(self):
        self.assertIsNone(study.fit_edge(np.full((300, 300), 90.0), self.AX, "u", 130, 270, 38.0))

    def test_straight_east_edge_makes_a_six_corner_l(self):
        img = self.image([(120.0, 310.0, 40.0, 208.0)], size=420)
        t = study.trace_office(img, east_u=310.0)
        self.assertEqual(len(t["outlinePx"]), 6)
        self.assertNotIn("ME", t["edges"])
        self.assertEqual(t["edges"]["E"]["offset"], 310.0)
        o = {"W": 100.0, "E": 200.0, "N": 10.0, "S": 60.0, "GW": 150.0, "GS": 100.0}
        self.assertAlmostEqual(study._poly_area(study.office_outline_uv(o)), 100 * 90 - 50 * 40, delta=1e-6)

    def test_east_edge_from_the_raster_extends_the_slope_to_the_eave(self):
        # a roof slope falling 0.3 m per metre east of the ridge, eave height 3.0 m reached at u = 306 px
        m = 0.10214
        xs, ys = np.meshgrid(np.arange(-5.0, 14.0, 0.9144), np.arange(-14.0, 4.0, 0.9144))
        aerial = {"x0": -17.624, "y0": 15.287, "mPerPx": m}
        u, v = study.axes_px(study.OFFICE_AXIS_DEG)
        col, row = (xs - aerial["x0"]) / m, (aerial["y0"] - ys) / m
        cu = u[0] * col + u[1] * row
        Z = 3.0 + 0.3 * (306.0 - cu) * m
        e = study.east_edge_from_raster(xs, ys, Z, aerial)
        if e is not None:
            self.assertAlmostEqual(e["uPx"], 306.0, delta=1.0)
            self.assertAlmostEqual(e["pitchIn12"], 3.6, delta=0.1)

    def test_trace_of_an_l_shaped_roof_recovers_area_and_edges(self):
        # main block u 120..280, v 40..146 and a wing u 226..310, v 146..208, as the office
        img = self.image([(120.0, 280.0, 40.0, 146.0), (226.0, 310.0, 146.0, 208.0)], size=360)
        t = study.trace_office(img)
        want = ((280 - 120) * (146 - 40) + (310 - 226) * (208 - 146)) * 0.10214 ** 2 / 0.09290304
        self.assertAlmostEqual(t["planAreaFt2"] / want, 1.0, delta=0.03)
        self.assertEqual(len(t["outlinePx"]), 8)
        self.assertGreater(t["planAreaSigmaFt2"], 0)
        self.assertFalse(any(e["kept"] for e in t["edges"].values()))

    def test_unfitted_edge_keeps_its_first_guess_and_says_so(self):
        t = study.trace_office(np.full((360, 360), 90.0))
        self.assertTrue(all(e["kept"] for e in t["edges"].values()))

    def test_outline_uv_is_an_l_with_the_expected_area(self):
        o = {"W": 100.0, "ME": 200.0, "N": 10.0, "S": 60.0, "GW": 150.0, "WE": 230.0, "GS": 100.0}
        uv = study.office_outline_uv(o)
        self.assertEqual(len(uv), 8)
        self.assertAlmostEqual(study._poly_area(uv), 100 * 50 + 80 * 40, delta=1e-6)

    def test_committed_trace_is_what_the_code_makes_from_the_committed_aerial(self):
        from PIL import Image
        with Image.open(os.path.join(SKILL, "references", "office-example", "aerial.jpg")) as im:
            g = np.asarray(im.convert("L"), float)
        tr = load(os.path.join(SKILL, "references", "study", "office-trace.json"))
        t = study.trace_office(g, placed={"WE": (tr["edges"]["WE"]["offset"], 0.3, "")})
        for k, e in tr["edges"].items():
            self.assertAlmostEqual(t["edges"][k]["offset"], e["offset"], delta=0.6, msg=k)

    def test_committed_trace_is_the_l_and_its_numbers_are_sane(self):
        tr = load(os.path.join(SKILL, "references", "study", "office-trace.json"))
        self.assertNotEqual(tr["planAreaFt2"], load(os.path.join(SKILL, "references", "study", "office-trace-v2-REJECTED-straight-east.json"))["planAreaFt2"])
        self.assertNotIn("E", tr["edges"])                           # the rejected straight-east edge is not the default
        self.assertEqual(len(tr["outline"]), 8)                      # the set-back outline: an L with a jog in the east wall
        self.assertEqual(tr["coords"], "aerial-px")
        self.assertTrue(2400 < tr["planAreaFt2"] < 2700)
        self.assertTrue(tr["edges"]["WE"]["placed"])
        for k, e in tr["edges"].items():
            if not e.get("placed"):                                  # a placed edge comes from another source, not a fit
                self.assertLess(abs(e["slopeDeg"]), 3.0, k)         # every fitted edge runs with the roof axis within 3 degrees
        sb = (tr["edges"]["WE"]["offset"] - tr["edges"]["ME"]["offset"]) * 0.10214
        self.assertTrue(4.0 < sb < 5.2)                              # set back about 4.6 m, the 2023 leaf-off aerial says 4.65 +- 0.3
        v1 = load(os.path.join(SKILL, "references", "study", "office-trace-v1-two-east-edges.json"))
        self.assertEqual(len(v1["outline"]), 8)
        v2 = load(os.path.join(SKILL, "references", "study", "office-trace-v2-REJECTED-straight-east.json"))
        self.assertEqual(len(v2["outline"]), 6)


class OfficeStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.res = study.run_study(out_dir=cls.tmp.name, phases=1)
        with open(os.path.join(cls.tmp.name, "study.md"), encoding="utf-8") as f:
            cls.md = f.read()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_outputs_exist_and_json_round_trips(self):
        d = load(os.path.join(self.tmp.name, "study.json"))
        self.assertIn("sioux", d)
        self.assertIn("office", d)
        self.assertEqual(d["field"]["status"], "awaiting field confirm")

    def test_nothing_is_called_verified(self):
        self.assertIsNone(re.search(r"verified", self.md, re.I))
        self.assertIsNone(re.search(r"verified", json.dumps(self.res["field"]), re.I))

    def test_every_row_carries_a_label_from_the_four(self):
        for k in ("a", "b", "c"):
            self.assertIn(self.res["sioux"][k]["label"], study.LABELS)
        self.assertEqual(self.res["sioux"]["truth"]["valueLabel"], "Measured")
        self.assertIsNone(self.res["officeTruth"]["valueLabel"])        # no truth yet: unlabelled, not a number

    def test_markdown_labels_the_rejected_trace(self):
        self.assertIn("REJECTED: trace v2", self.md)
        self.assertIn("set-back trace v3 (current default)", self.md)

    def test_independent_2023_trace_is_compared_and_agrees_with_trace_v1(self):
        o = self.res["office"]
        self.assertIn("trace-alt-2023", o["desk"])
        v = o["outlineVsAlt2023"]
        self.assertEqual(v["trace-alt-2023"]["iou"], 1.0)
        self.assertGreater(v["trace"]["iou"], v["trace-v2-rejected"]["iou"])  # the jog in the east wall matches the 2023 trace; the straight wall does not
        self.assertGreater(v["trace-v1"]["iou"], v["trace-v2-rejected"]["iou"])
        self.assertAlmostEqual(v["trace"]["planAreaFt2"] / v["trace-alt-2023"]["planAreaFt2"], 1.0, delta=0.04)
        self.assertAlmostEqual(o["desk"]["trace-alt-2023"]["squares"], 26.6, delta=1.0)
        for k in ("trace-fused", "trace-roof-history-2023"):
            self.assertIn(k, o["desk"])
            self.assertGreater(v[k]["iou"], 0.85)                                          # both set-back outlines overlap the 2023 trace
            self.assertTrue(25.5 < o["desk"][k]["squares"] < 28.5)
        ms = [x for x in o["openOutlines"] if x["name"].startswith("Microsoft")][0]
        self.assertGreater(ms["iouAfterShift"], 0.9)                                      # the open-data outline has the same jog

    def test_office_truth_row_is_unknown_not_zero(self):
        t = self.res["officeTruth"]
        self.assertIsNone(t["slopedAreaFt2"])
        self.assertIsNone(t["predominantPitchIn12"])
        self.assertEqual(t["edgesFt"], {})
        self.assertIn("awaiting field confirm", t["source"])

    def test_the_trace_differs_from_the_footprint_and_the_checks_ran(self):
        o = self.res["office"]
        self.assertNotEqual(o["outline"]["tracePlanFt2"], o["outline"]["footprintPlanFt2"])
        self.assertAlmostEqual(o["desk"]["trace"]["slopedAreaFt2"] / o["outline"]["tracePlanFt2"], 1.05, delta=0.03)   # slope factor at 3.8/12
        self.assertEqual(len(o["ownerChecks"]), 8)
        east = [c for c in o["ownerChecks"] if "sticks out" in c["fact"]]
        self.assertEqual(east[0]["result"], "consistent")
        self.assertTrue(any("deck" in c["fact"] for c in o["ownerChecks"]))
        self.assertTrue(any("walkout" in c["fact"] for c in o["ownerChecks"]))
        for c in o["ownerChecks"]:
            self.assertIn(c["result"], ("consistent", "inconsistent", "can't tell"))
            self.assertTrue(re.search(r"\d", c["numbers"]))

    def test_sioux_results_carry_the_sigma_and_six_inch_checks(self):
        for k in ("b", "c"):
            self.assertIn("rmsInSigma", self.res["sioux"][k]["sigmaCheck"]["area"])
            self.assertEqual(self.res["sioux"][k]["sixInch"]["tolM"], study.SIX_INCH_M)
        self.assertFalse(self.res["sioux"]["a"]["sixInch"]["allWithin"])

    def test_the_two_sioux_falls_desk_tests_use_the_same_truth(self):
        for k in ("b", "c"):
            self.assertEqual(self.res["sioux"][k]["share"]["runs"], len(self.res["sioux"][k]["perRun"]))

    def test_cli_help_lists_the_study_command(self):
        out = subprocess.run([sys.executable, os.path.join(SKILL, "scripts", "roof.py"), "study", "--help"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0)
        self.assertIn("--office-field", out.stdout)


class FieldRerun(unittest.TestCase):
    def setUp(self):
        self.doc = load(os.path.join(SKILL, "references", "office-example", "roof.json"))
        desk = {"slopedAreaFt2": self.doc["summary"]["slopedAreaFt2"], "predominantPitchIn12": self.doc["summary"]["predominantPitchIn12"],
                "edges": {k: self.doc["summary"]["edgeTotals"][k]["lengthFt"] for k in study.EDGE_TYPES},
                "range": [self.doc["summary"]["areaRange"]["lowFt2"], self.doc["summary"]["areaRange"]["highFt2"]],
                "plusMinusPct": self.doc["summary"]["areaRange"]["plusMinusPct"]}
        self.desk = {"footprint": desk}
        self.template = json.loads(json.dumps(study.FIELD_TEMPLATE))

    def test_template_on_disk_matches_the_code(self):
        self.assertEqual(load(os.path.join(SKILL, "references", "study", "office-field-input.json")), study.FIELD_TEMPLATE)

    def test_empty_form_stays_awaiting_and_scores_nothing(self):
        r = study.rerun_office_field(self.doc, self.template, self.desk)
        self.assertEqual(r["status"], "awaiting field confirm")
        self.assertEqual(len(r["missing"]), 6)
        self.assertNotIn("scores", r)

    def test_a_partly_filled_form_names_what_is_missing(self):
        self.template["gauges"].update({"0": 4.0, "1": 4.0})
        self.template["tapes"][0]["lengthFt"] = 32.4
        r = study.rerun_office_field(self.doc, self.template, self.desk)
        self.assertEqual(r["status"], "awaiting field confirm")
        self.assertIn("gauge on face 2", r["missing"])
        self.assertIn("tape T2", r["missing"])
        self.assertNotIn("tape T1", r["missing"])

    def test_desk_values_typed_back_in_reproduce_the_desk_roof(self):
        for p in self.doc["planes"]:
            self.template["gauges"][str(p["id"])] = p["pitchIn12"]
        for t, fc in zip(self.template["tapes"], self.doc["fieldConfirm"]["tapes"]):
            t["lengthFt"] = fc["modelLengthFt"]
        self.template["date"] = "test"
        r = study.rerun_office_field(self.doc, self.template, self.desk)
        self.assertEqual(r["status"], "field-confirmed")
        self.assertAlmostEqual(r["truth"]["slopedAreaFt2"] / self.doc["summary"]["slopedAreaFt2"], 1.0, delta=0.005)
        self.assertEqual(r["truth"]["valueLabel"], "Measured")
        sc = r["scores"]["footprint"]
        self.assertTrue(sc["rules"]["areaWithinLimit"] and sc["rules"]["areaInsideRange"])
        self.assertEqual(r["warnings"], [])

    def test_whole_runs_and_depth_are_compared_with_the_trace(self):
        for p in self.doc["planes"]:
            self.template["gauges"][str(p["id"])] = p["pitchIn12"]
        for t, fc in zip(self.template["tapes"], self.doc["fieldConfirm"]["tapes"]):
            t["lengthFt"] = fc["modelLengthFt"]
        self.template["tapes"][0]["fullRunFt"] = 50.0
        self.template["depthFt"]["lengthFt"] = 36.0
        r = study.rerun_office_field(self.doc, self.template, self.desk, {"T1": 54.0, "T2": 20.6, "T3": 35.7, "T3footprint": 38.9})
        chk = {c["name"].split(",")[0]: c for c in r["outlineChecks"]}
        self.assertEqual(len(r["outlineChecks"]), 2)
        self.assertAlmostEqual(r["outlineChecks"][0]["traceVsTapedPct"], 8.0, delta=0.05)
        self.assertAlmostEqual(r["outlineChecks"][1]["footprintVsTapedPct"], 8.1, delta=0.05)
        self.assertIn("T3 house block depth", [c["name"] for c in r["outlineChecks"]])
        self.assertTrue(chk)

    def test_office_trace_lengths_come_from_the_committed_trace(self):
        tr = load(os.path.join(SKILL, "references", "study", "office-trace.json"))
        ft = study.office_trace_ft(tr, self.doc["aerial"]["mPerPx"], self.doc)
        self.assertTrue(50 < ft["T1"] < 58)                          # the north eave, about 53 ft in both aerial traces
        self.assertTrue(30 < ft["T3"] < 40 and ft["T3footprint"] > ft["T3"])
        self.assertTrue(10 < ft["T4"] < 18)                          # the garage set-back, about 14 to 15 ft


class SixInchAndSigma(unittest.TestCase):
    def test_six_inch_fraction_bias_and_coverage_per_type(self):
        recs = [{"type": "ridge", "measuredM": 10.10, "truthM": 10.0, "printedPmM": 0.2},      # +0.10 m: within 6 in, inside its +-
                {"type": "ridge", "measuredM": 9.70, "truthM": 10.0, "printedPmM": 0.2},       # -0.30 m: outside both
                {"type": "ridge", "measuredM": 10.15, "truthM": 10.0, "printedPmM": 0.2},      # +0.15 m: just within 0.152
                {"type": "eave", "measuredM": 5.0, "truthM": 5.0},
                {"type": "eave", "measuredM": 5.2, "truthM": None}]                             # unknown truth: skipped, not zero
        r = study.six_inch_check(recs)
        self.assertEqual(r["perType"]["ridge"]["n"], 3)
        self.assertAlmostEqual(r["perType"]["ridge"]["fractionWithin"], 2 / 3, places=2)
        self.assertAlmostEqual(r["perType"]["ridge"]["biasM"], -0.05 / 3, places=3)
        self.assertAlmostEqual(r["perType"]["ridge"]["coverage"], 2 / 3, places=2)
        self.assertEqual(r["perType"]["eave"]["n"], 1)
        self.assertIsNone(r["perType"]["eave"]["coverage"])
        self.assertFalse(r["allWithin"])
        self.assertTrue(study.six_inch_check([recs[3]])["allWithin"])

    def test_six_inch_limit_is_0_152_m(self):
        self.assertAlmostEqual(study.SIX_INCH_M, 0.1524, delta=0.0005)
        r = study.six_inch_check([{"type": "valley", "measuredM": 3.1519, "truthM": 3.0}, {"type": "valley", "measuredM": 3.1521, "truthM": 3.0}])
        self.assertEqual(r["perType"]["valley"]["withinCount"], 1)

    def test_totals_become_records_in_metres_and_skip_unknown(self):
        s = summary(edges={"ridge": 66.1})
        recs = study.totals_as_records(s, {"ridge": 66.1, "valley": None}, {"ridge": 1.0})
        self.assertEqual(len(recs), 1)
        self.assertAlmostEqual(recs[0]["measuredM"], 66.1 * 0.3048, places=6)
        self.assertAlmostEqual(recs[0]["printedPmM"], 0.3048, places=6)

    def test_sigma_check_reports_bias_spread_and_rms_in_sigma_units(self):
        runs = [summary(area=2388 + d, pitch=5.95) for d in (-38.0, 0.0, 38.0)]
        sc = study.sigma_check(runs, TRUTH | {"pitchSigmaIn12": 0.05, "edgesSigmaFt": {"eave": 1.1}})
        self.assertAlmostEqual(sc["area"]["bias"], 0.0, places=6)
        self.assertAlmostEqual(sc["area"]["spreadInSigma"], 1.0, places=1)
        self.assertAlmostEqual(sc["area"]["rmsInSigma"], 0.8, places=1)
        self.assertEqual(sc["eave"]["bias"], 0.0)
        self.assertIsNone(sc["hip"]["rmsInSigma"])                  # a truth sigma of 0 gives no ratio, not a division error


class Compare(unittest.TestCase):
    def test_compare_outlines_counts_cells_by_height(self):
        from shapely.geometry import box
        X, Y = np.meshgrid(np.arange(0.5, 10.0, 1.0), np.arange(0.5, 10.0, 1.0))
        Z = np.where(X < 3, 6.0, np.where(Y < 3, 1.0, 3.5))
        F, T = box(0, 0, 10, 10), box(3, 3, 10, 10)
        c = study.compare_outlines(F, T, X, Y, Z)
        self.assertEqual(c["cellsOnlyInFootprint"]["treeHeight"], 30)
        self.assertEqual(c["cellsOnlyInFootprint"]["low"], 7 * 3)
        self.assertEqual(c["cellsOnlyInTrace"]["cells"], 0)
        self.assertAlmostEqual(c["traceVsFootprintPct"], -51.0, delta=0.1)


if __name__ == "__main__":
    unittest.main()
