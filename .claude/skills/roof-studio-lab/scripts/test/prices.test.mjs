// Unit tests for the Missoula price data and helpers: node --test prices.test.mjs
// LAB_SITE: the site folder (default handoffs/studio-lab/site next to this repo).
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const SITE = process.env.LAB_SITE || path.resolve(here, '../../../../../handoffs/studio-lab/site');
const M = await import(pathToFileURL(path.join(SITE, 'js/supplier-prices.js')).href);
const prices = JSON.parse(fs.readFileSync(path.join(SITE, 'catalog/suppliers/missoula-prices.json'), 'utf8'));
const suppliers = JSON.parse(fs.readFileSync(path.join(SITE, 'catalog/suppliers/missoula.json'), 'utf8')).suppliers;
const near = (a, b, e = 0.011) => assert.ok(Math.abs(a - b) <= e, `${a} vs ${b}`);

test('$ per square uses the stated coverage, never 3 bundles per square', () => {
  assert.equal(M.perSquare(45.97, 32.8), 140.15);
  assert.equal(M.perSquare(47.97, 32.8), 146.25);
  assert.equal(M.perSquare(70.8, 1000), 7.08);
  assert.equal(M.perSquare(36.97, 432), 8.56);
  assert.equal(M.perSquare(50, 105.6), 47.35);
  assert.equal(M.bundlesPerSquare(32.8), 3.049);
  assert.equal(M.perSquare(0, 32.8), null);
  assert.equal(M.perSquare(10, 0), null);
  assert.equal(M.fmtDay('2026-12-08'), 'Dec 8, 2026');
  assert.equal(M.money(1234.5), '$1,234.50');
});

test('every supplier has a price status, and non-public ones a badge', () => {
  assert.equal(suppliers.length, 47);
  const counts = {};
  for (const s of suppliers) {
    const e = prices.suppliers[s.id];
    assert.ok(e, `no price entry for ${s.id}`);
    counts[e.pricing] = (counts[e.pricing] || 0) + 1;
    if (e.pricing === 'public') { assert.ok(prices.lines[e.store] && Object.keys(prices.lines[e.store]).length, `${s.id} has no lines`); assert.ok(prices.stores[e.store].asof); }
    else { assert.ok(e.badge && e.badge.length > 8, `${s.id} badge`); assert.ok(e.why, `${s.id} why`); }
    const info = M.supplierPriceInfo(prices, s.id);
    assert.ok(info.kind === 'public' || info.badge);
  }
  assert.deepEqual(counts, { public: 10, private: 24, blocked: 9, 'no-online-prices': 4 });
  assert.equal(M.supplierPriceInfo(prices, 'nope').kind, 'badge'); // never blank
  const badges = new Set(Object.values(prices.suppliers).filter((e) => e.pricing === 'private').map((e) => e.badge));
  assert.deepEqual([...badges], ['Quote only, call when you have a job']);
  assert.ok(Object.values(prices.suppliers).filter((e) => e.pricing === 'blocked' || e.pricing === 'no-online-prices').every((e) => e.badge === 'Prices not online'));
});

test('every shown price row: $/sq and $/ft recompute from price and stated coverage', () => {
  let rows = 0;
  for (const [sid, lines] of Object.entries(prices.lines)) for (const [k, l] of Object.entries(lines)) for (const r of l.rows) {
    rows++;
    assert.ok(r.p > 0 && r.u && r.fa, `${sid} ${k} row fields`);
    if (r.ps != null) { assert.ok(r.cov > 0); near(r.ps, (r.p / r.cov) * 100); }
    if (r.plf != null) { assert.ok(r.lf > 0); near(r.plf, r.p / r.lf, 0.0011); }
    if (r.bulk?.ps != null) near(r.bulk.ps, (r.bulk.p / r.cov) * 100);
    if (r.bps != null) near(r.bps, 100 / r.cov, 0.001);
  }
  assert.ok(rows > 100, `rows ${rows}`);
});

test('basket winners match the verified figures', () => {
  const L = prices.lines['homedepot-3102'];
  const by = (k, role) => L[k].rows.find((r) => r.role === role);
  assert.equal(by('architecturalShingle', 'cheapest').ps, 140.15);
  assert.equal(by('architecturalShingle', 'popular').ps, 146.25);
  assert.equal(by('syntheticUnderlayment', 'cheapest').ps, 7.08);
  assert.equal(by('felt', 'cheapest').ps, 8.56);
  const ice = by('iceWater', 'cheapest');
  assert.equal(ice.ps, 47.35); assert.equal(ice.ub, 1);               // the no-name winner is marked
  assert.ok(!by('iceWater', 'branded').ub); assert.equal(by('iceWater', 'branded').ps, 54);   // and a named brand sits next to it
  assert.equal(by('architecturalShingle', 'cheapest').bulk.q, 39);
  assert.equal(prices.stores['homedepot-3102'].hdz.priced, 0);        // GAF HDZ is Browse Only
  assert.ok(prices.stores['homedepot-3105'].asof && prices.stores['homedepot-3106'].asof);
});

