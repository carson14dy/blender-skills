"""Build handoffs/catalog-lanes/sf/{products.json,mapping.json,changes.json,recheck.json}.
Usage: build_catalog.py --out DIR [--refresh refresh.json] [--pdp pdp_results.json --sample sample.json] [--today YYYY-MM-DD]
Inputs read (never modified): handoffs/sioux-falls-material-prices/{homedepot/materials.json, studio-catalog/sioux-falls.json,
menards/menards_roofing_products.csv}."""
import argparse, csv, hashlib, json, os, re, statistics, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from taxonomy import KINDS, PROPOSED_TYPES, PROPOSED_PROJECTS
from classify import classify

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
SRC = os.path.join(ROOT, 'sioux-falls-material-prices')
BASE_DATE = '2026-11-16'
HD, MN, MREF = 'homedepot-4301', 'menards-3064', 'menards-ref-councilbluffs'

def sha(path): return hashlib.sha256(open(path, 'rb').read()).hexdigest()[:16]

def parse_coverage(name, kind):
    """Best-effort coverage from the product name; flagged source:'name'."""
    if kind in ('shingleCap', 'starter', 'metalCap'):
        m = re.search(r'([\d,.]+)\s*(?:lin\.?|linear)\s*(?:ft|feet)', name, re.I)
        if m: return {'lf': float(m.group(1).replace(',', '')), 'source': 'name'}
        return None
    if kind in ('architectural', 'threeTab', 'synthetic', 'felt', 'iceWater', 'baseSheet', 'rollMineral', 'rollSmooth', 'rollMembrane'):
        m = re.search(r'([\d,]*\.?\d+)\s*sq\.?\s*ft', name, re.I)
        if m:
            try: return {'sqft': float(m.group(1).replace(',', '')), 'source': 'name'}
            except ValueError: return None
    return None

def kind_fields(kind):
    project, typ, label, status, slot, _ = KINDS[kind]
    return dict(project=project, type=typ, layer=slot)

def hd_record(b, v2, rf, today, have_refresh=True, pdp=None):
    """b: baseline materials.json record; v2: studio-catalog record or None; rf: refreshed listing record or None."""
    kind, rule = classify(b['name'], b['category'], b['subcategory'])
    kf = kind_fields(kind)
    r = dict(id='hd-' + b['id'], itemId=b['id'], store=HD, layer=kf['layer'], kind=kind, type=kf['type'], project=kf['project'],
             name=rf['name'] if rf and rf['name'] else b['name'], brand=b['brand'] or (rf or {}).get('brand', ''), url=b['url'],
             image=b['image'], category=b['category'].split(' (')[0], subcategory=b['subcategory'])
    color = (rf or {}).get('color') or b['color']
    if color: r['color'] = color
    # price: refreshed value wins; a product the refresh did not list gets null + note (never a silently stale price)
    prev = {'shelf': b['price'], 'per': b['price_per'] or None, 'asOf': BASE_DATE}
    note = None
    if rf is not None:
        shelf, per = rf['price'], rf['per'] or b['price_per'] or None
        price = {'shelf': shelf, 'per': per, 'asOf': today}
        if rf.get('was'): price['was'] = rf['was']
        if rf.get('unit_price') is not None: price['unit'] = {'value': rf['unit_price'], 'per': rf['unit'] or None}
        avail = rf['availability'] or b['availability'].split(' (')[0]
        stock = {'inStock': bool(rf['inStock']), 'qty': rf['qty']}
        if shelf is None: note = 'No online price at store #4301 on %s (%s): ask the store.' % (today, avail or 'Browse Only')
        r['status'] = 'listed'
    elif not have_refresh:
        price = {'shelf': b['price'], 'per': b['price_per'] or None, 'asOf': BASE_DATE}
        avail = b['availability'].split(' (')[0]
        stock = {'inStock': bool(b['in_stock_sioux_falls']), 'qty': b['qty_sioux_falls']}
        if b['price'] is None: note = 'No online price at store #4301 in the %s capture: ask the store.' % BASE_DATE
        r['status'] = 'baseline-only'
    elif pdp is not None and not pdp.get('noData') and not pdp.get('gone') and (pdp.get('price') is not None or pdp.get('avail')):
        price = {'shelf': pdp.get('price'), 'per': pdp.get('per') or b['price_per'] or None, 'asOf': today}
        avail = pdp.get('avail') or b['availability'].split(' (')[0]
        stock = {'inStock': bool(b['in_stock_sioux_falls']), 'qty': b['qty_sioux_falls']}
        note = 'Not in the %s listing refresh; price read from the product page for store #4301 on %s (stock is from %s).' % (today, today, BASE_DATE)
        if pdp.get('price') is None: note = 'No online price on the product page for store #4301 on %s: ask the store.' % today
        r['status'] = 'product-page-checked'
    else:
        price = {'shelf': b['price'], 'per': b['price_per'] or None, 'asOf': BASE_DATE}
        avail = b['availability'].split(' (')[0]
        stock = {'inStock': bool(b['in_stock_sioux_falls']), 'qty': b['qty_sioux_falls']}
        note = ('Not in the %s listing refresh (the product page still answered for sampled items like it, so this is a listing gap, not proof of delisting); '
                'the %s price is kept.' % (today, BASE_DATE)) if b['price'] is not None else 'No online price at store #4301 in the %s capture and not in the %s listing refresh: ask the store.' % (BASE_DATE, today)
        r['status'] = 'not-seen-in-refresh'
    r['price'] = price
    if note: r['priceNote'] = note
    r['prev'] = prev
    r['availability'] = avail
    r['stock'] = stock
    # colors: studio v2 has sampled hex/palette; otherwise the variants HD lists
    if v2 and v2.get('colors'): r['colors'] = v2['colors']
    else:
        sw = (rf or {}).get('swatches') or [dict(name=s['label'], itemId=s['item_id'], swatch=s['swatch_image'], url=s['url']) for s in b['color_variants']]
        if sw: r['colors'] = sw
    if v2:
        for k in ('hex', 'palette', 'colorSource', 'pbr', 'coverage', 'pieceFt', 'packCount', 'edge', 'priority'):
            if k in v2: r[k] = v2[k]
        r['studioV2Kind'] = v2['kind']
    if 'coverage' not in r:
        c = parse_coverage(r['name'], kind)
        if c: r['coverage'] = c
    r['_rule'] = rule
    return r

