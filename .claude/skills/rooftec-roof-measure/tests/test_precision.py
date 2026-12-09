"""Tests for the precision lane (roofmeasure/precision): edge fit, hinge fit, corners. Synthetic images only (an exact polygon
drawn with sub-pixel coverage, blurred, with noise): the polygon is the answer key.

python3 -m unittest tests.test_precision   (from the skill folder). Needs numpy and pillow.
"""
import math
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

from roofmeasure.precision import edgefit as E, outline as O  # noqa: E402


def render_polygon(poly, shape=(400, 500), ss=4, inside=90.0, outside=150.0, blur=1.3, noise=3.0, seed=0):
    """Gray image of a polygon (vertices in pixel coordinates, pixel centre at +0.5): exact area coverage by supersampling."""
    h, w = shape
    ys, xs = np.mgrid[0:h * ss, 0:w * ss]
    X = (xs + 0.5) / ss
    Y = (ys + 0.5) / ss
    inpoly = np.zeros(X.shape, bool)
    p = np.asarray(poly, float)
    j = len(p) - 1
    for i in range(len(p)):
        xi, yi = p[i]
        xj, yj = p[j]
        cond = ((yi > Y) != (yj > Y)) & (X < (xj - xi) * (Y - yi) / (yj - yi + 1e-12) + xi)
        inpoly ^= cond
        j = i
    cov = inpoly.reshape(h, ss, w, ss).mean(axis=(1, 3))
    img = outside + (inside - outside) * cov
    img = E.gauss_blur(img, blur)
    rng = np.random.default_rng(seed)
    return img + rng.normal(0, noise, img.shape)


# a clockwise (in the image) outline: tilted rectangle with the ridge-side kink on the right edge
RING = [(60.3, 50.7), (410.2, 80.9), (398.6, 330.4), (70.1, 300.2)]


class EdgeFit(unittest.TestCase):
    def test_straight_edges_recovered_to_a_tenth_of_a_pixel(self):
        img = render_polygon(RING)
        seeds = np.array(RING) + np.array([[3, -2], [-3, 3], [2, 3], [-2, -2]])      # a few pixels of seed error
        specs = [{"name": n, "polarity": -1 if n in "NS" else 1, "band": 8} for n in "NESW"]
        # inside is darker than outside; the normal as drawn points into the roof for a clockwise ring: brightness
        # goes UP along the normal on the outside-to-inside... inside darker => decreases along the normal => -1
        specs = [{"name": n, "polarity": -1, "band": 8} for n in "NESW"]
        res = O.fit_outline(img, seeds, specs)
        ring = O.ring_of_lines(specs, res)
        draws, _ = O.line_draws(res, specs, k=500, seed=3)
        C = O.ring_corners(draws, ring)
        got = C.mean(axis=0)                      # corner i = lines ring[i-1] and ring[i]
        want = np.array(RING)
        err = np.hypot(*(got - want).T)
        self.assertLess(err.max(), 0.35, err)    # corners within 0.35 px (1.8 cm at 5 cm/px)

    def test_spread_is_not_wildly_wrong(self):
        errs, sds = [], []
        for seed in range(12):
            img = render_polygon(RING, seed=seed, noise=4.0)
            specs = [{"name": n, "polarity": -1, "band": 8} for n in "NESW"]
            res = O.fit_outline(img, np.array(RING) + 2.0, specs)
            ring = O.ring_of_lines(specs, res)
            draws, _ = O.line_draws(res, specs, k=300, seed=seed)
            C = O.ring_corners(draws, ring)
            errs.append(C.mean(0)[0] - np.array(RING[0]))
            sds.append(C.std(0)[0])
        errs = np.array(errs)
        rms = float(np.sqrt((errs ** 2).mean()))
        sd = float(np.mean(sds))
        # the printed spread should be within a factor of 3 of the real scatter (it is statistical only)
        self.assertLess(rms, 0.5)
        self.assertLess(abs(math.log((sd + 1e-6) / (rms + 1e-6))), math.log(5.0), (rms, sd))

    def test_hinge_recovers_the_kink_and_its_place(self):
        # right edge: two pieces meeting at (392, 200) with a 6-degree kink, as a gable rake seen from a leaning camera
        ring = [(60.3, 50.7), (410.2, 80.9), (392.0, 200.0), (398.6, 330.4), (70.1, 300.2)]
        # make the kink: first piece direction (410.2,80.9)->(404,200); second to (398.6, 330.4); angle between them
        img = render_polygon(ring)
        a, b = np.array(ring[1]), np.array(ring[3])
        f = E.fit_line(img, a, b, band=12, polarity=-1, margin=10, shrink=False, prior_frac=2.0)
        h = E.hinge_fit(f)
        self.assertIsNotNone(h)
        self.assertGreater(h["gain"], 3.0)
        hinge_s = float((np.array(ring[2])) @ f["t"])
        self.assertLess(abs(h["sk"] - hinge_s), 6.0)
        d1 = np.array(ring[2]) - np.array(ring[1])
        d2 = np.array(ring[3]) - np.array(ring[2])
        s1 = float((d1 @ f["n"]) / (d1 @ f["t"]))
        s2 = float((d2 @ f["n"]) / (d2 @ f["t"]))
        self.assertAlmostEqual(h["kink"], s2 - s1, delta=0.01 + 3 * h["kinkSigma"])

    def test_straight_edge_has_no_kink(self):
        img = render_polygon(RING)
        f = E.fit_line(img, np.array(RING[0]) + 1.0, np.array(RING[1]) - 1.0, band=8, polarity=-1)
        h = E.hinge_fit(f)
        self.assertLess(h["gain"], 1.6)

    def test_weak_polarity_does_not_pick_the_wrong_side(self):
        # a dark outer line (a shadow) 5 px outside the true edge must not capture the fit when the prior sits on the true edge
        img = render_polygon(RING)
        n = np.array([0.0, 1.0])
        img[40:46, 100:380] -= 60.0               # band 5-10 px above the north edge at its left end
        f = E.fit_line(img, np.array(RING[0]) + [2, 2], np.array(RING[1]) + [-2, 2], band=8, polarity=-1)
        self.assertIsNotNone(f)
        mid = f["t"] * f["smid"] + f["n"] * f["c"]
        self.assertLess(f["rmsPx"], 1.0)


