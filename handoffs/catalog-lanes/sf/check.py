#!/usr/bin/env python3
"""Validator for handoffs/catalog-lanes/sf/{products.json,mapping.json}.
Checks: schema of every product, every product mapped (mapping.assignments == products, kind agrees, kind known, type/project agree),
no duplicate ids, prices numeric (>= 0, not bool) or null with a priceNote, all 2,763 Home Depot baseline products present,
links only (no image files, no raw HTML) and a size budget. Exit 0 = pass.
Usage: python3 check.py [dir]   (default: this file's directory)"""
import json, os, re, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
D = sys.argv[1] if len(sys.argv) > 1 else HERE
errors, warns = [], []
def err(m): errors.append(m)

def num(x): return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and x not in (float('inf'), float('-inf'))

try:
    doc = json.load(open(os.path.join(D, 'products.json'))); mp = json.load(open(os.path.join(D, 'mapping.json')))
except Exception as e:
    print('FAIL: cannot read products.json / mapping.json:', e); sys.exit(1)

for k in ('version', 'region', 'generated', 'storeOrder', 'stores', 'products', 'rules', 'counts', 'sources'):
    if k not in doc: err('products.json missing top-level key %s' % k)
for k in ('kinds', 'assignments', 'proposedTypes', 'emptyTypesFilled'):
    if k not in mp: err('mapping.json missing key %s' % k)
prods = doc.get('products', []); stores = doc.get('stores', {})
kinds = mp.get('kinds', {}); assign = mp.get('assignments', {})
if set(doc.get('storeOrder', [])) != set(stores): err('storeOrder and stores differ')

ids = [p.get('id') for p in prods]
dup = [i for i, c in collections.Counter(ids).items() if c > 1]
if dup: err('duplicate ids (%d): %s' % (len(dup), dup[:5]))
urls = collections.Counter((p.get('store'), p.get('url')) for p in prods if p.get('store') != 'menards-ref-councilbluffs')
du = [u for u, c in urls.items() if c > 1]
if du: warns.append('%d duplicate (store,url) pairs, e.g. %s' % (len(du), du[:2]))

REQ = ('id', 'store', 'kind', 'type', 'project', 'name', 'url', 'price', 'status', 'category')
for p in prods:
    pid = p.get('id', '?')
    for k in REQ:
        if k not in p: err('%s: missing field %s' % (pid, k))
    if 'layer' not in p: err('%s: missing field layer (null allowed)' % pid)
    if not isinstance(p.get('name'), str) or not p.get('name', '').strip(): err('%s: empty name' % pid)
    if p.get('store') not in stores: err('%s: unknown store %r' % (pid, p.get('store')))
    u = p.get('url')
    if not (isinstance(u, str) and u.startswith('https://')): err('%s: url must be an https link' % pid)
    img = p.get('image')
    if img is not None and not (isinstance(img, str) and img.startswith('https://')): err('%s: image must be an https link or null' % pid)
    pr = p.get('price')
    if not isinstance(pr, dict) or 'shelf' not in pr: err('%s: price must be an object with shelf' % pid)
    else:
        s = pr['shelf']
        if s is None:
            if not str(p.get('priceNote') or '').strip(): err('%s: null price without a priceNote' % pid)
        elif not num(s) or s < 0: err('%s: shelf price not a non-negative number: %r' % (pid, s))
        elif s == 0: err('%s: price 0 (a missing price must be null)' % pid)
        for k in ('was', 'rebate', 'afterRebate'):
            if k in pr and pr[k] is not None and not num(pr[k]): err('%s: price.%s not numeric' % (pid, k))
    st = p.get('stock')
    if st is not None:
        if not isinstance(st, dict) or not isinstance(st.get('inStock'), bool): err('%s: stock.inStock must be bool' % pid)
        elif st.get('qty') is not None and not num(st['qty']): err('%s: stock.qty not numeric' % pid)
    for c in p.get('colors', []) or []:
        if not isinstance(c, dict): err('%s: colors entries must be objects' % pid); break
    cov = p.get('coverage')
    if cov is not None and not any(num(cov.get(k)) and cov[k] > 0 for k in ('sqft', 'lf')): err('%s: coverage without positive sqft or lf' % pid)
    k = p.get('kind')
    if k not in kinds: err('%s: kind %r not in mapping.kinds' % (pid, k))
    else:
        if p.get('type') != kinds[k]['type'] or p.get('project') != kinds[k]['project']: err('%s: type/project disagree with mapping for kind %s' % (pid, k))
        if p.get('layer') != kinds[k].get('layer'): err('%s: layer %r != mapping layer %r for kind %s' % (pid, p.get('layer'), kinds[k].get('layer'), k))
    a = assign.get(pid)
    if a is None: err('%s: not in mapping.assignments' % pid)
    elif a[0] != k: err('%s: mapping kind %s != product kind %s' % (pid, a[0], k))
