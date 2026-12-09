"""Offline tests for the house body: python3 -m unittest test_body  (or pytest). Blender (bpy 5.3) is needed for the full build test only."""
import json, os, sys, tempfile, unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from body_geom import Frame, Roof, fbox, bar, fextrude, zbox  # noqa: E402
from body_house import House  # noqa: E402


def volume(m):
    v = np.array(m.v)
    return sum(np.dot(v[a], np.cross(v[b], v[c])) / 6 for a, b, c in m.triangles())


class Geometry(unittest.TestCase):
    def test_primitives_are_closed_and_outward(self):
        fr = Frame((0, 0), (1, 0))
        for m, expect in ((fbox(fr, 0, 1, 0, 0.2, 0, 1), 0.2), (zbox(0, 0, 1, 2, 0, 1, 0.3), 2.0),
                          (fextrude(fr, [(0, 0), (1, 0), (1, 1), (0, 1)], 0, 0.1), 0.1)):
            self.assertAlmostEqual(volume(m), expect, places=6)
        self.assertGreater(volume(bar((0, 0, 0), (1, 0.5, 0.2), 0.1, 0.1)), 0)


class StandIn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        inp = os.path.join(HERE, "inputs")
        cls.H = House(inp, os.path.join(inp, "roof_in_standin.json"), os.path.join(inp, "outline_standin.json"))
        cls.H.build()

    def test_walls_close_and_face_out(self):
        H = self.H
        self.assertGreaterEqual(len(H.walls), 4)
        for i, w in enumerate(H.walls):
            nxt = H.walls[(i + 1) % len(H.walls)]
            self.assertLess(np.linalg.norm(w.b - nxt.a), 1e-6)            # the wall line is a closed loop
            self.assertGreater(w.L, 1.0)
            self.assertTrue(np.all(w.top - w.ground > 1.5))               # every wall is at least a storey tall
            mid = (w.a + w.b) / 2
            from shapely.geometry import Point, Polygon
            self.assertFalse(Polygon(H.wall_line).contains(Point(*(mid + w.fr.n * 0.3))))     # outward normal points out

    def test_owner_facts(self):
        H = self.H
        ids = {o.id for o in H.openings}
        self.assertIn("slider_N_upper", ids)                              # one slider on the upper floor onto the deck
        self.assertIn("slider_N_basement", ids)                           # and one at basement level
        self.assertIn("door_garage", ids)
        self.assertIn("door_E_garage", ids)
        self.assertEqual(sum(1 for w in H.walls if w.facing == "E"), 1)  # east wall: one straight piece
        self.assertAlmostEqual(H.deck["info"]["area_m2"] / 0.3048 ** 2, 320.0, delta=1.0)

    def test_labels_and_plus_minus(self):
        for e in self.H.elements:
            self.assertIn(e.label, ("Draft", "Inferred", "Illustrative"))
            self.assertTrue(e.source)
            for k, d in e.dims.items():
                self.assertIn("pm", d, (e.id, k))


class NewOutline(unittest.TestCase):
    def test_rebuilds_from_a_plain_gable_and_a_new_outline(self):
        """A different roof and outline rebuild in the same call (the refit / consensus-outline path)."""
        inp = os.path.join(HERE, "inputs")
        ri = json.load(open(os.path.join(inp, "roof_in.json")))
        ri["planes"] = [{"id": 0, "polygon": [[-6, 0, 4.5], [6, 0, 4.5], [6, 4.5, 3.1], [-6, 4.5, 3.1]], "azimuth_deg": 0.0, "pitch_deg": 17.0, "tag": None},
                        {"id": 1, "polygon": [[-6, 0, 4.5], [-6, -4.5, 3.1], [6, -4.5, 3.1], [6, 0, 4.5]], "azimuth_deg": 180.0, "pitch_deg": 17.0, "tag": None}]
        ri["edges"] = []
        with tempfile.TemporaryDirectory() as td:
            rp, op = os.path.join(td, "r.json"), os.path.join(td, "o.json")
            json.dump(ri, open(rp, "w"))
            json.dump({"polygon": [[-6, -4.5], [6, -4.5], [6, 4.5], [-6, 4.5]], "label": "Draft", "source": "test"}, open(op, "w"))
            H = House(inp, rp, op)
            H.build()
            self.assertEqual(len(H.walls), 4)
            self.assertGreater(len(H.elements), 10)


@unittest.skipUnless(__import__("importlib").util.find_spec("bpy"), "bpy not installed")
class FullBuild(unittest.TestCase):
    def test_build_export_and_checks(self):
        import build_body, check_body
        with tempfile.TemporaryDirectory() as td:
            sys.argv = ["build_body.py", "--out", td]
            build_body.main()
            inp = os.path.join(HERE, "inputs")
            H = House(inp, os.path.join(inp, "roof_in_standin.json"), os.path.join(inp, "outline_standin.json"))
            H.build()
            R = check_body.run_checks(td, H)
            failed = {r["id"] for r in R.rows if r["status"] == "FAIL"}
            self.assertLessEqual(failed, {"C3"}, R.rows)                 # C3 may differ on the stand-in's east side only
            for r in R.rows:
                if r["id"] == "C3" and r["status"] == "FAIL":
                    self.assertEqual([s["side"] for s in r["sides"] if abs(s["body_eave_minus_ground_m"] - s["lidar_eave_minus_ground_m"]) > 0.31], ["E"])


if __name__ == "__main__":
    unittest.main()
