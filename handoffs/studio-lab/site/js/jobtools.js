// Job tools tab: crew and safety, calculators, code sheet, storm history, daylight planner and customer presentation mode.
// Plan: "Private contractor app plan.md" section 5, tools 6, 8, 9, 10, 11 and 14.
// app.js creates this with the studio's state and hooks (see createJobTools below); the arithmetic is in jobtools-math.js.
// Reads data files catalog/jobtools/*.json; every file is optional and every key tolerated missing.
// Owner rules: four labels (Draft, Inferred, Measured, Illustrative); only Measured quantities get prices (no prices here);
// every roof-derived number shows its ±; unknown is never shown as zero; sources and data credits are on screen;
// warnings never block and never need acknowledging.

import { buildHouse, normalizeSafety, matchAreas, isNum } from './jobtools-math.js';
import { adaptCode, adaptStorm, normCredits } from './jobtools-adapt.js';
import { el, chip, creditLine } from './jobtools-ui.js';
import { crewCard } from './jobtools-crew.js';
import { calcCard } from './jobtools-calc.js';
import { codeCard, stormCard } from './jobtools-code.js';
import { daylightCard } from './jobtools-daylight.js';
import { createPresentation } from './jobtools-present.js';

export const JOBTOOLS_VERSION = 1;
const DATA = { safety: 'catalog/jobtools/safety.json', code: 'catalog/jobtools/code-sheet.json', storm: 'catalog/jobtools/storm-history.json' };

const loadJson = async (url) => { try { const r = await fetch(url, { cache: 'no-store' }); return r.ok ? await r.json() : null; } catch (_) { return null; } };

export function defaultState() {
  return { crew: { size: 4, layers: 1, rates: {} }, calc: {}, areas: {}, notes: null, present: {} };
}

/**
 * ctx: { S, $, getFaces(), getMeasureM() (the studio's measureRoof output), getAreaM2(), toast, selectTab }
 * Returns { init, refresh, save, load, house, state }.
 */
