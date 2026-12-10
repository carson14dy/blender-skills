// Supplier directory (Missoula region): city dropdown, 30/50/100 mile radius, centre point, type and class
// filters, supplier cards with logos, and a labelled delivery placeholder. Data: catalog/suppliers/missoula.json
// (built from handoffs/suppliers-mt/suppliers.json). Nothing here is a quote: every delivery figure is an
// assumed range from the settings below, and every claim about stock names how well it is backed.

const LS_KEY = 'rls.dir';
import { createSatMap, MAP_CREDIT } from './supplier-map.js';
import { supplierPriceInfo, badgeNode, pricePanel, estimateNode } from './supplier-prices.js';
import { resolveCentre } from './legacy-names.js';

export const MODEL_LABEL = { distributor: 'Distributor', bigBox: 'Big box', lumberYard: 'Lumber yard', none: 'No delivery expected' };
const CLASS_LABEL = { total: 'Total', semi: 'Semi' };
const CAT_LABEL = { steepSlope: 'Shingles', underlayment: 'Underlayment', metalFlashing: 'Flashing', ventilation: 'Vents',
  fastenersSealants: 'Nails and sealant', metalRoofing: 'Metal roofing', lowSlope: 'Low slope', otherExterior: 'Gutters and siding', service: 'Tools and service' };
const FLAG_LABEL = { shingles: 'shingles', ridgeCaps: 'ridge caps', underlayment: 'underlayment', iceWater: 'ice and water shield',
  dripEdgeFlashing: 'drip edge and flashing', vents: 'vents', nailsFasteners: 'roofing nails' };
const DEFAULTS = {
  perMile: 0.70, // self-haul vehicle cost, $ per mile (assumed; check the current IRS business rate)
  bigBox: { lo: 59, hi: 199 }, // flat, ground drop only
  lumberYard: { baseLo: 0, baseHi: 75, freeMi: 20, perMileLo: 2, perMileHi: 4, roofLo: 0, roofHi: 100 },
  distributor: { baseLo: 0, baseHi: 150, freeMi: 30, perMileLo: 2, perMileHi: 4, roofLo: 0, roofHi: 100 },
  fuelHi: 0.08, // high case adds a fuel surcharge of this fraction
};
export const defaultSettings = () => JSON.parse(JSON.stringify(DEFAULTS));

const rad = (d) => (d * Math.PI) / 180;
export function haversineMi(a, b, c, d) {
  const p = Math.sin(rad(c - a) / 2) ** 2 + Math.cos(rad(a)) * Math.cos(rad(c)) * Math.sin(rad(d - b) / 2) ** 2;
  return 2 * 3958.8 * Math.asin(Math.sqrt(p));
}
const round5 = (n) => Math.round(n / 5) * 5;
const usd = (n) => `$${Math.round(n).toLocaleString('en-US')}`;

/** Delivery placeholder: { kind: 'range'|'beyond'|'none', lo, hi, text }. Never a quote. */
export function deliveryEstimate(s, roadMi, cfg = DEFAULTS) {
  const pub = s.dp || null;
  if (s.dm === 'none') return { kind: 'none', text: 'No delivery expected from this kind of store' };
  if (pub?.radiusMi && roadMi > pub.radiusMi) return { kind: 'beyond', text: `Beyond its published ${pub.radiusMi}-mile delivery radius` };
  if (s.dm === 'bigBox') return { kind: 'range', lo: cfg.bigBox.lo, hi: cfg.bigBox.hi, text: 'flat fee, ground drop only' };
  const m = cfg[s.dm] || cfg.distributor;
  const extra = Math.max(0, roadMi - m.freeMi);
  let lo = m.baseLo + m.perMileLo * extra;
  let hi = m.baseHi + m.perMileHi * extra;
  if (pub?.fee != null) { lo = Math.max(lo, pub.fee); hi = Math.max(pub.fee, Math.min(hi, pub.fee + m.perMileHi * extra)); }
  if (s.rt) { lo += m.roofLo; hi += m.roofHi; }
  hi *= 1 + cfg.fuelHi;
  return { kind: 'range', lo: round5(lo), hi: round5(hi), text: s.rt ? 'with rooftop or boom loading' : 'ground drop' };
}

