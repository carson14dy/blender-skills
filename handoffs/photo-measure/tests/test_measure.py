import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from photomeasure import measure as M  # noqa: E402
from photomeasure import synth as S  # noqa: E402

FT = 0.3048


def noisy(px, rng, s=1.5):
    return (np.asarray(px) + rng.normal(0, s, np.shape(px))).tolist()


class TestGablePitch(unittest.TestCase):
    """Garage gable seen from the street at an angle; the 16 x 7 ft door is the reference."""

    def spec(self, cam_x=16.0, door=None, mode="reference", f=1500.0, seed=3):
        rng = np.random.default_rng(seed)
        sc = S.gable_scene(pitch_in12=3.8, span_m=9.4, apex_fraction=0.6, eave_y=2.5)
        K, R, t = S.look_at((cam_x, 1.7, 17.0), (4.7, 2.5, 0), f, 1920, 1080)
        shoot = lambda p: noisy(S.shoot(K, R, t, [p])[0], rng)  # noqa: E731
        ref = door or "garage_door_double"
        return {"photo_id": "synthetic", "date": "2025-08", "px_sigma": 1.5,
                "image": {"width": 1920, "height": 1080, "f_px": f, "f_sigma_px": 0.03 * f},
                "planes": {"gable": {"ref": {"object": ref, "px": noisy(S.shoot(K, R, t, sc["door"]), rng)}, "mode": mode}},
                "measure": [
                    {"name": "gable pitch", "plane": "gable", "kind": "pitch", "low": shoot(sc["left"]), "high": shoot(sc["apex"]), "target": "G.pitch", "offplane_m": 0.0},
                    {"name": "gable pitch right", "plane": "gable", "kind": "pitch", "low": shoot(sc["right"]), "high": shoot(sc["apex"]), "target": "G.pitch", "offplane_m": 0.0},
                    {"name": "gable width", "plane": "gable", "kind": "horizontal", "a": shoot(sc["left"]), "b": shoot(sc["right"]), "target": "G.width"},
                    {"name": "apex", "plane": "gable", "kind": "apex_fraction", "a": shoot(sc["left"]), "b": shoot(sc["right"]), "c": shoot(sc["apex"])}]}

    def test_oblique_view_recovers_pitch_width_apex(self):
        res = {r["name"]: r for r in M.measure_all(self.spec(), n=400)}
        p = res["gable pitch"]
        self.assertLess(abs(p["value"] - 3.8), 2.5 * p["sigma"])
        self.assertLess(p["sigma"], 1.0)                     # not wildly uncertain
        self.assertLess(abs(res["gable pitch right"]["value"] - 3.8), 2.5 * res["gable pitch right"]["sigma"])
        w = res["gable width"]
        self.assertLess(abs(w["value"] - 9.4 / FT), 2.5 * w["sigma"])
        self.assertLess(abs(res["apex"]["value"] - 0.6), 0.08)

    def test_wrong_door_aspect_biases_reference_mode_but_not_calibrated(self):
        # the real door is 16 x 7 but the user declares a single 9 x 7: the aspect is wrong by 44 %
        wrong = M.measure_all(self.spec(door="garage_door_single"), n=200)[0]
        self.assertGreater(abs(wrong["value"] - 3.8), 0.8)   # reference mode is fooled (and says so via sigma only partly)
        cal = M.measure_all(self.spec(door="garage_door_single", mode="calibrated"), n=400)[0]
        self.assertLess(abs(cal["value"] - 3.8), 2.5 * cal["sigma"])

    def test_pitch_sigma_grows_with_pixel_noise(self):
        a = M.measure_all(self.spec(), n=300)[0]["sigma"]
        s = self.spec()
        s["px_sigma"] = 6.0
        b = M.measure_all(s, n=300)[0]["sigma"]
        self.assertGreater(b, 1.5 * a)

    def test_square_on_view(self):
        res = M.measure_all(self.spec(cam_x=4.7), n=300)[0]
        self.assertLess(abs(res["value"] - 3.8), 2.5 * res["sigma"])


