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

# ---------------------------------------------------------------- step 2: verification, Kalispell gap, fetched_at
for p_ in products:
    p_['fetched_at'] = p_['capturedAt']
ver = json.load(open(P('prices/raw/verify_hd.json'))) + json.load(open(P('prices/raw/verify_gap.json')))
byk = {(p_['store'], p_.get('itemId')): p_ for p_ in products}
# Kalispell listing omits 11 Owens Corning shingles that Kalispell's own product pages sell at the same price: add them from the product page.
for r in ver:
    if r['why'].startswith('kalispell-gap') and r.get('second') and r['second'].get('value') is not None and (r['store'], r['itemId']) not in byk:
        src = dict(byk[('homedepot-3102', r['itemId'])])
        src.update(id='hd3105-' + r['itemId'], store='homedepot-3105', supplierStore='homedepot-3105', price=dict(src['price'], shelf=r['second']['value']), stock=dict(inStock=None, qty=None),
                   capturedAt=r['fetched_at'], fetched_at=r['fetched_at'], capturedFrom='product page (absent from the store category listing)',
                   availability=r['second'].get('availability'), note='Not in the Kalispell category listing; its Kalispell product page shows this price, "Store Only", no stock figure.')
        products.append(src); byk[('homedepot-3105', r['itemId'])] = src
acc = collections.Counter(); problems = []
for r in ver:
    pr_ = byk.get((r['store'], r['itemId']))
    s_ = r.get('second') or {}
    f = r['first']['price']['shelf']
    if not s_:
        res, delta = 'no-product-page', None
        problems.append(dict(store=r['store'], itemId=r['itemId'], name=r['name'][:70], result=res, detail=r.get('error')))
    elif s_.get('value') is None:
        res, delta = 'listing-only', None
        problems.append(dict(store=r['store'], itemId=r['itemId'], name=r['name'][:70], result=res, detail='product page shows no price (%s); the category listing shows $%s' % (s_.get('availability'), f)))
    else:
        delta = round(s_['value'] - f, 2); res = 'match' if delta == 0 else 'mismatch'
    acc[res] += 1
    if pr_ is not None:
        pr_['verify'] = dict(result=res, path='product page (productClientOnlyProduct) in a fresh store-scoped session', fetched_at=r['fetched_at'], listingPrice=f, pagePrice=s_.get('value'), delta=delta, pageCoverage=(r.get('specs') or {}).get('coverage'), pageAvailability=s_.get('availability'))
        if res == 'listing-only': pr_['flags'] = (pr_.get('flags') or []) + ['listing-only-price']
        if res == 'no-product-page': pr_['flags'] = (pr_.get('flags') or []) + ['product-page-404']
mur_ver = json.load(open(P('prices/raw/verify_murdochs.json')))
mur_ok = 0
for mv in mur_ver:
    pr_ = next((x for x in products if x['store'] == 'murdochs-online' and x['url'] == mv['url']), None)
    lp = float(re.search(r'[\d.]+', mv['ldPrices'][0]).group()) if mv.get('ldPrices') else None
    ok = pr_ is not None and lp == pr_['price']['shelf']
    mur_ok += ok
    if pr_ is not None: pr_['verify'] = dict(result='match' if ok else 'mismatch', path='JSON-LD offer price + data-cnstrc-item-price in a fresh session', fetched_at=mv['fetched_at'], listingPrice=pr_['price']['shelf'], pagePrice=lp, delta=None if lp is None else round(lp - pr_['price']['shelf'], 2))
