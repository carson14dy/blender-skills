// Missoula supplier prices: pure helpers (formatting, $/square, basket estimate) and the DOM panels the supplier
// cards use. Data: catalog/suppliers/missoula-prices.json (built from handoffs/suppliers-mt/prices/prices.json).
// Every figure is a retail shelf price read from a public website on the date shown. Nothing here is a quote.

import { buildQuote } from './quote.js';

export const money = (x, d = 2) => (x == null || Number.isNaN(x) ? '' : `$${Number(x).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d })}`);
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
/** '2026-12-08' -> 'Dec 8, 2026' (no time-zone shift). */
export function fmtDay(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '');
  return m ? `${MONTHS[Number(m[2]) - 1]} ${Number(m[3])}, ${m[1]}` : '';
}
export const ROLE_LABEL = { cheapest: 'Cheapest', popular: 'Most reviewed', instock: 'Cheapest in stock', branded: 'Cheapest named brand' };
export const STOCK_LABEL = { in: 'In stock here', out: 'Not in stock here', store: 'Store only: ask the store', browse: 'Browse only: ask the store' };

/** $ per square (100 sq ft) from a price and the stated sq ft one unit covers. Never assumes 3 bundles per square. */
export const perSquare = (price, sqft) => (price > 0 && sqft > 0 ? Math.round((price / sqft) * 10000) / 100 : null);
export const bundlesPerSquare = (sqft) => (sqft > 0 ? Math.round((100 / sqft) * 1000) / 1000 : null);
export const perFoot = (price, lf) => (price > 0 && lf > 0 ? Math.round((price / lf) * 1000) / 1000 : null);

/** One short stock phrase for a row: 'In stock here (743)', 'Not in stock here', 'Store only: ask the store', or ''. */
export function stockText(r) {
  const base = STOCK_LABEL[r.st] || 'Stock not shown';
  return r.st === 'in' && r.q ? `${base} (${r.q})` : base;
}

/** Unit-price columns for a line: [$/unit text, per-square / per-foot text]. */
export function unitTexts(r, kind, unit) {
  const per = r.per && !['each', 'package'].includes(r.per) ? r.per.replace(/\(.*\)/, '').trim() : unit;
  const first = `${money(r.p)} ${r.per === 'each' || !r.per ? 'each' : 'per ' + per}`.replace('each each', 'each');
  let second = '';
  if (kind === 'area' && r.ps != null) second = `${money(r.ps)}/sq`;
  else if (kind === 'linear' && r.plf != null) second = `${money(r.plf, 2)}/ft`;
  else if (kind === 'unit' && r.p1000 != null) second = `${money(r.p1000)} per 1,000`;
  return [first, second];
}

/** Bulk text: '39+ bundles: $41.37 each ($126.13/sq)' or ''. */
export function bulkText(r) {
  if (!r.bulk) return '';
  return `${r.bulk.q}+ ${r.per === 'roll' ? 'rolls' : 'bundles'}: ${money(r.bulk.p)} each${r.bulk.ps != null ? ` (${money(r.bulk.ps)}/sq)` : ''}`;
}

/**
 * A compact price row (from missoula-prices.json) or a catalog product as a quote.js product at one store, so the
 * estimate and the List tab run the same quantity rules (they cannot drift apart).
 */
function asProduct(row, slot, store) {
  if (row.price || row.coverage) return row; // already a catalog product (the List's own choice)
  const kind = { covering: 'architectural', underlayment: 'synthetic', iceWater: 'iceWater' }[slot];
  const price = { shelf: row.p, per: slot === 'covering' ? 'bundle' : (row.per && row.per !== 'each' ? row.per : 'roll') };
  if (row.bulk) price.bulk = { q: row.bulk.q, p: row.bulk.p };
  return { id: `est-${slot}`, store, layer: slot, kind, category: slot === 'covering' ? 'shingle' : undefined, name: row.n, url: row.u, price, coverage: row.cov ? { sqft: row.cov } : null };
}

