"""Assemble prices/prices.json + prices/status.md from the raw captures.

Usage (from handoffs/suppliers-mt):  python3 -I scripts/prices/build_prices.py
Inputs : suppliers.json, prices/raw/hd-<store>.norm.json, prices/raw/hd-<store>-nails.norm.json,
         prices/raw/murdochs.json, prices/raw/survey1.json, prices/raw/probe_*.json, prices/raw/hd-<store>/_log.json
Outputs: prices/prices.json (products + status table + comparison), prices/status.md
"""
import json, os, re, statistics, collections, glob

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = lambda *a: os.path.join(ROOT, *a)
sup = json.load(open(P('suppliers.json')))
suppliers = sup['suppliers']
survey = json.load(open(P('prices/raw/survey1.json')))

BASKET = [
    ('architecturalShingle', 'Architectural shingles', 'bundle', 'covering'),
    ('threeTab', '3-tab shingles', 'bundle', 'covering'),
    ('hipRidge', 'Hip & ridge cap', 'bundle', 'ridgeCap'),
    ('starter', 'Starter strip', 'bundle/roll', 'starter'),
    ('syntheticUnderlayment', 'Synthetic underlayment', 'roll', 'underlayment'),
    ('felt', '#15/#30 felt', 'roll', 'underlayment'),
    ('iceWater', 'Ice & water shield', 'roll', 'iceWater'),
    ('dripEdge', 'Drip edge (eave and rake)', 'piece', 'dripEdge'),
    ('stepFlashing', 'Step flashing', 'piece/pack', None),
    ('valley', 'Valley flashing', 'piece/roll', 'valley'),
    ('pipeBoot', 'Pipe boots / vent pipe flashing', 'each', None),
    ('ridgeVent', 'Ridge vent', 'piece/roll', 'ridgeVent'),
    ('boxVent', 'Box (static) vents', 'each', None),
    ('coilNails', 'Roofing coil nails', 'box', None),
    ('capNails', 'Cap nails', 'box', None),
    ('handNails', 'Roofing nails (hand drive)', 'box', None),
    ('roofCement', 'Roof cement / patch', 'tube/pail', None),
    ('roofSealant', 'Roof sealant', 'tube/pail', None),
    ('metalPanel', 'Metal roofing panels', 'panel', 'covering'),
    ('metalTrim', 'Metal trim and accessories', 'piece', None),
    ('metalFasteners', 'Metal-roofing screws (accessory)', 'box', None),
]
BKEYS = [b[0] for b in BASKET]
CORE = [k for k in BKEYS if k not in ('metalFasteners', 'handNails')]

# ---------------------------------------------------------------- products
products, stores = [], {}
HD_STORES = {'3102': 'home-depot-missoula', '3106': 'hd-helena', '3105': 'hd-kalispell'}
for num, slug in HD_STORES.items():
    s = next(x for x in suppliers if x['slug'] == slug)
    rows = []
    for f in (P('prices/raw/hd-%s.norm.json' % num), P('prices/raw/hd-%s-nails.norm.json' % num)):
        if os.path.exists(f):
            rows += json.load(open(f))['rows']
    log = json.load(open(P('prices/raw/hd-%s/_log.json' % num)))
    stores['homedepot-' + num] = dict(
        name='The Home Depot #%s' % num, number=num, supplier=slug, city='%s, %s' % (s['city'], s['state']),
        address='%s, %s, %s %s' % (s['address'], s['city'], s['state'], s.get('zip') or ''), captured=rows[0]['capturedAt'][:10] if rows else None,
        capturedAt=sorted({r['capturedAt'] for r in rows})[:1] + sorted({r['capturedAt'] for r in rows})[-1:],
        method='homedepot.com category listings with the store chosen through the site\'s own "Shop This Store" button (cookie THD_LOCSTORE=%s); the product data each listing page loads' % num,
        storeCookie=log[0].get('localizer', '')[:140],
        notes=['Online price for this store at capture time; Browse Only items show no price (ask the store).',
               'Pro and volume pricing can be lower; color variants can cost more or less than the listed color.',
               'GAF Timberline HDZ is listed Browse Only (no price) at all three stores; only Owens Corning shingles carry a shelf price.'])
    for r in rows:
        r['store'] = 'homedepot-' + num
        products.append(r)

# Murdoch's: public online prices (chain-wide, not store-specific)
stores['murdochs-online'] = dict(
    name="Murdoch's Ranch & Home (online price)", number=None, supplier='murdochs-*', city='Missoula, Hamilton, Polson, Anaconda, Kalispell, Butte, Helena (7 listed stores)',
    captured='2026-12-08', method="Public product pages on murdochs.com, no login. The price is the online price any shopper sees; it is not tied to one store (the page's store picker only changes pick-up stock), so it is shown for all seven Murdoch's stores.",
    notes=['In-store prices may differ. The catalogue lists roofing nails, metal-roofing screws and roof sealant only; no shingles, underlayment or flashing.'])
