"""Write summary.md from products.json, mapping.json, excluded.json and (optional) the re-check results.
Usage: python3 -I summary.py <hd-mt dir> [verify_out.json]"""
import collections, json, os, sys
D = sys.argv[1]; V = sys.argv[2] if len(sys.argv) > 2 else None
P = json.load(open(D + '/products.json')); M = json.load(open(D + '/mapping.json')); X = json.load(open(D + '/excluded.json'))
S = ['homedepot-3102', 'homedepot-3106', 'homedepot-3105']; SN = {'homedepot-3102': 'Missoula #3102', 'homedepot-3106': 'Helena #3106', 'homedepot-3105': 'Kalispell #3105'}
prods = P['products']; c = P['counts']
o = []; w = o.append
w('# Home Depot Montana roofing and roof-exterior catalog (L1: hd-mt)\n')
w('Generated %s. Source: homedepot.com category listings with each store chosen through the site\'s own "Shop This Store" button '
  '(same method as handoffs/suppliers-mt/prices), public pages only, 4-9 s between listing pages, 1.5-2.5 s between product pages. '
  'Nothing downloaded except listing/product data; image URLs are links only.\n' % P['generated'])
w('- **%d distinct products** (one record per Home Depot item number); %s listed per store; priced (public price shown): %s.' % (
    c['products'], ', '.join('%s %d' % (SN[s], c['perStore'][s]) for s in S), ', '.join('%s %d' % (SN[s], c['pricedPerStore'][s]) for s in S)))
w('- %d items from the listings were left out as not roofing material (see excluded.json); 0 captured items are unmapped.\n' % c['excluded'])
w('## Counts per type per store (listed / with a public price)\n')
w('| Project | Type | Kinds | Existing type? | Missoula | Helena | Kalispell |'); w('|---|---|---|---|---|---|---|')
kinds_of = collections.defaultdict(list)
for k, m in M['kinds'].items(): kinds_of[m['type']].append(k + ('' if m['existing'] else '*'))
proj = {t: next(m['project'] for m in M['kinds'].values() if m['type'] == t) for t in M['types']}
tot = {s: [0, 0] for s in S}
for t in sorted(P['perType'], key=lambda t: (proj[t], t)):
    cells = []
    for s in S:
        e = P['perType'][t][s]; cells.append('%d / %d' % (e['listed'], e['priced'])); tot[s][0] += e['listed']; tot[s][1] += e['priced']
    w('| %s | %s%s | %s | %s | %s |' % (proj[t], t, '' if M['types'][t]['existingType'] else ' (new type)', ', '.join(kinds_of[t]), 'yes' if M['types'][t]['existingType'] else 'proposed', ' | '.join(cells)))
w('| | **Total** | | | ' + ' | '.join('**%d / %d**' % tuple(tot[s]) for s in S) + ' |\n')
w('`*` = kind proposed in mapping.json (not in materials-taxonomy.js). The taxonomy file was not edited.\n')
w('## Per kind per store (listed / priced)\n')
w('| Kind | Type | Missoula | Helena | Kalispell |'); w('|---|---|---|---|---|')
byk = collections.defaultdict(lambda: {s: [0, 0] for s in S})
for p in prods:
    for s, e in p['prices'].items():
        byk[p['kind']][s][0] += 1; byk[p['kind']][s][1] += e['price'] is not None
for k in sorted(byk, key=lambda k: (M['kinds'][k]['type'], k)):
    w('| %s%s | %s | %s |' % (k, '' if M['kinds'][k]['existing'] else '*', M['kinds'][k]['type'], ' | '.join('%d / %d' % tuple(byk[k][s]) for s in S)))
w('\n## Why some products have no price\n')
notes = collections.Counter()
for p in prods:
    for s, e in p['prices'].items():
        if e['price'] is None: notes[(s, e['availability'] or 'none')] += 1
w('A null price always carries a `priceNote`. Home Depot shows no online price for Store Only / Browse Only items (shop in store or special order); no price was guessed or computed.\n')
w('| Store | Availability shown | Unpriced rows |'); w('|---|---|---|')
for (s, a), n in sorted(notes.items()): w('| %s | %s | %d |' % (SN[s], a, n))
w('\n## Capture completeness and what is missing\n')
cap = X['captures']
for s in S:
    short = [(x['name'], x['total'], x['captured']) for x in cap.get(s, []) if x.get('total') and x.get('captured') != x.get('total')]
    w('- **%s**: %s' % (SN[s], '; '.join('%s %d of %d listed' % t for t in short) or 'every listing captured in full'))
