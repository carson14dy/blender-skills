"""Offline tests for the alt-sources scripts. No network: everything runs on small inline fixtures and the saved office inputs.

    python3 -m unittest discover -s handoffs/alt-sources/tests -v
"""
import csv
import datetime as dt
import json
import math
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import build_obs  # noqa: E402
import cadastral_dims as CD  # noqa: E402
import ept_probe  # noqa: E402
import fetch_aerials  # noqa: E402
import emit_trace_vertices as ETV  # noqa: E402
import footprint_features as FF  # noqa: E402
import footprints as FP  # noqa: E402
import geo  # noqa: E402
import imagery_catalogue as IC  # noqa: E402
import lidar_coverage as LC  # noqa: E402
import naip_stac  # noqa: E402
import wayback_catalog as WB  # noqa: E402
import obs_check  # noqa: E402
import outline_trace as OT  # noqa: E402
import permits as PM  # noqa: E402
import register_local as RL  # noqa: E402
import shadow_height as SH  # noqa: E402
import shadow_model as SM  # noqa: E402
import sun  # noqa: E402

INPUTS = os.path.join(ROOT, "office", "inputs")
ROOF = os.path.join(HERE, "fixtures", "roof_min.json")


class Sun(unittest.TestCase):
    def test_position_matches_noaa_values(self):
        # values from the NOAA/astral implementation (geometric elevation, no refraction)
        az, el = sun.sun_position(46.8294329, -114.0348359, dt.datetime(2023, 4, 15, 21, 30, tzinfo=dt.timezone.utc))
        self.assertAlmostEqual(az, 222.43, delta=0.05)
        self.assertAlmostEqual(el, 45.89, delta=0.05)
        az, el = sun.sun_position(46.8294329, -114.0348359, dt.datetime(2026, 3, 20, 17, 0, tzinfo=dt.timezone.utc))
        self.assertAlmostEqual(az, 130.09, delta=0.05)
        self.assertAlmostEqual(el, 31.19, delta=0.05)

    def test_time_from_azimuth_roundtrip(self):
        t = sun.time_from_azimuth(46.8294329, -114.0348359, dt.date(2023, 4, 15), 210, -6)
        self.assertEqual(len(t), 1)
        self.assertEqual(t[0][0], "14:53")
        self.assertAlmostEqual(t[0][1], 49.6, delta=0.2)

    def test_flat_ground_height_is_length_times_tan_el(self):
        self.assertAlmostEqual(sun.height_from_shadow(2.0, 180, 45), 2.0, places=6)
        # a roof rising along the shadow shortens it: the same shadow means a taller object on a rising roof
        self.assertGreater(sun.height_from_shadow(2.0, 180, 45, gy=0.3), 2.0)   # uphill is north (gy>0), shadow points north at az 180
        self.assertLess(sun.height_from_shadow(2.0, 180, 45, gy=-0.3), 2.0)

    def test_sigma_is_positive_and_seeded(self):
        a = sun.sigma_height(1.5, 0.25, 210, 4, 48, 1.3, 0.0, -0.3, 0.05)
        b = sun.sigma_height(1.5, 0.25, 210, 4, 48, 1.3, 0.0, -0.3, 0.05)
        self.assertEqual(a, b)
        self.assertGreater(a[1], 0)

    def test_us_dst(self):
        self.assertEqual(sun.us_tz_offset(dt.date(2026, 3, 7)), -7)
        self.assertEqual(sun.us_tz_offset(dt.date(2026, 3, 8)), -6)
        self.assertEqual(sun.us_tz_offset(dt.date(2026, 11, 1)), -7)


class Shadows(unittest.TestCase):
    def test_shadow_analysis_office_2023(self):
        res = SH.analyse(json.load(open(os.path.join(INPUTS, "shadow_2023.json"))))
        self.assertEqual(res["localTime"][:2], "15")
        self.assertTrue(45 < res["sunElevationDeg"] < 52)
        for f in res["features"]:
            self.assertTrue(0.8 < f["heightAboveRoofM"] < 1.8)

    def test_undated_window_is_march(self):
        res = SH.analyse_undated(json.load(open(os.path.join(INPUTS, "shadow_2026.json"))))
        self.assertTrue(res["firstDate"].startswith("2026-02") or res["firstDate"].startswith("2026-03"))
        self.assertTrue(res["lastDate"].startswith("2026-03") or res["lastDate"].startswith("2026-04"))

    def test_forward_shadow_of_a_box_roof(self):
        # a 10 x 10 flat roof at 4 m, sun due south at 45 degrees: the shadow falls 4 m north
        plane = [[(0, 0, 4), (10, 0, 4), (10, 10, 4), (0, 10, 4)]]
        sh = SM.shadow_only(plane, 180, 45)
        self.assertAlmostEqual(sh.area, 40.0, places=3)
        self.assertAlmostEqual(sh.bounds[3], 14.0, places=3)


