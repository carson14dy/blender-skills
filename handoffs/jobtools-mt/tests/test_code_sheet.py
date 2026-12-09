import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import build_code_sheet as b
from jt_common import check_fact


class CodeSheet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path, self.size, self.problems = b.build(self.tmp)
        with open(self.path) as f:
            self.doc = json.load(f)

    def test_no_warnings_and_small(self):
        self.assertEqual(self.problems, [])
        self.assertLess(self.size, 40 * 1024)

    def test_shape(self):
        d = self.doc
        self.assertEqual(d['version'], 1)
        self.assertEqual([a['id'] for a in d['areas']],
                         ['missoula-city', 'missoula-county', 'helena-lewis-clark', 'kalispell-flathead', 'bozeman-gallatin', 'sioux-falls'])
        for a in d['areas']:
            self.assertTrue(a['match']['countyFips'].isdigit())
            for f in a['facts']:
                self.assertEqual(check_fact(f), [])

    def test_owner_entry_is_null_never_zero(self):
        for a in self.doc['areas']:
            for f in a['facts']:
                if f['key'] in ('ground_snow_load', 'design_wind_speed'):
                    self.assertIsNone(f['value'])
                    self.assertEqual(f['status'], 'owner-entry')
                self.assertNotEqual(f['value'], 0)

    def test_confirmed_only_when_read(self):
        conf = {(a['id'], f['key']) for a in self.doc['areas'] for f in a['facts'] if f['status'] == 'confirmed'}
        self.assertIn(('missoula-county', 'permit_office'), conf)
        self.assertNotIn(('missoula-city', 'reroof_permit'), conf)
        for a in self.doc['areas']:
            for f in a['facts']:
                if f['status'] == 'confirmed':
                    self.assertEqual(f['valueLabel'], 'Measured')

    def test_no_street_addresses_or_emails(self):
        txt = json.dumps(self.doc)
        self.assertNotIn('@', txt)
        for bad in ('Ryman', 'Skyway', 'Dakota Avenue', '1st Avenue'):
            self.assertNotIn(bad, txt)

    def test_check_fact_flags_null_without_note(self):
        f = b.fact('x', 'x', None, 'to-confirm', 'Draft', b.src('n', 'https://x'), '2026-01-01', '')
        self.assertTrue(check_fact(f))


if __name__ == '__main__':
    unittest.main()
