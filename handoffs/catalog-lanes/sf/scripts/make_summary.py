"""Write summary.md from products.json, mapping.json, changes.json, recheck.json (all numbers come from those files)."""
import json, os, sys, collections
D = sys.argv[1]
doc = json.load(open(os.path.join(D, 'products.json'))); mp = json.load(open(os.path.join(D, 'mapping.json')))
ch = json.load(open(os.path.join(D, 'changes.json'))) if os.path.exists(os.path.join(D, 'changes.json')) else None
rc = json.load(open(os.path.join(D, 'recheck.json'))) if os.path.exists(os.path.join(D, 'recheck.json')) else None
extra = open(os.path.join(D, 'summary_extra.md')).read() if os.path.exists(os.path.join(D, 'summary_extra.md')) else ''
P = doc['products']; kinds = mp['kinds']
L = []; w = L.append
w('# Sioux Falls catalog lane (L2): summary\n')
w('Generated %s. Stores: The Home Depot #4301 (`homedepot-4301`) and Menards Sioux Falls West #3064 (`menards-3064`). Files: `products.json`, `mapping.json`, `check.py`, `scripts/`.\n' % doc['generated'])
hd = [p for p in P if p['store'] == 'homedepot-4301']
w('## Headline\n')
st = collections.Counter(p['status'] for p in hd)
w('- **Home Depot #4301: %d products converted and mapped** (all %d from the Nov 15-16 capture%s). Every one has a studio kind, type and project in `mapping.json`.' % (
    len(hd), len(hd) - st.get('new-since-nov16', 0), (' plus %d new since Nov 16' % st['new-since-nov16']) if st.get('new-since-nov16') else ''))
if ch:
    w('- **Prices refreshed %s** with the same public method as the original capture (store #4301 chosen with the site\'s own "Shop This Store" button, public category listing pages at shopper pace). %d of %d baseline products were found again; %d were not in the listing refresh; they keep their Nov 16 price dated Nov 16 (or the product-page price where the sample checked it), with a note.' % (
        ch['refreshed'], ch['inBoth'], ch['baselineProducts'], len(ch['notSeenInRefresh'])))
if rc and rc.get('matchRate') is not None:
    w('- **Second-path re-check: %d of %d comparable sampled products match (%.1f%%)** (sample %d = %.1f%% of 2,763, seeded, stratified; second path = each product\'s own page).' % (
        rc['counts'].get('match', 0), rc['comparable'], rc['matchRate'] * 100, rc['sampleSize'], rc['sampleSize'] / 2763 * 100))
mn = [p for p in P if p['store'] == 'menards-3064']; mr = [p for p in P if p['store'] == 'menards-ref-councilbluffs']
w('- **Menards: PARTIAL.** %d products for #3064 (existing Nov 15 capture, not refreshed) + %d reference-only rows from the default-store snapshot (Council Bluffs, IA; not Sioux Falls). Menards refused to give a usable page, so nothing was re-captured (details below).\n' % (len(mn), len(mr)))
w('## Counts per type per store\n')
types = collections.OrderedDict()
for p in P: types.setdefault((p['project'], p['type']), 0)
order = [s for s in doc['storeOrder']]
w('| Project | Type | Status | ' + ' | '.join('%s products (priced)' % s for s in order) + ' |')
w('|---|---|---|' + '---|' * len(order))
tstat = {}
for k, v in kinds.items(): tstat.setdefault(v['type'], set()).add(v['status'])
def row(project, t):
    cells = []
    for s in order:
        c = doc['counts'].get(s, {}).get(t)
        cells.append('%d (%d)' % (c['products'], c['priced']) if c else '0')
    stt = 'proposed type' if t in mp['proposedTypes'] else ('existing, kinds proposed' if t in mp['emptyTypesFilled'] and tstat.get(t) == {'proposed'} else 'existing')
    w('| %s | `%s` | %s | %s |' % (project, t, stt, ' | '.join(cells)))
for (project, t) in sorted(types, key=lambda x: (x[0], x[1])): row(project, t)
tot = {s: sum(v['products'] for v in doc['counts'].get(s, {}).values()) for s in order}
totp = {s: sum(v['priced'] for v in doc['counts'].get(s, {}).values()) for s in order}
w('| | **Total** | | ' + ' | '.join('**%d (%d)**' % (tot[s], totp[s]) for s in order) + ' |\n')
w('"Priced" = has a numeric shelf price. Type ids and projects follow `materials-taxonomy.js`; types marked proposed do not exist there yet.\n')
w('## Counts per kind (Home Depot #4301 / Menards #3064 / Menards reference)\n')
w('| Kind | Type | Kind status | HD #4301 | Menards #3064 | Menards ref |\n|---|---|---|---|---|---|')
for k, v in sorted(kinds.items(), key=lambda kv: (kv[1]['project'], kv[1]['type'], kv[0])):
    c = v['counts']; 
    if not c: w('| `%s` | `%s` | %s | 0 | 0 | 0 |' % (k, v['type'], v['status'])); continue
    w('| `%s` | `%s` | %s | %d | %d | %d |' % (k, v['type'], v['status'], c.get('homedepot-4301', 0), c.get('menards-3064', 0), c.get('menards-ref-councilbluffs', 0)))
