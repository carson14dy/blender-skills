import json
import os
import subprocess
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(__file__)
ROOT = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)
from photomeasure import synth as S  # noqa: E402

CLI = [sys.executable, os.path.join(ROOT, "pm_photo.py")]


def run(*args):
    return subprocess.run(CLI + list(args), capture_output=True, text=True, cwd=ROOT)


class TestCli(unittest.TestCase):
    def test_template_is_refused(self):
        r = run("measure", os.path.join(ROOT, "office", "picks", "streetview_front_elevation.TEMPLATE.json"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("template", r.stderr + r.stdout)

    def test_filled_picks_from_a_virtual_street_photo(self):
        """The exact situation of the owner's screenshot: entry door + eave wall, and a gable corner at the right."""
        rng = np.random.default_rng(4)
        f = 1280.0                                  # hfov 90 deg on a 2560-wide screenshot would be 1280 px
        W, H = 2560, 1440
        K, R, t = S.look_at((6.0, 1.6, 22.0), (10.0, 2.8, 0), f, W, H)
        sh = lambda p: (S.shoot(K, R, t, [p])[0] + rng.normal(0, 2.0, 2)).tolist()  # noqa: E731
        door = S.rect3(6.0, 0.0, 36 * 0.0254, 80 * 0.0254)
        # gable wall in a plane turned 90 deg from the front wall (x = 14.5, running toward the camera): use its own frame
        g = lambda s, y: [14.5, y, s]  # noqa: E731  s = distance toward the camera along the gable wall (0 .. 9), y up
        pitch = 3.8 / 12
        spec = {"photo_id": "virtual-front", "date": "2025-08", "px_sigma": 2.0,
                "image": {"width": W, "height": H, "hfov_deg": 90},
                "planes": {"front_wall": {"mode": "reference", "ref": {"object": "entry_door", "px": [sh(p) for p in door]}},
                           "garage_gable": {"mode": "vanishing",
                                            "horizontals": [[sh(g(1, 2.6)), sh(g(8, 2.6))], [sh(g(1, 0.6)), sh(g(8, 0.6))]],
                                            "verticals": [[sh(g(2, 0.2)), sh(g(2, 2.6))], [sh(g(7, 0.2)), sh(g(7, 2.6))]]}},
                "measure": [{"name": "eave height", "plane": "front_wall", "kind": "height", "a": sh([4.0, 0.0, 0.0]), "b": sh([4.0, 3.1, 0.0]), "target": "M.eave_height", "offset_ft": [0.5, 0.2]},
                            {"name": "front wall length", "plane": "front_wall", "kind": "horizontal", "a": sh([0.0, 1.2, 0.0]), "b": sh([9.5, 1.2, 0.0]), "target": "M.length"},
                            {"name": "gable pitch", "plane": "garage_gable", "kind": "pitch", "target": "G.pitch", "low": sh(g(1, 2.6)), "high": sh(g(8, 2.6 + 7 * pitch))}]}
        with tempfile.TemporaryDirectory() as d:
            pk, out = os.path.join(d, "picks.json"), os.path.join(d, "out.json")
            json.dump(spec, open(pk, "w"))
            r = run("measure", pk, "--out", out, "--n", "400")
            self.assertEqual(r.returncode, 0, r.stderr)
            res = {x["name"]: x for x in json.load(open(out))["results"]}
            self.assertLess(abs(res["gable pitch"]["value"] - 3.8), 2.5 * res["gable pitch"]["sigma"] + 0.05)
            self.assertLess(abs(res["front wall length"]["value"] - 9.5 / 0.3048), 2.5 * res["front wall length"]["sigma"])
            self.assertLess(abs(res["eave height"]["value"] - (3.1 / 0.3048 + 0.5)), 2.5 * res["eave height"]["sigma"])
            self.assertIn("desk", r.stdout)                       # compared with the desk estimate on the way out
            self.assertIn("G.pitch", json.dumps(res["gable pitch"]))

    def test_images_made_from_a_photo_stay_in_the_ignored_folder(self):
        from PIL import Image
        photos = os.path.join(ROOT, "photos")
        os.makedirs(photos, exist_ok=True)
        src = os.path.join(photos, "_unit_test.png")
        Image.new("RGB", (320, 200), (80, 100, 120)).save(src)
        try:
            ok = run("grid", src, "--crop", "10,10,300,190", "--scale", "2", "--out", os.path.join(photos, "_unit_grid.png"))
            self.assertEqual(ok.returncode, 0, ok.stderr)
            bad = run("grid", src, "--out", os.path.join(ROOT, "office", "leak.png"))
            self.assertNotEqual(bad.returncode, 0)
            self.assertFalse(os.path.exists(os.path.join(ROOT, "office", "leak.png")))
        finally:
            for n in ("_unit_test.png", "_unit_grid.png"):
                if os.path.exists(os.path.join(photos, n)):
                    os.remove(os.path.join(photos, n))

    def test_check_command_passes(self):
        r = run("check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
