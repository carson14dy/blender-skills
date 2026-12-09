"""Home Depot raw listing captures (hd_scrape.js) -> normalised basket products.

Usage: python3 -I normalize_hd.py <raw_dir> <store_number> <out.json>
Coverage comes from the product's own stated coverage (label text such as "33.3 sq. ft. per Bundle" or
"41.95 lin. ft."), cross-checked against Home Depot's unit price block; bundles per square is 100 / sq ft per
bundle, never an assumed 3. Items that are not in the core re-roof basket keep basket = None and are dropped.
"""
import glob, json, os, re, sys

HD = 'https://www.homedepot.com'
raw_dir, store, out = sys.argv[1:4]


def g(d, *ks, default=None):
    for k in ks:
        if not isinstance(d, dict):
            return default
        d = d.get(k)
    return d if d is not None else default


NUM = r'(\d+(?:\.\d+)?)'


def sqft_stated(label):
    m = re.search(NUM + r'\s*sq\.?\s*ft', label, re.I)
    return float(m.group(1)) if m else None


def lf_stated(label):
    m = re.search(NUM + r'\s*(?:lin\.?|linear)\s*(?:ft|feet)', label, re.I) or re.search(r'/\s*' + NUM + r'\s*LF', label)
    if m:
        return float(m.group(1))
    # last "N ft." dimension that is not square feet ("1-1/2 in. x 10 ft.")
    ms = [m for m in re.finditer(NUM + r'\s*ft\.?(?![a-z])', label, re.I) if not re.search(r'sq\.?\s*$', label[:m.start()], re.I)]
    return float(ms[-1].group(1)) if ms else None


def dims_sqft(label):
    """Roll sold by size only ("4 ft. x 250 ft.", "36 in. x 75 ft."): width x length in sq ft."""
    m = re.search(NUM + r'\s*(ft|in)\.?\s*x\s*' + NUM + r'\s*ft', label, re.I)
    if not m: return None
    w = float(m.group(1)) * (1 if m.group(2).lower() == 'ft' else 1 / 12)
    return round(w * float(m.group(3)), 2)


def classify(cat, hier, label):
    """-> (basket key, studio layer or None, studio kind)"""
    L = label.lower()
    sub = hier[-1] if hier else ''
    if cat == 'Roof Shingles':
        if re.search(r'hip\s*(and|&)\s*ridge|ridge cap|hip/ridge|ridge shingle', L): return 'hipRidge', 'ridgeCap', 'shingleCap'
        if 'starter' in L: return 'starter', 'starter', 'starter'
        if re.search(r'3[- ]?tab|three[- ]tab', L): return 'threeTab', 'covering', 'threeTab'
        if re.search(r'roll|mineral surface|sbs|cedar|shake|slate tile|clay', L) and not re.search(r'laminate|architectural|dimensional', L): return None, None, None
        return 'architecturalShingle', 'covering', 'architectural'
    if cat == 'Roof Underlayments':
        if re.search(r'chimney|crown repair|flashing tape|zero flash', L): return None, None, None
        if re.search(r'ice\s*(and|&)\s*water|peel|self[- ]adher|self[- ]adhesive|self[- ]seal|waterproof(ing)? underlayment|leak barrier|blueskin|winterguard|weatherwatch|stormguard|bituthene|modified bitumen', L): return 'iceWater', 'iceWater', 'iceWater'
        if re.search(r'tape', L): return None, None, None
        if re.search(r'synthetic|deck[- ]?defense|deck[- ]?armor|titanium|tiger ?paw|rhinoroof|rhino|feltbuster|summit|polypropylene|diamond deck|roof runner|stormguard|tyvek|breathable', L): return 'syntheticUnderlayment', 'underlayment', 'synthetic'
        if re.search(r'felt|#\s?15|#\s?30|15 lb|30 lb', L): return 'felt', 'underlayment', 'felt'
        if 'base' in L: return None, None, None
        return 'syntheticUnderlayment', 'underlayment', 'synthetic'
    if cat == 'Roof Flashing':
        if sub == 'Drip Edge Flashing': return 'dripEdge', 'dripEdge', 'rakeTrim' if 'rake' in L else 'dripEdge'
        if sub == 'Step Flashing': return 'stepFlashing', None, 'stepFlashing'
        if 'valley' in L and sub in ('Roll Flashing', 'Transition Flashing', 'Step Flashing'): return 'valley', 'valley', 'valley'
        if sub == 'Vent Pipe Flashing': return 'pipeBoot', None, 'pipeBoot'
        return None, None, None
    if cat == 'Roof Vents':
        if sub == 'Ridge Vents': return 'ridgeVent', 'ridgeVent', 'ridgeVent'
        if sub == 'Static Roof Vents' and re.search(r'box vent|slant|louver|low[- ]profile|turtle|static vent|roof louver|vented roof', L) and not re.search(r'duct|dryer|kit for|bath|hood', L): return 'boxVent', None, 'boxVent'
        return None, None, None
    if cat == 'Commercial Roofing':
        if sub == 'Roof Cement' and re.search(r'roof cement|plastic cement|flashing cement|roof patch|asphalt|wet patch|cement', L): return 'roofCement', None, 'roofCement'
        if sub == 'Roof Sealants' or (sub == 'Roof Cement' and 'seal' in L): return 'roofSealant', None, 'roofSealant'
        return None, None, None
    if cat == 'Roof Panels & Metal Roofing':
        if sub == 'Metal Roofing':
            if re.search(r'trim|ridge cap|rake|eave|drip|gable|flashing|j-channel|corner|valley|closure', L) and not re.search(r'panel', L): return 'metalTrim', None, 'metalTrim'
            return 'metalPanel', 'covering', 'panel'
        if sub == 'Panel Accessories' and re.search(r'trim|ridge|flashing|closure|drip|eave|rake|gable', L): return 'metalTrim', None, 'metalTrim'
        return None, None, None
    if cat == 'Roofing Nails':
        if 'coil' in L: return 'coilNails', None, 'coilNails'
        if 'cap' in L and 'nail' in L: return 'capNails', None, 'capNails'
        if re.search(r'roofing nail', L): return 'handNails', None, 'handNails'
        return None, None, None
    return None, None, None


