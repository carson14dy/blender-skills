#!/usr/bin/env python3
"""Step 1b: merge the roofing product inventories into the supplier list and classify each supplier.

Run: python3 -I scripts/classify.py INV_DIR      (INV_DIR holds result*.json from the research helpers)
Reads : suppliers-all.json (output of build_suppliers.py), INV_DIR/result*.json, data/inventory_overrides.json (optional)
Writes: suppliers.json (total + semi + unclear), removed.json (removed, with reason), data/inventory/<slug>.json copies.

Rules (computed here, not trusted from the helpers):
  total   - all seven whole-re-roof flags are yes: shingles, ridgeCaps, underlayment, iceWater, dripEdgeFlashing, vents, nailsFasteners
  semi    - at least one roofing category (steepSlope, underlayment, metalFlashing, ventilation, fastenersSealants,
            metalRoofing, lowSlope) is yes, but not the full system
  remove  - no roofing category is yes AND the research found positive evidence they do not sell roofing
  unclear - no roofing category is yes and the research could not tell
"""
import glob, json, os, sys, collections
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
ROOFING = ['steepSlope', 'underlayment', 'metalFlashing', 'ventilation', 'fastenersSealants', 'metalRoofing', 'lowSlope']
FLAGS = ['shingles', 'ridgeCaps', 'underlayment', 'iceWater', 'dripEdgeFlashing', 'vents', 'nailsFasteners']


def yes(x):
    return str(x).lower() == 'yes'


def kinds(cat):
    return {e.get('kind') for e in (cat.get('evidence') or [])}


def classify(inv):
    cats = inv.get('categories', {})
    fr = inv.get('fullReroof', {})
    any_yes = [c for c in ROOFING if yes(cats.get(c, {}).get('status'))]
    if all(yes(fr.get(f)) for f in FLAGS):
        return 'total', []
    miss = [f for f in FLAGS if not yes(fr.get(f))]
    if any_yes:
        return 'semi', miss
    if inv.get('roofingSales') == 'does-not-sell':
        return 'remove', miss
    return 'unclear', miss