/**
 * Basket estimate for the roof: shingles, underlayment and ice and water at one store. It builds a real quote with the List
 * tab's own rules (waste on the shingles, 10% laps on underlayment and ice and water, whole bundles and rolls, the bulk
 * price from the product's bulk quantity), so for the same inputs and products it equals the List tab's lines.
 * opts: { squares, waste (percent), iceSqft, mode: 'list' | 'cheapest' | 'popular', choices: { covering, underlayment, iceWater } (catalog
 * products, for mode 'list'), today }.
 * Returns { lines: [{ key, label, product, qty, unit, unitPrice, bulk, cost, status, note, why }], total, perSquare, missing, notes } or null.
 */
export function basketEstimate(storeLines, opts, storeId = 'homedepot-3102') {
  const squares = Number(opts.squares);
  if (!(squares > 0)) return null;
  const mode = opts.mode || 'cheapest';
  const rows = (key) => storeLines?.[key]?.rows || [];
  const named = (key) => rows(key).find((r) => r.role === 'branded') || rows(key).find((r) => !r.ub) || rows(key)[0] || null;
  const pick = {
    covering: mode === 'popular' ? rows('architecturalShingle').find((r) => r.role === 'popular') || rows('architecturalShingle')[0] : rows('architecturalShingle')[0],
    underlayment: named('syntheticUnderlayment'), iceWater: named('iceWater'),
  };
  const products = [], selections = {};
  for (const slot of ['covering', 'underlayment', 'iceWater']) {
    const src = mode === 'list' ? opts.choices?.[slot] : pick[slot];
    if (!src) continue;
    const p = asProduct(src, slot, storeId);
    const pr = mode === 'list' ? { ...p, store: storeId } : p;
    products.push(pr); selections[slot] = { [storeId]: { productId: pr.id, color: null } };
  }
  if (!products.length) return null;
  const ice = Number(opts.iceSqft) || 0;
  const q = { areaSqft: squares * 100, squares, eaveFt: 0, rakeFt: 0, ridgeFt: 0, hipFt: 0, valleyFt: 0, iceSqft: ice, iceRows: 0, ventFt: 0, nailCount: 0, deckRepairSheets: 0, category: 'shingle' };
  const quote = buildQuote({ q, job: { waste: { pct: Math.max(0, Number(opts.waste) || 0), source: 'typed' }, selections }, catalog: { stores: { [storeId]: {} }, products }, today: opts.today || '2026-12-09', stores: [storeId] });
  const lines = [], missing = [];
  for (const l of quote.lines) {
    if (!['covering', 'underlayment', 'iceWater'].includes(l.slot)) continue;
    const c = l.cells[storeId];
    const label = { covering: 'Architectural shingles', underlayment: 'Synthetic underlayment', iceWater: 'Ice and water shield' }[l.slot];
    if (c.lineTotal == null) missing.push(label);
    lines.push({ key: l.slot, label, product: c.name, qty: c.qty, unit: c.noun || c.unit, unitPrice: c.unitPrice, bulk: c.bulkApplied, cost: c.lineTotal, status: c.status,
      why: c.lineTotal == null ? (c.status === 'noPrice' ? 'No online price, ask the store' : c.why || 'not priced') : null,
      note: `${l.basis.text}${l.allowance ? ` + ${l.allowance.text}` : ''} = ${Math.round(l.need.value * 100) / 100} ${l.need.unit}${c.bulkApplied ? '; bulk price' : ''}` });
  }
  const total = round2(lines.reduce((sum, l) => sum + (l.cost || 0), 0));
  return { lines, total, perSquare: round2(total / squares), missing, quote,
    notes: ['Estimate only.', 'Shingles, underlayment and ice and water only. Not included: hip and ridge cap, starter, drip edge, flashing, vents, nails, sealant, tax, delivery, labor.', 'Same quantity rules as the List tab: waste on the shingles, 10% laps on the rest.'] };
}
const round2 = (x) => Math.round(x * 100) / 100;