test('basket estimate math (List tab rules: waste on shingles, 10% laps on the rest, whole bundles and rolls, bulk from 39)', () => {
  const L = prices.lines['homedepot-3102'];
  const e = M.basketEstimate(L, { squares: 25, waste: 10, iceSqft: 300, mode: 'cheapest' }, 'homedepot-3102');
  const by = (k) => e.lines.find((l) => l.key === k);
  assert.equal(by('covering').qty, 84); assert.equal(by('covering').bulk, true); assert.equal(by('covering').unitPrice, 41.37); assert.equal(by('covering').cost, 3475.08);
  assert.equal(by('underlayment').qty, 3);                       // 2500 sq ft + 10% laps over 1000 sq ft rolls
  assert.equal(by('iceWater').qty, 2); assert.equal(by('iceWater').cost, 216); // 300 sq ft + 10% over 200 sq ft rolls, a named brand
  near(e.total, e.lines.reduce((s, l) => s + l.cost, 0), 0.001);
  near(e.perSquare, e.total / 25, 0.011);
  assert.ok(e.notes[0].startsWith('Estimate only'));
  const small = M.basketEstimate(L, { squares: 5, waste: 10, iceSqft: 0, mode: 'cheapest' }, 'homedepot-3102');
  const s1 = small.lines.find((l) => l.key === 'covering');
  assert.equal(s1.qty, 17); assert.equal(s1.bulk, false); assert.equal(s1.unitPrice, 45.97); // below 39 bundles: shelf price
  assert.equal(small.lines.find((l) => l.key === 'iceWater'), undefined);
  assert.equal(M.basketEstimate(L, { squares: 0, waste: 10 }), null);
});

// ---- the List tab's catalog ------------------------------------------------------------------------------------------
const P = await import(pathToFileURL(path.join(SITE, 'js/supplier-products.js')).href);
const Q = await import(pathToFileURL(path.join(SITE, 'js/quote.js')).href);
const F = await import(pathToFileURL(path.join(SITE, 'js/project-file.js')).href);
const rawText = fs.readFileSync(path.join(SITE, 'catalog/suppliers/missoula-products.json'), 'utf8');
const catalog = P.expandCatalog(JSON.parse(rawText));
const STORES = ['homedepot-3102', 'homedepot-3106', 'homedepot-3105'];
const Q25 = { areaSqft: 2500, squares: 25, eaveFt: 100, rakeFt: 60, ridgeFt: 40, hipFt: 30, valleyFt: 20, iceSqft: 300, iceRows: 2, ventFt: 36, nailCount: 6000, deckRepairSheets: 0, category: 'shingle' };

test('List catalog: Missoula stores only, no Sioux Falls or Menards price or id anywhere', () => {
  assert.ok(!/menards|4301|sioux/i.test(rawText), 'the catalog file names Sioux Falls or Menards');
  assert.deepEqual(Object.keys(catalog.stores), STORES);
  for (const p of catalog.products) { assert.ok(STORES.includes(p.store)); assert.ok(p.id.includes('@')); assert.ok(p.price.fa >= '2026-12-08'); assert.ok(!('menards' in p)); }
  assert.ok(!fs.existsSync(path.join(SITE, 'catalog/suppliers/sioux-falls.json')), 'the Sioux Falls catalog is still in the site');
  // a Sioux Falls shingle price ($46.97 for Timberline HDZ Charcoal) must not appear on any HDZ record
  const hdz = catalog.products.filter((p) => /Timberline HDZ/.test(p.name));
  assert.ok(hdz.length && hdz.every((p) => p.price.shelf == null), 'HDZ must have no price (Browse Only at Montana stores)');
});

