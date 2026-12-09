// Missoula supplier prices: pure helpers (formatting, $/square, basket estimate) and the DOM panels the supplier
// cards use. Data: catalog/suppliers/missoula-prices.json (built from handoffs/suppliers-mt/prices/prices.json).
// Every figure is a retail shelf price read from a public website on the date shown. Nothing here is a quote.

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
 * Basket estimate for the roof: shingles, underlayment and ice and water, from one store's lines.
 * opts: { squares, waste (percent), iceSqft, shingle: 'cheapest' | 'popular' }.
 * Shingles: bundles = ceil(squares x (1 + waste) x bundles per square from the stated coverage); the bulk price
 * applies from the product's bulk quantity. Underlayment and ice and water: rolls = ceil(area x (1 + waste) / roll coverage).
 * Returns { lines: [{ key, label, product, qty, unit, unitPrice, bulk, cost, note }], total, perSquare, notes } or null.
 */
export function basketEstimate(storeLines, opts) {
  const squares = Number(opts.squares);
  if (!storeLines || !(squares > 0)) return null;
  const w = 1 + Math.max(0, Number(opts.waste) || 0) / 100;
  const pick = (key, want) => {
    const rows = storeLines[key]?.rows || [];
    return (want && rows.find((r) => r.role === want)) || null;
  };
  const named = (key) => pick(key, 'branded') || rowsNamed(storeLines[key]?.rows || []);
  const out = [];
  const arch = pick('architecturalShingle', opts.shingle === 'popular' ? 'popular' : 'cheapest') || pick('architecturalShingle', 'cheapest');
  if (arch?.cov) {
    const bundles = Math.ceil(squares * w * (100 / arch.cov) - 1e-9);
    const useBulk = arch.bulk && bundles >= arch.bulk.q;
    const unitPrice = useBulk ? arch.bulk.p : arch.p;
    out.push({ key: 'architecturalShingle', label: 'Architectural shingles', product: arch.n, qty: bundles, unit: 'bundles', unitPrice, bulk: !!useBulk, cost: round2(bundles * unitPrice), url: arch.u,
      note: `${squares.toFixed(1)} sq + ${opts.waste || 0}% waste at ${(100 / arch.cov).toFixed(2)} bundles per square (${arch.cov} sq ft per bundle)${useBulk ? `, bulk price from ${arch.bulk.q} bundles` : ''}` });
  }
  const rollLine = (key, label, area, row) => {
    if (!row?.cov || !(area > 0)) return;
    const rolls = Math.ceil((area * w) / row.cov - 1e-9);
    out.push({ key, label, product: row.n, qty: rolls, unit: 'rolls', unitPrice: row.p, bulk: false, cost: round2(rolls * row.p), url: row.u,
      note: `${Math.round(area)} sq ft + ${opts.waste || 0}% over ${row.cov} sq ft per roll${row.ub ? ' (no-name brand)' : ''}` });
  };
  rollLine('syntheticUnderlayment', 'Synthetic underlayment', squares * 100, named('syntheticUnderlayment'));
  rollLine('iceWater', 'Ice and water shield', Number(opts.iceSqft) || 0, named('iceWater'));
  if (!out.length) return null;
  const total = round2(out.reduce((s, l) => s + l.cost, 0));
  return { lines: out, total, perSquare: round2(total / squares),
    notes: ['Estimate only.', 'Shingles, underlayment and ice and water only. Not included: hip and ridge cap, starter, drip edge, flashing, vents, nails, sealant, tax, delivery, labor.', 'Underlayment and ice and water use the cheapest named brand.'] };
}
const round2 = (x) => Math.round(x * 100) / 100;
/** The cheapest row that is not a no-name brand, or the cheapest row. */
function rowsNamed(rows) { return rows.find((r) => !r.ub) || rows[0] || null; }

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