/** Everything the card needs for one supplier: { kind: 'public' | 'badge', ... }, never empty. */
export function supplierPriceInfo(prices, slug) {
  const e = prices?.suppliers?.[slug];
  if (!e) return { kind: 'badge', badge: 'Prices not online', why: 'No price information was collected for this supplier.' };
  if (e.pricing === 'public') return { kind: 'public', store: e.store, entry: e, storeInfo: prices.stores[e.store], lines: prices.lines[e.store] || {} };
  return { kind: 'badge', pricing: e.pricing, badge: e.badge, why: e.why, fa: e.fa, conf: e.conf };
}

// ---------------------------------------------------------------------------------------------------------------------
// DOM

const put = (parent, ...kids) => { parent.append(...kids.flat().filter((k) => k != null && k !== false && k !== '')); return parent; };

/** One-line badge for a supplier with no public prices. */
export function badgeNode(el, info) {
  return el('p', { class: `dir-nopx px-${info.pricing || 'none'}`, 'data-pricing': info.pricing || 'none' },
    el('span', { class: 'px-badge' }, info.badge),
    info.why ? el('span', { class: 'dir-dim' }, ` ${info.why}`) : null,
    info.fa ? el('span', { class: 'dir-dim' }, ` Checked ${fmtDay(info.fa)}.`) : null);
}

/** One sentence on how the prices were re-checked on a second path. */
export function priceCheckText(acc, st) {
  const day = fmtDay(acc.checked);
  if (st.scope !== 'store') return `Price check: ${acc.murdochs.matched} of ${acc.murdochs.sampled} Murdoch's prices matched on a second read of the product page on ${day}.`;
  const cant = acc.sampled - acc.match - acc.mismatch;
  return `Price check: ${acc.match} of ${acc.sampled} sampled Home Depot prices matched on a second read of the product page on ${day}${acc.mismatch ? `; ${acc.mismatch} differed` : '; none differed'}${cant ? `; ${cant} could not be re-read (store-only items show no price on their page, or the page was gone)` : ''}.`;
}

