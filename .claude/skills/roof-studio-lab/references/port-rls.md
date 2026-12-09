# Port the Missoula office into Roof Layer Studio (RLS)

Roof Layer Studio (the owner's original artifact) and the Lab have diverged: neither contains the other (see `handoffs/studio-lab/README.md`).
The port adds the office project, the measurement tiers and the Missoula List to RLS **without losing anything RLS has**: its Solar designer,
the Sioux Falls catalog and prices, the 1601 S Discovery project and the other RLS project. The RLS files themselves are never committed here;
`scripts/port_to_rls.py` applies anchored edits to a scratch copy and stops when an anchor is not found.

## Run it
1. Download every published file of RLS into a new folder `RLS_DIR` (Artifact read with `paths`). Keep it as it is; the port never changes it.
2. `python3 scripts/port_to_rls.py --rls RLS_DIR --lab handoffs/studio-lab/site --out OUT_DIR` (OUT_DIR must not exist).
3. Serve OUT_DIR with the artifact CSP: `python3 scripts/test/serve.py OUT_DIR 8768 &` (the index.html is already the bare page body).
4. Tests: `RLS=1 LAB_URL=http://127.0.0.1:8768 LAB_TEST_OUT=... node scripts/test/run_all.js` (parts tabs, measure, office, sioux, solar, second, rlsmobile), then
   `node scripts/test/rls_compare.js ORIG_URL PORT_URL LAB_URL`: the original RLS files served as they are (strip the leading `<!doctype>...<head>` line and the closing
   `</body></html>` from a copy of its index.html first), the port, and the Lab. It must say `failed: []`.
5. `python3 scripts/rls_publish_plan.py --rls RLS_DIR --out OUT_DIR --md PLAN.md`: the additive list (add, replace, unchanged) with hashes. It fails when a file would be removed or an RLS project entry changed.

## What changes in RLS
- New: `js/measure.js`, `css/measure.css` (tier labels, field-confirm form, price lock), `catalog/suppliers/missoula-products.json`, the office files under `houses/`.
- `houses/index.json`: RLS's entries untouched, the office appended with `region: "missoula"`.
- Regions: `quote.js` keeps one active list of stores. `sioux-falls` (default: Menards #3064, Home Depot #4301) is what RLS has always used; `missoula` is the three Montana Home Depot
  stores. Opening a project sets its region (`stores.api.region`), the Materials suppliers, the List store switch and the suggested basket follow. The catalog object holds both
  regions (RLS's file plus the expanded Missoula file); `allProducts()` and the quote only use the active region. Sioux Falls wording and totals are byte-for-byte RLS's
  (`rls_compare.js` proves it on both RLS projects: quote, project file, list text, solar designer, Materials).
- Missoula rules on a Montana store: bulk tier, substitutes, "not measured" lines left out of the total, low-slope underlayment, counted items, brand rule for hip and ridge cap and starter,
  coil-nail price hints. The office List is quantity-only until its quantities are Measured (two tapes leave the area at about 3.3%, so prices stay locked until a validated precision
  outline brings it under 3%).
- `app.js`: measure hooks, the house body next to the roof, gzip-packed models, a Renders link on a card whose entry has `media`, the quiet meshopt refusal.

## Not brought over
The Lab tab, the NOAA sun UI, PV estimate, supplier directory and map, and the Lab's `solar.js` (sun astronomy). RLS keeps its own `solar.js` (the panel designer), so there is no file clash.
Known limits: RLS's solar products are its Sioux Falls captures, so the Solar project lists none while a Montana house is open (the designer itself still runs on any roof);
the other RLS project (Billings) is still priced from the Sioux Falls stores, as before.

## Publish
Additive publish with `files` for the plan's paths only; never replace `houses/index.json` or `index.html` with the Lab's. Re-run the script after the real renders and body
exist (`office_project.py` first, then the port) and publish the new `houses/missoula-office/*` files too.
