#!/bin/bash
# Rebuild hd-mt from scratch. Needs node + playwright + chromium. Raw listing captures go in $RAW (NOT committed).
# usage: bash scripts/run_all.sh [RAW_DIR]     (from handoffs/catalog-lanes/hd-mt)
set -e
RAW=${1:-/tmp/hd-mt-raw}; HERE=$(cd "$(dirname "$0")" && pwd); OUT=$(dirname "$HERE")
for s in 3102 3106 3105; do node "$HERE/hd_scrape.js" $s "$RAW/hd-$s" "$HERE/hd_cats_all.json"; done   # ~4-9 s between pages
python3 -I "$HERE/normalize.py" "$RAW" "$OUT"
python3 - "$OUT" <<'P' > "$RAW/gap.json"
import json,sys
d=json.load(open(sys.argv[1]+'/products.json'))['products']; S=['homedepot-3102','homedepot-3106','homedepot-3105']
print(json.dumps(dict(items=[dict(store=s,itemId=p['itemId'],type=p['type'],kind=p['kind'],name=p['name'],url=p['url'],first=dict(price=None,availability=None,stock=None,fetched_at=None)) for p in d for s in S if s not in p['prices']])))
P
node "$HERE/verify.js" "$RAW/gap.json" "$RAW/gap_out.json"                     # product pages for store/item gaps
python3 -I "$HERE/merge_gap.py" "$OUT/products.json" "$RAW/gap_out.json" "$OUT/excluded.json"
python3 -I "$HERE/make_sample.py" "$OUT/products.json" 0.085 20261210 "$RAW/sample.json"   # >= 8% seeded sample
node "$HERE/verify.js" "$RAW/sample.json" "$RAW/verify_out.json"              # second path
python3 -I "$HERE/summary.py" "$OUT" "$RAW/verify_out.json"
python3 -I "$OUT/check.py"
