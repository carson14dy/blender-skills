"""Add store prices for items a store's category listing lacked, read from the product page (verify.js output).
Usage: python3 -I merge_gap.py <products.json> <gap_out.json> <excluded.json>
Rows whose page shows no product data (404 etc) stay unpriced for that store and are logged under gapProbes in excluded.json."""
import json, sys
pj, gout, ex = sys.argv[1:4]
d = json.load(open(pj)); by = {p['itemId']: p for p in d['products']}
rows = json.load(open(gout)); added, missed = 0, []
for r in rows:
    p = by.get(r['itemId']); s = r.get('second')
    if not p:
        continue
    if not s:
        missed.append(dict(store=r['store'], itemId=r['itemId'], name=r['name'], reason=r.get('error') or 'no product data'))
        continue
    hidden = s.get('mapDetail'); v = None if hidden or s.get('value') is None else s['value']
    note = None if v is not None else ('price hidden on the page' if hidden else 'no online price (%s)' % (s.get('availability') or 'none shown'))
    e = dict(price=v, unit=s.get('uom') or 'each', priceNote=note, availability=s.get('availability'),
             stock=dict(inStock=s.get('inStock'), qty=s.get('qty')), url=r['url'], fetched_at=r['fetched_at'],
             source='product page (not in this store\'s category listing)')
    if v is not None and s.get('original') and s['original'] > v:
        e['was'] = s['original']
    p['prices'][r['store']] = e; added += 1
c = d['counts']
c['perStore'] = {sid: sum(1 for p in d['products'] if sid in p['prices']) for sid in c['perStore']}
c['pricedPerStore'] = {sid: sum(1 for p in d['products'] if p['prices'].get(sid, {}).get('price') is not None) for sid in c['perStore']}
c['gapRowsAdded'] = added
pt = {}
for p in d['products']:
    for sid, e in p['prices'].items():
        t = pt.setdefault(p['type'], {s: dict(listed=0, priced=0) for s in c['perStore']})
        t[sid]['listed'] += 1; t[sid]['priced'] += e['price'] is not None
d['perType'] = pt
json.dump(d, open(pj, 'w'), separators=(',', ':'))
x = json.load(open(ex)); x['gapProbes'] = dict(attempted=len(rows), added=added, missed=missed); json.dump(x, open(ex, 'w'), indent=0)
print('added', added, 'missed', len(missed))