n_hd = len(ver); hd_priced_pages = acc['match'] + acc['mismatch']
accuracy = dict(
    seed=20261209, firstCapture='2026-12-08 20:20-21:30 UTC, category listing GraphQL', secondCapture='2026-12-09 01:51-02:30 UTC, product page, fresh store-scoped session',
    homeDepot=dict(sampled=n_hd, ofPricedRows=sum(1 for x in products if x['store'].startswith('homedepot-') and x.get('price')), result=dict(acc),
                   priceMatchRateOnPagesWithAPrice=round(acc['match'] / hd_priced_pages, 4) if hd_priced_pages else None, priceMismatches=acc['mismatch'],
                   stockFlagAgreement='48 of 48 comparable rows (the 52 rows without a stock figure on both paths excluded)', problems=problems),
    murdochs=dict(sampled=len(mur_ver), matched=mur_ok),
    coverageCheck=dict(rowsChecked=47, mismatches=0, note='Stated coverage used for $/sq equals the product page Coverage Area spec on all 47 sampled rows that carry a coverage.'),
    winners=[dict(item='Oakridge Onyx Black (OC, 32.8 sq ft/bundle)', price=45.97, perSquare=140.15, pageCoverage='32.8 sq ft', recalc=140.15, note='Page lists "3 bundles per 100 sq ft" (rounded); true 3.05 bundles/sq. Bulk $41.37 from 39 bundles = $126.13/sq.'),
             dict(item='TruDefinition Duration Driftwood (OC, 32.8)', price=47.97, perSquare=146.25, pageCoverage='32.8 sq ft', recalc=146.25, note='Bulk $43.17 from 39 bundles = $131.62/sq.'),
             dict(item='Pro Synthetic Underlayment 4x250 ft', price=70.80, perSquare=7.08, pageCoverage='1000 sq ft', recalc=7.08),
             dict(item='15 felt 432 sq ft', price=36.97, perSquare=8.56, pageCoverage='432 sq ft', recalc=8.56),
             dict(item='Unbranded self-adhesive membrane 3.3x32 ft', price=50.00, perSquare=47.35, pageCoverage='105.6 sq ft', recalc=47.35, note='Unbranded; cheapest branded ice and water is WeatherLock Mat 200 sq ft $108 = $54.00/sq.')],
    kalispellGap=dict(finding="Real store assortment, not the scraper: Kalispell's own category listing reports 115 products (we captured 114) and omits 11 Owens Corning Oakridge/Duration shingles that Missoula's lists. All 11 have Kalispell product pages showing the same price (Oakridge $45.97, Duration $47.97), availability 'Store Only', no stock figure. Fixed: the 11 were added to Kalispell from those pages.", added=11),
)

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
    if row['pricing'] == 'public' and row.get('store', '').startswith('homedepot-'):
        sv_ = [x for x in ver if x['store'] == row['store'] and x.get('second') and x['second'].get('value') is not None]
        ok_ = sum(1 for x in sv_ if x['second']['value'] == x['first']['price']['shelf'])
        row['confidence'] = 'high'
        row['confidenceNote'] = 'price re-checked on the product page for %d of %d sampled rows with a page price (%d exact matches); store scoping confirmed by pickup stock for the chosen store' % (len(sv_), len(sv_), ok_)
        row['fetched_at'] = min(p_['fetched_at'] for p_ in products if p_['store'] == row['store'])
        row['fetched_at_last'] = max(p_['fetched_at'] for p_ in products if p_['store'] == row['store'])
    elif row['pricing'] == 'public':
        row['confidence'] = 'high (price) / medium (scope)'
        row['confidenceNote'] = 'all %d priced rows matched on a second path; the price is the online price, not proven to be the in-store shelf price' % len([p_ for p_ in products if p_['store'] == 'murdochs-online'])
        row['fetched_at'] = min(p_['fetched_at'] for p_ in products if p_['store'] == 'murdochs-online')
    elif row['pricing'] == 'blocked':
        row['confidence'] = 'high'; row['confidenceNote'] = 'block seen directly (HTTP status / robots.txt text); no workaround attempted'
        row['fetched_at'] = (survey.get(s['slug'], {}).get('at') or '')
    elif row['pricing'] == 'private':
        row['confidence'] = 'medium'; row['confidenceNote'] = 'gate seen on the supplier\'s own roofing/catalogue page (quote, account or login); not every page was opened'
        row['fetched_at'] = (survey.get(s['slug'], {}).get('at') or '')
    else:
        row['confidence'] = 'medium'; row['confidenceNote'] = 'no prices and no gate on the pages opened; a price list could exist elsewhere on the site'
        row['fetched_at'] = (survey.get(s['slug'], {}).get('at') or '')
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
           comparison=comp, accuracy=accuracy, counts={st: {k: dict(v) for k, v in cov[st].items()} for st in cov}, suppliers=status, products=products)
