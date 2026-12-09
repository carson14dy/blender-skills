"""prices/prices.json (+ the Sioux Falls HD record shapes for colors) -> site/catalog/suppliers/missoula-products.json

The priced materials list reads this file instead of the Sioux Falls snapshots. One product record per Home Depot item,
with a `prices` map for the three Montana stores (so the file stays small); supplier-products.js expands it to one record
per store at load. Colors, render recipes and sizes are reused from the Sioux Falls Home Depot records by item number
(Home Depot item numbers are national); no Sioux Falls PRICE, stock or store field is copied. Products with no sampled
colors draw in neutral gray ("color not sampled").

Also writes `suggested`: the default basket per slot. Each slot starts from the old suggested Home Depot product; if Home Depot
Missoula carries it with an online price that is an exact match, otherwise the closest priced equivalent (same type, similar
coverage, same brand and color family first) marked substitute with the reason.

Run from handoffs/suppliers-mt:  python3 -I scripts/prices/build_site_catalog.py
"""
import json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SITE = os.path.join(ROOT, '..', 'studio-lab', 'site', 'catalog', 'suppliers')
OUT = os.path.join(SITE, 'missoula-products.json')
# the Sioux Falls studio catalog, kept in handoffs/: read for colors, sizes and render recipes only, never for prices
SF_CATALOG = os.environ.get('SF_CATALOG') or os.path.join(ROOT, '..', 'sioux-falls-material-prices', 'studio-catalog', 'sioux-falls.json')

d = json.load(open(os.path.join(ROOT, 'prices', 'prices.json')))
sf = {p['itemId']: p for p in json.load(open(SF_CATALOG))['products'] if p['store'] == 'homedepot-4301'}

STORES = ['homedepot-3102', 'homedepot-3106', 'homedepot-3105']
LAYER = {  # basket -> (layer, kind)
    'architecturalShingle': ('covering', 'architectural'), 'hipRidge': ('ridgeCap', 'shingleCap'), 'starter': ('starter', 'starter'),
    'syntheticUnderlayment': ('underlayment', 'synthetic'), 'felt': ('underlayment', 'felt'), 'iceWater': ('iceWater', 'iceWater'),
    'dripEdge': ('dripEdge', 'dripEdge'), 'valley': ('valley', 'valley'), 'ridgeVent': ('ridgeVent', 'ridgeVent'), 'metalPanel': ('covering', 'panel'),
}
KEEP_FROM_SF = ('layer', 'kind', 'edge', 'size', 'colors', 'hex', 'palette', 'colorSource', 'colorCheck', 'pbr', 'image', 'sku')
PER = {'linear feet': 'roll', 'package': 'each', 'set': 'each'}


def base_record(r):
    layer, kind = LAYER[r['basket']]
    s = sf.get(r['itemId'])
    if r['basket'] == 'dripEdge' and 'rake' in r['name'].lower(): kind = 'rakeTrim'
    if s:
        if r['basket'] == 'metalPanel' and s['kind'] not in ('panel', 'corrugated', 'proRib', 'standingSeam', 'stoneCoated'): return None
        layer, kind = s['layer'], s['kind']
    elif r['basket'] == 'metalPanel':
        return None  # an unsampled metal panel has no render recipe: left out
    p = {'id': 'hd-' + r['itemId'], 'itemId': r['itemId'], 'layer': layer, 'kind': kind, 'name': r['name'], 'brand': r.get('brand'), 'url': r['url']}
    if r.get('color'): p['color'] = r['color']
    if r.get('image'): p['image'] = r['image']
    if s:
        for k in KEEP_FROM_SF:
            if k in s and k != 'image' or (k == 'image' and 'image' not in p and k in s): p[k] = s[k]
    c = r.get('coverage') or {}
    if c.get('sqft'): p['coverage'] = {'sqft': c['sqft']}
    elif c.get('lf') and layer in ('ridgeCap', 'starter'): p['coverage'] = {'lf': c['lf']}
    if layer in ('dripEdge', 'valley', 'ridgeVent'):
        if c.get('lf'): p['pieceFt'] = c['lf']
        elif s and s.get('pieceFt'): p['pieceFt'] = s['pieceFt']
        else:  # a length given in inches, e.g. "11 in. x 240 in. ridge vent"
            m = re.findall(r'x\s*(\d+(?:\.\d+)?)\s*in\b', r['name'], re.I)
            if m and float(m[-1]) >= 36: p['pieceFt'] = round(float(m[-1]) / 12, 2)
    if r['basket'] == 'metalPanel' and c.get('sqft'): p['coverage'] = {'sqft': c['sqft'], 'basis': 'net'}
    if 'coverage' not in p and s and s.get('coverage'): p['coverage'] = dict(s['coverage'])  # product data (sq ft or lin ft per unit), same item number
    p.setdefault('size', {}) if False else None
    return p


