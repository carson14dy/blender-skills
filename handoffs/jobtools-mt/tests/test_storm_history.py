import json, os, sys, tempfile, unittest
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import build_storm_history as b

FIX = os.path.join(HERE, 'fixtures')


class Storm(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp()
        cls.path, cls.size, cls.doc = b.build(tmp, cache=FIX, zone_path=os.path.join(FIX, 'zone-county.dbx'), fetched_at='2026-01-01')
        cls.by = {c['fips']: c for c in cls.doc['counties']}

    def test_format(self):
        d = self.doc
        self.assertEqual(d['version'], 1)
        self.assertEqual(d['years'], [2011, 2025])
        self.assertEqual(len(d['counties']), 10)
        self.assertEqual(d['source']['fetched_at'], '2026-01-01')
        for k in ('name', 'url'):
            self.assertIn(k, d['source'])
        self.assertTrue(d['credits'])

    def test_hail_unknown_size_is_null_not_zero(self):
        h = self.by['30063']['hail']
        self.assertEqual(h['count'], 2)           # 2005 event outside the years, Idaho event ignored
        self.assertEqual(h['maxIn'], 1.25)
        sizes = {r['place']: r['sizeIn'] for r in h['recent']}
        self.assertIsNone(sizes['Frenchtown'])
        self.assertEqual(h['recent'][0]['d'], '2020-08-09')  # newest first

    def test_zone_events_counted_once_per_county_per_day(self):
        w = self.by['30063']['winter']
        self.assertEqual(w['count'], 1)           # two zones, same storm and day -> one
        self.assertEqual(w['fromZones'], 1)
        self.assertEqual(self.by['30061']['wind']['count'], 1)   # zone 2 also covers Mineral
        self.assertEqual(self.by['30061']['wind']['maxKt'], 70.0)

    def test_by_year_and_other_types(self):
        by = self.by['30063']['byYear']
        self.assertEqual(by['2021']['winter'], 1)
        self.assertEqual(by['2020']['hail'], 1)
        self.assertEqual(sum(by[y]['hail'] for y in by), 2)
        self.assertEqual(self.by['46099']['hail']['maxIn'], 3.5)
        self.assertIsNone(self.by['30081']['hail']['maxIn'])
        self.assertEqual(self.by['30081']['hail']['count'], 0)

    def test_no_narratives_or_person_names_or_dollars(self):
        with open(self.path) as f:
            txt = f.read()
        for bad in ('Jane', 'Public', 'narrative', '5.00K', 'DAMAGE'):
            self.assertNotIn(bad, txt)

    def test_max_kt_place_excludes_zone_events(self):
        w = self.by['30063']['wind']
        self.assertEqual(w['maxKt'], 70.0)                       # the zone high-wind event
        self.assertTrue(w['maxKtEvent']['zone'])
        self.assertEqual(w['maxKtPlace'], 52.0)                  # the Missoula thunderstorm report
        self.assertEqual(w['maxKtPlaceEvent'], {'d': '2020-08-09', 'place': 'Missoula'})
        mineral = self.by['30061']['wind']                       # only a zone event: no named place, so null (not 0)
        self.assertEqual(mineral['maxKt'], 70.0)
        self.assertIsNone(mineral['maxKtPlace'])
        self.assertIsNone(mineral['maxKtPlaceEvent'])
        self.assertIsNone(self.by['30081']['wind']['maxKtPlace'])

    def test_zone_duplicates_keep_the_place_of_the_strongest_gust(self):
        rows = [
            {'EVENT_TYPE': 'High Wind', 'STATE_FIPS': '30', 'BEGIN_YEARMONTH': '202101', 'BEGIN_DAY': '13', 'BEGIN_TIME': '0100', 'CZ_TYPE': 'Z', 'CZ_FIPS': '1',
             'CZ_NAME': 'LOW ZONE', 'EPISODE_ID': '9', 'EVENT_ID': '1', 'MAGNITUDE': '50.00'},
            {'EVENT_TYPE': 'High Wind', 'STATE_FIPS': '30', 'BEGIN_YEARMONTH': '202101', 'BEGIN_DAY': '13', 'BEGIN_TIME': '0100', 'CZ_TYPE': 'Z', 'CZ_FIPS': '2',
             'CZ_NAME': 'MOUNTAIN ZONE', 'EPISODE_ID': '9', 'EVENT_ID': '2', 'MAGNITUDE': '109.00'}]
        zm = b.load_zone_map(os.path.join(FIX, 'zone-county.dbx'))
        res = b.summarize(b.aggregate(rows, zm))
        w = next(c for c in res if c['fips'] == '30063')['wind']
        self.assertEqual((w['count'], w['maxKt'], w['maxKtEvent']['place']), (1, 109.0, 'Mountain Zone (zone)'))

    def test_size_budget(self):
        self.assertLess(self.size, 80 * 1024)


if __name__ == '__main__':
    unittest.main()