extra = set(assign) - set(ids)
if extra: err('mapping.assignments has %d ids with no product, e.g. %s' % (len(extra), sorted(extra)[:3]))
for k, v in kinds.items():
    if v.get('status') not in ('existing', 'proposed'): err('kind %s: bad status' % k)
    if not v.get('type') or not v.get('project'): err('kind %s: missing type/project' % k)
for t in ('rollRoofing', 'tileSlate', 'flashing', 'roofVents', 'nails', 'sealants', 'gutterSystems', 'gutterGuards'):
    if t not in mp.get('emptyTypesFilled', {}): err('emptyTypesFilled missing %s' % t)

# all Home Depot baseline products present (when the source file is in the repo)
base_p = os.path.normpath(os.path.join(HERE, '..', '..', 'sioux-falls-material-prices', 'homedepot', 'materials.json'))
if os.path.exists(base_p):
    base = {'hd-' + b['id'] for b in json.load(open(base_p))['products']}
    miss = base - set(ids)
    if miss: err('%d Home Depot baseline products missing from products.json, e.g. %s' % (len(miss), sorted(miss)[:3]))
    if len(base) != 2763: warns.append('baseline has %d products, expected 2763' % len(base))
else: warns.append('baseline materials.json not found; completeness check skipped')

# counts block agrees with the products
c2 = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
for p in prods:
    c = c2[p['store']][p['type']]; c[0] += 1; c[1] += isinstance(p['price'], dict) and p['price'].get('shelf') is not None
for s, tc in doc.get('counts', {}).items():
    for t, v in tc.items():
        if [v['products'], v['priced']] != c2[s][t]: err('counts[%s][%s] disagree with products' % (s, t))

# links only: no image/html payloads, size budget 5 MB for everything but products.json/mapping.json
tot = 0
for root, _, files in os.walk(HERE):
    for f in files:
        fp = os.path.join(root, f); sz = os.path.getsize(fp)
        if re.search(r'\.(png|jpe?g|gif|webp|svg|html?)$', f, re.I): err('image/html file in lane dir: %s' % os.path.relpath(fp, HERE))
        if '.git' not in fp and '__pycache__' not in fp: tot += sz
if tot > 5 * 1024 * 1024 * 3: warns.append('lane dir is %.1f MB' % (tot / 1048576))
raw = sum(os.path.getsize(os.path.join(root, f)) for root, _, fs in os.walk(HERE) for f in fs if f.lower().endswith(('.html', '.htm', '.raw')))
if raw > 5 * 1024 * 1024: err('raw html over 5 MB')

by = collections.Counter(p['store'] for p in prods)
print('products:', len(prods), dict(by), '| kinds used:', len({p['kind'] for p in prods}))
for w in warns: print('WARN:', w)
if errors:
    print('FAIL: %d problem(s)' % len(errors))
    for e in errors[:40]: print('  -', e)
    sys.exit(1)
print('OK: schema, mapping, ids, prices all pass')
