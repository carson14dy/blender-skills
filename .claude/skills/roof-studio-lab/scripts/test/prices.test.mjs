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

test('basket estimate math', () => {
  const L = prices.lines['homedepot-3102'];
  const e = M.basketEstimate(L, { squares: 25, waste: 10, iceSqft: 300 });
  const sh = e.lines.find((l) => l.key === 'architecturalShingle');
  assert.equal(sh.qty, Math.ceil(25 * 1.1 * (100 / 32.8) - 1e-9));   // 84
  assert.equal(sh.qty, 84); assert.equal(sh.bulk, true); assert.equal(sh.unitPrice, 41.37); assert.equal(sh.cost, 3475.08);
  const u = e.lines.find((l) => l.key === 'syntheticUnderlayment'); assert.equal(u.qty, 3);
  const ice = e.lines.find((l) => l.key === 'iceWater'); assert.equal(ice.qty, 2); assert.equal(ice.cost, 216); // named brand, 300 sf + 10% over 200 sf rolls
  near(e.total, e.lines.reduce((s, l) => s + l.cost, 0), 0.001);
  near(e.perSquare, e.total / 25, 0.011);
  assert.ok(e.notes[0].startsWith('Estimate only'));
  // below the bulk quantity: shelf price
  const small = M.basketEstimate(L, { squares: 5, waste: 10, iceSqft: 0 });
  const s1 = small.lines.find((l) => l.key === 'architecturalShingle');
  assert.equal(s1.qty, 17); assert.equal(s1.bulk, false); assert.equal(s1.unitPrice, 45.97);
  assert.equal(small.lines.find((l) => l.key === 'iceWater'), undefined);
  assert.equal(M.basketEstimate(L, { squares: 0, waste: 10 }), null);
  assert.equal(M.basketEstimate({}, { squares: 10, waste: 10 }), null);
});

test('the price bundle is small and has no external links except product pages', () => {
  const file = path.join(SITE, 'catalog/suppliers/missoula-prices.json');
  assert.ok(fs.statSync(file).size < 300 * 1024);
  const hosts = new Set();
  JSON.stringify(prices, (k, v) => { if (k === 'u' && typeof v === 'string') hosts.add(new URL(v).host); return v; });
  assert.deepEqual([...hosts].sort(), ['www.homedepot.com', 'www.murdochs.com']);
});
