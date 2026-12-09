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
        # local metres are ground metres: 5 grid metres are 5 * 1.00075 on the ground (grid scale 0.99940, elevation factor 0.99985)
        self.assertAlmostEqual(float(math.hypot(x, y)), 5.0 * self.fr.grid_to_ground, places=6)
        self.assertAlmostEqual(self.fr.grid_to_ground, 1.00075, delta=0.00005)
        self.assertAlmostEqual(self.fr.grid_k, 0.999398, delta=0.00002)
        self.assertAlmostEqual(self.fr.elev_factor, 0.999848, delta=0.00002)

    def test_ground_scale_is_exposed(self):
        info = self.fr.scale_info()
        self.assertTrue(info["appliedToLocalMetres"])
        self.assertAlmostEqual(info["combined"], 0.999246, delta=0.00003)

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
        # 10 ground metres east is 10 / (N cos(lat) / a) Mercator metres on the ellipsoid, a little less for the ground height (Web Mercator itself
        # assumes a sphere: 0.18% off east-west here)
        Nr, Mr = mt_proj.ellipsoid_radii(OFFICE[1])
        mx, my = self.fr.to_merc(10.0, 0.0)
        east = Nr * math.cos(math.radians(OFFICE[1])) / mt_proj._A * (1.0 / self.fr.elev_factor)
        self.assertAlmostEqual(float(mx - self.fr.mx0), 10.0 / east, places=6)
        self.assertGreater(abs(10.0 / math.cos(math.radians(OFFICE[1])) - float(mx - self.fr.mx0)), 0.01)      # not the spherical figure
        x, y = self.fr.from_merc(mx, my)
        self.assertAlmostEqual(float(x), 10.0, places=9)


class PropertyRecord(unittest.TestCase):
    # a FAKE cadastral payload with owner-like extras: the filter must drop everything it does not name
    RAW = {"Dwelling": [{"details": [{"type": "SFR", "yearBuilt": 1965, "yearRemodel": 2021, "degreeRemodeled": "", "storyHeight": "1.0",
                                      "roofTypeDescription": "3 - Gable", "fireplaceStacks": 1, "sfla": 1288, "ownerName": "SECRET", "comments": "secret note"}],
                         "additions": [{"firstDescription": "69 - Garage", "area": 528, "year": 0, "cost": 9999, "who": "SECRET"},
                                       {"firstDescription": "Deck", "area": 100, "year": 2022}], "otherFeatures": [{"typeDescription": "x"}]}],
           "Owners": [{"Party": "SECRET"}]}

    def test_only_allowed_fields_survive_and_zero_is_unknown(self):
        kept = S.keep_property_fields(self.RAW)
        text = repr(kept)
        for bad in ("SECRET", "secret", "9999", "Owners", "who", "comments"):
            self.assertNotIn(bad, text)
        self.assertEqual(kept["dwellings"][0]["yearBuilt"], 1965)
        self.assertIsNone(kept["dwellings"][0]["degreeRemodeled"])
        self.assertIsNone(kept["additions"][0]["year"])          # 0 means unknown, never a date
        self.assertEqual(kept["dwellings"][0]["fireplaceStacks"], 1)

    def test_survey_predates_levels(self):
        kept = S.keep_property_fields(self.RAW)
        sev, why = S.survey_predates(kept)
        self.assertEqual(sev, "site-check")                      # a 2022 addition
        self.assertTrue(any("addition 2022" in w for w in why))
        only_remodel = S.keep_property_fields({"Dwelling": [{"details": [{"yearBuilt": 1965, "yearRemodel": 2021}], "additions": []}]})
        self.assertEqual(S.survey_predates(only_remodel)[0], "review")
        newer = S.keep_property_fields({"Dwelling": [{"details": [{"yearBuilt": 2021}], "additions": []}]})
        self.assertEqual(S.survey_predates(newer)[0], "site-check")
        old = S.keep_property_fields({"Dwelling": [{"details": [{"yearBuilt": 1965, "yearRemodel": 2015}], "additions": [{"year": 0}]}]})
        self.assertEqual(S.survey_predates(old), (None, []))
        self.assertEqual(S.survey_predates(None), (None, []))

    def test_every_arcgis_query_names_its_fields(self):
        S.check_out_fields({"outFields": "A,B"})
        for bad in ({}, {"outFields": ""}, {"outFields": "*"}, {"outFields": "A,*"}):
            with self.assertRaises(ValueError):
                S.check_out_fields(bad)

    def test_only_the_four_cadastral_endpoints_are_callable(self):
        from roofmeasure.cityapi import Http
        for ep in ("api/v1/Properties/Summary", "api/v1/Properties/Owner", "api/v1/Properties/Search"):
            with self.assertRaises(ValueError):
                S._cadastral(Http(offline=True), ep, {"geocode": "x"}, None)
        self.assertEqual(set(S.CADASTRAL_ENDPOINTS), {"api/v1/TaxYear", "api/Dwelling", "api/v1/Buildings", "api/MarketLand"})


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
