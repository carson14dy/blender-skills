"""Tests for the SF catalog lane. Run: python3 test_pipeline.py  (stdlib only; builds into a temp dir, never into the lane dir)."""
import copy, json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); LANE = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from classify import classify
from taxonomy import KINDS
import build_catalog as B
import refresh_parse as R

def run_check(d):
    p = subprocess.run([sys.executable, os.path.join(LANE, 'check.py'), d], capture_output=True, text=True)
    return p.returncode, p.stdout

class Classifier(unittest.TestCase):
    def test_examples(self):
        c = lambda n, cat, sub='': classify(n, cat, sub)[0]
        self.assertEqual(c('Timberline HDZ Charcoal Laminated Shingles (33.33 sq. ft. per Bundle)', 'Roof Shingles'), 'architectural')
        self.assertEqual(c('Seal-A-Ridge Slate Hip and Ridge Cap Roofing Shingles (25 lin. ft. per Bundle)', 'Roof Shingles'), 'shingleCap')
        self.assertEqual(c('Royal Sovereign 3-Tab Roofing Shingles', 'Roof Shingles'), 'threeTab')
        self.assertEqual(c('5 in. x 8 in. Galvanized Steel Step Flashing (25-Pack)', 'Roof Flashing', 'Roof Flashing > Step Flashing'), 'stepFlashing')
        self.assertEqual(c('2 in. 26-Gauge Pivot Pipe Boot Flashing', 'Roof Flashing', 'Roof Flashing > Vent Pipe Flashing'), 'pipeFlashing')
        self.assertEqual(c('14 in. x 10 ft. Aluminum Roll Valley Flashing', 'Roof Flashing', 'Roof Flashing > Roll Flashing'), 'valley')
        self.assertEqual(c('5 in. x 10 ft. Brown Aluminum K-Style Gutter', 'Gutter Systems', 'Gutters'), 'gutter')
        self.assertEqual(c('3 in. x 4 in. x 10 ft. Aluminum Downspout', 'Gutter Systems', 'Downspouts'), 'downspout')
        self.assertEqual(c('5 in. Small Hole Gutter Cover (25-Pack)', 'Gutter Systems', 'Gutter Guards & Strainers'), 'gutterGuard')
        self.assertEqual(c('2.2 ft. x 8 ft. Corrugated Polycarbonate Roof Panel in Clear', 'Roof Panels & Metal Roofing', 'Roof Panels > Plastic Roof Panels'), 'plasticPanel')
        self.assertEqual(c('Tri-Ply APP Granular Cap Sheet 3 ft. x 32.25 ft.', 'Roll Roofing', 'Roll Roofing'), 'rollMineral')
        self.assertEqual(c('12 in. Galvanized Externally Braced Whirlybird Wind Turbine', 'Roof Vents', 'Roof Vents > Roof Turbines'), 'turbineVent')
        self.assertEqual(c('20 in. x 30 ft. Floor Cleaning Mop', 'Roofing Tools', 'Roofing Tools'), 'nonRoofItem')
        self.assertEqual(c('Skylight', 'Skylights', 'Skylights > Fixed Skylights'), 'fixedSkylight')
    def test_every_rule_kind_exists(self):
        base = json.load(open(os.path.join(B.SRC, 'homedepot', 'materials.json')))['products']
        for p in base:
            self.assertIn(classify(p['name'], p['category'], p['subcategory'])[0], KINDS)
    def test_every_hd_product_maps(self):
        base = json.load(open(os.path.join(B.SRC, 'homedepot', 'materials.json')))['products']
        self.assertEqual(len(base), 2763)
        self.assertEqual(len({p['id'] for p in base}), 2763)

class Parsing(unittest.TestCase):
    def test_store_info_and_price(self):
        raw = {'name': 'Roof Shingles', 'total': 1, 'items': [{'itemId': '1', 'identifiers': {'productLabel': 'X', 'brandName': 'B', 'canonicalUrl': '/p/x/1'},
            'pricing': {'value': 10.5, 'unitOfMeasure': 'bundle', 'original': 12.0},
            'fulfillment': {'fulfillmentOptions': [{'type': 'pickup', 'services': [{'type': 'bopis', 'locations': [{'locationId': '4301', 'inventory': {'quantity': 7, 'isInStock': True}}, {'locationId': '9999', 'inventory': {'quantity': 1, 'isInStock': True}}]}]}]}}]}
        with tempfile.TemporaryDirectory() as d:
            json.dump(raw, open(os.path.join(d, 'Roof_Shingles.json'), 'w'))
            items, cats, _ = R.parse(d)
        self.assertEqual(items['1']['price'], 10.5); self.assertEqual(items['1']['was'], 12.0)
        self.assertEqual((items['1']['inStock'], items['1']['qty']), (True, 7))
        self.assertEqual(cats['Roof Shingles']['captured'], 1)

