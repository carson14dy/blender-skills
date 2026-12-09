#!/usr/bin/env python3
"""Step 2. Storm history by county -> catalog/jobtools/storm-history.json

NOAA NCEI Storm Events Database bulk CSV (public domain), last 15 full years, county-based (CZ_TYPE C) and
zone-based (CZ_TYPE Z) events; zones are mapped to counties with the NWS zone-county correlation file.

  python3 -I scripts/build_storm_history.py --fetch      # download raw files into the git-ignored cache/ (needs network)
  python3 -I scripts/build_storm_history.py [SITE_DIR]   # build from cache/ (offline)

Stores no narratives, no damage dollars and no person names: only date, size, kind and a place name.
"""
import csv
import glob
import gzip
import io
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jt_common import ROOT, UA, write_json, out_dir  # noqa: E402

BASE = 'https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/'
ZONE_URL = 'https://www.weather.gov/source/gis/Shapefiles/County/bp16ap26.dbx'
CACHE = os.path.join(ROOT, 'cache')
NCEI = os.path.join(CACHE, 'ncei')
FETCHED_AT = os.environ.get('JT_TODAY', '2026-12-09')
Y0, Y1 = 2011, 2025          # the last 15 full years as of the 2026-12 build

COUNTIES = [  # fips, name, state
    ('30063', 'Missoula', 'MT'), ('30081', 'Ravalli', 'MT'), ('30047', 'Lake', 'MT'), ('30029', 'Flathead', 'MT'),
    ('30049', 'Lewis and Clark', 'MT'), ('30031', 'Gallatin', 'MT'), ('30061', 'Mineral', 'MT'),
    ('30039', 'Granite', 'MT'), ('30089', 'Sanders', 'MT'), ('46099', 'Minnehaha', 'SD')]
STATE_ABBR = {'30': 'MT', '46': 'SD'}
KIND = {'Hail': 'hail', 'Thunderstorm Wind': 'wind', 'High Wind': 'wind',
        'Winter Storm': 'winter', 'Heavy Snow': 'winter'}
WIND_TAG = {'Thunderstorm Wind': 'TSTM', 'High Wind': 'HIGH'}
RECENT = 10