test('suggested basket per store: cheapest shingle, exact, substitute (marked, with the reason) or none', () => {
  const sel = P.suggestedSelections(catalog);
  for (const store of STORES) {
    let exact = 0, sub = 0, none = 0;
    for (const slot of P.SLOTS) {
      const c = sel[slot][store];
      if (!c) { none++; continue; }
      const sp = P.findProduct(catalog, c.productId);
      assert.equal(sp.store, store); assert.ok(sp.price.shelf != null, `${slot} at ${store} has no price`);
      if (slot === 'covering') {
        // owner rule: the default shingle is the least expensive priced architectural shingle at the store ($ per square)
        const perSq = (p) => (p.price.shelf / p.coverage.sqft) * 100;
        const arch = catalog.products.filter((p) => p.store === store && p.kind === 'architectural' && p.price.shelf != null && p.coverage?.sqft > 0);
        assert.ok(!c.sub, 'cheapest default is not a substitute');
        assert.ok(Math.abs(perSq(sp) - Math.min(...arch.map(perSq))) < 1e-9, `covering at ${store} is not the cheapest`);
        continue;
      }
      if (slot === 'ridgeCap' || slot === 'starter') {
        // owner rule: hip and ridge cap and starter match the default shingle's brand (system warranty)
        const shingle = P.findProduct(catalog, sel.covering[store].productId);
        assert.ok(!c.sub, `${slot} brand match is not a substitute`);
        assert.equal((sp.brand || '').toLowerCase(), (shingle.brand || '').toLowerCase(), `${slot} at ${store} does not match the shingle brand`);
        if (slot === 'ridgeCap') assert.ok(/onyx black/i.test(sp.name) && /onyx black/i.test(shingle.name), `ridge cap colour at ${store}`);
        continue;
      }
      if (c.sub) { sub++; assert.ok(c.sub.for && /closest priced/.test(c.sub.why)); } else exact++;
    }
    assert.deepEqual([exact, sub, none], [3, 2, 0], store);
  }
});