/** The price table for one store (a details block). */
export function pricePanel(el, prices, info, { estimate } = {}) {
  const st = info.storeInfo;
  const title = st.scope === 'store' ? `Prices at ${st.name}` : `Prices at ${st.name.replace(/ \(online price\)/, '')} (online)`;
  const asof = fmtDay(st.asof);
  const d = el('details', { class: 'dir-price', 'data-store': info.store });
  d.append(el('summary', {}, title, el('span', { class: 'dir-dim' }, ` · as of ${asof}`)));
  put(d, el('p', { class: 'px-label' }, prices.label.replace('{date}', asof) + (st.rechecked ? ` Re-checked ${fmtDay(st.rechecked)}.` : '')));
  if (st.hdz && st.hdz.listed) put(d, el('p', { class: 'px-note' }, `GAF Timberline HDZ is Browse Only here: ${st.hdz.listed} colors are listed with no online price, so ask the store. The shingle prices shown are Owens Corning and other GAF lines.`));
  for (const n of st.notes || []) put(d, el('p', { class: 'px-note dir-dim' }, n));
  const table = el('table', { class: 'px-table' });
  table.append(el('thead', {}, el('tr', {}, ...['Product', 'Price', 'Per square / foot', 'Stock', 'Fetched'].map((h) => el('th', { scope: 'col' }, h)))));
  for (const b of prices.basket) {
    const line = info.lines[b.key];
    if (!line) continue;
    const grp = el('tbody', { class: 'px-line', 'data-line': b.key });
    put(grp, el('tr', { class: 'px-lh' }, el('th', { scope: 'rowgroup', colspan: '5' }, b.label, el('small', { class: 'dir-dim' }, ` ${line.priced} of ${line.n} listed have an online price`))));
    if (!line.rows.length) put(grp, el('tr', { class: 'px-none' }, el('td', { colspan: '5' }, 'No online price: ask the store.')));
    for (const r of line.rows) {
      const [unitText, normText] = unitTexts(r, b.kind, b.unit);
      const sale = r.w ? el('span', { class: 'px-was' }, ` was ${money(r.w)}`) : null;
      const bulk = bulkText(r);
      put(grp, el('tr', { class: `px-r role-${r.role}`, 'data-line': b.key, 'data-role': r.role },
        el('td', { class: 'px-prod', 'data-l': 'Product' },
          el('span', { class: 'px-role' }, ROLE_LABEL[r.role] || r.role), ' ',
          r.u ? el('a', { href: r.u, target: '_blank', rel: 'noopener noreferrer' }, r.n) : r.n,
          r.ub ? el('span', { class: 'px-ub', title: 'No recognised manufacturer name on the listing' }, ' No-name brand') : (r.b ? el('span', { class: 'dir-dim' }, ` ${r.b}`) : null)),
        el('td', { class: 'px-price', 'data-l': 'Price' }, el('b', {}, unitText), sale, bulk ? el('div', { class: 'px-bulk' }, bulk) : null),
        el('td', { class: 'px-norm', 'data-l': b.kind === 'linear' ? 'Per foot' : 'Per square' }, normText ? el('b', {}, normText) : '', r.cov ? el('div', { class: 'dir-dim' }, `${r.cov} sq ft each`) : r.lf ? el('div', { class: 'dir-dim' }, `${r.lf} ft each`) : null),
        el('td', { class: 'px-stock', 'data-l': 'Stock' }, stockText(r)),
        el('td', { class: 'px-fa dir-dim', 'data-l': 'Fetched' }, fmtDay(r.fa))));
    }
    table.append(grp);
  }
  put(d, el('div', { class: 'px-scroll' }, table));
  if (info.lines.iceWater?.rows?.some((r) => r.ub)) put(d, el('p', { class: 'px-note' }, 'Ice and water: the cheapest listing is a no-name marketplace brand. The cheapest named brand is shown next to it.'));
  put(d, el('p', { class: 'px-note dir-dim' }, priceCheckText(prices.accuracy, st)));
  if (estimate && info.lines.architecturalShingle) put(d, estimate(info));
  return d;
}

/**
 * The basket estimate block for one store. `state` is shared by all cards: { squares, waste, iceSqft, mode }.
 * `studio`: { quantities(), choices(storeId), waste(), setWaste(pct) } from the studio (all optional). With the studio's roof the
 * squares, ice and water area and waste start from the List tab, the products can be "the List's choices", and the numbers agree
 * with the List tab's lines for the same inputs.
 */
