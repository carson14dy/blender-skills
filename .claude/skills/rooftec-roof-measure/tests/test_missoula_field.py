"""Field confirm math (mt_field.py): the reference the studio's measure.js must match.

Also keeps tests/fixtures/mt/field-cases.json in step: the studio's node test reads it and checks measure.js
gives the same numbers. Regenerate with:  UPDATE_FIELD_CASES=1 python3 -m unittest tests.test_missoula_field
"""
import json
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SKILL, "scripts"))

from roofmeasure import mt_field  # noqa: E402

ROOF = os.path.join(SKILL, "references", "office-example", "roof.json")
CASES = os.path.join(HERE, "fixtures", "mt", "field-cases.json")


def load():
    with open(ROOF, encoding="utf-8") as f:
        return json.load(f)


def model_tapes(doc, k=1.0):
    return [{"edgeId": t["edgeId"], "lengthFt": t["modelLengthFt"] * k} for t in doc["fieldConfirm"]["tapes"]]


def raster_gauges(doc):
    return {p["id"]: p["pitchIn12"] for p in doc["planes"]}


def cases(doc):
    base = raster_gauges(doc)
    return [
        {"name": "identity", "gauges": base, "tapes": model_tapes(doc)},
        {"name": "four-twelve-and-3pct", "gauges": {p: 4.0 for p in base}, "tapes": model_tapes(doc, 1.03)},
        {"name": "mixed-gauges-tapes-down-4pct", "gauges": {0: 4.5, 1: 3.5, 2: 4.0, 3: 5.0}, "tapes": model_tapes(doc, 0.96)},
        {"name": "one-face-gauged", "gauges": {0: 4.0}, "tapes": model_tapes(doc, 1.0)},
        {"name": "tape-50pct-off-applied-with-conflict", "gauges": base, "tapes": model_tapes(doc, 1.5)},
        {"name": "tape-3x-ignored", "gauges": base, "tapes": model_tapes(doc, 3.0)},
        {"name": "gauges-6-conflict", "gauges": {p: 6.0 for p in base}, "tapes": model_tapes(doc)},
        {"name": "gauges-4-low-slope-off", "gauges": {p: 4.0 for p in base}, "tapes": model_tapes(doc)},
    ]