export function selfHaul(roadMi, driveMin, cfg = DEFAULTS) {
  return { miles: roadMi * 2, cost: roadMi * 2 * cfg.perMile, hours: (driveMin * 2) / 60 };
}

/**
 * ctx: { el(tag, props, ...kids), toast(msg), jobLocation(): {lat, lon, label} | null }
 * Returns { node, load(), state, view() } where view() lists the suppliers the filters currently show.
 */
export function createDirectory(ctx) {
  const { el } = ctx;
  const put = (parent, ...kids) => parent.append(...kids.flat().filter((k) => k != null && k !== false && k !== ''));
  let data = null;
  let unver = [];
  let prices = null; // catalog/suppliers/missoula-prices.json (null when it did not load)
  const estState = { squares: null, waste: null, iceSqft: null, mode: null }; // shared by every basket estimate; null = start from the studio's roof and the List tab
  let failed = false;
  const st = { mode: 'radius', radius: 30, centre: 'home', city: 'all', classes: 'all', types: [], sort: 'best', custom: null, cfg: defaultSettings(), openCard: null, map: true, mapStyle: 'sat', mapTall: false };
  try { Object.assign(st, JSON.parse(localStorage.getItem(LS_KEY) || '{}')); } catch (_) { /* storage blocked */ }
  st.centre = resolveCentre(st.centre);   // a centre saved under its old name
  st.cfg = { ...defaultSettings(), ...(st.cfg || {}) };
  const save = () => { try { localStorage.setItem(LS_KEY, JSON.stringify({ mode: st.mode, radius: st.radius, centre: st.centre, city: st.city, classes: st.classes, types: st.types, sort: st.sort, custom: st.custom, cfg: st.cfg, map: st.map, mapStyle: st.mapStyle, mapTall: st.mapTall })); } catch (_) { /* ignore */ } };
  const node = el('div', { class: 'dir', id: 'supDir' });

  // ---- data helpers -----------------------------------------------------------------------------------------------
  const centres = () => {
    const base = data.centres.filter((c) => c.kind === 'home' || c.id === 'missoula');
    const job = ctx.jobLocation?.();
    const out = [...base];
    if (job && Number.isFinite(job.lat) && Number.isFinite(job.lon)) out.push({ id: 'job', name: `Job: ${job.label}`, kind: 'job', lat: job.lat, lon: job.lon });
    if (st.custom) out.push({ id: 'custom', name: 'Typed point', kind: 'custom', lat: st.custom.lat, lon: st.custom.lon });
    return out;
  };
  const centre = () => centres().find((c) => c.id === st.centre) || centres()[0];
  /** [straightMi, roadMi, driveMin, estimated] from the current centre */
  function dist(s, c = centre()) {
    const d = s.d[c.id];
    if (d) return [d[0], d[1], d[2], false];
    const straight = haversineMi(c.lat, c.lon, s.lat, s.lon);
    const road = straight * data.roadToStraight;
    return [straight, road, road * data.minPerMi, true];
  }
  const cities = () => {
    const m = new Map();
    for (const s of data.suppliers) {
      const key = s.place || s.cdp;
      if (!key) continue;
      const rec = m.get(key) || { name: key, unincorp: !s.place, n: 0 };
      rec.n++; m.set(key, rec);
    }
    return [...m.values()].sort((a, b) => b.n - a.n || a.name.localeCompare(b.name));
  };
  const types = () => [...new Set(data.suppliers.map((s) => s.type))];

  function view() {
    const c = centre();
    let list = data.suppliers.slice();
    if (st.classes === 'total') list = list.filter((s) => s.cls === 'total');
    if (st.types.length) list = list.filter((s) => st.types.includes(s.type));
    let outside = [];
    if (st.mode === 'radius') list = list.filter((s) => dist(s, c)[0] <= st.radius);
    else if (st.city !== 'all') {
      const inside = list.filter((s) => (s.place || s.cdp) === st.city);
      outside = list.filter((s) => s.city === st.city && (s.place || s.cdp) !== st.city);
      list = inside;
    }
    const ord = { total: 0, semi: 1 };
    const sorter = (a, b) => {
      const da = dist(a, c), db = dist(b, c);
      if (st.sort === 'drive') return da[2] - db[2];
      if (st.sort === 'distance') return da[0] - db[0];
      return ord[a.cls] - ord[b.cls] || da[0] - db[0];
    };
    return { list: list.sort(sorter), outside: outside.sort(sorter), centre: c };
  }

  // ---- controls ---------------------------------------------------------------------------------------------------
  function seg(options, get, set, label) {
    const w = el('div', { class: 'sf-seg', role: 'group', 'aria-label': label });
    for (const [v, text] of options) {
      w.append(el('button', { type: 'button', class: 'sf-segb', 'aria-pressed': String(get() === v), onclick: () => { set(v); save(); render(); } }, text));
    }
    return w;
  }
  const field = (label, control) => el('label', { class: 'dir-f' }, el('span', { class: 'sf-k' }, label), control);

  function controls() {
    const wrap = el('div', { class: 'dir-ctl' });
    put(wrap, seg([['city', 'By city'], ['radius', 'Within a radius']], () => st.mode, (v) => { st.mode = v; }, 'Find suppliers by'));
    if (st.mode === 'city') {
      const sel = el('select', { id: 'dirCity', 'aria-label': 'City', onchange: (e) => { st.city = e.target.value; save(); render(); } });
      sel.append(new Option(`All places (${data.suppliers.length})`, 'all'));
      for (const c of cities()) sel.append(new Option(`${c.name}${c.unincorp ? ' (unincorporated)' : ''} (${c.n})`, c.name));
      sel.value = st.city;
      if (sel.value !== st.city) { st.city = 'all'; sel.value = 'all'; }
      put(wrap, field('City', sel));
    } else {
      put(wrap, field('Radius', seg([[30, '30 mi'], [50, '50 mi'], [100, '100 mi']], () => st.radius, (v) => { st.radius = v; }, 'Radius in miles (straight line)')));
    }
    const csel = el('select', { id: 'dirCentre', 'aria-label': 'Centre point', onchange: (e) => { st.centre = e.target.value; save(); render(); } });
    for (const c of centres()) csel.append(new Option(c.kind === 'home' ? 'Home' : c.id === 'missoula' ? 'Missoula city centre' : c.name, c.id));
    csel.value = centre().id;
    put(wrap, field('Distances from', csel), pointBox());
    const active = (st.classes === 'total' ? 1 : 0) + st.types.length + (st.sort !== 'best' ? 1 : 0);
    const more = el('details', { class: 'dir-filters', open: active > 0 }, el('summary', {}, active ? `Filters and sort (${active} on)` : 'Filters and sort'));
    put(more, field('Show', seg([['all', 'Total + semi'], ['total', 'Total only']], () => st.classes, (v) => { st.classes = v; }, 'Which classes to show')));
    const chips = el('div', { class: 'dir-chips', role: 'group', 'aria-label': 'Supplier type' });
    for (const t of types()) {
      const on = st.types.includes(t);
      chips.append(el('button', { type: 'button', class: 'mat-pill', 'aria-pressed': String(on), onclick: () => { st.types = on ? st.types.filter((x) => x !== t) : [...st.types, t]; save(); render(); } }, t));
    }
    put(more, chips);
    const sort = el('select', { id: 'dirSort', 'aria-label': 'Sort', onchange: (e) => { st.sort = e.target.value; save(); render(); } },
      new Option('Class, then distance', 'best'), new Option('Drive time', 'drive'), new Option('Straight-line distance', 'distance'));
    sort.value = st.sort;
    put(more, field('Sort', sort));
    put(wrap, more);
    return wrap;
  }

  /** a point typed as "lat, lon" (paste it from a map): there is no geocoder inside the page */
  function pointBox() {
    const det = el('details', { class: 'dir-point' }, el('summary', {}, st.custom ? `Typed point: ${st.custom.lat.toFixed(4)}, ${st.custom.lon.toFixed(4)}` : 'Use a typed point (job address)'));
    const inp = el('input', { type: 'text', id: 'dirPoint', inputmode: 'decimal', placeholder: '46.8721, -113.9940', 'aria-label': 'Latitude, longitude', value: st.custom ? `${st.custom.lat}, ${st.custom.lon}` : '' });
    const msg = el('p', { class: 'hint' }, 'The page cannot look up an address. Paste the latitude and longitude of the job from a map. Distances to it are straight line times a typical road factor, labelled as estimates.');
    const go = el('button', { type: 'button', class: 'btn', onclick: () => {
      const m = inp.value.match(/(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)/);
      const lat = m ? Number(m[1]) : NaN, lon = m ? Number(m[2]) : NaN;
      if (!(lat > 44 && lat < 49.5 && lon < -103 && lon > -118)) { ctx.toast('Enter a Montana point such as 46.87, -113.99'); return; }
      st.custom = { lat, lon }; st.centre = 'custom'; save(); render();
    } }, 'Use this point');
    const clear = el('button', { type: 'button', class: 'btn', hidden: !st.custom, onclick: () => { st.custom = null; if (st.centre === 'custom') st.centre = 'home'; save(); render(); } }, 'Clear');
    put(det, el('div', { class: 'sf-line' }, inp, go, clear), msg);
    det.open = !!st.custom && st.centre === 'custom';
    return det;
  }

  function settingsBox() {
    const c = st.cfg;
    const num = (obj, key, label, step = 1) => field(label, el('input', { type: 'number', min: '0', step: String(step), value: String(obj[key]), 'aria-label': label,
      onchange: (e) => { const v = Number(e.target.value); if (Number.isFinite(v) && v >= 0) { obj[key] = v; save(); renderList(); } } }));
    const det = el('details', { class: 'dir-settings' }, el('summary', {}, 'Delivery and self-haul assumptions (editable)'));
    put(det, el('p', { class: 'hint' }, 'These numbers are assumptions, not quotes. Replace them with real figures after the first order.'),
      num(c, 'perMile', 'Self-haul cost, $ per mile', 0.01),
      num(c.bigBox, 'lo', 'Big box delivery, low $'), num(c.bigBox, 'hi', 'Big box delivery, high $'),
      num(c.lumberYard, 'freeMi', 'Lumber yard free zone, road mi'), num(c.lumberYard, 'perMileLo', 'Lumber yard beyond zone, low $/mi', 0.25), num(c.lumberYard, 'perMileHi', 'Lumber yard beyond zone, high $/mi', 0.25),
      num(c.distributor, 'baseHi', 'Distributor local delivery, high $'), num(c.distributor, 'freeMi', 'Distributor free zone, road mi'), num(c.distributor, 'perMileLo', 'Distributor beyond zone, low $/mi', 0.25), num(c.distributor, 'perMileHi', 'Distributor beyond zone, high $/mi', 0.25),
      num(c.distributor, 'roofHi', 'Rooftop or boom loading, high $'),
      el('button', { type: 'button', class: 'btn', onclick: () => { st.cfg = defaultSettings(); save(); render(); } }, 'Reset assumptions'));
    return det;
  }

  // ---- map ----------------------------------------------------------------------------------------------------------
  function mapSvg(v) {
    const c = v.centre;
    const W = 320, H = 260;
    const kx = Math.cos(rad(c.lat)) * 69.17;
    const pts = [...v.list, ...v.outside].map((s) => ({ s, x: (s.lon - c.lon) * kx, y: -(s.lat - c.lat) * 69.0 }));
    const R = st.mode === 'radius' ? st.radius : Math.max(10, ...pts.map((p) => Math.hypot(p.x, p.y))) * 1.08;
    const sc = Math.min(W, H) / 2 / (R * 1.06);
    const X = (x) => W / 2 + x * sc, Y = (y) => H / 2 + y * sc;
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.setAttribute('class', 'dir-svg');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', `Map of ${v.list.length} suppliers around ${c.name}. Offline dot map, no street tiles.`);
    const add = (tag, attrs, text) => { const e = document.createElementNS(ns, tag); for (const [k, val] of Object.entries(attrs)) e.setAttribute(k, val); if (text) e.textContent = text; svg.append(e); return e; };
    for (const r of [30, 50, 100]) if (r * sc <= Math.max(W, H)) add('circle', { cx: W / 2, cy: H / 2, r: r * sc, class: r === st.radius && st.mode === 'radius' ? 'dir-ring on' : 'dir-ring' });
    for (const r of [30, 50, 100]) if (r * sc < H / 2 - 6) add('text', { x: W / 2 + 3, y: H / 2 - r * sc + 11, class: 'dir-rl' }, `${r} mi`);
    add('circle', { cx: W / 2, cy: H / 2, r: 4.5, class: 'dir-c' });
    for (const p of pts) {
      const a = add('circle', { cx: X(p.x), cy: Y(p.y), r: p.s.cls === 'total' ? 5 : 3.6, class: `dir-dot ${p.s.cls}`, tabindex: '0', 'data-slug': p.s.id });
      const t = document.createElementNS(ns, 'title'); t.textContent = `${p.s.name}, ${p.s.city} (${CLASS_LABEL[p.s.cls]})`; a.append(t);
      const go = () => { st.openCard = p.s.id; const card = node.querySelector(`[data-slug="${CSS.escape(p.s.id)}"].dir-card`); if (card) { card.querySelector('details')?.setAttribute('open', ''); card.scrollIntoView({ block: 'center', behavior: 'smooth' }); } };
      a.addEventListener('click', go); a.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
    }
    return svg;
  }

  // ---- cards --------------------------------------------------------------------------------------------------------
  function logo(s) {
    if (s.logo) return el('span', { class: `dir-logo${s.dark ? ' dark' : ''}` }, el('img', { src: `catalog/suppliers/${s.logo}`, alt: '', loading: 'lazy', decoding: 'async' }));
    return el('span', { class: 'dir-logo tile', 'aria-hidden': 'true' }, s.name[0]);
  }
  const basisText = { 'store page': 'backed by the store\'s own page', 'chain catalog': 'backed by the chain\'s online catalog', snippet: 'low confidence: chain site unreadable, search text only' };

  function badge(s) {
    const b = el('span', { class: `dir-badge ${s.cls} conf-${s.conf || 'none'}${s.own ? ' own' : ''}`, title: s.own ? 'Owner override' : basisText[s.basis] || '' }, CLASS_LABEL[s.cls] + (s.own ? ' · owner' : ''));
    return b;
  }

  function card(s, c) {
    const [straight, road, min, est] = dist(s, c);
    const dl = deliveryEstimate(s, road, st.cfg);
    const haul = selfHaul(road, min, st.cfg);
    const approx = est ? '≈ ' : '';
    const delivery = dl.kind === 'range'
      ? el('p', { class: 'dir-del' }, el('b', {}, 'Delivery: estimate '), `${usd(dl.lo)} to ${usd(dl.hi)}`, el('span', { class: 'dir-dim' }, ` (${dl.text}). Assumed, not a quote: confirm with the supplier.`))
      : el('p', { class: 'dir-del' }, el('b', {}, 'Delivery: '), dl.text, el('span', { class: 'dir-dim' }, '. Confirm with the supplier.'));
    const pub = s.dp ? el('p', { class: 'dir-pub' }, el('b', {}, 'Published: '), s.dp.note, s.dp.url ? el('a', { href: s.dp.url, target: '_blank', rel: 'noopener noreferrer' }, ' source') : null) : null;
    const inv = el('details', { class: 'dir-inv' }, el('summary', {}, 'What it sells for roofing'));
    const grid = el('ul', { class: 'dir-invl' });
    for (const [k, label] of Object.entries(CAT_LABEL)) {
      const [status, items] = s.inv?.[k] || ['unclear', []];
      grid.append(el('li', { class: `st-${status}` }, el('b', {}, label), el('span', {}, status === 'yes' ? (items.length ? items.join(', ') : 'yes') : status === 'no' ? 'no' : 'not confirmed')));
    }
    put(inv, grid, el('p', { class: 'hint' }, `Checked ${s.checked} from public pages only; nobody was called. Open: ${s.open}. Sells roofing: ${s.sells}.`));
    const flags = s.own ? el('p', { class: 'dir-miss' }, el('b', {}, 'Owner override: '), `total, though its online pages do not show: ${(s.unconf || []).map((f) => FLAG_LABEL[f] || f).join(', ') || 'nothing missing'}.`) : s.miss?.length ? el('p', { class: 'dir-miss' }, el('b', {}, s.cls === 'total' ? '' : 'Not confirmed for a whole re-roof: '), s.cls === 'total' ? 'All seven re-roof items confirmed.' : s.miss.map((f) => FLAG_LABEL[f] || f).join(', ')) : el('p', { class: 'dir-miss' }, 'All seven re-roof items confirmed.');
    const lowNote = s.note ? el('p', { class: s.own ? 'dir-own' : 'dir-low' }, s.note) : null;
    const pinfo = prices ? supplierPriceInfo(prices, s.id) : null;
    const priceBlock = !pinfo ? null : pinfo.kind === 'public'
      ? pricePanel(el, prices, pinfo, { estimate: (i) => estimateNode(el, prices, i, estState, ctx.studioEstimate || {}) })
      : badgeNode(el, pinfo);
    const place = s.inCity ? `${s.place} city limits` : s.cdp ? `${s.cdp} (unincorporated)` : `${s.city} area, outside city limits`;
    const root = el('li', { class: `dir-card ${s.cls}`, 'data-slug': s.id },
      el('div', { class: 'dir-top' }, logo(s),
        el('div', { class: 'dir-id' }, el('b', { class: 'dir-name' }, s.name), el('small', {}, `${s.type} · ${place}`)),
        badge(s)),
      el('p', { class: 'dir-dist' }, el('b', {}, `${approx}${road.toFixed(0)} mi by road, ${Math.round(min)} min`), el('span', { class: 'dir-dim' }, ` · ${straight.toFixed(1)} mi straight${est ? ' (estimated road)' : ''} from ${c.kind === 'home' ? 'home' : c.id === 'missoula' ? 'Missoula city centre' : c.name}`)),
      el('p', { class: 'dir-addr' }, `${s.addr}, ${s.city}, ${s.st}${s.zip ? ' ' + s.zip : ''}`),
      el('p', { class: 'dir-contact' },
        s.phone ? el('a', { href: `tel:${s.phone.replace(/[^\d+]/g, '')}` }, s.phone) : null,
        s.web ? el('a', { href: s.web, target: '_blank', rel: 'noopener noreferrer' }, 'Website') : null,
        s.hours ? el('span', { class: 'dir-dim' }, s.hours) : null),
      priceBlock, flags, el('p', { class: 'dir-basis dir-dim' }, `Class basis: ${s.basis}${s.conf ? ` (${s.conf} confidence)` : ''}`), lowNote, delivery, pub,
      el('p', { class: 'dir-haul' }, el('b', {}, 'Self-haul: '), `${approx}${haul.miles.toFixed(0)} mi round trip, about ${usd(haul.cost)} at $${st.cfg.perMile.toFixed(2)} a mile, ${haul.hours.toFixed(1)} h driving`),
      inv);
    return root;
  }

  // ---- render -------------------------------------------------------------------------------------------------------
  let listEl = null, headEl = null, mapEl = null, unverEl = null;
  let satCtl = null, satFailed = null, fitKey = '';
  const satHost = el('div', { class: 'dir-sat', id: 'dirSat' });

  function focusCard(id) {
    st.openCard = id;
    const card = node.querySelector(`.dir-card[data-slug="${CSS.escape(id)}"]`);
    if (!card) return;
    card.querySelector('details')?.setAttribute('open', '');
    card.scrollIntoView({ block: 'center', behavior: 'smooth' });
    card.classList.add('flash'); setTimeout(() => card.classList.remove('flash'), 1600);
  }

  /** The satellite map (MapLibre) or, when it cannot run, the dot map. */
  function drawMap(v) {
    mapEl.innerHTML = '';
    if (st.mapStyle === 'dots' || satFailed) {
      mapEl.append(mapSvg(v));
      if (satFailed) mapEl.append(el('p', { class: 'hint' }, `Satellite map unavailable (${satFailed}): showing the dot map.`));
      return;
    }
    mapEl.append(satHost);
    satHost.classList.toggle('tall', !!st.mapTall);
    if (!satHost.querySelector('.dir-tall')) satHost.append(el('button', { type: 'button', class: 'dir-tall mat-pill', onclick: () => { st.mapTall = !st.mapTall; save(); satHost.classList.toggle('tall', st.mapTall); satCtl?.resize(); } }, 'Bigger map'));
    const visible = new Set([...v.list, ...v.outside].map((x) => x.id));
    const key = `${v.centre.id}|${st.mode}|${st.radius}|${st.city}|${[...visible].sort().join(',')}`;
    const fit = key === fitKey ? null : (st.mode === 'radius' ? 'ring' : 'visible');
    const args = { centre: v.centre, ringMiles: st.mode === 'radius' ? st.radius : null, visible, fit };
    if (!satCtl) {
      satCtl = createSatMap(satHost, {
        suppliers: data.suppliers, logoUrl: (x) => (x.logo ? `catalog/suppliers/${x.logo}` : null),
        describe: (x) => { const d = dist(x, centre()); return { line: `${d[1].toFixed(0)} mi by road, ${Math.round(d[2])} min${d[3] ? ' (estimated)' : ''} · ${x.type}` }; },
        onPick: focusCard,
      });
      satCtl.ready.then(() => { fitKey = key; satCtl.update(args); }).catch((e) => { satFailed = e.message || 'error'; satCtl = null; if (listEl) renderList(); });
    } else satCtl.ready.then(() => { satCtl.update(args); if (fit) fitKey = key; }).catch(() => {});
  }
  function renderList() {
    if (!listEl) return;
    const v = view();
    listEl.innerHTML = '';
    const sentence = st.mode === 'radius' ? `${v.list.length} within ${st.radius} miles (straight line) of ${v.centre.kind === 'home' ? 'home' : v.centre.id === 'missoula' ? 'Missoula city centre' : v.centre.name}`
      : st.city === 'all' ? `${v.list.length} suppliers` : `${v.list.length} inside ${st.city} city limits${data.suppliers.find((s) => s.cdp === st.city && !s.place) ? ' (unincorporated)' : ''}`;
    headEl.textContent = `${sentence}${st.classes === 'total' ? ', total distributors only' : ''}`;
    if (mapEl) { mapEl.innerHTML = ''; if (st.map) drawMap(v); }
    if (!v.list.length) listEl.append(el('li', { class: 'hint' }, 'No suppliers match. Try a larger radius, another place, or clear the type filters.'));
    let last = null;
    for (const s of v.list) {
      if (st.sort === 'best' && s.cls !== last) { last = s.cls; listEl.append(el('li', { class: 'dir-h' }, s.cls === 'total' ? 'Total: can supply a whole re-roof' : 'Semi: sells some roofing materials')); }
      listEl.append(card(s, v.centre));
    }
    if (v.outside.length) {
      listEl.append(el('li', { class: 'dir-h' }, `${st.city} area, outside city limits (${v.outside.length})`));
      for (const s of v.outside) listEl.append(card(s, v.centre));
    }
    renderUnverified(v.centre);
  }

  /** Stores with no roofing item confirmed from public pages. They stay out of the main list until evidence promotes them. */
  function renderUnverified(c) {
    if (!unverEl) return;
    unverEl.innerHTML = '';
    const list = unver.filter((s) => (st.mode === 'radius' ? dist(s, c)[0] <= st.radius : st.city === 'all' || (s.place || s.cdp) === st.city || s.city === st.city)
      && (!st.types.length || st.types.includes(s.type))).sort((a, b) => dist(a, c)[0] - dist(b, c)[0]);
    unverEl.hidden = !unver.length;
    put(unverEl, el('summary', {}, `Not verified (${list.length}${list.length === unver.length ? '' : ' of ' + unver.length})`));
    const ul = el('ul', { class: 'dir-ulist' });
    for (const s of list) {
      const d = dist(s, c);
      ul.append(el('li', {}, el('b', {}, s.name), el('span', { class: 'dir-dim' }, ` ${s.type} · ${s.city} · ${d[1].toFixed(0)} mi by road${d[3] ? ' (estimated)' : ''}`),
        el('div', { class: 'dir-contact' }, s.phone ? el('a', { href: `tel:${s.phone.replace(/[^\d+]/g, '')}` }, s.phone) : null, s.web ? el('a', { href: s.web, target: '_blank', rel: 'noopener noreferrer' }, 'Website') : null)));
    }
    put(unverEl, el('p', { class: 'hint' }, 'No roofing material or accessory could be confirmed for these from public pages, and nothing shows they do not sell it. To promote one, add evidence to data/inventory_overrides.json in the supplier data and rebuild.'), ul);
  }

  function render() {
    node.innerHTML = '';
    if (failed || !data) { put(node, el('p', { class: 'hint' }, 'The Missoula supplier list did not load.')); return; }
    headEl = el('p', { class: 'dir-head', 'aria-live': 'polite' });
    listEl = el('ul', { class: 'dir-list', role: 'list' });
    mapEl = el('div', { class: 'dir-map' });
    const mapBtn = el('button', { type: 'button', class: 'mat-pill', 'aria-pressed': String(st.map), onclick: () => { st.map = !st.map; save(); render(); } }, st.map ? 'Hide map' : 'Show map');
    const styleSw = st.map ? seg([['sat', 'Satellite'], ['dots', 'Dots']], () => st.mapStyle, (x) => { st.mapStyle = x; }, 'Map style') : null;
    unverEl = el('details', { class: 'dir-unver', id: 'dirUnver' });
    const geo = el('p', { class: 'hint dir-geolibre', id: 'dirGeolibre' }, 'Open in GeoLibre (live satellite basemaps and 1,000+ tools): save the file, then in https://web.geolibre.app choose File > Open project. ',
      el('button', { type: 'button', class: 'btn', onclick: async () => {
        try { const r = await fetch('geolibre/missoula-suppliers.geolibre.json'); if (!r.ok) throw new Error(String(r.status)); await ctx.saveFile?.('missoula-suppliers.geolibre.json', await r.blob()); if (!ctx.saveFile) ctx.toast('Saving is not available here.'); }
        catch (_) { ctx.toast('The GeoLibre file did not load.'); }
      } }, 'Save GeoLibre file'));
    put(node,
      el('p', { class: 'dir-note' }, `Checked ${data.generated} from public pages. ${prices ? `Public shelf prices are on the Home Depot and Murdoch's cards (as of ${prices.stores['homedepot-3102']?.asof}); every other supplier shows how to get a price. ` : 'Prices did not load. '}The priced materials list still uses the Sioux Falls snapshots.`),
      controls(), settingsBox(), el('div', { class: 'sf-line' }, headEl, mapBtn), styleSw, mapEl, geo, listEl, unverEl);
    renderList();
  }

  async function load() {
    try {
      const r = await fetch('catalog/suppliers/missoula.json');
      if (!r.ok) throw new Error(String(r.status));
      data = await r.json();
    } catch (_) { failed = true; }
    try { const pr = await fetch('catalog/suppliers/missoula-prices.json'); if (pr.ok) prices = await pr.json(); } catch (_) { prices = null; }
    try { const u = await fetch('catalog/suppliers/unverified.json'); if (u.ok) unver = (await u.json()).suppliers; } catch (_) { unver = []; }
    if (data && !centres().some((c) => c.id === st.centre)) st.centre = data.defaultCentre || 'home';
    render();
  }
  return { node, load, render, state: st, prices: () => prices, estimateState: estState, satStats: () => satCtl?.stats?.() || null, satReady: () => satCtl?.ready, view: () => (data ? view() : null), get data() { return data; } };
}
