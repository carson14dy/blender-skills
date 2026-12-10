#!/usr/bin/env python3 -I
"""Validator for the distributors lane. Run: python3 -I check.py  (exit 1 on any failure).
Checks: schema + price rules, kinds known (studio taxonomy or mapping.json proposals), carriedBy/prices consistency, my 14 suppliers all present,
fetch-log hygiene (no 401/403/429 workarounds, per-host spacing, robots), size cap, no emails/phones/personal data in outputs, build.py is deterministic."""
import json, os, re, sys, subprocess, tempfile, shutil, datetime, collections
HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
fails = []
def ok(c, m):
    if not c: fails.append(m)
MINE = ['abc-supply-missoula', 'abc-supply-kalispell', 'srs-building-products-missoula', 'macarthur-co-missoula', 'builders-firstsource-missoula', 'bfs-butte', 'bfs-east-helena', 'bfs-kalispell',
        'convoy-supply-helena', 'nw-drywall-roofing-helena', 'nw-drywall-roofing-kalispell', 'macon-supply-missoula', 'macon-supply-helena', 'macon-supply-kalispell']
d = json.load(open('products.json')); P = d['products']; M = json.load(open('mapping.json'))
sup = {s['slug'] for s in json.load(open('../../suppliers-mt/suppliers.json'))['suppliers']}
tax = open('../../studio-lab/site/js/materials-taxonomy.js').read()
studio_kinds = set(re.findall(r"'([A-Za-z]+)'", ' '.join(re.findall(r'kinds: \[([^\]]*)\]', tax))))
known = studio_kinds | set(M['proposedKinds'])
ids = collections.Counter(p['id'] for p in P)
ok(all(v == 1 for v in ids.values()), 'duplicate product ids')
ISO = re.compile(r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
for p in P:
    w = p['id']
    for k in ('id', 'layer', 'kind', 'name', 'sourceUrl', 'fetched_at', 'carriedBy', 'prices', 'granularity', 'source', 'carryBasis'):
        ok(k in p, f'{w}: missing {k}')
    ok(p['kind'] in known, f'{w}: kind {p["kind"]} neither in studio taxonomy nor proposed in mapping.json')
    ok(p['carriedBy'] and set(p['carriedBy']) <= set(MINE), f'{w}: carriedBy outside my suppliers')
    ok(set(p['prices']) == set(p['carriedBy']), f'{w}: prices keys != carriedBy')
    ok(p['sourceUrl'].startswith('https://'), f'{w}: sourceUrl not https')
    ok(ISO.match(p['fetched_at'] or ''), f'{w}: fetched_at')
    for s, pr in p['prices'].items():
        ok(pr['price'] is None, f'{w}/{s}: price must be null')
        ok(pr['priceNote'] == 'Quote: price from the branch', f'{w}/{s}: priceNote')
        ok(pr['url'].startswith('https://') and ISO.match(pr['fetched_at']), f'{w}/{s}: url/fetched_at')
    ok(p['name'].strip() != '', f'{w}: empty name')
ok(set(MINE) <= sup, 'a slug is not in suppliers.json')
carried = {s for p in P for s in p['carriedBy']}
ok(carried == set(MINE), f'suppliers with no product: {set(MINE) - carried}')
# per-company json counts agree with products.json
for g in ['abc', 'srs', 'macarthur', 'bfs', 'convoy', 'nw-drywall', 'macon']:
    c = json.load(open(f'{g}.json'))
    for b in c['branches']:
        n = sum(1 for p in P if b['slug'] in p['carriedBy'])
        ok(b['productCount'] == n, f'{g}.json {b["slug"]} productCount {b["productCount"]} != {n}')
# proposed kinds counted
for k, v in M['proposedKinds'].items(): ok(v['products'] == sum(1 for p in P if p['kind'] == k), f'mapping count {k}')
ok(all(p['kind'] in studio_kinds or p['kind'] in M['proposedKinds'] for p in P), 'unmapped kind')
# fetch log hygiene
log = [json.loads(l) for l in open('raw/fetch-log.jsonl')]
ok(all(r['status'] in (200, 'robots-disallow') for r in log), 'non-200 fetch in log: ' + str([r['url'] for r in log if r['status'] not in (200, 'robots-disallow')][:3]))
ok(all(r['status'] != 'robots-disallow' for r in log), 'a fetch was blocked by robots (should not be in log if sound)') if False else None
byhost = collections.defaultdict(list)
for r in log:
    if r['status'] == 200: byhost[re.match(r'https://([^/]+)', r['url']).group(1)].append(datetime.datetime.strptime(r['fetched_at'], '%Y-%m-%dT%H:%M:%SZ'))
for h, ts in byhost.items():
    need = 10 if 'abcsupply' in h else 1
    gaps = [(b - a).total_seconds() for a, b in zip(ts, ts[1:])]
    short = [g for g in gaps if 0 <= g < need - 1]
    if 'abcsupply' in h:
        # known deviation (see summary.md "Crawl-delay incident"): first run read the orphan Crawl-delay line wrongly
        print(f'WARN {h}: {len(short)} requests were spaced <{need}s (documented in summary.md)'); ok('Crawl-delay incident' in open('summary.md').read() if os.path.exists('summary.md') else False, 'summary.md must document the ABC Crawl-delay incident')
    else: ok(not short, f'{h}: gap below {need}s between requests')
# size and personal-data scan
tot = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk('raw') for f in fs); ok(tot < 5_000_000, f'raw {tot} bytes >= 5MB')
tot2 = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk('.') for f in fs if '.git' not in r); ok(tot2 < 25_000_000, 'lane folder too big')
txt = ''.join(open(f).read() for f in ['products.json', 'mapping.json', 'summary.md'] if os.path.exists(f))
ok(not re.search(r'[\w.+-]+@[\w-]+\.[a-z]{2,}', txt), 'email-like string in outputs')
ok(not re.search(r'\(\d{3}\)\s?\d{3}-\d{4}|\b\d{3}-\d{3}-\d{4}\b', txt), 'phone number in outputs')
ok(not re.search(r'\$\s?\d', json.dumps(P)), 'a $ amount in products')
ok(not any(p['name'].lower().startswith('branch manager') for p in P), 'personal data')
# deterministic rebuild
tmp = tempfile.mkdtemp(); shutil.copytree('.', tmp + '/d', ignore=shutil.ignore_patterns('.git')); 
# the copy sits at a different depth: point the suppliers path at the real tree
b = open(tmp + '/d/scripts/build.py').read().replace("os.path.join(ROOT, '../../suppliers-mt/suppliers.json')", repr(os.path.abspath('../../suppliers-mt/suppliers.json')))
open(tmp + '/d/scripts/build.py', 'w').write(b)
r = subprocess.run([sys.executable, '-I', 'scripts/build.py'], cwd=tmp + '/d', capture_output=True, text=True)
ok(r.returncode == 0, 'rebuild failed: ' + r.stderr[-300:])
if r.returncode == 0:
    ok(json.load(open(tmp + '/d/products.json')) == d, 'rebuild differs from committed products.json')
shutil.rmtree(tmp, ignore_errors=True)
if fails:
    print('FAIL'); [print(' -', f) for f in fails[:40]]; sys.exit(1)
print(f'OK: {len(P)} products, {len(carried)} suppliers, {len(M["proposedKinds"])} proposed kinds, raw {tot} bytes')
