// "Solar estimate" (Project tab, under Real weather history): kWh a year and by month for panels on each roof face, from
// NREL PVWatts v8 (lab/data/pvwatts-<house>.json, built by scripts/sun/pvwatts.py with the NSRDB typical year).
//
// Everything on screen is an ESTIMATE with its assumptions listed. Ranges: +-10 % for a year, +-30 % for a month (PVWatts'
// typical accuracy, a planning range, not a guarantee). The terrain horizon and any near-field shading are applied on
// top. No dollars, no payback. UV for shingle ageing stays in "Real weather history" (a relative comparison, not a
// shingle-life figure). Snow is context, not subtracted.

import { MONTHS, weatherAdjusted } from './irradiance.js';
import { barChart, pickSource } from './weather-ui.js';
import { RANGE, PANEL_W_PER_M2, COVER_FRACTION, defaultKw, kwFromPanelFt2, panelFt2FromKw, estimate, total, matchFace, round10 } from './pv.js';

const el = (name, attrs = {}, text) => { const e = document.createElement(name); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (text != null) e.textContent = text; return e; };
const n0 = (n) => Math.round(n).toLocaleString('en-US');
const k0 = (n) => round10(n).toLocaleString('en-US');
export const PV_LABELS = ['Estimate, not a quote or a guarantee', 'Estimate only, confirmed on site', 'NREL PVWatts v8'];

