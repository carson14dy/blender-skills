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
        {"name": "tape-far-off", "gauges": base, "tapes": model_tapes(doc, 1.5)},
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

    def test_a_wrong_edge_is_refused(self):
        r = mt_field.recompute(self.doc, raster_gauges(self.doc), model_tapes(self.doc, 1.5))
        self.assertFalse(r["complete"])
        self.assertTrue(r["warnings"])
        self.assertEqual(r["scale"]["s1"], 1.0)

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
                        "pitches": [round(p["pitchDeg"], 4) for p in r["planes"]],
                        "azimuths": [None if p["azimuthDeg"] is None else round(p["azimuthDeg"], 3) for p in r["planes"]]})
        if os.environ.get("UPDATE_FIELD_CASES"):
            with open(CASES, "w", encoding="utf-8") as f:
                json.dump(out, f, indent=1)
        with open(CASES, encoding="utf-8") as f:
            self.assertEqual(json.load(f), out, "tests/fixtures/mt/field-cases.json is stale: UPDATE_FIELD_CASES=1")


if __name__ == "__main__":
    unittest.main()