def store_price(r):
    pr = r.get('price') or {}
    per = pr.get('per') or 'each'
    per = PER.get(per, per)
    if r['basket'] in ('architecturalShingle', 'hipRidge'): per = 'bundle'
    e = {'per': per, 'fa': (r.get('fetched_at') or '')[:10], 'av': r.get('availability'), 'st': r.get('stock')}
    if pr.get('shelf') is not None: e['shelf'] = pr['shelf']
    if pr.get('was'): e['was'] = pr['was']
    if pr.get('bulk'): e['bulk'] = {'q': pr['bulk']['minQty'], 'p': pr['bulk']['shelf']}
    if r.get('verify'): e['ver'] = r['verify']['result']
    return e


products = {}
for r in d['products']:
    if r['store'] not in STORES or r['basket'] not in LAYER or (r.get('flags') and 'implausible-per-square' in r['flags']): continue
    if 'pallet' in ((r.get('price') or {}).get('per') or ''): continue
    b = products.get(r['itemId'])
    if b is None:
        rec = base_record(r)
        if rec is None: continue
        b = products[r['itemId']] = rec
        b['prices'] = {}
    st = store_price(r)
    if not st['st'] or st['st'].get('inStock') is None and st['st'].get('qty') is None: st.pop('st')
    b['prices'][r['store']] = st
    if r['basket'] == 'metalPanel' and 'pieceLengthFt' in (r.get('coverage') or {}) and 'coverage' not in b: pass

# drop products none of the stores prices or lists with coverage we cannot use? keep unpriced (Browse Only): the list says "No online price"
plist = sorted(products.values(), key=lambda p: (p['layer'], p['kind'], p['id']))

# ---------------------------------------------------------------- suggested basket (exact or substitute)
OLD = {'covering': '309755006', 'ridgeCap': '206593176', 'starter': '202052408', 'underlayment': '340399395', 'iceWater': '100083275', 'dripEdge': '100087282', 'ridgeVent': '316349297', 'valley': '100096067'}
OLD_COLOR = {'covering': 'Charcoal'}
DARK = {'charcoal', 'black', 'onyx', 'midnight', 'shadow', 'pewter', 'slate'}


def toks(s):
    return set(re.findall(r'[a-z0-9]+', re.sub(r'\(.*?\)', ' ', (s or '').lower()))) - {'in', 'ft', 'x', 'the', 'and', 'with', 'roofing', 'roof', 'sq', 'lin'}


MATERIALS = {'aluminum', 'galvanized', 'steel', 'vinyl', 'copper', 'galvalume'}


def key_of(name):
    return re.sub(r'[^a-z0-9]', '', re.sub(r'\(.*?\)', '', (name or '').lower()))[:45]


def cov_of(p):
    c = p.get('coverage') or {}
    return c.get('sqft') or c.get('lf') or p.get('pieceFt')


def score(old, p):
    s = 0.0
    a, b = toks(old['name']), toks(p['name'])
    s += 4 * len(a & b) / max(1, len(a | b))
    if MATERIALS & a and MATERIALS & b and (MATERIALS & a) & (MATERIALS & b): s += 2
    if (old.get('brand') or '').lower() == (p.get('brand') or '').lower(): s += 2
    if old.get('color') and p.get('color') and (set(old['color'].lower().split()) & set(p['color'].lower().split()) or (DARK & set(old['color'].lower().split()) and DARK & set(p['color'].lower().split()))): s += 1.5
    c0, c1 = cov_of(old), cov_of(p)
    if c0 and c1: s += (0.8 if (old.get('pieceFt') and not (old.get('coverage') or {}).get('lf')) else 3) * max(0, 1 - abs(c0 - c1) / c0)
    return s