class Field(unittest.TestCase):
    def setUp(self):
        self.doc = load()

    def test_identity_reproduces_the_desk_numbers(self):
        r = mt_field.recompute(self.doc, raster_gauges(self.doc), model_tapes(self.doc))
        s = self.doc["summary"]
        self.assertAlmostEqual(r["totals"]["squares"] / s["squares"], 1.0, delta=0.003)
        for t, k in (("ridge", "ridgeM"), ("valley", "valleyM"), ("eave", "eaveM"), ("rake", "rakeM")):
            self.assertAlmostEqual(r["totals"][k] / s["edgeTotals"][t]["lengthM"], 1.0, delta=0.01, msg=t)
        self.assertTrue(r["complete"])
        self.assertEqual(r["warnings"], [])

    def test_pitch_area_follows_one_over_cos(self):
        a = mt_field.recompute(self.doc, {p["id"]: 4.0 for p in self.doc["planes"]}, model_tapes(self.doc))
        for p in a["planes"]:
            self.assertAlmostEqual(p["areaM2"], p["planAreaM2"] / math.cos(math.atan(4 / 12)), places=6)
            self.assertAlmostEqual(p["pitchIn12"], 4.0, places=9)

    def test_scale_and_area(self):
        r = mt_field.recompute(self.doc, raster_gauges(self.doc), model_tapes(self.doc, 1.05))
        self.assertAlmostEqual(r["scale"]["s1"], 1.05, delta=0.002)
        self.assertAlmostEqual(r["scale"]["s2"], 1.05, delta=0.01)
        base = mt_field.recompute(self.doc, raster_gauges(self.doc), model_tapes(self.doc))
        self.assertAlmostEqual(r["totals"]["areaM2"] / base["totals"]["areaM2"], 1.05 ** 2, delta=0.01)
        self.assertAlmostEqual(r["totals"]["eaveM"] / base["totals"]["eaveM"], 1.05, delta=0.01)

    def test_warnings_never_block(self):
        # a tape 50% off is applied as typed (the owner's entry overrides) and raised as a conflict
        r = mt_field.recompute(self.doc, raster_gauges(self.doc), model_tapes(self.doc, 1.5))
        self.assertTrue(r["complete"])
        self.assertAlmostEqual(r["scale"]["s1"], 1.5, delta=0.01)
        self.assertEqual(len([c for c in r["conflicts"] if c["what"].startswith("tape")]), 2)
        # beyond the sanity limit the tapes are ignored, with a warning, and nothing else is blocked
        r = mt_field.recompute(self.doc, raster_gauges(self.doc), model_tapes(self.doc, 3.0))
        self.assertFalse(r["complete"])
        self.assertTrue(r["warnings"])
        self.assertEqual(r["scale"]["s1"], 1.0)

    def test_gauge_conflict_past_three_sigma_and_fusion(self):
        r = mt_field.recompute(self.doc, {p: 6.0 for p in raster_gauges(self.doc)}, model_tapes(self.doc))
        faces = [c for c in r["conflicts"] if c["what"].startswith("face")]
        self.assertEqual(len(faces), 4)
        near = mt_field.recompute(self.doc, {p: 4.0 for p in raster_gauges(self.doc)}, model_tapes(self.doc))
        self.assertEqual([c for c in near["conflicts"] if c["what"].startswith("face")], [])
        f = near["fused"][0]
        self.assertAlmostEqual(f["gaugeIn12"], 4.0)
        self.assertTrue(f["dsmIn12"] < f["fusedIn12"] < f["gaugeIn12"])          # the pair sits between the two
        self.assertLess(f["fusedSigmaIn12"], mt_field.GAUGE_SIGMA_IN12)        # and is tighter than either
        # the working pitch is the owner's reading, not the fused value
        self.assertAlmostEqual(near["planes"][0]["pitchIn12"], 4.0, places=9)

    def test_uncertainty_after_field_confirm_is_smaller_than_the_desk_range(self):
        r = mt_field.recompute(self.doc, {p: 4.0 for p in raster_gauges(self.doc)}, model_tapes(self.doc))
        self.assertLess(r["uncertainty"]["areaPct"], self.doc["summary"]["areaRange"]["plusMinusPct"])
        self.assertGreater(r["uncertainty"]["areaPct"], 1.0)
        self.assertTrue(all(u["source"] == "gauge" for u in r["uncertainty"]["perPlane"]))

    def test_low_slope_rule_follows_the_gauge(self):
        low = mt_field.recompute(self.doc, {p: 3.5 for p in raster_gauges(self.doc)}, model_tapes(self.doc))
        self.assertTrue(low["rules"]["lowSlopeUnderlayment"])
        ok = mt_field.recompute(self.doc, {p: 4.0 for p in raster_gauges(self.doc)}, model_tapes(self.doc))
        self.assertFalse(ok["rules"]["lowSlopeUnderlayment"])
        steep = mt_field.recompute(self.doc, {p: 7.0 for p in raster_gauges(self.doc)}, model_tapes(self.doc))
        self.assertEqual(len(steep["rules"]["steepChargeUnknown"]), 4)         # 7 in 12 is inside every range: unknown, not guessed

    def test_missing_reading_is_incomplete(self):
        r = mt_field.recompute(self.doc, {0: 4.0}, model_tapes(self.doc))
        self.assertFalse(r["complete"])
        # the ungauged faces keep their raster pitch
        self.assertAlmostEqual(r["planes"][1]["pitchDeg"], self.doc["planes"][1]["pitchDeg"], places=9)

    def test_heights_keep_each_eave_and_stay_shared(self):
        r = mt_field.recompute(self.doc, {p["id"]: 5.0 for p in self.doc["planes"]}, model_tapes(self.doc))
        for new, old in zip(r["planes"], self.doc["planes"]):
            self.assertAlmostEqual(min(c[2] for c in new["polygon"]), min(c[2] for c in old["polygon"]), delta=0.2)
            self.assertGreater(max(c[2] for c in new["polygon"]), max(c[2] for c in old["polygon"]))   # steeper: ridge rises

    def test_cases_fixture_matches(self):
        out = []
        for c in cases(self.doc):
            r = mt_field.recompute(self.doc, c["gauges"], c["tapes"])
            out.append({"name": c["name"], "gauges": {str(k): v for k, v in c["gauges"].items()}, "tapes": c["tapes"],
                        "expect": {k: round(v, 4) for k, v in r["totals"].items()}, "complete": r["complete"],
                        "scale": {k: (round(v, 5) if isinstance(v, float) else v) for k, v in r["scale"].items()},
                        "conflicts": sorted(c["what"] for c in r["conflicts"]), "rules": r["rules"],
                        "areaPct": round(r["uncertainty"]["areaPct"], 3), "areaSquaresPm": round(r["uncertainty"]["areaSquaresPm"], 3),
                        "pitches": [round(p["pitchDeg"], 4) for p in r["planes"]],
                        "azimuths": [None if p["azimuthDeg"] is None else round(p["azimuthDeg"], 3) for p in r["planes"]]})
        if os.environ.get("UPDATE_FIELD_CASES"):
            with open(CASES, "w", encoding="utf-8") as f:
                json.dump(out, f, indent=1)
        with open(CASES, encoding="utf-8") as f:
            self.assertEqual(json.load(f), out, "tests/fixtures/mt/field-cases.json is stale: UPDATE_FIELD_CASES=1")


if __name__ == "__main__":
    unittest.main()


class PricingRule(unittest.TestCase):
    def test_tolerances(self):
        self.assertEqual(mt_field.tolerance_for("slopedArea"), 3.0)
        self.assertEqual(mt_field.tolerance_for("line-eave", 44.4), 2.0)            # 146 ft: 6 in is 0.3%, so 2% wins
        self.assertAlmostEqual(mt_field.tolerance_for("line-valley", 6.1), 2.5, places=1)   # 20 ft: 6 in is 2.5%, so that wins
        self.assertTrue(mt_field.meets_tolerance("slopedArea", 2.9))
        self.assertFalse(mt_field.meets_tolerance("slopedArea", 3.3))                 # two tapes on the traced outline: short of 3%
        self.assertFalse(mt_field.meets_tolerance("line-eave", 25.0, 44.4))           # a desk line printed at 25%
        self.assertFalse(mt_field.meets_tolerance("slopedArea", None))                # unknown is never met

    def test_two_tapes_on_the_office_leave_the_area_short_of_the_rule(self):
        doc = json.load(open(ROOF, encoding="utf-8"))
        g = {p["id"]: p["pitchIn12"] for p in doc["planes"]}
        t = [{"edgeId": x["edgeId"], "lengthFt": x["modelLengthFt"]} for x in doc["fieldConfirm"]["tapes"]]
        r = mt_field.recompute(doc, g, t)
        self.assertFalse(mt_field.meets_tolerance("slopedArea", r["uncertainty"]["areaPct"]), r["uncertainty"]["areaPct"])

