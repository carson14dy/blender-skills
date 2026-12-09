"""Offline tests for the Missoula desk-estimate profile: python3 -m unittest discover -s tests (skill folder)."""
import math
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

from roofmeasure import mt_proj, mt_sources as S  # noqa: E402

OFFICE = (-114.034806, 46.829448)           # state address point, 2238 42nd St
OFFICE_6514 = (254406.35973882984, 296635.9064848053)   # pyproj 3.x: Transformer(4326 -> 6514)


class Projection(unittest.TestCase):
    def test_matches_pyproj_value(self):
        x, y = mt_proj.lonlat_to_mt(*OFFICE)
        self.assertAlmostEqual(float(x), OFFICE_6514[0], places=4)
        self.assertAlmostEqual(float(y), OFFICE_6514[1], places=4)

    def test_round_trip(self):
        for lon, lat in ((-114.03, 46.83), (-113.99, 46.88), (-114.1, 46.75), (-109.5, 44.25)):
            x, y = mt_proj.lonlat_to_mt(lon, lat)
            lo, la = mt_proj.mt_to_lonlat(x, y)
            self.assertAlmostEqual(float(lo), lon, places=9)
            self.assertAlmostEqual(float(la), lat, places=9)

    def test_origin(self):
        x, y = mt_proj.lonlat_to_mt(-109.5, 44.25)
        self.assertAlmostEqual(float(x), 600000.0, places=6)
        self.assertAlmostEqual(float(y), 0.0, places=6)

    def test_true_north_is_3_3_deg_east_of_grid_north_at_missoula(self):
        lon, lat = OFFICE
        x, y = mt_proj.lonlat_to_mt(lon, lat)
        x2, y2 = mt_proj.lonlat_to_mt(lon, lat + 1e-4)
        grid_az_of_true_north = math.degrees(math.atan2(float(x2 - x), float(y2 - y)))
        self.assertAlmostEqual(grid_az_of_true_north, 3.317, places=2)
        self.assertAlmostEqual(mt_proj.convergence_deg(lon), -grid_az_of_true_north, places=3)


class Frame(unittest.TestCase):
    def setUp(self):
        self.fr = S.LocalFrame(*OFFICE)

    def test_round_trip_grid(self):
        gx, gy = OFFICE_6514[0] + 12.5, OFFICE_6514[1] - 30.0
        x, y = self.fr.from_grid(gx, gy)
        bx, by = self.fr.to_grid(x, y)
        self.assertAlmostEqual(float(bx), gx, places=9)
        self.assertAlmostEqual(float(by), gy, places=9)

    def test_lengths_kept(self):
        x, y = self.fr.from_grid(OFFICE_6514[0] + 3.0, OFFICE_6514[1] + 4.0)
        self.assertAlmostEqual(float(math.hypot(x, y)), 5.0, places=6)

    def test_grid_north_vector_points_3_3_deg_west_of_true_north(self):
        # a point 100 m north on the grid lies at true azimuth -3.3 degrees (grid north is west of true north)
        x, y = self.fr.from_grid(OFFICE_6514[0], OFFICE_6514[1] + 100.0)
        self.assertAlmostEqual(math.degrees(math.atan2(float(x), float(y))), -3.317, places=2)

    def test_true_north_matches_geography(self):
        # 100 m due north in latitude is straight up in the local frame
        lat1 = OFFICE[1] + 100.0 / 111200.0
        gx, gy = mt_proj.lonlat_to_mt(OFFICE[0], lat1)
        x, y = self.fr.from_grid(gx, gy)
        self.assertLess(abs(float(x)), 0.05)
        self.assertAlmostEqual(float(y), 100.0, delta=0.3)

    def test_mercator_stretch(self):
        # 10 ground metres east is 10 / cos(lat) Mercator metres
        mx, my = self.fr.to_merc(10.0, 0.0)
        self.assertAlmostEqual(float(mx - self.fr.mx0), 10.0 / math.cos(math.radians(OFFICE[1])), places=6)
        x, y = self.fr.from_merc(mx, my)
        self.assertAlmostEqual(float(x), 10.0, places=9)


class PropertyRecord(unittest.TestCase):
    RAW = {"Property": {"TaxYear": 2026, "LivUnits": 1.0, "OwnerName": "SECRET"},
           "Owners": [{"Party": "SECRET"}], "Deeds": [{"Book": "1"}],
           "Residentials": [{"ResType": "SFR", "YearBuilt": 1965.0, "StoryHeight": 1.0, "RoofType": 3, "SFLA": 1288.0, "RCN": 1}],
           "Permits": [{"Type": "ROOF", "Status": "Closed", "IssueDate": "2022-01-10T00:00:00", "Amount": 16000.0,
                        "Description": "REROOF"},
                       {"Type": "DECK", "Status": "Closed", "IssueDate": "2016-05-31T00:00:00", "Description": "owner John built it"}]}

    def test_only_allowed_fields_survive(self):
        kept = S.keep_property_fields(self.RAW)
        text = repr(kept)
        self.assertNotIn("SECRET", text)
        self.assertNotIn("Book", text)
        self.assertNotIn("16000", text)
        self.assertEqual(kept["Residentials"][0]["YearBuilt"], 1965.0)
        self.assertEqual(kept["Permits"][0]["Description"], "REROOF")
        self.assertEqual(kept["Permits"][1]["Description"], "")       # description that mentions an owner is dropped

    def test_survey_predates(self):
        kept = S.keep_property_fields(self.RAW)
        self.assertEqual(S.survey_predates(kept), (False, []))      # built 1965, reroof 2022 does not count
        newer = S.keep_property_fields(dict(self.RAW, Residentials=[{"YearBuilt": 2021.0}]))
        flag, why = S.survey_predates(newer)
        self.assertTrue(flag)
        self.assertIn("year built 2021", why[0])
        add = S.keep_property_fields(dict(self.RAW, Permits=[{"Type": "ADDITION", "IssueDate": "2022-03-01", "Status": "Closed"}]))
        self.assertTrue(S.survey_predates(add)[0])
        self.assertFalse(S.survey_predates({})[0])


class Footprint(unittest.TestCase):
    def test_pick_footprint(self):
        gx, gy = OFFICE_6514
        sq = np.array([[gx - 5, gy - 5], [gx + 5, gy - 5], [gx + 5, gy + 5], [gx - 5, gy + 5], [gx - 5, gy - 5]])
        far = sq + 40
        fps = [dict(id=1, rings=[far]), dict(id=2, rings=[sq])]
        f, d = S.pick_footprint(fps, *OFFICE)
        self.assertEqual(f["id"], 2)
        self.assertEqual(d, 0.0)
        f, d = S.pick_footprint([dict(id=1, rings=[far])], *OFFICE)
        self.assertIsNone(f)


if __name__ == "__main__":
    unittest.main()


class Towns(unittest.TestCase):
    def test_route(self):
        from roofmeasure import mt_towns
        self.assertEqual(mt_towns.route(*OFFICE)["path"], "desk")
        self.assertEqual(mt_towns.route(-114.0835, 46.7527)["town"], "Lolo")
        r = mt_towns.route(-114.1590, 46.2480)
        self.assertEqual((r["path"], r["town"], r["access"]), ("point-cloud", "Hamilton", "tiles"))
        self.assertEqual(mt_towns.route(-114.3000, 48.2000)["town"], "Kalispell")
        self.assertEqual(mt_towns.route(-108.5, 45.8)["path"], "outside")
        self.assertIn("--force-desk", mt_towns.message(r))
