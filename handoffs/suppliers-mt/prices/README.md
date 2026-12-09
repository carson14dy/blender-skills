# Missoula public roofing prices (step 1)

- `prices.json` is the result: 47-supplier status table (`suppliers`), `statusCounts`, `stores`, the core re-roof `basket`,
  per-store `counts` (basket coverage), a `comparison` and every captured `products` row. Money is `price.shelf` (`was` when
  on sale); a missing price is null. `perSquare` / `perLinearFt` use the product's stated coverage (`coverage.sqft` / `lf`,
  with `coverage.source`), never an assumed 3 bundles per square.
- `status.md` is the human table (supplier, class, pricing = public / private / blocked / no-online-prices, evidence).
- `raw/` keeps the small caches (survey, probes, Murdoch's pages). `raw-captures.tar.gz` holds the Home Depot listing
  captures (extract into `raw/` to rebuild).

Rules kept: public prices only, no logins, accounts, quote forms or API keys; nothing behind a 403, bot wall, cart or
robots.txt disallow was worked around; 3-5 s between page loads; default Chromium, no stealth or user-agent changes.

Rebuild (after `tar xzf raw-captures.tar.gz -C raw`):
`for s in 3102 3106 3105; do python3 -I scripts/prices/normalize_hd.py prices/raw/hd-$s $s prices/raw/hd-$s.norm.json; python3 -I scripts/prices/normalize_hd.py prices/raw/hd-$s-nails $s prices/raw/hd-$s-nails.norm.json; done; python3 -I scripts/prices/build_prices.py`

Refresh Home Depot: `node scripts/prices/hd_scrape.js <store> <outDir> scripts/prices/hd_cats_core.json` (and `hd_cats_nails.json`);
Murdoch's: `node scripts/prices/murdochs.js prices/raw/murdochs_urls.json prices/raw/murdochs.json`.

## Step 2 (accuracy)
`scripts/prices/make_sample.py` (seeded sample) -> `verify_hd.js` (product page in a fresh store-scoped session) and
`verify_murdochs.js`; results in `raw/verify_*.json` and the `accuracy` block of `prices.json` / the end of `status.md`.
Every product row has `fetched_at`; sampled rows carry a `verify` object. Home Depot bulk pricing (39+ bundles, about 10 percent
off) is in `price.bulk` and `bulkPerSquare`.

## Step 3 (studio lab)
`python3 -I scripts/prices/build_site_prices.py` writes `handoffs/studio-lab/site/catalog/suppliers/missoula-prices.json`
(the compact bundle the lab page reads: per store and basket line the cheapest, most-reviewed, cheapest-in-stock and cheapest
named-brand rows, plus a status and badge for all 47 suppliers). Rebuild it after `build_prices.py`.
