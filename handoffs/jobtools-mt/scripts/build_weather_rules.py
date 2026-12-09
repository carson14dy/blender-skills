#!/usr/bin/env python3
"""Step 4a. Weather-window rules -> catalog/jobtools/weather-rules.json  (no network)

  python3 -I scripts/build_weather_rules.py [SITE_DIR]

scripts/nws_forecast.py scores an hourly forecast against these rules. Thresholds other than the shingle-maker line are
Illustrative: the owner replaces them. A warning never blocks: the screens show the hours as marginal / no-go, nothing more.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jt_common import src, write_json, out_dir  # noqa: E402

TODAY = os.environ.get('JT_TODAY', '2026-12-09')
OC = src('Owens Corning Technical Bulletin: Cold Weather Shingle Installation', 'https://www.owenscorning.com/dms/10022497')
NWS = src('National Weather Service API (forecast/hourly)', 'https://www.weather.gov/documentation/services-web-api')
OWNER = src('Illustrative default: owner replaces', 'https://www.weather.gov/documentation/services-web-api')


def rule(rid, label, op, threshold, unit, effect, label_v, source, note, status='to-confirm'):
    return {'id': rid, 'label': label, 'op': op, 'threshold': threshold, 'unit': unit, 'effect': effect,
            'valueLabel': label_v, 'status': status, 'source': source, 'fetched_at': TODAY, 'note': note}


def build_doc():
    return {
        'version': 1, 'generated_at': TODAY,
        'rules': [
            rule('seal-temp', 'Below this air temperature shingles may not seal; use the cold-weather method', 'lt', 40, 'F', 'marginal', 'Measured', OC,
                 'Owens Corning: at or below 40 F (4 C) air and surface temperature, hand-seal the perimeter and keep end-joint gaps to 1/16 in; '
                 'the sealant needs sun to bond. Read from the maker\'s bulletin; the lowest sealing temperature is not published.', status='confirmed'),
            rule('temp-min', 'Too cold to work shingles at all', 'lt', 20, 'F', 'no-go', 'Illustrative', OWNER,
                 'Shingles crack and the crew tires fast. replace with your own limit'),
            rule('wind-marginal', 'Wind or gusts that make handling shingles and sheets hard', 'gte', 15, 'mph', 'marginal', 'Illustrative', OWNER,
                 'replace with your own limit; uses the larger of the sustained speed and the gust'),
            rule('wind-nogo', 'Wind or gusts too strong to work safely on the roof', 'gte', 25, 'mph', 'no-go', 'Illustrative', OWNER,
                 'replace with your own limit; uses the larger of the sustained speed and the gust'),
            rule('rain-marginal', 'Chance of precipitation: watch it', 'gte', 30, 'percent', 'marginal', 'Illustrative', OWNER,
                 'replace with your own limit; a missing chance is never read as 0 and scores marginal'),
            rule('rain-nogo', 'Chance of precipitation: do not open the roof', 'gte', 50, 'percent', 'no-go', 'Illustrative', OWNER,
                 'replace with your own limit'),
            {'id': 'wet-words', 'label': 'No work on a wet deck: forecast text names precipitation', 'op': 'contains',
             'threshold': ['rain', 'shower', 'drizzle', 'snow', 'sleet', 'freezing', 'ice', 'thunder', 'storm', 'flurries', 'blizzard', 'hail'],
             'unit': None, 'effect': 'no-go', 'valueLabel': 'Illustrative', 'status': 'to-confirm', 'source': OWNER, 'fetched_at': TODAY,
             'note': 'Matched against the NWS short forecast text for the hour.'},
            {'id': 'frost', 'label': 'No work on a frosty deck: air at or below this and within the spread of the dew point', 'op': 'frost',
             'threshold': {'tempMaxF': 34, 'dewSpreadMaxF': 3}, 'unit': 'F', 'effect': 'no-go', 'valueLabel': 'Illustrative', 'status': 'to-confirm',
             'source': OWNER, 'fetched_at': TODAY,
             'note': 'Frost forms when the surface is near or below freezing and close to the dew point. If the dew point is missing the hour scores marginal.'},
            {'id': 'daylight', 'label': 'Only daylight hours count as work hours', 'op': 'isDaytime', 'threshold': True, 'unit': None,
             'effect': 'excluded', 'valueLabel': 'Measured', 'status': 'confirmed', 'source': NWS, 'fetched_at': TODAY,
             'note': 'Uses the isDaytime flag NWS sets on each forecast hour.'},
        ],
        'scoring': {'noGoIfAny': 'rules whose effect is no-go', 'marginalIfAny': 'rules whose effect is marginal',
                    'workable': 'daylight hour with no marginal and no no-go rule fired',
                    'unknown': 'a missing wind, temperature or precipitation value is never read as 0; it adds a marginal reason'},
        'credits': [{'name': 'Owens Corning Roofing, Cold Weather Shingle Installation bulletin', 'url': 'https://www.owenscorning.com/dms/10022497', 'use': '40 F line'},
                    {'name': 'National Weather Service API', 'url': 'https://www.weather.gov/documentation/services-web-api', 'use': 'hourly forecast format'}],
    }


def build(site=None):
    path = os.path.join(out_dir(site), 'weather-rules.json')
    doc = build_doc()
    return path, write_json(path, doc), doc


if __name__ == '__main__':
    p, size, _ = build(sys.argv[1] if len(sys.argv) > 1 else None)
    print(p, size, 'bytes')
