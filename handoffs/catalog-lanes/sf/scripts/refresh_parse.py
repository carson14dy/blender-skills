"""Parse the raw Home Depot listing JSON saved by refresh_scrape.js into one record per item (same field logic as the
original scripts/homedepot/build.py), de-duplicated across categories with the same priority order."""
import glob, json, os, sys

PRIORITY = ['Soffit', 'Fascia', 'Skylights', 'Roof_Shingles', 'Roof_Underlayments', 'Roof_Flashing', 'Roof_Panels',
            'Roll_Roofing', 'Gutter_Systems', 'Commercial_Roofing', 'Roof_Vents', 'Roofing_Tools']
HD = 'https://www.homedepot.com'

def g(d, *ks, default=None):
    for k in ks:
        if not isinstance(d, dict): return default
        d = d.get(k)
    return d if d is not None else default

def store_info(p):
    qty, instock = None, None
    for opt in g(p, 'fulfillment', 'fulfillmentOptions', default=[]) or []:
        for svc in opt.get('services') or []:
            for loc in svc.get('locations') or []:
                if loc.get('locationId') == '4301' and svc.get('type') == 'bopis':
                    inv = loc.get('inventory') or {}
                    qty, instock = inv.get('quantity'), inv.get('isInStock')
    return instock, qty

def prio(f):
    b = os.path.basename(f)
    return next((i for i, k in enumerate(PRIORITY) if b.startswith(k)), len(PRIORITY)), b

def parse(raw_dir):
    items, cats, log = {}, {}, []
    if os.path.exists(os.path.join(raw_dir, '_log.json')): log = json.load(open(os.path.join(raw_dir, '_log.json')))
    for f in sorted(glob.glob(os.path.join(raw_dir, '*.json')), key=prio):
        if os.path.basename(f).startswith('_'): continue
        d = json.load(open(f))
        cats[d['name']] = dict(total=d.get('total'), captured=len(d['items']))
        for p in d['items']:
            iid = p.get('itemId') or g(p, 'identifiers', 'itemId')
            if iid in items: continue
            pr = p.get('pricing') or {}
            unit = g(pr, 'alternate', 'unit') or {}
            instock, qty = store_info(p)
            at = p.get('availabilityType') or {}
            sw = g(p, 'info', 'swatches', default=[]) or []
            sel = next((s for s in sw if s.get('isSelected')), None)
            items[iid] = dict(id=iid, name=g(p, 'identifiers', 'productLabel', default=''), brand=g(p, 'identifiers', 'brandName', default=''),
                category=d['name'].split(':')[0], price=pr.get('value'), per=pr.get('unitOfMeasure') or '',
                was=pr.get('original') if pr.get('original') and pr.get('value') and pr['original'] > pr['value'] else None,
                unit_price=unit.get('value'), unit=unit.get('caseUnitOfMeasure') or '', units_per=unit.get('unitsPerCase'),
                availability=(at.get('type') or ''), inStock=instock, qty=qty,
                hidden=bool(g(p, 'info', 'hidePrice') or pr.get('mapDetail')),
                url=HD + (g(p, 'identifiers', 'canonicalUrl', default='') or ''),
                color=sel.get('label', '') if sel else '',
                swatches=[dict(name=s.get('label'), itemId=s.get('itemId'), swatch=s.get('swatchImgUrl'), url=HD + (s.get('url') or '')) for s in sw])
    return items, cats, log

if __name__ == '__main__':
    items, cats, log = parse(sys.argv[1])
    json.dump(dict(items=items, categories=cats), open(sys.argv[2], 'w'))
    print(len(items), 'items')