w('- A listing\'s own total is usually 1-4 higher than the products its pages return (duplicate or hidden cards); those are not recoverable from public listing pages.')
w('- Home Depot\'s parent "Gutter Systems" listing stops returning data after item ~744 (site paging limit, empty page, no error wall); the same ~1,088 gutter items were captured completely through the 8 gutter sub-category listings (gutters, downspouts, guards & strainers, hardware, fittings, splash blocks, tools, sealants).')
g = X.get('gapProbes')
if g: w('- Gaps between stores: %d store/product pairs were on one store\'s listing but not another\'s. Their product pages were read in a store-scoped session: %d added (marked `source` in prices), %d showed no product data on the page and stay absent for that store.' % (g['attempted'], g['added'], len(g['missed'])))
w('- Tile and slate: Home Depot lists no clay/concrete tile or natural slate in the roofing categories captured (type `tileSlate` has 0 products). No public category for them was found, so nothing was invented.')
w('- Not captured: Pro/volume pricing, in-store-only prices, installed prices, product reviews text. Colour hex values are not sampled here (colours are listed as name, item number and swatch link).')
w('- Roofing Tools holds many non-roof items; %d clearly unrelated ones (mops, car tarps, satellite dishes, duct fans) were excluded, the rest are kept as roofTool/roofSafety.\n' % c['excluded'])
w('## Mapping to the studio\n')
w('Kinds that already exist in the taxonomy are reused (architectural, threeTab, panel, corrugated, standingSeam, shingleCap, metalCap, starter, dripEdge, rakeTrim, valley, ridgeVent, closure, synthetic, felt, iceWater, flashingTape). Proposed new kinds fill the empty types: ' + '; '.join('%s: %s' % (t, ', '.join(k for k in kinds_of[t] if k.endswith('*')).replace('*', '')) for t in ['rollRoofing', 'tileSlate', 'flashing', 'roofVents', 'nails', 'sealants', 'gutterSystems', 'gutterGuards'] if t in kinds_of) + '. New types (no home in the taxonomy today): roofTools, skylights, soffit, fascia, in a new project `exterior`. Full table in mapping.json.\n')
if V and os.path.exists(V):
    R = json.load(open(V)); ok = [r for r in R if r.get('second')]
    def cmp(r):
        a, b = r['first'], r['second']
        pa, pb = a['price'], (None if b.get('mapDetail') else b.get('value'))
        return (pa == pb) or (pa is not None and pb is not None and abs(pa - pb) < 0.005)
    m = [r for r in ok if cmp(r)]; mm = [r for r in ok if not cmp(r)]
    st = [r for r in ok if r['first']['stock']['qty'] is not None and r['second'].get('qty') is not None]
    stm = [r for r in st if r['first']['stock']['qty'] == r['second']['qty']]
    av = [r for r in ok if r['first']['availability'] == r['second'].get('availability')]
    w('## Sample re-check (second path)\n')
    w('Seeded random sample (seed 20261210), %d store/product rows = %.1f%% of %d rows, stratified so every (store, type) has at least one. First path: category-listing data; second path: the product page\'s own data in a fresh store-scoped session (site\'s own button), hours later.\n' % (len(R), 100 * len(R) / sum(c['perStore'].values()), sum(c['perStore'].values())))
    w('- Pages that loaded product data: %d of %d; no product data (page 404/blocked/empty): %d (not counted as mismatches).' % (len(ok), len(R), len(R) - len(ok)))
    w('- **Price match: %d of %d (%.1f%%)**, %d mismatches.' % (len(m), len(ok), 100 * len(m) / max(1, len(ok)), len(mm)))
    w('- Availability label match: %d of %d (%.1f%%).' % (len(av), len(ok), 100 * len(av) / max(1, len(ok))))
    w('- Stock quantity match (rows with a figure on both paths): %d of %d.' % (len(stm), len(st)))
    if mm:
        w('\nMismatches (first -> second):\n')
        for r in mm[:40]: w('- %s %s %s: %s -> %s' % (SN[r['store']], r['itemId'], r['name'][:60], r['first']['price'], r['second'].get('value')))
open(D + '/summary.md', 'w').write('\n'.join(o) + '\n')
print('summary.md written', len(o), 'lines')