class Tiles(unittest.TestCase):
    def test_tile_math(self):
        c, r = geo.tile_of(geo.OFFICE_LON, geo.OFFICE_LAT, 21)
        self.assertEqual((c, r), (384274, 739077))   # inside the 6x6 tile window the fetch makes around the office
        self.assertAlmostEqual(geo.ground_mpp(21, geo.OFFICE_LAT), 0.05107, places=4)
        px, py = geo.pixel_of(geo.OFFICE_LON, geo.OFFICE_LAT, 21, 384272, 739075)
        self.assertAlmostEqual(px, 750.8, delta=0.2)
        self.assertAlmostEqual(py, 759.4, delta=0.2)

    def test_window_tiles_cover_the_office(self):
        c0, r0, c1, r1 = fetch_aerials.window_tiles(geo.OFFICE_LON, geo.OFFICE_LAT, 30, 21)
        self.assertLessEqual(c0, 384275)
        self.assertGreaterEqual(c1, 384275)
        self.assertEqual((c0, r0), (384272, 739075))

    def test_registration_finds_a_shifted_patch(self):
        import numpy as np
        rng = np.random.default_rng(3)
        big = rng.random((120, 140)) * 255
        small = big[30:70, 50:100].copy()
        r, c, peak = RL.ncc_locate(big, small)
        self.assertEqual((r, c), (30, 50))
        self.assertGreater(peak, 0.99)


class Ept(unittest.TestCase):
    def test_deepest_node_walk(self):
        bounds = [0, 0, 0, 1024, 1024, 1024]
        pages = {"0-0-0-0": {"0-0-0-0": 100, "1-0-0-0": 90, "1-1-1-1": 5, "2-0-0-0": -1},
                 "2-0-0-0": {"2-0-0-0": 40, "3-0-0-0": 30, "3-1-1-0": 0}}
        fetch = lambda k: pages.get(k)
        depth, key, cnt, reads = ept_probe.deepest(bounds, 10, 10, fetch)
        self.assertEqual((depth, key, cnt), (3, "3-0-0-0", 30))
        self.assertEqual(reads, 2)
        # a column with no deeper nodes stops at depth 1
        depth, key, cnt, _ = ept_probe.deepest(bounds, 900, 900, fetch)
        self.assertEqual(depth, 1)

    def test_merc(self):
        x, y = ept_probe.lonlat_to_3857(-114.0348359, 46.8294329)
        self.assertAlmostEqual(x, -12694300, delta=2)
        self.assertAlmostEqual(y, 5914277.5, delta=2)


