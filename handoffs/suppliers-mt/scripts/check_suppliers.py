#!/usr/bin/env python3
"""Schema check + summary for suppliers.json.  Run: python3 -I scripts/check_suppliers.py (from handoffs/suppliers-mt)"""
import json, os, collections, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
d = json.load(open(os.path.join(ROOT, sys.argv[1] if len(sys.argv) > 1 else 'suppliers.json')))
req = ['slug', 'name', 'brand', 'type', 'address', 'city', 'state', 'lat', 'lon', 'timezone', 'place', 'inCityLimits',
       'straightMi', 'roadMi', 'driveMin', 'distanceSource', 'distanceDate', 'distance', 'openConfidence',
       'sellsRoofing', 'sellsRoofingConfidence', 'checkedOn', 'checkedHow', 'delivery', 'foundIn']
errs, slugs = [], set()
cids = [c['id'] for c in d['centres']]
for s in d['suppliers']:
    for k in req:
        if k not in s:
            errs.append(f"{s.get('slug')}: missing {k}")
    if s['slug'] in slugs:
        errs.append('duplicate ' + s['slug'])
    slugs.add(s['slug'])
    if s['type'] not in d['types']:
        errs.append(f"{s['slug']}: type {s['type']}")
    if 'tier' in s and s['tier'] not in ('primary', 'secondary', 'convenience'):
        errs.append(f"{s['slug']}: tier")
    if 'class' in s and s['class'] not in ('total', 'semi', 'unclear'):
        errs.append(f"{s['slug']}: class")
    if s['inCityLimits'] != bool(s['place']):
        errs.append(f"{s['slug']}: inCityLimits/place mismatch")
    if s['logo'] and not os.path.exists(os.path.join(ROOT, 'logos-web', s['logo'].split('/', 1)[1])):
        errs.append(f"{s['slug']}: logo file missing {s['logo']}")
    if set(s['distance']) != set(cids):
        errs.append(f"{s['slug']}: distance centres")
    if s['straightMi'] > 100:
        errs.append(f"{s['slug']}: straight {s['straightMi']} > 100")
    if s['roadMi'] is None:
        errs.append(f"{s['slug']}: no road distance from office")
print('suppliers', len(d['suppliers']), 'centres', len(d['centres']), 'errors', len(errs))
for e in errs:
    print(' ', e)
by = collections.Counter
print('by tier', dict(by(s.get('tier') for s in d['suppliers'])), 'by class', dict(by(s.get('class') for s in d['suppliers'])))
print('by type', dict(by(s['type'] for s in d['suppliers'])))
print('by area', dict(by(s['area'] for s in d['suppliers'])))
print('logo', sum(1 for s in d['suppliers'] if s['logo']), 'of', len(d['suppliers']))
print('open confidence', dict(by(s['openConfidence'] for s in d['suppliers'])))
sys.exit(1 if errs else 0)