class TestFrontWall(unittest.TestCase):
    def test_eave_height_and_wall_width_from_entry_door(self):
        rng = np.random.default_rng(5)
        K, R, t = S.look_at((9.0, 1.65, 15.0), (6, 2, 0), 1400, 1920, 1080)
        door = S.rect3(8.0, 0.0, 36 * 0.0254, 80 * 0.0254)
        shoot = lambda p: noisy(S.shoot(K, R, t, [p])[0], rng)  # noqa: E731
        spec = {"photo_id": "synthetic", "px_sigma": 1.5,
                "image": {"width": 1920, "height": 1080, "f_px": 1400, "f_sigma_px": 100},
                "planes": {"front": {"ref": {"object": "entry_door", "px": noisy(S.shoot(K, R, t, door), rng)}}},
                "measure": [
                    {"name": "eave height", "plane": "front", "kind": "height", "a": shoot([4, 0, 0]), "b": shoot([4, 3.15, 0])},
                    {"name": "wall width", "plane": "front", "kind": "horizontal", "a": shoot([0, 1, 0]), "b": shoot([9.8, 1, 0])}]}
        res = {r["name"]: r for r in M.measure_all(spec, n=500)}
        h, w = res["eave height"], res["wall width"]
        self.assertLess(abs(h["value"] - 3.15 / FT), 2.5 * h["sigma"])
        self.assertLess(abs(w["value"] - 9.8 / FT), 2.5 * w["sigma"])
        # the door's own size uncertainty (1.5 in on 36 in) sets the scale sigma: at least 2 % of the value
        self.assertGreater(h["sigma"] / h["value"], 0.02)
        self.assertEqual(h["assumed"]["object"], "entry_door")

    def test_overhang_from_pose(self):
        rng = np.random.default_rng(7)
        f = 1400.0
        K, R, t = S.look_at((2.0, 1.65, 14.0), (5, 2.5, 0), f, 1920, 1080)
        door = S.rect3(5.0, 0.0, 36 * 0.0254, 80 * 0.0254)
        wall_top = [1.0, 3.0, 0.0]
        fascia = [1.0, 3.0, 0.45]                    # lower fascia edge: 0.45 m in front of the wall, at wall-top height
        shoot = lambda p: noisy(S.shoot(K, R, t, [p])[0], rng, 1.0)  # noqa: E731
        spec = {"px_sigma": 1.0, "image": {"width": 1920, "height": 1080, "f_px": f, "f_sigma_px": 0.03 * f},
                "planes": {"front": {"ref": {"object": "entry_door", "px": noisy(S.shoot(K, R, t, door), rng, 1.0)}}},
                "measure": [{"name": "overhang", "plane": "front", "kind": "overhang", "fascia_px": shoot(fascia), "wall_top_px": shoot(wall_top)}]}
        r = M.measure_all(spec, n=400)[0]
        self.assertLess(abs(r["value"] - 0.45 / FT), 3 * r["sigma"])
        # honest result: from eye height 1.35 m below the fascia the ray is nearly level, so a street photo cannot pin the
        # overhang down. The tool must say so (sigma larger than the 1.5 ft overhang itself) and mark it unusable
        self.assertGreater(r["sigma"], 1.5)
        self.assertFalse(M.usable(r))

    def test_scale_check_flag(self):
        rng = np.random.default_rng(9)
        K, R, t = S.look_at((9.0, 1.65, 15.0), (6, 2, 0), 1400, 1920, 1080)
        door = S.rect3(8.0, 0.0, 36 * 0.0254, 80 * 0.0254)
        win = S.rect3(2.0, 1.0, 1.5, 1.2)
        spec = {"px_sigma": 1.0, "image": {"width": 1920, "height": 1080},
                "planes": {"front": {"ref": {"object": "entry_door", "px": noisy(S.shoot(K, R, t, door), rng, 1.0)}}},
                "measure": [{"name": "window width", "plane": "front", "kind": "scale_check",
                             "a": noisy(S.shoot(K, R, t, [[2.0, 1.6, 0.0]])[0], rng, 1.0), "b": noisy(S.shoot(K, R, t, [[3.5, 1.6, 0.0]])[0], rng, 1.0),
                             "expect": {"nominal_ft": 5.0, "sigma_ft": 0.1}}]}
        flags = M.scale_check_flags(M.measure_all(spec, n=200))
        self.assertEqual(len(flags), 1)
        self.assertTrue(flags[0]["ok"])               # 1.5 m = 4.92 ft vs 5.0 +- 0.1
        spec["measure"][0]["expect"] = {"nominal_ft": 7.0, "sigma_ft": 0.1}
        self.assertFalse(M.scale_check_flags(M.measure_all(spec, n=200))[0]["ok"])