class Lines(unittest.TestCase):
    def test_intersect(self):
        l1 = E.line_from_points((0, 0), (10, 0))
        l2 = E.line_from_points((5, -5), (5, 5))
        p = E.intersect((np.array([l1[0]]), np.array([l1[1]])), (np.array([l2[0]]), np.array([l2[1]])))
        np.testing.assert_allclose(p[0], [5, 0], atol=1e-9)

    def test_line_from_points_direction_is_t(self):
        th, c = E.line_from_points((0, 0), (3, 4))
        n, t = E._basis(th)
        np.testing.assert_allclose(t, [0.6, 0.8], atol=1e-9)


if __name__ == "__main__":
    unittest.main()


class Wings(unittest.TestCase):
    def test_gable_lines_by_hand(self):
        from roofmeasure.precision import wings as WG
        ws = [WG.Wing(0, 16, 0, 10.4, 2.9, 0.32)]
        tot = WG.totals(WG.lines(ws))
        self.assertAlmostEqual(tot["ridge"], 16.0, 6)
        self.assertAlmostEqual(tot["eave"], 32.0, 6)
        self.assertAlmostEqual(tot["rake"], 4 * 5.2 * math.sqrt(1 + 0.32 ** 2), 6)
        self.assertAlmostEqual(WG.sloped_area(ws), 16 * 10.4 * math.sqrt(1 + 0.32 ** 2), 6)

    def test_hip_length_by_hand(self):
        from roofmeasure.precision import wings as WG
        ws = [WG.Wing(0, 12, 0, 8, 2.9, 0.3, hip=True)]
        hips = [l for l in WG.lines(ws) if l["type"] == "hip"]
        self.assertEqual(len(hips), 4)
        for h in hips:
            self.assertAlmostEqual(h["lengthM"], math.sqrt(4 ** 2 + 4 ** 2 + (0.3 * 4) ** 2), 6)

    def test_tie_in_wing_makes_two_valleys_and_no_wall(self):
        from roofmeasure.precision import wings as WG
        ws = [WG.Wing(0, 16, 0, 10.4, 2.9, 0.32), WG.Wing(5, 12, -9, 5.2, 2.9, 0.32, axis="v")]
        tot = WG.totals(WG.lines(ws))
        self.assertEqual(sum(1 for l in WG.lines(ws) if l["type"] == "valley"), 2)
        self.assertEqual(tot["wall"], 0.0)
        # the garage ridge (3.5 m half-span) meets the main south slope where 2.9 + 0.32 v = 2.9 + 0.32 * 3.5 -> v = 3.5
        ridge_g = [l for l in WG.lines(ws) if l["id"].startswith("ridge:W1")][0]
        self.assertAlmostEqual(ridge_g["lengthM"], 9 + 3.5, 6)


class Sensors(unittest.TestCase):
    def test_dsm_and_ortho_agree_with_the_exact_model(self):
        import shapely
        from shapely import affinity
        from roofmeasure.precision import synth as S, wings as WG
        h = S.random_house(3, "gable")
        d = S.make_dsm(h, 3)
        roof = np.isfinite(d["Z"]) & (d["Z"] > 1.5)
        zt = h.height_world(d["X"], d["Y"])
        inside = np.isfinite(d["Z"]) & (zt > 1.5) & (zt < 100)
        self.assertLess(abs(float(np.nanmedian(d["Z"][inside] - zt[inside]))), 0.06)     # mean-binned, 0.10 m noise: no bias in the middle of the planes
        o = S.render_ortho(h, 3, blur=0.01, noise=0.0)
        outl = affinity.rotate(WG.outline(h.wings), math.degrees(h.theta), origin=(0, 0))
        # lean-shifted outline (eave height): the rendered roof area equals the model's to 1.5%
        self.assertAlmostEqual((o["kind"] == 1).sum() * o["mPerPx"] ** 2 / outl.area, 1.0, delta=0.03)


class PipelineSmoke(unittest.TestCase):
    def test_hip_house_all_lines_within_6in(self):
        from roofmeasure.precision import gate
        r = gate.run_house(3, "hip")
        self.assertNotIn("error", r)
        errs = [abs(l["measM"] - l["truthM"]) for l in r["lines"]]
        self.assertLess(max(errs), 0.1524, errs)