suggested, report = {}, {}
for store in STORES:
    suggested[store] = {}
    for slot, iid in OLD.items():
        old = sf[iid]
        old_rec = {'name': old['name'], 'brand': old.get('brand'), 'color': old.get('color') or OLD_COLOR.get(slot), 'coverage': old.get('coverage'), 'pieceFt': old.get('pieceFt'), 'kind': old['kind']}
        here = products.get(iid) or next((q for q in plist if q['layer'] == slot and key_of(q['name']) == key_of(old['name'])), None)
        pr = here and here['prices'].get(store)
        if pr and pr.get('shelf') is not None:
            suggested[store][slot] = {'id': here['id'], 'exact': True}
            report.setdefault(store, {})[slot] = 'exact'
            continue
        cands = [p for p in plist if p['layer'] == slot and p['kind'] == ('architectural' if slot == 'covering' else p['kind'])
                 and (p['prices'].get(store) or {}).get('shelf') is not None and p['kind'] in ({'covering': ['architectural'], 'ridgeCap': ['shingleCap'], 'dripEdge': ['dripEdge'], 'underlayment': ['synthetic'], 'iceWater': ['iceWater']}.get(slot, [p['kind']]))]
        if not cands:
            suggested[store][slot] = {'id': None, 'exact': False}; report.setdefault(store, {})[slot] = 'none'; continue
        best = max(cands, key=lambda p: (score(old_rec, p), -(p['prices'][store]['shelf'])))
        nm = re.sub(r'\s*\(.*$', '', old['name']).strip()[:80]
        why = ('%s has no online price at this Home Depot (Browse Only)' % nm) if here else ('%s is not on this Home Depot\'s site' % nm)
        suggested[store][slot] = {'id': best['id'], 'exact': False, 'sub': {'for': old['name'], 'why': why + ': closest priced product of the same type and similar coverage.'}}
        report.setdefault(store, {})[slot] = 'substitute'

# Owner rule (2026-12-09): the default shingle is the least expensive priced architectural shingle at each store, by $ per
# square from the stated coverage. Ties: in stock first, then a dark colour (closest to the old Charcoal look), then most stock.
for store in STORES:
    arch = []
    for p in plist:
        pr = p['prices'].get(store) or {}
        cov = (p.get('coverage') or {}).get('sqft')
        if p['kind'] != 'architectural' or pr.get('shelf') is None or not cov: continue
        st = pr.get('st') or {}
        dark = bool(DARK & set(re.findall(r'[a-z]+', ((p.get('color') or '') + ' ' + p['name']).lower())))
        arch.append((round(pr['shelf'] / cov * 100, 2), not st.get('inStock'), not dark, -(st.get('qty') or 0), p['name'], p))
    if arch:
        best = min(arch, key=lambda r: r[:5])[-1]
        suggested[store]['covering'] = {'id': best['id'], 'exact': False, 'rule': 'cheapest'}
        report[store]['covering'] = 'cheapest'

# Owner rule (2026-12-09): drip edge is aluminum. When no aluminum drip edge has an online price at a store (all are
# Browse Only in Dec 2026), the closest priced metal: galvanized steel drip edge, marked substitute with the reason. Never
# vinyl. Ranking: aluminum first, then in stock, then a white or unpainted finish, then lowest $ per foot.
DRIP = re.compile(r'drip edge|eave drip', re.I)
for store in STORES:
    cands, alu_listed = [], False
    for p in plist:
        if p['layer'] != 'dripEdge' or p['kind'] != 'dripEdge' or not DRIP.search(p['name']) or re.search(r'vinyl|vent pipe', p['name'], re.I): continue
        alu = bool(re.search(r'alumin', p['name'], re.I))
        alu_listed |= alu
        pr = p['prices'].get(store) or {}
        if pr.get('shelf') is None or not p.get('pieceFt') or not (alu or re.search(r'galvaniz|steel', p['name'], re.I)): continue
        if pr['shelf'] / p['pieceFt'] > 3: continue  # plausibility: standard drip edge is about $0.50-2.50 per foot (drops imported specialty trim)
        neutral = bool(re.search(r'\bwhite\b', p['name'], re.I)) or not re.search(r'\bin \w+|black|brown|gray|grey', p['name'], re.I)
        cands.append((not alu, not (pr.get('st') or {}).get('inStock'), not neutral, round(pr['shelf'] / p['pieceFt'], 4), p['name'], p))
    if not cands: continue
    best = min(cands, key=lambda r: r[:5])
    if not best[0]:
        suggested[store]['dripEdge'] = {'id': best[-1]['id'], 'exact': False, 'rule': 'aluminum'}
        report[store]['dripEdge'] = 'aluminum'
    else:
        why = 'Aluminum drip edge has no online price at this Home Depot (Browse Only)' if alu_listed else 'This Home Depot lists no aluminum drip edge'
        suggested[store]['dripEdge'] = {'id': best[-1]['id'], 'exact': False, 'rule': 'aluminumFallback',
                                        'sub': {'for': 'Aluminum drip edge', 'why': why + ': galvanized steel drip edge, the closest priced metal.'}}
        report[store]['dripEdge'] = 'substitute (galvanized steel)'

