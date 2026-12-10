"""Validator for handoffs/catalog-lanes/hd-mt: schema, every product mapped, no duplicate ids, prices numeric or null with a note.

Usage: python3 -I check.py            (from anywhere; reads products.json and mapping.json next to this file)
Exit code 0 = all checks pass, 1 = failures (listed).
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STORES = ['homedepot-3102', 'homedepot-3106', 'homedepot-3105']
# existing studio kinds, read from the studio taxonomy file when it is in the repo (checked read-only)
TAX = os.path.join(HERE, '..', '..', 'studio-lab', 'site', 'js', 'materials-taxonomy.js')

errs = []


def err(m):
    if len(errs) < 200:
        errs.append(m)


def main():
    prods = json.load(open(os.path.join(HERE, 'products.json')))
    mapping = json.load(open(os.path.join(HERE, 'mapping.json')))
    plist = prods['products'] if isinstance(prods, dict) else prods
    kinds = mapping['kinds']
    types = mapping['types']
    ids, itemids = set(), set()
    req = ['id', 'itemId', 'kind', 'type', 'name', 'url', 'prices']
    for p in plist:
        for k in req:
            if k not in p:
                err('%s: missing %s' % (p.get('id'), k))
        if p.get('id') in ids:
            err('duplicate id %s' % p.get('id'))
        ids.add(p.get('id'))
        if p.get('id') != 'hd-' + str(p.get('itemId')):
            err('%s: id does not match itemId' % p.get('id'))
        k = p.get('kind')
        if k not in kinds:
            err('%s: kind %r not in mapping.json' % (p.get('id'), k))
        else:
            if kinds[k]['type'] != p.get('type'):
                err('%s: type %r != mapping type %r for kind %s' % (p.get('id'), p.get('type'), kinds[k]['type'], k))
            if p.get('type') not in types:
                err('%s: type %r not in mapping.json types' % (p.get('id'), p.get('type')))
        if not p.get('url', '').startswith('https://www.homedepot.com/p/'):
            err('%s: url not a public product page' % p.get('id'))
        if p.get('image') and not p['image'].startswith('https://images.thdstatic.com/'):
            err('%s: image is not a link to the CDN' % p.get('id'))
        cov = p.get('coverage')
        if cov:
            for ck in ('sqft', 'lf'):
                if ck in cov and not (isinstance(cov[ck], (int, float)) and cov[ck] > 0):
                    err('%s: bad coverage %s' % (p.get('id'), ck))
        pr = p.get('prices') or {}
        if not pr:
            err('%s: no store prices entry' % p.get('id'))
        for sid, e in pr.items():
            if sid not in STORES:
                err('%s: unknown store %s' % (p.get('id'), sid))
            for k2 in ('price', 'unit', 'priceNote', 'availability', 'stock', 'url', 'fetched_at'):
                if k2 not in e:
                    err('%s/%s: missing %s' % (p.get('id'), sid, k2))
            v = e.get('price')
            if v is None:
                if not e.get('priceNote'):
                    err('%s/%s: null price without priceNote' % (p.get('id'), sid))
            elif not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0:
                err('%s/%s: price not a positive number: %r' % (p.get('id'), sid, v))
            elif e.get('priceNote'):
                err('%s/%s: priced but has a priceNote' % (p.get('id'), sid))
            if not re.match(r'^\d{4}-\d\d-\d\dT', str(e.get('fetched_at'))):
                err('%s/%s: fetched_at not ISO' % (p.get('id'), sid))
            if not str(e.get('url', '')).startswith('https://www.homedepot.com/p/'):
                err('%s/%s: store url not a product page' % (p.get('id'), sid))
            st = e.get('stock')
            if not isinstance(st, dict) or 'inStock' not in st or 'qty' not in st:
                err('%s/%s: stock must be {inStock, qty}' % (p.get('id'), sid))
    # mapping consistency
    for k, m in kinds.items():
        if m['type'] not in types:
            err('mapping kind %s -> unknown type %s' % (k, m['type']))
    if os.path.exists(TAX):
        tax_kinds = set()
        for lst in re.findall(r'kinds:\s*\[([^\]]*)\]', open(TAX).read()):
            tax_kinds.update(re.findall(r"'([A-Za-z]+)'", lst))
        for k, m in kinds.items():
            in_tax = k in tax_kinds
            if m.get('existing') and not in_tax:
                err('mapping says kind %s exists in the taxonomy but it is not there' % k)
            if m.get('existing') is False and in_tax:
                err('kind %s is marked proposed but already appears in the taxonomy' % k)
    if prods.get('products') is not None and prods.get('counts'):
        n = len(plist)
        if prods['counts'].get('products') != n:
            err('counts.products %s != %s' % (prods['counts'].get('products'), n))
    print('products: %d  kinds: %d  types: %d' % (len(plist), len(kinds), len(types)))
    if errs:
        print('FAIL (%d)' % len(errs))
        for e in errs:
            print(' -', e)
        return 1
    print('OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
