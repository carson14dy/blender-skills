"""Seeded stratified sample of the 2,763 baseline products for the second-path (product page) re-check.
Seed 4301; at least 10% of every category (min 5), so the total is >= 8%. Independent of the refreshed listing data."""
import json, random, sys, collections
base, out = sys.argv[1], sys.argv[2]
h = json.load(open(base))['products']
rng = random.Random(4301)
by = collections.defaultdict(list)
for p in h: by[p['category']].append(p)
sample = []
for cat in sorted(by):
    ps = sorted(by[cat], key=lambda p: p['id'])
    k = max(5, -(-len(ps) // 10))
    sample += rng.sample(ps, min(k, len(ps)))
rng.shuffle(sample)
json.dump([dict(id=p['id'], url=p['url'], category=p['category'], baseline_price=p['price']) for p in sample], open(out, 'w'), indent=0)
print(len(sample), 'of', len(h), f'{len(sample)/len(h):.1%}', collections.Counter(p['category'] for p in sample))