export function createPvUI({ $, S, getFaces, getHouseId, weather }) {
  const body = $('pvBody');
  let cache = { id: null, data: null, error: null }, key = '', last = null;
  let cover = COVER_FRACTION;
  const custom = new Map();       // face index -> kW typed or derived from typed panel area
  const included = new Map();     // face index -> bool (user's choice); default decided from yield
  let view = null;                // the elements the numbers are written into

  async function loadPv(id) {
    if (cache.id === id && (cache.data || cache.error)) return cache;
    cache = { id, data: null, error: null };
    try {
      const r = await fetch(`lab/data/pvwatts-${id}.json`, { cache: 'no-store' });
      if (!r.ok) throw new Error(r.status === 404 ? 'no PVWatts file for this house' : `HTTP ${r.status}`);
      cache.data = await r.json();
    } catch (e) { cache.error = String(e.message || e); }
    return cache;
  }

  /** Terrain horizon (and near-field shading) as a monthly multiplier on PVWatts's open-ground result. */
  function factorFor(f, wx) {
    const shade = f.res.shade || Array(12).fill(1);
    if (!S.sun.horizon || !f.resFlat) return { factor: shade.slice(), terrainLossPct: 0 };
    let a, b;
    if (wx) { const { main } = pickSource(wx); a = weatherAdjusted(f.res, { ghi: main.ghi, dhi: main.dhi }); b = weatherAdjusted(f.resFlat, { ghi: main.ghi, dhi: main.dhi }); }
    else { a = f.res; b = f.resFlat; }
    const ratio = a.daily.map((v, m) => (b.daily[m] > 0 ? Math.min(v / b.daily[m], 1) : 1)); // both include the same shading, so it cancels here
    const factor = ratio.map((r, m) => r * shade[m]);
    const withT = a.monthly.reduce((x, y) => x + y, 0), without = b.monthly.reduce((x, y) => x + y, 0);
    return { factor, terrainLossPct: without > 0 ? (1 - withT / without) * 100 : 0 };
  }

  function kwOf(f, share) { return custom.has(f.index) ? custom.get(f.index) : defaultKw(f.areaFt2, share); }

  function recalc() {
    if (!view) return;
    const parts = [];
    let sumKw = 0;
    for (const c of view.cards) {
      const kw = kwOf(c.f, cover);
      const e = estimate({ perKw: c.pv.acMonthlyKwhPerKw, kw, factor: c.factor });
      c.est = e;
      c.kwIn.value = kw >= 10 ? kw.toFixed(1) : kw.toFixed(2); c.ftIn.value = Math.round(panelFt2FromKw(kw));
      c.out.textContent = `${k0(e.annual)} kWh a year`;
      c.range.textContent = `(range ${k0(e.annualLo)} to ${k0(e.annualHi)}) · ${n0(kw > 0 ? e.annual / kw : c.pv.acAnnualKwhPerKw)} kWh per kW`;
      c.card.classList.toggle('off', !c.cb.checked);
      if (c.cb.checked) { parts.push(e); sumKw += kw; }
    }
    const t = total(parts.length ? parts : [{ monthly: Array(12).fill(0) }]);
    view.totalKwh.textContent = `${k0(t.annual)} kWh a year`;
    view.totalRange.textContent = `Range ${k0(t.annualLo)} to ${k0(t.annualHi)} kWh (about ±${Math.round(RANGE.annual * 100)}% for a year). ${sumKw.toFixed(1)} kW of panels on ${parts.length} face${parts.length === 1 ? '' : 's'}.`;
    const top = Math.max(100, Math.ceil(Math.max(...t.monthlyHi) / 100) * 100);
    const chart = barChart({ series: [{ name: 'estimate', values: t.monthly }], whiskers: t.monthlyLo.map((lo, m) => [lo, t.monthlyHi[m]]), top, unit: 'kWh', label: `Estimated monthly output for the chosen faces, with the ±${Math.round(RANGE.monthly * 100)}% monthly range`, step: 0 });
    view.chartHost.replaceChildren(chart);
    view.months.replaceChildren(...t.monthly.flatMap((v, m) => [el('span', {}, MONTHS[m]), el('b', {}, n0(round10(v)))]));
    last = { totalKwh: t.annual, totalLo: t.annualLo, totalHi: t.annualHi, kw: sumKw, monthly: t.monthly, faces: view.cards.map((c) => ({ label: c.f.label, dir: c.f.dir, included: c.cb.checked, kw: kwOf(c.f, cover), annual: c.est.annual, annualLo: c.est.annualLo, annualHi: c.est.annualHi, perKw: c.pv.acAnnualKwhPerKw, pvPoa: c.pv.poaAnnualKwhM2, pagePoa: c.pagePoa, terrainLossPct: c.terrainLossPct })), cover, rangeAnnualPct: RANGE.annual * 100, rangeMonthlyPct: RANGE.monthly * 100 };
  }

  function build(pvf, faces, wx) {
    const kids = [];
    const tags = el('div', { class: 'sun-tags' }); for (const t of PV_LABELS) tags.append(el('span', { class: 'sun-tag' }, t));
    kids.push(tags);
    kids.push(el('p', { class: 'hint' }, 'What panels on each roof face could make in a typical year. Pick the faces and the panel size; the numbers update. These are estimates, not a quote, a design or a guarantee: the roof must be checked on site (shade, vents, structure, setbacks).'));

    const cov = el('label', { class: 'pv-cover' });
    const covIn = el('input', { type: 'number', min: 10, max: 100, step: 5, value: Math.round(cover * 100), 'aria-label': 'Percent of each face covered by panels' });
    covIn.onchange = () => { cover = Math.min(100, Math.max(10, Number(covIn.value) || 60)) / 100; custom.clear(); recalc(); };
    cov.append(document.createTextNode('Panels cover '), covIn, document.createTextNode(`% of each face (at ${PANEL_W_PER_M2} W per m² of panel). Type a size below to override a face.`));
    kids.push(cov);

    const cards = [];
    const matched = faces.map((f) => ({ f, pv: matchFace(f, pvf.faces) }));
    const bestPerKw = Math.max(...matched.filter((m) => m.pv).map((m) => m.pv.acAnnualKwhPerKw));
    const list = el('div', { class: 'pv-faces' });
    for (const { f, pv } of matched) {
      const card = el('div', { class: 'pv-card' });
      if (!pv) { card.append(el('p', { class: 'hint' }, `${f.label}: no PVWatts result for this orientation (the roof has changed since the file was built). Rebuild it with scripts/sun/pvwatts.py.`)); list.append(card); continue; }
      const { factor, terrainLossPct } = factorFor(f, wx);
      const cb = el('input', { type: 'checkbox', id: `pvcb${f.index}` });
      // Owner default: only the best-yielding face (south in the northern hemisphere) is ticked;
      // faces within 2 % of it (for example two south planes) are ticked too. Others are added by hand.
      cb.checked = included.has(f.index) ? included.get(f.index) : pv.acAnnualKwhPerKw >= 0.98 * bestPerKw;
      cb.onchange = () => { included.set(f.index, cb.checked); recalc(); };
      const head = el('label', { class: 'pv-head', for: `pvcb${f.index}` }); head.append(cb, document.createTextNode(` ${f.label} · ${f.dir} · ${f.pitch} · ${n0(f.areaFt2)} ft² of roof`));
      const kwIn = el('input', { type: 'number', min: 0, step: 0.1, 'aria-label': `${f.label}: kW of panels` });
      const ftIn = el('input', { type: 'number', min: 0, step: 10, 'aria-label': `${f.label}: panel area in square feet` });
      kwIn.onchange = () => { custom.set(f.index, Math.max(0, Number(kwIn.value) || 0)); recalc(); };
      ftIn.onchange = () => { custom.set(f.index, kwFromPanelFt2(Math.max(0, Number(ftIn.value) || 0))); recalc(); };
      const sizes = el('div', { class: 'pv-sizes' });
      sizes.append(el('label', {}, 'kW'), kwIn, el('label', {}, 'or panel ft²'), ftIn);
      const out = el('b', { class: 'pv-out' }), range = el('span', { class: 'pv-range' });
      const o = el('div', { class: 'pv-result' }); o.append(out, document.createTextNode(' '), range);
      let pagePoa = null, check = null;
      if (wx) { const { main } = pickSource(wx); pagePoa = weatherAdjusted(f.res, { ghi: main.ghi, dhi: main.dhi }).annual; check = `Sunlight on this face: PVWatts ${n0(pv.poaAnnualKwhM2)} kWh/m² (its ${pvf.weather.source} typical year) vs ${n0(pagePoa)} here (${main.name} ${main.nYears}-year average): ${((pv.poaAnnualKwhM2 / pagePoa - 1) * 100).toFixed(1)}% apart.`; }
      const note = el('p', { class: 'hint pv-note' }, [check, terrainLossPct > 0.05 ? `Terrain horizon cuts ${terrainLossPct.toFixed(1)}% a year from this face (applied).` : null].filter(Boolean).join(' '));
      card.append(head, sizes, o, note);
      list.append(card);
      cards.push({ f, pv, factor, terrainLossPct, pagePoa, cb, kwIn, ftIn, out, range, card });
    }
    kids.push(list);

    const tot = el('div', { class: 'pv-total' });
    const totalKwh = el('b', { class: 'pv-out' }), totalRange = el('p', { class: 'hint' });
    tot.append(el('h4', { class: 'solar-h' }, 'Total for the ticked faces'), totalKwh, totalRange);
    kids.push(tot);
    const chartHost = el('div');
    const months = el('div', { class: 'solar-months' });
    kids.push(el('h4', { class: 'solar-h' }, `By month, kWh (whiskers: ±${Math.round(RANGE.monthly * 100)}% for one month)`), chartHost, months);
    kids.push(el('p', { class: 'hint' }, `A single month can be ±${Math.round(RANGE.monthly * 100)}% off and a year about ±${Math.round(RANGE.annual * 100)}% (PVWatts' typical accuracy, from the project plan; a planning range, not a guarantee). Standard module, fixed roof mounted, ${pvf.inputs.lossesTotalPct}% system losses, ${pvf.weather.source} typical year.`));

    // assumptions
    const wsn = wx?.snow;
    const items = [
      'Method: NREL PVWatts v8 models the sunlight on each tilted face, the module temperature, the inverter and the losses. It ran at build time (' + pvf.generated + ') with the inputs below. This page scales its answer to the size you pick.',
      `Weather: ${pvf.weather.source} typical year, 4 km cell at ${pvf.weather.cellLat.toFixed(3)}, ${pvf.weather.cellLon.toFixed(3)} (${pvf.weather.distanceM} m from the house). A typical year, not a forecast for any one year.`,
      `System: standard module, fixed roof mounted, DC/AC ratio ${pvf.inputs.dc_ac_ratio}, inverter ${pvf.inputs.inv_eff}%, first-year output (no panel ageing), no battery.`,
      `Losses ${pvf.inputs.lossesTotalPct}% in total: ${Object.entries(pvf.inputs.lossesByCategoryPct).map(([k, v]) => `${k.replace(/([A-Z])/g, ' $1').toLowerCase()} ${v}`).join(', ')} (percent). These are PVWatts' defaults.`,
      `Size: panels cover ${Math.round(cover * 100)}% of a face at ${PANEL_W_PER_M2} W per m² of panel unless you type a size. Nothing here checks that panels fit around vents, chimneys, valleys or setbacks.`,
      S.sun.horizon ? `Terrain horizon (USGS 3DEP bare earth to ${S.sun.horizon.radiusKm} km) is applied on top of PVWatts, which does not know about it.` : 'No terrain horizon is loaded for this place: a flat horizon is assumed.',
      S.sun.info?.shading ? `Includes tree shading (lidar, ${S.sun.info.shading.year}).` : 'Trees and neighbouring buildings are NOT counted, so shaded roofs are overstated. PVWatts\' 3% shading loss is a generic allowance, not this roof.',
      wsn ? `Snow: PVWatts' snow loss is 0 here. About ${wsn.meanDaysPerMonth.reduce((a, b) => a + (b || 0), 0).toFixed(0)} days a year have at least 1 inch of snow on the ground at ${wsn.station.name.replace(/, [A-Z]{2} US$/, '')}; panels can be covered on some of them. Not subtracted.` : 'Snow: PVWatts\' snow loss is 0 here; snow can cover panels on some winter days. Not subtracted.',
      'UV for shingle ageing: see Real weather history. It is a relative comparison between faces on a broadband scale, not a shingle-life figure.',
      'No prices, savings or payback are given.',
    ];
    const det = el('details', { class: 'pv-assume' });
    det.append(el('summary', {}, `Assumptions behind these numbers (${items.length})`), el('ul', {}, ''));
    for (const t of items) det.querySelector('ul').append(el('li', {}, t));
    kids.push(det);
    kids.push(el('p', { class: 'hint' }, `Source: ${pvf.source.name} (${pvf.source.url}), weather from NREL's NSRDB. Public data.`));
    body.replaceChildren(...kids);
    view = { cards, totalKwh, totalRange, chartHost, months };
    recalc();
  }

  async function refresh({ force = false } = {}) {
    const open = $('pvSec').open;
    if (!open) return;
    const faces = getFaces();
    const id = getHouseId();
    const k = [id, faces?.length, faces?.map((f) => f.tiltDeg.toFixed(1) + f.azDeg.toFixed(1)).join(), S.sun.horizon?.built, S.sun.info?.shading?.year].join('|');
    if (!force && k === key) return;
    key = k; view = null;
    if (!id) { body.replaceChildren(el('p', { class: 'hint' }, 'No solar estimate for typed or city locations. Open a measured house, or build one with scripts/sun/pvwatts.py.')); last = null; return; }
    if (!faces?.length) { body.replaceChildren(el('p', { class: 'hint' }, 'No roof planes to measure yet.')); return; }
    body.replaceChildren(el('p', { class: 'hint' }, 'Loading the solar estimate…'));
    const c = await loadPv(id);
    if (!$('pvSec').open) return;
    if (c.error) { body.replaceChildren(el('p', { class: 'hint' }, `No solar estimate file for this house yet (${c.error}). Run scripts/sun/pvwatts.py for it.`)); last = null; return; }
    let wx = null; try { wx = await weather.ensure(id); } catch (_) { /* the estimate works without the weather file */ }
    build(c.data, faces, wx);
  }
  $('pvSec').addEventListener('toggle', () => refresh({ force: true }));
  return { refresh, summary: () => last, setFaceKw: (index, kw) => { custom.set(index, kw); recalc(); }, setIncluded: (index, on) => { included.set(index, on); if (view) { const c = view.cards.find((x) => x.f.index === index); if (c) c.cb.checked = on; recalc(); } } };
}