/** The basket estimate block for one store. `state` is shared by all cards: { squares, waste, iceSqft, shingle }. */
export function estimateNode(el, prices, info, state, studioQ) {
  const box = el('details', { class: 'px-est', 'data-store': info.store });
  box.append(el('summary', {}, 'Basket estimate for this roof ', el('span', { class: 'dir-dim' }, '(estimate only)')));
  const out = el('div', { class: 'px-eout', 'aria-live': 'polite' });
  const num = (id, label, get, set, step) => el('label', { class: 'px-in' }, el('span', { class: 'sf-k' }, label),
    el('input', { type: 'number', min: '0', step, inputmode: 'decimal', value: get() ?? '', 'data-k': id, oninput: (e) => { set(e.target.value === '' ? null : Number(e.target.value)); draw(); } }));
  function draw() {
    const q = studioQ?.() || null;
    const sq = state.squares ?? (q?.squares ? Math.round(q.squares * 10) / 10 : null);
    const ice = state.iceSqft ?? (q?.iceSqft > 0 ? Math.round(q.iceSqft) : q?.eaveFt > 0 ? Math.round(q.eaveFt * 3) : 0);
    const est = basketEstimate(info.lines, { squares: sq, waste: state.waste, iceSqft: ice, shingle: state.shingle });
    out.innerHTML = '';
    if (!est) { out.append(el('p', { class: 'hint' }, 'Enter the roof squares to see an estimate.')); return; }
    const t = el('table', { class: 'px-table px-etable' });
    t.append(el('thead', {}, el('tr', {}, ...['Line', 'Qty', 'Each', 'Cost'].map((h) => el('th', { scope: 'col' }, h)))));
    const tb = el('tbody');
    for (const l of est.lines) {
      tb.append(el('tr', { 'data-line': l.key }, el('th', { scope: 'row', 'data-l': 'Line' }, l.label, el('small', { class: 'dir-dim' }, l.product.slice(0, 70))),
        el('td', { 'data-l': 'Qty' }, `${l.qty} ${l.unit}`), el('td', { 'data-l': 'Each' }, money(l.unitPrice) + (l.bulk ? ' bulk' : '')), el('td', { 'data-l': 'Cost' }, el('b', {}, money(l.cost)))));
    }
    tb.append(el('tr', { class: 'px-total' }, el('th', { scope: 'row', colspan: '3' }, `Total (${money(est.perSquare)} per square)`), el('td', {}, el('b', { class: 'px-etotal' }, money(est.total)))));
    t.append(tb);
    put(out, t, ...est.lines.map((l) => el('p', { class: 'px-note dir-dim' }, `${l.label}: ${l.note}.`)), el('p', { class: 'px-note' }, el('b', {}, est.notes[0]), ' ', est.notes.slice(1).join(' ')));
    state._shown = { squares: sq, ice };
  }
  const q0 = studioQ?.();
  put(box,
    el('p', { class: 'px-note dir-dim' }, q0?.squares ? `Starts from the roof squares in the studio (${q0.squares.toFixed(1)}). Change any number.` : 'No roof measured yet: type the roof squares.'),
    el('div', { class: 'px-inputs' },
      num('squares', 'Roof squares', () => state.squares ?? (q0?.squares ? Math.round(q0.squares * 10) / 10 : null), (v) => { state.squares = v; }, '0.1'),
      num('waste', 'Waste %', () => state.waste, (v) => { state.waste = v ?? 0; }, '1'),
      num('ice', 'Ice and water sq ft', () => state.iceSqft ?? (q0?.iceSqft > 0 ? Math.round(q0.iceSqft) : q0?.eaveFt > 0 ? Math.round(q0.eaveFt * 3) : 0), (v) => { state.iceSqft = v; }, '10'),
      el('label', { class: 'px-in' }, el('span', { class: 'sf-k' }, 'Shingle'),
        el('select', { 'data-k': 'shingle', onchange: (e) => { state.shingle = e.target.value; draw(); } },
          el('option', { value: 'cheapest', selected: state.shingle !== 'popular' }, 'Cheapest'), el('option', { value: 'popular', selected: state.shingle === 'popular' }, 'Most reviewed')))),
    out);
  box.addEventListener('toggle', () => { if (box.open) draw(); });
  box.redraw = draw;
  return box;
}
