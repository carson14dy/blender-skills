import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from photomeasure import geometry as G  # noqa: E402
from photomeasure import synth as S  # noqa: E402

FT = 0.3048


class TestHomography(unittest.TestCase):
    def test_roundtrip_exact(self):
        K, R, t = S.look_at((6, 1.6, 14), (4, 2, 0), 1400, 1920, 1080)
        door = S.rect3(1.0, 0, 0.9144, 2.032)
        px = S.shoot(K, R, t, door)
        H = G.homography(px, G.rect_corners(0.9144, 2.032))
        far = S.shoot(K, R, t, [[5.0, 2.5, 0.0]])
        p = G.apply_h(H, far)[0]
        self.assertAlmostEqual(p[0], 4.0, places=6)   # x relative to the door's left edge (door at x = 1)
        self.assertAlmostEqual(p[1], 2.5, places=6)


class TestFocalAndAspect(unittest.TestCase):
    def setUp(self):
        self.f, self.W, self.H = 1500.0, 1920, 1080
        self.K, self.R, self.t = S.look_at((9, 1.7, 16), (3, 2, 0), self.f, self.W, self.H)
        self.rect = S.rect3(2.0, 0.0, 16 * FT, 7 * FT)
        self.px = S.shoot(self.K, self.R, self.t, self.rect)

    def test_focal_from_rectangle(self):
        H = G.homography(self.px, G.rect_corners(16 * FT, 7 * FT))
        f = G.focal_from_rectangle(H, self.W / 2, self.H / 2)
        self.assertAlmostEqual(f / self.f, 1.0, delta=0.01)

    def test_aspect_correction_recovers_true_aspect(self):
        # declare the wrong size (9 x 7 ft); the focal length restores the real 16 x 7 aspect
        H = G.homography(self.px, G.rect_corners(9 * FT, 7 * FT))
        k = G.aspect_correction(H, self.f, self.W / 2, self.H / 2)
        self.assertAlmostEqual(9 * k / 16, 1.0, delta=0.005)

    def test_pose(self):
        H = G.homography(self.px, G.rect_corners(16 * FT, 7 * FT))
        # plane coordinates start at the door's lower-left corner (x=2): shift to compare centres
        R, t, C = G.pose_from_plane(H, self.f, self.W / 2, self.H / 2)
        true_c = np.array([9 - 2.0, 1.7, 16.0])
        np.testing.assert_allclose(C, true_c, atol=0.02)


class TestResection(unittest.TestCase):
    def test_camera_from_six_points(self):
        K, R, t = S.look_at((8, 1.7, 18), (3, 3, 0), 1500, 1920, 1080)
        X = np.array([[0, 0, 0], [10, 0, 0], [10, 3, 0], [0, 3, 0], [0, 3, -9], [10, 3, -9], [5, 4.6, -4], [5, 4.6, 0.3]], float)
        uv = S.shoot(K, R, t, X)
        cam = G.solve_camera(uv, X)
        self.assertLess(cam["rms_px"], 0.01)
        np.testing.assert_allclose(cam["centre"], [8, 1.7, 18], atol=0.01)

    def test_wrong_pick_is_flagged(self):
        K, R, t = S.look_at((8, 1.7, 18), (3, 3, 0), 1500, 1920, 1080)
        X = np.array([[0, 0, 0], [10, 0, 0], [10, 3, 0], [0, 3, 0], [0, 3, -9], [10, 3, -9], [5, 4.6, -4], [5, 4.6, 0.3]], float)
        uv = S.shoot(K, R, t, X)
        uv[4] += [90, -60]
        cam = G.solve_camera(uv, X)
        self.assertGreater(cam["rms_px"], 5.0)


if __name__ == "__main__":
    unittest.main()
