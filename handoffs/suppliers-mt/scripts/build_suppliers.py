#!/usr/bin/env python3
"""Build handoffs/suppliers-mt/suppliers.json from step 1 + the verified 100-mile records.

Run:  python3 -I scripts/build_suppliers.py          (from handoffs/suppliers-mt)
Inputs : suppliers-step1.json, data/verified_*.json (one array per area), data/overrides.json
Caches : cache/*.json (geocode, TIGERweb places, OSRM). A re-run makes no web requests.
"""
import json, os, re, statistics, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo

ROOT = os.path.join(geo.HERE, '..')
TODAY = '2026-12-08'
CITY_CENTRE = {'id': 'missoula', 'name': 'Missoula city centre', 'kind': 'city-centre', 'lat': 46.8721,
               'lon': -113.9940, 'note': 'Downtown Missoula, Higgins Ave and Broadway'}
OFFICE = {'id': 'office', 'name': 'Office', 'kind': 'office', 'lat': 46.829114, 'lon': -114.033440,
          'note': '2238 42nd St, Missoula, MT 59803 (US Census geocoder)'}
MAX_MI = 100.0
# consolidated city-counties: Census names them for the whole county; people say the town
# the Census centroid of a consolidated city-county sits in the countryside: use downtown instead
CENTRE_FIX = {'butte': (46.0038, -112.5348, 'Uptown Butte (Park St and Main St)'),
              'anaconda': (46.1285, -112.9420, 'Downtown Anaconda (Park Ave and Main St)')}
PLACE_NAMES = {'Anaconda-Deer Lodge County': 'Anaconda', 'Butte-Silver Bow (balance)': 'Butte'}

TYPES = ['roofing distributor', 'metal roofing', 'lumber and building centre', 'big box', 'hardware',
         'farm and ranch', 'reuse store', 'construction supply']
TYPE_MAP = {'lumber & building centre': 'lumber and building centre', 'farm & ranch': 'farm and ranch',
            'other': 'reuse store'}
DELIVERY_MODEL = {'roofing distributor': 'distributor', 'metal roofing': 'distributor', 'big box': 'bigBox',
                  'lumber and building centre': 'lumberYard'}


def load(p):
    with open(os.path.join(ROOT, p)) as f:
        return json.load(f)


def norm_type(t):
    t = TYPE_MAP.get(t, t)
    return t if t in TYPES else 'hardware'


def tier_of(type_, sells):
    if type_ in ('roofing distributor', 'metal roofing') and sells is True:
        return 'primary'
    if type_ in ('lumber and building centre', 'big box') or type_ in ('roofing distributor', 'metal roofing'):
        return 'secondary'
    return 'convenience'


def grade(c):
    return {'high': 'high', 'medium': 'medium', 'low': 'low'}.get(str(c).lower(), 'low')