# Owner rule (2026-12-09): hip and ridge cap and starter match the default shingle's brand (manufacturer system warranty).
# Ridge cap: same colour as the shingle first, then in stock, then lowest $ per foot. Starter: in stock, then lowest $ per foot.
# A store with no priced same-brand product keeps the closest-match default above.
byid = {p['id']: p for p in plist}
for store in STORES:
    cov = suggested[store].get('covering') or {}
    shingle = byid.get(cov.get('id'))
    if not shingle or not shingle.get('brand'): continue
    brand, colour = shingle['brand'].lower(), (shingle.get('color') or '').lower()
    for slot, kind in (('ridgeCap', 'shingleCap'), ('starter', 'starter')):
        cands = []
        for p in plist:
            pr = p['prices'].get(store) or {}
            lf = (p.get('coverage') or {}).get('lf')
            if p['layer'] != slot or p['kind'] != kind or (p.get('brand') or '').lower() != brand or pr.get('shelf') is None or not lf: continue
            cap_colour = (p.get('color') or '').lower()
            # the shingle's colour field can be empty: then look for the cap's colour name in the shingle's name
            same_colour = slot == 'ridgeCap' and bool(cap_colour) and (cap_colour == colour or (not colour and cap_colour in shingle['name'].lower()))
            cands.append((not same_colour, not (pr.get('st') or {}).get('inStock'), round(pr['shelf'] / lf, 4), p['name'], p))
        if cands:
            best = min(cands, key=lambda r: r[:4])[-1]
            suggested[store][slot] = {'id': best['id'], 'exact': False, 'rule': 'brandMatch'}
            report[store][slot] = 'brandMatch'

# the old Sioux Falls default colour for the shingle was 'Charcoal'; keep the listed colour of whichever product is chosen
stores = {}
for sid in STORES:
    st = d['stores'][sid]
    stores[sid] = {'name': st['name'], 'number': st['number'], 'city': st['city'], 'address': st.get('address'), 'captured': '2026-12-08', 'rechecked': '2026-12-09'}
# nail reference prices (the list's Fasteners line is a typed amount; these are hints the person can use): $ per 1,000 coil roofing nails
nails = {}
for sid in STORES:
    cand = []
    for r in d['products']:
        if r['store'] != sid or r['basket'] != 'coilNails' or not r.get('price') or 'stainless' in r['name'].lower() or not re.search(r'1-1/4 in', r['name']): continue  # 1-1/4 in. is the usual shingle length
        u = r.get('hdUnitBlock') or {}
        if u.get('per') == '100 units' and u.get('value') and (r['price'].get('per') in ('each', 'package')):
            cand.append((round(u['value'] * 10, 2), r))
    if cand:
        v, r = min(cand, key=lambda x: x[0])
        nails[sid] = {'name': re.sub(r'\s+', ' ', r['name'])[:90], 'per1000': v, 'box': r['price']['shelf'], 'url': r['url'], 'fa': (r.get('fetched_at') or '')[:10], 'kind': 'shelf'}
for r in d['products']:
    if r['store'] == 'murdochs-online' and r['basket'] == 'coilNails' and r.get('perUnit'):
        nails['murdochs-online'] = {'name': r['name'], 'per1000': round(r['perUnit'] * 1000, 2), 'box': r['price']['shelf'], 'url': r['url'], 'fa': (r.get('fetched_at') or '')[:10], 'kind': 'online'}

out = {'version': 3, 'region': 'missoula', 'generated': d['generated'], 'storeOrder': STORES,
       'label': 'Retail shelf price, {store}, as of {date}. Contractor pricing usually lower. Estimate only.',
       'stores': stores, 'suggested': suggested, 'nails': nails, 'products': plist}
json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
json.dump(report, open(os.path.join(ROOT, 'prices', 'list-mapping.json'), 'w'), indent=1)
print(os.path.getsize(OUT) // 1024, 'KB', len(plist), 'products', report)
