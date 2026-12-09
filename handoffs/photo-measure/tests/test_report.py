import csv
import io
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(__file__)
ROOT = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)
from photomeasure import desk as D  # noqa: E402
from photomeasure import manifest as MF  # noqa: E402
from photomeasure import measure as M  # noqa: E402
from photomeasure import report as RP  # noqa: E402

import pm_photo  # noqa: E402


def row(target, value, sigma, unit="in12", kind="pitch"):
    return {"name": target, "target": target, "kind": kind, "unit": unit, "value": value, "sigma": sigma, "sigma_mc": sigma, "sigma_model": 0.0,
            "method": "reference rectification of plane 'g' from garage_door_double", "photo_id": "p", "date": "2025-08", "n_mc": 10,
            "assumed": {"object": "garage_door_double", "width_ft": [16, 0.5], "height_ft": [7, 0.3], "px_sigma": 2, "f_px": None}}


DESK = {"value": 3.8, "sigma": 0.2, "basis": "test", "exact": True, "target": "G.pitch", "unit": "in12"}


class TestCompare(unittest.TestCase):
    def test_inside_outside_conflict(self):
        self.assertEqual(RP.compare(row("G.pitch", 3.9, 0.3), DESK)["status"], "inside")
        self.assertEqual(RP.compare(row("G.pitch", 4.3, 0.3), DESK)["status"], "outside")       # 0.5 off: past 0.2, z = 1.4
        self.assertEqual(RP.compare(row("G.pitch", 5.5, 0.3), DESK)["status"], "CONFLICT")      # 1.7 off: z = 4.7
        c = RP.compare(row("G.pitch", 5.5, 0.3), DESK)
        self.assertAlmostEqual(c["z"], 1.7 / (0.3 ** 2 + 0.2 ** 2) ** 0.5, places=6)

    def test_conflict_threshold_is_three_sigma(self):
        s = (0.3 ** 2 + 0.2 ** 2) ** 0.5
        self.assertNotEqual(RP.compare(row("G.pitch", 3.8 + 2.9 * s, 0.3), DESK)["status"], "CONFLICT")
        self.assertEqual(RP.compare(row("G.pitch", 3.8 + 3.1 * s, 0.3), DESK)["status"], "CONFLICT")


class TestObsCsv(unittest.TestCase):
    def test_format_and_filtering(self):
        res = [row("G.pitch", 3.74, 0.31),
               row("M.eave_height", 10.2, 0.9, "ft", "height"),
               row("G.apex_fraction", 0.6, 0.05, "fraction", "apex_fraction"),      # not a fusion target
               row("G.width", 28.0, 20.0, "ft", "horizontal"),                       # sigma far too large: not an observation
               row("G.pitch", 4.0, 3.0)]                                             # pitch +-3/12 says nothing
        path = os.path.join(os.environ.get("TMPDIR", "/tmp"), "obs_test.csv")
        rows = RP.write_obs_csv(res, path)
        self.assertEqual([r["target"] for r in rows], ["G.pitch", "M.eave_height"])
        with open(path) as f:
            rd = list(csv.DictReader(f))
        self.assertEqual(list(rd[0].keys())[:6], ["target", "value", "sigma", "source", "kind", "date"])
        self.assertEqual(rd[0]["value"], "3.74/12")
        self.assertEqual(rd[0]["sigma"], "0.31/12")
        self.assertEqual(rd[1]["value"], "10.20ft")
        # each value parses the way Blender-Suite's units.parse_pitch / parse_length do
        a, b = rd[0]["value"].split("/")
        self.assertAlmostEqual(float(a) / float(b), 3.74 / 12)
        self.assertTrue(re.fullmatch(r"\d+(\.\d+)?ft", rd[1]["sigma"]))
        os.remove(path)

    def test_usable_rules(self):
        self.assertTrue(M.usable(row("G.pitch", 3.8, 0.3)))
        self.assertFalse(M.usable(row("G.pitch", 3.8, 1.5)))
        self.assertFalse(M.usable(row("x", 5, 3, "ft", "horizontal")))