def main():
    inv_dir = sys.argv[1]
    allj = json.load(open(os.path.join(ROOT, 'suppliers-all.json')))
    inv = {}
    for fn in sorted(glob.glob(os.path.join(inv_dir, 'result*.json'))):
        for r in json.load(open(fn)):
            inv[r['slug']] = r
    # chain-catalogue re-check (owner ruling 2026-12-08): v2 records replace the first-pass record
    for fn in sorted(glob.glob(os.path.join(inv_dir, 'v2', '*.json'))):
        r = json.load(open(fn))
        inv[r['slug']] = r
    over = {}
    p = os.path.join(ROOT, 'data', 'inventory_overrides.json')
    if os.path.exists(p):
        over = json.load(open(p))
    class_over = {}
    p2 = os.path.join(ROOT, 'data', 'class_overrides.json')
    if os.path.exists(p2):
        class_over = {k: v for k, v in json.load(open(p2)).items() if isinstance(v, dict)}
    keep, removed, unverified, missing = [], [], [], []
    os.makedirs(os.path.join(ROOT, 'data', 'inventory'), exist_ok=True)
    for s in allj['suppliers']:
        r = inv.get(s['slug'])
        if not r:
            missing.append(s['slug'])
            continue
        r = dict(r, **over.get(s['slug'], {}))
        cls, miss = classify(r)
        with open(os.path.join(ROOT, 'data', 'inventory', s['slug'] + '.json'), 'w') as f:
            json.dump(r, f, indent=1, ensure_ascii=False)
        basis = collections.Counter()
        for c, v in r.get('categories', {}).items():
            if yes(v.get('status')):
                k = kinds(v)
                own = {'supplier-page', 'supplier-catalogue'} & k
                basis['own page' if own else 'manufacturer locator' if 'manufacturer-locator' in k else 'other'] += 1
        # how well the roofing "yes" answers are backed: store page > chain catalogue > search snippet only
        ev = [e for c in ROOFING for e in (r.get('categories', {}).get(c, {}).get('evidence') or [])
              if yes(r['categories'][c].get('status'))]
        solid = ('supplier-page', 'supplier-catalogue', 'manufacturer-locator')
        if any(e.get('scope') == 'store' and e.get('kind') in solid for e in ev):
            basis_, conf = 'store page', 'high'
        elif any(e.get('kind') in solid for e in ev):
            basis_, conf = 'chain catalog', 'medium'
        elif ev:
            basis_, conf = 'snippet', 'low'
        else:
            basis_, conf = None, None
        rec = dict(s)
        rec.pop('tier', None)
        rec['basis'] = basis_
        rec['classConfidence'] = conf
        rec['classNote'] = ('Low confidence: chain site unreadable by script; evidence is search-snippet text of the '
                            'store\'s own pages.') if basis_ == 'snippet' else None
        rec['class'] = cls
        rec['classBasis'] = dict(basis)
        rec['missingForTotal'] = miss if cls != 'total' else []
        rec['inventory'] = {k: {'status': v.get('status'), 'confirmed': v.get('confirmed') or [], 'missing': v.get('missing') or [],
                                'evidence': v.get('evidence') or []} for k, v in r.get('categories', {}).items()}
        rec['fullReroof'] = r.get('fullReroof')
        rec['roofingSales'] = r.get('roofingSales')
        rec['inventoryNotes'] = r.get('notes')
        rec['sellsRoofing'] = {'total': True, 'semi': True, 'remove': False, 'unclear': 'unclear'}[cls]
        rec['classBasis'] = rec['basis']
        rec['ownerOverride'] = False
        ov = class_over.get(s['slug'])
        if ov:  # the owner knows better than the online catalogue
            rec['unconfirmedOnline'] = rec['missingForTotal']
            rec.update({'class': ov['class'], 'classConfidence': ov['classConfidence'], 'basis': ov['basis'], 'classBasis': ov['basis'],
                        'classNote': ov['classNote'], 'ownerOverride': True, 'ownerOverrideDate': ov['ownerOverrideDate'],
                        'missingForTotal': [], 'sellsRoofing': True})
            cls = ov['class']
        rec['unverifiedReason'] = None
        if cls == 'unclear':
            rec['unverifiedReason'] = ('No roofing material or accessory confirmed from public pages, and no proof they '
                                       'do not sell it. ' + (r.get('notes') or ''))
        (removed if cls == 'remove' else unverified if cls == 'unclear' else keep).append(rec)
    if missing:
        raise SystemExit('no inventory for: ' + ', '.join(missing))
    order = {'total': 0, 'semi': 1}
    keep.sort(key=lambda s: (order[s['class']], s['straightMi']))
    out = dict(allj, suppliers=keep, classes=['total', 'semi'], classNote=(
        'total: confirmed to supply a whole residential re-roof by itself; semi: sells some roofing materials or '
        'accessories but not the full system (see missingForTotal). Suppliers with nothing confirmed are in '
        'unverified.json; suppliers confirmed not to sell roofing are in removed.json.'))
    out.pop('types', None)
    out['types'] = allj['types']
    json.dump(out, open(os.path.join(ROOT, 'suppliers.json'), 'w'), indent=1, ensure_ascii=False)
    unverified.sort(key=lambda s: s['straightMi'])
    json.dump(dict(allj, suppliers=unverified, note='Not in the main list: no roofing material or accessory could be confirmed from '
                   'public pages, and nothing proves they do not sell it. Same record shape as suppliers.json.'),
              open(os.path.join(ROOT, 'unverified.json'), 'w'), indent=1, ensure_ascii=False)
    json.dump({'note': 'Suppliers removed in step 1b because research found no roofing materials or accessories. Kept so nothing is lost.',
               'removed': [dict(s, removedReason=s.get('inventoryNotes') or 'no roofing evidence') for s in removed]},
              open(os.path.join(ROOT, 'removed.json'), 'w'), indent=1, ensure_ascii=False)
    print({c: sum(1 for s in keep if s['class'] == c) for c in order}, 'unverified', len(unverified), 'removed', len(removed))


if __name__ == '__main__':
    main()