test('List quote at each store: Missoula prices, bulk tier, fetched dates, header, no Sioux price', () => {
  const sel = P.suggestedSelections(catalog);
  for (const store of STORES) {
    const quote = Q.buildQuote({ q: Q25, job: { waste: { pct: 10, source: 'typed' }, selections: sel, valleyMetal: true }, catalog, today: '2026-12-09', stores: [store] });
    assert.deepEqual(quote.stores.map((s) => s.id), [store]);
    assert.match(quote.status.header, /^Retail shelf price, Home Depot (Missoula|Helena|Kalispell) #31\d\d, as of Dec 8, 2026\. Contractor pricing usually lower\. Estimate only\.$/);
    const cov = quote.lines.find((l) => l.slot === 'covering').cells[store];
    assert.equal(cov.status, 'priced'); assert.equal(cov.bulkApplied, true); assert.equal(cov.unitPrice, 41.37); assert.equal(cov.fetched, '2026-12-08'); assert.equal(cov.substitute, null);
    for (const l of quote.lines) if (!['nails', 'deckRepair'].includes(l.slot)) { const c = l.cells[store]; assert.ok(c.lineTotal > 0 && c.fetched, `${l.slot} at ${store}`); assert.ok(c.unitPrice <= (P.findProduct(catalog, c.productId).price.shelf)); }
    const exact = quote.lines.find((l) => l.slot === 'underlayment').cells[store];
    assert.equal(exact.unitPrice, 70.8); assert.equal(exact.substitute, null);
    near(quote.totals[store].amount, quote.lines.reduce((s, l) => s + (l.cells[store].lineTotal || 0), 0), 0.001);
  }
});

test('a Browse Only product has no online price: the line says so and stays out of the total', () => {
  const sel = JSON.parse(JSON.stringify(P.suggestedSelections(catalog)));
  const hdz = catalog.products.find((p) => p.store === 'homedepot-3102' && /Timberline HDZ Charcoal/.test(p.name));
  sel.covering['homedepot-3102'] = { productId: hdz.id, color: null, source: 'chosen' };
  const quote = Q.buildQuote({ q: Q25, job: { waste: { pct: 10, source: 'typed' }, selections: sel }, catalog, today: '2026-12-09', stores: ['homedepot-3102'] });
  const c = quote.lines.find((l) => l.slot === 'covering').cells['homedepot-3102'];
  assert.equal(c.status, 'noPrice'); assert.equal(c.lineTotal, null); assert.equal(c.why, 'No online price, ask the store');
  const t = quote.totals['homedepot-3102'];
  assert.equal(t.status, 'incomplete'); assert.ok(t.missing.includes('Shingles / panels'));
  near(t.amount, quote.lines.reduce((s, l) => s + (l.cells['homedepot-3102'].lineTotal || 0), 0), 0.001);
});

test('the basket estimate and the List tab agree for the same inputs (shingles, underlayment, ice and water)', () => {
  const sel = P.suggestedSelections(catalog);
  for (const store of STORES) for (const waste of [0, 10, 17]) for (const squares of [8, 25, 40]) {
    const q = { ...Q25, areaSqft: squares * 100, squares, iceSqft: squares * 12 };
    const quote = Q.buildQuote({ q, job: { waste: { pct: waste, source: 'typed' }, selections: sel }, catalog, today: '2026-12-09', stores: [store] });
    const choices = Object.fromEntries(['covering', 'underlayment', 'iceWater'].map((s) => [s, P.findProduct(catalog, sel[s][store].productId)]));
    const est = M.basketEstimate(prices.lines[store], { squares, waste, iceSqft: q.iceSqft, mode: 'list', choices }, store);
    let listTotal = 0;
    for (const slot of ['covering', 'underlayment', 'iceWater']) {
      const c = quote.lines.find((l) => l.slot === slot).cells[store];
      const e = est.lines.find((l) => l.key === slot);
      assert.equal(e.qty, c.qty, `${store} ${slot} qty at ${squares} sq, ${waste}%`); assert.equal(e.unitPrice, c.unitPrice); assert.equal(e.cost, c.lineTotal);
      listTotal += c.lineTotal;
    }
    near(est.total, listTotal, 0.001);
  }
});

test('a project saved with Sioux Falls stores is refused with a plain reason', () => {
  const old = { format: 'rooftec-studio-project', version: 1, name: 'x', shownStore: 'homedepot-4301', house: { source: 'preset', pitch: 6 }, waste: { pct: 10 }, selections: { covering: { 'menards-3064': { productId: 'mn-1' } } }, typed: {} };
  const r = F.parseProject(old, { stores: STORES });
  assert.equal(r.ok, false); assert.match(r.errors[0], /Sioux Falls/);
});

test('the price bundle is small and has no external links except product pages', () => {
  const file = path.join(SITE, 'catalog/suppliers/missoula-prices.json');
  assert.ok(fs.statSync(file).size < 300 * 1024);
  const hosts = new Set();
  JSON.stringify(prices, (k, v) => { if (k === 'u' && typeof v === 'string') hosts.add(new URL(v).host); return v; });
  assert.deepEqual([...hosts].sort(), ['www.homedepot.com', 'www.murdochs.com']);
});

test('hip and ridge cap and starter follow the shingle brand (brandMatch)', () => {
  for (const store of STORES) {
    const arch = catalog.products.filter((p) => p.store === store && p.kind === 'architectural' && p.price.shelf != null);
    const brands = [...new Set(arch.map((p) => p.brand).filter(Boolean))];
    assert.ok(brands.length >= 2, `need two shingle brands at ${store}`);
    for (const b of brands) {
      const shingle = arch.find((p) => p.brand === b);
      for (const slot of ['ridgeCap', 'starter']) {
        const m = P.brandMatch(catalog, shingle, slot);
        if (!m) continue; // the store has no priced same-brand product: the UI keeps the current one
        assert.equal(m.store, store); assert.equal(m.layer, slot); assert.equal(m.brand.toLowerCase(), b.toLowerCase());
        assert.ok(m.price.shelf != null && m.coverage.lf > 0);
      }
    }
    // the default Owens Corning shingle gets the same products the build script suggested
    const sel = P.suggestedSelections(catalog);
    const oc = P.findProduct(catalog, sel.covering[store].productId);
    assert.equal(P.brandMatch(catalog, oc, 'ridgeCap').id, sel.ridgeCap[store].productId, `ridge cap at ${store}`);
    assert.equal(P.brandMatch(catalog, oc, 'starter').id, sel.starter[store].productId, `starter at ${store}`);
    // GAF shingle -> GAF cap and starter
    const gaf = arch.find((p) => /^gaf$/i.test(p.brand || ''));
    for (const slot of ['ridgeCap', 'starter']) assert.match(P.brandMatch(catalog, gaf, slot)?.brand || '', /^gaf$/i, `${slot} for GAF at ${store}`);
    // a metal panel or a product with no brand does not trigger the rule
    assert.equal(P.brandMatch(catalog, { ...oc, kind: 'panel' }, 'ridgeCap'), null);
    assert.equal(P.brandMatch(catalog, { ...oc, brand: '' }, 'starter'), null);
  }
});

test('drip edge default is metal: aluminum when priced, else galvanized steel marked substitute; never vinyl', () => {
  const sel = P.suggestedSelections(catalog);
  for (const store of STORES) {
    const c = sel.dripEdge[store];
    const sp = P.findProduct(catalog, c.productId);
    assert.ok(!/vinyl/i.test(sp.name), `vinyl drip edge at ${store}`);
    assert.match(sp.name, /alumin|galvaniz|steel/i);
    assert.ok(sp.price.shelf / sp.pieceFt <= 3, 'plausible $ per foot');
    if (!/alumin/i.test(sp.name)) assert.match(c.sub?.why || '', /aluminum/i, `fallback at ${store} says why`);
  }
});