export function createJobTools(ctx) {
  const { S, $ } = ctx;
  const state = defaultState();
  const data = { safety: normalizeSafety(null), code: null, storm: null };
  const detailCache = new Map();
  const cards = [];
  let root = null, head = null, present = null, dirty = true, houseCache = null, raf = 0;

  const entryNow = () => S.measuredHouses?.find((x) => `m:${x.id}` === $('pHouse')?.value) || null;
  const measureNow = () => (S.measure && S.glb && S.measure.glbToken === S.glb ? S.measure : null);

  /** The current house as one plain object (squares, pitch per face, edges, tier, ±, place). */
  function house() {
    const entry = entryNow();
    if (entry?.detail && !detailCache.has(entry.id)) {
      detailCache.set(entry.id, null);
      loadJson(entry.detail).then((d) => { detailCache.set(entry.id, d || {}); houseCache = null; refresh(); });
    }
    const faces = (ctx.getFaces?.() || []).map((f) => ({ label: f.label, dir: f.dir, pitch12: Math.tan(f.plane?.slope ?? Math.atan(parseFloat(f.pitch) / 12)) * 12, areaFt2: f.areaFt2 }));
    const H = buildHouse({ faces, edgesM: ctx.getMeasureM?.() || null, areaM2: ctx.getAreaM2?.() ?? null, entry, measure: measureNow(), detail: entry ? detailCache.get(entry.id) : null, sun: S.sun });
    H.credits = houseCredits(entry, measureNow());
    return H;
  }

  function houseCredits(entry, m) {
    const c = [];
    if (m?.doc?.attribution) c.push(...m.doc.attribution);
    else if (entry && !entry.preset && /sioux/i.test(entry.label || '')) c.push('Contains data from the City of Sioux Falls, CC BY 4.0. Lidar: USGS 3DEP. Imagery: USDA NAIP 2025.');
    return c;
  }

  const api = {
    state, data, house, save: () => ctx.onSave?.(),
    /** The code sheet's max_layers for this house's area (a number), or null. */
    maxLayers: () => { for (const a of matchAreas(data.code?.areas, api.house())) { const f = a.facts?.find((x) => x.key === 'max_layers'); if (isNum(f?.value)) return f.value; } return null; }, safety: () => data.safety, toast: ctx.toast, S, $, ctx,
  };

  function buildHead() {
    head = el('div', { class: 'jt-head jt-internal', id: 'jtHead', 'aria-live': 'polite' });
    return head;
  }
  function updateHead() {
    const H = houseCache;
    head.replaceChildren(
      el('b', {}, H.label), ' ', chip(H.valueLabel), ' ', el('span', { class: 'hint' }, `${H.tierText}: ${H.rangeNote}.`));
  }

  function init() {
    root = $('jobPane');
    if (!root) return;
    root.classList.add('jt');
    present = createPresentation({ $, toast: ctx.toast, credits: creditLines });
    const presBtn = present.toggleButton({ class: 'btn primary', id: 'jtPresent' }, 'Customer presentation');
    root.append(el('div', { class: 'jt-presrow' }, presBtn, el('span', { class: 'hint' }, 'Hides prices, crew notes and code cards, enlarges the 3D view. Esc exits. The link keeps the mode.')));
    const tb = document.querySelector('.toolbar');
    if (tb) tb.append(present.toggleButton({ class: 'tb', id: 'tbPresent', title: 'Customer presentation: hides prices and notes' }, el('span', {}, 'Present')));
    root.append(buildHead());
    cards.push(crewCard(api), calcCard(api), codeCard(api), stormCard(api), daylightCard(api));
    for (const c of cards) root.append(c.el);
    root.append(el('div', { class: 'jt-credits', id: 'jtCredits' }));
    // data files, optional
    Promise.all([loadJson(DATA.safety), loadJson(DATA.code), loadJson(DATA.storm)]).then(([s, c, st]) => {
      data.safety = normalizeSafety(s); data.code = adaptCode(c); data.storm = adaptStorm(st);
      for (const k of cards) k.rebuild?.();
      refresh(true);
    });
    // the studio shows and hides panes with the hidden attribute: redraw when this one is opened
    const pane = root.closest('.pane');
    if (pane) new MutationObserver(() => { if (!pane.hidden && dirty) refresh(true); }).observe(pane, { attributes: true, attributeFilter: ['hidden'] });
    refresh(true);
  }

  function paneVisible() { return root && !root.closest('.pane')?.hidden; }

  /** Cheap to call often (updateChips does): redraws on the next frame, and only while the tab is open. */
  function refresh(now = false) {
    if (!root) return;
    houseCache = null;
    if (!paneVisible() && !now) { dirty = true; return; }
    if (now) return draw();
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(draw);
  }
  function draw() {
    dirty = false;
    houseCache = house();
    api.house = () => houseCache || (houseCache = house());
    updateHead();
    for (const c of cards) c.update();
    updateCredits();
  }
  /** The credits for the house on screen, for the presentation bar. */
  function creditLines() { const H = houseCache || house(); return [...new Set(H.credits || [])]; }
  function updateCredits() {
    const box = $('jtCredits');
    if (!box) return;
    const seen = new Set(), items = [];
    const add = (c) => { const k = `${c.name}|${c.url}`; if (!seen.has(k)) { seen.add(k); items.push(c); } };
    for (const t of houseCache?.credits || []) add({ name: t, url: null, use: null });
    for (const list of [data.safety.credits, data.code?.credits, data.storm?.credits]) for (const c of normCredits(list)) add(c);
    box.replaceChildren(el('h4', {}, 'Data credits'), ...items.map(creditLine),
      el('p', { class: 'hint' }, 'Estimate only. Every number here is a planning figure to confirm on site.'));
  }

  // project file: what the owner entered (rates, layers, per-area code entries, calculator inputs)
  function save() { return JSON.parse(JSON.stringify({ version: JOBTOOLS_VERSION, crew: state.crew, calc: state.calc, areas: state.areas, ...(state.notes ? { notes: state.notes } : {}) })); }
  function load(p) {
    const d = defaultState();
    if (p && typeof p === 'object') {
      Object.assign(d.crew, p.crew || {}); d.crew.rates = { ...(p.crew?.rates || {}) };
      d.calc = { ...(p.calc || {}) }; d.areas = { ...(p.areas || {}) };
    }
    state.crew = d.crew; state.calc = d.calc; state.areas = d.areas;
    state.notes = p && Array.isArray(p.notes?.items) ? { houseId: p.notes.houseId ?? null, items: p.notes.items.filter((n) => n && typeof n.text === 'string').map((n) => ({ text: n.text, source: n.source || 'owner' })) } : null;
    for (const c of cards) c.rebuild?.();
    refresh(true);
  }
  api.house = () => houseCache || (houseCache = house());
  return { init, refresh, save, load, house: () => api.house(), state, data, api, present: () => present };
}