class TestRepoGuards(unittest.TestCase):
    def test_manifest_valid(self):
        mf = MF.load(os.path.join(ROOT, "office", "photos_manifest.json"))
        self.assertEqual(MF.check(mf), [])

    def test_ingest_registers_a_walk_around_without_gps(self):
        import tempfile
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            for i in range(3):
                Image.new("RGB", (64, 48), (i * 40, 90, 120)).save(os.path.join(d, "IMG %d.jpg" % i))
            mf = {"photos": []}
            self.assertEqual(MF.ingest(d, mf, "owner phone walk-around", "owner-supplied, own building", "owner phone"), 3)
            self.assertEqual(MF.ingest(d, mf, "x", "y", "z"), 0)                         # second run adds nothing
            self.assertTrue(all(p["committed"] is False and "lat" not in p and len(p["sha256"]) == 64 for p in mf["photos"]))
            self.assertEqual(MF.check(mf), [])

    def test_manifest_check_catches_problems(self):
        bad = {"photos": [{"id": "x", "source": "s", "licence": "l", "status": "ok", "committed": True, "url": "https://example.test/a.jpg"},
                          {"id": "y", "source": "Google Street View", "licence": "l", "status": "ok", "committed": False, "url": "https://maps.example/sv"}]}
        problems = MF.check(bad)
        self.assertTrue(any("committed must be false" in p for p in problems))
        self.assertTrue(any("Street View is never fetched" in p for p in problems))

    def test_no_image_file_is_tracked(self):
        self.assertEqual(MF.tracked_images(ROOT), [])

    def test_gitignore_blocks_images(self):
        probe = os.path.join(ROOT, "photos", "probe.jpg")
        os.makedirs(os.path.dirname(probe), exist_ok=True)
        open(probe, "wb").write(b"x")
        try:
            r = subprocess.run(["git", "check-ignore", "-q", probe], cwd=ROOT)
            self.assertEqual(r.returncode, 0)
            r = subprocess.run(["git", "check-ignore", "-q", os.path.join(ROOT, "office", "overlay.png")], cwd=ROOT)
            self.assertEqual(r.returncode, 0)
        finally:
            os.remove(probe)

    def test_no_private_text_in_committed_files(self):
        hits = []
        for root, _, files in os.walk(ROOT):
            if "__pycache__" in root or os.sep + "photos" in root:
                continue
            for n in files:
                if n.endswith((".json", ".csv", ".md", ".txt")):
                    text = open(os.path.join(root, n), errors="ignore").read()
                    for pat, what in pm_photo.PRIVATE_PATTERNS:
                        hits += ["%s: %s" % (n, what) for _ in re.finditer(pat, text)]
        self.assertEqual(hits, [])

    def test_private_patterns_work(self):
        for text, expect in (("mail me at a.b@example.org", True), ("call 406-555-0123", True), ("1234 Elm St", True),
                             ("2238 42nd St", False), ("32.2 ft of eave", False)):
            self.assertEqual(any(re.search(p, text) for p, _ in pm_photo.PRIVATE_PATTERNS), expect, text)


if __name__ == "__main__":
    unittest.main()


class TestJointSummary(unittest.TestCase):
    def run_(self, garage, sigma, chi2=50, n=50):
        d = {k: {"value": 1.0, "sigma": 0.1} for k in ("main", "apex_fraction", "garage_ridge_ft", "main_ridge_ft", "front_eave_ft")}
        d["garage"] = {"value": garage, "sigma": sigma}
        return {"derived": d, "chi2": chi2, "n_resid": n, "assume": [], "prior_scale": 3, "cameras": {"B": {"pitch_deg": -1}}, "prior_tension": {}, "_file": "joint-x.json"}

    def test_median_spread_and_rejection(self):
        runs = [self.run_(4.0, 0.3), self.run_(4.4, 0.3), self.run_(4.8, 0.3), self.run_(9.0, 0.01, chi2=200)]
        rows, ok, bad = RP.summarize_joint(runs, [{"target": "G.pitch", "value": 3.7, "sigma": 0.3, "basis": "t", "exact": True}])
        g = next(r for r in rows if r["derived"] == "garage")
        self.assertEqual((len(ok), len(bad)), (3, 1))                  # the badly fitting run is listed, not averaged
        self.assertAlmostEqual(g["value"], 4.4)
        self.assertAlmostEqual(g["sigma"], ((0.3) ** 2 + (0.4 * (2 / 3) ** 0.5) ** 2) ** 0.5, places=3)   # within + between in quadrature
        self.assertIn(g["comparison"]["status"], ("outside", "inside", "CONFLICT"))

    def test_joint_pitch_goes_to_the_csv_only_with_a_usable_sigma(self):
        import tempfile
        rows = [{"target": "G.pitch", "unit": "in12", "value": 4.4, "sigma": 0.5, "n_runs": 3}]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "o.csv")
            out = RP.write_obs_csv([], p, joint=rows)
            self.assertEqual(out[0]["value"], "4.40/12")
            rows[0]["sigma"] = 2.0
            self.assertEqual(RP.write_obs_csv([], p, joint=rows), [])
