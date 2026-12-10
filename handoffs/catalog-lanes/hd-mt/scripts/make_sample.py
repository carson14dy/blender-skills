"""Seeded random sample of (store, product) rows for the second-path re-check.
Usage: python3 -I make_sample.py <products.json> <fraction> <seed> <out.json>
Stratified by type so small types are not missed: at least 1 row per (store, type) and ceil(fraction * rows) overall."""
import json, math, random, sys
src, frac, seed, out = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
prods = json.load(open(src))['products']
rng = random.Random(seed)
rows = {}
for p in prods:
    for sid, e in p['prices'].items():
        rows.setdefault((sid, p['type']), []).append((p, e))
total = sum(len(v) for v in rows.values())
items = []
for (sid, t), v in sorted(rows.items()):
    n = max(1, math.ceil(frac * len(v)))
    for p, e in rng.sample(v, min(n, len(v))):
        items.append(dict(store=sid, itemId=p['itemId'], type=p['type'], kind=p['kind'], name=p['name'], url=e['url'],
                          first=dict(price=e['price'], availability=e['availability'], stock=e['stock'], fetched_at=e['fetched_at'])))
rng.shuffle(items)
json.dump(dict(seed=seed, fraction=frac, rows=total, sampled=len(items), items=items), open(out, 'w'))
print('rows', total, 'sampled', len(items), round(100 * len(items) / total, 2), '%')