rows, seen = [], set()
for f in sorted(glob.glob(os.path.join(raw_dir, '*.json'))):
    if os.path.basename(f).startswith('_'):
        continue
    d = json.load(open(f))
    cat, captured = d['name'], d.get('capturedAt')
    for p in d['items']:
        iid = p.get('itemId')
        if iid in seen:
            continue
        label = g(p, 'identifiers', 'productLabel', default='') or ''
        hier = (g(p, 'info', 'categoryHierarchy', default=[]) or [])[1:]
        basket, layer, kind = classify(cat, hier, label)
        if not basket or re.search(r'\bsample\b', label, re.I):
            continue   # samples are not roofing material
        seen.add(iid)
        pr = p.get('pricing') or {}
        unit = g(pr, 'alternate', 'unit') or {}
        value, orig = pr.get('value'), pr.get('original')
        promo = pr.get('promotion') or {}
        hidden = bool(g(p, 'info', 'hidePrice') or pr.get('mapDetail'))
        qty = instock = None
        for opt in g(p, 'fulfillment', 'fulfillmentOptions', default=[]) or []:
            for svc in opt.get('services') or []:
                for loc in svc.get('locations') or []:
                    if loc.get('locationId') == store and svc.get('type') == 'bopis':
                        inv = loc.get('inventory') or {}
                        qty, instock = inv.get('quantity'), inv.get('isInStock')
        sw = g(p, 'info', 'swatches', default=[]) or []
        sel = next((s for s in sw if s.get('isSelected')), None)
        color = sel.get('label') if sel else None
        sq = sqft_stated(label)
        lf = lf_stated(label)
        upc = unit.get('unitsPerCase')
        uom = unit.get('caseUnitOfMeasure')
        r = dict(id='hd%s-%s' % (store, iid), basket=basket, layer=layer, kind=kind, supplierStore='homedepot-' + store,
                 name=label, brand=g(p, 'identifiers', 'brandName'), model=g(p, 'identifiers', 'modelNumber'),
                 sku=g(p, 'identifiers', 'storeSkuNumber'), itemId=iid, category=cat, subcategory=' > '.join(hier),
                 url=HD + (g(p, 'identifiers', 'canonicalUrl', default='') or ''), color=color,
                 colorOptions=len(sw) or None,
                 price=None if (value is None or hidden) else dict(shelf=value, per=pr.get('unitOfMeasure') or 'each'),
                 priceNote=('price hidden (shown in cart)' if hidden else ('no online price (Browse Only: ask the store)' if value is None else None)),
                 availability=g(p, 'availabilityType', 'type'),
                 stock=dict(inStock=instock, qty=qty),
                 rating=round(float(g(p, 'reviews', 'ratingsReviews', 'averageRating', default=0) or 0), 2) or None,
                 reviews=int(g(p, 'reviews', 'ratingsReviews', 'totalReviews', default=0) or 0) or None,
                 image=((lambda im: im['url'].replace('<SIZE>', '600') if im else None)(next((i for i in (g(p, 'media', 'images', default=[]) or []) if i.get('subType') == 'PRIMARY'), None))),
                 capturedAt=captured, capturedFrom='category listing: ' + cat)
        if orig and value and orig > value:
            r['price']['was'] = orig
            r['price']['pctOff'] = promo.get('percentageOff') or round(100 * (orig - value) / orig)
            if promo.get('dates'): r['price']['saleDates'] = promo['dates']
        bulk = g(pr, 'alternate', 'bulk')
        if bulk and bulk.get('value') and r['price']:
            r['price']['bulk'] = dict(minQty=bulk.get('thresholdQuantity'), shelf=bulk['value'], perUnit=bulk.get('pricePerUnit'))
        if promo.get('description') and r['price']:
            r['price']['promo'] = promo['description']
        # ---- coverage and normalisation
        cov = {}
        if basket in ('architecturalShingle', 'threeTab', 'syntheticUnderlayment', 'felt', 'iceWater'):
            hd_sq = float(upc) if (uom == 'sq.ft.' and upc) else None
            dm = dims_sqft(label) if basket != 'architecturalShingle' and basket != 'threeTab' else None
            s = sq or dm or hd_sq
            if s:
                cov['sqft'] = s
                cov['source'] = 'label' if sq else ('label dimensions (width x length)' if dm else 'homedepot-unit-block')
                if sq and hd_sq and abs(sq - hd_sq) / sq > 0.02:
                    cov['hdUnitBlockSqft'] = hd_sq; cov['check'] = 'label vs unit block differ'
                if dm and hd_sq and abs(dm - hd_sq) / dm > 0.02:
                    cov['hdUnitBlockSqft'] = hd_sq; cov['check'] = 'label dimensions vs unit block differ'
        elif basket in ('hipRidge', 'starter', 'ridgeVent', 'dripEdge', 'valley', 'stepFlashing', 'metalTrim'):
            if lf:
                cov['lf'] = lf; cov['source'] = 'label'
            elif basket in ('hipRidge', 'starter') and uom in ('sq.ft.', 'ft.', 'lin. ft.') and upc:
                # label has no readable length (typo such as "33 in. ft."); the unit block carries the bundle's lin ft
                cov['lf'] = float(upc); cov['source'] = 'homedepot-unit-block'; cov['check'] = 'label has no lin. ft.; unit block used'
        elif basket == 'metalPanel':
            if uom == 'sq.ft.' and upc: cov['sqft'] = float(upc); cov['source'] = 'homedepot-unit-block'
            if lf: cov['pieceLengthFt'] = lf
        if cov: r['coverage'] = cov
        if r['price'] and cov:
            sh = r['price']['shelf']
            if cov.get('sqft'):
                ps = round(sh / cov['sqft'] * 100, 2)
                lo, hi = {'architecturalShingle': (60, 400), 'threeTab': (60, 400), 'syntheticUnderlayment': (3, 60), 'felt': (3, 60), 'iceWater': (20, 250)}[basket]
                if lo <= ps <= hi:
                    r['perSquare'] = ps
                    r['bundlesPerSquare'] = round(100 / cov['sqft'], 3)   # per roll for rolls
                    r['unitCount'] = 'per %s' % r['price']['per']
                    if r['price'].get('bulk'): r['bulkPerSquare'] = round(r['price']['bulk']['shelf'] / cov['sqft'] * 100, 2)
                else:
                    cov['check'] = 'implausible $/sq (%s): not normalised' % ps
                    r['flags'] = ['implausible-per-square']
            if cov.get('lf'):
                r['perLinearFt'] = round(sh / cov['lf'], 3)
        if upc and uom and basket in ('coilNails', 'capNails', 'handNails', 'roofCement', 'roofSealant', 'boxVent', 'pipeBoot'):
            r['hdUnitBlock'] = dict(value=unit.get('value'), per=uom, unitsPerCase=upc)
        rows.append(r)

json.dump(dict(store=store, rows=rows), open(out, 'w'))
import collections
print(len(rows), dict(collections.Counter(r['basket'] for r in rows)))