class TestStreetFrontElevation(unittest.TestCase):
    """The owner's screenshot situation, as a virtual photo: an eave-side front wall with a small entry door, and a
    street-facing gable beside it. Expected sigmas here are what the README quotes."""

    def spec(self, px=1.5, seed=4):
        rng = np.random.default_rng(seed)
        f, W, H = 1280.0, 2560, 1440
        K, R, t = S.look_at((6.0, 1.6, 22.0), (10.0, 2.8, 0), f, W, H)
        sh = lambda p: (S.shoot(K, R, t, [p])[0] + rng.normal(0, px, 2)).tolist()  # noqa: E731
        door = S.rect3(6.0, 0, 36 * 0.0254, 80 * 0.0254)
        g = lambda x, y: [10 + x, y, 3.0]  # noqa: E731   gable wall 3 m in front of the eave wall, facing the street too
        return {"px_sigma": px, "image": {"width": W, "height": H, "hfov_deg": 90},
                "planes": {"front_wall": {"mode": "vanishing", "scale": {"object": "entry_door", "px": [sh(p) for p in door]},
                                          "horizontals": [[sh([0, .3, 0]), sh([9.5, .3, 0])], [sh([0, 3.1, 0]), sh([9.5, 3.1, 0])]],
                                          "verticals": [[sh([.2, 0, 0]), sh([.2, 3.1, 0])], [sh([9.3, 0, 0]), sh([9.3, 3.1, 0])]]},
                           "front_ref": {"mode": "reference", "ref": {"object": "entry_door", "px": [sh(p) for p in door]}},
                           "gable": {"mode": "vanishing",
                                     "horizontals": [[sh(g(.5, 2.6)), sh(g(8.5, 2.6))], [sh(g(.5, .6)), sh(g(8.5, .6))]],
                                     "verticals": [[sh(g(.3, .2)), sh(g(.3, 2.6))], [sh(g(9.1, .2)), sh(g(9.1, 2.6))]]}},
                "measure": [{"name": "eave", "plane": "front_wall", "kind": "height", "a": sh([4, 0, 0]), "b": sh([4, 3.1, 0])},
                            {"name": "length", "plane": "front_wall", "kind": "horizontal", "a": sh([0, 1.2, 0]), "b": sh([9.5, 1.2, 0])},
                            {"name": "length from the door alone", "plane": "front_ref", "kind": "horizontal", "a": sh([0, 1.2, 0]), "b": sh([9.5, 1.2, 0])},
                            {"name": "pitch", "plane": "gable", "kind": "pitch", "offplane_m": 0.0, "low": sh(g(.2, 2.6)), "high": sh(g(4.7, 2.6 + 4.5 * 3.8 / 12))}]}

    def test_vanishing_with_scale_beats_a_small_door_alone(self):
        r = {x["name"]: x for x in M.measure_all(self.spec(), n=600)}
        self.assertLess(abs(r["eave"]["value"] - 3.1 / FT), 2.5 * r["eave"]["sigma"])
        self.assertLess(abs(r["length"]["value"] - 9.5 / FT), 2.5 * r["length"]["sigma"])
        self.assertLess(r["length"]["sigma"], 1.5)                    # ft, on a 31 ft wall
        self.assertGreater(r["length from the door alone"]["sigma"], 3 * r["length"]["sigma"])   # the 50 px door cannot carry a 31 ft wall

    def test_street_facing_gable_pitch_sigma(self):
        r = M.measure_all(self.spec(), n=600)[-1]
        self.assertLess(abs(r["value"] - 3.8), 2.5 * r["sigma"])
        self.assertLess(r["sigma"], 0.4)
        s3 = M.measure_all(self.spec(px=3.0), n=600)[-1]
        self.assertGreater(s3["sigma"], r["sigma"])