class Records(unittest.TestCase):
    def test_cadastral_keeps_only_named_fields(self):
        raw = [{"details": [{"yearBuilt": 1965, "yearRemodel": 0, "sfla": 1288, "firstCostArea": 1288, "ownerName": "X", "comments": "call Y",
                             "rcn": 999, "mobileHomeSerialNumber": "Z"}],
                "additions": [{"firstDescription": "69 - Garage", "area": 528, "year": 0, "cost": 5, "ownerName": "X"}],
                "otherFeatures": [{"typeDescription": "porch", "quantity": 1, "value": 9}]}]
        out = CD.reduce_dwelling(raw)
        blob = json.dumps(out)
        for bad in ("ownerName", "comments", "call Y", "rcn", "Serial", "cost", "value"):
            self.assertNotIn(bad, blob)
        self.assertIsNone(out["details"][0]["yearRemodel"])      # 0 is unknown, never a date
        self.assertIsNone(out["additions"][0]["year"])
        self.assertEqual(out["details"][0]["sfla"], 1288)

    def test_cadastral_endpoint_whitelist(self):
        for bad in ("api/v1/Properties/Owner", "api/v1/Properties/Summary", "api/v1/Properties/Search"):
            with self.assertRaises(ValueError):
                CD.get(bad, {})

    def test_permit_text_never_survives(self):
        feats = [{"attributes": {"B1_PER_GROUP": "Building", "B1_PER_TYPE": "Residential Construction", "B1_PER_SUB_TYPE": "NA",
                                 "B1_PER_CATEGORY": "NA", "ApplicationDate": 1639699200000, "RecordStatus": "Inspections Complete",
                                 "RecordStatusDate": 1646870400000,
                                 "DescriptionOfWork": "Re-roof 28 squares tear off shingle for John Q Public, Acme Roofing",
                                 "RecordName": "Jane Doe"}}]
        rows = PM.reduce_rows(feats)
        blob = json.dumps(rows)
        for bad in ("John", "Public", "Acme", "Jane", "Doe"):
            self.assertNotIn(bad, blob)
        self.assertEqual(rows[0]["ApplicationDate"], "2021-12-17")
        self.assertIn("re-roof", rows[0]["words"])
        self.assertEqual(rows[0]["areas"], [{"value": 28.0, "unit": "squares"}])

    def test_permit_prefix_is_validated(self):
        with self.assertRaises(ValueError):
            PM.query("x' OR 1=1 --")

    def test_saved_inputs_have_no_owner_or_text_fields(self):
        for name in ("cadastral_dims.json", "permits.json", "footprints.json"):
            blob = open(os.path.join(INPUTS, name)).read().lower()
            for bad in ("owner", "taxpayer", "contractor", "descriptionofwork", "recordname", "@"):
                self.assertNotIn(bad, blob, "%s mentions %s" % (name, bad))


class Outlines(unittest.TestCase):
    def test_trace_rectangle(self):
        tr = {"mPerPx": 0.1, "pixelShift": [0, 0], "names": list("ABCD"), "pointsPx": [[0, 0], [100, 0], [100, 50], [0, 50]],
              "cornerSigmaPx": 4, "edgeSystematicM": 0.1}
        m, poly = OT.trace_metrics(tr)
        self.assertAlmostEqual(m["areaM2"], 50.0, places=2)
        self.assertAlmostEqual(m["perimeterM"], 30.0, places=2)
        self.assertAlmostEqual(m["edges"][0]["lengthM"], 10.0, places=3)
        self.assertGreater(m["areaSigmaPct"], 0)

    def test_footprint_compare_identical_and_shifted(self):
        ring = [[geo.OFFICE_LON + dx / 76000.0, geo.OFFICE_LAT + dy / 111132.0] for dx, dy in [(-5, -5), (5, -5), (5, 5), (-5, 5), (-5, -5)]]
        ref = FP.ring_to_local(ring)
        r = FP.compare({"name": "same", "ring": ring}, ref, (0, 0))
        self.assertAlmostEqual(r["iou"], 1.0, places=3)
        self.assertEqual(r["bestShiftM"], [0.0, 0.0])
        r2 = FP.compare({"name": "moved", "ring": ring}, ref.__class__([(x + 1.0, y) for x, y in ref.exterior.coords]), (0, 0))
        self.assertAlmostEqual(r2["bestShiftM"][0], 1.0, delta=0.11)


class LaneTrace(unittest.TestCase):
    def test_trace_for_lane_format(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "trace.json")
            OT.main(["--trace", os.path.join(INPUTS, "trace_2023.json"), "--roof", ROOF, "--reg", os.path.join(INPUTS, "reg_2026.json"),
                     "--emit-lane-trace", out])
            t = json.load(open(out))
        self.assertEqual(t["coords"], "local")
        self.assertEqual(len(t["outline"]), 8)
        self.assertTrue(all(len(p) == 2 for p in t["outline"]))
        # the committed copy matches what the script makes today
        committed = json.load(open(os.path.join(ROOT, "office", "trace_for_lane.json")))
        self.assertEqual(committed["outline"], t["outline"])

    def test_trace_is_smaller_than_the_desk_outline_by_the_deck_strip(self):
        res = OT.compare(OT.to_local(OT.trace_metrics(json.load(open(os.path.join(INPUTS, "trace_2023.json"))))[1], json.load(open(os.path.join(INPUTS, "reg_2026.json")))),
                         OT.lane_outline(json.load(open(ROOF))))
        north = [p for p in res["laneOnlyPieces"] if p["centroidLocalM"][1] > 5]
        self.assertTrue(north and 150 < north[0]["areaFt2"] < 320)     # the roofless deck, county: 320 ft2


