"""prices/prices.json -> handoffs/studio-lab/site/catalog/suppliers/missoula-prices.json (compact, for the lab page).

Per public store and basket line: the cheapest priced product, the most-reviewed one, the cheapest one in stock at the
store, and (when the cheapest has no brand) the cheapest branded one. Every supplier gets a pricing status and a badge,
never a blank. Run from handoffs/suppliers-mt:  python3 -I scripts/prices/build_site_prices.py
"""
import json, os, re, statistics

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, '..', 'studio-lab', 'site', 'catalog', 'suppliers', 'missoula-prices.json')
d = json.load(open(os.path.join(ROOT, 'prices', 'prices.json')))

BASKET = [
    # key, label, kind (area = $/sq, linear = $/ft, each), short unit label, studio slot
    ('architecturalShingle', 'Architectural shingles', 'area', 'bundle'),
    ('threeTab', '3-tab shingles', 'area', 'bundle'),
    ('hipRidge', 'Hip and ridge cap', 'linear', 'bundle'),
    ('starter', 'Starter strip', 'linear', 'bundle'),
    ('syntheticUnderlayment', 'Synthetic underlayment', 'area', 'roll'),
    ('felt', '#15 / #30 felt', 'area', 'roll'),
    ('iceWater', 'Ice and water shield', 'area', 'roll'),
    ('dripEdge', 'Drip edge (eave and rake)', 'linear', 'piece'),
    ('stepFlashing', 'Step flashing', 'each', 'piece'),
    ('valley', 'Valley flashing', 'linear', 'piece'),
    ('pipeBoot', 'Pipe boots', 'each', 'each'),
    ('ridgeVent', 'Ridge vent', 'linear', 'piece'),
    ('boxVent', 'Box vents', 'each', 'each'),
    ('coilNails', 'Roofing coil nails', 'unit', 'box'),
    ('capNails', 'Cap nails', 'unit', 'box'),
    ('roofCement', 'Roof cement and patch', 'each', 'tube'),
    ('roofSealant', 'Roof sealant', 'each', 'tube'),
    ('metalPanel', 'Metal roofing panels', 'each', 'panel'),
    ('metalTrim', 'Metal trim', 'each', 'piece'),
    ('metalFasteners', 'Metal-roof screws', 'each', 'box'),
]
KIND = {k: kind for k, _, kind, _ in BASKET}


MARKETPLACE = {'wellco', 'laybus', 'thanaddo', 'garvee', 'maocao hoom', 'clihome', 'arvella deynor inc', 'iminuo', 'vevor', 'skyshalo', 'ejoy', 'unbranded'}
NEEDS_BRAND = {'iceWater', 'syntheticUnderlayment', 'felt', 'hipRidge', 'starter', 'ridgeVent', 'roofSealant', 'architecturalShingle', 'threeTab'}


def noname(p):
    """No recognised manufacturer: a marketplace seller brand, 'Unbranded', or no brand on a line where makers are always named."""
    b = (p.get('brand') or '').strip().lower()
    return b in MARKETPLACE or (not b and p['basket'] in NEEDS_BRAND)


def fdate(s):
    return (s or '')[:10]


def unit_value(p):
    """HD's own unit price for nails: dollars per 1,000 where it gives '100 units'."""
    u = p.get('hdUnitBlock') or {}
    if u.get('per') == '100 units' and u.get('value') is not None:
        return round(u['value'] * 10, 2)
    return None


def key(p, kind):
    if kind == 'area': return p.get('perSquare')
    if kind == 'linear': return p.get('perLinearFt')
    if kind == 'unit': return unit_value(p)
    return p['price']['shelf']


def stock_code(p):
    s = p.get('stock') or {}
    if s.get('inStock') is True: return 'in'
    if s.get('inStock') is False: return 'out'
    a = (p.get('availability') or '')
    if a in ('Store Only', 'In-Store Only'): return 'store'
    if a in ('Browse Only',): return 'browse'
    return None


def compact(p, role, kind):
    pr = p['price']
    r = {'n': re.sub(r'\s+', ' ', p['name']).strip()[:100], 'b': p.get('brand') or None, 'p': pr['shelf'], 'per': pr.get('per'), 'role': role,
         'u': p.get('url'), 'fa': fdate(p.get('fetched_at'))}
    if pr.get('was'): r['w'] = pr['was']
    c = p.get('coverage') or {}
    if c.get('sqft'): r['cov'] = c['sqft']
    if c.get('lf'): r['lf'] = c['lf']
    if p.get('perSquare') is not None: r['ps'] = p['perSquare']
    if p.get('perLinearFt') is not None: r['plf'] = p['perLinearFt']
    if p.get('bundlesPerSquare'): r['bps'] = p['bundlesPerSquare']
    b = pr.get('bulk')
    if b:
        r['bulk'] = {'q': b['minQty'], 'p': b['shelf']}
        if p.get('bulkPerSquare') is not None: r['bulk']['ps'] = p['bulkPerSquare']
    uv = unit_value(p)
    if uv is not None: r['p1000'] = uv
    sc = stock_code(p)
    if sc: r['st'] = sc
    q = (p.get('stock') or {}).get('qty')
    if q: r['q'] = q
    if noname(p): r['ub'] = 1
    if p.get('reviews'): r['rv'] = p['reviews']
    if (p.get('verify') or {}).get('result') in ('match', 'mismatch'): r['ver'] = p['verify']['result']
    return r


