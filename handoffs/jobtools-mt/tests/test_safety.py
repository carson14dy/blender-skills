import json, math, os, re, shutil, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import build_safety as b

CACHE = os.path.join(HERE, '..', 'cache')


def norm(s):
    s = re.sub(r'<[^>]+>', ' ', s).replace('’', "'").replace('‘', "'")
    return re.sub(r'\s+', ' ', s)


class Safety(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path, cls.size, cls.doc = b.build(tempfile.mkdtemp())

    def test_valid_json_and_size(self):
        with open(self.path) as f:
            json.load(f)
        self.assertLess(self.size, 40 * 1024)

    def test_fall_rules(self):
        fp = self.doc['fallProtection']
        self.assertEqual(fp['thresholdFt'], 6)
        ids = {r['id'] for r in fp['rules']}
        self.assertEqual(ids, {'b13', 'steep', 'low', 'k'})
        for r in fp['rules']:
            self.assertTrue(r['url'].startswith('https://www.ecfr.gov/'))
            self.assertEqual(r['status'], 'confirmed')
        for s in fp['setups']:
            self.assertEqual(s['valueLabel'], 'Illustrative')
            self.assertEqual(s['note'], "crew's own plan decides")

    def test_setup_bands_cover_all_pitches_once(self):
        ops = {'lt': lambda r, v: r < v, 'lte': lambda r, v: r <= v, 'gte': lambda r, v: r >= v, 'gt': lambda r, v: r > v}

        def pick(r):
            return [s['id'] for s in self.doc['fallProtection']['setups'] if all(ops[k](r, v) for k, v in s['rise'].items())]
        for rise in [0, 2, 3.9, 4, 5, 7, 7.1, 9, 12, 18]:
            self.assertEqual(len(pick(rise)), 1, rise)
        self.assertEqual(pick(3.9), ['low'])
        self.assertEqual(pick(4), ['mid'])
        self.assertEqual(pick(7), ['mid'])
        self.assertEqual(pick(7.1), ['steep'])

    def test_crew_days_illustrative(self):
        c = self.doc['crewDays']
        self.assertEqual(c['valueLabel'], 'Illustrative')
        self.assertEqual(c['note'], 'replace with your own rates')
        self.assertEqual([x['id'] for x in c['bands']], ['le6', '7to9', 'ge10'])
        for band in c['bands']:
            self.assertGreater(band['tearOff'], band['install'] - 1)
        self.assertGreaterEqual(c['extraLayer']['tearOffFactor'], 1)

    def test_weights_have_sources_and_ranges(self):
        for it in self.doc['tearOffWeights']['items']:
            self.assertTrue(it['source']['url'].startswith('http'))
            lo, hi = it['range']
            self.assertLessEqual(lo, it['value'])
            self.assertLessEqual(it['value'], hi)
            self.assertEqual(it['valueLabel'], 'Inferred')

    def test_dumpsters_two_sources_each(self):
        sizes = {d['yards']: d for d in self.doc['dumpsters']['sizes']}
        self.assertEqual(set(sizes), {10, 20, 30, 40})
        for d in sizes.values():
            self.assertGreaterEqual(len({l['source']['url'] for l in d['limits']}), 2)
            self.assertEqual(d['valueLabel'], 'Inferred')

    def test_ventilation_and_pitch_factor(self):
        v = self.doc['ventilation']
        self.assertEqual((v['ratio']['standard'], v['ratio']['reduced']), (150, 300))
        t = {r['rise']: r['factor'] for r in self.doc['pitchFactor']['table']}
        self.assertAlmostEqual(t[12], math.sqrt(2), places=3)
        self.assertEqual(t[0], 1.0)

    def test_shingle_weather_is_40f_from_oc(self):
        w = self.doc['shingleWeather']
        self.assertEqual(w['coldWeatherBelowF'], 40)
        self.assertTrue(all('owenscorning.com' in q['source']['url'] for q in w['quotes']))

    @unittest.skipUnless(os.path.exists(os.path.join(CACHE, 'ecfr_501.xml')), 'cache/ not fetched')
    def test_ecfr_quotes_match_cached_text(self):
        names = {'b13': 'ecfr_501.xml', 'steep': 'ecfr_500.xml', 'low': 'ecfr_500.xml', 'k': 'ecfr_502.xml'}
        for r in self.doc['fallProtection']['rules']:
            with open(os.path.join(CACHE, names[r['id']]), encoding='utf8') as f:
                txt = norm(f.read())
            for part in r['text'].split(' ... '):
                self.assertIn(norm(part).rstrip('. '), txt, r['id'])

    @unittest.skipUnless(shutil.which('pdftotext') and os.path.exists(os.path.join(CACHE, 'oc_10022497.pdf')), 'pdf cache or pdftotext missing')
    def test_oc_quotes_match_pdfs(self):
        for q in self.doc['shingleWeather']['quotes']:
            f = 'oc_10022497.pdf' if q['source']['url'].endswith('10022497') else 'oc_10003280.pdf'
            txt = norm(subprocess.run(['pdftotext', os.path.join(CACHE, f), '-'], capture_output=True, text=True).stdout)
            first = norm(q['text'])[:60]
            self.assertIn(first, txt, q['text'][:40])


if __name__ == '__main__':
    unittest.main()