class FootprintFeatures(unittest.TestCase):
    def test_line_dev(self):
        self.assertAlmostEqual(FF.line_dev([(0, 0), (1, 0.0), (2, 0.0), (5, 0.0)]), 0.0, places=6)
        self.assertGreater(FF.line_dev([(0, 0), (1, 1), (2, 0), (3, 1)]), 0.3)

    def test_state_footprint_includes_most_of_the_deck_and_microsoft_does_not(self):
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            FF.main(["--inputs", INPUTS, "--roof", ROOF])
        res = {r["name"]: r for r in json.loads(buf.getvalue())}
        self.assertGreater(res["state 2019 footprint, raw"]["overlapDeckZoneFt2"], 150)
        self.assertLess(res["Microsoft ML footprint"]["afterBestShift"]["overlapDeckZoneFt2"], 40)
        self.assertGreater(res["Microsoft ML footprint"]["iouWithTraceAfterShift"], 0.9)

    def test_trace_vertices_are_at_the_office(self):
        res = ETV.build(json.load(open(os.path.join(INPUTS, "trace_2023.json"))), json.load(open(os.path.join(INPUTS, "reg_2026.json"))))
        self.assertEqual(len(res["vertices"]), 8)
        for v in res["vertices"]:
            self.assertLess(abs(v["epsg4326"][0] - geo.OFFICE_LON), 0.0003)
            self.assertLess(abs(v["epsg4326"][1] - geo.OFFICE_LAT), 0.0003)
        self.assertEqual(res["imagery"]["captured"], "2023-04-15")


class Imagery(unittest.TestCase):
    def test_wayback_dedupe_by_capture(self):
        cap = lambda d, r: WB.reduce_capture({"SRC_DATE2": d, "SRC_RES": r, "SAMP_RES": r, "NICE_NAME": "Vivid ", "SRC_ACC": 5})
        t = 1534118400000     # 2018-08-13
        rows = [{"releaseId": "1", "releaseDate": "2019-06-26", "capture": cap(t, 0.31)},
                {"releaseId": "2", "releaseDate": "2020-06-10", "capture": cap(t, 0.31)},
                {"releaseId": "3", "releaseDate": "2021-04-08", "capture": cap(1623974400000, 0.5)},     # 2021-06-18
                {"releaseId": "4", "releaseDate": "2021-12-21", "capture": None}]
        res = WB.dedupe(rows)
        self.assertEqual(len(res), 3)
        first = [r for r in res if r["capture"] and r["capture"]["captureDate"] == "2018-08-13"][0]
        self.assertEqual((first["nReleases"], first["firstReleaseId"], first["lastReleaseId"]), (2, "1", "2"))
        self.assertEqual(first["capture"]["leafSeasonFromMonth"], "leaf-on (guess)")
        self.assertEqual(WB.release_date("World Imagery (Wayback 2026-11-18)"), "2026-11-18")
        self.assertEqual(WB.reduce_capture({"SRC_DATE2": None})["captureDate"], None)

    def test_naip_rows_and_crop_url(self):
        feats = [{"id": "b", "properties": {"datetime": "2023-10-19T16:00:00Z", "gsd": 0.6, "naip:year": "2023", "naip:state": "mt"}, "assets": {"image": {}, "thumbnail": {}}},
                 {"id": "a", "properties": {"datetime": "2011-09-10T00:00:00Z", "gsd": 1.0}, "assets": {"image": {}}}]
        rows = naip_stac.reduce_items(feats)
        self.assertEqual([r["id"] for r in rows], ["a", "b"])
        self.assertEqual(rows[1]["leafSeasonFromMonth"], "transitional (guess)")
        u = naip_stac.crop_url("item1", geo.OFFICE_LON, geo.OFFICE_LAT, 30, 300)
        self.assertIn("/300x300.png?", u)
        self.assertIn("collection=naip", u)
        self.assertIn("item=item1", u)
        self.assertNotIn("sig=", u)        # no token in the request