mur = json.load(open(P('prices/raw/murdochs.json')))
for r in mur:
    if r.get('error') or not r.get('h1'):
        continue
    h = r['head']
    seg = h[h.find(r['h1']):]
    seg = seg[:seg.find('Write a review')] if 'Write a review' in seg else seg[:200]
    pr = re.findall(r'\$(\d[\d,]*\.\d\d)', seg)
    if not pr:
        continue
    now = float(pr[-1].replace(',', '')); was = float(pr[0].replace(',', '')) if len(pr) > 1 else None
    name = r['h1'].replace('”', '"')
    L = name.lower()
    basket = 'coilNails' if 'coil roofing nail' in L else ('roofSealant' if 'roof leak sealer' in L else ('metalFasteners' if 'roofing screw' in L else None))
    if not basket:
        continue
    prod = dict(id='murd-%s' % (r.get('sku') or len(products)), store='murdochs-online', basket=basket, layer=None, kind=basket, name=name,
                brand=name.split(' - ')[0].title() if ' - ' in name else None, model=r.get('mpn'), sku=r.get('sku'), url=r['url'],
                price=dict(shelf=now, per='each'), availability='In-Store Only' if 'Not Available for shipping' in h else ('Ship or pick up' if 'SHIP IT' in h else None),
                stock=dict(inStock=None, qty=None), capturedAt=r['at'], capturedFrom='product page', size=r.get('size'))
    if was and was > now:
        prod['price']['was'] = was; prod['price']['pctOff'] = round(100 * (was - now) / was)
    m = re.search(r'(\d[\d,]*) (?:nails|pieces)', h + ' ' + (r.get('desc') or ''), re.I)
    if m: prod['count'] = int(m.group(1).replace(',', '')); prod['perUnit'] = round(now / prod['count'], 4)
    products.append(prod)

# ---------------------------------------------------------------- status table
EV = {  # domain -> (pricing, observation)
    'lowes.com': ('blocked', "HTTP 403 \"Access Denied\" bot wall (Akamai) on the store page and on robots.txt. Not retried, no workaround."),
    'tractorsupply.com': ('blocked', "HTTP 502 on the store page and 503 on robots.txt from this environment; no page content. Not retried, no workaround."),
    'doitbest.com': ('blocked', "Store prices need ?member=<store>, and Do it Best's robots.txt disallows /category/*/?member and /product/*/?member. The store home page shows only a few featured items, none roofing. Not crawled."),
    'abcsupply.com': ('private', "Online catalogue lists roofing categories and brands with no prices and no cart; the site is built around contractor accounts."),
    'srsdistribution.com': ('private', "Catalogue pages show no prices; pricing, orders and invoices are behind the Roof Hub log-in."),
    'macarthurco.com': ('private', "Catalogue lists product categories only, no prices; Login link for account holders."),
    'bldr.com': ('private', "Pro dealer site: Get a Quote, no prices on roofing or hardware pages."),
    'convoy-supply.com': ('private', "No prices; 'Pricing Notices' are manufacturer price-increase bulletins, not shelf prices. Contractor distributor."),
    'nw-drywall.com': ('private', "REQUEST QUOTE on every page; product pages carry no prices."),
    'maconsupply.net': ('private', "REQUEST A QUOTE; no prices on the branch or product pages."),
    'westernbuildingcenter.com': ('private', "Roofing page has REQUEST A QUOTE and MY ACCOUNT (B2B log-in) and no prices."),
    'boycelumber.com': ('private', "Roofing page is descriptive only; BUILDER LOGIN link; no prices."),
    'meadlumber.com': ('private', "Roofing page lists brands only; CUSTOMER LOGIN and 30-day accounts with approved credit; no prices."),
    'badgerbuilding.com': ('private', "Roofing pages offer GET A QUOTE and ACCOUNT; no prices."),
    'protechsteel.com': ('private', "REQUEST A QUOTE; panel guide has profiles and colours, no price list."),
    'donshomecentermt.com': ('no-online-prices', "Home page lists departments in text ('Competitive Prices') with no product pages or prices."),
    'bloedorns.com': ('no-online-prices', "Roofing page shows three brand tiles (Malarkey, Owens Corning, CertainTeed) with no products or prices."),
    'epicsteelcorp.com': ('no-online-prices', "Product pages are spec/info-sheet PDFs (panels, trim, fasteners); no prices."),
    'glaciersteel.com': ('no-online-prices', "Product info, trim and colour pages; no prices."),
}
by_store_slug = {v: k for k, v in HD_STORES.items()}
cov = collections.defaultdict(lambda: collections.defaultdict(lambda: dict(products=0, priced=0, inStock=0)))
for p in products:
    st = p['store']
    c = cov[st][p['basket']]
    c['products'] += 1
    if p.get('price'): c['priced'] += 1
    if (p.get('stock') or {}).get('inStock'): c['inStock'] += 1

