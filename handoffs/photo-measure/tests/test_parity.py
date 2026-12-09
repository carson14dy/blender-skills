"""Our geometry must agree with Blender-Suite's propmodel/photo.py (the owner's method) to numerical precision.
Set BLENDER_SUITE_PIPELINE to its property-model-pipeline folder (default: ../../../blender-suite/...); skipped if absent."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
from photomeasure import geometry as G  # noqa: E402
from photomeasure import synth as S  # noqa: E402

PIPE = os.environ.get("BLENDER_SUITE_PIPELINE") or os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "blender-suite", "property-model-pipeline"))


@unittest.skipUnless(os.path.exists(os.path.join(PIPE, "propmodel", "photo.py")), "Blender-Suite pipeline not found")
class TestParity(unittest.TestCase):
    def test_same_numbers_as_blender_suite(self):
        sys.path.insert(0, PIPE)
        from propmodel import photo as P
        K, R, t = S.look_at((8, 1.7, 18), (3, 3, 0), 1500, 1920, 1080)
        X = np.array([[0, 0, 0], [10, 0, 0], [10, 3, 0], [0, 3, 0], [0, 3, -9], [10, 3, -9], [5, 4.6, -4], [5, 4.6, 0.3]], float)
        uv = S.shoot(K, R, t, X) + np.random.default_rng(0).normal(0, 0.7, (8, 2))
        a, b = G.solve_camera(uv, X), P.solve_camera(uv, X)
        np.testing.assert_allclose(a["centre"], b["centre"], atol=1e-6)
        self.assertAlmostEqual(a["rms_px"], b["rms_px"], places=6)
        door = S.shoot(K, R, t, S.rect3(1, 0, 0.9144, 2.032))
        np.testing.assert_allclose(G.homography(door, G.rect_corners(0.9144, 2.032)), P.homography(door, G.rect_corners(0.9144, 2.032)), atol=1e-9)


if __name__ == "__main__":
    unittest.main()
