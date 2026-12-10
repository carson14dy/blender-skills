"""Raw Home Depot listing captures (hd_scrape.js, one dir per store) -> products.json + mapping.json inputs.

Usage: python3 -I normalize.py <raw_root> <out_dir>
  raw_root holds hd-3102/, hd-3106/, hd-3105/ (each: one <Category>.json per captured category + _log.json).

One product record per Home Depot item number (item numbers are national); per-store prices live in `prices`.
Classification (kind/type) is in classify.py so the mapping can be reviewed on its own.
"""
import collections, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from classify import classify, KINDS  # noqa: E402

HD = 'https://www.homedepot.com'
STORES = {'homedepot-3102': '3102', 'homedepot-3106': '3106', 'homedepot-3105': '3105'}
NUM = r'(\d+(?:\.\d+)?)'


def g(d, *ks, default=None):
    for k in ks:
        if not isinstance(d, dict):
            return default
        d = d.get(k)
    return d if d is not None else default


def sqft_stated(label):
    m = re.search(NUM + r'\s*sq\.?\s*ft', label, re.I)
    return float(m.group(1)) if m else None


def lf_stated(label):
    m = re.search(NUM + r'\s*(?:lin\.?|linear)\s*(?:ft|feet)', label, re.I)
    if m:
        return float(m.group(1))
    ms = [m for m in re.finditer(NUM + r'\s*ft\.?(?![a-z])', label, re.I) if not re.search(r'sq\.?\s*$', label[:m.start()], re.I)]
    return float(ms[-1].group(1)) if ms else None


def dims_sqft(label):
    m = re.search(NUM + r'\s*(ft|in)\.?\s*x\s*' + NUM + r'\s*ft', label, re.I)
    if not m:
        return None
    w = float(m.group(1)) * (1 if m.group(2).lower() == 'ft' else 1 / 12)
    return round(w * float(m.group(3)), 2)


def primary_image(p):
    im = next((i for i in (g(p, 'media', 'images', default=[]) or []) if i.get('subType') == 'PRIMARY'), None)
    return im['url'].replace('<SIZE>', '600') if im and im.get('url') else None


def store_entry(p, store_num, captured):
    pr = p.get('pricing') or {}
    value, orig = pr.get('value'), pr.get('original')
    hidden = bool(g(p, 'info', 'hidePrice') or pr.get('mapDetail'))
    avail = g(p, 'availabilityType', 'type')
    qty = instock = None
    for opt in g(p, 'fulfillment', 'fulfillmentOptions', default=[]) or []:
        for svc in opt.get('services') or []:
            for loc in svc.get('locations') or []:
                if loc.get('locationId') == store_num and svc.get('type') == 'bopis':
                    inv = loc.get('inventory') or {}
                    qty, instock = inv.get('quantity'), inv.get('isInStock')
    note = None
    if hidden:
        price, note = None, 'price hidden on the listing (shown in cart or by the store)'
    elif value is None:
        price = None
        note = 'no online price (%s)' % (avail or 'no availability shown') + (': ask the store' if avail in ('Browse Only', 'Store Only') else '')
    else:
        price = value
    e = dict(price=price, unit=pr.get('unitOfMeasure') or 'each', priceNote=note, availability=avail,
             stock=dict(inStock=instock, qty=qty),
             url=HD + (g(p, 'identifiers', 'canonicalUrl', default='') or ''), fetched_at=captured)
    if price is not None and orig and orig > price:
        e['was'] = orig
    bulk = g(pr, 'alternate', 'bulk')
    if price is not None and bulk and bulk.get('value'):
        e['bulk'] = dict(minQty=bulk.get('thresholdQuantity'), price=bulk['value'])
    ub = g(pr, 'alternate', 'unit') or {}
    if price is not None and ub.get('value') and ub.get('unitsPerCase'):
        e['unitBlock'] = dict(value=ub['value'], per=ub.get('caseUnitOfMeasure'), unitsPerCase=ub['unitsPerCase'])
    return e


