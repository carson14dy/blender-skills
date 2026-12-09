import json, os, sys, tempfile, unittest
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import build_weather_rules as bw
import nws_forecast as nws
from jt_common import UA

FIX = os.path.join(HERE, 'fixtures')


def per(**k):
    p = {'startTime': '2026-12-10T12:00:00-07:00', 'isDaytime': True, 'temperature': 50, 'temperatureUnit': 'F',
         'probabilityOfPrecipitation': {'value': 0}, 'dewpoint': {'value': 0}, 'windSpeed': '5 mph', 'shortForecast': 'Mostly Sunny'}
    p.update(k)
    return p


class Weather(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.path, cls.size, cls.doc = bw.build(cls.tmp)
        cls.rules = nws.load_rules(cls.path)

    def score(self, **k):
        return nws.score_hour(per(**k), self.rules)

    def test_rules_file(self):
        self.assertLess(self.size, 10 * 1024)
        r = self.rules
        self.assertEqual(r['seal-temp']['threshold'], 40)
        self.assertEqual(r['seal-temp']['status'], 'confirmed')
        self.assertIn('owenscorning.com', r['seal-temp']['source']['url'])
        for rid in ('temp-min', 'wind-marginal', 'wind-nogo', 'rain-marginal', 'rain-nogo'):
            self.assertEqual(r[rid]['valueLabel'], 'Illustrative')

    def test_parse_wind(self):
        self.assertEqual(nws.parse_mph('2 mph'), 2)
        self.assertEqual(nws.parse_mph('5 to 10 mph'), 10)
        self.assertIsNone(nws.parse_mph(None))
        self.assertIsNone(nws.parse_mph('calm'))      # unknown, not 0

    def test_workable(self):
        self.assertEqual(self.score(), ('workable', []))

    def test_dark_hours_are_not_work_hours(self):
        self.assertEqual(self.score(isDaytime=False)[0], 'dark')

    def test_cold_and_too_cold(self):
        self.assertEqual(self.score(temperature=38, dewpoint={'value': -10}), ('marginal', ['cold-seal']))
        self.assertEqual(self.score(temperature=15, dewpoint={'value': -20})[0], 'no-go')

    def test_wind_uses_gust(self):
        self.assertEqual(self.score(windSpeed='8 mph', windGust='18 mph')[0], 'marginal')
        self.assertEqual(self.score(windSpeed='8 mph', windGust='30 mph')[0], 'no-go')

    def test_rain_thresholds_and_words(self):
        self.assertEqual(self.score(probabilityOfPrecipitation={'value': 35})[0], 'marginal')
        self.assertEqual(self.score(probabilityOfPrecipitation={'value': 60})[0], 'no-go')
        self.assertEqual(self.score(shortForecast='Light Snow')[0], 'no-go')

    def test_unknown_is_never_zero(self):
        s, why = self.score(probabilityOfPrecipitation={'value': None})
        self.assertEqual((s, why), ('marginal', ['precip-unknown']))
        self.assertEqual(self.score(windSpeed='variable')[1], ['wind-unknown'])

    def test_frost(self):
        s, why = self.score(temperature=33, dewpoint={'value': 0.5})   # 33 F with dew point 33 F
        self.assertEqual(s, 'no-go')
        self.assertIn('frost', why)
        self.assertEqual(self.score(temperature=33, dewpoint={'value': None})[0], 'marginal')

    def test_celsius_input(self):
        self.assertEqual(self.score(temperature=10, temperatureUnit='C')[0], 'workable')     # 50 F
        self.assertEqual(self.score(temperature=2, temperatureUnit='C', dewpoint={'value': -15})[0], 'marginal')  # 35.6 F

    def test_fixture_end_to_end_offline(self):
        out = os.path.join(self.tmp, 'forecast.json')
        nws.main(['--points', os.path.join(FIX, 'nws_points.json'), '--hourly', os.path.join(FIX, 'nws_hourly.json'),
                  '--rules', self.path, '--out', out])
        with open(out) as f:
            d = json.load(f)
        self.assertEqual(d['grid']['office'], 'MSO')
        self.assertTrue(d['days'])
        self.assertTrue(all(h['score'] in ('workable', 'marginal', 'no-go') for h in d['hours']))
        self.assertLess(os.path.getsize(out), 30 * 1024)
        self.assertEqual(sum(x['workable'] + x['marginal'] + x['noGo'] for x in d['days']), len(d['hours']))

    def test_generic_user_agent(self):
        self.assertNotIn('@', UA)
        self.assertIn('public repo', UA)


if __name__ == '__main__':
    unittest.main()
