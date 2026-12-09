"""Joint solve on a synthetic truth: two street cameras photograph the desk model with its garage and ridge numbers
changed; the solve has to land within its own sigma, and never claim to know more than the priors plus the picks give."""
import json
import math
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
from photomeasure import bundle as B  # noqa: E402
from photomeasure import desk as D  # noqa: E402

SPEC = json.load(open(os.path.join(HERE, "..", "office", "picks", "joint_streetview.json")))


def truth_spec(spec, truth, cams, noise, seed=0):
    """Replace every pixel pick of the real picks file by what the truth model and cameras would give."""
    rng = np.random.default_rng(seed)
    doc = D.load()
    P0 = B.Problem(doc, spec, photos=("B", "C"))
    p = {**{k: v[0] for k, v in P0.model.prior.items()}, **{k: v[0] for k, v in P0.model.fixed_prior.items()}, **truth}
    out = json.loads(json.dumps(spec))
    for i, o in enumerate(out["observations"]):
        if o["photo"] not in ("B", "C"):
            continue
        W, H = spec["photos"][o["photo"]]["width"], spec["photos"][o["photo"]]["height"]
        cam = cams[o["photo"]]
        if "u" in o:
            u, _, _ = B.project(cam, P0.model.wall_corner(o["gable_wall"], p), W, H)
            o["u"] = u + rng.normal(0, noise)
            continue
        s = 0.5 if "on_edge" in o else None
        if "on_edge" in o:
            s = {"eave5": {1: 0.5, 2: 0.9}.get(sum(1 for q in out["observations"][:i + 1] if q.get("on_edge") == "eave5"), 0.5), "ridge0": 0.8}[o["on_edge"]]
            xyz = P0.model.on_edge(o["on_edge"], s, p, o.get("fascia_drop", False))
        else:
            xyz = P0.model.point(o["model"], p, o.get("fascia_drop", False))
        u, v, _ = B.project(cam, xyz, W, H)
        o["px"] = [u + rng.normal(0, noise), v + rng.normal(0, noise)]
    out["line_observations"] = []
    return out, p


class TestBundle(unittest.TestCase):
    def test_projection_roundtrip_and_conventions(self):
        cam = np.array([0, -30, 2.5, 0, 0, 0, math.log(900)])
        u, v, z = B.project(cam, [0, 0, 2.5], 1206, 2622)          # a point straight ahead at camera height: the image centre
        self.assertAlmostEqual(u, 603, places=6)
        self.assertAlmostEqual(v, 1311, places=6)
        u2, v2, _ = B.project(cam, [3, 0, 2.5], 1206, 2622)        # east of the axis when looking north: right of centre
        self.assertGreater(u2, 603)
        u3, v3, _ = B.project(cam, [0, 0, 5.5], 1206, 2622)        # higher: up in the image (smaller v)
        self.assertLess(v3, 1311)

    def test_recovers_changed_garage_and_never_overclaims(self):
        truth = {"zg": 4.9, "fa": 0.45, "zl": 2.9, "zr": 2.9, "zm": 4.6, "ze": 3.15}
        cams = {"B": np.array([6.0, -34.0, 2.5, math.radians(-8), math.radians(-4), 0.0, math.log(900)]),
                "C": np.array([-12.0, -30.0, 2.5, math.radians(15), math.radians(-4), 0.0, math.log(1000)])}
        spec, p = truth_spec(SPEC, truth, cams, noise=1.0)
        P = B.Problem(D.load(), spec, photos=("B", "C"), prior_scale=3.0, camera_prior={"pitch_deg": (-4.0, 4.0)})
        P.starts = lambda: [np.array(P.init, float)] + [self._near(P, cams)]
        out = P.run(n=14, seed=1)
        d, t = out["derived"], P.model.pitches(p)
        self.assertLess(out["fit"]["B"]["rms_px"], 6.0)
        self.assertLess(out["fit"]["C"]["rms_px"], 6.0)
        self.assertLess(abs(d["apex_fraction"]["value"] - 0.45), max(3 * d["apex_fraction"]["sigma"], 0.05))
        self.assertLess(abs(d["garage"]["value"] - t["garage"]), max(3 * d["garage"]["sigma"], 0.6))
        for k in ("garage", "main", "apex_fraction"):
            self.assertLessEqual(d[k]["sigma"], d[k]["prior_sigma"] * 1.05)      # the photos never make us less sure than the priors

    @staticmethod
    def _near(P, cams):
        v = np.array(P.init, float)
        for ph, c in cams.items():
            b = P.cam_idx[ph]
            v[b:b + 7] = c
        return v

    def test_unconstrained_parameters_stay_at_their_prior(self):
        # photo A alone has one point: it must teach us nothing about the model
        P = B.Problem(D.load(), SPEC, photos=("A",), prior_scale=3.0)
        P.starts = lambda: [np.array(P.init, float)]
        out = P.run(n=30, seed=2)
        for k in ("zm", "ze", "zl", "zr"):
            self.assertLess(out["params"][k]["info"], 0.5)   # 1 - sigma_post / sigma_prior: near 0 = nothing learned (n=30 draws are noisy)