export function estimateNode(el, prices, info, state, studio = {}) {
  const box = el('details', { class: 'px-est', 'data-store': info.store });
  box.append(el('summary', {}, 'Basket estimate for this roof ', el('span', { class: 'dir-dim' }, '(estimate only)')));
  const out = el('div', { class: 'px-eout', 'aria-live': 'polite' });
  const inputs = () => {
    let q = null, choices = null, listWaste = null;
    try { q = studio.quantities?.() || null; } catch (_) { q = null; }
    try { choices = studio.choices?.(info.store) || null; } catch (_) { choices = null; }
    try { listWaste = studio.waste?.()?.pct ?? null; } catch (_) { listWaste = null; }
    const squares = state.squares ?? (q?.squares ? Math.round(q.squares * 100) / 100 : null);
    const ice = state.iceSqft ?? (q?.iceSqft > 0 ? Math.round(q.iceSqft) : 0);
    const waste = state.waste ?? (listWaste != null ? listWaste : 10);
    const mode = state.mode || (choices?.covering ? 'list' : 'cheapest');
    return { q, choices, squares, ice, waste, mode };
  };
  const num = (key, label, step) => el('label', { class: 'px-in' }, el('span', { class: 'sf-k' }, label),
    el('input', { type: 'number', min: '0', step, inputmode: 'decimal', 'data-k': key, oninput: (e) => {
      const v = e.target.value === '' ? null : Number(e.target.value);
      if (key === 'squares') state.squares = v; else if (key === 'ice') state.iceSqft = v; else { state.waste = v ?? 0; try { studio.setWaste?.(v ?? 0); } catch (_) { /* the List keeps its own */ } }
      draw(false);
    } }));
  const sel = el('select', { 'data-k': 'mode', onchange: (e) => { state.mode = e.target.value; draw(false); } });
  const note = el('p', { class: 'px-note dir-dim' });
  const fields = { squares: num('squares', 'Roof squares', '0.01'), waste: num('waste', 'Waste % (shingles)', '1'), ice: num('ice', 'Ice and water sq ft', '10') };
  const draw = (sync = true) => {
    if (studio.locked?.()) {     // a desk estimate has no priced list or basket until it is field-confirmed
      out.innerHTML = '';
      out.append(el('p', { class: 'hint px-locked' }, 'Locked: this roof is a desk estimate from a 2019 survey. Fill in the field-confirm form on the List tab (a pitch-gauge reading on every main face and two tape lengths) to unlock the basket estimate.'));
      return;
    }
    const i = inputs();
    if (sync) for (const [k, v] of [['squares', i.squares], ['waste', i.waste], ['ice', i.ice]]) { const inp = fields[k].querySelector('input'); if (document.activeElement !== inp) inp.value = v ?? ''; }
    sel.innerHTML = '';
    for (const [v, t] of [...(i.choices?.covering ? [['list', "The List tab's choices"]] : []), ['cheapest', 'Cheapest listed'], ['popular', 'Most reviewed shingle']]) sel.append(el('option', { value: v, selected: i.mode === v }, t));
    note.textContent = i.q?.squares ? `Starts from the studio roof (${i.q.squares.toFixed(2)} squares) and the List tab's waste. Change any number.` : 'No roof measured yet: type the roof squares.';
    const est = basketEstimate(info.lines, { squares: i.squares, waste: i.waste, iceSqft: i.ice, mode: i.mode, choices: i.choices }, info.store);
    out.innerHTML = '';
    if (!est) { out.append(el('p', { class: 'hint' }, 'Enter the roof squares to see an estimate.')); return; }
    const t = el('table', { class: 'px-table px-etable' });
    t.append(el('thead', {}, el('tr', {}, ...['Line', 'Qty', 'Each', 'Cost'].map((h) => el('th', { scope: 'col' }, h)))));
    const tb = el('tbody');
    for (const l of est.lines) {
      tb.append(el('tr', { 'data-line': l.key }, el('th', { scope: 'row', 'data-l': 'Line' }, l.label, el('small', { class: 'dir-dim' }, (l.product || '').slice(0, 70))),
        el('td', { 'data-l': 'Qty' }, l.qty != null ? `${l.qty} ${l.unit || ''}`.trim() : ''), el('td', { 'data-l': 'Each' }, l.unitPrice != null ? money(l.unitPrice) + (l.bulk ? ' bulk' : '') : ''),
        el('td', { 'data-l': 'Cost' }, l.cost != null ? el('b', {}, money(l.cost)) : el('span', { class: 'px-noprice' }, l.why))));
    }
    tb.append(el('tr', { class: 'px-total' }, el('th', { scope: 'row', colspan: '3' }, est.missing.length ? 'Total so far (without the unpriced line)' : `Total (${money(est.perSquare)} per square)`), el('td', {}, el('b', { class: 'px-etotal' }, money(est.total)))));
    t.append(tb);
    put(out, t, ...est.lines.map((l) => el('p', { class: 'px-note dir-dim' }, `${l.label}: ${l.note}.`)), el('p', { class: 'px-note' }, el('b', {}, est.notes[0]), ' ', est.notes.slice(1).join(' ')));
  };
  put(box, note, el('div', { class: 'px-inputs' }, fields.squares, fields.waste, fields.ice, el('label', { class: 'px-in' }, el('span', { class: 'sf-k' }, 'Products'), sel)), out);
  box.addEventListener('toggle', () => { if (box.open) draw(true); });
  box.redraw = () => draw(true);
  return box;
}