class TestVanishingRectification(unittest.TestCase):
    """The pitch of a gable wall with NO reference object on it (the door is behind a van): two horizontal and two
    vertical lines on the wall plus the focal length give the true angle."""

    def test_pitch_without_any_size(self):
        rng = np.random.default_rng(11)
        f = 1500.0
        K, R, t = S.look_at((16.0, 1.7, 17.0), (4.7, 2.5, 0), f, 1920, 1080)
        sc = S.gable_scene(pitch_in12=3.8)
        sh = lambda p: noisy(S.shoot(K, R, t, [p])[0], rng)  # noqa: E731
        spec = {"photo_id": "synthetic", "px_sigma": 1.5, "image": {"width": 1920, "height": 1080, "f_px": f, "f_sigma_px": 0.05 * f},
                "planes": {"gable": {"mode": "vanishing",
                                     "horizontals": [[sh([0, 2.5, 0]), sh([9.4, 2.5 - 0.0, 0])], [sh([0.5, 0.4, 0]), sh([9.0, 0.4, 0])]],
                                     "verticals": [[sh([0, 0, 0]), sh([0, 2.5, 0])], [sh([9.4, 0, 0]), sh([9.4, 2.4, 0])]]}},
                "measure": [{"name": "gable pitch", "plane": "gable", "kind": "pitch", "low": sh(sc["left"]), "high": sh(sc["apex"]), "offplane_m": 0.0},
                            {"name": "apex", "plane": "gable", "kind": "apex_fraction", "a": sh(sc["left"]), "b": sh(sc["right"]), "c": sh(sc["apex"])}]}
        r = {x["name"]: x for x in M.measure_all(spec, n=500)}
        self.assertLess(abs(r["gable pitch"]["value"] - 3.8), 2.5 * r["gable pitch"]["sigma"])
        self.assertIn("none", r["gable pitch"]["assumed"]["object"])
        self.assertLess(abs(r["apex"]["value"] - 0.6), 0.1)

    def test_lengths_refused(self):
        spec = {"image": {"width": 1920, "height": 1080, "f_px": 1500}, "px_sigma": 1.0,
                "planes": {"g": {"mode": "vanishing", "horizontals": [[[0, 0], [100, 5]], [[0, 50], [100, 54]]], "verticals": [[[10, 0], [11, 100]], [[90, 0], [91, 100]]]}},
                "measure": [{"name": "w", "plane": "g", "kind": "horizontal", "a": [0, 0], "b": [10, 0]}]}
        with self.assertRaises(M.PickError):
            M.measure_all(spec, n=5)


if __name__ == "__main__":
    unittest.main()


class TestApexUnknownYaw(unittest.TestCase):
    def test_bound_contains_truth_for_any_yaw(self):
        from photomeasure import gable as GB
        K0 = 1206 / 2
        for yaw, true_frac in ((0, 0.40), (25, 0.40), (-35, 0.60), (50, 0.55)):
            f = 800.0
            K, R, t = S.look_at((4.7 + 20 * np.sin(np.radians(yaw)), 1.6, 20 * np.cos(np.radians(yaw))), (4.7, 2.0, 0), f, 1206, 2622)
            uv = S.shoot(K, R, t, [[0, 2.5, 0], [9.4 * true_frac, 2.5, 0], [9.4, 2.5, 0]])
            b = GB.bound(uv[0, 0], uv[1, 0], uv[2, 0], 603, sigma_px=0.5, seed=3)
            self.assertLess(b["lo"], true_frac + 0.01)
            self.assertGreater(b["hi"], true_frac - 0.01)

    def test_desk_fraction_needs_a_large_yaw(self):
        from photomeasure import gable as GB
        # the garage gable columns picked from the photo (left corner 421, apex 681, right corner 1045)
        self.assertLess(GB.bound(421, 681, 1045, 603, yaw_deg=40)["hi"], 0.60)    # within +-40 deg of yaw the desk's 0.61 is out of the 95 % range
        self.assertGreater(GB.bound(421, 681, 1045, 603, yaw_deg=60)["hi"], 0.61)  # it needs about 50 deg or more: the claim depends on the yaw