if __name__ == "__main__":
    unittest.main()


class TestCoordinatorMode(unittest.TestCase):
    def test_level_cameras_shared_focal_street_and_door_line(self):
        """Truth: level cameras, one focal length, a street 0.8 m above the building ground, door tops on the gable face."""
        truth = {"zg": 4.9, "fa": 0.45, "zl": 2.9, "zr": 2.9, "zm": 4.6, "ze": 3.15}
        f = math.log(900)
        cams = {"B": np.array([6.0, -34.0, 0.8 + 2.5, math.radians(-8), 0.0, 0.0, f]), "C": np.array([-12.0, -30.0, 0.8 + 2.5, math.radians(15), 0.0, 0.0, f])}
        spec, p = truth_spec(SPEC, truth, cams, noise=1.0)
        P0 = B.Problem(D.load(), spec, photos=("B", "C"))
        rng = np.random.default_rng(3)
        xs, zd = [1.0, 3.2, 4.4, 8.0], 2.35
        for ll in spec["level_lines"]:
            k = 0
            for seg in ll["segments"]:
                for e in range(2):
                    u, v, _ = B.project(cams["B"], P0.model.door_point(xs[k], zd, {**p}), 1206, 2622)
                    seg[e] = [u + rng.normal(0, 1), v + rng.normal(0, 1)]
                    k += 1
        P = B.Problem(D.load(), spec, photos=("B", "C"), prior_scale=3.0, camera_prior={"pitch_deg": (0, 1.0), "roll_deg": (0, 1.0), "camera_height_m": (2.5, 0.5)},
                      shared_focal=(60.0, 90.0), shared_street=True, doors=True)
        near = np.array(P.init, float)
        for ph, c in cams.items():
            near[P.cam_idx[ph]:P.cam_idx[ph] + 7] = c
        near[P.idx["zs"]] = 0.8
        P.starts = lambda: [np.array(P.init, float), near]
        out = P.run(n=12, seed=4)
        self.assertEqual(P.n_doors, 4)
        d, t = out["derived"], P.model.pitches(p)
        self.assertLess(abs(d["apex_fraction"]["value"] - 0.45), max(3 * d["apex_fraction"]["sigma"], 0.06))
        self.assertLess(abs(d["garage"]["value"] - t["garage"]), max(3 * d["garage"]["sigma"], 0.7))
        self.assertAlmostEqual(out["cameras"]["B"]["f_px"], out["cameras"]["C"]["f_px"], delta=0.05 * out["cameras"]["B"]["f_px"])   # one shared focal length
        self.assertLess(out["cameras"]["B"]["hfov_deg"], 91)
        self.assertLess(abs(out["cameras"]["B"]["pitch_deg"]), 3.5)