def menards_ref_kind(group, name):
    nm = name or ''
    gmap = {'Shingles': None, 'Metal roofing panels': 'Roof Panels & Metal Roofing', 'Underlayment & ice/water': 'Roof Underlayments',
            'Polycarbonate panels': 'Roof Panels & Metal Roofing'}
    if group == 'Other / unknown' and not nm.strip(): return 'unidentified', 'name not captured'
    if group == 'Pipe/vent flashing': return 'pipeFlashing', 'group'
    if group == 'Step/kick-out/chimney flashing':
        return ('kickoutFlashing' if re.search(r'kick', nm, re.I) else 'chimneyFlashing' if re.search(r'chimney', nm, re.I) else 'stepFlashing'), 'group+name'
    if group == 'Valley': return 'valley', 'group'
    if group == 'Trim coil': return 'rollFlashing', 'group'
    if group == 'Drip edge & roof edge trim':
        return ('rakeTrim' if re.search(r'gable|rake', nm, re.I) else 'gutterApron' if re.search(r'gutter apron', nm, re.I) else 'dripEdge'), 'group+name'
    if group == 'Shingles': return classify(nm, 'Roof Shingles', 'Roof Shingles')
    if group in gmap and gmap[group]: return classify(nm, gmap[group], 'Roof Panels > Plastic Roof Panels' if group.startswith('Poly') else 'Roof Panels > Metal Roofing' if group.startswith('Metal') else 'Roof Underlayments')
    return 'unidentified', 'group other'

