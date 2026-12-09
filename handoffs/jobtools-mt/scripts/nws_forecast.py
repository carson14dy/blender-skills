#!/usr/bin/env python3
"""Step 4b. NWS hourly forecast -> workable / marginal / no-go hours.

Runs OUTSIDE the artifact (the artifact makes no network calls); a scheduled task may run it and store the small result.

  python3 -I scripts/nws_forecast.py LAT LON [--out forecast.json] [--rules weather-rules.json]
  python3 -I scripts/nws_forecast.py --points points.json --hourly hourly.json [--out ...]    # offline, from saved API answers

Calls api.weather.gov /points/{lat},{lon} then the forecastHourly URL it names. Sends a generic User-Agent, never an email.
The scoring reads the thresholds in catalog/jobtools/weather-rules.json. Warnings never block: the result only labels hours.
"""
import json
import os
import re
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jt_common import UA, DEFAULT_SITE, write_json  # noqa: E402

API = 'https://api.weather.gov'
DEFAULT_RULES = os.path.join(DEFAULT_SITE, 'catalog', 'jobtools', 'weather-rules.json')


def http_json(url, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/geo+json'})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:  # network or 5xx: back off and retry
            last = e
            time.sleep(2 ** i)
    raise RuntimeError(f'NWS request failed for {url}: {last}')


def parse_mph(text):
    """'5 to 10 mph' -> 10 (the upper figure); '2 mph' -> 2; None or unreadable -> None (unknown, never 0)."""
    if text is None:
        return None
    nums = re.findall(r'\d+(?:\.\d+)?', str(text))
    return float(nums[-1]) if nums else None


def load_rules(path=DEFAULT_RULES):
    with open(path, encoding='utf8') as f:
        doc = json.load(f)
    return {r['id']: r for r in doc['rules']}


def f_from_c(c):
    return None if c is None else c * 9 / 5 + 32


def score_hour(p, rules):
    """Return (score, reasons) for one NWS hourly period. score: workable | marginal | no-go | dark"""
    if not p.get('isDaytime'):
        return 'dark', ['dark']
    nogo, marginal = [], []
    temp = p.get('temperature')
    if temp is not None and p.get('temperatureUnit') == 'C':
        temp = f_from_c(temp)
    if temp is None:
        marginal.append('temp-unknown')
    else:
        if temp < rules['temp-min']['threshold']:
            nogo.append('too-cold')
        elif temp < rules['seal-temp']['threshold']:
            marginal.append('cold-seal')
    wind = max([w for w in (parse_mph(p.get('windSpeed')), parse_mph(p.get('windGust'))) if w is not None], default=None)
    if wind is None:
        marginal.append('wind-unknown')
    elif wind >= rules['wind-nogo']['threshold']:
        nogo.append('wind')
    elif wind >= rules['wind-marginal']['threshold']:
        marginal.append('wind')
    pop = (p.get('probabilityOfPrecipitation') or {}).get('value')
    if pop is None:
        marginal.append('precip-unknown')
    elif pop >= rules['rain-nogo']['threshold']:
        nogo.append('rain-chance')
    elif pop >= rules['rain-marginal']['threshold']:
        marginal.append('rain-chance')
    text = (p.get('shortForecast') or '').lower()
    if any(w in text for w in rules['wet-words']['threshold']):
        nogo.append('wet-deck')
    fr = rules['frost']['threshold']
    if temp is not None and temp <= fr['tempMaxF']:
        dew_c = (p.get('dewpoint') or {}).get('value')
        if dew_c is None:
            marginal.append('frost-unknown')
        elif temp - f_from_c(dew_c) <= fr['dewSpreadMaxF']:
            nogo.append('frost')
    if nogo:
        return 'no-go', nogo + marginal
    if marginal:
        return 'marginal', marginal
    return 'workable', []


def score_hours(periods, rules):
    out = []
    for p in periods:
        s, why = score_hour(p, rules)
        out.append({'t': p['startTime'], 'score': s, 'why': why, 'tempF': p.get('temperature'),
                    'windMph': max([w for w in (parse_mph(p.get('windSpeed')), parse_mph(p.get('windGust'))) if w is not None], default=None),
                    'pop': (p.get('probabilityOfPrecipitation') or {}).get('value'), 'text': p.get('shortForecast')})
    return out


def summarize_days(hours):
    """Per local date (from the startTime text): daytime hour counts and the longest run of consecutive workable hours."""
    days = {}
    for h in hours:
        if h['score'] == 'dark':
            continue
        d = days.setdefault(h['t'][:10], {'date': h['t'][:10], 'workable': 0, 'marginal': 0, 'noGo': 0, 'bestRunHours': 0, 'bestRunStart': None, '_run': 0, '_start': None})
        d[{'workable': 'workable', 'marginal': 'marginal', 'no-go': 'noGo'}[h['score']]] += 1
        if h['score'] == 'workable':
            if d['_run'] == 0:
                d['_start'] = h['t']
            d['_run'] += 1
            if d['_run'] > d['bestRunHours']:
                d['bestRunHours'], d['bestRunStart'] = d['_run'], d['_start']
        else:
            d['_run'] = 0
    res = []
    for d in days.values():
        d.pop('_run'), d.pop('_start')
        d['verdict'] = 'workable' if d['workable'] >= 6 and d['noGo'] == 0 else ('marginal' if d['workable'] + d['marginal'] >= 4 else 'no-go')
        res.append(d)
    return sorted(res, key=lambda x: x['date'])


def build_forecast(points, hourly, rules, lat=None, lon=None, fetched_at=None):
    pp, hp = points['properties'], hourly['properties']
    hours = score_hours(hp['periods'], rules)
    return {
        'version': 1, 'fetched_at': fetched_at or time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'generated_at': hp.get('generatedAt'),
        'source': {'name': 'National Weather Service API (forecast/hourly)', 'url': pp.get('forecastHourly', API)},
        'grid': {'office': pp.get('gridId'), 'x': pp.get('gridX'), 'y': pp.get('gridY'), 'timeZone': pp.get('timeZone')},
        'location': {'lat': lat, 'lon': lon},
        'valueLabel': 'Draft', 'note': 'A forecast, not a measurement; thresholds are the owner\'s rules in weather-rules.json.',
        'days': summarize_days(hours),
        'hours': [h for h in hours if h['score'] != 'dark'],
        'credits': [{'name': 'National Weather Service', 'url': 'https://www.weather.gov/', 'use': 'hourly forecast (public domain)'}],
    }


def main(argv):
    a = {'--out': None, '--rules': DEFAULT_RULES, '--points': None, '--hourly': None}
    pos = []
    i = 0
    while i < len(argv):
        if argv[i] in a:
            a[argv[i]] = argv[i + 1]
            i += 2
        else:
            pos.append(argv[i])
            i += 1
    rules = load_rules(a['--rules'])
    if a['--points'] and a['--hourly']:
        with open(a['--points']) as f:
            points = json.load(f)
        with open(a['--hourly']) as f:
            hourly = json.load(f)
        lat = lon = None
    else:
        if len(pos) != 2:
            sys.exit(__doc__)
        lat, lon = float(pos[0]), float(pos[1])
        points = http_json(f'{API}/points/{lat:.4f},{lon:.4f}')
        hourly = http_json(points['properties']['forecastHourly'])
    doc = build_forecast(points, hourly, rules, lat, lon)
    if a['--out']:
        print(a['--out'], write_json(a['--out'], doc), 'bytes')
    else:
        print(json.dumps(doc['days'], indent=1))


if __name__ == '__main__':
    main(sys.argv[1:])
