"""Seeded stratified sample for the step-2 accuracy check. python3 -I make_sample.py <seed> <out.json>"""
import json, random, sys
seed = int(sys.argv[1]); rnd = random.Random(seed)
d = json.load(open('prices/prices.json'))
CORE = ['architecturalShingle','hipRidge','starter','syntheticUnderlayment','felt','iceWater','dripEdge','stepFlashing','valley','pipeBoot','ridgeVent','boxVent','coilNails','capNails','handNails','roofCement','roofSealant','metalPanel','metalTrim']
N = {'architecturalShingle': 4, 'iceWater': 3, 'syntheticUnderlayment': 3, 'dripEdge': 3, 'metalPanel': 3, 'coilNails': 3}
pri = [p for p in d['products'] if p['store'].startswith('homedepot-') and p.get('price')]
sample, winners = {}, {}
for st in ('homedepot-3102', 'homedepot-3106', 'homedepot-3105'):
    rows = [p for p in pri if p['store'] == st]
    # force-include the basket winners
    for k, by in (('architecturalShingle', 'perSquare'), ('syntheticUnderlayment', 'perSquare'), ('felt', 'perSquare'), ('iceWater', 'perSquare')):
        xs = sorted([p for p in rows if p['basket'] == k and p.get('perSquare')], key=lambda p: p['perSquare'])
        if xs: sample[(st, xs[0]['itemId'])] = dict(row=xs[0], why='winner-cheapest')
    pop = max([p for p in rows if p['basket'] == 'architecturalShingle' and p.get('perSquare')], key=lambda p: p.get('reviews') or 0)
    sample[(st, pop['itemId'])] = dict(row=pop, why='winner-most-reviewed')
    for k in CORE:
        xs = sorted([p for p in rows if p['basket'] == k], key=lambda p: p['itemId'])
        for p in rnd.sample(xs, min(N.get(k, 2), len(xs))):
            sample.setdefault((st, p['itemId']), dict(row=p, why='stratified'))
# Kalispell gap probes: Missoula-priced shingles absent from Kalispell's listing
kal = {p['itemId'] for p in d['products'] if p['store'] == 'homedepot-3105' and p['basket'] == 'architecturalShingle'}
gap = sorted([p for p in d['products'] if p['store'] == 'homedepot-3102' and p['basket'] == 'architecturalShingle' and p.get('price') and p['itemId'] not in kal], key=lambda p: p['itemId'])
for p in rnd.sample(gap, min(5, len(gap))):
    sample[('homedepot-3105', p['itemId'])] = dict(row=p, why='kalispell-gap-probe')
out = [dict(store=k[0], itemId=k[1], why=v['why'], basket=v['row']['basket'], name=v['row']['name'], url=v['row']['url'], first=dict(price=v['row']['price'], inStock=v['row']['stock'], capturedAt=v['row']['capturedAt'], perSquare=v.get('perSquare') or v['row'].get('perSquare'), coverage=v['row'].get('coverage'))) for k, v in sample.items()]
json.dump(dict(seed=seed, n=len(out), items=out), open(sys.argv[2], 'w'), indent=1)
import collections
print(len(out), collections.Counter(o['store'] for o in out), collections.Counter(o['why'] for o in out), 'of priced HD rows', len(pri))
