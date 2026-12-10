# hd-mt: Home Depot Missoula #3102, Helena #3106, Kalispell #3105 (catalog lane L1)

- `products.json` the catalog: one record per Home Depot item, `kind`, `type`, `project`, coverage where stated, and `prices{storeId}`
  with `price` (number or null), `unit`, `priceNote` (set when price is null), `availability`, `stock {inStock, qty}`, `url`, `fetched_at`.
- `mapping.json` kind -> studio type (`existing:true` kinds are already in materials-taxonomy.js, `proposed:true` are new; taxonomy not edited).
- `summary.md` counts per type per store, gaps, sample re-check. `excluded.json` items dropped (with reason), capture log, gap probes.
- `check.py` validator (`python3 -I check.py`); `scripts/` capture, normalise, classify, re-check; `scripts/run_all.sh` rebuilds everything.
- Raw listing JSON (about 60 MB) is not committed; image URLs are links to images.thdstatic.com only.
Rules kept: public pages only, robots.txt (the /b/ category and /p/ product pages used are allowed), no login, forms, quote requests or contact with any supplier, no bot-wall workaround, at least 1 s between requests.