class LidarCoverage(unittest.TestCase):
    def test_hole_in_a_project_polygon_is_not_coverage(self):
        outer = [[-1, -1], [1, -1], [1, 1], [-1, 1], [-1, -1]]
        hole = [[-0.2, -0.2], [0.2, -0.2], [0.2, 0.2], [-0.2, 0.2], [-0.2, -0.2]]
        feats = [{"attributes": {"ProjectName": "ring-with-hole"}, "geometry": {"rings": [outer, hole]}},
                 {"attributes": {"ProjectName": "covers"}, "geometry": {"rings": [[[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5], [-0.5, -0.5]]]}},
                 {"attributes": {"ProjectName": "far"}, "geometry": {"rings": [[[5, 5], [6, 5], [6, 6], [5, 6], [5, 5]]]}}]
        rows = LC.test_features(feats, 0.0, 0.0, ["ProjectName"])
        by = {r["ProjectName"]: r for r in rows}
        self.assertFalse(by["ring-with-hole"]["contains"])
        self.assertAlmostEqual(by["ring-with-hole"]["distanceKm"], 0.2 * 111.0, delta=1.0)
        self.assertTrue(by["covers"]["contains"])
        self.assertGreater(by["far"]["distanceKm"], 500)
        self.assertEqual(rows[0]["ProjectName"], "covers")

    def test_committed_result_says_only_2019_and_phase6_contain_the_office(self):
        res = json.load(open(os.path.join(ROOT, "office", "lidar_coverage.json")))
        self.assertEqual(sorted(r["ProjectName"] for r in res["stateContaining"]), ["MISSOULA_2019_ClrkFrkBttrtRvr", "MT_Statewide_Phase6_D24 QL2"])
        self.assertEqual(res["wesmContaining"], [])


class Catalogue(unittest.TestCase):
    def test_catalogue_merges_all_three_lists_and_every_wayback_release_is_counted(self):
        office = os.path.join(ROOT, "office")
        wb = json.load(open(os.path.join(office, "wayback_catalogue.json")))
        self.assertEqual(sum(e["nReleases"] for e in wb["captures"]), wb["nReleases"])
        sec = IC.build(office)
        dated = list(sec.values())[0]
        dates = [str(r["date"]) for r in dated]
        self.assertEqual(dates, sorted(dates))
        self.assertTrue(any("2025-09-20" in d for d in dates))                 # NAIP 0.3 m
        self.assertTrue(any(d.startswith("2023-04-15") for d in dates))         # City 5 cm
        self.assertTrue(any(d.startswith("2018-08-13") for d in dates))         # Wayback
        md = IC.md_table(dated)
        self.assertNotIn("sig=", md)                                            # no token in any URL


class Observations(unittest.TestCase):
    def test_build_and_check(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(build_obs.main(["--inputs", INPUTS, "--roof", ROOF, "--out", d]), 0)
            rows, err = obs_check.check_file(os.path.join(d, "obs.csv"))
            self.assertEqual(err, [])
            self.assertGreaterEqual(len(rows), 20)
            targets = {r["target"] for r in rows}
            for t in ("roof_outline.area", "roof_outline.perimeter", "building.height", "footprint.area"):
                self.assertIn(t, targets)
            cmp_ = json.load(open(os.path.join(d, "comparison.json")))["comparison"]
            conflicts = [c["source"] for c in cmp_ if c["conflict"]]
            self.assertTrue(any("perimeter" in c for c in conflicts))     # eave + rake length: the traced outline is 3.8 sigma short
            self.assertFalse(any(c["conflict"] for c in cmp_ if "OSM" in c["source"]))

    def test_committed_obs_csv_imports(self):
        path = os.path.join(ROOT, "office", "obs.csv")
        rows, err = obs_check.check_file(path)
        self.assertEqual(err, [])
        for r in rows:
            self.assertTrue(r["sigmaSI"] > 0)
            self.assertNotIn("@", open(path).read())

    def test_checker_rejects_bad_rows(self):
        _, err = obs_check.check_rows([{"target": "roof.area", "value": "29 sq", "sigma": "", "source": "x", "kind": "k", "date": ""}])
        self.assertEqual(len(err), 1)
        _, err = obs_check.check_rows([{"target": "roof.area", "value": "29 sq", "sigma": "0%", "source": "x", "kind": "k", "date": ""}])
        self.assertEqual(len(err), 1)
        ok, err = obs_check.check_rows([{"target": "roof.pitch_weighted", "value": "3.8/12", "sigma": "0.25/12", "source": "x", "kind": "k", "date": ""}])
        self.assertEqual(err, [])
        self.assertAlmostEqual(ok[0]["valueSI"], 3.8 / 12)


if __name__ == "__main__":
    unittest.main()
