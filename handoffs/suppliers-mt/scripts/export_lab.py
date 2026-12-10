#!/usr/bin/env python3
"""Write the slim Missoula catalog and the logos into a lab site folder.
Run: python3 -I scripts/export_lab.py SITE_DIR      (SITE_DIR = handoffs/studio-lab/site or a scratch copy)
Reads suppliers.json + logos-web/. Writes SITE_DIR/catalog/suppliers/{missoula.json,index.json,logos/*}."""
import json, os, re, shutil, statistics, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
# The studio calls the job's own distance centre (the house at 2238 42nd St) "home". suppliers.json (this lane's data) still keys it "office":
# the rename is made here, at the export, so every regenerate of the site files keeps it.
SRC_HOME = 'office'
HOME = 'home'
key = lambda c: HOME if c == SRC_HOME else c
site = sys.argv[1]
out = os.path.join(site, 'catalog', 'suppliers')
os.makedirs(os.path.join(out, 'logos'), exist_ok=True)
d = json.load(open(os.path.join(ROOT, 'suppliers.json')))
ROOFTOP = re.compile(r'rooftop|roof load|boom|conveyor|knuckleboom|moffett', re.I)
rec = []
mins = []
for s in d['suppliers']:
    inv = {}
    for k, v in s['inventory'].items():
        items = [(i[:70] + '…') if len(i) > 70 else i for i in (v['confirmed'] or [])[:5]]
        inv[k] = [str(v['status']).lower(), items]
    svc = ' '.join(s['inventory'].get('service', {}).get('confirmed', []) or [])
    pub = s['delivery']['published']
    centres = {key(c): s['distance'][c] for c in (SRC_HOME, 'missoula')}
    for c in centres.values():
        if c['roadMi']:
            mins.append(c['driveMin'] / c['roadMi'])
    logo = s['logo'].split('/', 1)[1] if s['logo'] else None
    if logo:
        shutil.copy(os.path.join(ROOT, 'logos-web', logo), os.path.join(out, 'logos', logo))
    rec.append({
        'id': s['slug'], 'name': s['name'], 'brand': s['brand'], 'type': s['type'], 'cls': s['class'], 'basis': s['basis'],
        'conf': s['classConfidence'], 'note': s['classNote'], 'miss': s['missingForTotal'], 'own': s['ownerOverride'], 'unconf': s.get('unconfirmedOnline', []),
        'logo': ('logos/' + logo) if logo else None, 'dark': s['logoBackground'] == 'dark',
        'addr': s['address'], 'city': s['city'], 'st': s['state'], 'zip': s['zip'], 'lat': s['lat'], 'lon': s['lon'],
        'place': s['place'], 'cdp': s['cdp'], 'inCity': s['inCityLimits'],
        'd': {c: [v['straightMi'], v['roadMi'], v['driveMin']] for c, v in centres.items()},
        'open': s['openConfidence'], 'sells': f"{s['class']}, {s['basis']}", 'checked': s['checkedOn'],
        'phone': s['phone'], 'web': s['website'], 'hours': s['hours'],
        'dm': s['delivery']['model'], 'dp': pub, 'rt': bool(ROOFTOP.search(svc)), 'inv': inv})
cent = [dict(c, id=HOME, kind=HOME, name='Home') if c['id'] == SRC_HOME else c for c in d['centres'] if c['id'] in (SRC_HOME, 'missoula')]
doc = {'region': 'missoula', 'generated': d['generated'], 'defaultCentre': HOME, 'centres': cent,
       'roadToStraight': d['roadToStraight']['median'], 'minPerMi': round(statistics.median(mins), 2),
       'note': d['note'], 'suppliers': rec}
json.dump(doc, open(os.path.join(out, 'missoula.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
json.dump({'default': 'missoula', 'regions': [
    {'id': 'missoula', 'name': 'Missoula, MT', 'file': 'missoula.json', 'kind': 'suppliers'},
    {'id': 'products', 'name': 'Products and prices (Home Depot Missoula, Helena, Kalispell)', 'file': 'missoula-products.json', 'kind': 'priced catalog'},
    {'id': 'prices', 'name': 'Supplier shelf prices', 'file': 'missoula-prices.json', 'kind': 'price panels'}]},
    open(os.path.join(out, 'index.json'), 'w'), indent=1)
# the stores with no roofing item confirmed (collapsed "Not verified" list in the app)
u = json.load(open(os.path.join(ROOT, 'unverified.json')))
urec = []
for s in u['suppliers']:
    urec.append({'id': s['slug'], 'name': s['name'], 'type': s['type'], 'city': s['city'], 'st': s['state'], 'addr': s['address'],
                 'lat': s['lat'], 'lon': s['lon'], 'place': s['place'], 'cdp': s['cdp'],
                 'd': {key(c): [v['straightMi'], v['roadMi'], v['driveMin']] for c, v in {k: s['distance'][k] for k in (SRC_HOME, 'missoula')}.items()},
                 'phone': s['phone'], 'web': s['website']})
json.dump({'suppliers': urec}, open(os.path.join(out, 'unverified.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
print(len(rec), 'suppliers,', os.path.getsize(os.path.join(out, 'missoula.json')) // 1024, 'KB')