w('')
w('## Studio types that had `kinds: []` and what now fills them\n')
for t, ks in mp['emptyTypesFilled'].items():
    n = sum(kinds[k]['counts'].get('homedepot-4301', 0) for k in ks)
    w('- `%s`: %s (%d HD products)%s' % (t, ', '.join('`%s`' % k for k in ks) or 'no product on either supplier list', n, '' if ks else ' (the taxonomy kinds `tile`, `slate` are proposed in mapping.json, but Home Depot #4301 lists no clay/concrete tile or slate roofing)'))
w('\n**Proposed new kinds:** ' + ', '.join('`%s`' % k for k, v in kinds.items() if v['status'] == 'proposed' and v['counts']) + '.')
w('\n**Proposed new types (no studio type fits):** ' + ', '.join('`%s` (%s)' % (t, v['label']) for t, v in mp['proposedTypes'].items()) + '. Proposed projects: ' + ', '.join('`%s`' % k for k in mp['proposedProjects']) + '. Until accepted, the studio sorts unknown kinds into Roof accessories > Other.\n')
if ch:
    w('## Price changes since Nov 16 (Home Depot #4301)\n')
    w('Baseline Nov 15-16 vs refresh %s, products found in both (%d):\n' % (ch['refreshed'], ch['inBoth']))
    w('| Result | Products |\n|---|---|\n| Same price | %d |\n| Price went up | %d |\n| Price went down | %d |\n| Newly priced (was Browse Only/none) | %d |\n| Lost its online price | %d |\n| Price-unit text changed | %d |' % (ch['unchanged'], ch['up'], ch['down'], ch['newlyPriced'], ch['lostPrice'], ch['unitOfMeasureChanged']))
    if ch.get('medianPctChangeOfMoved') is not None: w('\nAmong products whose price moved: median %+.1f%%, mean %+.1f%%.' % (ch['medianPctChangeOfMoved'], ch['meanPctChangeOfMoved']))
    w('\nNot found again in the refresh: %d baseline products. New since Nov 16 (listed now, not in the baseline): %d (kept in `products.json`, `status: new-since-nov16`).\n' % (len(ch['notSeenInRefresh']), len(ch['newSinceBaseline'])))
    w('| Category | Same | Up | Down | Newly priced | Lost price |\n|---|---|---|---|---|---|')
    for c, v in ch['byCategory'].items(): w('| %s | %d | %d | %d | %d | %d |' % (c, v.get('same', 0), v.get('up', 0), v.get('down', 0), v.get('newly priced', 0), v.get('lost price', 0)))
    w('\nLargest increases: ' + '; '.join('%s $%.2f→$%.2f (%+.0f%%)' % (m['name'][:45], m['old'], m['new'], m['pct']) for m in ch['largestIncreases'][:5]))
    w('\nLargest decreases: ' + '; '.join('%s $%.2f→$%.2f (%+.0f%%)' % (m['name'][:45], m['old'], m['new'], m['pct']) for m in ch['largestDecreases'][:5]) + '\n')
if rc:
    w('## Sample re-check by a second path\n')
    w('Seeded (seed 4301), stratified sample: at least 10%% of every category, %d products in all (%.1f%% of 2,763; requirement was at least 8%%). Path 1 = category listing pages; path 2 = each product\'s own page with the same store selected. Compared price to the cent; both-null counts as a match.\n' % (rc['sampleSize'], rc['sampleSize'] / 2763 * 100))
    c = rc['counts']
    w('- Reached: %d of %d. Match: %d. Mismatch: %d. Not in listing refresh: %d. Product page gave no data: %d. Not reached: %d.' % (rc['reached'], rc['sampleSize'], c.get('match', 0), c.get('mismatch', 0), c.get('not in listing refresh', 0), c.get('no data from product page', 0), c.get('not reached', 0)))
    w('- **Match rate: %.1f%% (%d of %d comparable).**%s' % ((rc['matchRate'] or 0) * 100, c.get('match', 0), rc['comparable'], (' The check stopped early: ' + rc['stopped']) if rc.get('stopped') else ''))
    w('- Of the %d mismatches, **%d are two different numeric prices** and %d are product pages that carried no pricing block at all (blank availability) while the listing showed a price. Separately, the %d products missing from the listing all answered on their product pages; %d of them equal their Nov 16 price.' % (c.get('mismatch', 0), rc['numericDisagreements'], rc['productPageWithoutPricing'], rc['notListedCount'], rc['notListedEqualNov16']))
    if rc['mismatches']:
        w('\nFirst mismatches (listing vs product page vs Nov 16):\n\n| Item | Category | Listing | Product page | Nov 16 |\n|---|---|---|---|---|')
        for m in rc['mismatches'][:15]: w('| %s | %s | %s | %s | %s |' % (m['id'], m['category'][:28], m['listing'], m['productPage'], m['baseline']))
    w('')
w(extra)
open(os.path.join(D, 'summary.md'), 'w').write('\n'.join(L) + '\n')
print('wrote summary.md', len('\n'.join(L)))