status = []
for s in suppliers:
    dom = re.sub(r'^www\.', '', re.match(r'https?://([^/]+)', s['website']).group(1))
    key = next((d for d in EV if dom.endswith(d)), None)
    sv = survey.get(s['slug'], {})
    ev = [dict(url=s['website'], httpStatus=sv.get('status'), pageTitle=sv.get('title'), robotsTxtStatus=(sv.get('robots') or {}).get('status'), fetched=(sv.get('at') or '')[:10])]
    row = dict(slug=s['slug'], name=s['name'], city=s['city'], state=s['state'], supplierClass=s['class'], type=s['type'], website=s['website'])
    if s['slug'] in by_store_slug:
        num = by_store_slug[s['slug']]
        st = 'homedepot-' + num
        row.update(pricing='public', store=st, observation="homedepot.com with store #%s chosen by the site's own button; %d basket products, %d with an online price." % (num, sum(v['products'] for v in cov[st].values()), sum(v['priced'] for v in cov[st].values())))
        row['basketCoverage'] = {k: dict(v) for k, v in cov[st].items()}
    elif dom.endswith('murdochs.com'):
        st = 'murdochs-online'
        row.update(pricing='public', store=st, scope='online price, chain-wide (not store-specific)',
                   observation="murdochs.com product pages show prices to any shopper. Only %d roofing-basket items exist online (coil roofing nails, roof sealant, metal-roofing screws); no shingles, underlayment or flashing." % len([p for p in products if p['store'] == st]))
        row['basketCoverage'] = {k: dict(v) for k, v in cov[st].items()}
    else:
        pr, obs = EV[key]
        row.update(pricing=pr, observation=obs)
    row['evidence'] = ev
    row['checked'] = '2026-12-08'
    status.append(row)

counts = collections.Counter(r['pricing'] for r in status)
# ---------------------------------------------------------------- comparison
def usable(p):
    return p.get('price') and not p.get('flags')

comp = {}
for st in [k for k in stores if k.startswith('homedepot-')]:
    rows = [p for p in products if p['store'] == st]
    c = {}
    for k in ('architecturalShingle', 'syntheticUnderlayment', 'iceWater', 'felt'):
        xs = [p for p in rows if p['basket'] == k and usable(p) and p.get('perSquare')]
        if not xs: c[k] = None; continue
        xs.sort(key=lambda p: p['perSquare'])
        pop = max(xs, key=lambda p: (p.get('reviews') or 0))
        c[k] = dict(pricedProducts=len(xs), cheapest=dict(name=xs[0]['name'], perSquare=xs[0]['perSquare'], price=xs[0]['price']['shelf'], per=xs[0]['price']['per'], coverageSqft=xs[0]['coverage']['sqft'], url=xs[0]['url']),
                    median=round(statistics.median(p['perSquare'] for p in xs), 2),
                    mostReviewed=dict(name=pop['name'], perSquare=pop['perSquare'], price=pop['price']['shelf'], reviews=pop.get('reviews'), coverageSqft=pop['coverage']['sqft'], url=pop['url']))
    for k in ('hipRidge', 'starter', 'dripEdge', 'ridgeVent', 'valley'):
        xs = [p for p in rows if p['basket'] == k and usable(p) and p.get('perLinearFt')]
        if xs:
            xs.sort(key=lambda p: p['perLinearFt'])
            c[k] = dict(pricedProducts=len(xs), cheapestPerLinearFt=xs[0]['perLinearFt'], name=xs[0]['name'], price=xs[0]['price']['shelf'], medianPerLinearFt=round(statistics.median(p['perLinearFt'] for p in xs), 3))
    comp[st] = c

out = dict(version=1, project='Missoula public roofing prices (suppliers-mt)', region='missoula', generated=None,
           rules=['Public prices only: nothing behind a log-in, account, cart or quote form.', 'Blocked or gated sites are recorded as such with evidence and not worked around.',
                  'A missing price is null, never 0.', 'perSquare = price / stated sq ft per unit x 100 (stated coverage from the product label or the store\'s unit block, never an assumed 3 bundles).',
                  'Prices are snapshots: re-capture before quoting.'],
           basket=[dict(key=a, label=b, unit=c, studioLayer=d) for a, b, c, d in BASKET], statusCounts=dict(counts), stores=stores,
           comparison=comp, counts={st: {k: dict(v) for k, v in cov[st].items()} for st in cov}, suppliers=status, products=products)
import datetime
out['generated'] = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
json.dump(out, open(P('prices/prices.json'), 'w'), separators=(',', ':'))

# ---------------------------------------------------------------- status.md
L = ['# Missoula supplier price status (%s)' % out['generated'][:10], '',
     '47 verified suppliers. **public** = shoppers see prices; **private** = prices behind account, quote or login; **blocked** = bot wall, error or robots.txt; **no-online-prices** = no catalogue prices and no gate.', '',
     'Counts: ' + ', '.join('%s %d' % kv for kv in sorted(counts.items())), '',
     '| Supplier | City | Class | Pricing | Evidence |', '|---|---|---|---|---|']
for r in sorted(status, key=lambda r: (r['pricing'], r['name'])):
    L.append('| %s | %s | %s | **%s** | %s |' % (r['name'], r['city'], r['supplierClass'], r['pricing'], r['observation'].replace('|', '/')))
open(P('prices/status.md'), 'w').write('\n'.join(L) + '\n')
print(dict(counts), len(products), 'products')
for st, c in comp.items():
    print(st, json.dumps({k: (v and (v.get('cheapest') or v)) for k, v in c.items()})[:600])