def slugify(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


BRANDS = [('abc supply', 'ABC Supply'), ('western building center', 'Western Building Center'),
          ('home depot', 'The Home Depot'), ("lowe's", "Lowe's"), ("murdoch", "Murdoch's"),
          ('tractor supply', 'Tractor Supply'), ('builders firstsource', 'Builders FirstSource'),
          ('montana ace', 'Montana Ace'), ('macon supply', 'MaCon Supply'), ('mead lumber', 'Mead Lumber'),
          ('northwest drywall', 'Northwest Drywall & Roofing Supply'), ('true value', 'True Value'),
          ('ace hardware', 'Ace Hardware'), ('cow poke', 'Cow Poke Ranch Supply')]


def brand_of(name):
    low = name.lower()
    for k, v in BRANDS:
        if k in low:
            return v
    return re.split(r' [–-] |, | \(', name)[0]


def logo_file(webdir, stem):
    for ext in ('.svg', '.png', '.jpg'):
        if stem and os.path.exists(os.path.join(webdir, stem + ext)):
            return 'logos/' + stem + ext
    return None


def main():
    overrides = load('data/overrides.json')
    cand_type = {c['id']: c['type'] for g in load('data/candidates.json').values() for c in g}
    cand_type['gambles-hardware-plains'] = 'hardware'
    alias = load('data/logo_alias.json')
    web = os.path.join(ROOT, 'logos-web')
    recs = []
    for s in load('suppliers-step1.json')['suppliers']:
        recs.append({
            'slug': s['slug'], 'name': s['name'], 'type': s['type'], 'address': s['address'], 'city': s['city'],
            'state': 'MT', 'zip': None, 'phone': s.get('phone'), 'website': s.get('website'), 'hours': None,
            'lat': s['lat'], 'lon': s['lon'], 'geoSource': 'US Census geocoder (address-range interpolation), step 1',
            'openConfidence': grade(s['confidence']), 'openEvidence': [{'url': s['openStatusEvidence'], 'note': 'step 1'}],
            'sellsRoofing': s.get('sellsRoofing'), 'sellsRoofingEvidence': None,
            'logoStem': os.path.splitext(os.path.basename(s.get('logoFile') or ''))[0] or None,
            'logoSourceUrl': s.get('logoSourceUrl'), 'notes': s['notes'], 'foundIn': 'step 1'})
    for fn in sorted(os.listdir(os.path.join(ROOT, 'data'))):
        if not fn.startswith('verified_'):
            continue
        for r in load('data/' + fn):
            if r.get('exclude'):
                continue
            stem = os.path.splitext(r.get('logoFile') or r.get('logoReuse') or '')[0] or None
            stem = alias.get(stem, stem)
            if stem == 'ace-hardware-ico':
                stem = 'ace-hardware'
            recs.append({
                'slug': r['id'], 'name': r['name'].replace(' - ', ' – '), 'type': cand_type.get(r['id'], r.get('type', 'hardware')), 'address': r['address'],
                'city': r['city'], 'state': r.get('state') or 'MT', 'zip': r.get('zip'), 'phone': r.get('phone'),
                'website': r.get('website'), 'hours': r.get('hours'), 'lat': None, 'lon': None,
                'openConfidence': grade(r.get('openConfidence')), 'openEvidence': r.get('openEvidence') or [],
                'sellsRoofing': r.get('sellsRoofing'), 'sellsRoofingEvidence': r.get('sellsRoofingEvidence'),
                'logoStem': stem, 'logoSourceUrl': r.get('logoSourceUrl'), 'notes': r.get('notes') or '',
                'foundIn': 'step 2 (100-mile search)'})
    seen = set()
    for r in recs:
        if r['slug'] in seen:
            raise SystemExit('duplicate slug ' + r['slug'])
        seen.add(r['slug'])

    # type / tier / overrides
    for r in recs:
        o = overrides.get('byId', {}).get(r['slug'], {})
        r.update({k: v for k, v in o.items() if k not in ('delivery',)})
        r['type'] = norm_type(r['type'])
        r['brand'] = brand_of(r['name'])

    # geocode + places
    missing = []
    for r in recs:
        if r['lat'] is None:
            g = geo.geocode(r['address'], r['city'], r['state'], r['zip'] or '')
            if not g:
                missing.append(r['slug'])
                continue
            r['lat'], r['lon'], r['geoSource'] = g['lat'], g['lon'], g['source'] + ' (matched: ' + str(g['matched']) + ')'
        r['straightFromCityCentre'] = geo.haversine_mi(CITY_CENTRE['lat'], CITY_CENTRE['lon'], r['lat'], r['lon'])
        r['straightFromOffice'] = geo.haversine_mi(OFFICE['lat'], OFFICE['lon'], r['lat'], r['lon'])
    if missing:
        raise SystemExit('no geocode for: ' + ', '.join(missing) + ' (add lat/lon to data/overrides.json byId)')
    dropped = [r['slug'] + f" ({r['straightFromCityCentre']:.1f} mi)" for r in recs if r['straightFromCityCentre'] > MAX_MI]
    recs = [r for r in recs if r['straightFromCityCentre'] <= MAX_MI]
    for r in recs:
        p = geo.place_of(r['lat'], r['lon'])
        for k in ('incorporated', 'cdp'):
            if p[k] and p[k]['name'] in PLACE_NAMES:
                p[k] = dict(p[k], name=PLACE_NAMES[p[k]['name']], full=p[k]['name'])
        r['placeInfo'] = p

    # centres: office, city centre, then every place with at least one supplier
    towns = {}
    for r in recs:
        inc, cdp = r['placeInfo']['incorporated'], r['placeInfo']['cdp']
        if inc:
            towns.setdefault(inc['geoid'], {'id': slugify(inc['name']), 'name': inc['name'], 'kind': 'city',
                                            'lat': inc['lat'], 'lon': inc['lon'], 'geoid': inc['geoid'],
                                            'note': 'Census place centroid (BAS 2026 boundary)'})
        elif cdp:
            towns.setdefault(cdp['geoid'], {'id': slugify(cdp['name']), 'name': cdp['name'], 'kind': 'cdp',
                                            'lat': cdp['lat'], 'lon': cdp['lon'], 'geoid': cdp['geoid'],
                                            'note': 'Census designated place, unincorporated; centroid'})
    centres = [OFFICE, CITY_CENTRE]
    for t in sorted(towns.values(), key=lambda t: t['name']):
        if t['id'] == 'missoula':
            t = dict(CITY_CENTRE, geoid=t['geoid'], kind='city', name='Missoula')
            centres[1] = dict(centres[1], geoid=t['geoid'])  # city centre also carries the place id
            continue
        if t['id'] in CENTRE_FIX:
            t = dict(t, lat=CENTRE_FIX[t['id']][0], lon=CENTRE_FIX[t['id']][1], note=CENTRE_FIX[t['id']][2])
        centres.append(t)

    # distances
    dsts = [(r['lat'], r['lon']) for r in recs]
    ratios = []
    for c in centres:
        tbl = geo.osrm_table((c['lat'], c['lon']), dsts, c['id'])
        for r, t in zip(recs, tbl):
            straight = geo.haversine_mi(c['lat'], c['lon'], r['lat'], r['lon'])
            d = {'straightMi': round(straight, 1)}
            if t:
                d.update(roadMi=t[0], driveMin=int(t[1]))
                if c['id'] in ('office', 'missoula') and straight > 2:
                    ratios.append(t[0] / straight)
            else:
                d.update(roadMi=None, driveMin=None)
            r.setdefault('distance', {})[c['id']] = d

    out = []
    for r in recs:
        inc = r['placeInfo']['incorporated']
        cdp = r['placeInfo']['cdp']
        sells = r['sellsRoofing']
        tier = tier_of(r['type'], sells)
        o = overrides.get('byId', {}).get(r['slug'], {})
        model = DELIVERY_MODEL.get(r['type'], 'none')
        pub = o.get('delivery')
        for d in overrides.get('deliveryByBrand', []):
            if pub is None and re.search(d['match'], r['name']):
                pub = d['published']
        area = inc['name'] if inc else f"{r['city']} area (outside city limits)"
        base = r['distance']['office']
        out.append({
            'slug': r['slug'], 'name': r['name'], 'brand': r['brand'], 'type': r['type'], 'tier': tier,
            'logo': logo_file(web, r['logoStem']), 'logoBackground': r.get('logoBackground', 'light'),
            'logoSourceUrl': r['logoSourceUrl'],
            'address': r['address'], 'city': r['city'], 'state': r['state'], 'zip': r['zip'],
            'lat': r['lat'], 'lon': r['lon'], 'geoSource': r['geoSource'],
            'timezone': 'America/Los_Angeles' if r['state'] == 'ID' else 'America/Denver',
            'place': inc['name'] if inc else None, 'placeFull': inc.get('full') if inc else None, 'placeGeoid': inc['geoid'] if inc else None,
            'inCityLimits': bool(inc), 'cdp': cdp['name'] if cdp else None, 'area': area,
            'straightMi': base['straightMi'], 'roadMi': base['roadMi'], 'driveMin': base['driveMin'],
            'distanceFrom': 'office', 'distanceSource': 'OSRM public demo server (driving), straight line by haversine',
            'distanceDate': TODAY, 'distance': r['distance'],
            'openConfidence': r['openConfidence'], 'openEvidence': r['openEvidence'],
            'sellsRoofing': sells, 'sellsRoofingEvidence': r['sellsRoofingEvidence'],
            'sellsRoofingConfidence': 'high' if sells is True else ('low' if sells in (False, None) else 'unknown'),
            'checkedOn': TODAY, 'checkedHow': 'public web pages and directories only; no calls or emails',
            'phone': r['phone'], 'website': r['website'], 'hours': r['hours'],
            'contractorAccount': None, 'stocks': None,
            'delivery': {'status': 'not quoted', 'quoted': None, 'model': model, 'published': pub},
            'notes': r['notes'], 'foundIn': r['foundIn']})
    out.sort(key=lambda s: (['primary', 'secondary', 'convenience'].index(s['tier']), s['straightMi']))
    ratios.sort()
    q = lambda p: round(ratios[int(p * (len(ratios) - 1))], 2)
    doc = {
        'region': 'missoula', 'generated': TODAY,
        'note': ('Missoula region suppliers to 100 straight-line miles from downtown Missoula. Facts come from public '
                 'pages only; nobody was called or emailed. Logos are the companies\' trademarks, kept only to identify '
                 'each supplier. Distances: straightMi by haversine; roadMi and driveMin from the OSRM public demo '
                 'server (driving, no traffic). City limits are from US Census BAS 2026 incorporated places (TIGERweb).'),
        'centres': centres, 'defaultCentre': 'office', 'types': TYPES,
        'roadToStraight': {'median': round(statistics.median(ratios), 2), 'p25': q(0.25), 'p75': q(0.75), 'n': len(ratios)},
        'droppedOver100mi': dropped, 'suppliers': out}
    with open(os.path.join(ROOT, 'suppliers-all.json'), 'w') as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
    print(len(out), 'suppliers;', len(centres), 'centres; ratio', doc['roadToStraight'], 'dropped', dropped)


if __name__ == '__main__':
    main()