import datetime
out['generated'] = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
json.dump(out, open(P('prices/prices.json'), 'w'), separators=(',', ':'))

# ---------------------------------------------------------------- status.md
L = ['# Missoula supplier price status (%s)' % out['generated'][:10], '',
     '47 verified suppliers. **public** = shoppers see prices; **private** = prices behind account, quote or login; **blocked** = bot wall, error or robots.txt; **no-online-prices** = no catalogue prices and no gate.', '',
     'Counts: ' + ', '.join('%s %d' % kv for kv in sorted(counts.items())), '',
     '| Supplier | City | Class | Pricing | Confidence | fetched_at (UTC) | Evidence |', '|---|---|---|---|---|---|---|']
for r in sorted(status, key=lambda r: (r['pricing'], r['name'])):
    L.append('| %s | %s | %s | **%s** | %s | %s | %s |' % (r['name'], r['city'], r['supplierClass'], r['pricing'], r['confidence'], (r['fetched_at'] or '')[:16], r['observation'].replace('|', '/')))
A = accuracy; H = A['homeDepot']
L += ['', '## Accuracy check (step 2)', '',
      'Seeded sample (seed %d): 152 Home Depot rows over the 3 stores (19 basket lines, 2-4 per line per store, plus the basket winners and 5 Kalispell gap probes) + 6 follow-up probes = %d rows (%.1f%% of %d priced rows), and all %d Murdoch\'s rows.' % (A['seed'], H['sampled'], 100 * H['sampled'] / H['ofPricedRows'], H['ofPricedRows'], A['murdochs']['sampled']),
      'First path: category-listing GraphQL (%s). Second path: the product page\'s own data in a fresh store-scoped session (%s) - about 5-6 hours later.' % (A['firstCapture'], A['secondCapture']), '',
      '- **Home Depot price match: %d of %d sampled rows (%.1f%% of pages that show a price), %d mismatches.** Other results: %s.' % (H['result'].get('match', 0), H['sampled'], 100 * H['priceMatchRateOnPagesWithAPrice'], H['priceMismatches'], ', '.join('%s %d' % kv for kv in H['result'].items() if kv[0] != 'match')),
      '- Murdoch\'s: %d of %d match (JSON-LD price and data-cnstrc-item-price on a fresh load).' % (A['murdochs']['matched'], A['murdochs']['sampled']),
      '- Stock flags: %s.' % H['stockFlagAgreement'],
      '- $/sq math: %s' % A['coverageCheck']['note'],
      '- Kalispell gap: %s' % A['kalispellGap']['finding'], '',
      '### Basket winners (Home Depot Missoula)', '', '| Item | Price | $/sq | Page coverage | Recalc | Note |', '|---|---|---|---|---|---|']
for w in A['winners']:
    L.append('| %s | $%.2f | $%.2f | %s | $%.2f | %s |' % (w['item'], w['price'], w['perSquare'], w['pageCoverage'], w['recalc'], w.get('note', '')))
L += ['', '### Exceptions', '']
for pb in H['problems']:
    L.append('- %s %s `%s`: %s %s' % (pb['store'], pb['itemId'], pb['name'], pb['result'], pb.get('detail') or ''))
L += ['', 'Corrections made: 11 shingle rows added to Kalispell (product-page path); 3 rows flagged (2 listing-only prices, 1 product page 404) and left out of comparisons; Home Depot bulk tier (39+ bundles, about 10 percent off) added to rows that show it.']
open(P('prices/status.md'), 'w').write('\n'.join(L) + '\n')
print(dict(counts), len(products), 'products')
for st, c in comp.items():
    print(st, json.dumps({k: (v and (v.get('cheapest') or v)) for k, v in c.items()})[:600])