def eligible(p, kind):
    if not p.get('price') or p.get('flags'): return False
    if 'pallet' in (p['price'].get('per') or '') or 'set' == (p['price'].get('per') or ''): return False
    if re.search(r'\(\d+[- ]?pack\)|\b\d+-Pack\b', p['name']) and kind in ('unit',): return False
    return key(p, kind) is not None


lines = {}
for sid, st in d['stores'].items():
    rows = [p for p in d['products'] if p['store'] == sid]
    lines[sid] = {}
    for bk, label, kind, unit in BASKET:
        xs = [p for p in rows if p['basket'] == bk]
        el = [p for p in xs if eligible(p, kind)]
        total, priced = len(xs), sum(1 for p in xs if p.get('price'))
        if not xs: continue
        entry = {'n': total, 'priced': priced, 'rows': []}
        if el:
            el.sort(key=lambda p: (key(p, kind), p['name']))
            cheapest = el[0]
            chosen = [(cheapest, 'cheapest')]
            if noname(cheapest):
                br = next((p for p in el if not noname(p)), None)
                if br: chosen.append((br, 'branded'))
            rev = max(el, key=lambda p: ((p.get('reviews') or 0), -key(p, kind)))
            if (rev.get('reviews') or 0) > 0 and rev is not cheapest and all(rev is not c for c, _ in chosen):
                chosen.append((rev, 'popular'))
            ins = next((p for p in el if (p.get('stock') or {}).get('inStock') is True), None)
            if ins and all(ins is not c for c, _ in chosen):
                chosen.append((ins, 'instock'))
            entry['rows'] = [compact(p, role, kind) for p, role in chosen]
            if kind in ('area', 'linear') and len(el) > 1:
                entry['median'] = round(statistics.median(key(p, kind) for p in el), 2)
        lines[sid][bk] = entry

# store-level notes
stores = {}
for sid, st in d['stores'].items():
    rows = [p for p in d['products'] if p['store'] == sid]
    fa = sorted({fdate(p.get('fetched_at')) for p in rows if p.get('fetched_at')})
    s = {'name': st['name'], 'number': st.get('number'), 'city': st['city'], 'address': st.get('address'), 'asof': fa[0] if fa else None, 'rechecked': '2026-12-09' if sid.startswith('homedepot') else None, 'scope': 'store' if sid.startswith('homedepot') else 'online'}
    if sid.startswith('homedepot'):
        hdz = [p for p in rows if p['basket'] == 'architecturalShingle' and re.search(r'timberline hdz', p['name'], re.I) and 'sample' not in p['name'].lower()]
        s['hdz'] = {'listed': len(hdz), 'priced': sum(1 for p in hdz if p.get('price'))}
        s['notes'] = ['Online price for this store. Browse Only items show no online price: ask the store.',
                      'Pro and volume pricing can be lower. Home Depot bulk pricing starts at 39 bundles.']
    else:
        s['notes'] = ["Murdoch's online price, the same for all its stores; the page's store picker changes only pick-up stock.", "Only roofing nails, metal-roofing screws and roof sealant are sold online."]
    stores[sid] = s

BADGE = {
    'private': ('Quote only, call when you have a job', 'Prices are given by quote or to account holders.'),
    'blocked': ('Prices not online', None),
    'no-online-prices': ('Prices not online', 'Its website lists products without prices.'),
}
WHY_BLOCKED = {'lowes.com': 'Its site blocks automated price checks, so none were read.', 'tractorsupply.com': 'Its site would not load for automated price checks, so none were read.',
               'doitbest.com': 'Store prices on Do it Best member sites are off limits to automated checks (robots.txt).'}
sup = {}
for s in d['suppliers']:
    dom = re.sub(r'^www\.', '', re.match(r'https?://([^/]+)', s['website']).group(1))
    e = {'pricing': s['pricing'], 'conf': s.get('confidence'), 'fa': fdate(s.get('fetched_at')) or None}
    if s['pricing'] == 'public':
        e['store'] = s['store']
    else:
        badge, why = BADGE[s['pricing']]
        if s['pricing'] == 'blocked':
            why = next((v for k, v in WHY_BLOCKED.items() if dom.endswith(k)), 'Its site did not allow automated price checks.')
        e['badge'], e['why'] = badge, why
    sup[s['slug']] = e

out = {
    'version': 1, 'generated': d['generated'], 'region': 'missoula',
    'label': 'Retail shelf price, public website, as of {date}. Contractor or distributor pricing is usually lower.',
    'basket': [{'key': k, 'label': l, 'kind': kind, 'unit': u} for k, l, kind, u in BASKET],
    'statusCounts': d['statusCounts'], 'stores': stores, 'suppliers': sup, 'lines': lines,
    'accuracy': {'sampled': d['accuracy']['homeDepot']['sampled'], 'match': d['accuracy']['homeDepot']['result'].get('match', 0), 'mismatch': d['accuracy']['homeDepot']['result'].get('mismatch', 0), 'murdochs': d['accuracy']['murdochs'], 'checked': '2026-12-09'},
}
json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
print(os.path.getsize(OUT) // 1024, 'KB', {sid: len(v) for sid, v in lines.items()})