def fetch():
    os.makedirs(NCEI, exist_ok=True)

    def get(url, dest):
        req = urllib.request.Request(url, headers={'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=300) as r, open(dest, 'wb') as f:
            f.write(r.read())
    idx = urllib.request.urlopen(urllib.request.Request(BASE, headers={'User-Agent': UA}), timeout=60).read().decode('utf8', 'ignore')
    best = {}
    for y, c in re.findall(r'StormEvents_details-ftp_v1\.0_d(\d{4})_c(\d{8})\.csv\.gz', idx):
        best[y] = max(best.get(y, ''), c)
    for y in range(Y0, Y1 + 1):
        name = f'StormEvents_details-ftp_v1.0_d{y}_c{best[str(y)]}.csv.gz'
        if not os.path.exists(os.path.join(NCEI, name)):
            get(BASE + name, os.path.join(NCEI, name))
            print('got', name)
    get(ZONE_URL, os.path.join(CACHE, 'zone-county.dbx'))
    print('got zone-county correlation')


def load_zone_map(path):
    """NWS correlation file rows: STATE|ZONE|CWA|NAME|STATE_ZONE|COUNTY|FIPS|... -> {(st, int zone): [county fips]}"""
    zm = {}
    with open(path, encoding='latin-1') as f:
        for line in f:
            p = line.rstrip('\n').split('|')
            if len(p) < 7 or not p[1].isdigit():
                continue
            zm.setdefault((p[0], int(p[1])), []).append(p[6])
    return zm


def open_text(path):
    if path.endswith('.gz'):
        return io.TextIOWrapper(gzip.open(path), encoding='utf8', errors='replace', newline='')
    return open(path, encoding='utf8', errors='replace', newline='')


def iter_events(paths):
    for p in paths:
        with open_text(p) as f:
            for r in csv.DictReader(f):
                yield r


def num(s):
    """Magnitude text -> float, or None. Zero or blank is unknown, never a measurement."""
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def clean_place(r, via_zone):
    loc = (r.get('BEGIN_LOCATION') or '').strip().title()
    if via_zone or not loc:
        return (r.get('CZ_NAME') or '').strip().title() + (' (zone)' if via_zone else '')
    return loc


def aggregate(events, zone_map, y0=Y0, y1=Y1, counties=COUNTIES):
    names = {c[0]: c for c in counties}
    out = {c[0]: {'hail': [], 'wind': [], 'winter': [], 'seen': {}} for c in counties}
    for r in events:
        kind = KIND.get(r.get('EVENT_TYPE'))
        if not kind:
            continue
        sf = r.get('STATE_FIPS', '')
        if sf not in STATE_ABBR:
            continue
        ym = r.get('BEGIN_YEARMONTH', '')
        if not ym[:4].isdigit() or not (y0 <= int(ym[:4]) <= y1):
            continue
        try:
            cz = int(r['CZ_FIPS'])
        except (KeyError, ValueError):
            continue
        t = r.get('CZ_TYPE')
        if t == 'C':
            fips_list, via_zone = [f'{int(sf):02d}{cz:03d}'], False
        elif t == 'Z':
            fips_list, via_zone = zone_map.get((STATE_ABBR[sf], cz), []), True
        else:
            continue
        for fips in fips_list:
            if fips not in names:
                continue
            mag = num(r.get('MAGNITUDE'))
            day = int(r.get('BEGIN_DAY') or 0)
            # a zone event is one row per zone: count a storm once per county per day per type
            key = (('Z', r.get('EPISODE_ID'), r.get('EVENT_TYPE'), ym, day) if via_zone else ('C', r.get('EVENT_ID')), fips)
            if key in out[fips]['seen']:
                old = out[fips]['seen'][key]
                if mag is not None and (old['mag'] is None or mag > old['mag']):
                    old['mag'] = mag
                    old['place'] = clean_place(r, via_zone)   # the place that holds the strongest figure
                continue
            rec = {'d': f'{ym[:4]}-{ym[4:6]}-{day:02d}', 't': r.get('BEGIN_TIME', '').zfill(4), 'mag': mag,
                   'type': r['EVENT_TYPE'], 'place': clean_place(r, via_zone), 'zone': via_zone, 'y': int(ym[:4])}
            out[fips]['seen'][key] = rec
            out[fips][kind].append(rec)
    return out


def summarize(agg, y0=Y0, y1=Y1, counties=COUNTIES):
    res = []
    for fips, name, st in counties:
        a = agg[fips]
        by = {str(y): {'hail': 0, 'wind': 0, 'winter': 0} for y in range(y0, y1 + 1)}
        doc = {'fips': fips, 'name': name, 'state': st}
        for kind in ('hail', 'wind', 'winter'):
            ev = sorted(a[kind], key=lambda e: (e['d'], e['t']), reverse=True)
            for e in ev:
                by[str(e['y'])][kind] += 1
            mags = [e['mag'] for e in ev if e['mag'] is not None]
            block = {'count': len(ev), 'fromZones': sum(1 for e in ev if e['zone'])}
            if kind == 'hail':
                block['maxIn'] = max(mags) if mags else None
                block['recent'] = [{'d': e['d'], 'sizeIn': e['mag'], 'place': e['place']} for e in ev[:RECENT]]
            elif kind == 'wind':
                block['maxKt'] = max(mags) if mags else None
                top = max((e for e in ev if e['mag'] is not None), key=lambda e: e['mag'], default=None)
                block['maxKtEvent'] = {'d': top['d'], 'place': top['place'], 'zone': top['zone']} if top else None
                named = max((e for e in ev if e['mag'] is not None and not e['zone']), key=lambda e: e['mag'], default=None)
                # the strongest gust reported at a named place (not a forecast-zone event, which can be a mountain gauge)
                block['maxKtPlace'] = named['mag'] if named else None
                block['maxKtPlaceEvent'] = {'d': named['d'], 'place': named['place']} if named else None
                block['recent'] = [{'d': e['d'], 'kt': e['mag'], 'type': WIND_TAG[e['type']], 'place': e['place']} for e in ev[:RECENT]]
            else:
                block['recent'] = [{'d': e['d'], 'type': e['type'], 'place': e['place']} for e in ev[:RECENT]]
            doc[kind] = block
        doc['byYear'] = by
        res.append(doc)
    return res


NOTES = [
    'Counts are events in the NOAA database, not damage; reporting effort varies by year and county.',
    'Zone-based events (mostly winter storm, heavy snow and high wind) are placed in a county through the current NWS zone-county '
    'correlation file; one zone event counts once per storm, day and type in every county the zone touches, so those counts run high. '
    '"fromZones" says how many of a count came that way.',
    'Zone-based high-wind gusts can come from a mountain-top gauge, so a county maxKt may overstate wind at the houses.',
    'maxKt is the strongest gust of any event; maxKtEvent says which (zone true = a forecast-zone event). maxKtPlace is the strongest at a named place, '
    'with maxKtPlaceEvent; use it for valley wind.',
    'maxIn and maxKt are null when no event had a recorded size or speed (unknown is not zero).',
    'Hail size is in inches; gusts are in knots (1 kt = 1.15 mph). Place names are the database\'s nearest place or the zone name.',
]


def build(site=None, cache=None, fetched_at=FETCHED_AT, zone_path=None):
    cache = cache or NCEI
    paths = sorted(glob.glob(os.path.join(cache, 'StormEvents_details-ftp_v1.0_d*.csv.gz')) +
                   glob.glob(os.path.join(cache, 'StormEvents_details-ftp_v1.0_d*.csv')))
    zm = load_zone_map(zone_path or os.path.join(CACHE, 'zone-county.dbx'))
    agg = aggregate(iter_events(paths), zm)
    doc = {'version': 1,
           'source': {'name': 'NOAA NCEI Storm Events Database (bulk CSV, public domain)', 'url': 'https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/',
                      'fetched_at': fetched_at},
           'zoneSource': {'name': 'NWS zone-county correlation file', 'url': ZONE_URL, 'fetched_at': fetched_at},
           'valueLabel': 'Measured', 'years': [Y0, Y1], 'files': [os.path.basename(p) for p in paths],
           'counties': summarize(agg), 'notes': NOTES,
           'credits': [{'name': 'NOAA National Centers for Environmental Information, Storm Events Database', 'url': 'https://www.ncdc.noaa.gov/stormevents/',
                        'use': 'hail, wind and winter-storm events'},
                       {'name': 'NOAA National Weather Service, zone-county correlation', 'url': 'https://www.weather.gov/gis/ZoneCounty',
                        'use': 'map forecast zones to counties'}]}
    path = os.path.join(out_dir(site), 'storm-history.json')
    return path, write_json(path, doc), doc


if __name__ == '__main__':
    if '--fetch' in sys.argv:
        fetch()
    else:
        site = next((a for a in sys.argv[1:] if not a.startswith('-')), None)
        p, size, doc = build(site)
        print(p, size // 1024, 'KB')
        for c in doc['counties']:
            print(c['name'], c['state'], 'hail', c['hail']['count'], c['hail']['maxIn'], 'wind', c['wind']['count'], c['wind']['maxKt'], 'winter', c['winter']['count'])