def coverage(label, kind, p):
    """Stated coverage only: sq ft / lin ft from the label, cross-checked with Home Depot's own unit block."""
    pr = p.get('pricing') or {}
    ub = g(pr, 'alternate', 'unit') or {}
    upc, uom = ub.get('unitsPerCase'), ub.get('caseUnitOfMeasure')
    cov = {}
    sq = sqft_stated(label)
    if KINDS[kind].get('cov') == 'sqft':
        s = sq or dims_sqft(label) or (float(upc) if uom == 'sq.ft.' and upc else None)
        if s:
            cov = {'sqft': s, 'source': 'label' if sq else ('label dimensions' if dims_sqft(label) else 'homedepot-unit-block')}
    elif KINDS[kind].get('cov') == 'lf':
        lf = lf_stated(label)
        if lf:
            cov = {'lf': lf, 'source': 'label'}
        elif uom in ('ft.', 'lin. ft.') and upc:
            cov = {'lf': float(upc), 'source': 'homedepot-unit-block'}
    return cov


PRIORITY = ['Roof Shingles', 'Roof Underlayments', 'Roll Roofing', 'Roof Flashing', 'Roof Panels & Metal Roofing',
            'Commercial Roofing (coatings, sealants, cement)', 'Roofing Nails', 'Skylights', 'Soffit', 'Fascia', 'Roof Vents',
            'Gutter Systems: Gutters', 'Gutter Systems: Downspouts', 'Gutter Systems: Guards & Strainers', 'Gutter Systems: Hardware',
            'Gutter Systems: Fittings', 'Gutter Systems: Splash Blocks', 'Gutter Systems: Tools', 'Gutter Systems: Sealants',
            'Gutter Systems', 'Roofing Tools']


def load_store(raw_dir, store_num):
    out = {}
    for f in sorted(glob.glob(os.path.join(raw_dir, '*.json'))):
        if os.path.basename(f).startswith('_'):
            continue
        d = json.load(open(f))
        for p in d['items']:
            iid = p.get('itemId')
            if not iid:
                continue
            rec = out.setdefault(iid, dict(p=p, cats=[], captured=d.get('capturedAt')))
            if d['name'] not in rec['cats']:
                rec['cats'].append(d['name'])
    for rec in out.values():
        rec['cats'].sort(key=lambda c: PRIORITY.index(c) if c in PRIORITY else 99)
    return out