class Stats(unittest.TestCase):
    def test_price_changes(self):
        base = [dict(id='1', name='a', category='Roof Shingles', price=10.0, price_per='each'), dict(id='2', name='b', category='Roof Shingles', price=None, price_per='each'),
                dict(id='3', name='c', category='Roof Shingles', price=5.0, price_per='each'), dict(id='4', name='d', category='Roof Shingles', price=8.0, price_per='each')]
        rf = {'1': dict(price=11.0, per='each'), '2': dict(price=3.0, per='each'), '3': dict(price=None, per='each'), '9': dict(price=1.0, per='each')}
        ch = B.price_changes(base, rf, '2026-12-10')
        self.assertEqual((ch['up'], ch['newlyPriced'], ch['lostPrice'], ch['inBoth']), (1, 1, 1, 3))
        self.assertEqual(ch['notSeenInRefresh'], ['4']); self.assertEqual(ch['newSinceBaseline'], ['9'])
    def test_recheck_match_rate(self):
        sample = [dict(id=str(i), category='X', baseline_price=1.0) for i in range(4)]
        rf = {'0': dict(price=5.0), '1': dict(price=None), '2': dict(price=7.0), '3': dict(price=2.0)}
        pdp = dict(stopped=None, results=[dict(id='0', price=5.0), dict(id='1', price=None), dict(id='2', price=7.5), dict(id='3', noData=True)])
        rc = B.recheck(pdp, sample, rf, 'x')
        self.assertEqual((rc['counts']['match'], rc['counts']['mismatch']), (2, 1)); self.assertAlmostEqual(rc['matchRate'], 2 / 3, places=3)
        self.assertEqual(rc['counts']['no data from product page'], 1)

class Validator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.d = cls.tmp.name
        subprocess.run([sys.executable, os.path.join(HERE, 'build_catalog.py'), '--out', cls.d], check=True, capture_output=True)
        cls.prod = json.load(open(os.path.join(cls.d, 'products.json'))); cls.mp = json.load(open(os.path.join(cls.d, 'mapping.json')))
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def mutate(self, fn):
        with tempfile.TemporaryDirectory() as d:
            prod, mp = copy.deepcopy(self.prod), copy.deepcopy(self.mp); fn(prod, mp)
            json.dump(prod, open(os.path.join(d, 'products.json'), 'w')); json.dump(mp, open(os.path.join(d, 'mapping.json'), 'w'))
            return run_check(d)
    def test_clean_build_passes(self): self.assertEqual(run_check(self.d)[0], 0)
    def test_duplicate_id_fails(self):
        def f(p, m): p['products'].append(copy.deepcopy(p['products'][0]))
        rc, out = self.mutate(f); self.assertEqual(rc, 1); self.assertIn('duplicate ids', out)
    def test_zero_price_fails(self):
        def f(p, m): p['products'][0]['price']['shelf'] = 0
        self.assertEqual(self.mutate(f)[0], 1)
    def test_null_price_without_note_fails(self):
        def f(p, m): x = p['products'][0]; x['price']['shelf'] = None; x.pop('priceNote', None)
        rc, out = self.mutate(f); self.assertEqual(rc, 1); self.assertIn('without a priceNote', out)
    def test_string_price_fails(self):
        def f(p, m): p['products'][0]['price']['shelf'] = '12.50'
        self.assertEqual(self.mutate(f)[0], 1)
    def test_unmapped_product_fails(self):
        def f(p, m): del m['assignments'][p['products'][5]['id']]
        rc, out = self.mutate(f); self.assertEqual(rc, 1); self.assertIn('not in mapping.assignments', out)
    def test_wrong_kind_fails(self):
        def f(p, m): p['products'][3]['kind'] = 'no-such-kind'
        self.assertEqual(self.mutate(f)[0], 1)
    def test_missing_baseline_product_fails(self):
        def f(p, m):
            pid = p['products'][10]['id']; p['products'].pop(10); m['assignments'].pop(pid)
        self.assertEqual(self.mutate(f)[0], 1)
    def test_all_baseline_present_and_mapped(self):
        hd = [x for x in self.prod['products'] if x['store'] == 'homedepot-4301']
        self.assertEqual(len(hd), 2763); self.assertTrue(all(x['id'] in self.mp['assignments'] for x in hd))
    def test_menards_ref_never_labelled_3064(self):
        for x in self.prod['products']:
            if x['id'].startswith('mnref-'): self.assertEqual(x['store'], 'menards-ref-councilbluffs')

if __name__ == '__main__':
    unittest.main(verbosity=1)
