"""The real office model, photographed by a virtual camera: the whole chain on known answers, no real photo."""
import json
import math
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
from photomeasure import desk as D  # noqa: E402
from photomeasure import geometry as G  # noqa: E402
from photomeasure import measure as M  # noqa: E402
from photomeasure import model as MD  # noqa: E402
from photomeasure import overlay as OV  # noqa: E402
from photomeasure import synth as S  # noqa: E402

GLTF = os.path.normpath(os.path.join(HERE, "..", "..", "studio-lab", "site", "houses", "missoula-office.gltf.json"))
FT = 0.3048


class TestOfficeModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = D.load()
        cls.g = MD.load_gltf(GLTF)

    def test_gltf_matches_roof_json(self):
        shift, err = MD.centre_from_roof(self.doc, self.g["Roof"])
        self.assertLess(err, 0.005)             # every roof vertex of the glTF is a roof.json vertex (within 5 mm)

    def test_desk_table_is_complete(self):
        t = D.by_target(self.doc)
        for k in ("G.pitch", "M.pitch", "M.eave_height", "G.width", "G.apex_fraction", "G.ridge_height", "M.ridge_height", "roof.pitch"):
            self.assertIn(k, t)
        self.assertAlmostEqual(t["M.ridge_height"]["value"], 15.1, delta=0.1)          # the coordinator's 15.1 ft
        self.assertAlmostEqual(t["M.ridge_height"]["value"] - t["G.ridge_height"]["value"], 0.7, delta=0.1)
        self.assertAlmostEqual(t["roof.pitch"]["value"], 3.8, delta=0.05)

    def _street_camera(self, f=1500.0):
        # 25 m south of the building on the street, eye height 1.7 m above the lidar ground, looking at the front
        return self._look_at_z_up((1.0, -34.0, 1.7), (1.5, -8.0, 3.0), f)

    @staticmethod
    def _look_at_z_up(C, target, f, W=1920, H=1080):
        C, target = np.array(C, float), np.array(target, float)
        z = target - C
        z /= np.linalg.norm(z)
        x = np.cross(z, [0, 0, 1.0])
        x /= np.linalg.norm(x)
        y = np.cross(z, x)
        R = np.vstack([x, y, z])
        return np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1.0]]), R, -R @ C

    def test_camera_match_on_virtual_street_photo(self):
        K, R, t = self._street_camera()
        pts = MD.named_points(self.doc)
        names = ["eave5.a", "eave5.b", "rake11.b", "rake14.a", "ridge1.b", "ridge1.a", "ridge0.b", "ridge0.a", "eave7.a", "eave6.b"]
        X = np.array([pts[n] for n in names])
        uv, depth = G.project(K, R, t, X)
        self.assertTrue((depth > 0).all())
        rng = np.random.default_rng(1)
        noisy_uv = uv + rng.normal(0, 1.0, uv.shape)
        cam = G.solve_camera(noisy_uv, X)
        self.assertLess(cam["rms_px"], 3.0)
        self.assertLess(np.linalg.norm(np.array(cam["centre"]) - [1.0, -34.0, 1.7]), 1.0)
        bad = noisy_uv.copy()
        bad[3] += [120, 80]
        self.assertGreater(G.solve_camera(bad, X)["rms_px"], 5.0)         # the 5 px rule catches one wrong pick
        # overlay: the model edges land inside the frame where the camera sees them
        walls = MD.gltf_to_local(self.g["Walls"], MD.centre_from_roof(self.doc, self.g["Roof"])[0])
        img = OV.draw(cam, MD.edge_list(self.doc, walls), size=(1920, 1080))
        arr = np.asarray(img)
        self.assertGreater(int((arr.sum(axis=2) > 150).sum()), 500)        # lines were drawn

    def test_gable_pitch_from_virtual_photo_with_a_garage_door(self):
        pts = MD.named_points(self.doc)
        L, Rr, A = np.array(pts["rake11.b"]), np.array(pts["rake14.a"]), np.array(pts["ridge1.b"])
        # the gable plane: origin at the left drip corner, x along the wall, y up
        ux = (Rr - L)[:2]
        span = float(np.linalg.norm(ux))
        ux /= span
        o = np.array([L[0], L[1], 0.0])
        to3 = lambda x, y: o + np.array([x * ux[0], x * ux[1], y])  # noqa: E731
        la, ra = (L[0] * 0 + 0.0, L[2]), (span, Rr[2])
        ap = ((A[:2] - L[:2]) @ ux, A[2])
        s_left = (ap[1] - la[1]) / (ap[0] - la[0])
        s_right = (ap[1] - ra[1]) / (ra[0] - ap[0])
        K, R, t = self._street_camera()
        rng = np.random.default_rng(2)
        shoot = lambda x, y: (G.project(K, R, t, [to3(x, y)])[0][0] + rng.normal(0, 1.5, 2)).tolist()  # noqa: E731
        door = [shoot(span / 2 - 8 * FT, 0.0), shoot(span / 2 + 8 * FT, 0.0), shoot(span / 2 + 8 * FT, 7 * FT), shoot(span / 2 - 8 * FT, 7 * FT)]
        spec = {"photo_id": "virtual", "date": "2026-12", "px_sigma": 1.5, "image": {"width": 1920, "height": 1080, "f_px": 1500, "f_sigma_px": 60},
                "planes": {"gable": {"ref": {"object": "garage_door_double", "px": door}}},
                "measure": [{"name": "left rake pitch", "plane": "gable", "kind": "pitch", "low": shoot(*la), "high": shoot(*ap), "target": "G.pitch", "offplane_m": 0},
                            {"name": "right rake pitch", "plane": "gable", "kind": "pitch", "low": shoot(*ra), "high": shoot(*ap), "target": "G.pitch", "offplane_m": 0},
                            {"name": "apex", "plane": "gable", "kind": "apex_fraction", "a": shoot(*la), "b": shoot(*ra), "c": shoot(*ap), "target": "G.apex_fraction"}]}
        r = {x["name"]: x for x in M.measure_all(spec, n=500)}
        self.assertLess(abs(r["left rake pitch"]["value"] - 12 * s_left), 2.5 * r["left rake pitch"]["sigma"])
        self.assertLess(abs(r["right rake pitch"]["value"] - 12 * s_right), 2.5 * r["right rake pitch"]["sigma"])
        self.assertLess(abs(r["apex"]["value"] - ap[0] / span), 0.08)
        # and the desk's own figures for this wall are the ones the picks were built from
        t_ = D.by_target(self.doc)
        self.assertAlmostEqual(t_["G.apex_fraction"]["value"], ap[0] / span, delta=0.03)


if __name__ == "__main__":
    unittest.main()