def main(raw_root, out_dir):
    import datetime
    from classify import exclusion_reason, NEW_TYPES, NEW_PROJECTS
    stores, items, excluded, unclassified = {}, {}, {}, {}
    cap_info = {}
    for sid, num in STORES.items():
        d = os.path.join(raw_root, 'hd-' + num)
        stores[sid] = load_store(d, num) if os.path.isdir(d) else {}
        lg = os.path.join(d, '_log.json')
        if os.path.exists(lg):
            cap_info[sid] = [x for x in json.load(open(lg)) if 'name' in x]
    for sid, num in STORES.items():
        for iid, rec in stores[sid].items():
            p = rec['p']
            label = g(p, 'identifiers', 'productLabel', default='') or ''
            hier = (g(p, 'info', 'categoryHierarchy', default=[]) or [])
            kind = classify(rec['cats'], hier, label)
            if kind is None:
                why = exclusion_reason(rec['cats'], hier, label)
                if why:
                    excluded.setdefault(iid, dict(itemId=iid, name=label, reason=why, listedIn=rec['cats'], stores=[]))['stores'].append(sid)
                else:
                    unclassified.setdefault(iid, dict(itemId=iid, name=label, listedIn=rec['cats'], stores=[]))['stores'].append(sid)
                continue
            prod = items.get(iid)
            if prod is None:
                sw = g(p, 'info', 'swatches', default=[]) or []
                sel = next((s for s in sw if s.get('isSelected')), None)
                prod = dict(id='hd-' + iid, itemId=iid, layer=KINDS[kind].get('layer'), kind=kind, type=KINDS[kind]['type'],
                            project=KINDS[kind]['project'], name=label, brand=g(p, 'identifiers', 'brandName'),
                            model=g(p, 'identifiers', 'modelNumber'), sku=g(p, 'identifiers', 'storeSkuNumber'),
                            url=HD + (g(p, 'identifiers', 'canonicalUrl', default='') or ''),
                            category=rec['cats'][0], subcategory=' > '.join(hier[1:]), alsoListedIn=rec['cats'][1:],
                            color=sel.get('label') if sel else None, image=primary_image(p),
                            rating=round(float(g(p, 'reviews', 'ratingsReviews', 'averageRating', default=0) or 0), 2) or None,
                            reviews=int(g(p, 'reviews', 'ratingsReviews', 'totalReviews', default=0) or 0) or None,
                            prices={})
                if len(sw) > 1:
                    prod['colors'] = [dict(name=s.get('label'), itemId=s.get('itemId'), swatch=s.get('swatchImgUrl')) for s in sw]
                cov = coverage(label, kind, p)
                if cov:
                    prod['coverage'] = cov
                    if kind in ('metalCap', 'dripEdge', 'rakeTrim', 'valley', 'ridgeVent', 'gutterApron') and cov.get('lf'):
                        prod['pieceFt'] = cov['lf']
                items[iid] = prod
            if sid not in prod['prices']:
                prod['prices'][sid] = store_entry(p, num, rec['captured'])
    products = sorted(items.values(), key=lambda x: (x['project'], x['type'], x['kind'], x['name'], x['itemId']))
    os.makedirs(out_dir, exist_ok=True)
    per_type = collections.OrderedDict()
    for sid in STORES:
        for p in products:
            e = p['prices'].get(sid)
            if not e:
                continue
            t = per_type.setdefault(p['type'], {s: dict(listed=0, priced=0) for s in STORES})
            t[sid]['listed'] += 1
            if e['price'] is not None:
                t[sid]['priced'] += 1
    kinds_used = sorted({p['kind'] for p in products})
    mapping = dict(
        version=1, generated=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        note='kind -> studio type. existing:true kinds are already in handoffs/studio-lab/site/js/materials-taxonomy.js; existing:false are PROPOSED here (the taxonomy file is not edited).',
        kinds={k: dict(type=v['type'], project=v['project'], layer=v['layer'], existing=v['existing'], proposed=not v['existing'], coverage=v['cov']) for k, v in KINDS.items() if k in kinds_used},
        types={}, projects={},
        excludedRules='products dropped as not roofing material are listed with a reason in excluded.json')
    taxonomy_types = {'architectural', 'threeTab', 'ribbed', 'corrugated', 'standingSeam', 'stoneCoated', 'cedar', 'rollRoofing', 'tileSlate',
                      'hipRidge', 'metalCap', 'starter', 'dripEdge', 'valley', 'ridgeVent', 'flashing', 'roofVents', 'nails', 'sealants',
                      'synthetic', 'felt', 'iceWater', 'flashingTape', 'gutterApron', 'gutterSystems', 'gutterGuards'}
    for k in mapping['kinds'].values():
        t = k['type']
        mapping['types'][t] = dict(existingType=t in taxonomy_types, **(NEW_TYPES.get(t, {})))
    for t in NEW_TYPES:
        if t in mapping['types']:
            mapping['projects'][NEW_TYPES[t]['project']] = NEW_PROJECTS[NEW_TYPES[t]['project']]
    counts = dict(products=len(products), perStore={sid: sum(1 for p in products if sid in p['prices']) for sid in STORES},
                  pricedPerStore={sid: sum(1 for p in products if p['prices'].get(sid, {}).get('price') is not None) for sid in STORES},
                  excluded=len(excluded), unclassified=len(unclassified))
    out = dict(version=1, generated=mapping['generated'], source='homedepot.com, store chosen with the site\'s own Shop This Store button',
               stores={'homedepot-3102': 'The Home Depot #3102, Missoula MT', 'homedepot-3106': 'The Home Depot #3106, Helena MT',
                       'homedepot-3105': 'The Home Depot #3105, Kalispell MT'},
               counts=counts, perType=per_type, products=products)
    json.dump(out, open(os.path.join(out_dir, 'products.json'), 'w'), separators=(',', ':'))
    json.dump(mapping, open(os.path.join(out_dir, 'mapping.json'), 'w'), indent=1)
    json.dump(dict(excluded=list(excluded.values()), unclassified=list(unclassified.values()), captures=cap_info),
              open(os.path.join(out_dir, 'excluded.json'), 'w'), indent=0)
    print(counts)
    print(json.dumps(per_type))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