def menards_ref_records(rows, have_skus, today):
    out, skipped = [], []
    for i, x in enumerate(rows):
        sku = x['Menards SKU']
        if sku and sku in have_skus: skipped.append(sku); continue
        kind, rule = menards_ref_kind(x['Product group'], x['Product'])
        kf = kind_fields(kind)
        price = None
        try: price = float(x['Price ($)']) if x['Price ($)'] else None
        except ValueError: price = None
        r = dict(id='mnref-%s' % (sku or 'row%d' % (i + 2)), store=MREF, layer=kf['layer'], kind=kind, type=kf['type'], project=kf['project'],
                 name=x['Product'] or '(name not captured)', url=x['Source URL'], image=None, category=x['Product group'],
                 price={'shelf': price, 'per': x['Unit'] or None, 'asOf': '2026-11-16'}, availability=None, stock=None, status='partial-reference')
        if sku: r['sku'] = sku
        notes = ['Menards default store at capture was Council Bluffs, IA, not Sioux Falls West #3064; reference price only.']
        if x['Notes']: notes.append(x['Notes'])
        if price is None: notes.append('Price not captured.')
        r['priceNote'] = ' '.join(notes)
        if x['Price type'] == 'sale': r['price']['sale'] = True
        r['_rule'] = rule
        out.append(r)
    return out, skipped

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True); ap.add_argument('--refresh'); ap.add_argument('--pdp'); ap.add_argument('--sample')
    ap.add_argument('--today', default='2026-12-10')
    a = ap.parse_args()
    today = a.today
    base_p = os.path.join(SRC, 'homedepot', 'materials.json'); v2_p = os.path.join(SRC, 'studio-catalog', 'sioux-falls.json')
    base = json.load(open(base_p))['products']; v2doc = json.load(open(v2_p))
    v2hd = {p['itemId']: p for p in v2doc['products'] if p['store'] == HD}
    rf_doc = json.load(open(a.refresh)) if a.refresh else None
    rf = rf_doc['items'] if rf_doc else {}
    pdp_by = {x['id']: x for x in json.load(open(a.pdp))['results']} if a.pdp else {}
    products = []
    for b in base:
        products.append(hd_record(b, v2hd.get(b['id']), rf.get(b['id']) if rf_doc else None, today, bool(rf_doc), pdp_by.get(b['id'])))
    # items the refresh lists that the Nov 16 capture did not have: kept, flagged
    base_ids = {b['id'] for b in base}
    new_ids = [i for i in rf if i not in base_ids]
    for i in new_ids:
        x = rf[i]
        kind, rule = classify(x['name'], x['category'], '')
        kf = kind_fields(kind)
        r = dict(id='hd-' + i, itemId=i, store=HD, layer=kf['layer'], kind=kind, type=kf['type'], project=kf['project'], name=x['name'],
                 brand=x['brand'], url=x['url'], image=None, category=x['category'].split(' (')[0], subcategory='',
                 price={'shelf': x['price'], 'per': x['per'] or None, 'asOf': today}, availability=x['availability'],
                 stock={'inStock': bool(x['inStock']), 'qty': x['qty']}, status='new-since-nov16', _rule=rule + ' (category only; no subcategory)')
        if x['price'] is None: r['priceNote'] = 'No online price at store #4301 on %s: ask the store.' % today
        if x['color']: r['color'] = x['color']
        if x['swatches']: r['colors'] = x['swatches']
        products.append(r)
    # Menards: the 89 studio-catalog products for #3064 (partial) + the Nov snapshot's other rows as a clearly separate reference store
    for p in v2doc['products']:
        if p['store'] != MN: continue
        kf = kind_fields(p['kind'])
        r = dict(p); r.update(type=kf['type'], project=kf['project'], category='Menards roofing', status='partial')
        r['layer'] = p.get('layer') or kf['layer']
        if p['price'].get('shelf') is None if isinstance(p.get('price'), dict) else True:
            r['price'] = {'shelf': None, 'per': (p.get('price') or {}).get('per')}; r['priceNote'] = 'No price in the Nov 15 Menards capture for store #3064.'
        r['price'] = dict(r['price']); r['price'].setdefault('asOf', '2026-11-15')
        r['_rule'] = 'studio-catalog v2 kind kept'
        products.append(r)
    mn_have = {p.get('sku') for p in products if p['store'] == MN}
    rows = list(csv.DictReader(open(os.path.join(SRC, 'menards', 'menards_roofing_products.csv'))))
    ref, skipped = menards_ref_records(rows, mn_have, today)
    products += ref
    # mapping
    assign = {p['id']: [p['kind'], p.pop('_rule')] for p in products}
    changed = [dict(id=p['id'], studioV2=p['studioV2Kind'], now=p['kind'], name=p['name'][:110]) for p in products if p.get('studioV2Kind') and p['studioV2Kind'] != p['kind']]
    review = [p['id'] for p in products if p['kind'] in ('nonRoofItem', 'unidentified') or 'combo' in p['name'].lower()]
    counts = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    for p in products:
        c = counts[p['store']][p['type']]; c[0] += 1; c[1] += p['price']['shelf'] is not None
    kcounts = collections.defaultdict(collections.Counter)
    for p in products: kcounts[p['kind']][p['store']] += 1
    taxonomy_src = os.path.join(ROOT, 'studio-lab', 'site', 'js', 'materials-taxonomy.js')
    empty = ['rollRoofing', 'tileSlate', 'flashing', 'roofVents', 'nails', 'sealants', 'gutterSystems', 'gutterGuards']
    mapping = dict(version=1, generated=today, note='kind is the studio kind id; type/project follow materials-taxonomy.js. Status "proposed" = not in materials-taxonomy.js today (that file was not edited).',
        taxonomy=dict(file='handoffs/studio-lab/site/js/materials-taxonomy.js', sha256_16=sha(taxonomy_src), emptyTypesAtStart=empty),
        kinds={k: dict(project=v[0], type=v[1], label=v[2], status=v[3], layer=v[4], blurb=v[5], counts=dict(kcounts.get(k, {}))) for k, v in KINDS.items()},
        proposedTypes=PROPOSED_TYPES, proposedProjects=PROPOSED_PROJECTS,
        emptyTypesFilled={t: sorted({k for k, v in KINDS.items() if v[1] == t and kcounts.get(k)}) for t in empty},
        assignments=assign, changedFromStudioV2=changed, needsReview=review)
    os.makedirs(a.out, exist_ok=True)
    stores = {
        HD: dict(name='The Home Depot #4301', number='4301', city='Sioux Falls, SD (2523 S Louise Ave)', baseline='2026-11-15/16', refreshed=today if rf_doc else None,
                 status='complete listing capture; prices refreshed' if rf_doc else 'baseline only (not refreshed)',
                 notes=['Online price for store #4301 as shown by homedepot.com with the site\'s own "Shop This Store" button; Browse Only items have no price (null).',
                        'Pro and volume pricing can be lower; color variants can cost more or less than the listed color.']),
        MN: dict(name='Menards Sioux Falls West', number='3064', city='Sioux Falls, SD', baseline='2026-11-15', refreshed=None, status='PARTIAL',
                 notes=['PARTIAL: studio-catalog v2 product list (89 products, 250 of 416 product pages read before the site stopped answering).',
                        'Not refreshed: one public page load on %s returned an empty page (HTTP 200, no title, no body); stopped, no retry or workaround.' % today,
                        'Shelf price shown; the 11% mail-in rebate is store credit, not a checkout discount.']),
        MREF: dict(name='Menards (default store at capture: Council Bluffs, IA)', number=None, city='Council Bluffs, IA (not Sioux Falls)', baseline='2026-11-15/16', refreshed=None, status='PARTIAL, REFERENCE ONLY',
                   notes=['%d rows from menards_roofing_products.csv whose SKU is not already in the #3064 list (%d rows overlap by SKU and are covered by #3064).' % (len(ref), len(skipped)),
                          'Prices belong to a different store; do not quote them for Sioux Falls.']),
    }
    doc = dict(version=1, region='sioux-falls', generated=today, storeOrder=[HD, MN, MREF],
        label='Retail shelf price, {store}, as of {date}. Contractor pricing usually lower. Estimate only.',
        rules=['Prices are snapshots: re-capture before quoting.', 'A missing price is null, never 0, and carries a priceNote.',
               'Images and swatches are links to the stores; none are stored here.', 'Kinds marked proposed in mapping.json are not in materials-taxonomy.js yet.'],
        stores=stores,
        sources=dict(homedepotBaseline=dict(file='handoffs/sioux-falls-material-prices/homedepot/materials.json', sha256_16=sha(base_p)),
                     studioCatalogV2=dict(file='handoffs/sioux-falls-material-prices/studio-catalog/sioux-falls.json', sha256_16=sha(v2_p)),
                     menardsSnapshot=dict(file='handoffs/sioux-falls-material-prices/menards/menards_roofing_products.csv', sha256_16=sha(os.path.join(SRC, 'menards', 'menards_roofing_products.csv')))),
        counts={s: {t: dict(products=c[0], priced=c[1]) for t, c in sorted(tc.items())} for s, tc in counts.items()},
        products=products)
    json.dump(doc, open(os.path.join(a.out, 'products.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
    json.dump(mapping, open(os.path.join(a.out, 'mapping.json'), 'w'), indent=1, ensure_ascii=False)
    # price changes vs Nov 16 and sample re-check
    if rf_doc:
        ch = price_changes(base, rf, today); json.dump(ch, open(os.path.join(a.out, 'changes.json'), 'w'), indent=1)
    if a.pdp and a.sample:
        rc = recheck(json.load(open(a.pdp)), json.load(open(a.sample)), rf, today); json.dump(rc, open(os.path.join(a.out, 'recheck.json'), 'w'), indent=1)
    print('products', len(products), dict(collections.Counter(p['store'] for p in products)))

def price_changes(base, rf, today):
    both = [(b, rf[b['id']]) for b in base if b['id'] in rf]
    out = dict(baseline=BASE_DATE, refreshed=today, baselineProducts=len(base), refreshListed=len(rf), inBoth=len(both),
               notSeenInRefresh=[b['id'] for b in base if b['id'] not in rf], newSinceBaseline=[i for i in rf if i not in {b['id'] for b in base}])
    same = up = down = gained = lost = 0; pct = []; moves = []; per_changed = 0; by_cat = collections.defaultdict(lambda: collections.Counter())
    for b, r in both:
        o, n = b['price'], r['price']; cat = b['category'].split(' (')[0]
        if o is None and n is None: same += 1; by_cat[cat]['same'] += 1
        elif o is None: gained += 1; by_cat[cat]['newly priced'] += 1; moves.append(dict(id=b['id'], name=b['name'][:80], old=None, new=n))
        elif n is None: lost += 1; by_cat[cat]['lost price'] += 1; moves.append(dict(id=b['id'], name=b['name'][:80], old=o, new=None))
        elif abs(o - n) < 0.005: same += 1; by_cat[cat]['same'] += 1
        else:
            d = (n - o) / o * 100; pct.append(d)
            if n > o: up += 1; by_cat[cat]['up'] += 1
            else: down += 1; by_cat[cat]['down'] += 1
            moves.append(dict(id=b['id'], name=b['name'][:80], old=o, new=n, pct=round(d, 1)))
        if (b['price_per'] or '') != (r['per'] or '') and (b['price'] is not None or r['price'] is not None): per_changed += 1
    out.update(unchanged=same, up=up, down=down, newlyPriced=gained, lostPrice=lost, unitOfMeasureChanged=per_changed,
               medianPctChangeOfMoved=round(statistics.median(pct), 1) if pct else None, meanPctChangeOfMoved=round(statistics.mean(pct), 1) if pct else None,
               byCategory={k: dict(v) for k, v in sorted(by_cat.items())},
               largestIncreases=sorted([m for m in moves if m.get('pct') is not None], key=lambda m: -m['pct'])[:10],
               largestDecreases=sorted([m for m in moves if m.get('pct') is not None], key=lambda m: m['pct'])[:10])
    return out

def recheck(pdp, sample, rf, today):
    res = {r['id']: r for r in pdp['results']}
    rows = []; counts = collections.Counter(); bycat = collections.defaultdict(collections.Counter); mism = []
    for s in sample:
        r = res.get(s['id'])
        if r is None: counts['not reached'] += 1; continue
        if r.get('gone') or r.get('noData'): counts['no data from product page'] += 1; bycat[s['category']]['no data'] += 1; continue
        lst = rf.get(s['id']); lp = lst['price'] if lst else 'NOT LISTED'
        pp = r.get('price')
        if lst is None: kind = 'not in listing refresh'
        elif (lp is None and pp is None) or (lp is not None and pp is not None and abs(lp - pp) < 0.005): kind = 'match'
        else: kind = 'mismatch'
        counts[kind] += 1; bycat[s['category']][kind] += 1
        if kind != 'match': mism.append(dict(id=s['id'], category=s['category'], listing=lp, productPage=pp, baseline=s['baseline_price'], per=r.get('per'), avail=r.get('avail')))
    comparable = counts['match'] + counts['mismatch']
    disagree = [m for m in mism if m['listing'] != 'NOT LISTED' and m['listing'] is not None and m['productPage'] is not None]
    empty = [m for m in mism if m['listing'] != 'NOT LISTED' and m['productPage'] is None and not m.get('avail')]
    return dict(stopped=pdp.get('stopped'), sampleSize=len(sample), sampled=len(sample), reached=len(res), counts=dict(counts), notListedCount=sum(m['listing']=='NOT LISTED' for m in mism), notListedEqualNov16=sum(m['listing']=='NOT LISTED' and m['productPage']==m['baseline'] for m in mism), numericDisagreements=len(disagree), productPageWithoutPricing=len(empty),
                comparable=comparable, matchRate=round(counts['match'] / comparable, 4) if comparable else None,
                byCategory={k: dict(v) for k, v in sorted(bycat.items())}, mismatches=mism)

if __name__ == '__main__':
    main()
